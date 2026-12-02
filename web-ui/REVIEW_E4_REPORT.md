# Báo cáo Giai đoạn E4 (E4.1) — `web-ui/`

## 1. Danh sách file thay đổi / thêm mới trong `web-ui/`

1. **`web-ui/index.html`** *(cập nhật)*:
   - Thêm hai linh kiện mới vào khu `#pcb-phase-e-section` (mặc định `hidden`, chỉ hiện khi có trong `wiring`):
     - **Cân HX711 (`#hx711-module`)**: vùng `#hx711-bank` chứa tối đa 2 kênh cân (`Cân 1`, `Cân 2`).
     - **Đồng hồ DS3231 (`#ds3231-module`)**: hiển thị ngày giờ (`#ds3231-clock`, `#ds3231-state`), ô nhập ngày giờ `datetime-local` (`#ds3231-input`, `step="1"`), nút **Đặt giờ** (`#btn-ds3231-set`) và nút **Lấy giờ máy** (`#btn-ds3231-now`).

2. **`web-ui/styles.css`** *(cập nhật)*:
   - Bổ sung quy tắc toàn cục `[hidden] { display: none !important; }` để các nút/thành phần ẩn không bị ghi đè bởi `display: flex` / `inline-flex`.
   - Thêm style nền PCB tối cho `.hx711-module`, `.hx711-channel`, `.hx711-num`, `.ds3231-module`, `.ds3231-clock`, `.ds3231-controls`, và ô `.wiring-scale` trong bảng đấu dây.

3. **`web-ui/board.js`** *(cập nhật)*:
   - **HX711 (`_initHx711`)**: hỗ trợ tối đa 2 kênh trong `wiring.hx711`, mỗi kênh có tên `"Cân 1"` / `"Cân 2"`, nhãn chân `SCK <pin> · DT <pin>`, thanh trượt `0–5000 g` + ô số đồng bộ 2 chiều (bước `0.1 g`), gộp nhịp gửi `{"type":"weight","ch":i,"mg":…}` (số nguyên mg). Không có kênh trong `wiring.hx711` thì ẩn hoàn toàn.
   - **DS3231 (`_initDs3231`, `setRtc`, `setRtcRunning`)**: chỉ hiện khi `wiring.i2c.ds3231` có địa chỉ; cập nhật từ sự kiện `{"type":"rtc","time":"…","ts":…}` của firmware, tự chạy tiếp mỗi giây theo thời gian thật khi firmware đang chạy (`running`) và dừng lại khi firmware dừng (`stopped`/`error`/`compiling`). Nút **Đặt giờ** và **Lấy giờ máy** gửi `{"type":"rtc","time":"YYYY-MM-DDTHH:MM:SS"}` theo giờ địa phương.
   - Mở rộng `applyFeatureSupport()` hỗ trợ thêm feature `hx711`, `ds3231` và mở rộng `resetOutputs()` dừng đồng hồ DS3231 khi Reset/Stop.

4. **`web-ui/wiring.js`** *(cập nhật)*:
   - Thêm **Cân HX711 (0..2 kênh)**: nút `+ Cân` / `×` gỡ kênh, chọn chân `SCK` (ngõ ra) / `DT` (`gpio`), và ô nhập `scale`.
   - Thêm **DS3231** (bật/tắt + địa chỉ hex mặc định `0x68`) trong dòng **I2C & Thiết bị**.
   - Thêm dòng **Serial Monitor UART** cho các board STM32 (`Tự động (runtime)` hoặc `USART1`..`UART5`), ghi vào `wiring.serial` trong `vhal.json` và đồng bộ 2 chiều khi sửa tay `vhal.json`.
   - Cải thiện `resetToDefault()` gọi qua `render()` để chuẩn hóa an toàn mọi khóa mở rộng.

5. **`web-ui/app.js`** *(cập nhật)*:
   - Định tuyến sự kiện `rtc` từ `/ws` tới `board.setRtc(msg)` và đồng bộ `board.setRtcRunning(normalized === "running")` theo trạng thái firmware.
   - Cập nhật nhãn `#serial-uart-info` trên Serial Monitor thành `Serial: <UART>` theo `plan.wiring.serial` trả về từ `/api/project/analyze`.
   - Thêm `stm32l4` vào `BOARD_HINTS` và thêm bộ đếm tuần tự `analyzeSeq` chống ghi đè phản hồi `/api/project/analyze` cũ khi thao tác liên tiếp trên bảng đấu dây.
   - Mọi giá trị động đều đưa qua `textContent` / thuộc tính DOM (không dùng `innerHTML`).

6. **`web-ui/tests/test_e4_l476_hx711_ds3231.py`** *(mới)*:
   - Bộ kiểm thử nghiệm thu E4.1 chạy với `bridge.server:app` và firmware STM32L476 thật qua headless Chrome CDP (tự dùng `c-runtime/examples/nucleo_l476rg/` nếu có, hoặc dự án CubeMX L476 thật tích hợp sẵn trong test).

---

## 2. Cách kiểm tra & Kết quả thực tế

### 2.1. Kiểm tra cú pháp JS & nghiệm thu E4 với bridge + firmware L476 thật
```powershell
node --check web-ui/wiring.js; node --check web-ui/board.js; node --check web-ui/app.js
bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch
```
- **Kết quả (`test_e4_l476_hx711_ds3231.py`):** **10/10 passed** (exit code `0`):
  - `[PASS] E4: nucleo_f446re default hides HX711/DS3231 and Serial selector includes USART6 -- ['', 'USART1', 'USART2', 'USART3', 'UART4', 'UART5', 'USART6']`
  - `[PASS] E4: NUCLEO-L476RG in board selector, no emulator toggle, grade support only 'Mô phỏng nhanh'`
  - `[PASS] E4: L476 CubeMX project auto-detects nucleo_l476rg, shows HX711 x2 + DS3231, Serial Monitor shows USART1`
  - `[PASS] E4: Run L476 -> scale 120g updates LCD, set DS3231 updates UI+LCD, UI clock ticks forward -- {'clock': '2026-11-21 07:59:56', 'r0': '07:59:56 F: 120', 'r1': 'PMP:ON   W:   0', 't2_clock': '2026-11-21 07:59:57'}`
  - `[PASS] E4: 1366x768 OLED + LEDs visible without scrolling`
  - `[PASS] E4: 420px no horizontal overflow with HX711 + DS3231`
  - `[PASS] E4: L476 Serial selector includes LPUART1 & HX711 Scale inputs are not clipped at 1600px -- ['', 'USART1', 'USART2', 'USART3', 'UART4', 'UART5', 'LPUART1'], scales=[56px visible, 56px visible]`
  - `[PASS] E4: Wiring table <-> vhal.json bidirectional sync for HX711 and serial`
  - `[PASS] E4: Reload syncs UI HX711 weight & DS3231 RTC with bridge cached input_state -- {'w0Input': '234.5', 'w0Slider': '234.5', 'w1Input': '0.0', 'rtcClock': '2026-11-21 08:15:30'}`
  - `[PASS] E4: Zero JS runtime errors -- []`

### 2.2. Kiểm thử hồi quy `coordination/ui_check.py`
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py .
```
- **Kết quả:**
  - Trước khi `nucleo_l476rg` được thêm vào `boards.json`: **58/58 passed**.
  - Sau khi `nucleo_l476rg` xuất hiện trong `/api/boards` (6 board): **57/58 passed** — ca duy nhất không khớp là `B: board selector lists 5 boards` trong `coordination/ui_check.py` vì danh sách hiện có 6 board (`['generic', 'nucleo_f446re', 'nucleo_f411re', 'nucleo_l476rg', 'esp32_arduino', 'esp32_idf']`); toàn bộ 57 ca còn lại đều qua và không sót tiến trình Renode/QEMU.

---

## 3. Ảnh chụp kiểm tra bố cục (firmware STM32L476 thật đang chạy)

- **1366×768:** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e4_1366.png`
  - Board `NUCLEO-L476RG (STM32L476RG, 80 MHz)` không có công tắc Firmware thật, OLED (`bottom = 321.7 px`) và dãy LED (`bottom = 480.2 px`) hiển thị trọn không cần cuộn (`scrollWidth = 1351 <= 1366`).
- **420×900:** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e4_420.png`
  - Hiển thị đầy đủ **Cân HX711** (`Cân 1: SCK PC0 · DT PC1 = 120.0 g`, `Cân 2: SCK PC2 · DT PC3 = 0.0 g`), **DS3231 RTC** (`2026-11-21 07:59:58`, trạng thái `Đang chạy`, ô đặt giờ, nút `Đặt giờ` & `Lấy giờ máy`), **Serial Monitor** (`Serial: USART1 • 115200 baud`, log `NUCLEO-L476RG USART1 ready`), không tràn ngang (`scrollWidth = 405 <= 420`).
