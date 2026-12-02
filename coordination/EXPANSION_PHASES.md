# Chia giai đoạn: mở rộng linh kiện (P) và vi điều khiển (M)

Lập: 29/11/2026, Claude (điều phối). Nguồn: `coordination/EXPANSION_ROADMAP_PARTS_MCU.md` (đề xuất), đối chiếu với `coordination/ROADMAP.md`, `PROJECT_SPEC.md` (tới mục 30), danh mục runtime và công cụ đã cài.

**Trạng thái: chủ dự án chốt thứ tự lớn ngày 29/11/2026 là "theo đề xuất" (mục 3, không ưu tiên STM32).** Các mục 6.1 và 6.4 do chủ dự án chốt. Ngày 29/11/2026, chủ dự án giao các mục còn lại cho Claude quyết:
- **6.2:** P1 chạy một phần song song với H2. Claude làm runtime P1 và Codex làm bridge P1 trong lúc Gemini làm UI H2. Gemini chỉ vẽ hình và làm điều khiển P1 sau khi H2 đóng. Không có hai agent cùng sửa một file.
- **6.3:** ESP32-S3 trước C3, vì S3 chạy được Firmware thật ngay bằng QEMU đã cài.
- **6.5:** AVR và Pico có mốc Mô phỏng nhanh trước. Firmware thật (simavr, RP2040 trên Renode) là mốc riêng, phải hỏi trước khi tải công cụ. Chưa có hợp đồng PROJECT_SPEC cho các giai đoạn này. Chưa có tính năng nào trong tài liệu này được coi là đã hỗ trợ.

## 1. Hiện trạng (kiểm trong mã nguồn, 29/11)

| Hạng mục | Đang có |
|---|---|
| Board (`c-runtime/boards/boards.json`) | `nucleo_f446re`, `nucleo_f411re`, `nucleo_l476rg`, `bluepill_f103`, `esp32_arduino`, `esp32_idf` (+ `generic`) |
| Linh kiện (`project.parts()`, version 3) | 31 loại: led, button, pot, servo, hx711, buzzer, seg7, dht, hcsr04, rgb, oled, lm75, lcd1602, lcd2004, ds3231, ds1307, pir, line, obstacle, reed, ldr, soil, mq2, rain, relay, motor, stepper, sr595, encoder, keypad, can_xcvr |
| Engine | Mô phỏng nhanh (native); Renode 1.17 cho STM32; QEMU-Espressif 9.2 cho ESP32 |
| Renode 1.17 có sẵn platform | `stm32f4` (+ F4 Discovery = F407), `stm32f412`, `stm32f429`, `stm32g0`, `stm32h743/h747/h753`, `stm32f103` |
| Renode **không có** | STM32G4, STM32H5, RP2040/RP2350, AVR |
| QEMU đã cài | Chỉ `qemu-system-xtensa`, với máy `esp32` và `esp32s3`. **Chưa có** `qemu-system-riscv32` cho ESP32-C3 |
| Arduino core | Chỉ `esp32`. Chưa có `avr`, chưa có `rp2040` |
| Giai đoạn đang mở | U1a (nghiệm thu vòng 6), U1b (chờ), H2 (đã có hợp đồng mục 29, hoãn tới sau U1) |

Ghi chú về F103: `bluepill_f103` đã chạy ở cả Mô phỏng nhanh lẫn Renode (F5, 23/11). Việc rà độ phủ F103 gộp vào M1, không cần giai đoạn riêng.

## 2. Những điểm trùng với roadmap cũ

| Mục trong ROADMAP | Xử lý |
|---|---|
| "Sau F7": IR remote; SPI (BME280, MPU6050, MAX7219, ILI9341, RC522); nối chuỗi 74HC595; ESP32-CAM | BME280 vào P2 (bản I2C). ILI9341 và RC522 vào P4. IR remote, MPU6050, MAX7219 và nối chuỗi 74HC595 là ứng viên P4 hoặc sau. ESP32-CAM để sau M2 |
| G3: "SPI để sau" | P4 cần nền SPI giữa MCU và thiết bị (mô hình thanh ghi, ở cả 3 engine). Đây là việc nặng nhất của P4, nên làm bước nền P4.0 trước |
| H1 kiểm điện | Mỗi linh kiện hoặc board mới phải có dữ liệu điện (mức logic, dòng, chân chịu 5 V) để H1 tiếp tục đúng. INA219 (P2) đọc được dòng do H1 tính |
| H2 cấu hình kiểu CubeMX | Mỗi board M phải có dữ liệu chân, clock và ngoại vi đúng định dạng H2. **Làm H2 trước M1** để khỏi khai báo lại dữ liệu chân của mọi board |
| H3 linh kiện tự khai báo | Giữ sau P3. P1–P3 cho biết linh kiện nào cần mô hình thật, linh kiện nào khai báo là đủ |
| I (~50 module) | P1–P4 đưa danh mục từ 31 lên khoảng 55 loại, nên coi là các bước cụ thể của I |
| Số hiệu | Dùng tiền tố **P** (linh kiện) và **M** (vi điều khiển). Chưa có giai đoạn nào trong roadmap dùng P hoặc M |

## 3. Thứ tự đề xuất

```
U1a → U1b → H2 → P1 → P2 → P3 → M1 → M2 → M3 → M4 → M5 → M6 → P4
                 (P1 có thể chen song song với H2, xem mục 6.2)
```

Lý do:

- **U1 trước:** Gemini đang sửa khung UI. Nếu thêm linh kiện lúc này, hình và tương tác dễ bị làm lại.
- **H2 trước M:** tài liệu đề xuất cũng yêu cầu đóng hợp đồng cấu hình chân trước khi thêm board hàng loạt.
- **P trước M:**
  - Linh kiện mới chạy ngay trên cả 6 board đang có, nên người dùng được lợi sớm.
  - Mỗi M sau đó có sẵn bộ linh kiện để làm ví dụ nghiệm thu.
- **P4 cuối:** P4 cần nền SPI mới và dữ liệu lớn (màn TFT, thẻ nhớ). Nếu chủ dự án cần màn TFT sớm hơn board mới, có thể đưa P4 lên ngay sau P3.

## 4. Giai đoạn linh kiện

Quy ước chung:

- Mỗi linh kiện phải có danh mục, slot, giới hạn số lượng, chân, dữ liệu điện và `category` theo F7.
- Mỗi linh kiện công bố mức hỗ trợ theo từng engine (Mô phỏng nhanh / Renode / QEMU).
- Mỗi linh kiện có ví dụ và bài sai.
- Nghiệm thu bằng chuột thật, theo cách của F.

### P1 — Linh kiện GPIO/ADC (Đợt 1). Cỡ: nhỏ

- **Bổ sung:** `limit_switch`, `joystick` (2 trục ADC + nút), `hall_a3144` (số, cực thu hở), `vibration_sw420`, `tilt`.
- **Nền dùng lại:** cơ chế nút, ADC và ngắt EXTI đã có từ F5 (`LIMITS` buttons 8, adc 4).
  - Joystick có khóa riêng là `joysticks` (tối đa 2). Hai trục **không** tính vào `adc 4`, nên không phải nâng `adc`. Chi tiết ở hợp đồng PROJECT_SPEC mục 31, dự thảo v2.
- **Claude:**
  - danh mục, mô hình ở native, `vhal_renode.py` và QEMU agent;
  - cực tính (A3144 kéo xuống khi có nam châm; SW-420 xuất xung);
  - ví dụ `13_p1_inputs_mix` cho mỗi họ board;
  - chưa cần lab mới, trừ khi chủ dự án muốn.
- **Codex:** tin mới `joystick` (bốn part số vẫn dùng `btn`), cache/replay trục X/Y, `input_state.joysticks`, bước chấm, mở dự án cũ.
- **Gemini:**
  - hình 2D/3D;
  - joystick kéo được 2 trục bằng chuột;
  - nút nhấn trên joystick, nam châm cho Hall, nút "rung" và "nghiêng".
- **Đóng khi:**
  - firmware HAL, Arduino và IDF đọc đúng giá trị;
  - ngắt cạnh kích đúng;
  - Stop/Run, lưu/mở và Undo/Redo giữ dữ liệu;
  - hồi quy F1–U1 xanh.

### P2 — Module I2C (Đợt 2). Cỡ: vừa, chia 3 nhóm, đóng từng nhóm

| Nhóm | Thiết bị | Ghi chú |
|---|---|---|
| P2a cảm biến | BME280, BH1750 | Thư viện Adafruit_BME280 (cần calibration thật trong thanh ghi) và BH1750 (claws). Người dùng đặt môi trường bằng thanh trượt |
| P2b đo lường | ADS1115, INA219 | ADS1115 cần 4 ngõ vào analog mới trên UI. INA219 có thể lấy dòng đo được từ H1 (tùy chọn) |
| P2c mở rộng chân | MCP23017, PCA9685 | MCP23017: GPIO mở rộng có ngắt INTA/INTB, nối tiếp được linh kiện P1. PCA9685: 16 kênh PWM/servo, nên servo phải nối được qua kênh PCA9685, không chỉ qua chân MCU |

- **Claude:**
  - mô hình thanh ghi, địa chỉ theo chân A0–A2, reset và thời gian chuyển đổi;
  - NACK khi sai địa chỉ (dùng lại cơ chế của G3);
  - shim thư viện Arduino phổ biến ở cả native lẫn QEMU;
  - Renode: dùng mô hình I2C Python như LM75/DS3231.
- **Codex:** input và snapshot mới; test nhiều thiết bị trên một bus, địa chỉ trùng, nhiều node.
- **Gemini:** bảng giá trị đo; ngõ vào ADS1115; chân MCP23017; 16 kênh PCA9685 nối servo/LED.
- **Đóng khi:**
  - thư viện thật khởi tạo và đọc/ghi được;
  - sai địa chỉ hoặc trùng địa chỉ báo rõ;
  - kiểm điện H1 tính đúng dòng của module mới.

### P3 — DS18B20 và WS2812 (Đợt 3). Cỡ: vừa

- **DS18B20:** 1-Wire mức chân, gồm reset/presence, ROM 64 bit, CRC8, chuyển đổi 750 ms (theo độ phân giải) và nhiều cảm biến trên một dây.
  - Renode: mô hình theo µs ảo, như DHT ở E2.
  - Native: shim OneWire + DallasTemperature.
- **WS2812:**
  - Native: shim thư viện Adafruit_NeoPixel/FastLED ở mức API.
  - Firmware thật:
    - STM32 Renode: giải mã bit-bang/PWM+DMA theo timing. Phần này khó, nên giới hạn phạm vi trước, ví dụ chỉ bit-bang GPIO.
    - ESP32 QEMU: RMT. Cần kiểm QEMU-Espressif có mô hình RMT không; nếu không có thì đi qua agent link.
  - Chốt số LED tối đa (ví dụ 64) vì liên quan dung lượng snapshot `/ws`.
- **Codex:** snapshot màu cả dải, giới hạn tốc độ cập nhật, nút bấm không bị trễ khi LED đổi nhanh.
- **Gemini:** dải LED theo số lượng; chọn cảm biến DS18B20 theo ROM; thanh nhiệt độ cho từng cảm biến.

### P4 — Thiết bị SPI/UART nâng cao (Đợt 10). Cỡ: lớn, tách nhỏ

- **P4.0 nền SPI thiết bị:** chuyển byte SPI ở 3 engine và chân CS; tab Bus hiện giao dịch SPI. G3 đã hoãn phần này.
- **Các gói sau:**
  - P4a: TFT ST7735/ST7789/ILI9341 + cảm ứng XPT2046;
  - P4b: RFID MFRC522 (SPI), PN532 (I2C/SPI);
  - P4c: microSD (SPI, FAT ảo);
  - P4d: RS-485/Modbus RTU qua UART (dùng lại dây UART của G2);
  - P4e: driver động cơ TB6612FNG/DRV8833 (GPIO/PWM, rẻ, có thể đưa sớm vào P1), A4988/DRV8825 (STEP/DIR), TMC2209 (UART).
- Ứng viên cũ có thể thêm: MAX7219, MPU6050, IR remote.

## 5. Giai đoạn vi điều khiển

Quy ước:

- Mốc **Mô phỏng nhanh** trước. Firmware thật là mốc riêng, chỉ công bố sau khi chạy được ví dụ trên đúng chip.
- Mỗi chip mới có dữ liệu H2 (chân, clock, ngoại vi), dữ liệu điện H1, layout 3D (F2) và ít nhất 2 ví dụ.
- Lab cũ chấm được trên board mới khi có chân tương đương.
- Mọi lần tải toolchain/SDK hoặc emulator mới đều **phải hỏi chủ dự án trước** và chỉ cài vào `C:\vhal-tools`.

| Giai đoạn | Chip (thứ tự) | Mô phỏng nhanh | Firmware thật | Cần tải | Cỡ |
|---|---|---|---|---|---|
| **M1** STM32 gần nền | F401 → F407 (+ rà F103) | Dùng lại shim HAL F4, khác chân, bộ nhớ và clock | Renode `stm32f4` / F4 Discovery có sẵn | Không (CubeF4 đã có) | Nhỏ |
| **M2** ESP32 mới | S3 → C3 (đề xuất đảo, xem 6.3) | Shim Arduino/IDF hiện có + chân và ngoại vi riêng | S3: QEMU đã cài có máy `esp32s3`. C3: cần `qemu-system-riscv32` của Espressif | Bộ biên dịch RISC-V và QEMU riscv32 cho C3; kiểm core esp32 4.0 có sẵn S3/C3 chưa | Vừa |
| **M3** Arduino AVR | Uno/Nano 328P → Mega 2560 | Shim Arduino. **Bắt buộc mô phỏng `int` 16 bit** (biên dịch host là 32 bit, nên tràn số sai so với Uno thật): cần phương án riêng, ví dụ `-mint16` không có trên host nên phải kiểm tĩnh hoặc biên dịch avr-gcc để bắt lỗi | Renode không có AVR. Phương án: simavr (emulator mới) | avr-gcc + core arduino:avr; simavr nếu làm firmware thật | Vừa–lớn |
| **M4** Raspberry Pi Pico | RP2040 → RP2350 | Shim Pico SDK (gpio, pwm, adc, uart, i2c, spi, timer) | Renode 1.17 không có RP2040. Phương án: chờ hoặc tự viết `.repl`; PIO là gói riêng | Pico SDK + arm-none-eabi (đã có) | Vừa (chỉ native), lớn (firmware thật) |
| **M5** STM32 G | G071 (hoặc G031) → G431 → G474 | Shim HAL G0/G4 | G0: Renode `stm32g0` có sẵn. G4: không có platform, phải tự viết `.repl` (như L476 ở E4) | CubeG0, CubeG4 | Vừa (G0), lớn (G4 + FDCAN) |
| **M6** STM32 H | H743/H750 → H563 | Shim HAL H7 (bộ nhớ, cache: chỉ API) | H743: Renode có sẵn. H5: không có, phải tự viết | CubeH7, CubeH5 | Lớn |

Phương án tập trung STM32 (mục 5 của đề xuất): M1 → M5 → M6, sau đó M2 → M3 → M4.

## 6. Cần chủ dự án chốt

1. **Thứ tự lớn:** giữ "U1 → H2 → P1–P3 → M1–M6 → P4" như mục 3, hay đưa M lên trước P?
2. **P1 song song với H2?** P1 nhẹ về UI. Nếu cho phép, Claude và Codex làm P1 trong lúc Gemini làm UI H2, và Gemini làm hình P1 sau khi xong H2.
3. **ESP32:** đảo S3 trước C3? S3 chạy được Firmware thật ngay bằng QEMU đã cài. C3 phải tải QEMU riscv32 và toolchain RISC-V.
4. **STM32:** theo thứ tự mặc định hay phương án tập trung STM32 (M1 → M5 → M6 trước ESP32/AVR/Pico)?
5. **AVR và Pico:** chấp nhận chỉ có Mô phỏng nhanh ở mốc đầu (không có Firmware thật) không?

## 7. Việc ngay sau khi chốt

- Claude viết hợp đồng PROJECT_SPEC cho giai đoạn đầu tiên được chọn (mục 31), rồi viết brief cho Codex và Gemini.
- Thêm các dòng P/M vào bảng G/H/I trong `ROADMAP.md`, với trạng thái "đã chốt".
- Không bắt đầu P/M trước khi U1 đóng. Không mở H2 khi chưa có chủ dự án.
