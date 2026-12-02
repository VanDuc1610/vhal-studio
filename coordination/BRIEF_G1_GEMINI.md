# Brief G1 — Gemini (`web-ui/`)

G1 cho phép **nhiều board (1–4) trong một dự án**, mỗi board là một **node** có code, đấu dây, Serial và Run riêng, chạy song song. Chưa có dây giữa các board (G2). Hợp đồng ở **PROJECT_SPEC mục 23**, đọc hết 23.1–23.8; phần của bạn là **23.6**. Chỉ sửa `web-ui/`.

Định hướng chung của người dùng: `coordination/ROADMAP.md`, mục "Giai đoạn G, H, I". Tóm tắt: tool để sinh viên thử một sản phẩm nhúng trước khi mua linh kiện, nên một sản phẩm hay có nhiều vi điều khiển.

**Bắt đầu sau khi F7 đóng.** Claude đang nghiệm thu F7; nếu có việc sửa F7 (G-F7-x) thì làm trước, rồi mới làm G1.

Runtime (Claude) **đã xong**: `system.json` không còn bị lọc ở runtime, nên **bộ lọc file của `project.js` cũng phải giữ `system.json`** (13.2, 23.3). Ví dụ hai board ở `c-runtime/examples_multi/01_two_boards/`, bridge sẽ trả trong `/api/examples` với `multi: true` (23.7); đưa vào menu "Mẫu & bài tập".

Bridge (Codex) làm song song với bạn. Trong lúc chờ: tự tách file theo luật 23.2 trong trình duyệt **chỉ để hiển thị**; mọi kiểm tra và tách file khi Run phải qua bridge (`/api/project/system`, `node` trong `/api/run`). Sự kiện `/ws` thiếu `node` coi là `"main"`.

## Việc
1. **Mô hình dữ liệu trong `projectStore`:**
   - danh sách node `{id, name, board, dir}`; `system.json` đọc/ghi theo 23.2;
   - instance có `node`; `scene.json` schema 4 (`boards` thay `board`) **chỉ khi** có `system.json`;
   - chuyển một board → nhiều board và ngược lại trong **một** lệnh Undo (23.6);
   - dự án một board lưu ra **y hệt từng byte** như F7.
2. **Thêm board:** kéo board thứ hai → hỏi Thêm (mặc định) / Thay / Hủy; tối đa 4; nhãn tên node nổi trên board ở 3D và 2D.
3. **Linh kiện thuộc node:** nối chân đầu tiên quyết định node; nối sang board khác bị từ chối với đúng câu ở 23.6; `max` tính theo node.
4. **Run/Stop:** Run ở thanh trên chạy tất cả; chuột phải board có Run/Stop riêng; huy hiệu trạng thái theo node; lỗi biên dịch theo node.
5. **Code + Đấu dây + bảng thuộc tính** theo node (cây file nhóm theo node; double-click board mở thư mục node).
6. **Serial:** chọn node + "Tất cả" (tiền tố tên node); gửi chữ tới node đang chọn.
7. **Sự kiện và điều khiển:** widget/hình 3D chỉ nhận sự kiện của node mình; mọi input gửi kèm `node`.
8. **Lưu/mở/zip** theo bố cục 23.2; mở dự án có `system.json` dựng đủ board.
9. **Hook:** `__vhalStore.nodes()`, `__vhalScene3d.screenPos({node, pin})`; giữ mọi hook cũ.

Gợi ý thứ tự: mô hình dữ liệu + lưu/mở (có test byte-identical cho dự án một board) → thêm board + nhãn → linh kiện theo node → Run/Serial theo node → menu và bảng thuộc tính.

## Test
Viết `web-ui/tests/test_g1_multiboard.py`, bridge thật + Chrome CDP SwiftShader, **chuột thật**, theo đúng 8 mục ở 23.8:
- thêm board, Undo/Redo;
- dựng F446 + DHT22 + LCD và ESP32 + nút + servo bằng click chân 3D; từ chối nối chéo;
- Run tất cả; LCD theo nhiệt độ; nút ESP32 quay servo; hai node không ảnh hưởng nhau;
- Stop riêng một node; Serial "Tất cả" và theo node;
- F446 Renode + ESP32 Mô phỏng nhanh; node thứ hai Firmware thật thì hiện thông báo 409;
- lưu zip → tải lại → mở: giống hệt;
- dự án một board F7 lưu ra y hệt từng byte.

**Hồi quy:** test của bạn F1–F7; `coordination/f1..f6_accept_final.py`, `f1_accept_combos.py`; `coordination/ui_check.py`. Script `coordination/*` là của Claude; nếu hỏng vì G1 thì **đừng sửa**, ghi rõ script, bước, lý do trong báo cáo.

**Chạy tuần tự, không chạy cùng lúc với agent khác.** Trước khi chạy test emulator, kiểm không còn tiến trình `renode`/`qemu` sót lại.

## Báo cáo
Ghi vào `web-ui/REVIEW_G1_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- script `coordination/*` cần Claude sửa (nếu có);
- ảnh: hai board trên bàn có nhãn; hộp hỏi Thêm/Thay; hai board đang chạy (LCD + servo); Serial "Tất cả".
