# Brief giai đoạn C cho Codex — `bridge/`

Đọc **PROJECT_SPEC mục 11** (hợp đồng). Chỉ sửa trong `bridge/`. Mục tiêu chung nằm ở `coordination/ROADMAP.md`.

## Claude đã làm xong (dùng, không sửa)
- **Runtime giai đoạn C:**
  - Ngắt timer cho cả 4 kiểu API.
  - Bus I2C với SSD1306 + LM75.
  - TM1637, buzzer.
  - Thanh ghi STM32 (bắt từng lệnh).
  - Bộ phá kẹt cho đồng hồ ảo.
- **File nguồn mới đã khai báo trong `boards.json`:** `src/vhal_periph.c`, `boards/stm32f4/src/stm32f4_regs.c`, `boards/esp32/src/esp_idf_periph.c`, `boards/esp32/src/arduino_periph.cpp`.
- **Ví dụ mới:** `examples/04_timer_i2c_thermo.c`, `examples/nucleo_f4*/03_registers_systick.c`, `04_timer_i2c_thermo.c`, `examples/esp32_*/03_thermometer.*`.
- **Lab mới:** `labs/lab05_thermo_alarm` (5 board, 2 bài sai mẫu).
- **Bộ chấm tham chiếu `check_labs.py` đã hỗ trợ:**
  - bước `temp` và `initial.temp`;
  - điều kiện `tone` và `seg7`;
  - bảng giải mã `SEG7_CHARS` / `seg7_text`.
- **Dữ liệu mẫu:** `coordination/samples/phase_c_events.jsonl` (ghi từ firmware thật) và `api_boards.json`.
- **Kiểm tra:** `check_boards.py` 40/40 trên GCC 16, clang và gcc POSIX thật; `check_labs.py` 90/90 (mỗi lời giải của 5 lab đạt điểm tối đa trên cả 5 board).
- **Hiện trạng bridge:** `pytest bridge/tests` đang **lỗi ngay khi thu thập** (`test_grade.py`: validator từ chối `initial.temp` của lab05). Đây là thay đổi hợp đồng đã dự kiến, mục 3 bên dưới sẽ sửa. Phần chạy tương tác vẫn ổn: `live_review.py` 40/40, gồm cả 7 ví dụ mới qua `/api/run`.

## Việc cần làm
1. **Input `temp` (11.2):**
   - `/ws` nhận `{"type":"temp","val":<int m°C>}` trong `−55000..125000`; sai kiểu hoặc ngoài phạm vi thì bỏ, như `adc`.
   - Chuyển tiếp cho firmware và **lưu cache**.
   - Replay sau `ready`, trước `sync`, theo thứ tự `btn` → `adc` → `temp`.
2. **Output mới** (`tone`, `seg7`) phải tới được `/ws` nguyên vẹn. Kiểm tra lại: bridge không được lọc theo loại sự kiện.
3. **Bộ chấm (11.6):**
   - Bước `{"temp": °C}` gửi `round(°C × 1000)`; `initial.temp` cũng vậy.
   - Điều kiện `tone` (số nguyên hoặc `{"min","max"}`) và `seg7` (chuỗi, so sau khi `strip()`), dùng được cả trong `hold`.
   - Validator: `temp` là số trong −55..125 (bool không hợp lệ); `seg7` là chuỗi; `tone.min` / `tone.max` là số nguyên ≥ 0.
   - Thông điệp và `describe` viết tiếng Việt như tham chiếu.
4. **Đổi ngữ nghĩa "treo" (11.3):**
   - Với bộ phá kẹt, `labs/lab01_blink/wrong/hang.c` **không còn** bị báo "Firmware treo". Nó chạy, thời gian trôi, và test trượt vì sai output; tham chiếu cho 3/10.
   - Sửa test của bridge theo hướng này.
   - Watchdog 10.4 vẫn phải có test: dùng firmware giả (script Python) gửi `ready` rồi **im lặng không gửi `time`**.
5. **Khởi chạy firmware có thử lại:**
   - Trên máy dev, phần mềm bảo mật đôi khi khóa file `.exe` vừa build vài trăm ms, làm `CreateProcess` báo `PermissionError` (WinError 5), hoặc xóa thư mục tạm thất bại.
   - Runner và bộ chấm: gặp `PermissionError` khi khởi chạy thì thử lại tối đa ~10 s (mỗi 250 ms).
   - Dọn thư mục build: bỏ qua lỗi khóa file, nhưng không được bỏ lại process.
   - Tham khảo `retry_launch` trong `check_boards.py`.
6. **Cache build:** khóa cache phải đổi khi có file runtime mới hoặc header mới. Thêm test.

## Test bắt buộc
- **Đối chiếu tham chiếu:**
  - Mọi lab × board (gồm lab05) đạt điểm tối đa qua bridge.
  - Mọi mutant trượt đúng `must_fail`.
  - Lab05 + 2 mutant khớp `check_labs.py --grade` từng test (passed / step / `t_end`).
- **Thật, qua `/api/run` + `/ws`, với từng board:**
  - Chạy ví dụ nhiệt kế (`04_*` / `03_thermometer.*`), gửi `temp` 31500 qua `/ws`.
  - Trong 2 s phải thấy `seg7` có `data == "004f866d"` và `on == 1`, và `tone` `freq == 2000`.
  - Gửi `temp` 22000 → `seg7` `"005bdb3f"`, `tone` 0.
- **Replay:** gửi `temp` 31500 **trước** khi Run; dòng đầu sau `vhal_init()` đọc `vhal_temp_read_mc()` phải ra 31500. Viết chương trình C nhỏ in giá trị này ra UART.
- **Thanh ghi:** chạy `nucleo_f446re/03_registers_systick.c` qua `/api/run`; nhấn BTN0 → LED1 (`gpio pin 1`) đảo; LED0 nháy.
- **Validator:** các ca sai của `temp` / `tone` / `seg7`.
- **Watchdog:** dùng firmware giả như mục 4.

## Báo cáo
Ghi vào `bridge/REVIEW_C_REPORT.md`: file thay đổi, output pytest thật, thời gian chấm lab05 trên mỗi board, điểm lệch so với spec. Thấy spec hoặc tham chiếu sai thì ghi lại và báo.
