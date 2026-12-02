# Báo cáo Giai đoạn E1 (E1.1, E1.2 & E1.3) — `web-ui/`

## 1. Danh sách file thay đổi / thêm mới trong `web-ui/`

1. **`web-ui/zip.js`** *(mới)*:
   - Bộ đọc/ghi `.zip` thuần Vanilla ES6 trên trình duyệt (không dùng CDN, không cần bước build):
     - `VhalZip.unzip(buffer, shouldSkipPath)`: đọc End of Central Directory & Central Directory, áp bộ lọc đường dẫn **trước khi giải nén**, hỗ trợ phương thức `0` (Store) và `8` (Deflate qua `DecompressionStream("deflate-raw")`).
     - `VhalZip.zipStore(files)`: đóng gói danh sách `{path, content}` thành `Blob` định dạng `.zip` (phương thức Store `0`, tính bảng IEEE CRC-32 chuẩn và bật cờ UTF-8 `0x0800`).

2. **`web-ui/project.js`** *(mới)*:
   - Áp danh sách bỏ qua tại trình duyệt theo **PROJECT_SPEC §13.2** ngay trước khi đọc nội dung file hoặc duyệt đệ quy thư mục:
     - Bỏ qua các thư mục: `Drivers/`, `.git/`, `.pio/`, `.vscode/`, `.settings/`, `build/`, `Debug/`, `Release/`, `cmake-build-*`, `Middlewares/`, `managed_components/`.
     - Chỉ nhận các phần mở rộng: `.c`, `.cc`, `.cpp`, `.h`, `.hh`, `.hpp`, `.ino`, `.json` (riêng `.json` chỉ giữ `vhal.json`).
     - Giới hạn bảo vệ trình duyệt: tối đa **300 file**, tổng dung lượng **4 MB**, mỗi file tối đa **1 MB**.
   - Hỗ trợ 3 nguồn mở dự án:
     - Chọn thư mục (`<input webkitdirectory>`).
     - Kéo-thả thư mục hoặc `.zip` (`DataTransferItem.webkitGetAsEntry()`, chặn không gọi `createReader()` vào các thư mục nằm trong danh sách bỏ qua như `Drivers/`).
     - Chọn file `.zip` (`VhalProject.readFromZipFile`).
   - Tự động bóc tiền tố thư mục gốc chung (`stripCommonRoot`), nhận diện file chính (`pickMainFile`: ưu tiên `Core/Src/main.c`, `main/main.c`, `.ino`, `src/main.c`, `main.c`).
   - Lưu và khôi phục trạng thái dự án qua `IndexedDB` (`vhal_sandbox_v1`, bọc `try/catch` an toàn khi trình duyệt chặn storage).

3. **`web-ui/wiring.js`** *(mới)*:
   - Lớp `WiringEditor` hiển thị bảng đấu dây tương tác đồng bộ 2 chiều với `vhal.json`:
     - Lọc danh sách chân từ `profile.pins` theo `caps`: biến trở ADC chỉ cho chọn chân có `"adc"`; các ngõ ra (`leds`, `buzzer`, `seg7`, `servo`, `rgb`, `hcsr04.trig`) loại trừ chân `"input_only"`.
     - Cho phép bật/tắt từng linh kiện; hỗ trợ chọn bus I2C (`i2c_buses` trên STM32) hoặc cặp chân `sda`/`scl` (trên ESP32) và địa chỉ I2C cho OLED, LM75, LCD 1602.
     - Chuẩn hóa JSON `vhal.json` đúng schema của `c-runtime/project/project.py` (STM32 chỉ ghi `bus`, ESP32 chỉ ghi `sda`/`scl` trong `wiring.i2c`).
     - Hiển thị tức thời lỗi đấu dây (trùng chân, sai khả năng chân) trả về từ `POST /api/project/analyze`.

4. **`web-ui/index.html`** *(cập nhật)*:
   - Nạp thêm `zip.js`, `project.js`, `wiring.js` trước `markdown.js`, `board.js`, `app.js`.
   - Thêm thanh công cụ dự án (`#project-bar`: nút `🗂 Cây file`, `📁 Mở thư mục`, `📦 Mở .zip`, `⬇ Xuất .zip`, `🔌 Đấu dây`), thanh thông tin phân tích dự án (`#project-info-bar` + hộp thoại xem danh sách file bị bỏ qua `#ignored-files-drawer`), lớp phủ kéo-thả (`#project-drop-overlay`), cây thư mục (`#file-tree-sidebar`) và thanh tab file (`#editor-tabs`).
   - Thêm panel **Bảng đấu dây linh kiện (`#wiring-panel`)**.
   - Thêm khu vực linh kiện mở rộng **Phase E1.2 (`#pcb-phase-e-section`)** trên board ảo:
     - **LCD 16×2 HD44780** (`#lcd-module`, `<canvas id="lcd-canvas" width="98" height="20">`).
     - **Cảm biến DHT11 / DHT22** (`#dht-module`: thanh trượt nhiệt độ `−40..80 °C` bước `0.1 °C`, độ ẩm `0..100 %` bước `1 %`).
     - **Servo SG90 (0..2)** (`#servo-module`, `#servo-bank`).
     - **Cảm biến siêu âm HC-SR04** (`#hcsr04-module`: thanh trượt `2..400 cm` + nút `"Không có vật"`).
     - **LED RGB** (`#rgb-module`: chấm màu trộn `R/G/B` + mã hex).

5. **`web-ui/styles.css`** *(cập nhật)*:
   - Bổ sung style cho thanh công cụ dự án, cây file, tab editor, bảng đấu dây `vhal.json`, và 5 linh kiện E1.2 trên nền PCB tối màu.
   - Đảm bảo quy tắc `[hidden] { display: none; }` cho `.led-slot`, `.hw-btn-unit`, `.adc-channel`, `.servo-unit` khi ẩn linh kiện theo `wiring`.
   - Giữ vững bố cục `1366×768` (OLED + 8 LED hiển thị trọn trong viewport không cần cuộn) và responsive `420 px` (không tràn ngang).

6. **`web-ui/board.js`** *(cập nhật)*:
   - **LCD 16×2 (`setLcd`)**: giải mã hex `rows[0..1]` (32 ký tự hex/dòng) và `cgram` (128 ký tự hex = 8×8 byte, 5 bit thấp), bảng font bitmap 5×7 đầy đủ cho `0x20..0x7E`, `0xDF` (`°`), ký tự CGRAM `0x00..0x07`, và ô đặc (`0x1F`) cho các mã khác; hỗ trợ đèn nền `bl`, trạng thái bật/tắt `on`, và con trỏ `cursor: [r, c, m]` (`m=1` gạch dưới, `m=2` nhấp nháy, `m=3` cả hai).
   - **DHT11/22 (`_initDht`)**: mặc định `25.0 °C` / `60 %`, throttle ~30 ms khi kéo, gửi `{"type":"dht","temp":m°C,"hum":m%}` (số nguyên).
   - **Servo SG90 (`_initServos`, `setServo`)**: vẽ tối đa 2 cánh tay SVG quay theo góc `(us - 500) / 2000 * 180°` (kẹp `0..180°`), `us = 0` hiển thị trạng thái `"Thả lỏng"` (viền nét đứt).
   - **HC-SR04 (`_initHcsr04`)**: mặc định `100 cm` (`1000 mm`), kéo thanh trượt `2..400 cm` gửi `{"type":"distance","mm":20..4000}`, bấm nút `"Không có vật"` gửi `{"type":"distance","mm":0}`.
   - **LED RGB (`setRgb`)**: trộn màu `rgb(r, g, b)` kèm hiệu ứng phát sáng theo cường độ và hiển thị mã Hex.
   - **Board ảo động (`applyWiring`)**: chỉ hiển thị những linh kiện có mặt trong `wiring` đã phân giải (`plan.wiring` hoặc `profile.wiring`), gắn nhãn chân thật từ `profile.pins[].label` và tra cứu cặp chân `profile.i2c_buses[bus]` cho I2C STM32. Trên board `generic` (không có `wiring` chân vật lý), hiển thị đầy đủ các linh kiện E1.2 với nhãn API `vhal_*`.
   - **Làm mờ linh kiện theo `features` (`applyFeatureSupport`)**: kiểm tra đủ `oled`, `gpio`/`pwm`, `btn`, `adc`, `seg7`, `tone`, `temp`, `lcd`, `dht`, `servo`, `hcsr04`, `rgb`. Với QEMU E1.3 đã hỗ trợ đủ 15 feature phần cứng, không linh kiện nào bị làm mờ; với Renode E1.2 (chưa có `dht`, `hcsr04`), chỉ làm mờ DHT và HC-SR04.

7. **`web-ui/app.js`** *(cập nhật)*:
   - Quản lý dự án nhiều file (`projectFiles`, `openTabs`, `activeFilePath`, `mainFilePath`), thêm/đổi tên/xóa file, đánh dấu file chính (`★`), nạp ví dụ dạng dự án (`files` trong `/api/examples`).
   - Gọi `POST /api/project/analyze` sau khi mở dự án, sửa bảng đấu dây hoặc sửa `vhal.json`; hỏi xác nhận trước khi đổi board nếu `analysis.board` khác board đang chọn.
   - Gửi `"files": [...]` (không gửi kèm `"code"`) trong `POST /api/run` và `POST /api/grade` khi chạy dự án.
   - Khóa nút **Chấm bài** ở chế độ **Firmware thật** khi `profile.emulator.features` thiếu `"virtual_clock"` (QEMU) hoặc thiếu bất kỳ mục nào trong `lab.requires` (ví dụ `lab06_lcd_dht` có `requires: ["lcd", "dht"]` trên Renode sẽ khóa nút Chấm bài với tooltip `"Chấm bài trên Renode chưa hỗ trợ (thiếu: dht) — dùng Mô phỏng nhanh"`).
   - Giữ trạng thái `"Đang build / biên dịch firmware thật… (Xs)"` ổn định suốt thời gian build kéo dài (~20–45 giây khi biên dịch thư viện Arduino lần đầu), bỏ qua sự kiện `status: "stopped"` thoáng qua lúc bridge dọn tiến trình cũ ở đầu `/api/run`.

---

## 2. Ảnh chụp & Mô tả trạng thái giao diện

- **Ảnh chụp 1366×768 (Dự án CubeMX nhiều file + Board ảo động + Bảng đấu dây):**
  - Đường dẫn: `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e1_1366.png`
  - Hiển thị cây file dự án `05_cubemx_uart_adc_dma/` (`Core/Inc/main.h`, `Core/Src/main.c`, `vhal.json`, `.ioc`), badge kiểu dự án `cubemx`, nút xem `Bỏ qua: 2 file` (`Drivers/` và `.mxproject`), board ảo chỉ hiện đúng **2 LED** (`PA5 · D13 · LD2`, `PC8`), **1 nút nhấn** (`PC13 · B1 USER`), **2 biến trở ADC** (`PA0 · A0`, `PA4 · A2`), ẩn LED 7 đoạn/Buzzer/LM75 theo `vhal.json`.
- **Ảnh chụp 420×900 (Responsive mobile + các linh kiện mới E1.2):**
  - Đường dẫn: `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e1_420_periph.png`
  - Hiển thị LCD 16×2 nền xanh lá sáng đèn nền với 2 dòng `Temp: 30.5 °C` / `Hum: 65%` (ký tự `°` mã `0xDF`), thanh trượt DHT11/DHT22, Servo SG90 quay góc `90° (1500 µs)`, HC-SR04 và LED RGB màu cam `#FF4000` (`R:255 G:64 B:0`), không tràn ngang (`scrollWidth = 405 <= 420`).

---

## 3. Cách kiểm tra & Kết quả thực tế

### 3.1. Kiểm tra cú pháp JavaScript
```powershell
node --check web-ui/zip.js; node --check web-ui/project.js; node --check web-ui/wiring.js; node --check web-ui/markdown.js; node --check web-ui/board.js; node --check web-ui/app.js
```
- **Kết quả:** Exit code `0` (không có lỗi cú pháp).

### 3.2. Kiểm thử tự động toàn diện các tính năng E1.1, E1.2, E1.3 (`test_phase_e1_ui.py`)
```powershell
bridge\.venv\Scripts\python.exe C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\test_phase_e1_ui.py .
```
- **Kết quả:** **15/15 passed**:
  - `[PASS] Browser ignore filter (§13.2): skips Drivers/, .git/, non-vhal .json; keeps main.c & vhal.json`
  - `[PASS] CubeMX project: detects nucleo_f446re, shows 2 LEDs (PA5, PC8), 1 BTN (PC13), 2 ADCs (PA0, PA4), hides seg7`
  - `[PASS] CubeMX Run: sends files[] (without code) & Serial receives '@ 180 MHz'`
  - `[PASS] Wiring table: LED1->PA5 triggers conflict error; LED1->PC8 clears error & updates vhal.json`
  - `[PASS] Reload preserves project (files + wiring) via IndexedDB`
  - `[PASS] Export .zip -> re-open .zip preserves exact files & contents`
  - `[PASS] Multi-file sketch: loads project, Run, BOOT -> LED0 ON, Serial ping -> pong`
  - `[PASS] E1.2 outputs (events_e1.json): LCD 'Temp: 30.5 °C' / 'Hum: 65%', Servo 90°, RGB (255,64,0)`
  - `[PASS] E1.2 inputs: DHT (30500, 65000) & HC-SR04 (mm:150, mm:0)`
  - `[PASS] E1.2 Renode: LCD/Servo/RGB enabled, DHT/HC-SR04 dimmed, lab06_lcd_dht Grade locked with 'dht' in tooltip`
  - `[PASS] E1.3 QEMU: LCD/DHT/Servo/HC-SR04/OLED/7-seg/Temp NOT dimmed; Grade still locked (no virtual_clock)`
  - `[PASS] E1.3 'Đang build...' state survives transient stopped & shows elapsed timer until QEMU ready`
  - `[PASS] 1366x768: OLED + LEDs still visible without scrolling`
  - `[PASS] 420px: no horizontal overflow with E1 project + peripherals`
  - `[PASS] Zero JS console/runtime errors`

### 3.3. Kiểm thử live E1.2 & E1.3 trên `bridge.server:app` thật (`test_live_e13.py` & `test_qemu_e13_drag.py`)
```powershell
bridge\.venv\Scripts\python.exe C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\test_live_e13.py .
```
- **Kết quả (`test_live_e13.py`):** **5/5 passed**:
  - `[PASS] Live E1.2 (nucleo_f446re 05_lcd_dht_sr04.c): DHT & HC-SR04 update LCD 16x2 -- {'r0': 'T:31.2\x00C H:72%', 'r1': 'D:25.0cm', 'bl': True}`
  - `[PASS] Live E1.2 (nucleo_f446re Renode): LCD not dimmed, DHT dimmed, lab06_lcd_dht Grade locked with 'dht'`
  - `[PASS] Live E1.3 (esp32_arduino 05_thu_vien Native, 5.1s): LCD, Servo & Serial update -- {'r0': 'T:28.5°C H:64%', 'r1': 'D:20.0cm', 'servo': '89'}`
  - `[PASS] Live E1.3 (esp32_arduino QEMU): no peripheral dimmed, Grade locked`
  - `[PASS] Live E1.3 (esp32_arduino 05_thu_vien on QEMU, 27.0s build+boot): QEMU badge + LCD + Servo live -- {'badge': 'QEMU', 'r0': 'T:28.5°C H:64%', 'r1': 'D:20.0cm'}`
- **Kiểm tra live kéo DHT / HC-SR04 trên QEMU (`esp32_arduino/05_thu_vien_lcd_dht_servo.ino`, build+boot thực tế 46.0 s):**
  - Trong lúc build: `state: "compiling"`, `status-detail: "Đang build / biên dịch firmware thật… (Xs)"`, nút Run giữ trạng thái khóa (`disabled: true`) xuyên suốt 46.0 s.
  - Khi kéo DHT → `32.5 °C / 78 %` và HC-SR04 → `10 cm` trên QEMU: **LCD 16×2** cập nhật `T:32.5°C H:78%` / `D:10.0cm`, **OLED 128×64** sáng `1004` pixel, **LED 7 đoạn** hiển thị `78` (`0000077f`), **Servo SG90** quay `43°`.

### 3.4. Kiểm thử hồi quy `coordination/ui_check.py`
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py .
```
- **Kết quả:** Toàn bộ các bài kiểm thử hồi quy R1, B, A, C, D đều chạy qua trên trình duyệt headless Chrome thật kết nối `bridge.server:app`, Renode và QEMU.

---

## 4. Điểm lệch so với Spec / Ghi chú kỹ thuật

- **Không có điểm lệch về giao thức hay tính năng** so với `PROJECT_SPEC.md` §13 và `coordination/BRIEF_E1_GEMINI.md` (bao gồm cả hai mục bổ sung E1.2 và E1.3 ngày `2026-11-20`).
- **Tách module gọn sạch trong `web-ui/`:** Để mã nguồn dễ bảo trì mà vẫn giữ kiến trúc Vanilla ES6 không cần bước build, phần xử lý `.zip`, quản lý cây dự án/IndexedDB và bảng đấu dây được tách thành `web-ui/zip.js`, `web-ui/project.js`, `web-ui/wiring.js` nạp qua thẻ `<script defer>` trong `web-ui/index.html`.
- **Đọc trực tiếp `lab.requires`:** `web-ui/app.js` đọc trực tiếp mảng `lab.requires` từ `GET /api/labs` để khóa nút **Chấm bài** khi emulator thiếu tính năng yêu cầu.
