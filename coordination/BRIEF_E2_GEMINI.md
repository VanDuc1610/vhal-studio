# Brief E2 — Gemini (`web-ui/`)

Giai đoạn E2: Claude thêm DHT + HC-SR04 vào Renode (runtime). UI **không** phải đổi gì cho phần đó: `applyFeatureSupport` và luật khóa nút Chấm bài đọc `features` / `requires`, nên khi Renode có `dht`, `hcsr04` thì DHT, HC-SR04 tự hết mờ và lab06 tự chấm được trên Renode.

Việc của bạn là một việc phụ, nhỏ. Chỉ sửa `web-ui/`.

## Lab card cho biết chấm được ở đâu
Học viên hiện chỉ biết "không chấm được" khi đã chuyển sang Firmware thật và thấy nút bị khóa. Hãy cho biết trước:
- Trên lab card đang chọn (hoặc ngay dưới tiêu đề lab), một dòng nhỏ cho **board đang chọn**, ví dụ:
  - `Chấm được: Mô phỏng nhanh · Renode`
  - `Chấm được: Mô phỏng nhanh` kèm ghi chú mờ `Renode: thiếu dht` hoặc `QEMU: chưa có đồng hồ ảo`.
- Luật (giống hệt luật khóa nút Chấm bài, dùng chung một hàm, đừng viết hai lần):
  - Mô phỏng nhanh: luôn chấm được.
  - Firmware thật: board có `emulator`, `features` có `virtual_clock`, và mọi mục trong `lab.requires` đều có trong `features`.
- Board `generic` (không có emulator): chỉ hiện `Mô phỏng nhanh`.
- Đổi board / đổi lab thì dòng này cập nhật ngay.

## Test bắt buộc (với bridge thật, không mock)
- `nucleo_f446re` + `lab06_lcd_dht`: hiện ghi chú thiếu `dht` cho Renode. Khi Claude xong E2 (Renode có `dht`) thì hiện `Mô phỏng nhanh · Renode`. Test viết để đúng ở cả hai trạng thái: đọc `features` từ `/api/boards` để biết kỳ vọng.
- `esp32_arduino` + `lab06_lcd_dht`: ghi chú QEMU chưa có đồng hồ ảo.
- `generic` + `lab01_blink`: chỉ `Mô phỏng nhanh`.
- Dòng mới không làm vỡ bố cục 1366×768 (OLED + LED vẫn thấy, không cuộn) và 420 px (không tràn ngang).
- `coordination/ui_check.py` vẫn 55/55.

Lưu test trong repo (`web-ui/tests/`), không chỉ trong thư mục scratch.

## Báo cáo
Ghi vào `web-ui/REVIEW_E2_REPORT.md`: file đổi, cách kiểm, kết quả thật, ảnh chụp 1366×768 và 420 px.
