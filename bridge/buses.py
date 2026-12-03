"""I2C request correlation and CAN fan-out; no UI work on the I2C reply path."""
import asyncio
from collections import deque
from copy import deepcopy
import time


def valid_hex(value, limit=2048):
    return isinstance(value,str) and len(value)<=limit and len(value)%2==0 and all(c in '0123456789abcdefABCDEF' for c in value)


def valid_input(e):
    kind=e.get('type')
    if not isinstance(e.get('port'),str) or not 0<len(e['port'])<=32:
        return None
    if kind in ('i2c_req','i2c_done'):
        if type(e.get('id')) is not int: return None
        if kind=='i2c_req':
            keys=('type','port','id','wr','rd')
            if not valid_hex(e.get('wr')) or type(e.get('rd')) is not int or not 0<=e['rd']<=1024: return None
        else:
            keys=('type','port','id','ack','hex')
            if type(e.get('ack')) is not bool or not valid_hex(e.get('hex')): return None
    elif kind=='can_err':
        keys=('type','port','what')
        if e.get('what')!='no_ack': return None
    elif kind=='can_rx':
        keys=('type','port','id','ext','rtr','dlc','hex')
        if (type(e.get('id')) is not int or type(e.get('ext')) is not bool or type(e.get('rtr')) is not bool
            or not 0<=e['id']<=(0x1fffffff if e['ext'] else 0x7ff)
            or type(e.get('dlc')) is not int or not 0<=e['dlc']<=8 or not valid_hex(e.get('hex'),16)
            or len(e['hex']) != (0 if e['rtr'] else e['dlc']*2)): return None
    else: return None
    return {k:e[k] for k in keys}


class BusRouter:
    def __init__(self,send,broadcast,notify):
        self.send,self.broadcast,self.notify=send,broadcast,notify
        self.wires=[]; self.cfg={'i2c':{},'can':{}}; self.ready=set(); self.parts={}; self.known={'i2c':{},'can':{}}
        self.ids={}; self.stats={}; self.groups=[]; self.claimed=set(); self.pending={}; self.serial=0
        self.tasks=set(); self.logs={}; self.log_task=None; self.closed=False

    def set_wiring(self,node,wiring):
        self.parts[node]=(wiring or {}).get('can',[])

    def task(self,coro):
        t=asyncio.create_task(coro); self.tasks.add(t); t.add_done_callback(self.tasks.discard); return t

    async def configure(self,system):
        wires=deepcopy((system or {}).get('links',[]))
        if wires!=self.wires:
            for req in list(self.pending): await self.finish(req,False,'','nack')
            self.stats.clear()
        self.wires=wires
        self.known={'i2c':{},'can':{}}
        for n in (system or {}).get('nodes',[]):
            for kind,name in (('i2c','VHAL_LINK_I2C'),('can','VHAL_LINK_CAN')):
                for entry in n.get('env',{}).get(name,'').split(';'):
                    fields=entry.split(':')
                    if len(fields)!=3:continue
                    port,a,b=fields
                    c=dict(port=port,sda=a,scl=b,addr=None,local=[],hz=0) if kind=='i2c' else dict(port=port,tx=a,rx=b,bitrate=0,mode='silent_loopback')
                    self.known[kind][n['id'],port]=c
        self.seed(); self.rebuild()

    def seed(self):
        for kind,known in self.known.items():
            for k,c in known.items():self.cfg[kind].setdefault(k,c)

    async def begin(self,node):
        self.ready.discard(node)
        for req,p in list(self.pending.items()):
            if node in (p['source'][0],p['target'][0]): await self.finish(req,False,'','nack')
        for configs in self.cfg.values():
            for key in list(configs):
                if key[0]==node: del configs[key]
        self.seed(); self.rebuild()

    def endpoint(self,kind,key,role):
        node,port=key; c=self.cfg[kind][key]
        if kind=='i2c': return (node,None,c[role])
        slots=self.parts.get(node,[])
        index=next((i for i,s in enumerate(slots) if (s.get('tx'),s.get('rx'))==(c['tx'],c['rx'])),None)
        if index is None:
            # Explicit transceivers belong to a TX/RX pair, never to port order.
            # Keep the legacy fallback only for callers without wiring metadata.
            if node in self.parts:return None
            ports=list(k for k in self.cfg['can'] if k[0]==node)
            index=ports.index(key)
        return (node,f'can.{index}',role)

    def rebuild(self):
        had_groups=bool(self.groups)
        self.groups=[]; self.claimed=set()
        for kind,roles in (('i2c',('sda','scl')),('can',('CANH','CANL'))):
            configs=self.cfg[kind]; keys=list(configs); edges={r:[] for r in roles}; wire_keys={}
            for w in self.wires:
                if w.get('kind') != ('signal' if kind=='i2c' else 'can'): continue
                ends=[(w[e]['node'],w[e].get('part'),w[e]['pin']) for e in ('a','b')]
                for role in roles:
                    a=[k for k in keys if self.endpoint(kind,k,role)==ends[0]]
                    b=[k for k in keys if self.endpoint(kind,k,role)==ends[1]]
                    if a and b:
                        edges[role].append((a[0],b[0])); wire_keys[w['id']]=(a[0],b[0]); self.claimed.add(w['id'])
            def connected(seed,pairs):
                found={seed}
                while True:
                    more={x for a,b in pairs if a in found or b in found for x in (a,b)}
                    if more<=found: return found
                    found|=more
            all_edges=sum(edges.values(),[]); remaining=set(keys)
            while remaining:
                members=connected(min(remaining),all_edges); remaining-=members
                ws=[w for w in self.wires if w['id'] in wire_keys and set(wire_keys[w['id']])<=members]
                if not ws: continue
                identity=(kind,tuple(sorted(members)))
                if identity not in self.ids:
                    # Bus lớn thêm khi node cấu hình sau (thứ tự khởi động không cố định): giữ id của nhóm con cũ
                    # để UI không thấy bus đổi tên giữa chừng (can-1 -> can-2).
                    taken={g['id'] for g in self.groups}
                    old=next((self.ids[i] for i in self.ids if i[0]==kind and set(i[1])<=members
                              and self.ids[i] not in taken), None)
                    self.ids[identity]=old or f'{kind}-{1+len({v for i,v in self.ids.items() if i[0]==kind})}'
                bid=self.ids[identity]
                stat=self.stats.setdefault(bid,dict(xfers=0,nacks=0,frames=0,master=None,state='ok',message='',tec={}))
                missing=next((r for r in roles if connected(min(members),edges[r])!=members),None)
                state,message=stat['state'],stat['message']
                if missing:
                    nodes=sorted({k[0] for k in members}); label=missing.upper() if kind=='i2c' else missing
                    state='incomplete'; message=f"Bus {kind.upper()} {'–'.join(nodes)} thiếu dây {label}"
                else:
                    active=[(k,configs[k]) for k in sorted(members) if k[0] in self.ready]
                    if kind=='i2c':
                        seen={}
                        for k,c in active:
                            if c['addr'] is not None:
                                if c['addr'] in seen:
                                    state='conflict'; message=f"{seen[c['addr']][0]} và {k[0]} cùng địa chỉ 0x{c['addr']:02X}";break
                                seen[c['addr']]=k
                        else:
                            for k,c in active:
                                for addr in c['local']:
                                    if addr in seen and seen[addr]!=k:
                                        state='conflict'; message=f"{seen[addr][0]} cùng địa chỉ 0x{addr:02X} với linh kiện local của {k[0]}"
                    elif len({c['bitrate'] for k,c in active})>1:
                        a,ca=active[0]; b,cb=next((k,c) for k,c in active[1:] if c['bitrate']!=ca['bitrate'])
                        state='bitrate_mismatch'; message=f"{a[0]} {a[1]} {ca['bitrate']/1000:g} kbit/s ≠ {b[0]} {b[1]} {cb['bitrate']/1000:g} kbit/s: bus thật sẽ đầy khung lỗi"
                self.groups.append(dict(id=bid,kind=kind,members=members,wires=ws,state=state,message=message,stat=stat))
        if had_groups or self.groups:self.notify()

    def group(self,kind,key):
        return next((g for g in self.groups if g['kind']==kind and key in g['members']),None)

    def describe(self):
        result={}
        for g in self.groups:
            s=g['stat']; kind=g['kind']; configs=self.cfg[kind]
            bus=dict(id=g['id'])
            if kind=='i2c':
                bus.update(master=s['master'],slaves=[dict(node=k[0],addr=configs[k]['addr']) for k in sorted(g['members']) if configs[k]['addr'] is not None],xfers=s['xfers'],nacks=s['nacks'])
            else:
                bus.update(nodes=[dict(node=k[0],port=k[1],bitrate=configs[k]['bitrate'],tec=s['tec'].get(k,0)) for k in sorted(g['members'])],frames=s['frames'])
            for w in g['wires']: result[w['id']]=dict(kind=kind,state=g['state'],message=g['message'],bus=bus)
        return result

    def log(self,g,item):
        now=time.monotonic(); b=self.logs.setdefault(g['id'],dict(times=deque(),items=[],dropped=0))
        while b['times'] and b['times'][0]<=now-1: b['times'].popleft()
        if len(b['times'])>=200: b['dropped']+=1
        else: b['times'].append(now);b['items'].append(dict(t=int(now*1000),**item))
        if self.log_task is None: self.log_task=self.task(self.flush_logs())

    async def flush_logs(self):
        try:
            while any(b['items'] or b['dropped'] for b in self.logs.values()):
                await asyncio.sleep(.1)
                for bid,b in list(self.logs.items()):
                    items,dropped=b['items'],b['dropped']; b['items']=[];b['dropped']=0
                    if items or dropped: await self.broadcast(dict(type='bus_log',bus=bid,items=items,dropped=dropped))
        finally: self.log_task=None

    async def finish(self,req,ack,data,state='ok'):
        p=self.pending.pop(req,None)
        if p is None:return
        if p.get('timer') is not asyncio.current_task(): p['timer'].cancel()
        e=p['event'];g=p['group'];s=g['stat']
        data=(data+'ff'*e['rd'])[:e['rd']*2] if ack else ''
        await self.send(p['source'][0],dict(type='i2c_done',port=p['source'][1],id=e['id'],ack=ack,hex=data))
        s['nacks']+=not ack
        if s['state']!='conflict':s.update(state=state,message='I2C timeout' if state=='timeout' else '')
        self.log(g,{'from':p['source'][0],'to':p['target'][0],'addr':e['addr'],'wr':e['wr'],'rd':e['rd'],'hex':data,'ack':ack})
        self.rebuild()

    async def expire(self,req):
        await asyncio.sleep(.04);await self.finish(req,False,'','timeout')

    async def handle(self,node,e):
        t=e.get('type'); key=(node,e.get('port'))
        if t in ('status','ready'):
            if t=='ready':self.ready.add(node)
            elif e.get('state')!='running':
                self.ready.discard(node)
                for req,p in list(self.pending.items()):
                    if node in (p['source'][0],p['target'][0]):await self.finish(req,False,'','nack')
            self.rebuild();return
        if t in ('i2c_cfg','can_cfg'):
            kind=t[:3] if t=='can_cfg' else 'i2c'
            fields=('port','sda','scl') if kind=='i2c' else ('port','tx','rx')
            if not all(isinstance(e.get(f),str) and 0<len(e[f])<=32 for f in fields):return
            if kind=='i2c':
                if (e.get('addr') is not None and (type(e['addr']) is not int or not 0<=e['addr']<=127)) or not isinstance(e.get('local'),list) or any(type(a) is not int or not 0<=a<=127 for a in e['local']):return
            elif type(e.get('bitrate')) is not int or e['bitrate']<=0 or e.get('mode') not in ('normal','silent','loopback','silent_loopback'):return
            if key not in self.cfg[kind] and sum(k[0]==node for k in self.cfg[kind])>=16:return
            self.cfg[kind][key]=deepcopy(e)
            for g in self.groups:
                g['stat'].update(state='ok',message='')
                if kind=='can':g['stat']['tec'].pop(key,None)
            self.rebuild();return
        if t=='i2c_resp':
            if type(e.get('id')) is not int:return
            p=self.pending.get(e.get('id'))
            if p and p['target'][0]==node and type(e.get('ack')) is bool and valid_hex(e.get('hex')):
                await self.finish(e['id'],e['ack'],e['hex'])
            return
        if t in ('i2c_xfer','can_tx') and (not isinstance(e.get('port'),str) or len(e['port'])>32):return
        if t=='i2c_xfer':
            if (type(e.get('id')) is not int or type(e.get('addr')) is not int or not 0<=e['addr']<=127 or not valid_hex(e.get('wr')) or type(e.get('rd')) is not int or not 0<=e['rd']<=1024):return
            g=self.group('i2c',key)
            targets=[] if not g else [k for k in sorted(g['members']) if k!=key and k[0] in self.ready and self.cfg['i2c'][k]['addr']==e['addr']]
            if g:
                s=g['stat'];s['xfers']+=1
                if s['master'] not in (None,node) or any(p['group']['id']==g['id'] and p['source']!=key for p in self.pending.values()):
                    s.update(state='conflict',message='Bus I2C chỉ hỗ trợ một master');self.rebuild()
                s['master']=node
            if not g or node not in self.ready or (g['state'] in ('incomplete','conflict') or s['state']=='conflict') or len(targets)!=1:
                await self.send(node,dict(type='i2c_done',port=e['port'],id=e['id'],ack=False,hex=''))
                if g:
                    s['nacks']+=1
                    if g['state'] not in ('incomplete','conflict') and s['state']!='conflict':s.update(state='nack',message=f"Không có slave 0x{e['addr']:02X}")
                    self.log(g,{'from':node,'to':None,'addr':e['addr'],'wr':e['wr'],'rd':e['rd'],'hex':'','ack':False});self.rebuild()
                return
            self.serial+=1; req=self.serial
            self.pending[req]=dict(source=key,target=targets[0],event=deepcopy(e),group=g,timer=self.task(self.expire(req)))
            if not await self.send(targets[0][0],dict(type='i2c_req',port=targets[0][1],id=req,wr=e['wr'],rd=e['rd'])):await self.finish(req,False,'','nack')
        elif t=='can_tx':
            cfg=self.cfg['can'].get(key)
            if not cfg or cfg['mode']!='normal' or not valid_input(dict(e,type='can_rx')):return
            g=self.group('can',key); targets=[]; ack=False
            if g and g['state']!='incomplete' and node in self.ready:
                for k in sorted(g['members']):
                    c=self.cfg['can'][k]
                    if k[0]!=node and k[0] in self.ready and c['bitrate']==cfg['bitrate'] and c['mode'] in ('normal','silent'):
                        if await self.send(k[0],dict(e,type='can_rx',port=k[1])):
                            targets.append(k[0]);ack|=c['mode']=='normal'
            if not ack:await self.send(node,dict(type='can_err',port=e['port'],what='no_ack'))
            if g:
                s=g['stat'];s['frames']+=1;s['tec'][key]=max(0,s['tec'].get(key,0)+(-1 if ack else 8))
                s.update(state='ok' if ack else 'no_ack',message='' if ack else 'CAN không có ACK')
                self.log(g,{'from':node,'id':e['id'],'ext':e['ext'],'rtr':e['rtr'],'hex':e['hex'],'to':targets});self.rebuild()

    async def close(self):
        self.closed=True
        for t in list(self.tasks):t.cancel()
        await asyncio.gather(*self.tasks,return_exceptions=True);self.pending.clear()





