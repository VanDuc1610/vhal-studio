# Brief giai đoạn D cho Gemini — `web-ui/`

Đọc **PROJECT_SPEC mục 12** (hợp đồng), nhất là 12.4 và 12.7. Chỉ sửa trong `web-ui/`. Mục tiêu chung nằm ở `coordination/ROADMAP.md`.

## Bối cảnh
- Board STM32 và ESP32 giờ chạy được **firmware thật** trong emulator (Renode cho STM32, QEMU cho ESP32), bên cạnh chế độ mô phỏng nhanh hiện có.
- Sự kiện trên `/ws` **giống hệt** chế độ native, nên LED/OLED/Serial/LED 7 đoạn/buzzer hiện tại dùng lại nguyên vẹn. `ready` có thêm `"emulator": "renode" | "qemu"`.
- `GET /api/boards`: mỗi board có thêm `emulator`: `{"emulator": "renode", "available": true, "features": ["gpio", "pwm", "uart", "btn", "exti", "adc", "i2c", "oled", "temp", "seg7", "tone", "virtual_clock"]}`, hoặc `null` (`generic`).
- Mẫu: `coordination/samples/api_boards.json` (cũ) — Codex sẽ bổ sung khóa `emulator`. Trong lúc chờ, dùng mock theo đúng hình dạng trên.

## Việc cần làm
1. **Công tắc chế độ** cạnh nút Run, chỉ hiện khi `board.emulator?.available`:
   - "Mô phỏng nhanh" (mặc định) / "Firmware thật".
   - Nhớ theo từng board trong `localStorage` (bọc try/catch như các chỗ khác).
   - Gửi `"engine": "native" | "emulator"` trong `POST /api/run` và `POST /api/grade`.
2. **Trạng thái chờ** ở chế độ firmware thật:
   - Trong lúc `/api/run` chưa trả lời: "Đang biên dịch firmware thật…" (có thể ~15 s với ESP32, lần đầu STM32 ~30 s).
   - Sau khi `/api/run` trả `ok` mà chưa có `ready`: "Đang khởi động Renode…" / "Đang khởi động QEMU…".
   - Khi `ready` có `emulator`: nhãn nhỏ `Renode` / `QEMU` trên board. Chế độ native thì không có nhãn.
3. **Linh kiện không hỗ trợ:** khi chạy firmware thật, linh kiện không có trong `features` thì làm mờ và có tooltip "Chưa hỗ trợ trên QEMU" (QEMU hiện không có `oled`, `temp`, `seg7`, `i2c`). Thanh trượt nhiệt độ bị khóa trong trường hợp đó. Chuyển về native thì mọi thứ bình thường lại.
4. **Nút "Chấm bài"** ở chế độ firmware thật: chỉ bật khi `features` có `virtual_clock`; ngược lại khóa kèm tooltip "Chấm bài trên QEMU chưa hỗ trợ — dùng Mô phỏng nhanh".
5. **Serial:** ESP32 trên QEMU in log ROM/bootloader thật (`ets Jul 29 2019…`, `rst:0x1…`). Hiện bình thường, không lọc.
6. Việc còn mở từ giai đoạn C, làm luôn nếu tiện: dấu hai chấm của LED 7 đoạn khi **tắt** đang vẽ hơi sáng (" 31.5" nhìn như "3:1.5"); làm mờ hơn nữa hoặc ẩn hẳn.

## Test bắt buộc (thêm vào bộ kiểm tra UI của bạn; điều phối sẽ chạy `coordination/ui_check.py`)
- Board `generic`: không có công tắc.
- Board `nucleo_f446re`: có công tắc; chọn "Firmware thật", Run ví dụ 01 → thấy nhãn `Renode`, Serial có `NUCLEO-F446RE`, nhấn B1 → LED0 sáng.
- Reload trang → công tắc giữ lựa chọn theo board.
- Board `esp32_arduino` ở chế độ firmware thật: OLED / nhiệt độ / LED 7 đoạn bị làm mờ, nút Chấm bài bị khóa; chuyển về native → bình thường lại.
- Chế độ native: mọi ca cũ của `ui_check.py` vẫn qua.

## Báo cáo
Ghi vào `web-ui/REVIEW_D_REPORT.md`: file thay đổi, ảnh chụp hoặc mô tả từng trạng thái, cách bạn đã kiểm tra, điểm lệch so với spec.
