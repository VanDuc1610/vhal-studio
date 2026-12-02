# VHAL Studio

**Thử một ý tưởng sản phẩm nhúng trên máy tính trước khi mua linh kiện.**

Viết code cho STM32, ESP32, Arduino hay Raspberry Pi Pico, đặt board và linh kiện lên một bàn làm việc ảo, nối dây, bấm **Run** — rồi xem LED sáng, LCD hiện chữ, servo quay, Serial in log y như mạch thật. Dành cho sinh viên, lớp học và người làm prototype.

VHAL Studio trả lời những câu hỏi mà bạn thường chỉ biết sau khi đã mua đồ và hàn mạch:

- Code có chạy đúng không? Đúng thời gian không?
- Board có đủ chân, đúng chức năng (PWM, ADC, I2C, UART…) cho các linh kiện đã chọn không?
- Nguồn có đủ dòng, pin dùng được bao lâu, mức 3,3 V / 5 V có hợp nhau không?
- Nhiều board nói chuyện với nhau (UART, I2C, CAN, Wi-Fi, ESP-NOW) có thông không?
- Lắp tất cả vào khung có vừa không?

## Khi hoàn thành lộ trình

### Vi điều khiển
| Họ | Board |
|---|---|
| STM32 | NUCLEO-F446RE / F411RE / F401RE / L476RG, STM32F407 Discovery, Blue Pill F103, dòng G0/G4 và H7/H5 |
| ESP32 | ESP32, ESP32-S3, ESP32-C3 — Arduino và ESP-IDF |
| Arduino AVR | Uno R3, Nano, Mega 2560 |
| Raspberry Pi | Pico (RP2040), Pico 2 (RP2350) — Pico SDK và Arduino |

Dán thẳng code thật: dự án STM32CubeIDE/CubeMX (`.ioc`, `main.c` HAL), sketch Arduino, `app_main()` ESP-IDF, dự án PlatformIO hay Pico SDK (CMake). Không cần sửa code cho trình mô phỏng.

### Hai chế độ chạy
- **Mô phỏng nhanh** — code biên dịch trên máy tính, gọi API giả (HAL / Arduino / ESP-IDF / Pico SDK). Khởi động tức thì, có đồng hồ ảo để kết quả giống hệt nhau trên mọi máy.
- **Firmware thật** — chạy đúng file `.elf`/`.bin` cho chip thật trong Renode (STM32) hoặc QEMU (ESP32), đúng tới mức lệnh và thanh ghi.

### Linh kiện (~50 module)
LED, nút, biến trở, buzzer, LED 7 đoạn, OLED SSD1306, LCD 1602/2004, servo, động cơ DC (L298N, TB6612), stepper, relay, cảm biến (DHT, DS18B20, BME280, BH1750, HC-SR04, PIR, LDR, MQ-2, Hall…), ADC/IO mở rộng (ADS1115, MCP23017, PCA9685, INA219), RTC (DS1307, DS3231), cân HX711, keypad, encoder, WS2812, màn TFT SPI + cảm ứng, RFID, thẻ microSD, RS-485/Modbus… Module chưa có sẵn thì tự khai báo chân và hành vi.

### Bàn làm việc 2D / 3D
- Kéo board và linh kiện lên bàn, click chân để nối dây, hoặc "Nối theo code" để tự đấu theo chân trong code.
- 3D đúng kích thước board thật; dựng khung bằng tấm fomex, mica, thanh, khối; gắn linh kiện lên bề mặt, cửa quay theo servo; cắt và khoét lỗ trên tấm.
- Tới 4 board trong một dự án, nối với nhau bằng dây thật: hệ thống tự nhận UART, I2C, CAN, GPIO, GND và báo lỗi như ngoài đời (lệch baud, thiếu GND chung, NACK, chập nguồn…). Wi-Fi, MQTT/HTTP ra server thật, ESP-NOW giữa các ESP32.

### Kiểm tra và báo cáo
- **Kiểm điện:** mức logic, dòng từng module, thời gian dùng pin, chân chịu 5 V — kèm báo cáo "ngoài đời sẽ lỗi vì…".
- **Cấu hình kiểu CubeMX:** bảng chân, clock, ngoại vi; so cấu hình ↔ code ↔ đấu dây ↔ đo khi chạy; sinh code khởi tạo.
- **Chấm bài tự động:** bộ lab có đề, kịch bản và bộ chấm tất định — dùng cho lớp học.
- **Xuất kết quả:** sơ đồ đấu dây, code sẵn nạp, hướng dẫn lắp ráp, báo cáo khả thi.

### Sau cùng
Bản web với chia sẻ dự án có chọn người xem, và kết nối board thật (hardware-in-the-loop) để so mô phỏng với mạch thật.

## Kiến trúc
```
web-ui/      Giao diện: bàn làm việc 2D/3D (three.js), editor, Serial Monitor, chấm bài
bridge/      Máy chủ FastAPI: build, chạy, chấm bài, WebSocket tới UI
c-runtime/   Lõi mô phỏng: shim HAL/Arduino/IDF/Pico SDK, mô hình linh kiện,
             boards.json, kiểm đấu dây/điện, runner Renode & QEMU, lab, ví dụ
coordination/ Lộ trình, trạng thái, brief cho agent, kịch bản nghiệm thu
PROJECT_SPEC.md  Hợp đồng giữa các phần
```

## Chạy thử (Windows)
Cần Python 3 (đang dùng 3.14) và GCC (MSYS2 UCRT64). Firmware thật cần thêm toolchain trong `C:\vhal-tools` (Renode, QEMU-Espressif, arm-none-eabi-gcc).

```powershell
python -m venv bridge\.venv
bridge\.venv\Scripts\pip install -r bridge\requirements.txt
$env:VHAL_CC = "C:\msys64\ucrt64\bin\gcc.exe"
bridge\.venv\Scripts\python -m uvicorn bridge.server:app --port 8040
```
Mở http://localhost:8040.

## Tiến độ
Đã xong: các giai đoạn B → H2, mở rộng linh kiện P1–P3, vi điều khiển M1 (STM32 F401/F407), M2 (ESP32-S3/C3), M3 (Arduino AVR), M4 (Raspberry Pi Pico / Pico 2). Đang làm: M5 STM32 G0/G4. Tiếp theo: M6 → P4 → H3–H6 → I. Chi tiết: [`coordination/ROADMAP.md`](coordination/ROADMAP.md), [`coordination/STATUS.md`](coordination/STATUS.md).

## Cách làm
Dự án được làm bởi ba agent AI theo hợp đồng chung: Claude (runtime, điều phối, kiểm thử), Codex (bridge), Gemini (web-ui). Quy tắc: [`AGENTS.md`](AGENTS.md).
