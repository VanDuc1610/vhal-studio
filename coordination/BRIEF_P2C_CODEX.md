# Brief P2c — Codex (`bridge/`)

P2c thêm 2 module mở rộng chân I2C:
- `mcp23017`: 16 GPIO;
- `pca9685`: 16 kênh PWM.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 34**. Góp ý của bạn ở `bridge/REVIEW_P2C_CONTRACT.md` đã được dùng, với các khác biệt sau:
- 1 module mỗi loại trên mỗi node, không dùng mảng module;
- servo dùng chung khóa `servo` (2 MCU + 16 PCA, `LIMITS["servo"] = 18`), không có `servo_ext`/`bank`;
- servo mất xung phát `us: 0`, không dùng `valid`.

Đọc kỹ 34.2, 34.4 và 34.6.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–P2b và test cũ.

## Runtime (Claude) làm song song
- `PARTS_VERSION = 7`, thêm part `mcp23017` / `pca9685`;
- `LIMITS["servo"] = 18`, `LIMITS["servo_mcu"] = 2`;
- tin đầu ra có thêm `endpoint` với chân mở rộng;
- `features` có `"mcp23017"`, `"pca9685"`.

## Việc
1. **Giới hạn:** `slot_limit("servo")` lấy từ LIMITS (18), không hardcode 2 ở bất kỳ đâu (runner, grade, server).
2. **Bộ chấm (`grade.py`):**
   - tin `servo` có `us ≤ 0` thì góc slot đó thành `None` (chưa biết), nên điều kiện servo không đạt;
   - `gpio`/`pwm` bỏ qua trường `endpoint`. Tin có `endpoint` vẫn xử lý theo `pin` là chỉ số slot;
   - id servo 2..17 hợp lệ khi wiring có đủ servo.
3. **Truyền tin:** `endpoint` đi nguyên từ firmware tới browser (thêm `node` như cũ). Không lọc bỏ.
4. **Cache nút:**
   - danh tính slot nút gồm pin đã chuẩn hóa, `active_low`, và địa chỉ MCP khi pin bắt đầu bằng `MCP`;
   - đổi địa chỉ MCP thì reset các slot nối vào MCP; slot khác giữ nguyên;
   - không thêm cache riêng cho module.
5. **Test** `bridge/tests/test_phase_p2c.py`:
   - grade nhận servo `us:0` → `None`;
   - servo id 17 hợp lệ, id 18 bị loại;
   - `gpio` có `endpoint` vẫn đúng slot;
   - cache nút MCP reset khi đổi địa chỉ, giữ khi đổi thứ khác;
   - `endpoint` đi tới browser.
   - Ca native (`skipif` khi chưa có `c-runtime/examples/nucleo_f446re/17_p2c_expanders`): gửi `btn` id 0 state 1, Serial in `BTN0=1`; có tin `gpio` với `endpoint` `MCP0:GPB0`.
6. Test cũ không khóa cứng `parts().version`, `LIMITS` hay `servo` = 2. Dùng `>=` hoặc đọc từ policy.

**Môi trường:** sandbox của bạn không chạy được Python của venv. Claude sẽ chạy test và gửi lỗi lại.

## Báo cáo
`bridge/REVIEW_P2C_REPORT.md`.
