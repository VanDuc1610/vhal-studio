# Brief F1 — Gemini (`web-ui/`)

Giai đoạn F1 hiện thực bước đầu đề xuất `PROPOSAL_3D_SANDBOX.md` của bạn. Điều phối đã tách thành:
- **F1**: dữ liệu và trình dựng trên **2D**;
- **F2**: renderer 3D, làm khi F1 đóng.

Hợp đồng ở **PROJECT_SPEC mục 16**, đọc trước khi làm. Chỉ sửa `web-ui/`. Claude làm runtime (danh mục linh kiện, kiểm đấu dây có cấu trúc, kiểm scene), Codex làm bridge (`/api/parts`, `/api/wiring/check`, xóa cache theo đấu dây).

Các ghi chú ở mục 10 của đề xuất được chốt như sau:
- **(1) Dịch chỉ số:** chọn hướng (b) có chỉnh. Instance giữ ID trong `scene.json`; xóa phần tử giữa mảng thì slot phía sau lùi chỉ số trong cùng lệnh. Firmware STM32/ESP32 dùng chân nên không lệch. Cache do bridge xóa (16.6). Không đổi format `vhal.json`.
- **(2) Highlight chân theo `caps`:** làm ở F1 cho ô chọn chân, dùng `need` của danh mục.
- **(3) `projectStore.js` + Command Pattern, Undo tách riêng editor:** đúng như 16.7.
- **(4) Tài nguyên 3D:** để F2.
- **(5) Vòng lặp môi trường ở bridge:** đồng ý, để sau F2.
- **(6) Lab có `lab.wiring`:** sinh scene từ `connections` (16.4).

## 1. `projectStore.js` (16.7)
- Một nguồn duy nhất `{files, vhal, scene}`. Mọi thao tác dựng là command có do/undo:
  - thêm, xóa, nhân bản, đổi tên;
  - đổi chân, đổi thuộc tính;
  - di chuyển, xoay;
  - nối xong dây nháp.
- Undo/Redo bằng Ctrl+Z / Ctrl+Y. Phím tắt không áp khi con trỏ đang ở editor code. Giữ tối thiểu 100 bước.
- `vhal.json` trong `files` luôn khớp với `vhal` của store; sửa tay `vhal.json` thì store đồng bộ ngược lại.
- Lưu IndexedDB như hiện nay.
- `app.js` đã dài: tách store và mặt bàn ra file riêng.

## 2. Thư viện linh kiện (16.2)
- Đọc `GET /api/parts`. **Bỏ mọi hard-code** loại linh kiện và giới hạn (VD `hx711.length >= 2` trong `wiring.js`).
- Thêm, nhân bản, xóa, đổi tên instance.
- Part đã đủ `max` thì làm mờ và ghi lý do.
- Part mà engine đang chọn thiếu `feature` (`/api/boards` → `emulator.features`) thì gắn nhãn "chưa chạy trên Firmware thật". Vẫn cho dựng, nhưng báo trước khi Run.
- Board `generic`: không hiện thư viện linh kiện (16.1).

## 3. Bảng đấu dây theo danh mục (16.3)
- Mỗi dòng là một instance, hiện tên và ID ngắn. Ô chân, ô thuộc tính và nút xóa sinh từ `pins` / `props` của part.
- Ô chọn chân lọc theo `need` và `caps` của board.
- Gọi `POST /api/wiring/check` có debounce. Hiện `issues` đúng dòng và đúng ô (`slot` + `role`); issue có `slot: null` hiện ở đầu bảng.
- Ô `serial` giữ như cũ.
- Linh kiện I2C: đổi SDA/SCL ở một thiết bị là đổi cho cả bus. UI báo điều này.

## 4. Mặt bàn 2D (16.7)
- Board ở giữa. Instance kéo thả quanh board, xoay theo bước 90°. Tọa độ lưu đơn vị mm.
- Dây vẽ theo `connections`, cộng với `wires` (màu, điểm gấp). Dây nguồn lưu dạng `to`, ghi "chỉ để vẽ".
- Instance nối dở (`slot: null`) hiện nhãn "chưa nối"; khi đủ chân thì tự vào `vhal.json` (16.4).
- Board ảo hiện có vẫn là bảng điều khiển (thanh trượt, LCD…). Mỗi widget ghi tên instance.

## 5. Lưu/mở (16.4)
- `project.js`: cho `scene.json` đi qua bộ lọc. Zip xuất ra có kèm `scene.json`.
- Dự án không có scene, hoặc lab có `lab.wiring`: sinh scene từ `connections`, ID mới, tự xếp chỗ.
- `analyze.scene.ok` là false: báo lỗi, mở như dự án không có scene, và **không ghi đè** `scene.json` cho tới khi người dùng đồng ý.
- Sau khi Run với đấu dây đã đổi, gửi lại giá trị đang hiện của mọi cảm biến theo slot mới.

## Test (không cần GPU)
- Store:
  - Undo/Redo khôi phục đủ instance, chân, vị trí, dây;
  - xóa `hx711.0` thì instance còn lại giữ ID và thành `hx711.0`.
- Danh mục giả có `max` khác: UI đổi giới hạn theo, không cần sửa code.
- Round-trip zip: `vhal.json` và `scene.json` tương đương JSON. Ví dụ E1–E4 cũ vẫn mở được. Scene hỏng không bị ghi đè.
- Kịch bản UI (`coordination/ui_check.py` hoặc test riêng): dựng mạch `Final` từ dự án trống bằng thư viện linh kiện, Run thì LCD hiện chữ.
- Trong lúc runtime/bridge chưa xong: dùng danh mục giả đúng định dạng 16.2. Test phụ thuộc API thật thì tự bỏ qua, ghi lý do `F1 runtime/bridge chưa có`.

## Báo cáo
Ghi vào `web-ui/REVIEW_F1_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật, ảnh chụp mặt bàn 2D.

## Bổ sung sau nghiệm thu (Claude, 2026-11-22) — 2 lỗi phải sửa
Claude kiểm bằng UI thật và code `Final.zip` gốc. Kết quả:
- **Đạt:** `coordination/f1_accept_final.py` 19/21, `coordination/f1_accept_combos.py` 7/7.
- **Còn hai lỗi:**

**G1. Giá trị widget cảm biến phải đi theo instance khi lùi chỉ số** (16.4, 16.7, tiêu chí 16.8 mục 3).
- Ca lỗi:
  1. Mạch `Final` chạy, cân A (`hx711.0`) = 500 g, cân B (`hx711.1`) = 50 g.
  2. Stop, rồi xóa cân A.
- Kết quả hiện tại:
  - Widget kênh 0, tức cân B (tên đúng là "Cân HX711 2"), **vẫn hiện 500 g của A**.
  - Sau Run, UI gửi `{"type":"weight","ch":0,"mg":0}`, nên firmware đọc 0 g cho B.
- Kỳ vọng:
  - Widget kênh 0 hiện 50 g.
  - Sau Run, UI gửi `{"ch":0,"mg":50000}` và không gửi 500 g.
- Áp dụng cho mọi cảm biến theo chỉ số: `hx711`, `adc` (biến trở), `buttons`.
- Test `test_f1_workbench.py` hiện chỉ kiểm **tên** widget, cần kiểm thêm **giá trị**.

**G2. Đổi board cũng tính là đổi đấu dây** (16.7 đã sửa).
- Sau Run trên board mới, UI gửi lại giá trị đang hiện của mọi cảm biến.
- Điều kiện `lastRunBoardId === selectedBoardId` đang bỏ qua ca này, làm `ui_check.py` hỏng 2 ca E2 (F446/F411 `05_lcd_dht_sr04` trên Renode: LCD hiện 25 °C / 99.9 cm thay vì 30.5 °C / 15 cm).
- Bridge cũng đang sửa phía mình (C1), nhưng UI vẫn phải đúng theo 16.7.
- Lỗi "ghi đè giá trị cảm biến sau đổi board" mà bạn từng gặp: hãy gửi giá trị **đang hiện trên widget của board mới**, không gửi giá trị của board cũ.

**Nghiệm thu lại (chạy tuần tự, không chạy song song với agent khác):**
- `python coordination/f1_accept_final.py . <Final.zip gốc> <out>` 21/21;
- `python coordination/f1_accept_combos.py . - <out>` 7/7;
- `coordination/ui_check.py` 58/58;
- `test_f1_workbench.py`, `test_e4_l476_hx711_ds3231.py` xanh.
