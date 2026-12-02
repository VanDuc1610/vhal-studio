# Báo cáo Giai đoạn F6 — 5 linh kiện mới đợt 2: Động cơ DC + L298N, Stepper 28BYJ-48 + ULN2003, 74HC595, Encoder KY-040, Bàn phím 4×4 (`web-ui/`)

- **Phạm vi chỉnh sửa:** Chỉ chỉnh sửa/tạo file trong `web-ui/` (không đụng `bridge/`, `c-runtime/`, `coordination/`).
- **Trạng thái runtime khi nghiệm thu:** Bridge đã có `parts.version = 3` (30 linh kiện) và bài mẫu `09_conveyor/` — toàn bộ kiểm thử F6 chạy **thật end-to-end (0 SKIP)**.

---

## 1. Các file đã thay đổi / thêm mới trong `web-ui/`

| File | Thay đổi chính |
|---|---|
| `web-ui/projectStore.js` | Nâng `FALLBACK_PARTS_CATALOG` lên `version: 3` (30 linh kiện: thêm `motor`, `stepper`, `sr595`, `encoder`, `keypad` đúng khóa & giới hạn §21.2); thêm hỗ trợ **chân tùy chọn** (`motor.en`, `encoder.sw` — thăng nháp thành slot khi đủ chân bắt buộc, tháo chân tùy chọn chỉ xóa trường tương ứng mà giữ nguyên slot); thêm ánh xạ mảng lồng cho `keypad` (`r1..r4 → rows[0..3]`, `c1..c4 → cols[0..3]` tương thích cả `field: "r1"` lẫn `field: "rows.0"`); bỏ qua 5 khóa F6 khi trống trong `getWiringObject()` để `vhal.json` dự án cũ giữ nguyên từng byte. |
| `web-ui/visualparts.js` | Bổ sung 5 ánh xạ vào `VISUAL_TO_SIMULATED_PART` (`l298n → motor`, `dc_motor → motor`, `uln2003_28byj48 → stepper`, `keypad_4x4 → keypad`, `rotary_encoder → encoder`); giữ nguyên toàn bộ `VISUAL_PARTS_CATALOG` & `VISUAL_BY_REF` để mở lại cảnh F4/F5 cũ không lỗi. |
| `web-ui/partinfo.js` | Bổ sung đầy đủ 5 thẻ tra cứu thông tin (`motor`, `stepper`, `sr595`, `encoder`, `keypad` — tổng 30/30 linh kiện), gồm mô tả, sơ đồ chân, nguyên lý, code mẫu STM32 HAL (C) & ESP32 Arduino (`<Stepper.h>`, `<Keypad.h>`) và lưu ý thực tế. |
| `web-ui/wiring.js` | Đưa `motor`, `stepper`, `sr595` vào nhóm **Đầu ra** (`output`) và `encoder`, `keypad` vào nhóm **Cảm biến số** (`digital`), giữ nguyên cấu trúc 5 nhóm; tự ẩn 5 mục chỉ hình đã có bản mô phỏng khỏi lưới "chưa mô phỏng" (từ 27 xuống 22 loại). |
| `web-ui/index.html` | Bổ sung 5 module ngoại vi trên board ảo (mặc định `hidden`, chỉ hiện khi đấu dây): `#motor-module`, `#stepper-module`, `#sr595-module`, `#encoder-module`, `#keypad-module`. |
| `web-ui/board.js` | Dựng widget board ảo và điều khiển cho cả 5 linh kiện: **DC Motor** (rotor quay theo chiều & tốc độ `vòng/s` tỉ lệ `duty`, dừng/phanh đứng yên), **Stepper** (kim góc quay mượt `≤ 150 ms` + 4 LED pha ULN2003), **74HC595** (dãy 8 LED `Q0..Q7` + hex/nhị phân), **Encoder KY-040** (núm xoay lăn chuột, nút `◀`/`▶` gửi `steps: ±1`, nút `SW` nhấn/nhả gửi `sw: 1/0`), **Bàn phím 4×4** (nhấn/nhấn giữ nhiều phím cùng lúc, gõ phím máy tính `0-9 A-D * #` khi trỏ vào bàn phím ở cả bảng 2D lẫn 3D). Loại trừ `encoder`/`keypad` khỏi `getCurrentSensorEvents()` (không phát lại giá trị khi dừng theo §21.6). Cập nhật `applyWiring`, `applyFeatureSupport`, `resetOutputs`, `applyInstanceNames`. |
| `web-ui/parts3d.js` | Dựng 5 mô hình 3D procedural theo kích thước module thật bằng `MeshLambertMaterial`: `motor` (L298N đỏ có tản nhiệt đen + động cơ DC vàng + trục/bánh xe sọc quay liên tục), `stepper` (bo ULN2003 xanh có 4 LED pha + động cơ 28BYJ-48 bạc có kim chỉ góc), `sr595` (DIP-16 74HC595 + hàng 8 LED `Q0..Q7`), `encoder` (KY-040 có núm vặn tương tác + nhấn lún SW), `keypad` (bàn phím màng 4×4 với 16 phím bấm 3D rời nhau & băng cáp 8 chân). |
| `web-ui/scene3d.js` | Thêm vòng animation liên tục cho trục `motor` (chỉ vẽ thêm khung khi đang quay, đứng yên không tốn khung) và nội suy mượt `≤ 150 ms` cho trục `stepper` + 4 LED pha; đăng ký `subInteractHitMeshes` cho núm encoder (lăn chuột capture-phase không làm zoom camera, kéo ngang gửi `±1`, click ngắn gửi `sw: 1/0`) và 16 phím keypad 3D (nhấn/giữ trực tiếp, theo dõi hover để định tuyến phím máy tính `0-9 A-D * #`); bổ sung popover cho encoder và móc `screenPos({ inst, key })`, `screenPos({ inst, knob: true })`, `motorDeg(id)`, `stepperDeg(id)`. |
| `web-ui/app.js` | Định tuyến tin WS `motor`, `stepper`, `sr595` vào `board` và `scene3d`. |
| `web-ui/styles.css` | Bổ sung giao diện dark-PCB cho 5 module F6 (`motor`, `stepper`, `sr595`, `encoder`, `keypad`). |
| `web-ui/tests/test_f6_parts.py` *(mới)* | Bộ kiểm thử tự động CDP (Chrome SwiftShader) cho toàn bộ tiêu chí F6 và chụp 2 ảnh nghiệm thu 3D. |
| `web-ui/tests/test_f5_parts.py` | Nới kiểm tra số lượng linh kiện từ `== 25` thành `>= 25` để không trượt hồi quy khi server nâng danh mục lên v3 (30 linh kiện). |

---

## 2. Kết quả kiểm thử (chạy tuần tự, không sót tiến trình `renode`/`qemu`)

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/projectStore.js web-ui/visualparts.js web-ui/partinfo.js web-ui/wiring.js web-ui/board.js web-ui/parts3d.js web-ui/scene3d.js web-ui/app.js
```
Kết quả: **JS_SYNTAX_OK (8/8 file, exit code 0)**.

### 2.2. Kiểm thử F6 — `web-ui/tests/test_f6_parts.py`
Lệnh chạy:
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f6_parts.py . web-ui
```
Kết quả thật (**7/7 PASS, 0 SKIP, exit code 0**):
- `[PASS] F6-1` Danh mục `version = 3` (30 linh kiện), `vhal.json` trống không ghi 5 khóa F6; thêm đủ và chặn đúng `max` (`motor: 2/2`, `stepper: 2/2`, `sr595: 2/2`, `encoder: 2/2`, `keypad: 1/1`); 5 mục chỉ hình cũ (`l298n`, `dc_motor`, `uln2003_28byj48`, `keypad_4x4`, `rotary_encoder`) biến mất khỏi "chưa mô phỏng"; mở cảnh có `visual.ref = "l298n"` vẫn hiển thị bình thường.
- `[PASS] F6-2` Đủ 5/5 mô hình 3D procedural và 100% điểm neo chân khớp danh mục (`motor`: 5 chân, `stepper`: 6 chân, `sr595`: 5 chân, `encoder`: 5 chân, `keypad`: 8 chân).
- `[PASS] F6-3` Click thật chân 3D nối `motor` (`IN1 → PB4`, `IN2 → PB5`) tự thăng lên `motors.0` dù chưa nối chân tùy chọn `en`; tháo `en` giữ nguyên slot `motors.0`, Undo khôi phục `en: "PA8"`; `encoder` tự thăng không cần `sw`; `vhal.json` khớp 100% dạng §21.2 (kể cả `keypad: { rows, cols }`); xuất & mở lại ZIP giữ nguyên đủ 5 `type`.
- `[PASS] F6-4` Lăn chuột thật 3 nấc trên núm encoder 3D → 3 tin `steps: +1` (tổng `+3`); click núm → `sw: 1` rồi `sw: 0`; click phím `5` trên keypad 3D → `state: 1` rồi `0`; nhấn giữ đồng thời 2 phím máy tính `1 + 2` khi trỏ vào keypad 3D → giữ cả hai `["1", "2"]` rồi nhả sạch; `getCurrentSensorEvents()` không phát lại `encoder`/`keypad`.
- `[PASS] F6-5` Thẻ tra cứu `"i"` đủ 30/30 linh kiện, có `<Stepper.h>` và `<Keypad.h>`, mở & đóng bằng phím `Esc`.
- `[PASS] F6-6` Chạy thật bài mẫu `09_conveyor/` trên NUCLEO-F446RE gắn trên tấm fomex `320×220 mm`:
  - Lăn encoder 3D 5 nấc → `dir = 1`, `duty = 128`, trục motor 3D quay `+291.1°` trong 320 ms;
  - Click nút SW encoder 3D → motor đảo chiều `dir = -1`, `duty = 128`;
  - Click các phím 3D `5`, `1`, `2`, `#` → stepper quay đúng `45°` (`pos = 512`, `scene3dDeg = 45`), 74HC595 sáng dần `[3, 7, 15, 31, 63, 127, 255]`, Serial in `DONE 512`.
- `[PASS] F6-7` **0 lỗi JS không bắt được** suốt toàn bộ phiên chạy.

### 2.3. Kiểm thử hồi quy (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả thật | Ghi chú |
|---|---|---|---|
| **F1 UI** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py .` | **13/13 PASS** (exit 0) | `partsCount: 30` tải động từ server |
| **F2 UI** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . web-ui` | **17/17 PASS** (exit 0) | 30/30 part có 3D & anchors, **53 FPS** SwiftShader |
| **F3 UI** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . web-ui` | **10/10 PASS** (exit 0) | **37 FPS** SwiftShader |
| **F4 UI** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . web-ui` | **15/15 PASS** (exit 0) | 30 tấm + Final + feeder = **35 FPS** SwiftShader |
| **F5 UI** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . web-ui` | **12/12 PASS (0 SKIP)** (exit 0) | Gồm cả G-F5-1 (`lab08` 10/10) |
| **F1 accept** | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f6_reg_f1` | **21/21 PASS** (exit 0) | 0 lỗi JS |
| **F2 accept** | `bridge\.venv\Scripts\python.exe coordination\f2_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f6_reg_f2` | **16/16 PASS** (exit 0) | **59 FPS** SwiftShader, 0 lỗi JS |
| **F3 accept** | `bridge\.venv\Scripts\python.exe coordination\f3_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f6_reg_f3` | **19/19 PASS** (exit 0) | **59 FPS** SwiftShader, 0 lỗi JS |
| **F4 accept** | `bridge\.venv\Scripts\python.exe coordination\f4_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f6_reg_f4` | **30/31 PASS** (**60 FPS**) | 1 mục duy nhất `s5b` fail do script F4 cũ bấm `[data-visual-ref="l298n"]` trong khi F6 đã chuyển `l298n` sang nhóm mô phỏng thật đúng theo BRIEF_F6_GEMINI mục 2 (nằm ngoài phạm vi `web-ui/`); 0 lỗi JS. |
| **F5 accept** | `bridge\.venv\Scripts\python.exe coordination\f5_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f6_reg_f5` | **17/17 PASS** (exit 0) | `s1..s6`, Lab08 10/10 native + Renode, `dialogs: []`, 0 lỗi JS |
| **ui_check** | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . $env:TEMP\vhal_f6_reg_ui` | **56/58 PASS** (exit 0) | 100% kiểm tra giao diện & dọn tiến trình Renode/QEMU (`{}`) đều PASS; 2 mục Renode (`E1 CubeMX emulator`, `E2 F411 05_lcd_dht_sr04`) báo lỗi phía runtime đang cập nhật song song: `vhal_wire_dev() takes at most 4 arguments (5 given)`. |

---

## 3. Ảnh chụp 3D nghiệm thu (đã kiểm tra trực quan)

1. **Băng tải trên tấm fomex đang chạy (`09_conveyor/` — NUCLEO-F446RE, L298N đỏ + động cơ DC vàng trục đang quay, ULN2003 + 28BYJ-48, 74HC595 8 LED, KY-040 encoder, bàn phím màng 4×4):**
   - `web-ui/ui_f6_conveyor.png` (229 KB)
2. **Cận cảnh Bàn phím 4×4 + Stepper 28BYJ-48 ở góc 45° (512 nửa bước) + ULN2003 + dãy 8 LED 74HC595 sáng đủ `0xFF`:**
   - `web-ui/ui_f6_keypad_stepper.png` (243 KB)
