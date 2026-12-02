# Brief G2 — Gemini (`web-ui/`)

G2 cho phép **nối dây giữa hai board**: người dùng click một chân của board A rồi một chân của board B, như cắm dây ngoài đời. Hệ thống tự nhận ra dây UART (TX→RX), dây GPIO, hay dây GND/nguồn, và báo lỗi/cảnh báo rõ ràng (lệch baud, chập nguồn, thiếu GND chung). Hợp đồng ở **PROJECT_SPEC mục 24**, đọc hết 24.1–24.6; phần của bạn là **24.5**. Chỉ sửa `web-ui/`.

Runtime (Claude) và bridge (Codex) làm song song. Dữ liệu dây nằm trong `system.json → links` (24.2); kiểm/loại dây do runtime trả trong `/api/project/system` (`links[i].kind`, `errors`, `warnings`) — **đừng tự suy luận lại trong UI**. Trạng thái khi chạy đến qua tin `link_status` trên `/ws` (24.4). Chức năng chân (VD "PA9 · USART1 TX") lấy từ `GET /api/boards` → `uarts`.

**Cập nhật 2026-11-27: runtime G2 đã xong.**
- Ví dụ `c-runtime/examples_multi/02_uart_link/` đã có (4 dây w1–w4, `scene.json` schema 4 có `links` với màu).
- `/api/project/system` (qua bridge) trả `links[i]` = `{id, a:{node,pin}, b:{node,pin}, kind}`, tên chân đã chuẩn hóa (VD `TX0` của ESP32 → `GPIO1`). Dây lỗi **không có** trong `links`: chỉ có câu trong `errors`, câu luôn bắt đầu bằng `dây '<id>'` → dùng id đó để tô đỏ dây.
- Câu mẫu: `dây 'w1': chập — GND nối 5V (main GND ↔ esp32_1 5V)`, `dây 'w1': PA5 của main đang nối leds.0 (pin)`, `Thiếu dây GND chung giữa esp32_1 và main: ...`.
- **Chú ý:** `vhal.json` thiếu khóa đấu dây nào thì runtime lấy mặc định của board, và chân mặc định đó coi như đang dùng (VD F446 mặc định `leds` chiếm PA9). Dự án do UI tạo phải ghi đủ các khóa đấu dây (danh sách rỗng / `false` cho phần không dùng), nếu không người dùng nối PA9 sẽ gặp lỗi "đang nối leds.5" khó hiểu.

## Việc sửa G1 còn lại (làm trước, nhỏ)
- **G-G1-1:** thả board thứ hai trúng mặt board đầu thì nó bị gắn chồng lên board đó. Thả board lên board → đặt xuống mặt bàn ngay cạnh (không gắn board lên board).
- **G-G1-2:** bảng thuộc tính của nút không hiện ô `active_low` dù danh mục có prop này (vhal.json ghi `active_low: null`).

## Việc G2
1. **Tạo dây:** click chân board A → chân board B (khác node) → thêm dây vào `links` (một lệnh Undo). Linh kiện nối sang board khác vẫn bị từ chối như G1. Chân nguồn trên header (GND, 3V3, 5V, VIN) click được.
2. **Hiện lỗi/cảnh báo** của runtime ngay sau khi nối: dây lỗi màu đỏ kèm câu; cảnh báo thiếu GND ở thanh trạng thái và trên dây.
3. **Vẽ cáp** giữa board ở 3D và 2D; màu theo loại (GND đen, nguồn đỏ, tín hiệu theo màu chọn); kéo `via` như dây linh kiện; lưu cách vẽ trong `scene.json` (schema 4) mục `links` như 24.2.
4. **Click dây → bảng thuộc tính:** hai đầu (node + chân + chức năng chân), loại, trạng thái khi chạy từ `link_status` (OK / lệch baud kèm câu / chập / thiếu GND / số byte), nút Xóa.
5. **Tab Đấu dây:** mục "Dây giữa các board" liệt kê dây + trạng thái.
6. **Mẫu & bài tập:** ví dụ `c-runtime/examples_multi/02_uart_link/` (đã có) hiện trong mục Nhiều board, mở ra là chạy được ngay mục 2 của 24.6.
7. **Hook:** `__vhalStore.links()`, `__vhalScene3d.screenPos({link: id})`.

## Test
`web-ui/tests/test_g2_links.py` theo 8 mục ở 24.6, bridge thật + Chrome CDP SwiftShader, **chuột thật**. Lần này **không làm tắt bằng JS** các bước người dùng làm bằng chuột (thêm linh kiện, gán code, kéo thanh trượt, đóng bảng): Claude sẽ nghiệm thu bằng `coordination/g2_accept_final.py` với chuột thật, test của bạn nên bắt được lỗi trước.

**Hồi quy:** test F1–F7, G1 của bạn; `coordination/*_accept_final.py`, `ui_check.py` (không sửa script `coordination/`; hỏng vì G2 thì ghi rõ trong báo cáo).

**Trước khi chạy test:** kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe`/`chrome --remote-debugging-port` hay test của agent khác. Script `coordination/` giờ từ chối chạy nếu cổng của nó đang bận.

## Báo cáo
`web-ui/REVIEW_G2_REPORT.md`: file đổi, lệnh test + kết quả thật, script cần Claude sửa, ảnh (nối dây giữa board, bảng thuộc tính dây khi chạy OK, cảnh báo lệch baud, cảnh báo thiếu GND).

## Việc sửa sau nghiệm thu (Claude, 2026-11-27)
`coordination/g2_accept_final.py` 23/24. Một lỗi chặn đóng G2:

- **G-G2-1 — cảnh báo cũ không tự xóa.** Khi `/api/project/system` hết cảnh báo, `#status-detail` và log biên dịch vẫn giữ câu cũ "⚠ Thiếu dây GND chung giữa esp32_1 và main…". Cách gặp: dự án mới, nối PA9→GPIO16 và GPIO17→PA10 (chưa có GND: cảnh báo đúng), rồi nối GND–GND → runtime trả `warnings: []`, huy hiệu `#system-link-status-pill` hết, nhưng dòng trạng thái + log vẫn hiện cảnh báo. Tương tự: xóa dây GND rồi Ctrl+Z. Nguyên nhân: `scheduleSystemCheck()` (app.js) chỉ ghi `statusDetail`/`setCompilerLog("warning")` khi có cảnh báo; nhánh không lỗi không cảnh báo chỉ dọn khi panel đang `has-error`. Sửa: khi kết quả không còn lỗi/cảnh báo G2, xóa câu cảnh báo G2 đã ghi trước đó (dòng trạng thái và log), không xóa thông điệp khác (vd log build).
- Test: thêm vào `test_g2_links.py` ca nối GND sau cùng → không còn chữ "Thiếu dây GND" ở `#status-detail` và `#compiler-log`. Nghiệm thu: `ONLY=s1,s2,s3 python coordination/g2_accept_final.py . none <out>` (Claude chạy), hồi quy `test_g2_links.py`, `g1_accept_final.py`.

