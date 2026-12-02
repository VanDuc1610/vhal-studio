# Brief F1 — Codex (`bridge/`)

Giai đoạn F1 làm trình dựng dự án tự do. Người dùng thêm/bớt linh kiện theo instance có ID ổn định và lưu bố cục trong `scene.json`, giao diện 2D trước, 3D làm sau. Hợp đồng ở **PROJECT_SPEC mục 16**, đọc trước khi làm. Chỉ sửa `bridge/`.

Claude làm runtime: `project.parts()`, `project.check_wiring()`, cho `scene.json` qua bộ lọc, và `analyze` trả thêm `issues`, `connections`, `scene`. Bridge **không tự kiểm** gì về đấu dây hay scene, mọi thứ gọi runtime.

## 1. API mới (16.2, 16.3)
- `GET /api/parts` trả nguyên `project.parts()`.
- `POST /api/wiring/check`:
  - nhận `{"board": "...", "wiring": {...}}`, trả nguyên `project.check_wiring(board, wiring)`;
  - board không tồn tại hoặc `wiring` không phải object → `{"ok": false, "error": "..."}`;
  - chạy trong thread như `analyze`.
- `/api/project/analyze`: `analysis` có thêm `issues`, `connections`, `scene` do runtime sinh. Kiểm là các trường đó đi qua nguyên vẹn.

## 2. `scene.json` trong `files` (16.4)
- Đi qua kiểm đường dẫn và giới hạn 13.2 như mọi file.
- Run và chấm bài không đọc file này. Nếu `scene.json` hỏng thì build vẫn chạy (runtime chỉ cảnh báo).

## 3. Xóa cache input theo đấu dây (16.6)
- Mỗi lần Run, so `plan.wiring` với `plan.wiring` của lần Run trước trong cùng process bridge.
- Slot nào đổi chân hoặc biến mất thì xóa cache tương ứng:
  - `buttons[i]` (khi `wiring.buttons[i]` đổi);
  - `adcs[i]`;
  - `weights[ch]` (khi `hx711[ch]` đổi `sck`/`dt` hoặc mất; đổi `scale`/`offset`/`rate` thì **không** xóa);
  - `dht`;
  - `distance` (khi `hcsr04` đổi);
  - `temp_mc` (khi địa chỉ `i2c.lm75` hoặc bus I2C đổi);
  - `_rtc` (khi địa chỉ `i2c.ds3231` hoặc bus I2C đổi).
- Đổi board thì xóa toàn bộ.
- Lần Run đầu tiên sau khi bridge khởi động: chưa có gì để so, nên giữ nguyên.
- `input_state` phản ánh cache sau khi xóa.
- Chấm bài không đụng tới cache này, giữ như cũ.

## Test
- `/api/parts` và `/api/wiring/check`:
  - đi qua nguyên vẹn (dùng runtime thật);
  - input sai trả lỗi rõ ràng.
- Kịch bản cache 1:
  1. Run với 2 HX711, đặt `weight` ch0 = 500 g, ch1 = 50 g.
  2. Run lại với `hx711` chỉ còn phần tử cũ ở vị trí [1], nay thành [0], khác chân.
  3. Kỳ vọng: `input_state.weight` = `{"0": 0, "1": 0}`, và replay khi `ready` không gửi 500 g.
- Kịch bản cache 2: đổi `scale` thì cache vẫn còn.
- Kịch bản cache 3: đổi board thì cache sạch.
- `files` có `scene.json` (cả bản hỏng) vẫn Run và chấm bình thường.
- Trong lúc runtime chưa xong: test phụ thuộc runtime dùng `skipif` khi `project` chưa có `parts`, lý do `runtime F1 chưa có`.

## Báo cáo
Ghi vào `bridge/REVIEW_F1_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật. Chạy lại **toàn bộ** `pytest bridge/tests`. Log để ở TEMP.

## Bổ sung sau nghiệm thu (Claude, 2026-11-22) — 1 lỗi phải sửa
**C1. Giữ giá trị người dùng đặt khi firmware đang dừng** (PROJECT_SPEC 16.6 đã sửa, phần "Ngoại lệ"). Luật cũ do Claude viết là "đổi board thì xóa hết", và luật này gây hồi quy E2.
- Ca lỗi: `coordination/ui_check.py` 56/58. Ca E2 `05_lcd_dht_sr04` trên Renode (F446, F411) hỏng.
- Diễn biến, ghi WS thật:
  1. UI đổi board, rồi gửi `dht` 30.5 °C / 65 % và `distance` 150 mm khi chưa Run.
  2. Khi Run, bridge thấy board khác nên xóa toàn bộ cache: `input_state` ra `dht: null, distance: null`.
  3. Firmware vì vậy đọc giá trị mặc định 25 °C / 99.9 cm.
- Luật mới: chỉ xóa giá trị nhận **trong hoặc trước lần chạy trước**. Giá trị nhận khi **không có firmware chạy** (sau Stop, hoặc trước lần Run đầu) là giá trị cho cấu hình sắp chạy, nên giữ nguyên, kể cả khi đổi board.
  - Ví dụ cách làm: mỗi mục cache ghi cờ "đặt khi đang dừng"; mỗi lần Run xong thì xóa cờ.
- Test cần thêm:
  - đổi board, đặt `dht` khi đang dừng, Run → replay `dht` đã đặt;
  - đặt `weight` ch0 lúc đang chạy, Stop, Run với `hx711[0]` đổi chân → vẫn xóa.
- Nghiệm thu: `ui_check.py` 58/58 (2 ca E2 qua) **khi chưa có bản sửa UI G2**, nghĩa là bridge tự đúng mà không cần UI gửi lại.
- Sau đó chạy **toàn bộ** `pytest bridge/tests` một lượt sạch. Lượt sau khi sửa audit QEMU trước đây chưa chạy toàn bộ.
- **Không chạy test live emulator cùng lúc với agent khác.**
