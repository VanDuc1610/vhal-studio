# Brief giai đoạn E1 cho Gemini — `web-ui/`

Đọc **PROJECT_SPEC mục 13** (hợp đồng), nhất là 13.2, 13.5, 13.6 và 13.10. Chỉ sửa trong `web-ui/`. Mục tiêu chung: `coordination/ROADMAP.md`.

## Bối cảnh
- Người dùng giờ mở **cả thư mục dự án** thay vì dán một file, và **đấu dây** linh kiện vào chân tùy ý bằng `vhal.json`.
- Board ảo hiện linh kiện và nhãn chân **theo đấu dây**.
- Bridge thêm `files` trong Run/Chấm bài, `POST /api/project/analyze`, ví dụ dạng dự án, và `pins` / `wiring` / `i2c_buses` trong `/api/boards` (Codex làm song song).
- Dữ liệu mẫu để mock trong lúc chờ:
  - `coordination/samples/api_boards_e1.json`: board có `pins` và `wiring`.
  - `api_project_analyze.json` và `api_project_analyze_error.json`.
  - `events_e1.json`: sự kiện `lcd` / `servo` / `rgb`, input `dht` / `distance`.
- Dự án mẫu thật để thử kéo-thả:
  - `c-runtime/examples/nucleo_f446re/05_cubemx_uart_adc_dma/`
  - `c-runtime/examples/esp32_arduino/04_multi_file_sketch/`

## Phần 1 — E1.1: dự án + đấu dây
1. **Dự án nhiều file:**
   - Cây file cạnh editor; mở file bằng tab; thêm, đổi tên, xóa file; đánh dấu file chính.
   - Board một file như cũ = dự án một file (nút Run/Chấm bài không đổi cách dùng).
2. **Mở dự án:** chọn thư mục (`<input webkitdirectory>`), kéo-thả thư mục (`webkitGetAsEntry`), hoặc file `.zip`.
   - Giải nén bằng `DecompressionStream("deflate-raw")` hoặc thư viện vendored trong `web-ui/` kèm license. Không tải từ CDN lúc chạy.
   - Áp **danh sách bỏ qua 13.2 ngay ở trình duyệt**, nên `Drivers/` của CubeMX (hàng nghìn file) không bị đọc. Giới hạn 300 file, 4 MB.
3. **Sau khi mở:** gọi `/api/project/analyze`.
   - Board đoán được khác board đang chọn → hỏi trước khi đổi.
   - Hiện kiểu dự án, lý do nhận board (`board_reason`), số file bị bỏ qua (bấm xem được danh sách + lý do), và lỗi nếu có.
4. **Run / Chấm bài gửi `files`** (dự án một file vẫn gửi `files`, hoặc `code` như cũ).
   - Dự án được nhớ qua lần tải lại (IndexedDB, bọc try/catch; lỗi thì chỉ mất tính năng nhớ).
   - Có nút xuất `.zip` (zip kiểu "store", không nén, là đủ).
5. **Bảng đấu dây:**
   - Mỗi linh kiện một dòng, ô chọn chân lấy từ `pins` của board, lọc theo `caps`: ADC chỉ chân có `adc`; LED/servo/RGB/buzzer không cho chân `input_only`.
   - Bật/tắt từng linh kiện; I2C STM32 chọn `bus` trong `i2c_buses`, ESP32 chọn `sda` / `scl`; địa chỉ thiết bị I2C.
   - Sửa bảng = ghi `vhal.json` trong dự án (tạo nếu chưa có); sửa `vhal.json` bằng tay thì bảng cập nhật theo.
   - Mỗi lần đổi gọi `analyze`, lỗi đấu dây hiện ngay (VD "Chân PA5 đang dùng cho cả LED0 và servo 0").
6. **Board ảo động:** chỉ hiện linh kiện có trong `wiring` đã phân giải (`plan.wiring` của `analyze`, hoặc `wiring` mặc định của board). Nhãn chân lấy từ `pins[].label` của chân được đấu (LED0 đấu PB0 → nhãn `PB0 · A3`).
7. **Ví dụ dạng dự án** (`files` trong `/api/examples`): nạp thành dự án; ví dụ một file như cũ.

## Phần 2 — E1.2: linh kiện mới (vẽ từ sự kiện; runtime đang làm, dùng `events_e1.json` để mock)
8. **LCD 16×2:**
   - Màu xanh, có đèn nền (`bl`) và `on`.
   - Font: vẽ được `0x20`–`0x7E`, `0xDF` (`°`), ký tự CGRAM `0x00`–`0x07` (`cgram`: 8 × 8 byte, 5 bit thấp); mã khác vẽ ô đặc.
   - Con trỏ `cursor: [r, c, m]`: m = 1 gạch dưới, 2 nhấp nháy, 3 cả hai.
9. **DHT:** hai thanh trượt (nhiệt độ −40..80 °C, độ ẩm 0..100 %), gửi `{"type":"dht","temp":m°C,"hum":m%}` (số nguyên). Mặc định 25 °C / 60 %.
10. **Servo (tối đa 2):** cánh tay quay theo góc `(us − 500) / 2000 × 180°`, kẹp 0–180; `us = 0` thì vẽ trạng thái thả lỏng.
11. **HC-SR04:** thanh trượt khoảng cách 2–400 cm, gửi `{"type":"distance","mm":…}` (20..4000); nút "Không có vật" gửi `mm: 0`. Mặc định 100 cm.
12. **LED RGB:** một chấm màu trộn theo `r` / `g` / `b`.
13. Linh kiện không có trong `features` khi chạy firmware thật → làm mờ như 12.7 (feature mới: `lcd`, `dht`, `servo`, `hcsr04`, `rgb`).
14. Layout: 1366×768 vẫn thấy OLED + LED không cần cuộn; 420 px không tràn ngang. Linh kiện mới có thể nằm trong khu cuộn được bên dưới.

## Test bắt buộc
- Kéo-thả thư mục CubeMX ví dụ, có kèm một thư mục `Drivers/` giả nặng → `Drivers/` không được đọc; analyze nhận `nucleo_f446re`; Run ra Serial `@ 180 MHz`.
- Bảng đấu dây của dự án đó: LED0 = PA5, LED1 = PC8, ADC = PA0/PA4. Board ảo hiện đúng 2 LED, 1 nút, 2 biến trở; không hiện LED 7 đoạn.
- Đổi LED1 sang PA5 trong bảng → báo lỗi trùng chân; đổi lại → hết lỗi; `vhal.json` trong cây file đổi theo.
- Sketch nhiều file ví dụ: mở, Run, nhấn BOOT → LED0 sáng; Serial `ping` → `pong`.
- Reload trang → dự án còn nguyên (file + đấu dây).
- Xuất `.zip` rồi mở lại `.zip` đó → cùng nội dung.
- Mock `events_e1.json`: LCD hiện `Temp: 30.5°C` / `Hum: 65%`, servo 90°, RGB cam; kéo DHT / HC-SR04 gửi đúng message.
- Mọi ca cũ của `coordination/ui_check.py` vẫn qua.

## Báo cáo
Ghi vào `web-ui/REVIEW_E1_REPORT.md`: file thay đổi, ảnh chụp hoặc mô tả từng trạng thái, cách đã kiểm tra, điểm lệch so với spec.

## Bổ sung 2026-11-20 (sau khi runtime E1.2 xong)
- Runtime E1.2 đã có ở **Mô phỏng nhanh**: kiểm live được LCD, servo, RGB, DHT, HC-SR04.
  - STM32: chọn ví dụ `05_lcd_dht_sr04.c`, `06_servo_rgb.c`.
  - ESP-IDF: `04_lcd_dht_sr04_servo.c`; generic: `05_lcd_dht_servo.c`.
- `lab06_lcd_dht` có `"requires": ["lcd", "dht"]` trong `/api/labs`. Ở chế độ Firmware thật, khóa nút Chấm bài nếu `features` thiếu một mục trong `requires`; tooltip nêu mục thiếu (VD Renode chưa có `dht`).
- Renode `features` có thêm `lcd`, `servo`, `rgb` (chưa có `dht`, `hcsr04`).

## Bổ sung 2026-11-20 (sau khi runtime E1.3 xong)
- QEMU (ESP32, Firmware thật) `features` giờ có `gpio`, `pwm`, `uart`, `btn`, `adc`, `tone`, `i2c`, `oled`, `temp`, `seg7`, `lcd`, `servo`, `rgb`, `dht`, `hcsr04`. Các linh kiện này **không** còn bị làm mờ khi chạy QEMU. Nút Chấm bài vẫn khóa vì thiếu `virtual_clock`.
- Ví dụ mới: `esp32_arduino/05_thu_vien_lcd_dht_servo.ino` dùng thư viện Arduino thật (LiquidCrystal_I2C, DHT, Adafruit SSD1306, TM1637Display, ESP32Servo). Kiểm live ở cả hai chế độ: kéo DHT / HC-SR04 → LCD, OLED, LED 7 đoạn, servo đổi theo.
  - Firmware thật: build lần đầu ~45 s, lần sau ~20 s. Trạng thái "Đang build..." phải chịu được chừng đó.
  - Ở QEMU, LCD/OLED cập nhật theo nhịp 25 ms của agent nên có thể trễ một nhịp so với Serial.
