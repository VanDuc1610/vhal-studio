"""G2 bridge acceptance against compiled F446/ESP32 firmware, without skips."""
from copy import deepcopy
import json
import queue
import re
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server
from bridge.boards import ROOT, load_manifest
from bridge.links import EMULATOR_LINK_ERROR
from bridge.runner import validate_input


@pytest.fixture
def harness():
    folder = ROOT / "c-runtime/examples_multi/02_uart_link"
    files = [{"path":p.relative_to(folder).as_posix(), "content":p.read_text(encoding="utf-8")}
             for p in folder.rglob("*") if p.is_file()
             and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]
    # Read the external pin at firmware startup to verify pre-sync replay.
    for f in files:
        if f["path"].endswith(".ino"):
            f["content"] = f["content"].replace('  Serial.println("esp32_1',
                '  Serial.print("INITIAL "); Serial.println(digitalRead(ALARM_PIN));\n  Serial.println("esp32_1')
    app = server.create_app(warm_pool=False)
    messages = queue.Queue()
    history = []
    with TestClient(app) as http:
        with http.websocket_connect("/ws") as ws:
            def read():
                try:
                    while True:
                        event = ws.receive_json()
                        item = (time.monotonic(), event)
                        history.append(item)
                        messages.put(item)
                except Exception:
                    pass  # WS closes with the fixture; never leaves a server process.
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            h = SimpleNamespace(app=app, http=http, ws=ws, files=files,
                                messages=messages, history=history, marker=0)
            try:
                yield h
            finally:
                assert http.post("/api/stop").json()["ok"]
        reader.join(5)
        assert not reader.is_alive(), "websocket reader did not stop"


def wait(h, predicate, timeout=15):
    deadline = time.monotonic()+timeout
    for stamp,event in list(h.history):
        if stamp>=h.marker and predicate(event):
            return event
    while time.monotonic() < deadline:
        try:
            stamp, event = h.messages.get(timeout=max(.01, deadline-time.monotonic()))
        except queue.Empty:
            break
        if stamp<h.marker:
            continue
        assert event.get("state") != "error", event
        if predicate(event):
            return event
    pytest.fail(f"Expected event missing; links={h.app.state.link_router.snapshot()}; tail={h.history[-12:]}")


def serial(h, node, text, timeout=15):
    output = ""
    def matches(e):
        nonlocal output
        output = "".join(e.get("text", "") for stamp,e in list(h.history)
                         if stamp>=h.marker and e.get("node")==node and e["type"]=="uart_tx")
        return text in output
    wait(h, matches, timeout)
    return output


def run(h, node, files=None, engine="native"):
    files = h.files if files is None else files
    h.marker = time.monotonic()
    response = h.http.post("/api/run", json=dict(files=files, node=node,
        board="nucleo_f446re" if node == "main" else "esp32_arduino", engine=engine))
    assert response.json()["ok"], response.text
    wait(h, lambda e:e.get("node")==node and e["type"]=="ready", 45)


def start(h):
    # Start RX first: like t_g2_native(), reception is ready before bulk TX.
    run(h, "esp32_1")
    run(h, "main")


def state(h, wire="w1"):
    return next(w for w in h.app.state.link_router.snapshot()["links"] if w["id"]==wire)


def changed(h, old, new):
    files = deepcopy(h.files)
    f = next(f for f in files if f["path"].endswith(".ino"))
    assert old in f["content"]
    f["content"] = f["content"].replace(old, new)
    return files


def test_real_example_duplex_gpio_servo_and_node_env(harness):
    h = harness
    info = projects.system(h.files)
    assert info["ok"], info
    assert all(n["env"] == projects.runtime().node_env(h.files, n["id"]) for n in info["nodes"])
    start(h)
    serial(h, "main", "nhan ACK")
    h.ws.send_json({"type":"dht", "node":"main", "temp":31500, "hum":50000})
    serial(h, "esp32_1", "T=31.5")
    wait(h, lambda e:e["type"]=="servo" and e.get("node")=="esp32_1" and abs(e["us"]-1500)<=20)
    serial(h, "esp32_1", "BAO DONG 1")
    # The same output level is reported repeatedly: it must not create edges.
    serial(h, "esp32_1", "T=31.5")
    output = "".join(e.get("text", "") for _,e in h.history if e.get("node")=="esp32_1" and e["type"]=="uart_tx")
    assert "BAO DONG 2" not in output
    assert state(h)["state"]=="ok" and state(h)["bytes"]>0
    assert state(h,"w2")["bytes"]>0
    assert any(e["type"]=="gpio" and e.get("node")=="main" for _,e in h.history)
    for _,e in h.history:
        if e["type"] in ("uart_cfg", "link_tx", "pin"):
            assert e["node"] in ("main", "esp32_1")


@pytest.mark.parametrize("config,description", [("9600, SERIAL_8N1", "9600 8N1"),
                                                   ("115200, SERIAL_7E1", "115200 7E1")])
def test_real_mismatch_no_delivery_and_recovery(harness, config, description):
    h = harness
    bad = changed(h, "115200, SERIAL_8N1", config)
    run(h,"esp32_1",bad)
    run(h,"main",bad)
    wait(h, lambda e:e["type"]=="link_status" and any(w["id"]=="w1" and w["dropped"]>0 for w in e["links"]))
    s = state(h)
    assert s["state"]=="baud_mismatch" and s["bytes"]==0
    assert s["message"]==f"main USART1 115200 8N1 ≠ esp32_1 UART2 {description}: mạch thật sẽ nhận sai ký tự"
    serial(h,"main","gui T=")
    assert not any("T=" in e.get("text","") for _,e in h.history if e.get("node")=="esp32_1" and e["type"]=="uart_tx")
    run(h,"esp32_1")
    serial(h,"main","nhan ACK")
    assert state(h)["state"]=="ok" and state(h)["bytes"]>0


def test_real_gpio_conflict_then_input_recovery(harness):
    h = harness
    conflict = changed(h, "pinMode(ALARM_PIN, INPUT);", "pinMode(ALARM_PIN, OUTPUT); digitalWrite(ALARM_PIN, HIGH);")
    run(h,"esp32_1",conflict)
    run(h,"main",conflict)
    wait(h, lambda e:e["type"]=="link_status" and any(w["id"]=="w4" and w["state"]=="conflict" for w in e["links"]))
    assert state(h,"w4")["message"]=="hai ngõ ra nối nhau: chập khi mức khác nhau"
    assert ("esp32_1","GPIO27") not in h.app.state.link_router.delivered
    run(h,"esp32_1")
    h.ws.send_json({"type":"dht", "node":"main", "temp":31500, "hum":50000})
    serial(h,"esp32_1","BAO DONG 1")
    assert state(h,"w4")["state"]=="ok"


def test_real_stopped_uart_drop_gpio_cache_and_restart(harness):
    h = harness
    run(h,"main")
    serial(h,"main","gui T=")
    assert state(h)["dropped"]>0
    run(h,"esp32_1")
    serial(h,"main","nhan ACK")
    assert h.http.post("/api/stop",json={"node":"esp32_1"}).json()["ok"]
    dropped = state(h)["dropped"]
    h.ws.send_json({"type":"dht", "node":"main", "temp":31500, "hum":50000})
    serial(h,"main","gui T=31.5")
    assert state(h)["dropped"]>dropped
    assert state(h)["state"]=="stopped"
    assert h.app.state.link_router.pending["w4","esp32_1","GPIO27"]==1
    run(h,"esp32_1")
    serial(h,"esp32_1","INITIAL 1")
    serial(h,"main","nhan ACK")
    assert state(h)["state"]=="ok"


def test_real_ground_warning_topology_and_browser_input(harness):
    h = harness
    start(h)
    serial(h,"main","nhan ACK")
    files = deepcopy(h.files)
    meta = next(f for f in files if f["path"]=="system.json")
    system = json.loads(meta["content"])
    system["links"] = [w for w in system["links"] if w["id"]!="w3"]
    meta["content"] = json.dumps(system)
    assert h.http.post("/api/project/analyze",json={"files":files}).json()["ok"]
    assert state(h)["state"]=="no_gnd"
    assert state(h)["message"] in projects.system(files)["warnings"]
    serial(h,"main","nhan ACK")
    assert validate_input({"type":"link_rx","port":"UART2","hex":"ff"}) is None
    assert validate_input({"type":"pin","pin":"GPIO27","val":1}) is None
    system["links"] = []
    meta["content"] = json.dumps(system)
    assert h.http.post("/api/project/analyze",json={"files":files}).json()["ok"]
    wait(h, lambda e:e["type"]=="link_status" and e["links"]==[])
    assert h.app.state.link_router.snapshot()["links"]==[]


def test_real_emulator_rejection_and_unlinked_node(harness):
    h = harness
    for endpoint in ("run","grade"):
        response = h.http.post("/api/"+endpoint,json=dict(files=h.files,node="main",board="nucleo_f446re",engine="emulator",lab="lab01_blink"))
        assert response.status_code==409 and response.json()=={"ok":False,"error":EMULATOR_LINK_ERROR}
    files = deepcopy(h.files)
    meta = next(f for f in files if f["path"]=="system.json")
    system = json.loads(meta["content"])
    system["links"] = []
    meta["content"] = json.dumps(system)
    run(h,"main",files,"emulator")


def test_real_bulk_binary_order_and_status_rate(harness):
    h = harness
    files = deepcopy(h.files)
    main = next(f for f in files if f["path"]=="main.c")
    main["content"] = main["content"].replace("uint32_t next = HAL_GetTick();", """
    uint8_t block[256];
    for (int i=0;i<256;i++) block[i]=(uint8_t)i;
    for (int i=0;i<32;i++) {
        HAL_UART_Transmit(&huart1, block, sizeof block, 100);
        HAL_Delay(30);
    }
    uint32_t next = HAL_GetTick();
    """)
    esp = next(f for f in files if f["path"].endswith(".ino"))
    esp["content"] = esp["content"].split("void loop() {")[0]+"""
void loop() {
  static unsigned received=0, errors=0;
  static bool reported=false;
  while (Serial2.available()) {
    int b=Serial2.read();
    if(received<8192) { if(b!=(int)(received%256)) errors++; received++; }
  }
  if(received==8192 && !reported) {
    reported=true;
    Serial.print("BULK "); Serial.print(received); Serial.print(" ERR "); Serial.println(errors);
    Serial2.println("ACK 99");
  }
  delay(1);
}
"""
    run(h,"esp32_1",files)
    run(h,"main",files)
    serial(h,"esp32_1","BULK 8192 ERR 0")
    serial(h,"main","nhan ACK 99")
    packets = [e for _,e in h.history if e["type"]=="link_tx" and e["node"]=="main"]
    data = b"".join(bytes.fromhex(e["hex"]) for e in packets)
    assert data[:8192]==bytes(range(256))*32
    assert all(len(e["hex"])<=512 for e in packets)
    assert state(h)["bytes"]>=8192
    updates = [t for t,e in h.history if e["type"]=="link_status"]
    # WS reader scheduling can group arrivals; any one-second window has at
    # most five changes plus one update on the window boundary.
    assert all(sum(t<=other<t+1 for other in updates)<=6 for t in updates)
    assert len(updates)>=2


def test_boards_forward_real_uarts(harness):
    boards = harness.http.get("/api/boards").json()
    original = {b["id"]:b.get("uarts") for b in load_manifest(ROOT)["boards"]}
    assert all(b.get("uarts")==original[b["id"]] for b in boards)
    assert next(b for b in boards if b["id"]=="nucleo_f446re")["uarts"]["USART1"]["tx"][0]=="PA9"

