# U1a regression round 2 — failures (Claude, 2026-11-28 21:5x)

Green: u1a 11/11, ui_check 61/61, E2 E3 E4 F1 F2 F3 F5 F6.
Logs: .agent_tmp/u1a_test_*.txt. F4-7b FPS=13 may be machine load; check last.

## u1a_test_f4_workbench.txt
- [FAIL] F4-7b: Performance (30 plates + Final + feeder >= 30 FPS SwiftShader & idle frozen) -- fps=13 (17 frames/1.2s) objs=31 plates=30 meshes=453 idleDelta=0

## u1a_test_f7_studio.txt
- [FAIL] T6a: Reload opens clean empty table with 'Mở gần đây' enabled -- {'isEmpty': True, 'hintVisible': True, 'recentDisabled': True}
- [FAIL] T6b: 'Mở -> Mở gần đây' restores exact board, 3 parts, foam panel & code -- {'boardId': '', 'instTypes': [], 'objCount': 0, 'codeHasDht': False}

## u1a_test_g1_multiboard.txt
- [FAIL] G1-4 Stop ESP32 (right-click) leaves F446 running; Run ESP32 restarts cleanly -- stopped=False f446_live=True restarted=True
- [FAIL] G1-8 Single-board F7 project saves byte-for-byte identical (no system.json, schema 1) -- files=['firmware.c', 'scene.json', 'vhal.json'] vhal_eq=True scene_eq=False

## u1a_test_g2_links.txt
- [FAIL] G-G2-1: Wiring UART first then GND last clears 'Thiếu dây GND' from #status-detail & #compiler-log -- before=False, after={'sd': '', 'cl': 'Hệ thống nhiều board và dây nối hợp lệ.', 'pillHidden': True, 'hasWarnCls': False}
- [FAIL] G2-1: Wire 4 links via real 3D clicks (PA9->GPIO16, GPIO17->PA10, GND->GND, PB0->GPIO27), Inspector, 2D, Wiring tab & via drag -- {"clicks": [true, true, true, true], "nSys": 2, "kinds": ["signal", "gnd"], "insp": {"open": true, "sel": "w1", "body": "Đầu A: NUCLEO-F446RE (STM32F446RE, 180 MHz) (main)PB0 · A3Đầu B: ESP32 DevKit · Arduino (esp32_1)GPIO27 · GPIOLoại dây: Tín hiệuMàu cápXóa dây"}, "svgLinks": 2, "wiring": {"hasSection": true, "heading": "Dây giữa các bo
- [FAIL] G2-8a: Export ZIP -> reload -> open ZIP restores exact 4 links & via curve -- z_names=['esp32_1/firmware.ino', 'esp32_1/vhal.json', 'firmware.c', 'scene.json', 'system.json', 'vhal.json'], z_scene_links=[{'id': 'w1', 'via': [[20, -46]]}], corrupt=None, restored=[]
- [FAIL] G2-3: Baud mismatch (ESP32 9600 -> warning & message; 115200 -> clears) -- bad=None, cleared=True

## u1a_test_g3_bus.txt
- [FAIL] G3-UI-2b: Real-mouse CANH->CANH & CANL->CANL creates system links with part refs -- links=[]
- [FAIL] G3-UI-3: Bus tab controls + Pause/Resume + __vhalBus.items hook work -- bus_dom={'visible': False, 'hasSelect': True, 'hasNodeFilter': True, 'hasAddrFilter': True, 'hasClearBtn': True, 'pausedText': '⏸ Tạm dừng', 'hookItemsIsArray': True}, paused_label='⏸ Tạm dừng'
- [FAIL] G3-UI-4: Link Inspector displays I2C roles from /api/boards -> i2cs -- nodes=['main', 'stm32_1', 'stm32_2', 'esp32_1']
- [FAIL] G3-2: I2C wrong addr -> NACK + filter + Pause + Clear -- ed=True, nack=False, paused=659/662, afterClear=663
- [FAIL] G3-3: Wiring SDA (PB9) -> SCL (GPIO22) reports verbatim error 'SDA nối SCL' & locks Run -- err=None, run_disabled=False
- [FAIL] G3-5: CAN bitrate mismatch displays verbatim warning (250 vs 500 kbit/s) -- bm=None

## u1a_test_g4_wireless.txt
- [FAIL] G4b-3: Publish lab/fan/cmd=OFF via UI publish form -> fan relay opens (client=ui) -- fanOff=None
- [FAIL] G4b-4: Wi-Fi config 3-char error from system().errors & changed AP password -> board reports wrong_pass -- err3=None, wp=None, icon={'x': 522.3, 'y': 312.1, 'visible': True, 'state': 'connected'}
- [FAIL] G4b-5: Empty AP default notice, 1-step Undo, & ZIP round-trip keeps system.json -> wifi -- notice='Nhận mọi SSID (mặc định)', afterDel=True, afterUndo={'aps': [{'ssid': 'PhongLab', 'password': '12345678', 'channel': 6, 'internet': False}]}, restored={'aps': [{'ssid': 'PhongLab', 'password': '12345678', 'channel': 6, 'internet': False}]}

## u1a_test_h1_power.txt
- [FAIL] H1-1b: HC-SR04 VCC->5V + ECHO PA4 -> status, overvolt_pin danger, 3D/2D red badge, Inspector why/fix -- status='Firmware stopped.', badge3d={'x': 906.8, 'y': 338.2, 'visible': True, 'level': 'danger'}, badge2d=True, insp='ĐiệnĐường nguồn: 5V · 15 mA · giả địnhNguy hiểmECHO của Cảm biến siêu âm HC-SR04 (5 V) vào PA4 của main: PA4 không chịu 5 VVì sao: PA4 là ch'
- [FAIL] H1-1c: ECHO->PA8 (FT) clears danger badge, keeps info FT in Inspector -- ft=None, badge={'x': 906.8, 'y': 338.2, 'visible': True, 'level': 'danger'}
- [FAIL] H1-3a: ESP32 power inputs, Li-ion 1S->3V3 danger, 4xAA->5V battery_life, 1-step Undo/Redo -- hasSrc=True, dbg={'selectedBoard': True, 'selectedInst': None, 'boardId': 'nucleo_f446re', 'hasPowerProf': True}, b_pos={'x': 597.9, 'y': 409.6, 'visible': True}, pins=['VIN', 'E5V', '3V3'], before={'source': 'battery', 'pin': '3V3', 'battery': {'kind': 'aa4', 'mah': 2000}}, undo={'source': 'battery', 'pin': '3V3', 'battery': {'kind': 'liion1s', 'mah': 2000}}, redo={'source': 'battery', 'pin': '3V
- [FAIL] H1-3b: ZIP export & reload preserves vhal.json -> power & scene.json power wires -- restored={'power': {'source': 'battery', 'pin': '3V3', 'battery': {'kind': 'aa4', 'mah': 2000}}, 'wires': [{'inst': 'p3sf5', 'role': 'vcc', 'color': '#ef4444', 'to': '3V3'}]}, dbg=None
- [FAIL] H1-6: Feasibility report verdict=fail, estimate_note, Export MD, Print HTML, click item selects part -- verdict=, mdLen=0, print={'called': False, 'len': 0, 'hasTitle': False}, afterClick={'modalHidden': True, 'selectedId': None, 'selectedSlot': None, 'inspOpen': False}

