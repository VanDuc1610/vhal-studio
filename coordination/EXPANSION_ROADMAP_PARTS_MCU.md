# Lộ trình mở rộng linh kiện và vi điều khiển

Ngày lập: 29/11/2026 (UTC+7).

Tài liệu bàn giao cho Claude, Codex và Gemini theo yêu cầu của chủ dự án. Đây là đề xuất lộ trình từ cuộc trao đổi, chưa phải báo cáo tính năng đã triển khai hoặc cam kết thời gian hoàn thành.

## 1. Yêu cầu của chủ dự án

- Bổ sung linh kiện mô phỏng theo thứ tự ưu tiên, tận dụng nền GPIO, ADC, PWM, UART và I2C hiện có.
- Bổ sung vi điều khiển STM32, ESP32, Arduino AVR và Raspberry Pi Pico.
- Làm rõ khả năng hỗ trợ STM32 dòng G, H và F103.
- Phân công rõ Claude làm runtime, Codex làm bridge, Gemini làm UI.
- Giữ các dự án, linh kiện và board đang có hoạt động tương thích.

Claude đọc tài liệu này cùng `PROJECT_SPEC.md`, `coordination/ROADMAP.md` và trạng thái mã nguồn mới nhất trước khi chia giai đoạn. Không dùng tài liệu này để suy ra rằng những tính năng đề xuất đã được hỗ trợ.

## 2. STM32 F103, G và H

**F103 đã có:** profile `bluepill_f103` trong `c-runtime/boards/boards.json` là Blue Pill STM32F103C8T6. Công việc tiếp theo là rà độ phủ hiện tại và mở rộng biến thể khác khi có nhu cầu. Một profile F103 không đại diện cho toàn bộ chip/package thuộc họ F103.

**Có thể bổ sung STM32 G và H**, theo từng mã chip và tập ngoại vi:

| Nhánh | Chip đại diện đề xuất | Phạm vi đầu tiên | Mở rộng sau |
|---|---|---|---|
| G0 | G071 hoặc G031 | GPIO, ngắt, UART, ADC, timer/PWM, I2C, SPI | DMA, tiết kiệm điện và các ngoại vi cụ thể của chip được chọn |
| G4 | G431, sau đó G474 | Ngoại vi cơ bản và clock đúng theo chip | ADC/timer nâng cao, comparator; FDCAN ở chip có phần cứng tương ứng |
| H7 | H743 hoặc H750 | Một chip đơn lõi, tập ngoại vi cơ bản và ví dụ cảm biến/điều khiển | DMA/cache/bộ nhớ, USB, Ethernet; các chip đa lõi thành giai đoạn riêng |
| H5 | H563 | Ngoại vi cơ bản và hệ thống build của họ H5 | Bảo mật, khởi động và các tính năng nâng cao thành giai đoạn riêng |

G0/G4/H5/H7 cần mô hình riêng theo họ. Phải kiểm tra chân, bộ nhớ, clock, timer, DMA và HAL/thanh ghi của từng chip; không chỉ thay tên một board cũ. FDCAN cũng cần hợp đồng riêng, không tự coi là tương thích đầy đủ với bxCAN của G3.

## 3. Nguyên tắc triển khai

1. Đọc trạng thái U1/H2 hiện tại, hoàn tất các hợp đồng UI và cấu hình chân đang mở trước khi mở rộng hàng loạt board. Trạng thái trong roadmap có thể đã thay đổi sau cuộc trao đổi.
2. Mỗi chip mới có mốc **Mô phỏng nhanh** trước. Chế độ chạy firmware nhị phân thật trên Renode/QEMU là mốc riêng, chỉ công bố sau khi kiểm chứng đúng chip.
3. Chọn một chip đại diện của mỗi họ rồi mở rộng dần; không hứa hỗ trợ toàn bộ một họ MCU trong một đợt.
4. Claude sở hữu danh mục, chân, giới hạn, dữ liệu điện và hành vi giao thức. Bridge và UI dùng dữ liệu runtime trả về.
5. Dùng code và thư viện thực tế để nghiệm thu. Mô hình cần phản hồi đúng lệnh/thanh ghi/timing trong phạm vi đã công bố, thay vì chỉ đổi hình ảnh trên UI.
6. Giá trị môi trường của cảm biến có thể do người dùng đặt hoặc chạy theo kịch bản. Mô phỏng môi trường vật lý, tải cơ khí, nhiệt hay RF là phạm vi riêng.

## 4. Các đợt theo thứ tự ưu tiên

### Đợt 1 — Linh kiện GPIO/ADC

**Bổ sung:** công tắc hành trình, joystick hai trục có nút, Hall A3144, cảm biến rung SW-420 và cảm biến nghiêng.

- **Claude — runtime:** danh mục/slot/chân, dữ liệu điện, cực tính tín hiệu; ánh xạ vào input số và ADC; ví dụ và test.
- **Codex — bridge:** kiểm API danh mục, input theo node, cache/replay, snapshot, tương thích dự án cũ; chỉ mở rộng giao thức khi dữ liệu hiện có không đủ.
- **Gemini — UI:** hình linh kiện, chân nối, điều khiển hai trục joystick, nút tương tác và trạng thái cảm biến.
- **Nghiệm thu:** firmware đọc đúng giá trị; ngắt được kích đúng; Stop/Run, lưu/mở và Undo/Redo giữ đúng dữ liệu.

### Đợt 2 — Module I2C

**Bổ sung:** BME280, BH1750, ADS1115, INA219, MCP23017 và PCA9685. Chia thành các nhóm nhỏ, đóng từng nhóm trước khi thêm nhóm tiếp theo.

- **Claude — runtime:** thanh ghi, địa chỉ, reset, chuyển đổi, calibration cần thiết, ngắt và lỗi bus. Kiểm bằng thư viện phổ biến của từng thiết bị. PCA9685 cần hỗ trợ đủ tập kênh đã công bố.
- **Codex — bridge:** dữ liệu input/output mới, snapshot và replay; test nhiều thiết bị trên bus, nhiều node, địa chỉ trùng và lỗi truyền; mở rộng giới hạn kênh theo hợp đồng runtime khi cần.
- **Gemini — UI:** bảng giá trị đo, điện áp/dòng, ngõ vào ADS1115, GPIO mở rộng MCP23017 và các kênh PWM/servo PCA9685.
- **Nghiệm thu:** thư viện thật khởi tạo và đọc/ghi được thiết bị; đổi giá trị trên UI tạo phản hồi đúng; cảnh báo điện và giới hạn kênh hoạt động.

### Đợt 3 — DS18B20 và WS2812

- **Claude — runtime:** 1-Wire reset/presence, ROM, CRC và thời gian chuyển đổi DS18B20; giải mã timing, thứ tự màu và chuỗi LED WS2812. Chốt phạm vi nhiều cảm biến trên một dây.
- **Codex — bridge:** input nhiệt độ theo thiết bị; snapshot màu dải LED, giới hạn dữ liệu và cập nhật; replay đúng theo node/instance.
- **Gemini — UI:** điều khiển nhiệt độ, lựa chọn cảm biến; dải LED có số lượng và màu từng điểm.
- **Nghiệm thu:** dùng thư viện thực tế; phát hiện sai CRC/timing trong phạm vi công bố; không làm mất sự kiện điều khiển khi LED cập nhật nhanh.

### Đợt 4 — STM32 gần nền hiện tại

**Thứ tự:** STM32F401 trước, F407 sau; đồng thời rà độ phủ Blue Pill F103 hiện có.

- **Claude — runtime:** profile, clock, chân, bộ nhớ, HAL/thanh ghi và ngoại vi của mã chip đại diện; ví dụ CubeMX/CubeIDE và bài kiểm tương thích thư viện.
- **Codex — bridge:** nhận diện/import dự án, build/run/grade, chuyển profile qua API, chẩn đoán lỗi và hồi quy đa board.
- **Gemini — UI:** board/header đúng chân, pinout/clock và hiển thị khả năng ngoại vi của từng chip.
- **Nghiệm thu:** mở ví dụ chip mới, cấu hình và Run được; chân/clock/timer được kiểm đúng; chip cũ không hồi quy. Công bố rõ mức hỗ trợ thanh ghi, ngắt và DMA.

### Đợt 5 — ESP32 mới

**Thứ tự:** ESP32-C3 trước, ESP32-S3 sau.

- **Claude — runtime:** profile chip, chân và ngoại vi riêng; tương thích Arduino/ESP-IDF. Chốt phạm vi mạng cho từng chip. USB/camera/LCD nâng cao của S3 tách riêng.
- **Codex — bridge:** build/run, Serial, proxy mạng, định danh node, giới hạn và báo khả năng engine.
- **Gemini — UI:** board C3/S3, chân đặc biệt, cấu hình mạng và thông báo tính năng được hỗ trợ.
- **Nghiệm thu:** ví dụ cảm biến và giao tiếp đa board chạy đúng; các tính năng mạng trong phạm vi đã chọn được kiểm riêng.

### Đợt 6 — Arduino AVR

**Thứ tự:** Uno R3/Nano ATmega328P, sau đó Mega ATmega2560.

- **Claude — runtime:** lớp Arduino AVR, timer/ngắt, ADC, UART/I2C/SPI, thanh ghi AVR được chọn; xử lý khác biệt kiểu dữ liệu 8 bit và hành vi thư viện.
- **Codex — bridge:** profile/toolchain, import sketch và thư viện, lỗi build, Run/Stop và giới hạn engine.
- **Gemini — UI:** Uno/Nano/Mega, chân digital/analog/PWM, nguồn và kiểm điện 5 V.
- **Nghiệm thu:** có bài sketch Arduino cơ bản và bài truy cập thanh ghi; ghi rõ phần nào đã hỗ trợ. Tương thích API Arduino không tự chứng minh tương thích đầy đủ AVR.

### Đợt 7 — Raspberry Pi Pico

**Thứ tự:** RP2040 trước, RP2350 sau.

- **Claude — runtime:** lớp Pico SDK; GPIO, timer, ADC, PWM, UART/I2C/SPI. PIO thành một giai đoạn riêng với tập lệnh và timing được chốt.
- **Codex — bridge:** nhận diện/import dự án Pico SDK, build/run và chẩn đoán các ngoại vi chưa hỗ trợ.
- **Gemini — UI:** Pico/Pico 2, pinout, chức năng chân và điều khiển ngoại vi.
- **Nghiệm thu:** ví dụ Pico SDK thật chạy được trên phạm vi công bố; không đánh dấu PIO/USB đã hỗ trợ nếu chưa có mô hình và test.

### Đợt 8 — STM32 G

**Thứ tự:** G071 → G431 → G474; có thể chọn G031 thay G071 nếu nhu cầu thực tế phù hợp hơn.

- **Claude — runtime:** HAL/thanh ghi và clock theo họ; ngoại vi cơ bản trước; ADC/timer nâng cao và FDCAN thành các mốc riêng.
- **Codex — bridge:** import CubeMX, truyền cấu hình, kiểm bus/clock; mở rộng giao thức và log FDCAN khi hợp đồng runtime sẵn sàng.
- **Gemini — UI:** board G0/G4, cấu hình ADC/timer, chức năng chân và bus; cảnh báo tính năng chip không có.
- **Nghiệm thu:** bài cảm biến/điều khiển cơ bản trước; bài motor-control và FDCAN chỉ nghiệm thu sau khi các mô hình tương ứng có đủ test.

### Đợt 9 — STM32 H

**Thứ tự:** H743/H750 đơn lõi trước, H563 sau.

- **Claude — runtime:** tập ngoại vi cơ bản; sau đó DMA/cache/bộ nhớ. USB, Ethernet, bảo mật và đa lõi được chia thành các gói độc lập.
- **Codex — bridge:** toolchain, cấu hình bộ nhớ, khả năng engine, tích hợp mạng và chẩn đoán build/run.
- **Gemini — UI:** board/header, sơ đồ clock/bộ nhớ, trạng thái hỗ trợ của từng ngoại vi.
- **Nghiệm thu:** ví dụ code thật chạy được trong phạm vi đã công bố. Cần test riêng cho cache/DMA nếu tuyên bố mô phỏng tương tác của chúng; không suy ra toàn bộ chip H đã được mô phỏng từ việc chạy được GPIO/UART.

### Đợt 10 — Thư viện nâng cao

**Ứng viên:** TFT ST7735/ST7789/ILI9341, cảm ứng XPT2046, RFID MFRC522/PN532, microSD, RS-485/Modbus RTU, driver động cơ TB6612FNG/DRV8833/A4988/DRV8825/TMC2209.

- **Claude — runtime:** mô hình SPI/UART/bus, thanh ghi và lệnh thiết bị, lưu trữ, driver động cơ. Chốt phạm vi từng module trước khi triển khai.
- **Codex — bridge:** dữ liệu lớn, file lưu trữ, log bus, timeout, thứ tự, giới hạn bộ đệm và vòng đời tài nguyên.
- **Gemini — UI:** màn hình/cảm ứng, thẻ RFID, thẻ nhớ, thiết bị Modbus và điều khiển động cơ.
- **Nghiệm thu:** thư viện thực tế đọc/ghi đúng; lỗi mất kết nối, CRC, timeout và đầy bộ đệm được kiểm theo giao thức tương ứng.

## 5. Phương án ưu tiên STM32

Thứ tự mặc định ở trên giữ ưu tiên đã trao đổi: linh kiện → F401/F407 → C3/S3 → AVR → Pico → G → H.

Nếu chủ dự án chọn tập trung STM32, đề xuất đưa **đợt 8 (G0/G4) ngay sau đợt 4 (F401/F407)**. H7/H5 vẫn sau khi nền G0/G4 ổn định. Đây là phương án lựa chọn, chưa coi là quyết định đổi thứ tự của chủ dự án.

## 6. Phân công và hợp đồng chung

| Hạng mục | Chủ trì | Đầu ra |
|---|---|---|
| Hành vi linh kiện, giao thức, thanh ghi, chân/clock và dữ liệu điện | Claude | Runtime, danh mục, schema/capability, ví dụ, test |
| API, build/run/grade, tiến trình, cache/replay, bus, timeout và log | Codex | Bridge, test tích hợp, báo cáo kết quả thật |
| Thư viện linh kiện, 2D/3D, nối dây, cấu hình, tương tác và lưu/mở | Gemini | UI và nghiệm thu bằng thao tác thực tế |
| Phạm vi một đợt, schema và tiêu chí đóng | Claude soạn trước; Codex/Gemini đối chiếu | Hợp đồng đủ cụ thể để làm song song |

Mỗi đợt cần chốt:

- Mã linh kiện/board, tên hiển thị, slot và giới hạn số lượng.
- Chân, nguồn, mức logic, dòng điện, chức năng chân và các xung đột.
- Cấu hình project, giao thức input/output, đơn vị, ID thiết bị và snapshot.
- Timing, timeout, reset, lỗi và khả năng engine.
- Phạm vi thư viện/SDK, thanh ghi, ngắt và DMA được hỗ trợ.
- Ví dụ nghiệm thu và cách kiểm tương thích dự án cũ.

Đầu ra tài liệu: bổ sung hợp đồng vào PROJECT_SPEC khi chốt; ghi tiến độ trong ROADMAP; có brief riêng cho Claude/Codex/Gemini và báo cáo nghiệm thu của từng phần. Số hiệu giai đoạn mới do Claude đối chiếu với roadmap mới nhất để tránh trùng các mục đang mở.

## 7. Tiêu chí đóng một đợt

1. Có hợp đồng dữ liệu và phạm vi được chốt trước khi triển khai.
2. Runtime chạy ví dụ bằng code và thư viện thực tế; có ca đúng và ca sai.
3. Bridge kiểm luồng dữ liệu, trạng thái, Run/Stop, cache/replay, lỗi và dọn tiến trình.
4. UI dựng được mạch, thao tác và quan sát kết quả; lưu/mở, Undo/Redo đúng.
5. Kiểm chân, điện áp, dòng và giới hạn thiết bị hoạt động theo phạm vi đã công bố.
6. Test runtime, bridge, UI và hồi quy chạy tuần tự trong môi trường sạch, không chồng emulator/test giữa agent. Ghi kết quả thật và mọi ca phải chạy lại.
7. Công bố mức hỗ trợ theo chip/ngoại vi/engine. Chỉ đóng khi hết lỗi thuộc phạm vi bắt buộc; phần hoãn phải được ghi rõ.

Không gán lịch hoàn thành trước khi khảo sát chip, SDK và thư viện đại diện. Công sức trong đề xuất là đánh giá kiến trúc, chưa phải kết quả thử nghiệm của các mô hình mới.

## 8. Tài liệu tham khảo

- Danh mục hiện tại: `c-runtime/boards/boards.json`, `project.parts()` trong `c-runtime/project/project.py`.
- Hợp đồng và tiến độ nội bộ: `PROJECT_SPEC.md`, `coordination/ROADMAP.md`.
- STM32G0: https://www.st.com/en/microcontrollers-microprocessors/stm32g0-series/products.html
- STM32G4: https://www.st.com/en/microcontrollers-microprocessors/stm32g4-series/products.html
- STM32H7: https://www.st.com/en/microcontrollers-microprocessors/stm32h7-series/products.html
- STM32H5: https://www.st.com/en/microcontrollers-microprocessors/stm32h5-series.html
- So sánh ESP32/C3/S3: https://docs.espressif.com/projects/esp-idf/en/v5.0/esp32/hw-reference/chip-series-comparison.html
- Pico C/C++ SDK: https://www.raspberrypi.com/documentation/microcontrollers/c_sdk.html

Các tài liệu hãng xác nhận đặc điểm phần cứng/SDK. Khả năng mô phỏng trong dự án phải được chứng minh bằng triển khai và kiểm thử của từng đợt.
