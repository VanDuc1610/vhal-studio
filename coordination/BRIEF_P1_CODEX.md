# Brief P1 — Codex (`bridge/`)

P1 thêm 5 linh kiện GPIO/ADC:
- `limit_switch`, `hall_a3144`, `vibration_sw420`, `tilt`: dùng lại khóa `buttons` và tin `btn`, phía bridge **không đổi gì**;
- `joystick`: khóa mới `joysticks` (tối đa 2 mỗi node) và tin mới `joystick`.

Hợp đồng ở **PROJECT_SPEC mục 31**, đã chốt từ dự thảo v2 (đã gộp góp ý của bạn trong `bridge/REVIEW_P1_CONTRACT.md`). Phần của bạn là **31.6**; đọc cả 31.2–31.4.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–H2 và test cũ.

## Runtime (Claude) làm song song
- `PARTS_VERSION = 4` và 5 part trong danh mục; `LIMITS["joysticks"] = 2` (đọc qua `slot_limit("joysticks")`, không ghi số cứng);
- `normalize`/`check_wiring` nhận `wiring.joysticks = [{"x", "y", "sw"?}]`;
- firmware native nhận tin `{"type":"joystick","id",x?,y?,sw?}` (stdin, như `adc`);
- `features` có `"joystick"` ở native, Renode, QEMU.

Trong lúc chờ:
- test bằng firmware giả;
- `skipif` khi runtime chưa có `joysticks` (kiểm `slot_limit("joysticks")` hoặc `"joystick"` trong danh mục).

## Việc
Làm đúng 31.6:
1. **Chuyển tiếp và kiểm tra:** tin `joystick` tới runner của `node` (vắng thì `main`).
   - `validate_input` kiểm `id` theo `slot_limit("joysticks")`.
   - `x`/`y` là số nguyên 0..4095, `sw` là 0|1, bool bị từ chối.
   - Phải có ít nhất một trường. Một trường sai là bỏ cả tin.
   - Payload gửi firmware chỉ có `type`, `id` và các trường đã gửi.
2. **Cache:** chỉ giữ `x`/`y` cho từng slot, theo từng runner, như `adc`.
   - `sw` không cache, không phát lại.
   - Phát lại theo thứ tự `id` sau `ready` lần đầu, trước `sync`. Giá trị 0 vẫn giữ.
3. **`input_state.joysticks`:** dạng `{"0": {"x", "y"}}`, chỉ gồm slot đã đặt.
   - Broadcast của đúng node, kể cả khi đang dừng.
   - Cũng broadcast khi xóa cache.
4. **Xóa cache khi đấu dây đổi:** so từng slot theo bộ `(x, y, sw)`, rồi làm theo 31.6. Đổi board thì xóa hết joystick của node.
5. **Bước chấm:** `{"joystick": {"id", x?, y?, sw?}, "desc"?}`.
   - Dạng `{"joystick": 0, ...}` là sai cú pháp và bị từ chối kèm câu tiếng Việt.
   - Mỗi test bắt đầu ở 2048/2048/0.
6. **Allowlist:** browser được gửi `joystick`.

## Test
`bridge/tests/test_phase_p1.py`, theo danh sách test ở 31.6. Thêm:
- ca native (`skipif` khi runtime chưa có): `c-runtime/examples/nucleo_f446re/13_p1_inputs_mix` chạy thật, gửi `joystick x=4095`, firmware in số đo X đổi.

**Hồi quy:** `pytest bridge/tests` toàn bộ. Nhạy nhất là `test_server`, `test_input_sync`, `test_phase_g1`, `test_phase_f6` (encoder không phát lại; keypad chỉ phát lại phím đang giữ).

**Môi trường:** sandbox của bạn không chạy được Python của venv. Viết cẩn thận; Claude sẽ chạy test và gửi lại lỗi.

## Báo cáo
`bridge/REVIEW_P1_REPORT.md`.
