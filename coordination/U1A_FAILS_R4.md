# U1a round 4 — Claude acceptance (`coordination/*_accept_final.py`)

UI tests: all green except F4-7b (FPS, may be load) and F7 T4c (intermittent).
Acceptance scripts now open `?view=3d`. Results:
- green: F1 21/21, F1 combos 7/7, F5 17/17, G2 24/24
- red: F2 5, F3 6, F4 7, F6 3, F7 1, G1 1, G3 7, G4 4, H1 12

Logs: `.agent_tmp/u1a_acc_*.txt`. Screenshots: `.agent_tmp/u1a_acc/*.png`.

## Root cause #1 (confirmed by Claude in a real browser): fit ignores the right drawer
- `#studio-right-drawer` is `position:absolute`, 360 px wide, and overlays `#studio-stage` / `#workbench-3d`, which keeps the full 1126 px at 1366 px.
  - This is fine on its own: it keeps "0 px shift" for F7 T4c.
- **But** `scene3d.fitToContent()` (and the 2D fit) frame content over the full canvas width.
  - So parts on the right end up *under the drawer*.
  - F2: both HX711 cards sit behind the drawer. Clicks land on `#inspector-body`, and the HX711s stay drafts.
- **Fix:** when the drawer is open, frame content into the visible region (stage width minus drawer overlap) for 3D (perspective + ortho) and 2D. Use e.g. `camera.setViewOffset`, or shift the target and enlarge the distance.
  - Keep 0 px canvas shift when the drawer opens or closes (do not resize the canvas).
  - `screenPos()` should report `visible:false` for points hidden under the drawer.
- Likely also explains several failures in F3, F4, F6 and G3 below. Check each after the fix.

## Other failures (check after #1)

### u1a_acc_f2_accept_final.txt
- [FAIL] vhal.json đúng mạch Final (chân; I2C1_ALT chọn theo PB7/PB6; DS3231 theo bus) -- {"got": {"leds": ["PA5", "PA1"], "servo": ["PA0"], "buttons": ["PC13"], "hx711": [], "i2c": {"bus": "I2C1_ALT", "lcd1602": 39, "ds3231": 104}}, "drafts": ["hx711", "hx711"]}
- [FAIL] Cân 120 g -> servo 1000 µs; LCD có chữ -- {'fw': 'running', 'clock': '2026-11-22 08:00:13', 'lcd': ['08:00:14 F:   0', ''], 'servo': 1500, 'pump': 1, 'serial': 'F:0,W:0 | F:0,W:0', 'uart': 'USART2 · ST-LINK VCP (PA2/PA3)'}
- [FAIL] Click dây SCK cân A + Delete -> A về nháp (giữ DT), B thành hx711.0, widget kênh 0 = 50 g -- {'aSlot': None, 'aDraft': {}, 'bSlot': None, 'hx': [], 'w0': '500.0', 'wire': {'x': 0, 'y': 0, 'visible': False}}
- [FAIL] Run lại: kênh 0 nhận 50 g của B, không nhận 500 g của A -- []
- [FAIL] Ctrl+Z sau khi tháo dây -> 2 cân về như cũ -- {'a': None, 'b': None, 'hx': []}

### u1a_acc_f3_accept_final.txt
- [FAIL] Dựng mạch Final bằng click chân trên cảnh 3D (như F2) -- ([True, True, True, True, True, True, True, True, True, True, True, True], {'leds': ['PA5', 'PA1'], 'servo': ['PA0'], 'buttons': ['PC13'], 'hx711': [], 'i2c': {'bus': 'I2C1_ALT', 'lcd1602': 39, 'ds3231': 104}})
- [FAIL] Cân 120 g: servo 1000 µs -> cửa xả 0°; LCD có chữ -- {'servo': 1500, 'deg': -45, 'lcd': ['08:00:14 F:   0', '']}
- [FAIL] Stop: cửa giữ góc cuối -- -45
- [FAIL] Chuột phải servo -> 'Gỡ khỏi vỏ': gỡ ra, giữ vị trí X/Z thế giới (≤ 1 mm), hạ xuống mặt bàn -- {'menu': None, 'attach': {'object': 'o1', 'mount': 'mount_servo'}, 'before': [755, 148.65, 81.1], 'after': [755, 148.65, 81.1]}
- [FAIL] Click vỏ + Delete: vỏ bị xóa, 8 linh kiện còn nguyên và được gỡ ra -- {'objs': 1, 'insts': 7, 'attached': 4, 'board': True}
- [FAIL] Ctrl+Z: vỏ trở lại cùng LCD + 2 cân đang gắn và board -- {'objs': 1, 'attached': 4, 'board': True}

### u1a_acc_f4_accept_final.txt
- [FAIL] 2. Kéo thanh tới đầu trục servo -> gắn {inst: servo, mount: 'horn'} -- null
- [FAIL] 2. Run barie: 15 cm -> hornDeg 180°, thanh quay 90° (worldPose); 100 cm -> 90°, thanh về chỗ cũ -- {"running": true, "d0": 88.56, "d1": 180, "d2": 88.56, "rot_open": 0.0, "rot_close": 0.0}
- [FAIL] 3. Kéo 4 vách đứng lên mép mặt trên của đáy (cạnh trái/phải bấm R xoay 90°) -- {"front": [true, true, {"object": "o1", "at": [0, 5, 98], "normal": [0, 1, 0], "spin": 0}], "back": [true, true, {"object": "o1", "at": [0, 5, -97], "normal": [0, 1, 0], "spin": 0}], "left": [true, true, {"object": "o1", "at": [-148, 5, 0], "normal": [0, 1, 0], "spin": 90}], "right": [true, 
- [FAIL] 3. Kéo đáy: cả hộp (4 vách, Nucleo, LCD tầng 3) đi theo -- {"d": [-106, 0, 53], "follow": {"('object', 'o2')": true, "('object', 'o3')": true, "('object', 'o4')": true, "('object', 'o5')": false, "('board', None)": true, "('inst', 'pawc4')": true}}
- [FAIL] 5. Kéo vỏ feeder lên tấm fomex 420×400 (vật thể gắn lên vật thể) -- null
- [FAIL] 5. Final chạy với feeder trên tấm: cửa xả -45° rồi 0° -- {"running": true, "deg": -45, "deg2": null}
- [FAIL] 5b. 7 linh kiện chỉ hình (breadboard, 3 điện trở, Arduino Uno, A4988, NEMA17) kéo lên tấm fomex -- {"o2": [true, true, {"object": "o1", "at": [-60, 5, -40], "normal": [0, 1, 0], "spin": 0}], "o3": [true, true, {"object": "o1", "at": [-100, 5, 60], "normal": [0, 1, 0], "spin": 0}], "o4": [true, false, null], "o5": [true, false, null], "o6": [true, false, null], "o7": [true, fal

### u1a_acc_f5_accept_final.txt

### u1a_acc_f6_accept_final.txt
- [FAIL] 1. Nối 21 dây bằng click chân 3D: vhal.json đúng dạng 21.2 cho cả 5 linh kiện -- {"miss": [], "wiring": {"motors": [{"in1": "PB4", "in2": "PB5", "en": "PA8"}], "steppers": [{"in1": "PB12", "in2": "PB13", "in3": "PB14", "in4": "PB15"}], "sr595": [{"ds": "PA7", "shcp": "PA6", "stcp": "PC4"}], "encoders": [{"clk": "PA0", "dt": "PA1", "sw": "PA4"}], "keypad": null}}
- [FAIL] 1. Click phím 3D 5,1,2,#: stepper 512 nửa bước (45°), trục 3D theo; 8 LED 595 sáng dần tới FF -- {"keys": [true, true, true, true], "done": false, "stepper": {"pos": 0, "deg": 0}, "deg3d": 0, "q": [0]}
- [FAIL] 5. Keypad: giữ 2 phím cùng hàng (1 + 2, bàn phím máy tính) -> quét đọc được cả hai; nhả -> trống -- "ELEC ready\r\nHELD A\r\nDONE A\r\nHELD -\r\nHELD B\r\nDONE B\r\nHELD -\r\nENC 1\r\nENC 2\r\nENC 3\r\nHELD 1\r\nHELD 12\r\n"

### u1a_acc_f7_accept_final.txt
- [FAIL] 7. Mẫu & bài tập -> lab09: hiện tab Bài tập; dán lời giải, bấm Chấm bài -> 10/10 -- {"tab": true, "board": "nucleo_f446re", "sol": ["nucleo.c"], "summary": "Sẵn sàng chấm: Lab 09 — Khóa cửa mật mã0 / 10 đ", "dialogs": ["Mở ví dụ \"09_conveyor/\"? Thay đổi chưa lưu trên bàn hiện tại sẽ bị thay thế.", "Mở bài tập \"Lab 09 — Khóa 

### u1a_acc_g1_accept_final.txt
- [FAIL] 5. Serial 'Tất cả' có dòng của cả hai board kèm tiền tố tên; chọn esp32_1 rồi gửi -> uart_rx có node esp32_1 -- {"opts": [{"v": "__all__", "t": "Tất cả"}, {"v": "main", "t": "NUCLEO-F446RE (STM32F446RE, 180 MHz) (main)"}, {"v": "esp32_1", "t": "ESP32 DevKit · Arduino (esp32_1)"}], "prefix": {"NUCLEO-F446RE (STM32F446RE, 180 MHz)": true, "ESP32 DevKit · Arduino":

### u1a_acc_g3_accept_final.txt
- [FAIL] 2. Kéo thanh trượt biến trở ESP32 bằng chuột (80% rồi 20%) -> giá trị trên LCD của main đổi theo (cao rồi thấp) -- {"slider": null, "vals": [[null, 0], [null, 0]], "lcd": ["I2C master F446", "POT:    0"], "main": "main (F446): I2C1 PB8/PB9 -> LCD @0x27 + ESP32 slave @0x42\r\nI2C loi: 0x42 khong tra loi (NACK)\r\ndoc 0x42: 0\r\n", "adc_tx": []}
- [FAIL] 5. Bàn mới: F446 + L476 + ESP32 (kéo từ bảng) -- [["main", "nucleo_f446re"], ["esp32_1", "esp32_arduino"], ["stm32_1", "nucleo_l476rg"], ["esp32_2", "esp32_arduino"]]
- [FAIL] 5. Mỗi board một SN65HVD230, TXD/RXD nối chân CAN (PA12/PA11, GPIO5/GPIO4) -> vhal.json wiring.can; DHT PA0, servo L476 PA0 -- {"xc": {"main": "pk65k", "esp32_1": "pga3x", "stm32_1": "psng9", "esp32_2": "p0xwb"}, "wires": {"main": [true, true], "esp32_1": [true, true], "stm32_1": [true, true], "esp32_2": [true, true], "dht": true, "servo": false}, "can": {"main": [{"chip": "sn65hvd23
- ValueError: too many values to unpack (expected 3, got 4)
- ValueError: too many values to unpack (expected 3, got 4)
- [FAIL] s5: lỗi script -- ""
- ValueError: too many values to unpack (expected 3, got 4)
- [FAIL] s6: lỗi script -- ""
- [FAIL] s7: lỗi script -- ""
- [FAIL] 8. F411 + transceiver CAN -> lỗi 'NUCLEO-F411RE … không có bộ CAN' hiện trên giao diện -- {"board": ["nucleo_f446re", "nucleo_l476rg", "nucleo_f411re"], "xc": "palqy", "insts": [{"id": "dht0", "type": "dht", "slot": "dht", "node": "main"}, {"id": "can0", "type": "can_xcvr", "slot": "can.0", "node": "main"}, {"id": "can1", "type": "can_xcvr", "slot": "can.0", "node": "nucleo_2"}

### u1a_acc_g4_accept_final.txt
- [FAIL] 1. Bàn trống 2 ESP32 -> MAC khác nhau trong bảng thuộc tính; nút chép ra '{0x24, …}' và '24:0A:…' -- {"sys": {"main": "24:0A:C4:B2:8B:7A", "esp32_1": "24:0A:C4:6F:DF:EE"}, "code": null, "txt": null}
- [FAIL] 7. Ví dụ 06 từ menu, Run -> 3 board vào PhongLab 192.168.4.11/12/13; bảng thuộc tính display ghi 'PhongLab' + IP -- {"ips": {"sensor": "192.168.4.11", "fan": "192.168.4.12", "display": "192.168.4.13"}, "insp": "iện vào 3V3 hoặc 5V của boardThông tin5V của hub (USB, 500 mA): điển hình 339 mA, đỉnh 779 mA — lúc servo/động cơ khởi động có thể làm boa
- [FAIL] 9. Stop display -> fan GET lỗi (không kết nối được) -- "y: 200 co trang\nGET display: 200 co trang\nUDP tu 192.168.4.13: hello from display\nGET display: 200 co trang\nGET display: 200 co trang\nUDP tu 192.168.4.13: hello from display\nGET display: 200 co trang\n"
- [FAIL] 9. Run lại display -> cùng IP 192.168.4.13, fan GET lại được 200 -- {"ip": "192.168.4.13"}

### u1a_acc_h1_accept_final.txt
- TypeError: 'NoneType' object is not subscriptable
- [FAIL] s1: lỗi script -- ""
- TypeError: 'NoneType' object is not subscriptable
- [FAIL] s2: lỗi script -- ""
- [FAIL] 4. Bảng thuộc tính board ESP32 -> Nguồn: USB/Pin/Adapter/Từ board khác; chân cắm chỉ 5V, 3V3; Li-ion 1S vào 3V3 -> danger 'vượt 3,6 V' -- {"opts": ["usb", "battery", "adapter", "link"], "pins": [], "item": null}
- [FAIL] 4. 4×AA vào 5V -> hết danger, có battery_life (giờ); vhal.json → power ghi đúng -- {"item": null, "power": null}
- [FAIL] 4. Ctrl+Z một bước -> chân về 3V3; Ctrl+Y -> lại 5V -- {"undo": null, "redo": null}
- [FAIL] 4. Run -> power_status có pin: giờ còn lại theo dòng đo, mAh đã dùng tăng; tab Nguồn hiện pin -- {"bat": null, "bat2": null, "box": ""}
- TypeError: 'NoneType' object is not subscriptable
- [FAIL] s5: lỗi script -- ""
- TypeError: 'NoneType' object is not subscriptable
- [FAIL] s6: lỗi script -- ""
- [FAIL] 7. Mở ví dụ 11_h1_battery từ menu, nút Báo cáo khả thi -> 'Sẽ lỗi', có overvolt_supply, battery_life, câu ước lượng -- {"verdict": null, "body": ""}
- [FAIL] 7. Click mục 'relay' trong báo cáo -> đóng báo cáo, chọn đúng linh kiện relay quạt -- {"id": null, "modal": true}
- [FAIL] 7. Xuất Markdown -> tải file bao_cao_kha_thi.md có kết luận, bảng nguồn, các mục, ghi chú ước lượng -- {"files": [], "md": ""}
- [FAIL] 7. In / PDF -> mở trang HTML in được (cửa sổ mới) có tiêu đề báo cáo -- {"pages": 1, "before": 1, "sheet": ""}

## Rules
- Fix web-ui code only.
- If a failure is caused by an acceptance script using a removed DOM path (e.g. `#btn-dock-toggle`, `#wiring-panel`, `#btn-toggle-wiring`, or copy-MAC buttons now inside a menu), do NOT edit `coordination/`. List it under "script needs update" in the report, and Claude will update the script.
- Do not run UI tests (Claude runs them).
- Write section "Round 4" in `web-ui/REVIEW_U1A_REPORT.md`: root cause and fix per failure, plus the "script needs update" list.
