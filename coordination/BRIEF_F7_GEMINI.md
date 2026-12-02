# Brief F7 — Gemini (`web-ui/`)

F7 **làm lại giao diện** theo ý người dùng: mở tool lên là một mặt bàn trống. Người dùng chọn linh kiện trong bảng chia nhóm (STM32, ESP32, cảm biến, màn hình…), cầm kéo vào bàn, click hoặc chuột phải để cấu hình, viết code, nối dây, và kéo để sắp xếp. Lab/ví dụ chỉ còn là menu phụ.

Hợp đồng ở **PROJECT_SPEC mục 22**, đọc hết 22.1–22.6. Chỉ sửa `web-ui/`.

Không đổi định dạng dữ liệu: `vhal.json`, `scene.json`, zip dự án giữ nguyên. Đây là việc **bố cục + luồng thao tác**; phần 3D, nối dây, gắn, widget, Run đã có từ F1–F6, hãy dùng lại chứ đừng viết lại.

Runtime đã xong phần của mình (22.2): `GET /api/parts` có `categories` và mỗi part có `category`.

## Việc
1. **Bố cục một màn hình (22.3):**
   - thanh trên;
   - bảng linh kiện bên trái;
   - mặt bàn 3D ở giữa (nút 2D);
   - bảng thuộc tính bên phải;
   - dock dưới có tab Code / Serial / Đấu dây / Bài tập / Bảng mạch.

   Không cuộn cả trang. Các panel cũ (editor, board panel, wiring panel, labs, serial) chuyển vào các vị trí này.
2. **Bảng linh kiện có nhóm:**
   - thứ tự nhóm: Vi điều khiển (STM32, ESP32) → 5 nhóm theo `category` → Vật liệu & khung → Chỉ hình;
   - ô tìm kiếm; nhóm gập/mở;
   - mục có hình nhỏ + nhãn "mô phỏng" / "chỉ hình";
   - đủ `max` thì mờ;
   - ESP32 chỉ là **một** mục; ngôn ngữ chọn ở bảng thuộc tính.
3. **Kéo thả từ bảng vào bàn (22.4):**
   - bóng mờ bám theo bề mặt dưới con trỏ; thả thì gắn lên bề mặt đó (luật F4);
   - Esc hoặc thả ra ngoài thì hủy;
   - click mục thì thêm vào chỗ trống, không đè.
4. **Bắt đầu trống:**
   - không board, không lab;
   - gợi ý "Kéo một board…"; Run mờ;
   - "Mở gần đây" nằm trong menu Mở.
5. **Board:**
   - một board mô phỏng mỗi dự án; board thứ hai thì hỏi thay;
   - khi thay, dây theo tên chân giữ lại được thì giữ, còn lại đánh dấu đỏ;
   - board chỉ hình thêm tự do.
6. **Chọn, bảng thuộc tính và menu chuột phải**, theo đúng danh sách ở 22.4:
   - double-click board mở tab Code;
   - khi Run, bảng thuộc tính có điều khiển của linh kiện đang chọn.
7. **Nối dây:**
   - click chân → chân (đã có), hoặc chọn chân trong bảng thuộc tính;
   - menu "Nối dây" tô sáng chân trống và chân board hợp lệ.
8. **Mẫu & bài tập:**
   - mở ví dụ thì dựng đủ cảnh (board + part + dây) rồi mở code;
   - lab thì thêm tab Bài tập;
   - hỏi trước khi bỏ dự án chưa lưu.
9. **Tương thích (22.5):**
   - giữ `__vhalScene3d` và các hook;
   - giữ dataset widget, `#serial-output`, `#fw-status-badge`;
   - `#board-select` và `#example-select` vẫn trong DOM và vẫn chạy được;
   - dự án cũ mở giống trước.

Gợi ý thứ tự làm: bố cục + dock trước (giữ mọi thứ chạy), rồi bảng nhóm + kéo thả, rồi bắt đầu trống + luồng board, cuối cùng là menu và bảng thuộc tính.

## Test
Viết `web-ui/tests/test_f7_studio.py`. Chạy với bridge thật + Chrome CDP SwiftShader, **chuột thật** (CDP `Input.dispatchMouseEvent`, kéo từ bảng vào canvas):
- trang mở ra bàn trống, Run mờ;
- nhóm đúng `category`; tìm "lcd";
- kéo F446 + DHT22 + LCD 1602 + nút vào bàn;
- chuột phải → Cấu hình; nối dây bằng click chân;
- Run, LCD hiện nhiệt độ, đổi nhiệt độ thì LCD đổi;
- kéo ESP32 vào thì hỏi thay;
- lưu → tải lại → mở gần đây giống hệt;
- mở `09_conveyor` từ menu thì chạy được.

**Hồi quy:**
- test của bạn F1–F6;
- `coordination/f1..f6_accept_final.py`, `f1_accept_combos.py`;
- `coordination/ui_check.py`.

Script nghiệm thu `coordination/*` là của Claude; nếu bố cục mới làm chúng hỏng, **đừng sửa**. Ghi rõ trong báo cáo: script nào, bước nào, vì sao (ví dụ "widget encoder giờ nằm trong tab Bảng mạch, cần mở tab trước"). Claude sẽ sửa.

**Chạy tuần tự, không chạy cùng lúc với agent khác.** Trước khi chạy test emulator, kiểm không còn tiến trình `renode`/`qemu` sót lại.

## Việc sửa sau nghiệm thu (Claude, 2026-11-26)
Claude chạy `coordination/f7_accept_final.py` (chuột/phím thật, 1440×900): **21/22**. F7 chưa đóng vì G-F7-1.

- **G-F7-1 (chặn): mở/đóng bảng thuộc tính làm khung 3D đổi kích thước, cảnh dịch dưới con trỏ.**
  - Đo được: click chân DATA của DHT (bảng thuộc tính đang đóng) → linh kiện được chọn, bảng bên phải mở → chân PA0 trên board dịch **316 px**. Cú click thứ hai của người dùng rơi vào chỗ trống, lệnh nối bị hủy, không có thông báo.
  - Cùng nguyên nhân: chuột phải lên DHT nằm trên tấm fomex đôi khi mở menu của **tấm**. Trên Windows, `contextmenu` tới lúc nhả chuột; lúc nhấn chuột, linh kiện đã được chọn và bảng đã mở, nên cảnh đã dịch.
  - Đây cũng là lý do chính các script F3/F5 cũ trượt (mục 3 trong báo cáo của bạn), và vì sao T4c của `test_f7_studio.py` phải gán chân bằng `setInstancePin` khi click 3D hỏng.
  - **Cách sửa đề xuất:** bảng thuộc tính nằm **đè lên** mép phải của mặt bàn (overlay), không đổi kích thước canvas. Nếu vẫn muốn co canvas thì phải giữ nguyên vị trí màn hình của điểm đang ở dưới con trỏ.
  - **Kiểm:** `f7_accept_final.py` mục "cảnh 3D không dịch dưới con trỏ (≤ 3 px)"; `test_f7_studio.py` T4c **bỏ** nhánh `setInstancePin` dự phòng, phải nối được DHT bằng hai cú click 3D khi bảng thuộc tính đang đóng.
- **G-F7-2 (không chặn): điều khiển khi chạy.** Click một linh kiện khi firmware đang chạy thì mở bảng nổi 3D (F2) và rút widget khỏi bảng thuộc tính, nên phần "điều khiển" của bảng thuộc tính trống. Spec 22.3 đặt điều khiển trong bảng thuộc tính. Chọn một chỗ, không để bảng thuộc tính trống: đề xuất giữ widget trong bảng thuộc tính, bảng nổi 3D chỉ mở khi double-click hoặc khi bảng thuộc tính đang đóng.
- **G-F7-3: test của bạn** còn kỳ vọng bố cục trước F7: `test_f1_workbench.py` (3 ca), `test_f4_workbench.py` Scenario 1, `test_f5_parts.py` F5-1. Sửa kỳ vọng theo F7 (không sửa UI cho khớp test cũ).

Claude đã sửa `coordination/ui_check.py` cho bàn trống. Sau khi bạn sửa G-F7-1, Claude chạy lại F3/F5/F6 accept; script nào còn trượt vì bố cục thì Claude sửa.

Sau khi xong G-F7, mới bắt đầu G1 (`BRIEF_G1_GEMINI.md`).

## Báo cáo
Ghi vào `web-ui/REVIEW_F7_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- danh sách script `coordination/*` cần Claude sửa (nếu có);
- ảnh:
  - bàn trống lúc mở;
  - bảng nhóm đang kéo một linh kiện (thấy bóng mờ);
  - menu chuột phải;
  - mạch F446 + DHT + LCD đang chạy.
