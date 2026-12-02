# Brief E3 — Gemini (`web-ui/`)

Giai đoạn E3: chấm bài ESP32 trên QEMU + tiến độ/hủy chấm bài. Hợp đồng: **PROJECT_SPEC mục 14**, đọc trước khi làm. Người dùng chốt: bạn và Codex làm trước, Claude làm runtime QEMU sau. Chỉ sửa `web-ui/`.

Codex làm phía bridge (14.3) cùng lúc với bạn. Trong lúc chờ, bạn được dùng server giả để phát triển, nhưng **test nghiệm thu phải chạy với bridge thật** sau khi Codex xong.

## 1. Tiến độ và hủy chấm bài (14.4)
- Mỗi lượt chấm sinh `grade_id` mới, gửi kèm `POST /api/grade`; chỉ xử lý `grade_progress` có đúng `grade_id` đó (tab khác chấm thì bỏ qua).
- Hiện giai đoạn: "Đang chờ…", "Đang biên dịch…", "Đang chạy test k/N", kèm thanh tiến độ.
- Danh sách test của lab điền dần đạt/không đạt theo `index` khi sự kiện tới. Kết quả cuối vẫn lấy từ phản hồi `POST /api/grade`.
- Nút **Hủy** trong lúc chấm → `POST /api/grade/cancel`. Phản hồi `cancelled: true` hiện "Đã hủy chấm bài" kiểu trung tính, không hiện như 0 điểm. Sau khi hủy, chấm lại được ngay.
- Mất `/ws` giữa chừng: vẫn chờ phản hồi cuối, chỉ không có tiến độ. Demo Mode (`?mock=1`) không gọi API mới.
- Tên test hiển thị bằng `textContent` (không đưa vào `innerHTML`).

## 2. Chấm trên QEMU tự mở khi runtime xong
UI hiện đã khóa/mở theo `features` (dùng chung `getLabGradingSupport`), nên khi QEMU có `virtual_clock` thì nút Chấm bài và dòng "Chấm được" tự có QEMU. Bạn chỉ cần thêm test:
- `esp32_arduino` + `lab06_lcd_dht` và `esp32_idf` + `lab01_blink`, Firmware thật. Đọc `features` từ `/api/boards`:
  - chưa có `virtual_clock` → nút khóa, dòng "Chấm được" có ghi chú "QEMU: chưa có đồng hồ ảo";
  - có `virtual_clock` → nút mở, dòng có "· QEMU", và chấm lời giải qua UI được 10/10.

## Test bắt buộc (bridge thật, lưu trong `web-ui/tests/`)
- Native, `generic` + `lab02_button` (lời giải): có `build` rồi `tests` tới N/N; danh sách test đủ dấu đạt; tổng 10/10.
- Renode, `nucleo_f446re` + `lab06_lcd_dht` (lời giải `solutions/nucleo.c`, chấm ~40 s): thấy số test tăng dần **trước khi** phản hồi cuối về.
- Renode, hủy giữa lúc đang chạy test → "Đã hủy chấm bài", nút Chấm bài mở lại, chấm lại ngay được 10/10.
- Phần QEMU ở mục 2 (đúng ở cả hai trạng thái).
- Bố cục 1366×768 (OLED + LED vẫn thấy, không cuộn) và 420 px (không tràn ngang) khi đang chấm, có thanh tiến độ và nút Hủy.
- `coordination/ui_check.py` vẫn 58/58.

## Báo cáo
Ghi vào `web-ui/REVIEW_E3_REPORT.md`: file đổi, cách kiểm, kết quả thật, ảnh chụp 1366×768 và 420 px lúc đang chấm.
