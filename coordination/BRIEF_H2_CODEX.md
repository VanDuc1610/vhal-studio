# Brief H2 — Codex (`bridge/`)

H2 thêm **cấu hình kiểu CubeMX** cho từng board (bảng chân, clock, ngoại vi), rồi so ba nguồn với nhau: cấu hình dự án (`pinout.json` hoặc `.ioc`), code (đọc tĩnh) và **đo khi chạy**. Hợp đồng ở **PROJECT_SPEC mục 29**; phần của bạn là **29.4**. Đọc cả 29.2–29.3 để biết dữ liệu.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi G1–G4, H1 và test cũ.

Phần runtime (Claude, 29.2–29.3) làm song song:
- `project.config_report(files, measured=None)`;
- `project.config_codegen(files, node, style=None)`;
- `project.pin_choices(board)`;
- `project.clock_tree(board, clock)`;
- firmware native phát thêm `gpio_cfg`, `clock`, `pwm_cfg` (dạng tin ở 29.3); `uart_cfg` / `i2c_cfg` giữ như G2/G3.

Trong lúc chờ:
- test bằng **firmware giả** phát đúng các tin ở 29.3;
- giả các hàm runtime chưa có bằng `monkeypatch`;
- test cần runtime thật thì `skipif "runtime H2 chưa có"` (kiểm `hasattr(project, "config_report")`).

## Việc
1. **API:**
   - `POST /api/project/config` `{files, node?}` → `config_report(files, measured)`; `node` có thì chỉ trả mục node đó;
   - `GET /api/project/config` → dùng dự án đang mở (như `/api/project/system`);
   - `POST /api/project/config/codegen` `{files, node, style?}` → `config_codegen`;
   - `GET /api/project/pin_choices?board=…` → `pin_choices`; board lạ → 404 kèm câu tiếng Việt;
   - `POST /api/project/clock_tree` `{board, clock}` → `clock_tree`;
   - lỗi đầu vào → 4xx kèm câu tiếng Việt. Hàm runtime chạy trong `asyncio.to_thread`.
2. **Đo khi chạy:**
   - gom `gpio_cfg` / `clock` / `pwm_cfg` / `uart_cfg` / `i2c_cfg` của từng node chạy ở Mô phỏng nhanh vào `measured[node]`, theo dạng 29.3:
     `{"gpio": {pin: {...}}, "clock": {...}, "pwm": {pin: {...}}, "uart": {port: {...}}, "i2c": {port: {...}}}`
     (tin sau đè tin trước cùng khóa);
   - giữ sau Stop; Run mới của node đó thì xóa `measured[node]` trước khi chạy;
   - phát `{"type": "config_status", "node", "report": <mục node của config_report>}`:
     - chỉ khi kết quả đổi;
     - ≤ 2 lần/giây mỗi node;
     - gọi runtime trong thread, không chặn vòng sự kiện;
   - client WS mới vào: gửi `config_status` mới nhất của các node đã có số đo (không gửi bản rỗng);
   - các tin `gpio_cfg` / `clock` / `pwm_cfg` **vẫn chuyển lên UI** như tin thường.
3. **Firmware thật** (Renode/QEMU):
   - không gom số đo;
   - không 409;
   - `config_report` vẫn trả phần tĩnh.
4. **Allowlist:** browser không được gửi `config_status`, `gpio_cfg`, `clock`, `pwm_cfg`.
5. **`pinout.json`:**
   - đi theo dự án như `vhal.json`: zip, `/api/examples`, upload thư mục;
   - không lọt vào danh sách nguồn biên dịch (kiểm với `plan`).

## Test
`bridge/tests/test_phase_h2.py`, tối thiểu:
- từng API: đúng dạng, 4xx có câu tiếng Việt, board lạ 404;
- firmware giả phát `gpio_cfg` / `clock` / `uart_cfg`:
  - `measured` đúng;
  - `config_status` chỉ phát khi đổi, ≤ 2/s;
  - Stop giữ số đo, Run lại thì xóa;
  - client mới vào nhận bản mới nhất;
- allowlist chặn bốn tin trên từ browser;
- Firmware thật: không có số đo, không 409;
- `pinout.json` có trong zip / examples, không có trong nguồn biên dịch;
- **ca native** (`skipif` khi chưa có runtime): ví dụ `c-runtime/examples/nucleo_f446re/05_cubemx_uart_adc_dma` chạy thật → `config_status` có `clock.sysclk = 180000000` và `uart.USART2.baud = 115200`, danh sách lệch rỗng.

**Hồi quy:** `pytest bridge/tests` toàn bộ. Nhớ ba test cũ nhạy với tin thừa ở lúc nối WS: `test_server`, `test_input_sync`, `test_phase_g1`.
- Không gửi `config_status` rỗng khi WS mới vào.
- Không phát `config_status` cho node không có số đo.

**Lưu ý môi trường:** sandbox của bạn không chạy được Python của venv. Viết cẩn thận; Claude sẽ chạy test và gửi lại lỗi.

## Báo cáo
`bridge/REVIEW_H2_REPORT.md`.
