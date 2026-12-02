# Brief giai đoạn B cho Gemini — `web-ui/`

Đọc `PROJECT_SPEC.md` **mục 9** và `c-runtime/boards/boards.json`. Chỉ sửa trong `web-ui/`. Mục tiêu tổng thể: `coordination/ROADMAP.md`.

## Việc cần làm
1. **Bộ chọn board** đặt cạnh Lab selector, dữ liệu lấy từ `GET /api/boards`.
   - Mặc định dùng board đã chọn lần trước (lưu `localStorage`, bọc `try/catch`); nếu chưa có thì `generic`.
   - Nếu API chưa có (bridge cũ) thì ẩn bộ chọn và hoạt động như hiện tại.
2. **Lọc ví dụ theo board:** `GET /api/examples` giờ có trường `board`, Lab selector chỉ hiện ví dụ của board đang chọn. Đổi board thì nạp ví dụ đầu tiên của board đó, hỏi xác nhận nếu editor đã bị sửa.
3. **Run** gửi `{"code", "board"}`.
4. **Nhãn chân thật:**
   - LED, nút và ADC dùng `label` trong profile (VD `PA5 · D13 · LD2`, `GPIO0 · BOOT`, `PA0 · A0 · ADC1_IN0`).
   - Tiêu đề board ảo lấy theo `name`.
   - Dòng phụ Serial lấy theo `uart`.
   - Nhãn dài thì xuống dòng hoặc cắt kèm `title` tooltip, không được làm vỡ layout ở 420px.
5. **Gợi ý nhỏ theo board** (tùy chọn):
   - `stm32f4`: "Dán được `main.c` từ CubeMX (HAL)".
   - `esp32_arduino`: "Khai báo hàm trước khi dùng".
   - `esp32_idf`: "Viết `void app_main(void)`".
6. **Editor:** nếu board có `lang: "cpp"`, đổi nhãn ngôn ngữ thành C++ (nếu UI có hiển thị).
7. **Demo Mode:** giữ như cũ, không cần mô phỏng theo board.

## Kiểm tra trước khi báo xong
- Đổi qua lại cả 5 board: nhãn đổi đúng, danh sách lab đúng, không lỗi console.
- Ở 420px không tràn ngang với nhãn dài nhất (`PA0 · A0 · ADC1_IN0`, `NUCLEO-F446RE (STM32F446RE, 180 MHz)`).
- Với bridge cũ (không có `/api/boards`): UI vẫn chạy như vòng 2.

## Báo cáo
Ghi vào `web-ui/REVIEW_B_REPORT.md`: file thay đổi, cách đã test, điểm lệch so với spec. (Vòng 2 bạn không gửi báo cáo, lần này cần có.)
