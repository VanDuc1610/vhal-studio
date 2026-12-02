# Báo cáo Giai đoạn A — `web-ui/`

## 1. File đã thay đổi / tạo mới (chỉ trong `web-ui/`)
- `web-ui/markdown.js` *(mới)*:
  - Bộ render Markdown tối giản tự viết (`window.renderSafeMarkdown`), không dùng CDN.
  - Hỗ trợ đúng tập con mục 10.5: tiêu đề (`#`, `##`, `###`), đoạn văn, danh sách không thứ tự (`-`, `*`) và có thứ tự (`1.`), chữ đậm (`**...**`), code inline (`` `...` ``), khối code (```` ``` ````), bảng (`| ... |`).
  - **Chống XSS:** escape toàn bộ ký tự HTML (`&`, `<`, `>`, `"`, `'`) trên mọi văn bản thô trước khi bọc bằng các thẻ an toàn. Bảng và khối code được bọc container `overflow-x: auto` để không tràn ngang trên màn hình 420 px.
- `web-ui/index.html`:
  - Nạp `markdown.js` trước `board.js` và `app.js`.
  - Thêm panel `#labs-panel` ("Bài tập & Chấm tự động", mặc định `hidden`, chỉ hiện khi `GET /api/labs` thành công) nằm ngay dưới `.workspace` để giữ nguyên vị trí OLED và 8 LED trên màn hình `1366×768`.
  - Gồm: danh sách bài tập `#lab-list`, vùng đề bài `#lab-readme`, nút **Nạp code mẫu** `#btn-load-starter`, nút **Chấm bài** `#btn-grade`, thanh tổng điểm `#grade-summary`, danh sách test & kết quả `#lab-tests-list`.
- `web-ui/styles.css`:
  - Style cho panel bài tập, thẻ lab, Markdown (`.md-h1..3`, `.md-table-wrap`, `.md-pre`), trạng thái chấm (`.grade-running`, `.grade-perfect`, `.grade-partial`, `.grade-zero`, `.grade-error`), từng dòng test đạt/trượt và ngăn mở rộng `UART Output` / `Warnings`.
  - Responsive 1 cột dưới `1020px`, không tràn ngang ở `420px`.
- `web-ui/app.js`:
  - Gọi `GET /api/labs` song song với `GET /api/boards` và `GET /api/examples`; nếu `GET /api/labs` lỗi/404 (bridge cũ) thì ẩn `#labs-panel` và chạy như vòng B.
  - Lọc danh sách lab hỗ trợ board đang chọn (`lab.boards.includes(selectedBoardId)`), sắp xếp theo `order`, nhớ lab đã chọn **theo từng board** trong `localStorage` (`vhal_selected_labs`, bọc `try/catch`).
  - Nút **Nạp code mẫu** nạp `starters[board]` (hỏi `window.confirm` khi editor đã bị sửa); tự ẩn khi lab không có starter cho board đang chọn.
  - Nút **Chấm bài** gửi `POST /api/grade` với `{"code", "board", "lab"}`:
    - Trong lúc chấm: khóa nút, đổi chữ thành `"Đang chấm…"`, không dừng firmware đang Run trên board ảo và không xóa Serial Monitor.
    - `ok: true`: hiển thị `score / max_score` (nổi bật khi đạt tối đa), từng dòng test với `earned / points`, lỗi `failure.desc` + `failure.message` + `t` (ms) cho test trượt; bấm vào test để mở `uart` (giữ nguyên xuống dòng) và `warnings`; nếu có `build_log` thì hiện ở `#compiler-log` dạng warning.
    - `ok: false`: hiển thị `error` ở `#compiler-log` giống khi Run lỗi.
    - Lỗi HTTP/mạng: báo lỗi rõ ràng và mở khóa nút.
  - Demo Mode: vô hiệu hóa nút **Chấm bài** kèm tooltip `"Cần bridge để chấm bài"`.
- `web-ui/REVIEW_A_REPORT.md`: file báo cáo này.

## 2. Cách đã test & Kết quả thật
Thực hiện sau lần sửa code cuối cùng:
1. Kiểm tra cú pháp JavaScript:
   - Lệnh: `node --check web-ui/markdown.js; node --check web-ui/board.js; node --check web-ui/app.js`
   - Kết quả: thoát với mã `0`.
2. Kiểm thử tự động với bộ dữ liệu mẫu `coordination/samples/` qua Chrome Headless CDP (`test_phase_a_ui.py`):
   - **15/15 kịch bản Phase A mock pass** (0 lỗi JS console/runtime):
     - Hiện đúng 4 lab theo `order` cho `generic`, lọc theo board và nhớ lab theo từng board qua `localStorage`.
     - Markdown render đầy đủ bảng, khối code, danh sách, đậm, code inline; kiểm thử tiêm `<img src=x onerror="window.__xss=1">` bị escape hoàn toàn (`imgCount = 0`, `xssFlag = false`).
     - "Nạp code mẫu" hỏi xác nhận khi editor đã sửa; ẩn nút khi lab không có starter cho board đang chọn.
     - Trạng thái đang chấm khóa nút & hiện `"Đang chấm…"`.
     - Hiển thị đúng cả 4 mẫu: `grade_full_score.json` (10/10, `.grade-perfect`, giữ nguyên firmware đang chạy và Serial), `grade_partial.json` (8/10, hiện `desc`/`message`/`t`, click mở `uart` giữ nguyên xuống dòng và `warnings`), `grade_hang.json` (0/10, hiện lỗi treo + `build_log` warning), `grade_build_error.json` (`ok: false` hiện lỗi vào `#compiler-log`), cùng test lỗi HTTP 500 mở khóa nút.
     - Demo Mode vô hiệu hóa "Chấm bài" với tooltip `"Cần bridge để chấm bài"`.
     - Layout `1366×768`: `oled.bottom = 321.7 <= 768`, `led.bottom = 480.2 <= 768`, không tràn ngang (`1351 <= 1366`).
     - Layout `420×900`: `scrollWidth = 405 <= 420`, không tràn ngang khi mở panel Bài tập và kết quả chấm.
3. Kiểm thử tích hợp thật với `bridge.server:app` + fallback bridge cũ qua Chrome Headless CDP (`test_phase_a_real.py`):
   - **8/8 pass** (0 lỗi JS console/runtime):
     - Chạy `01_blink_button.c` trên board ảo, nạp code mẫu `lab01_blink` và bấm **Chấm bài**: ra `0 / 10 đ` kèm thông điệp lỗi, trong khi firmware đang Run vẫn giữ trạng thái `running`, LED1 tiếp tục nháy `ON`/`OFF` và Serial Monitor không bị xóa.
     - Chấm lời giải tham chiếu `c-runtime/labs/lab01_blink/solutions/generic.c` → `10 / 10 đ` (`.grade-perfect`).
     - Chấm lời giải tham chiếu `c-runtime/labs/lab01_blink/solutions/nucleo.c` trên board `nucleo_f446re` → `10 / 10 đ` (`.grade-perfect`).
     - Giả lập bridge cũ (`GET /api/labs` trả `404`): `#labs-panel` tự ẩn, bộ chọn board vẫn hoạt động bình thường, 0 lỗi console.

## 3. Ảnh chụp kiểm tra layout
- `1366×768`: `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_a_1366x768.png`
- `420×900` (panel Bài tập + kết quả chấm): `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_a_420_labs.png`

## 4. Điểm lệch so với spec
- Không có điểm lệch so với `PROJECT_SPEC.md` mục 10.6–10.7 và `coordination/BRIEF_A_GEMINI.md`.
- Ghi chú cấu trúc: tách bộ render Markdown sang `web-ui/markdown.js` (nạp trực tiếp qua `<script defer>`, không cần build step/CDN) để dễ bảo trì và kiểm soát escape HTML tập trung.
