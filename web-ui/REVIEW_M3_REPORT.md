# Báo cáo triển khai Giai đoạn M3 — `web-ui/` (Arduino AVR: Uno R3, Nano, Mega 2560)

> **Phạm vi:** Chỉ chỉnh sửa trong `web-ui/` theo hợp đồng đã chốt tại `PROJECT_SPEC.md` mục 38 và `coordination/BRIEF_M3_GEMINI.md`. Đọc toàn bộ thông số board từ `/api/boards` (một nguồn dữ liệu duy nhất, không chèn board giả). Không chạy test UI dài (chỉ kiểm tra cú pháp tĩnh `node --check` và `ast.parse`).

---

## 1. Tóm tắt thay đổi theo từng tệp

### 1.1. Bỏ nhánh `esp32 ? … : stm32` và đọc metadata (`framework`, `i2c_buses`, `uarts`, `logic_v`, `specs`, `clock_tree.fixed`)
- **`web-ui/projectStore.js`**
  - Thay cả 3 nhánh I2C cứng `prof?.family === "esp32"` (trong `getWiringObject`, tạo/gắn thiết bị I2C từ draft, và `setInstancePin`) bằng kiểm tra theo metadata `Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0)`. Khi board có `i2c_buses` (vd AVR `"I2C": ["A5", "A4"]` hoặc `["D21", "D20"]`), `vhal.json` ghi đúng `"bus": "I2C"` (không ép `"I2C1"`).
  - `formatPinFunction()`: thêm nhãn nguồn `IOREF`, `AREF`, `RESET`; ưu tiên tên bus I2C từ `prof.i2c_buses` / `prof.i2cs`; nhận diện chân chỉ-ADC (`caps` có `"adc"` và không có `"gpio"`) để hiển thị `"Chỉ ADC"` thay vì `"GPIO"` (Nano `A6`/`A7`).
  - `_generateNodeId()`: thêm tiền tố cho `family === "avr"` (`uno`, `nano`, `mega`, mặc định `avr`) giúp phân biệt rõ trong dự án đa board G2 (vd Mega ↔ Uno).
- **`web-ui/wiring.js`**
  - `_pinsForNeed()`: lọc đúng theo `caps` — `out` yêu cầu có `gpio` và không `input_only`; `in` yêu cầu có `gpio` hoặc `input_only` (loại bỏ `A6`/`A7` chỉ-`adc` của Nano khỏi danh sách LED/nút nhấn/đầu vào số, chỉ hiện cho `adc`).
  - `_renderSerialRow()`: bỏ chặn cứng `startsWith("stm32")`, kiểm theo `Object.keys(profile.uarts).length > 1` để Mega 2560 hiện bộ chọn `UART0`–`UART3` trong bảng Đấu dây.
  - `_renderPartLibrary()`, `boardShortDescVi()`, `boardFamilySubLabel()`, `_thumbMetaForItem()`: thêm nhóm `"Arduino AVR"` (`data-board-family="avr"`), 1 mục riêng cho từng board (`uno_r3`, `nano_v3`, `mega2560_r3`), badge `UNO`/`NANO`/`MEGA` theo `layout.color`, từ khóa tìm kiếm `uno`, `nano`, `mega`, `avr`, `arduino`, `328p`, `2560`.
- **`web-ui/config.js`**
  - `_renderClockView()` & `_buildInitialPinoutFromReport()`: đọc cờ `tree?.fixed === true` / `prof?.clock_tree?.fixed === true` (hoặc `family === "avr"`), hiển thị thẻ chỉ đọc `#cfg-clock-fixed` (`16 MHz (cố định)`) thay vì form PLL STM32, và chỉ hiện 1 chỉ số `SYSCLK / F_CPU`.
  - `_renderCompareView()`: gộp nhánh 1 dòng `SYSCLK / CPU` cho board clock cố định/không có `hclk`/`pclk1`.
  - `_renderPeriphView()` & `_renderPinEditor()`: đọc `specs.adc_bits` (mặc định `10-bit (cố định)` trên AVR), fallback UART mặc định theo `prof.uarts` (`UART0` cho AVR/ESP32), cập nhật gợi ý Generic có thêm `Arduino AVR`.
- **`web-ui/board.js`**
  - Đọc `profile.logic_v` (mặc định `3.3`, AVR là `5`) và `profile.specs.adc_bits` (`10` trên AVR) trong `applyProfile()` và `applyWiring()`.
  - `_updateAdcVisual()`: giữ nguyên giao thức `/ws` `0..4095`, nhưng hiển thị đúng thang điện áp `0.00V..5.00V` và giá trị quy đổi 10 bit (`0..1023`) khi `specs.adc_bits == 10`.
  - `_profileOnboardLeds()`: lọc theo `role === "gpio"` để bàn trống chỉ hiện LED `L` (`D13`) mà không kéo `TX`/`RX`/`ON` hay `D12`/`D11`/`D10` vào Bảng mạch ảo; lấy màu fallback từ `layout.parts` (`#f59e0b`) nếu `profile.leds` chưa có.
- **`web-ui/workbench2d.js`**
  - `pinMatchesNeed2D()`: loại chân chỉ-`adc` (`A6`/`A7`) khỏi `out`/`pwm`/`in`.
  - `_formatBoardPinTooltip()`: hiển thị `"Chỉ ADC (không digital)"` cho chân chỉ có `adc`.
- **`web-ui/visualparts.js`**
  - Bổ sung `arduino_uno: "uno_r3"` và `arduino_nano: "nano_v3"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn bản trang trí trùng khỏi Palette mà vẫn mở được scene cũ.

---

### 1.2. Mô hình 3D & LED onboard (`web-ui/scene3d.js`)
- **`DISPLAY_POWER_LABELS`**: thêm `AREF` và `RESET`.
- **`pinMatchesNeed()`**: loại chân chỉ-`adc` khỏi `out`/`pwm`/`in` khi nối dây 3D; tooltip hover hiển thị `"Chỉ ADC (không digital)"` và nhãn phụ `altLabel` đọc từ `layout.labels` / `hdr.labels` (hiển thị `(SCL)` / `(SDA)` trên 2 lỗ nhân bản của Uno/Mega trong khi vẫn mang tên chân thật `A5`/`A4` hoặc `D21`/`D20` để cắm dây được).
- **Schema `layout` mở rộng tùy chọn (§38.2, tương thích ngược 100% với board cũ):**
  - `headers[].style`: `"female"` dựng khối header cái màu đen cao 8,4 mm có lỗ cắm vuông + viền màu nhận diện chân (`pyTop = T + 8.65`); `"male"` (mặc định) giữ nguyên cho board cũ và Nano. Khe lệch 160 mil giữa `J_D8_13` và `J_D0_7` chạy trực tiếp từ tọa độ `origin` của `boards.json`.
  - `parts[].side`: `"left" | "right" | "top" | "bottom"` xoay đúng miệng cổng `usb` và `jack` cho board đặt ngang (Uno/Mega cạnh trái `-X`) và dọc (Nano cạnh trên `-Z`).
  - `kind: "usb"` hỗ trợ thêm `variant: "usbb"` (khối kim loại cao 10,8 mm có lõi USB-B) và `variant: "mini"` (Mini-USB cho Nano).
  - `kind: "jack"` hỗ trợ `variant: "dc"` (jack nguồn DC 2,1 mm vỏ đen cao 10,8 mm có lỗ tròn + lõi kim loại) tách khỏi jack âm thanh 3,5 mm xanh lá của F407 Discovery.
  - `kind: "mcu"` hỗ trợ `variant: "dip"` (gói DIP-28 có rãnh pin-1 và 2 hàng chân dọc cạnh dài cho Uno) bên cạnh `"tqfp"` (có xoay `rot: 45` cho Nano).
  - `kind: "reset"` (chỉ hình) và `kind: "icsp"` (khối 6 chân đực 2×3 chỉ hình).
- **4 LED onboard (`L`, `TX`, `RX`, `ON`) theo `role`:**
  - `role: "gpio"` (`L` trên `D13`): sáng/PWM theo trạng thái GPIO (có fallback sang `prof.wiring.leds` khi bàn trống chưa có `vhal.json`).
  - `role: "uart_tx"` / `"uart_rx"` (`TX`/`RX` trên `UART0`): xử lý sự kiện `uart_activity` trong `onHardwareState()`, giữ sáng 90 ms (`≥ 50 ms`) rồi tự tắt bằng timer.
  - `role: "power"` (`ON`): sáng ngay khi board đặt trên bàn (`on: true, brightness: 1`), không cần bấm Run.
  - **`window.__vhalScene3d.onboardLeds(nodeId?)`**: trả đủ 4 phần tử `{ name, pin, role, color, on, brightness }` cho cả chế độ 3D và 2D, hỗ trợ đa board `nodeId`.

---

### 1.3. Bộ chọn board, `avr_check`, thanh Flash/RAM, thông tin board & hook (`web-ui/app.js`, `index.html`, `styles.css`)
- **Bộ chọn board & Ctrl+K:** thêm nhóm `{ key: "avr", label: "Arduino AVR" }` vào `BOARD_FAMILY_GROUPS` (`optgroup[data-board-family="avr"]`); bổ sung từ khóa Ctrl+K `uno`, `nano`, `mega`, `mega2560`, `avr`, `arduino`, `328p`, `atmega328p`, `2560`, `atmega2560`, `5v`.
- **Starter `.ino` & snippet linh kiện:** `getBlankStarterCode()` ưu tiên `framework === "arduino"` trước các nhánh family; `substituteWiredPinsInSnippet()` hỗ trợ thêm `D0..D53` và `A0..A15`; đổi tiêu đề snippet thành `"Đoạn code mẫu — Arduino (C++)"`.
- **Inspector & Modal Thông tin board:**
  - Bỏ ràng buộc `startsWith("stm32")` ở bộ chọn Serial UART trong Board Inspector → Mega 2560 hiện `UART0`–`UART3`.
  - `getBoardSpecsMeta()` đọc thêm `specs.eeprom_kb`, `specs.adc_bits`, `logic_v`, `clock_tree.fixed` → hiển thị `EEPROM`, `Logic 5 V`, `16 MHz (cố định)`.
  - Modal Thông tin board hiển thị lý do chưa có Firmware thật từ `prof.emulator.reason`, khối `#board-info-avr-memory`, và khung `.board-info-native-limits` nêu rõ **Hạn chế Mô phỏng nhanh** (`int` 32 bit trên mô phỏng, chỉ một phần tràn số được `avr-gcc` cảnh báo; không có thanh ghi timer/ngắt, `SoftwareSerial`).
  - Pill trên thanh tiêu đề và pill trong Inspector (`.inspector-avr-limits-pill`) gắn tooltip hạn chế Mô phỏng nhanh.
- **Luồng `avr_check` & `uart_activity`:**
  - Nhận sự kiện WS `uart_activity` → chuyển sang `scene3d.onHardwareState()`.
  - Nhận `avr_check` từ cả HTTP `/api/run` (`build_id`, `avr_check`, `avr_check_state`, đồng thời hỗ trợ `diagnostics` native như `avr_reg_unsupported`) và WS `{"type":"avr_check","node","board","build_id","avr_check":{...}}`, ghép theo `build_id` kể cả khi WS tới trước HTTP, loại kết quả cũ bằng `runToken` / `avrSupersededBuildIds`, giữ kết quả khi Stop, xóa khi đổi board/ví dụ/xóa node.
  - Gửi `board` (board đang chọn) trong `/api/project/analyze` làm `board_hint` (§38.3 & §38.6).
  - **Hiển thị chẩn đoán** (trên `#compiler-log` ở tab `Code`):
    - `#avr-check-banner[data-avr-status="ok|warn|error|unavailable|pending"]` kèm tóm tắt 1 dòng Flash/RAM (`error` hiện dải đỏ `"Không nạp được vào <board> thật — Mô phỏng nhanh vẫn chạy"`, `unavailable` hiện dải xám `"Chưa kiểm được với avr-gcc (...)"`).
    - `#avr-check-diagnostics`: từng mục `.avr-diag-item[data-diag-code][data-diag-level][data-diag-line]`, bấm nhảy tới đúng dòng (`openFileAtLine` + `window.__vhalConfigLastJump`) khi `file` là file người dùng (không nhảy với `<lib>/...` hoặc `null`).
    - Thanh Flash/RAM (ngưỡng vàng khi `used / max > 0.75`, đỏ khi `used > max`) đồng bộ ở Inspector (`#inspector-avr-memory`), Modal Thông tin board (`#board-info-avr-memory`) và tóm tắt trong `#avr-check-banner`.
    - Khi ngăn phải đang đóng mà có `error`/`warn` mới: bật chấm báo `#right-drawer-alert-dot` trên `#btn-right-drawer-toggle` (và `#code-tab-alert-dot` trên tab `Code`), cập nhật `#sb-warnings-btn`; tự tắt chấm khi người dùng mở tab `Code`.
- **Hook nghiệm thu:**
  - `window.__vhalScene3d.boardModelId(nodeId?)` → `arduino_uno | arduino_nano | arduino_mega`.
  - `window.__vhalScene3d.onboardLeds(nodeId?)` → 4 phần tử `{ name, pin, role, color, on, brightness }`.
  - `window.__vhalStudio.avrCheck(nodeId?)` → bản sao sâu `avr_check` mới nhất kèm `build_id` (`null` khi chưa có hoặc không phải AVR).

---

### 1.4. Bộ test nghiệm thu CDP (`web-ui/tests/test_m3_boards.py`)
Tạo mới `web-ui/tests/test_m3_boards.py` (CDP, `1366×768`, port `8041` / CDP `9501`, dùng `TEST_LOCK`) kiểm 5 nhóm ca:
- `M3-1`: `<optgroup data-board-family="avr">`, Part Library (1 mục/board, ẩn `arduino_uno`/`arduino_nano` trang trí), Ctrl+K (`uno`, `nano`, `mega`, `avr`, `328p`, `2560`).
- `M3-2`: 3D Uno/Nano/Mega (`boardModelId()`, `screenPos(D13/A0)`), starter `.ino`, 4 LED onboard (`L`/`TX`/`RX`/`ON` sáng không cần Run), Bảng mạch ảo trống chỉ hiện `D13`, ADC 5V 10-bit.
- `M3-3`: Chạy Uno `01_blink_serial`, nháy `TX`/`RX` ≥ 50 ms khi có `uart_activity`, hook `avrCheck()`, thanh Flash/RAM trong Inspector & Modal Thông tin board (EEPROM, Logic 5 V, Clock 16 MHz cố định, Hạn chế Mô phỏng nhanh).
- `M3-4`: `04_int16` click nhảy dòng + chấm báo trên `#btn-right-drawer-toggle` khi ngăn phải đóng, sketch tràn RAM (`volatile char buf[3000]`) vẫn chạy mô phỏng nhanh đồng thời hiện dải đỏ + thanh RAM đỏ, trạng thái `unavailable` hiện dải xám.
- `M3-5`: H2 Clock chỉ đọc `#cfg-clock-fixed`, lọc chân chỉ-ADC `A6`/`A7` trên Nano, bộ chọn `UART0`–`UART3` của Mega 2560 ở cả Inspector và Đấu dây, I2C Uno ghi `"bus": "I2C"`, và 0 lỗi JS.

---

## 2. Kiểm tra nhanh đã chạy
- `node --check` trên 8 tệp JS (`app.js`, `board.js`, `config.js`, `projectStore.js`, `wiring.js`, `workbench2d.js`, `scene3d.js`, `visualparts.js`): **ĐẠT (exit 0)**.
- `python ast.parse` trên `web-ui/tests/test_m3_boards.py`: **ĐẠT (`PY_AST_OK`)**.
- **Chưa chạy** `test_m3_boards.py` / hồi quy UI (đúng quy tắc bàn giao để Claude chạy sau khi hoàn tất `boards.json` và gửi lại lỗi nếu có).

---

## Vòng 1 (sửa theo `coordination/M3_FAILS_GEMINI_R1.md`)

### 1. Sửa 2 ca hỏng trong `test_m3_boards.py`
- **M3-2 (Bảng mạch ảo bàn trống Uno & ADC 5 V 10-bit):**
  - **Nguyên nhân:** `board.js` đã lọc đúng LED onboard `role === "gpio"` (`D13`) và quy đổi ADC 10-bit 5 V, nhưng `test_m3_boards.py` truy vấn sai selector DOM (`#led-grid .led-slot` / `.led-pin` / `#adc-grid .adc-card` thay vì `#led-bank .led-slot` / `.led-pin-label` / `#adc-bank .adc-channel`).
  - **Đã sửa:**
    - `web-ui/tests/test_m3_boards.py`: sửa selector M3-2 sang đúng DOM thật (`#led-bank .led-slot`, `.led-pin-label`, `#adc-bank .adc-channel:not([hidden])`).
    - `web-ui/board.js`: bổ sung `_syncAdcSubtitle()` cập nhật phụ đề `#adc-module .silk-sub` theo board (`10-bit (0..1023 • 5.00V)` trên AVR, `12-bit (0..4095 • 3.30V)` trên STM32/ESP32) trong cả `applyProfile()` và `applyWiring()`.
- **M3-4 (Lần Run thứ hai — sketch tràn RAM không ra `avrCheck()`):**
  - **Nguyên nhân:**
    1. `stop_if_running()` trong `test_m3_boards.py` chỉ `sleep(0.35)` mà không chờ `fw-status-text` rời trạng thái `running`/`compiling` và `/api/stop` hoàn tất; khi `/api/stop` chậm hơn 0,35 s và kết thúc sau lúc bấm Run lần 2, `stopFirmware()` gọi `clearAvrCheckForNode(null, { keepDone: true })` (xóa luôn bản ghi `pending` mới tạo của lần Run 2) và ghi đè trạng thái về `stopped`. Ngoài ra khối `except` trước đó gọi `stop_if_running()` trước `fail_diag()` khiến thông tin chẩn đoán bị xóa sạch trước khi in.
    2. `applyAvrRunResponse()` nếu nhận phản hồi lỗi pre-compile (`!ok`, `avr_check_state === "none"`, không có `build_id`) sẽ giữ trạng thái `pending` cũ.
  - **Đã sửa:**
    - `web-ui/app.js`: thêm `runRequestSeq` bảo vệ `stopFirmware()` để `/api/stop` hoàn tất trễ không bao giờ xóa `avrCheckByNode` hay ghi đè trạng thái của lần `runFirmware()` mới hơn; sửa `applyAvrRunResponse()` tránh gọi trùng `notifyAvrCheckAlert` khi WS đã đến trước cùng `build_id` và dọn `pending` khi `/api/run` thất bại trước bước `avr_check`; bổ sung `window.__vhalStudio.setCode(code)` cập nhật đồng bộ `#code-editor` + `projectFiles`.
    - `web-ui/tests/test_m3_boards.py`: sửa `stop_if_running()` chờ `fw-status-text` không còn `running`/`compiling` và `#btn-stop` sẵn sàng; lấy `fail_diag()` (bổ sung thêm `fwState`, `compilerLog`, `codeHead`) trước khi dừng trong khối `except`; đặt code tràn RAM qua `setCode()` và chờ `avrCheck()` có `build_id` mới khác `04_int16` với `status === "error"`.

### 2. Bổ sung 4 điểm theo hợp đồng runtime
1. **Lab theo board (`wiring_by_board`) — `web-ui/app.js`:**
   - Thêm hàm `getEffectiveLabWiring(lab, boardId)` gộp nông `{ ...(lab.wiring || {}), ...(lab.wiring_by_board?.[boardId] || {}) }`, dùng tại cả `applyLabContextWiring()` và `runFirmware()` (Lab 03 trên Uno/Nano nhận đúng `LED0 = D10`).
2. **Nhãn phụ SDA/SCL trên header (`layout.headers[].labels`) — `web-ui/scene3d.js`:**
   - Đọc `hdr.labels` dạng object map `{"0": "SCL", "1": "SDA"}` (bên cạnh dạng mảng cũ), vẽ nhãn lụa phụ ngay cạnh lỗ header trên PCB 3D và hiển thị rõ trong tooltip hover (`Nhãn phụ trên header: SCL (chân thật A5)`), giữ nguyên tên chân thật `A5`/`A4` (Mega `D21`/`D20`) để nối dây; đồng thời chỉnh ghi chú điện áp tooltip cho board `logic_v >= 5` (`logic 5V` thay vì `tối đa 3,3V`).
3. **Ghi chú nhận diện board khi mở dự án (`analysis.board_notes`) — `web-ui/app.js`, `index.html`, `styles.css`:**
   - Thêm pill cảnh báo màu vàng `#project-board-notes-badge` (`.project-warn-pill`, hỗ trợ cả theme sáng/tối) trong `#project-info-bar`, gắn `data-board-note-codes` và tooltip đầy đủ.
   - Trong `analyzeProject()`, gộp các thông điệp `board_notes` (`board_guess`, `board_conflict`, `board_ambiguous`) vào nhật ký cảnh báo màu vàng và bật toast cảnh báo (`.wb3d-toast.is-warning`) khi mở dự án.
4. **`clock_tree` AVR có giá trị `null` — `web-ui/config.js`:**
   - Sửa kiểm tra `hclk`/`pclk1`/`sysclk` ở `_renderClockView()` và `_renderCompareView()` từ `=== undefined` sang `== null` / `!= null` để tương thích với `{fixed:true, sysclk:16000000, hclk:null, pclk1:null, pclk2:null}`.

### 3. Kiểm tra tĩnh Vòng 1
- `node --check` trên 8 tệp JS (`app.js`, `board.js`, `config.js`, `scene3d.js`, `projectStore.js`, `wiring.js`, `workbench2d.js`, `visualparts.js`): **ĐẠT (exit 0)**.
- `python ast.parse` trên `web-ui/tests/test_m3_boards.py`: **ĐẠT (`PY_AST_OK`)**.
- **Không chạy** test UI dài theo đúng quy tắc bàn giao.
