"""G3 protocol tests with actual subprocess pipes; native examples gated on runtime."""
import asyncio
from contextlib import asynccontextmanager
import json
import time
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from bridge.links import LinkRouter, EMULATOR_LINK_ERROR
from bridge.runner import Runner,validate_input
from bridge import server,projects
from bridge.boards import ROOT,load_manifest

NODES=('main','esp32_1','nano_2')
I2C=[dict(type='i2c_cfg',port='I2C1',sda='SDA',scl='SCL',hz=100000,addr=a,local=[39] if a is None else []) for a in (None,66,67)]
CAN=[dict(type='can_cfg',port=p,tx='TX',rx='RX',bitrate=500000,mode='normal') for p in ('CAN1','TWAI','CAN1')]
FRAME=dict(type='can_tx',port='CAN1',id=256,ext=False,rtr=False,dlc=2,hex='0119')
SCRIPT=r'''
import json,sys
sys.stdout.reconfigure(encoding='utf-8');sys.stdin.reconfigure(encoding='utf-8')
def emit(e):print(json.dumps(e),flush=True)
emit({'type':'ready'})
silent=False
for line in sys.stdin:
 e=json.loads(line)
 if e['type']=='uart_rx':
  c=json.loads(e['text'])
  silent=c.get('silent',silent)
  events=c.get('events',[])
  if c.get('burst'):events=[dict(type='can_tx',port='CAN1',id=256,ext=False,rtr=False,dlc=2,hex='0119')]*c['burst']
  for x in events:emit(x)
  emit({'type':'barrier','token':c['token']})
 elif e['type']=='i2c_req':
  emit({'type':'received','event':e})
  if not silent:emit({'type':'i2c_resp','id':e['id'],'ack':True,'hex':'0102'})
 elif e['type'] in ('i2c_done','can_rx','can_err'):emit({'type':'received','event':e})
'''

def wires(kind='i2c',missing=None):
    result=[]
    for a,b in zip(NODES,NODES[1:]):
        for role in (('SDA','SCL') if kind=='i2c' else ('CANH','CANL')):
            if role==missing:continue
            ends=[dict(node=n,pin=role,**({'part':'can.0'} if kind=='can' else {})) for n in (a,b)]
            result.append(dict(id=f'w{len(result)}',kind='signal' if kind=='i2c' else 'can',a=ends[0],b=ends[1]))
    return result

@asynccontextmanager
async def harness(tmp_path,kind='i2c',missing=None):
    q=asyncio.Queue();events=[];runners={};published=[]
    async def publish(e):published.append((time.perf_counter(),e))
    async def send(node,e):return await runners[node].send_link(e)
    router=LinkRouter(send,publish)
    script=tmp_path/'fake_bus.py';script.write_text(SCRIPT,encoding='utf-8')
    for node in NODES:
        async def receive(e,node=node):
            stamp=time.perf_counter();await router.handle(node,e)
            events.append((stamp,node,e));await q.put((stamp,node,e))
        runners[node]=Runner(receive)
    h=SimpleNamespace(router=router,runners=runners,q=q,events=events,published=published,token=0)
    try:
        await router.configure({'links':wires(kind,missing)})
        for node in NODES:
            await runners[node].start([sys.executable,'-u',str(script)])
            await until(h,lambda n,e:n==node and e['type']=='ready')
        for node,cfg in zip(NODES,I2C if kind=='i2c' else CAN):await command(h,node,[cfg])
        yield h
    finally:
        await asyncio.gather(*(r.stop() for r in runners.values()))
        await router.close()

async def until(h,predicate,timeout=2):
    async def read():
        while True:
            item=await h.q.get()
            if predicate(item[1],item[2]):return item
    return await asyncio.wait_for(read(),timeout)

async def command(h,node,events=(),**kwargs):
    h.token+=1
    await h.runners[node].send(dict(type='uart_rx',text=json.dumps(dict(events=events,token=h.token,**kwargs))))
    await until(h,lambda n,e:n==node and e.get('token')==h.token)

async def xfer(h,addr=66,rd=4):
    h.token+=1;ident=h.token
    start=time.perf_counter()
    await h.runners['main'].send(dict(type='uart_rx',text=json.dumps(dict(token=-1,events=[dict(type='i2c_xfer',port='I2C1',id=ident,addr=addr,wr='0a01',rd=rd)]))))
    stamp,_,e=await until(h,lambda n,e:n=='main' and e['type']=='received' and e['event']['type']=='i2c_done' and e['event']['id']==ident)
    emitted=next(t for t,n,event in h.events if n=='main' and event.get('type')=='i2c_xfer' and event.get('id')==ident)
    return e['event'],(stamp-emitted)*1000

def test_i2c_round_trip_latency_and_nacks(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            latencies=[]
            for _ in range(20):
                e,ms=await xfer(h);latencies.append(ms);assert e['ack'] and e['hex']=='0102ffff'
            assert max(latencies)<40
            print('I2C_LATENCY_MS',json.dumps(dict(min=min(latencies),max=max(latencies),mean=sum(latencies)/len(latencies),samples=len(latencies))))
            assert any(e.get('event',{}).get('wr')=='0a01' for _,_,e in h.events)
            e,ms=await xfer(h,addr=99);assert not e['ack'] and ms<40
            await h.runners['esp32_1'].stop()
            e,_=await xfer(h);assert not e['ack']
    asyncio.run(run())

def test_i2c_timeout_incomplete_and_conflicts(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await command(h,'esp32_1',silent=True)
            e,ms=await xfer(h);assert not e['ack'] and 35<=ms<100
            assert any(w['state']=='timeout' for w in h.router.snapshot()['links'])
            await command(h,'nano_2',[dict(I2C[2],addr=66)])
            e,_=await xfer(h);assert not e['ack']
            assert h.router.snapshot()['links'][0]['message']=='esp32_1 và nano_2 cùng địa chỉ 0x42'
            await command(h,'nano_2',[dict(I2C[2],addr=39)])
            assert h.router.snapshot()['links'][0]['state']=='conflict'
        async with harness(tmp_path,missing='SCL') as h:
            e,_=await xfer(h);assert not e['ack']
            assert all(w['state']=='incomplete' for w in h.router.snapshot()['links'])
    asyncio.run(run())

def test_i2c_fast_path_ignores_slow_logs_and_rejects_second_master(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            async def slow(event):await asyncio.sleep(.2)
            h.router.buses.broadcast=slow
            e,ms=await xfer(h);assert e['ack'] and ms<40
            await command(h,'nano_2',[dict(type='i2c_xfer',port='I2C1',id=500,addr=66,wr='',rd=1)])
            assert any(e.get('event',{}).get('id')==500 and not e['event']['ack'] for _,n,e in h.events if n=='nano_2' and e.get('event',{}).get('type')=='i2c_done') or h.router.snapshot()['links'][0]['state']=='conflict'
            assert h.router.snapshot()['links'][0]['message']=='Bus I2C chỉ hỗ trợ một master'
    asyncio.run(run())

def test_can_fanout_order_bitrate_no_ack_and_loopback(tmp_path):
    async def run():
        async with harness(tmp_path,'can') as h:
            for i in range(20):await command(h,'main',[dict(FRAME,id=i)])
            await asyncio.sleep(.05)
            for node in NODES[1:]:
                rx=[e['event']['id'] for _,n,e in h.events if n==node and e.get('event',{}).get('type')=='can_rx']
                assert rx==list(range(20))
            await command(h,'esp32_1',[dict(CAN[1],bitrate=250000)])
            before=len(h.events)
            await command(h,'main',[FRAME]);await asyncio.sleep(.02)
            assert not any(n=='esp32_1' and e.get('event',{}).get('type')=='can_rx' for _,n,e in h.events[before:])
            assert h.router.snapshot()['links'][0]['state']=='bitrate_mismatch'
            await h.runners['nano_2'].stop()
            await command(h,'main',[FRAME])
            await until(h,lambda n,e:n=='main' and e.get('event',{}).get('what')=='no_ack')
            await command(h,'main',[dict(CAN[0],mode='loopback')])
            before=len(h.events);await command(h,'main',[FRAME]);await asyncio.sleep(.02)
            assert not any(e.get('event',{}).get('type') in ('can_rx','can_err') for _,_,e in h.events[before:])
        async with harness(tmp_path,'can',missing='CANL') as h:
            await command(h,'main',[FRAME])
            await until(h,lambda n,e:e.get('event',{}).get('what')=='no_ack')
            assert all(w['state']=='incomplete' for w in h.router.snapshot()['links'])
    asyncio.run(run())

def test_bus_log_limits_and_schema(tmp_path):
    async def run():
        async with harness(tmp_path,'can') as h:
            await command(h,'main',burst=400)
            await asyncio.sleep(.25)
            logs=[(t,e) for t,e in h.published if e['type']=='bus_log']
            assert logs and sum(e['dropped'] for _,e in logs)>0
            assert sum(len(e['items']) for _,e in logs)<=200
            assert all({'t','from','id','ext','rtr','hex','to'}<=set(item) for _,e in logs for item in e['items'])
            assert all(b[0]-a[0]>=.09 for a,b in zip(logs,logs[1:]))
            assert logs[0][1]['bus']==h.router.snapshot()['links'][0]['bus']['id']
    asyncio.run(run())

def test_api_can_409_metadata_and_browser_guard(monkeypatch):
    info={'nodes':[dict(id='main',dir='')],'links':wires('can')}
    monkeypatch.setattr(server,'select_node',lambda files,node:(files,info))
    with TestClient(server.create_app(warm_pool=False)) as http:
        for path in ('run','grade'):
            r=http.post('/api/'+path,json=dict(code='int main(){}',board='generic',node='main',engine='emulator',lab='lab01_blink'))
            assert r.status_code==409 and r.json()['error']==EMULATOR_LINK_ERROR
        originals={b['id']:b for b in load_manifest(ROOT)['boards']}
        for b in http.get('/api/boards').json():
            for field in ('i2cs','cans'):assert b.get(field)==originals[b['id']].get(field)
    for kind in ('i2c_done','i2c_req','can_rx','can_err'):assert validate_input(dict(type=kind,port='CAN1')) is None

def native_ready(example,bus):
    folder=ROOT/'c-runtime/examples_multi'/example
    if not folder.is_dir():return False
    try:
        files={p.relative_to(folder).as_posix():p.read_text(encoding='utf-8') for p in folder.rglob('*') if p.is_file() and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())}
        info=projects.system(files)
        return info.get('ok') and any(n.get('env',{}).get('VHAL_LINK_I2C' if bus=='i2c' else 'VHAL_LINK_CAN') for n in info['nodes'])
    except (ValueError,OSError,KeyError):return False

@pytest.mark.parametrize('example,bus,minimum',[pytest.param('03_i2c_slave','i2c',1,marks=pytest.mark.skipif(not native_ready('03_i2c_slave','i2c'),reason='runtime G3 chưa có')),pytest.param('04_can_bus','can',2,marks=pytest.mark.skipif(not native_ready('04_can_bus','can'),reason='runtime G3 chưa có'))])
def test_native_examples_when_available(example,bus,minimum):
    folder=ROOT/'c-runtime/examples_multi'/example
    files=[dict(path=p.relative_to(folder).as_posix(),content=p.read_text(encoding='utf-8')) for p in folder.rglob('*') if p.is_file() and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]
    info=projects.system(files)
    envkey='VHAL_LINK_I2C' if bus=='i2c' else 'VHAL_LINK_CAN'
    assert info['ok'],info
    with TestClient(server.create_app(warm_pool=False)) as http,http.websocket_connect('/ws') as ws:
        for n in reversed(info['nodes']):
            r=http.post('/api/run',json=dict(files=files,node=n['id'],board=n['board']))
            assert r.json()['ok'],r.text
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            e=ws.receive_json()
            assert e.get('state')!='error',e
            if e['type']=='link_status' and any(w.get('kind')==bus and w['bus'].get('xfers' if bus=='i2c' else 'frames',0)>=minimum for w in e['links']):break
        else:pytest.fail('Native bus activity missing')



