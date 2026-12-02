# U1a round 5 — remaining failures (Claude full run, 2026-11-29 02:59)

## Progress
- **Acceptance scripts, green:** F1 21/21, F1 combos 7/7, F2 16/16, F4 36/36, F5 17/17, F6 18/18, G1 19/19, G2 24/24.
- **UI tests, green:** all except F4-7b (FPS 28 vs 30, SwiftShader load; ignore), F6-6, F7 T4c (fails 3 runs in a row now).
- Claude already moved the acceptance scripts onto the new menus via `coordination/u1a_nav.py`: it opens `Dự án ▾` / `Công cụ ▾` / `Thao tác ⋯` / the right drawer when a button is hidden, and closes the drawer if it covers a click point.

## Remaining failures
Logs: `.agent_tmp/u1a_acc_*.txt`, `.agent_tmp/u1a_test_*.txt`.

### u1a_acc_f3_accept_final.txt
- [FAIL] Kéo servo/LCD/2 cân bằng chuột vào đúng điểm gắn -- {'sv': (True, {'object': 'o1', 'mount': 'mount_servo'}), 'lcd': (True, None), 'h1': (True, None), 'h2': (True, None)}
- [FAIL] Kéo vỏ bằng chuột: vỏ đổi vị trí, servo gắn trên vỏ đi theo trên màn hình, pos cục bộ không đổi -- {'obj': ('[725,0]', '[730,2]'), 'servoScreenShift': 14.899999999999864}
- [FAIL] Kéo LED vào mount_lcd đã có LCD: bị chặn, LCD giữ chỗ -- {'led': None}
- [FAIL] Ctrl+Z: vỏ trở lại cùng LCD + 2 cân đang gắn và board -- {'objs': 1, 'attached': 0, 'board': True}
- [FAIL] 2D: thấy vỏ (hình nhìn từ trên) và ghim trên các thứ đang gắn -- {'obj': True, 'pins': 1}

### u1a_acc_g3_accept_final.txt
- [FAIL] 6. Dán code 04_can_bus vào ba board, Run tất cả -> ESP32 in 'CAN 0x100 T=…', F446 đếm heartbeat 0x700 -- {"tabs": ["firmware.c", "stm32_1/firmware.c", "stm32_1/firmware.c"], "main": "main (F446): DHT22 PA0 -> CAN1 0x100 (500 kbit/s)\r\ngui 0x100 T=25.0\r\n", "esp32_1": "", "log": "Đang biên dịch và chạy 3 board…\n[main] Firmware running (nucleo_f446re).\n[stm32_1] Firmware running (nucleo_l476rg).\n[esp32_1] Firmware running (esp32_arduino)."}
- [FAIL] 6. Tab Bus hiện khung 0x100 và 0x700; link_status w1 kind can, ok, 3 node -- {"rows": [], "status": {"id": "w1", "kind": "can", "state": "bitrate_mismatch", "message": "esp32_1 TWAI 0 kbit/s ≠ main CAN1 500 kbit/s: bus thật sẽ đầy khung lỗi", "from": {"node": "main", "part": "can.0", "pin": "CANH", "port": null}, "to": {"node": "stm32_1", "part": "can.0", "pin": "CANH", "port": null}, "baud": [], "bytes": 0, "dropped": 0, "bus": {"id": "can-1", "nodes": [{"node": "esp32_1", "port": "TWAI", "bitrate": 0, "tec": 0}, {"node": "main", "port": "CAN1", "bitrate": 500000, "tec": 0}, {"node": "stm32_1", "port": "CAN1", "bitrate": 500000, "tec": 0}], "frames": 554}}}
- [FAIL] 7. ESP32 CAN.begin(250E3), Run board này -> dây ESP32 'bitrate_mismatch' có câu 'esp32_1 TWAI 250 kbit/s', ESP32 không nhận 0x100 -- {"status": {"id": "w3", "kind": "can", "state": "bitrate_mismatch", "message": "esp32_1 TWAI 0 kbit/s ≠ main CAN1 500 kbit/s: bus thật sẽ đầy khung lỗi", "from": {"node": "stm32_1", "part": "can.0", "pin": "CANH", "port": null}, "to": {"node": "esp32_1", "part": "can.0", "pin": "CANH", "port": null}, "baud": [], "bytes": 0, "dropped": 0, "bus": {"id": "can-1", "nodes": [{"node": "esp32_1", "port": "TWAI", "bitrate": 0, "tec": 0}, {"node": "main", "port": "CAN1", "bitrate": 500000, "tec": 0}, {"node": "stm32_1", "port": "CAN1", "bitrate"
- [FAIL] 7. Sửa lại 500 kbit/s -> dây ok -- {"id": "w3", "kind": "can", "state": "bitrate_mismatch", "message": "esp32_1 TWAI 0 kbit/s ≠ main CAN1 500 kbit/s: bus thật sẽ đầy khung lỗi", "from": {"node": "stm32_1", "part": "can.0", "pin": "CANH", "port": null}, "to": {"node": "esp32_1", "part": "can.0", "pin": "CANH", "port": null}, "baud": [], "bytes": 0, "dropped": 0, "bus": {"id": "can-1", "nodes": [{"node": "esp32_1", "port": "TWAI", "bitrate": 0, "tec": 0}, {"node": "main", "port": "CAN1", "bitrate": 500000, "tec": 0}, {"node": "stm32_1", "port": "CAN1", "bitrate": 500000, "tec": 0}], "frames": 947}}
- [FAIL] 8. F411 + transceiver CAN -> lỗi 'NUCLEO-F411RE … không có bộ CAN' hiện trên giao diện -- {"board": ["nucleo_f411re"], "xc": "pdtdg", "insts": [{"id": "pdtdg", "type": "can_xcvr", "slot": "can.0", "node": null}]}

### u1a_acc_g4_accept_final.txt
- [FAIL] 4. Stop hub (chuột phải) -> nhấn nút remote -> callback FAIL, last_fail 'hub đang dừng' trong bảng thuộc tính remote -- {"radio": null, "insp": " vàoIP: 192.168.4.12 · 0 socketNguồnNguồn cấpUSBPinAdapterTừ board khácĐiệnThông tin1 linh kiện của remote chưa vẽ dây nguồn; báo cáo giả định theo nhãn chân (VCC (5V) → 5V, còn lại → 3V3)Cách sửa: nối VCC của linh kiện vào 3V3 hoặc 5V của board✎ Viết code■ Stop board này🔌 Đấu dây↻ Xoay 90°Xóa board"}
- [FAIL] 4. Remote WiFi.setChannel(6) -> hub không nhận, FAIL, last_fail nêu kênh 1 và kênh 6 -- {"radio": {"node": "remote", "mac": "24:0A:C4:41:FF:E5", "on": true, "channel": 6, "peers": 2, "tx": 31, "rx": 0, "fail": 0, "last_fail": ""}}
- [FAIL] 4. Sai HUB_MAC -> cảnh báo runtime nêu MAC sai + MAC các board; nhấn nút -> FAIL 'không có board nào ở MAC …' -- {"warn": "remote gửi ESP-NOW tới 24:0A:C4:AA:BB:CC nhưng không board nào trong dự án có MAC này (MAC các board: hub 24:0A:C4:65:AC:F0, remote 24:0A:C4:41:FF:E5, sensor 24:0A:C4:2F:C0:3B)", "radio": {"node": "remote", "mac": "24:0A:C4:41:FF:E5", "on": true, "channel": 1, "peers": 2, "tx": 32, "rx": 16, "fail": 0, "last_fail": ""}}
- [FAIL] 5. Mã hóa: remote + hub cùng LMK -> hub nhận lệnh, callback OK -- {"hub": "0A:C4:41:FF:E5 (RSSI -40)\nNhan 5 byte tu 24:0A:C4:2F:C0:3B (RSSI -40)\nNhiet do tu sensor: 35.0 C\nNhan 3 byte tu 24:0A:C4:41:FF:E5 (RSSI -40)\nNhan 3 byte tu 24:0A:C4:41:FF:E5 (RSSI -40)\nNhan 5 byte tu 24:0A:C4:2F:C0:3B (RSSI -40)\nNhiet do tu sensor: 35.0 C\nNhan 3 byte tu 24:0A:C4:41:FF:E5 (RSSI -40)\n", "remote": "MAC remote: 24:0A:C4:41:FF:E5\r\nNhan nut -> gui lenh 1 (da xep hang)\nGui toi 24:0A:C4:65:AC:F0: OK\nMAC remote: 24:0A:C4:41:FF:E5\r\nMAC remote: 24:0A:C4:41:FF:E5\r\nMAC remote: 24:0A:C4:41:FF:E5\r\n", "radio": [{"node": "remote", "mac": "24:0A:C4:41:FF:E5", "on": true, "channel": 1, "p
- [FAIL] 5. Đổi LMK của hub -> hub không nhận, FAIL, last_fail 'khóa LMK … ≠ …' -- {"radio": {"node": "remote", "mac": "24:0A:C4:41:FF:E5", "on": true, "channel": 1, "peers": 2, "tx": 65, "rx": 33, "fail": 0, "last_fail": ""}}

### u1a_acc_h1_accept_final.txt
- [FAIL] 7. Xuất Markdown -> tải file bao_cao_kha_thi.md có kết luận, bảng nguồn, các mục, ghi chú ước lượng -- {"files": [], "md": ""}

### u1a_test_f6_parts.txt
- [FAIL] F6-6 Live Run 09_conveyor on foam plate (encoder->motor, SW reverse, keypad 512#->stepper 45° + 74HC595 + 2 screenshots) -- {"chosen": "09_conveyor/", "running": true, "motFwd": {"dir": 1, "duty": 128, "a1": 888.47, "a2": 1187.9, "deltaDeg": 299.4}, "motRev": {"dir": -1, "duty": 128}, "stepRes": {"widgetDeg": 0, "widgetPos": 0, "scene3dDeg": 0, "finalQ": 0, "seenQ": [0], "hasDone512": false}, "conveyorShotBytes": 244440, "kpStpShotBytes": 332713}

### u1a_test_f7_studio.txt
- [FAIL] T4c: 3D pin click-wiring DHT->PA0 from closed Inspector (0px shift, no fallback) & I2C1->LCD1602 + Button->PC13 -- shiftPx=0.00, {'dhtPin3d': 'PA0', 'dhtSlot': 'dht', 'lcdSlot': 'i2c.lcd1602', 'btnSlot': 'buttons.0'}

### u1a_acc_f7_accept_final.txt
- s2: `rectOf('#dht-temp-slider')` returns null.
  - The script clicks the DHT on the 3D bench **while firmware is running**, then expects the 3D popover (F2) or the inspector to show the temperature slider. The slider is probably hidden or under the drawer.
  - See `coordination/f7_accept_final.py` lines 436–450.

## Hints
- **G3 6/7:** `TWAI 0 kbit/s`. The ESP32 TWAI bitrate is read as 0. Pasted code tabs show `stm32_1/firmware.c` twice, so code may have been pasted into the wrong board. Check that double-clicking a board body selects that node's file in the U1a Code drawer (`paste_code` in `coordination/g4_accept_final.py` and g2/g3).
- **G4 4/5:** stop hub via right-click; the radio status for the remote is missing or stale. Same suspect: code pasted into the wrong node, or the right-click context menu (Stop) is not reachable.
- **G3 8:** F411 + CAN transceiver must show the error `NUCLEO-F411RE … không có bộ CAN` in the UI (status bar / log).
- **H1 7:** "Xuất Markdown" in the feasibility report must download `bao_cao_kha_thi.md`.
- **F3:** 3D drag of LCD / HX711 onto the case mount points no longer attaches (`None`). LED onto an occupied mount is not blocked. Ctrl+Z after delete does not restore attachments. 2D shows 1 pin instead of 4.

## Rules
- Classify each failure as **app bug** (fix web-ui code) or **script** (describe exactly what Claude must change; do not edit `coordination/`).
- Do not run UI tests (Claude runs them). Do not weaken tests.
- Write the "Round 5" section in `web-ui/REVIEW_U1A_REPORT.md`.
