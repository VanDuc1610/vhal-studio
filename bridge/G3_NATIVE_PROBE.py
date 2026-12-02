"""Post-regression evidence from native G3 serial outputs."""
import json
import queue
import threading
import time
from fastapi.testclient import TestClient
from bridge.server import create_app
from bridge import projects
from bridge.boards import ROOT

results={}
for example in ('03_i2c_slave','04_can_bus'):
    folder=ROOT/'c-runtime/examples_multi'/example
    files=[dict(path=p.relative_to(folder).as_posix(),content=p.read_text(encoding='utf-8')) for p in folder.rglob('*') if p.is_file() and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]
    info=projects.system(files)
    q=queue.Queue();uart={n['id']:'' for n in info['nodes']}
    app=create_app(warm_pool=False)
    with TestClient(app) as http:
        with http.websocket_connect('/ws') as ws:
            def reader():
                try:
                    while True:q.put(ws.receive_json())
                except Exception:pass
            thread=threading.Thread(target=reader,daemon=True);thread.start()
            for n in reversed(info['nodes']):
                r=http.post('/api/run',json=dict(files=files,node=n['id'],board=n['board']))
                assert r.json()['ok'],r.text
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                e=q.get(timeout=max(.01,deadline-time.monotonic()))
                assert e.get('state')!='error',e
                if e['type']=='uart_tx' and e.get('node') in uart:uart[e['node']]=(uart[e['node']]+e.get('text',''))[-8192:]
                if example=='03_i2c_slave' and 'doc 0x42:' in uart['main']:break
                if example=='04_can_bus' and 'heartbeat ' in uart['main'] and 'nhan T=' in uart['nucleo_2']:break
            else:raise AssertionError(uart)
            results[example]=dict(uart=uart,links=app.state.link_router.snapshot())
            assert http.post('/api/stop').json()['ok']
        thread.join(5);assert not thread.is_alive()
print(json.dumps(results,ensure_ascii=False,indent=2))
