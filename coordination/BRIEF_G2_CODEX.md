# Brief G2 — Codex (`bridge/`)

G2 cho phép **nối dây giữa hai board** trong một dự án nhiều board. Người dùng chỉ nối chân với chân; hệ thống tự nhận ra dây UART (TX→RX), dây GPIO (ngõ ra → ngõ vào) hay dây GND/nguồn. Hợp đồng ở **PROJECT_SPEC mục 24**, đọc hết 24.1–24.6; phần của bạn là **24.4**. Chỉ sửa `bridge/`.

Phần runtime (Claude, 24.2–24.3) làm song song: `system().links` có `kind`, env dây của node lấy từ `system(files)["nodes"][i]["env"]` hoặc `project.node_env(files, node)` (`VHAL_LINKS`, `VHAL_LINK_UARTS`; gộp vào `plan.env` khi Run node), firmware phát `uart_cfg` / `link_tx` / `pin` và nhận `link_rx` / `pin`. Trong lúc chờ, test bằng firmware giả phát đúng các tin ở 24.3 (như cách bạn đã làm ở các giai đoạn trước); test với firmware thật để `skipif "runtime G2 chưa có"`.

**Cập nhật 2026-11-27: runtime G2 đã xong** — bỏ các `skipif` đó. Firmware thật để test: `c-runtime/examples_multi/02_uart_link/` (main F446 USART1 PA9/PA10 ↔ esp32_1 Serial2 GPIO16/17, PB0 → GPIO27, GND). Bộ định tuyến mẫu (đúng hành vi 24.4, kể cả lệch baud) nằm trong `c-runtime/tests/check_project.py` → `t_g2_native()`: build hết các node rồi mới chạy; `uart_cfg` lưu theo (node, port); `link_tx` → tìm dây từ chân `tx` → `uart_cfg` bên kia có `rx` = đầu dây → so `baud`+`frame` → `link_rx`; `pin` `dir:out` → `pin` sang đầu kia. Sự kiện LED vẫn là `gpio` như cũ.

## Việc
1. **Bảng định tuyến theo dây** (24.4), tính lại khi Run/Stop một node, nhận `uart_cfg` hoặc `pin`, hoặc đổi dự án:
   - tuyến UART: A.pin là TX của UART `u` (theo `uart_cfg` mới nhất của A) và B.pin là RX của UART `v` → A.u → B.v; mỗi chiều một tuyến;
   - tuyến GPIO: bên `out`/`od` lái bên `in`/`od`; hai bên `out` → `conflict`.
2. **Chuyển tin:**
   - `link_tx` → `link_rx` khi baud + `frame` khớp; lệch thì không giao, trạng thái `baud_mismatch` với câu đúng mẫu 24.4;
   - `pin` out → `pin` của node bên kia khi mức đổi; node nhận chưa chạy thì cache theo node và replay lúc `ready`;
   - bên nhận UART chưa chạy: bỏ byte, đếm `dropped`.
3. **`link_status`** broadcast (≤ 5 lần/giây), có `bytes`, `dropped`, `state`, `message` như 24.4. Trạng thái `no_gnd` lấy từ cảnh báo của `system()`.
4. **Firmware thật:** node có dây `signal` sang node khác mà xin emulator → 409 đúng câu 24.4. Node không có dây giữ quy tắc G1.
5. `GET /api/boards` chuyển nguyên `uarts`.
6. Tin firmware mới (`uart_cfg`, `link_tx`, `pin`) cũng đi lên `/ws` có `node` như mọi sự kiện (23.5); input từ browser không được gửi `link_rx` (chỉ bridge tạo).

## Test
`bridge/tests/test_phase_g2.py`, tối thiểu:
- định tuyến UART hai chiều và GPIO bằng firmware giả; thứ tự byte giữ nguyên; tin dài chia lô vẫn đủ;
- lệch baud và lệch frame → không giao, `baud_mismatch`, câu đúng; sửa cấu hình (tin `uart_cfg` mới) → giao lại;
- hai ngõ ra → `conflict`; bên nhận dừng → `dropped` tăng, không lỗi; Stop rồi Run lại bên nhận → `pin` được replay;
- 409 khi xin emulator với node có dây; node không dây vẫn chạy emulator được;
- với runtime thật (khi có): ví dụ `c-runtime/examples_multi/02_uart_link` chạy hai node native, ESP32 nhận `T=…`, F446 nhận `ACK`.

**Hồi quy:** `pytest bridge/tests` toàn bộ, một lượt sạch.

**Trước khi chạy test có emulator/UI:** kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe`/`chrome --remote-debugging-port` hay pytest của agent khác. Test tự mở uvicorn thì dừng cả cây (`taskkill /T /F`) vì `python.exe` của venv là trình khởi chạy.

## Báo cáo
`bridge/REVIEW_G2_REPORT.md`: file đổi, lệnh test, kết quả thật, điểm lệch so với spec.
