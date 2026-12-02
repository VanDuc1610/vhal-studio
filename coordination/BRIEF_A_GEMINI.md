# Brief giai đoạn A cho Gemini — `web-ui/`

Đọc **PROJECT_SPEC mục 10.6–10.7** trước. Chỉ sửa trong `web-ui/`.

## Bối cảnh
- Giai đoạn A thêm phần **bài tập + chấm tự động**:
  - Học viên chọn một lab, đọc đề, nạp code mẫu, viết code rồi bấm "Chấm bài".
  - Bộ chấm chạy firmware trên bridge với **đồng hồ ảo**, nên kết quả giống hệt nhau trên mọi máy, và trả về báo cáo từng test.
- **Bạn không cần chờ Codex.** `coordination/samples/` có dữ liệu thật, đúng schema:
  - `api_labs.json`: response của `GET /api/labs` (4 lab, đề Markdown, code mẫu cho từng board).
  - `grade_full_score.json`: đạt điểm tối đa.
  - `grade_partial.json`: trượt một test.
  - `grade_hang.json`: firmware treo, mọi test 0 điểm.
  - `grade_build_error.json`: build lỗi (`ok: false`).

  Nên làm thêm chế độ mock (VD `?mock=1` hoặc Demo Mode) trả các file này để phát triển và test UI.

## Việc cần làm
1. **Panel "Bài tập"**, chỉ hiện khi `GET /api/labs` thành công.
   - Danh sách lab **hỗ trợ board đang chọn** (`boards` chứa board id), sắp theo `order`, hiện `title` và `summary`.
   - Lab được chọn: hiện đề bài (`readme`) bằng **bộ render Markdown tự viết**, hỗ trợ đúng tập con ở 10.5: tiêu đề, đoạn, danh sách, đậm, code inline, khối code, bảng.
     - **Escape HTML trước khi render.** Không dùng `innerHTML` với chuỗi chưa escape.
     - Không dùng CDN.
   - Hiện danh sách test kèm điểm (`tests`, `max_score`) để học viên biết sẽ bị chấm gì.
   - Nút **"Nạp code mẫu"** nạp `starters[board]`, có hỏi xác nhận khi editor đã bị sửa. Lab không có starter cho board đó thì ẩn nút.
   - Nhớ lab đã chọn **theo từng board** trong `localStorage`, bọc `try/catch` như vòng B.
2. **Nút "Chấm bài"**: gửi `POST /api/grade` với `{"code", "board", "lab"}`.
   - Trong lúc chấm: khóa nút, hiện trạng thái "Đang chấm…". Board STM32/ESP32 có thể mất 5–10 s.
   - `ok: true`:
     - Hiện tổng điểm `score / max_score`, nổi bật khi đạt tối đa.
     - Mỗi test một dòng: đạt/không, điểm `earned / points`.
     - Test fail: hiện `failure.desc`, `failure.message` và `t` (ms).
     - Bấm vào một test thì mở `uart` (giữ nguyên xuống dòng) và `warnings`.
   - `ok: false`: hiện `error` trong khu vực compiler log, giống như khi Run lỗi.
   - Lỗi mạng hoặc HTTP: báo lỗi rõ ràng và mở khóa nút.
   - Chấm bài **không** dừng firmware đang chạy trên board ảo, và không xóa Serial Monitor.
3. **Demo Mode:** "Chấm bài" bị vô hiệu hóa, có tooltip "Cần bridge để chấm bài".

## Ràng buộc giữ nguyên
- 1366 × 768: OLED và 8 LED vẫn nằm trong khung nhìn, không phải cuộn.
- 420 px: không tràn ngang.
- Bridge cũ (không có `/api/labs`) thì ẩn panel; mọi thứ khác chạy như vòng B.
- Không có lỗi JS trong console. `node --check` sạch.

## Test bắt buộc (Chrome headless qua CDP như vòng trước, chạy với bridge thật khi Codex xong, trước đó dùng mock)
- Chọn board → danh sách lab đúng board → chọn lab thì đề bài render đúng (có bảng, khối code). Thử chèn `<img onerror>` vào readme mock để chắc chắn bị escape.
- Nạp code mẫu (có hỏi xác nhận khi editor đã sửa).
- Hiển thị đúng 4 file mẫu: điểm tối đa, một phần, treo, build lỗi.
- Bridge thật:
  - Chấm lời giải tham chiếu (`c-runtime/labs/<lab>/solutions/...`) → điểm tối đa.
  - Chấm code mẫu → điểm thấp, có thông điệp.
  - Trong lúc chấm, LED và Serial của firmware đang Run vẫn cập nhật.
- Layout 1366 × 768 và 420 px như trên, có ảnh chụp.

## Báo cáo
Ghi vào `web-ui/REVIEW_A_REPORT.md`: file thay đổi, cách test, kết quả thật, ảnh chụp (đường dẫn), và điểm lệch so với spec.
