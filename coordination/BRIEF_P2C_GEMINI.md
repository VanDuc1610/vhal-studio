# Brief P2c — Gemini (`web-ui/`)

P2c thêm 2 module mở rộng chân I2C:
- `mcp23017`: 16 GPIO GPA0–7/GPB0–7, ngắt INTA/INTB;
- `pca9685`: 16 kênh PWM CH0–15, cầu đấu V+.

Linh kiện (LED, nút, servo…) nối vào **chân của module** thay vì chân MCU.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 34**. Góp ý của bạn ở `web-ui/REVIEW_P2C_CONTRACT.md` được dùng gần như nguyên:
- `max: 1` mỗi loại;
- dùng chung khóa `servo` (phương án A);
- tin WS giữ chỉ số slot, thêm `endpoint`;
- metadata `ext_pin` / `ext_prefix` / `ext`.

Đọc kỹ 34.2, 34.3, 34.4 và 34.7.

Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–P2b, U1 và test cũ (`test_p1_parts`, `test_p2a_sensors`, `test_p2b_measure`).

## Dữ liệu (runtime của Claude, làm song song)
- **`GET /api/parts`:** `version: 7`, thêm `mcp23017` và `pca9685`. Fallback catalog cũng thêm 2 part.
  - **Địa chỉ:** enum 32..39 (MCP), 64..71 (PCA).
  - **Chân module:** chốt `gpa0`…`gpb7` / `ch0`…`ch15` có `ext_pin: true`, `ext_name`, `ext_caps`. Cấp part có `ext_prefix: "MCP"|"PCA"`.
  - **Chân khác:** `inta`/`intb` optional; `vplus` power.
  - **Part được nối chân mở rộng** có `ext: ["MCP"]` hoặc `["MCP","PCA"]`.
- **`vhal.json`:**
  - `"leds": ["PA5","MCP0:GPB0","PCA0:5"]`, `"buttons": [{"pin":"MCP0:GPA0","active_low":true}]`, `"servo": ["PA8","PCA0:0"]`;
  - `i2c.mcp23017` là số hoặc `{"addr":32,"inta":"PA0"}`; `i2c.pca9685` là số.
- **Tin nhận:**
  - `gpio`/`pwm`: `pin` = chỉ số slot `leds`, có thêm `endpoint`;
  - `servo`: `id` = chỉ số `servo` (0..17). `us: 0` nghĩa là mất xung: giữ nguyên góc cũ.
- **Tin gửi:** `btn` giữ nguyên.

## Việc
1. **Danh sách chân trong Inspector:**
   - Thêm optgroup "MCP23017 (MCP0)" / "PCA9685 (PCA0)". Chỉ hiện khi module có trên cùng node, và chỉ với part có `ext` chứa tiền tố.
   - Chân mở rộng không bị gắn nhãn "không có trên board". H2 bỏ qua chúng.
2. **Nối dây:**
   - Dây 2D/3D vẽ tới chốt module và cập nhật khi kéo.
   - Click nối 2 chiều: chân linh kiện ↔ chốt module.
   - DOM: `.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPA0"]`.
   - Xóa module thì không xóa linh kiện con; Undo phục hồi đủ.
3. **Hình:**
   - **Thẻ 2D:** 2 cột chân, cao ≤ 130 px.
   - **3D:** breakout MCP23017 và board PCA9685. Nhãn sống: 16 bit A/B (MCP), tần số + số kênh chạy (PCA).
4. **Servo động:**
   - Bảng mạch ảo và 3D hỗ trợ tới 18 servo; bỏ mảng cố định 2.
   - Bộ đếm "a/2 chân MCU · b/16 kênh PCA9685".
   - LED trên PCA sáng theo `duty`.
5. **Thẻ thông tin:**
   - MCP23017: IODIR, GPPU, IPOL, ngắt INTA, địa chỉ A0–A2.
   - PCA9685: PRE_SCALE chỉ ghi khi SLEEP, công thức tần số, V+ cấp servo.
   - Ghi rõ PCA 0x40 trùng INA219.
6. **Hook:**
   - `screenPos({inst, role})` cho chốt `gpaN`/`chN`/`inta`/`vplus`;
   - `partVisualState` và `hornDeg` cho linh kiện nối chân mở rộng;
   - `select[data-i2c-addr]` cho cả 2 module.

## Test
`web-ui/tests/test_p2c_expanders.py`, cùng khung với `test_p2b_measure.py`:
- thêm module;
- nối LED vào `MCP0:GPB0` bằng click 2 chiều;
- kiểm `vhal.json`;
- giả lập tin `gpio` với `endpoint` thì LED sáng;
- servo id 2 nhận `us`, `us:0` giữ góc;
- xóa module rồi Undo.

**Như các vòng trước:**
- Bạn chỉ viết code và test, **không chạy test UI**.
- Test tự lấy TEST_LOCK, luôn in `SUMMARY`, và xóa profile Chrome tạm.
- **Không sửa `coordination/`.**

## Báo cáo
`web-ui/REVIEW_P2C_REPORT.md`.
