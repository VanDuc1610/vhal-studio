# Báo cáo hoàn thành Giai đoạn P2c — MCP23017 & PCA9685 (`web-ui/`)

Hoàn tất phần giao diện và tương tác `web-ui/` cho 2 module mở rộng chân I2C (`mcp23017`, `pca9685`) theo hợp đồng đã chốt tại `PROJECT_SPEC.md` mục 34 (34.2, 34.3, 34.4, 34.7) và `coordination/BRIEF_P2C_GEMINI.md`. Chỉ sửa các tệp trong `web-ui/`, giữ nguyên toàn bộ hành vi F1–P2b, U1 và tương thích ngược dự án v6.

---

## 1. Tóm tắt các thay đổi theo tệp

### 1.1. Danh mục v7, schema `vhal.json`, giới hạn động & đầu nối mở rộng (`web-ui/projectStore.js`, `web-ui/wiring.js`)
- **Fallback catalog `version: 7`:** bổ sung `mcp23017` (`ext_prefix: "MCP"`, địa chỉ `32..39`, chân `sda`/`scl`/`vcc`/`gnd`, `inta`/`intb` tùy chọn, 16 chốt `gpa0..gpb7` có `ext_pin: true`, `ext_name`, `ext_caps: ["in","out"]`) và `pca9685` (`ext_prefix: "PCA"`, địa chỉ `64..71`, `vplus` power, 16 chốt `ch0..ch15` có `ext_pin: true`, `ext_name: "0".."15"`, `ext_caps: ["pwm"]`). Gắn `ext: ["MCP"]` / `["MCP","PCA"]` / `["PCA"]` cho các part được phép, nâng `servo.max` lên `18`.
- **Phân biệt chân mở rộng & chuẩn hóa `vhal.json`:**
  - `isExtPin(pinDef)`, `parseExtPinName(pinName)`, `getExtPinEndpoint(inst, pinDef)`, `getActiveExpanders(nodeId)`, `getEligibleExtPinsForPart(part, pinDef, nodeId)`, `findExpanderForExtPin(pinName, nodeId)`.
  - `getSignalPins` / `isPlainPinPart` loại trừ `ext_pin: true` để 16 chốt mở rộng không bị yêu cầu nối về MCU khi promote slot `i2c.mcp23017` / `i2c.pca9685`.
  - Hỗ trợ đầy đủ 2 dạng `i2c.mcp23017`: số nguyên `32` khi không nối ngắt và object `{"addr": 32, "inta": "PA0", "intb": "PA1"}` khi nối `INTA`/`INTB`; đồng thời chuẩn hóa `i2c.mcp_int` trả về từ `check_wiring` khi mở lại dự án (VD `17_p2c_expanders`), tự thu gọn về dạng số nguyên khi tháo hết chân ngắt và giữ nguyên `inta`/`intb` khi đổi địa chỉ I2C.
  - Bỏ qua chân mở rộng `MCP0:*`/`PCA0:*` khi kiểm tra đổi board (`replaceBoardProfile`).
  - Xóa `mcp23017`/`pca9685` giữ nguyên toàn bộ linh kiện con và chân đã gán; bấm Undo phục hồi trọn vẹn module + `inta`/`intb` + dây nối.
- **Giới hạn & bộ đếm Servo động:**
  - `getEffectivePartMax("servo")` trả về `2` khi chưa có PCA9685 và nâng lên `18` khi có PCA9685 trên cùng node.
  - `getServoUsageCounts()` tách rõ số servo nối chân MCU (`a/2`) và nối PCA9685 (`b/16`), hiển thị `a/2 chân MCU · b/16 kênh PCA9685` trên thẻ thư viện linh kiện (`wiring.js`) và Inspector (`app.js`).

### 1.2. Inspector, tin WebSocket, Bảng mạch ảo & H2 (`web-ui/app.js`, `web-ui/board.js`, `web-ui/config.js`)
- **Inspector (`app.js`) & bảng nối dây (`wiring.js`):**
  - Thêm `<optgroup label="MCP23017 (MCP0)">` và `<optgroup label="PCA9685 (PCA0)">` trong dropdown chọn chân, chỉ hiện khi module tồn tại trên cùng node và chỉ với part có `ext` chứa tiền tố tương ứng.
  - Chân mở rộng hợp lệ không bị gắn nhãn `⚠ không có trên board`; hiển thị `INTA`/`INTB` cho MCP23017 cả trên STM32 (kèm chọn Bus I2C) lẫn ESP32; gắn `select[data-i2c-addr]` với chú thích chân địa chỉ A0–A2 (MCP) và cảnh báo `0x40 trùng INA219` (PCA).
- **Tin WebSocket (`app.js`) & Bảng mạch ảo (`board.js`):**
  - `gpio` / `pwm`: giữ chỉ số slot `pin` (`0..7`), truyền tiếp `endpoint` xuống `scene3d`; LED nối PCA sáng theo `duty` (0..255).
  - `servo`: bỏ mảng cố định 2, mở rộng động tới `18` unit (`_ensureServoUnits`), `nodeOutputSnapshots` mở rộng 18 phần tử.
  - Xử lý mất xung `us: 0`: giữ nguyên góc cần servo cũ (`setServo(id, 0)` giữ góc và hiển thị `(mất xung)`, chỉ đưa về trung tính khi `resetOutputs()` gọi với `{ reset: true }`).
  - Bổ sung `window.__vhalStudio.dispatchWsMessage(msg)` để kịch bản kiểm thử mô phỏng tin WS có `endpoint`.
- **Tab Cấu hình H2 (`config.js`):** bỏ qua mọi chuỗi chân mở rộng chứa dấu `:` (`MCP0:*` / `PCA0:*`) khi dựng `pinout.json` và hiển thị bảng đối chiếu chân board.

### 1.3. Thẻ 2D 2 cột & nối dây 2 chiều (`web-ui/workbench2d.js`, `web-ui/styles.css`)
- **Thẻ 2D gọn 2 cột:** `mcp23017` và `pca9685` dùng kích thước `132 × 114` (≤ 130 px, vừa màn 1366×768): cạnh trên đặt nhóm I2C/nguồn/ngắt (`VCC, GND, SDA, SCL, INTA, INTB` hoặc `VCC, GND, V+, SDA, SCL`), cột trái đặt `GPA0–7` / `CH0–7`, cột phải đặt `GPB0–7` / `CH8–15`.
- **DOM & nối dây 2 chiều:**
  - Mọi chốt mở rộng có đúng selector `.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPA0"]` (và `MCP0:GPB*`, `PCA0:0..15`).
  - Hỗ trợ click nối dây cả 2 chiều: chân linh kiện con → chốt mở rộng và chốt mở rộng → chân linh kiện con, tô sáng xanh các đích hợp lệ.
  - `_renderWires` phân giải endpoint mở rộng về đúng chốt trên thẻ module và cập nhật dây theo thời gian thực khi kéo module hoặc linh kiện con.

### 1.4. Mô hình 3D, nhãn sống, dây 3D & Hook nghiệm thu (`web-ui/parts3d.js`, `web-ui/scene3d.js`)
- **Mô hình 3D (`parts3d.js`):**
  - `buildMcp23017`: breakout DIP-28 xanh dương đậm (`46 × 7 × 26 mm`), dãy chân `GPA0–7` / `GPB0–7` hai cạnh và `VCC/GND/SDA/SCL/INTA/INTB` cạnh đầu; nhãn sống hiển thị 16 bit A/B (chấm LED sáng theo mức bit + giá trị hex).
  - `buildPca9685`: board 16 kênh PWM (`62 × 11 × 25 mm`), cầu đấu xanh lá `V+/GND`, tụ lọc nguồn, header I2C cạnh trái, 16 chân tín hiệu `CH0–15` + thanh nguồn/GND; nhãn sống hiển thị tần số Hz + số kênh đang chạy + 16 vạch kênh.
- **Dây 3D, nối dây 2 chiều & Servo 18 kênh (`scene3d.js`):**
  - `_getBoardPinWorldPos` phân giải `MCP0:*` / `PCA0:*` trực tiếp sang chốt 3D của module mở rộng (`_getPinWorldPos`), tự cập nhật khi kéo/xoay.
  - Nối dây click 2 chiều trong 3D (`instPin ↔ extPin`) với tô sáng cyan các đích tương thích.
  - Mở rộng `hwState.servos` lên 18 phần tử, giữ nguyên góc cần servo (`_updateHornTargetsFromServo`, `_updatePivotTargetsFromServo`) khi nhận `us: 0`, cập nhật nhãn sống MCP/PCA từ `gpio`/`pwm`/`servo`/`btn`.
  - Hook nghiệm thu: `screenPos({ inst, role })` hỗ trợ đủ `gpa0..gpb7`, `ch0..ch15`, `inta`, `intb`, `vplus`; `partVisualState(instId)` đồng bộ cả chế độ 2D lẫn 3D (kèm `brightness` cho LED PWM trên PCA); `hornDeg(instId)` hoạt động tới 18 servo.

### 1.5. Thẻ thông tin linh kiện (`web-ui/partinfo.js`)
- **`mcp23017`:** trình bày đầy đủ `IODIR`, `GPPU`, `IPOL`, ngắt `INTA`/`INTB` (`GPINTEN`, `INTCAP`), địa chỉ 3 chân `A0–A2` (`0x20..0x27`), cảnh báo `mcp_no_pullup` và dòng tối đa 25 mA/chân · 125 mA tổng.
- **`pca9685`:** nêu rõ quy tắc `PRE_SCALE` chỉ ghi được khi `SLEEP=1`, công thức `f = 25 MHz / (4096 × (PRE_SCALE + 1))`, nguồn riêng `V+` cấp servo và cảnh báo trùng địa chỉ `0x40` với `INA219`.

### 1.6. Test tự động (`web-ui/tests/test_p2c_expanders.py`)
- Viết mới theo khung `test_p2b_measure.py` (tự lấy/nhả `.agent_tmp/TEST_LOCK`, dọn profile Chrome tạm, luôn in `SUMMARY`), phủ 6 nhóm kiểm tra:
  - `P2C-1`: Thêm `mcp23017` + `pca9685`, kiểm thẻ 2D ≤ 130 px, DOM `.wb2d-inst-pin.is-ext-pin[data-ext-pin]`, `select[data-i2c-addr]`, và 3D `screenPos({inst, role})`.
  - `P2C-2`: Click nối dây 2 chiều (`LED → MCP0:GPB0`, `MCP0:GPA0 → Button`), optgroup Inspector, `INTA → PA0`, kiểm `vhal.json`.
  - `P2C-3`: Giả lập tin `gpio` (`MCP0:GPB0`) và `pwm` (`PCA0:5`) làm sáng LED (`partVisualState` + `#led-bank`).
  - `P2C-4`: 3 servo (`PA8`, `PA9`, `PCA0:0`), bộ đếm `"2/2 chân MCU · 1/16 kênh PCA9685"`, `servo id 2` quay theo `us: 2000` và giữ nguyên góc khi `us: 0`.
  - `P2C-5`: Xóa `mcp23017` giữ nguyên linh kiện con, bấm Undo phục hồi đủ module và `vhal.json`.
  - `P2C-6`: Kiểm nội dung Part Info 2 module, bảo toàn từng byte dự án v6 cũ, không tràn ngang ở 1366×768 và 0 lỗi JS console.

---

## 2. Kiểm tra đã chạy (không chạy test UI)
- `node --check` trên toàn bộ 9 tệp JS đã sửa (`projectStore.js`, `wiring.js`, `app.js`, `board.js`, `config.js`, `workbench2d.js`, `parts3d.js`, `scene3d.js`, `partinfo.js`): **PASS (0 lỗi cú pháp)**.
- Kiểm tra cú pháp Python (`ast.parse`) cho `web-ui/tests/test_p2c_expanders.py`: **PASS (`AST OK`)**.
- Kiểm tra logic thuần Node trên `ProjectStore` (catalog v7, `mcp23017`/`pca9685`, `inta` serialize/collapse/undo, chuẩn hóa `mcp_int`, giới hạn servo động `2 → 18`, optgroups `getEligibleExtPinsForPart`, xóa module giữ con + Undo): **PASS**.
- **Không chạy test UI** theo đúng quy tắc vòng này; sẵn sàng cho bước chạy nghiệm thu tổng hợp.

---

## 3. Vòng 1 — Sửa lỗi `P2C-3` & cực tính `ledProfileActiveLow`

### Nguyên nhân xác định được
1. **Nguyên nhân trực tiếp khiến `P2C-3` fail trên `nucleo_f446re`:** Cuối `P2C-2`, thao tác `select_part_2d_mouse(p, ids["led0"])` mở Inspector của `led0` và chuyển tạm (reparent) `.led-slot[data-pin="0"]` từ `#led-bank` sang `#inspector-live-controls`. Bước `P2C-3` không bỏ chọn `led0` trước khi truy vấn `document.querySelector('#led-bank .led-slot[data-pin="0"]')`, nên selector trả về `null` (`domLed0Active: false`), dù phần tử thực tế đã nhận `is-active` và nhãn `ON` trong `#inspector-live-controls`.
2. **Lỗi tiềm ẩn về cực tính LED trong `web-ui/board.js`:** `applyBoardProfile()` gán `this.ledProfileActiveLow[i]` theo `profile.leds[i].active_low` (ví dụ Blue Pill `PC13`), nhưng `applyWiring()` trước đây không tính lại theo chân thực tế của slot. Khi nối `leds[0]` vào chân mở rộng (`MCP0:*`, `PCA0:*`) hoặc bất kỳ chân ngoài nào khác chân LED mặc định của board, `ledProfileActiveLow[0]` vẫn giữ `true`, làm ngược mức ở cả `_renderLedSlot` (`setGpio`) lẫn `setPwm`.

### Đã sửa
- `web-ui/board.js` (`applyWiring`): chỉ bật `this.ledProfileActiveLow[i]` khi `leds[i]` KHÔNG phải chân mở rộng (không chứa `:`) và khớp đúng chân LED mặc định có `active_low: true` trong `profile.wiring.leds` / `profile.leds`, sau đó gọi `this._renderLedSlot(i)` để cập nhật ngay cho cả `setGpio` và `setPwm` (giữ nguyên hành vi relay `active_level: 0` và LED mặc định trên Blue Pill).
- `web-ui/tests/test_p2c_expanders.py` (`P2C-3`): bỏ chọn instance (`store.selectInstance(null)`) và đóng ngăn phải trước khi kiểm tra `#led-bank .led-slot[data-pin="0"]` để widget trở về `#led-bank`, đồng thời kiểm tra cả class `is-active` lẫn nhãn `.led-value-label === "ON"`.

### Kiểm tra sau sửa vòng 1 (không chạy test UI)
- `node --check web-ui/board.js`: **PASS**.
- `ast.parse` cho `web-ui/tests/test_p2c_expanders.py`: **PASS**.
- Kiểm tra logic thuần Node trên `board.js` `applyWiring` + `setGpio` + `setPwm` với cả `nucleo_f446re` và `bluepill_f103c8` (LED trên `PC13` vẫn active-low, LED trên `MCP0:GPB0`/`PCA0:5`/`PA5` đều active-high): **PASS**.

