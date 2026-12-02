# Brief P2a — Codex (`bridge/`)

P2a thêm 2 cảm biến I2C:
- `bme280`: nhiệt độ, độ ẩm, áp suất;
- `bh1750`: ánh sáng.

Hợp đồng ở **PROJECT_SPEC mục 32**; phần của bạn là **32.6**, đọc cả 32.2 và 32.4. Mẫu gần nhất là joystick của P1, bạn vừa làm (31.6): cùng luật kiểm trường, gộp trường và cache.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–P1 và test cũ.

## Runtime (Claude) làm song song
- `PARTS_VERSION = 5`, `wiring.i2c.bme280` (118 | 119), `wiring.i2c.bh1750` (35 | 92);
- firmware native nhận tin `{"type":"bme280",temp?,hum?,press?}` và `{"type":"bh1750",lux?}` qua stdin;
- `features` có `"bme280"`, `"bh1750"` ở native, Renode và QEMU.

Trong lúc chờ: test bằng firmware giả; ca cần runtime thật thì `skipif` khi danh mục chưa có `bme280`.

## Việc
1. **Allowlist + `validate_input`:**
   - `temp` −40000..85000, `hum` 0..100000, `press` 30000..110000, `lux` 0..100000;
   - số nguyên, không bool; ít nhất một trường; một trường sai thì bỏ cả tin;
   - chuyển theo `node`.
2. **Cache từng trường theo runner** như `adc`. Phát lại sau `ready` lần đầu, trước `sync`.
3. **`input_state`:** thêm `"bme280": {...}` và `"bh1750": {...}`, chỉ gồm trường đã đặt. Mỗi tin hợp lệ, kể cả lúc đang dừng, broadcast `input_state` của đúng node.
4. **Đấu dây đổi:** thiết bị biến mất hoặc đổi địa chỉ thì xóa cache thiết bị đó (ngoại lệ 16.6, như P1). Đổi board thì xóa hết.
5. **Bước chấm:** `{"bme280": {...}}` và `{"bh1750": {"lux": ...}}`.
   - Dạng sai thì báo bằng câu tiếng Việt.
   - Mỗi test bắt đầu ở giá trị mặc định: 25000 / 50000 / 101325 / 100.

## Test
Viết `bridge/tests/test_phase_p2a.py` theo danh sách ở 32.6.

Hồi quy: chạy `pytest bridge/tests` toàn bộ; các test nhạy nhất là `test_server`, `test_input_sync`, `test_phase_g1`, `test_phase_p1`.

**Môi trường:** sandbox của bạn không chạy được Python của venv. Claude sẽ chạy test và gửi lỗi lại.

## Báo cáo
`bridge/REVIEW_P2A_REPORT.md`.
