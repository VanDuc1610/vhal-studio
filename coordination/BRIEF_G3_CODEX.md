# Brief G3 — Codex (`bridge/`)

G3 nối board bằng **bus**: I2C (một board master, các board khác làm slave có địa chỉ) và CAN (mỗi board một transceiver, dây CANH/CANL). Hợp đồng ở **PROJECT_SPEC mục 25**, đọc hết 25.1–25.6; phần của bạn là **25.4**. Chỉ sửa `bridge/`. Nền là G2 (`bridge/links.py`, 24.4): giữ nguyên hành vi UART/GPIO và mọi test G2.

Phần runtime (Claude, 25.2–25.3) làm song song:
- `system().links` có thêm `kind: "can"` và đầu dây `{"node", "part": "can.0", "pin": "CANH"}`;
- env node thêm `VHAL_LINK_I2C`, `VHAL_LINK_CAN` (vẫn lấy từ `system(files)["nodes"][i]["env"]` / `project.node_env`, gộp vào `plan.env` như G2);
- firmware phát `i2c_cfg` / `i2c_xfer` / `i2c_resp` / `can_cfg` / `can_tx`, nhận `i2c_done` / `i2c_req` / `can_rx` / `can_err`.

Trong lúc chờ runtime, test bằng firmware giả phát đúng các tin ở 25.3 (như cách bạn làm đầu G2). Test với firmware thật để `skipif "runtime G3 chưa có"`; Claude sẽ ghi "Cập nhật: runtime G3 đã xong" vào brief này khi xong.


**Cập nhật 2026-11-27: runtime G3 đã xong** — bỏ các `skipif`. Firmware thật: `c-runtime/examples_multi/03_i2c_slave/` (F446 master I2C1 PB9/PB8 + LCD local @0x27 ↔ ESP32 Arduino `Wire.begin(0x42)`) và `04_can_bus/` (F446 + L476 + ESP32 `CAN.h`, 500 kbit/s, mỗi board một SN65HVD230). Bộ định tuyến mẫu đúng hành vi 25.4 nằm trong `c-runtime/tests/check_project.py` → lớp `_Router` (dùng bởi `t_g3_native`, `t_g3_native_alt`):
- I2C: `i2c_cfg` lưu theo (node, port); slave = node khác có `addr` khớp **và** `(node, sda)`/`(node, scl)` nối dây với `sda`/`scl` của master; một slave → `i2c_req` (id mới) → `i2c_resp` → `i2c_done` (id của master); không có/hai slave → `i2c_done ack:false` ngay. Đo được trễ trung vị ~1,6 ms khi đọc hàng đợi không chờ (`get_nowait` + ngủ 1 ms) — đừng xử lý `i2c_xfer` sau vòng chờ 10 ms/node.
- CAN: bus = node tới được qua dây CANH **và** CANL; `can_rx` cho node khác cùng bitrate, mode không loopback; không node `normal` nào nhận → `can_err no_ack`.
- Chi tiết: `i2c_cfg.addr` là `null` khi chỉ là master; `i2c_resp` NACK có `hex: ""`; khởi động slave trước master để tránh NACK lúc đầu (như cấp nguồn thật) — NACK lúc slave chưa chạy là đúng.

## Việc
1. **Bus I2C** (25.4):
   - nhóm node theo dây SDA–SDA **và** SCL–SCL, chân lấy từ `i2c_cfg` (`sda`/`scl`); thiếu một dây → `incomplete`;
   - `i2c_xfer` của master → tìm slave (`i2c_cfg.addr`, node đang chạy) → `i2c_req` sang slave (id riêng của bridge, ánh xạ về id của master) → `i2c_resp` → `i2c_done` cho master;
   - không slave / slave không chạy → `i2c_done ack:false` **ngay**; chờ quá 40 ms → `ack:false` + `timeout`; hai slave trùng địa chỉ, slave trùng `local` của master, hai master → `conflict` đúng câu 25.4;
   - độ trễ quan trọng: master đang **chặn** chờ `i2c_done` (tối đa 50 ms), nên không để `i2c_xfer` xếp hàng sau broadcast/log chậm.
2. **Bus CAN** (25.4):
   - nhóm transceiver theo dây `can` CANH **và** CANL; thiếu một → `incomplete`;
   - `can_tx` (mode `normal`) → `can_rx` tới mọi node khác cùng bitrate, đang chạy, không loopback; không ai nhận → `can_err {"what":"no_ack"}` cho node gửi;
   - lệch bitrate → node đó không nhận, `bitrate_mismatch` đúng câu; giữ thứ tự khung theo node gửi.
3. **`link_status`** thêm `kind: "i2c"|"can"`, object `bus` (có `id`) và các `state` mới như 25.4; giới hạn 5 lần/giây như G2.
4. **`bus_log`** (25.4): gom ≤ 10 lần/giây, ≤ 200 mục/giây/bus, thừa thì bỏ và đếm `dropped`.
5. 409 Firmware thật cho node có dây `signal` **hoặc** `can`. `GET /api/boards` chuyển nguyên `i2cs`, `cans`. Browser không được gửi `i2c_done`/`i2c_req`/`can_rx`/`can_err` (chỉ bridge tạo), như `link_rx` ở G2.
6. Tin firmware mới cũng đi lên `/ws` kèm `node` như mọi sự kiện (23.5).

## Test
`bridge/tests/test_phase_g3.py`, tối thiểu:
- I2C bằng firmware giả: đọc/ghi qua slave, đúng byte; NACK khi không có slave, khi slave dừng, khi thiếu dây SCL; timeout khi slave không trả lời; hai slave trùng địa chỉ → `conflict`; độ trễ `i2c_xfer` → `i2c_done` (đo, ghi vào báo cáo; mục tiêu < 10 ms khi slave trả lời ngay);
- CAN bằng firmware giả: ba node, khung tới đủ hai node kia, thứ tự giữ nguyên; lệch bitrate → node đó không nhận + `bitrate_mismatch`; một node một mình → `can_err no_ack`; thiếu CANL → `incomplete`, không giao; loopback không lên bus;
- `bus_log` có đủ trường, bị giới hạn khi gửi dồn; 409 với dây `can`;
- runtime thật (khi có): `c-runtime/examples_multi/03_i2c_slave` (F446 đọc giá trị ESP32 slave) và `04_can_bus` (ba node, L476 nhận `0x100`, F446 nhận heartbeat `0x700`).

**Hồi quy:** `pytest bridge/tests` toàn bộ (G2 phải xanh nguyên), một lượt sạch.

**Trước khi chạy test có emulator/UI:** kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe`/`chrome --remote-debugging-port` hay pytest của agent khác. Test tự mở uvicorn thì dừng cả cây (`taskkill /T /F`) vì `python.exe` của venv là trình khởi chạy. Lỗi `WinError 5 Access is denied` khi build là phần mềm bảo mật khóa `.exe` mới: chạy lại riêng ca đó và ghi rõ trong báo cáo.

## Báo cáo
`bridge/REVIEW_G3_REPORT.md`: file đổi, lệnh test, kết quả thật, độ trễ I2C đo được, điểm lệch so với spec.
