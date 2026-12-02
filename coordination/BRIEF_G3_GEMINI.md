# Brief G3 — Gemini (`web-ui/`)

G3 nối board bằng **bus**: I2C (SDA–SDA, SCL–SCL giữa board, một board master, board khác slave) và CAN (mỗi board một **transceiver CAN** — linh kiện mới — rồi dây CANH–CANH, CANL–CANL giữa các transceiver). Hợp đồng ở **PROJECT_SPEC mục 25**, đọc hết 25.1–25.6; phần của bạn là **25.5**. Chỉ sửa `web-ui/`. Nền là G2 (24.5): giữ nguyên mọi hành vi và test G2.

Runtime (Claude) và bridge (Codex) làm song song:
- runtime: `can_xcvr` trong `/api/parts`, `boards.json → i2cs`/`cans`, `system()` kiểm dây `can` và đầu dây `part`, hai ví dụ `03_i2c_slave`, `04_can_bus`;
- bridge: `link_status` có `bus`, tin `bus_log`.

Trong lúc chờ, làm phần không phụ thuộc trước:
- mô hình 3D transceiver (đọc chân từ `/api/parts` khi có, tạm dùng khai báo 25.3);
- tab Bus hiển thị từ dữ liệu giả có đúng dạng `bus_log`;
- tạo dây có đầu `part`.

Test với runtime/bridge thật để `skip` có lý do rõ; Claude ghi "Cập nhật: runtime G3 đã xong" vào brief này khi xong.


**Cập nhật 2026-11-27: runtime G3 đã xong** — bỏ các SKIP chờ runtime.
- `/api/parts` có `can_xcvr`: chân `txd` (field `tx`), `rxd` (field `rx`), `vcc`, `gnd`, `canh`, `canl`; hai chân cuối có `"link": true` = đầu dây sang transceiver ở board khác (không đấu vào board). `vhal.json → wiring.can` = `[{"tx", "rx", "chip"}]`, slot `can.N`. UI phải ghi khóa `"can": []` khi không có transceiver (như mọi khóa khác).
- `GET /api/boards` có `i2cs` (`{"I2C1": {"sda": [...], "scl": [...]}}`) và `cans`.
- Ví dụ: `c-runtime/examples_multi/03_i2c_slave` (2 board, LCD + nút ở F446, biến trở + LED ở ESP32) và `04_can_bus` (3 board, mỗi board một `can_xcvr`; dây w1–w4 có đầu `part`, màu CANH vàng `#e8c21a`, CANL xanh `#2fae4a` trong scene.json).
- Câu lỗi/cảnh báo thật: `dây 'w1': SDA nối SCL (main PB9 SDA ↔ esp32_1 GPIO22 SCL) — đổi hai dây`; `dây 'x': CANH nối CANL — bus CAN sẽ không chạy (...)`; `dây 'x': CANH/CANL chỉ nối với CANH/CANL của transceiver ở board khác (...)`; `dây 'x': main không có can.1 (thêm transceiver CAN vào board đó)`; cảnh báo `Bus CAN giữa main và nucleo_2 thiếu dây CANL: CAN là tín hiệu vi sai, cần đủ hai dây`. F411 + transceiver và TJA1050 trên ESP32 là lỗi/cảnh báo **đấu dây của node** (`nodes[i].errors`, `/api/wiring/check → issues`, slot `can.0`), hiện ở transceiver như lỗi đấu dây thường.

## Việc
1. **Dây I2C:** nối chân như G2. Bảng thuộc tính ghi vai trò chân theo `GET /api/boards → i2cs` (STM32) hoặc wiring `i2c.sda/scl` (ESP32): `PB9 · I2C1 SDA`. Khi chạy hiện từ `link_status.bus`: master, slave + địa chỉ hex (`0x42`), số giao dịch, NACK/timeout kèm `message`.
2. **Transceiver CAN** (`can_xcvr`, nhóm Module khác):
   - mô hình 3D module nhỏ: header TXD/RXD/VCC/GND, cầu đấu CANH/CANL;
   - nối TXD/RXD/VCC/GND vào board của nó như linh kiện thường (ghi `vhal.json → wiring.can`, theo `/api/parts`);
   - click **CANH/CANL của transceiver** rồi CANH/CANL của transceiver ở **board khác** → dây trong `system.json → links` với đầu `{"node", "part": "can.0", "pin": "CANH"}` (một lệnh Undo);
   - màu mặc định CANH vàng, CANL xanh lá; linh kiện khác nối sang board khác vẫn bị từ chối như 23.6.
3. **Tab "Bus"** (dock, cạnh Serial):
   - chọn bus (I2C/CAN, theo `link_status.bus.id`);
   - danh sách trực tiếp từ `bus_log`: thời gian, từ → tới, địa chỉ/ID hex, dữ liệu hex + ASCII, ACK/NACK;
   - lọc theo node và địa chỉ/ID; Tạm dừng, Xóa; hiện số mục bị bỏ (`dropped`); giữ tối đa 2000 dòng.
4. Lỗi/cảnh báo (SDA nối SCL, CANH nối CANL, thiếu CANL, F411 không có CAN, TJA1050 5 V vào ESP32) lấy **nguyên văn** từ `/api/project/system` / `link_status`, không tự suy luận; dây lỗi tô đỏ theo tiền tố `dây '<id>'` như G2.
5. Hook: `__vhalStore.links()` (đầu dây có `part`), `__vhalScene3d.screenPos({inst, role: "canh"})`, `__vhalBus.items(busId)`.
6. Hai ví dụ mới có trong menu Nhiều board (tự lấy từ danh sách ví dụ như G2).

## Test
`web-ui/tests/test_g3_bus.py` theo 8 mục ở 25.6, với bridge thật + Chrome CDP. Thao tác người dùng bằng **chuột/phím thật**, không làm tắt bằng JS (JS chỉ để đọc trạng thái). Mục nào chờ runtime/bridge thì `SKIP` kèm lý do, không giả `link_status`/`bus_log` để tính PASS.

**Hồi quy:** test F1–F7, G1, G2 (`test_g2_links.py`) của bạn, `coordination/*_accept_final.py` (gồm `g2_accept_final.py` 24/24), `ui_check.py`. Không sửa script trong `coordination/`; script hỏng vì đổi giao diện thì ghi vào báo cáo cho Claude.

**Trước khi chạy test:** kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe`/`chrome --remote-debugging-port` hay test của agent khác đang chạy.

## Báo cáo
`web-ui/REVIEW_G3_REPORT.md`: file đổi, lệnh test và kết quả thật, script cần Claude sửa, ảnh chụp (transceiver + dây CAN, tab Bus khi I2C chạy, tab Bus khi CAN chạy, lệch bitrate, thiếu CANL).

## Kết quả nghiệm thu (Claude, 2026-11-28) — G3 ĐÓNG

`g3_accept_final.py` 34/34; `test_g3_bus` 27/27; `g2_accept_final` 24/24; `test_g2_links` 12/12; `ui_check` 59/59.

Claude đã sửa thay (người dùng dừng Gemini):
- `scene3d.js` (~2219) và `workbench2d.js` (~898): dây CANH/CANL dùng `lk.color` nếu có, mặc định vàng/xanh lá. Trước đó màu ghi trong `scene.json` (ví dụ 04: `#e8c21a`/`#2fae4a`) bị bỏ qua.
- `tests/test_g3_bus.py`:
  - G3-UI-2j: click CANL của transceiver bên phải trước, rồi mới click CANH bên trái. Nếu click CANH trước, bảng thuộc tính mở ra và che chân đích. Chỉ Undo khi dây thật sự được tạo, vì Undo lúc chưa có dây sẽ xóa nhầm w2.
  - G3-2: thời gian chờ NACK tăng 30 s → 120 s, đủ cho ESP32 build lại.

Góp ý (không chặn): khi bắt đầu nối dây từ chân linh kiện, bảng thuộc tính bật lên và có thể che chân đích. Nên cân nhắc không mở bảng thuộc tính trong lúc đang nối dây.
