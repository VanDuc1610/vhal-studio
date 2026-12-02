# Góp ý hợp đồng Giai đoạn M4 — Raspberry Pi Pico (RP2040) và Pico 2 (RP2350) (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 39 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `config.js`, `wiring.js`, `projectStore.js`, `scene3d.js`, `board.js`, `workbench2d.js`, `visualparts.js`, `project.js`). Không sửa mã nguồn, không chạy test; tập trung vào các vị trí UI còn giả định họ `esp32`/`stm32`/`avr`, mô hình 3D Pico/Pico 2 (2 hàng 20 chân, cạnh castellated, nút `BOOTSEL`, cổng USB, 3 chân SWD), tên chân `GPn`, H2 clock đổi được trong dải, các điểm mơ hồ cần chốt và hook nghiệm thu.

---

## 1. Các vị trí `web-ui/` còn giả định `esp32` / `stm32` / `avr` (ảnh hưởng `family: "rp2"`)

### 1.1. `web-ui/app.js`
- **`BOARD_FAMILY_GROUPS` (L700–707) & `getBoardFamilyGroupKey()` (L709–713):**
  - Hiện chỉ nhận 5 họ `avr`, `stm32f4`, `stm32l4`, `stm32f1`, `esp32`; mọi họ khác rơi vào `"other"` (`"Khác"`).
  - Cần bổ sung `{ key: "rp2", label: "Raspberry Pi Pico" }` để `#board-select` dựng `<optgroup data-board-family="rp2" label="Raspberry Pi Pico">` chứa 4 ID (`pico_sdk`, `pico_arduino`, `pico2_sdk`, `pico2_arduino`).
- **Bộ chuyển framework cùng chip đang khóa cứng chỉ cho `esp32` — lỗi nghiêm trọng với M4:**
  - Vì §39.5 yêu cầu **thư viện linh kiện chỉ hiện 1 mục mỗi chip** (`rp2040` / `rp2350`), người dùng bắt buộc cần đổi qua lại giữa **Pico SDK (C)** và **Arduino (C++)** trong Inspector và menu chuột phải giống ESP32. Hiện có 6 vị trí đang khóa cứng `family === "esp32"`:
    1. `getSiblingEsp32Boards(prof)` (L683–690): chặn `String(prof.family || "").toLowerCase() !== "esp32"`.
    2. `getEsp32ShortChipTitle(prof)` (L692–698): chỉ ánh xạ `esp32` / `esp32s3` / `esp32c3`.
    3. `switchEsp32Language(nextBoardId, nodeId)` (L8923–8969): chặn `family !== "esp32"` (L8925) và in toast/log cứng `"Arduino (C++)"` / `"ESP-IDF (C)"` (L8965, L8968).
    4. Board Inspector (L9723–9745): chỉ dựng dropdown đổi ngôn ngữ bên trong `if (prof.family === "esp32")`, các nhãn `<option>` chỉ rẽ `arduino` / `idf` (thiếu `pico_sdk`).
    5. `openBoardInfoModal()` (L8717–8723): chỉ hiện mục *"Chuyển ngôn ngữ"* khi `prof.family === "esp32"`; đồng thời L8679 ghi cứng `Ngôn ngữ: ... "C (HAL / IDF)"` (chưa có `"C (Pico SDK)"`).
    6. `updateStudioChrome()` (L7554–7558): chỉ rút gọn tên board trên thanh tiêu đề cho `esp32`; cần hỗ trợ tương tự cho `rp2` (VD `"Pico (SDK)"`, `"Pico (Arduino)"`, `"Pico 2 (SDK)"`, `"Pico 2 (Arduino)"`).
  - **Đề xuất:** Tổng quát hóa thành `getSiblingFrameworkBoards(prof)` / `switchBoardFramework()` dựa trên `(family, chip)` có ≥ 2 bản ghi khác `framework`, giữ lại alias `window.__vhalGetSiblingEsp32Boards` và ID `#inspector-esp32-lang` (hoặc thêm thuộc tính chung `data-board-lang-select`) để không vỡ hồi quy M2.
- **`getBlankStarterCode(boardId)` (L3123–3146) — lỗi nghiêm trọng cho `pico_sdk` / `pico2_sdk`:**
  - `pico_arduino` / `pico2_arduino` đã đi đúng nhánh `isArduino` (L3127–3132 → `#include <Arduino.h>`).
  - Tuy nhiên `pico_sdk` / `pico2_sdk` (`family: "rp2"`, `framework: "pico_sdk"`) không khớp nhánh nào nên rơi xuống fallback `#include "vhal.h"` thay vì khung chuẩn Pico SDK (`#include <stdio.h>`, `#include "pico/stdlib.h"`, `stdio_init_all()`, `sleep_ms(100)`).
- **`substituteWiredPinsInSnippet()` (L7328–7342) & `openPartInfoModal()` (L7421–7486):**
  - `parseArduinoPinToken()` (L7333–7342) mới khớp `^GPIO(\d+)$`, `^D(\d+)$`, `^A(\d+)$` — **chưa khớp `^GP(\d+)$`**, nên khi dùng `pico_arduino` / `pico2_arduino`, đoạn code mẫu Arduino sẽ không tự thay được chân `GP15`, `GP16`, `GP26` đang nối trên bàn.
  - Trong `openPartInfoModal()` (L7485): khi đang chọn `pico_sdk` / `pico2_sdk`, `isArduinoBoard` là `false` nên `preferredSnippet` rơi sang `stm32Snippet` (`HAL_GPIO_*` — không biên dịch được trên Pico SDK). Cần xử lý rõ ở §5.6.
- **`BOARD_HINTS` (L644–659), `BOARD_SPECS_TABLE` (L723–781) & `openBoardInfoModal()` (L8665–8716):**
  - Thiếu gợi ý & thông số phần cứng cho `rp2040` / `rp2350` (`pico_sdk`, `pico_arduino`, `pico2_sdk`, `pico2_arduino`).
  - `openBoardInfoModal()` hiện chỉ có khối `"Hạn chế Mô phỏng nhanh"` riêng cho `isAvr` (L8682–8693). Với `rp2`, nên hiển thị danh sách thành phần chưa mô phỏng ở M4 (`PIO`, `DMA`, `USB device`, `flash/XIP`, `Wi-Fi`, `RTC`, và `multicore_launch_core1` chạy như một luồng) qua `specs.unsimulated` hoặc khối ghi chú tương tự.
  - `getBoardSpecsMeta()` (L793–856) đã đọc động `specs.flash_kb`, `specs.ram_kb`, `specs.clock_mhz`, `specs.adc_bits`, `logic_v`; cần chú ý phân biệt xung mặc định 125 MHz vs tối đa 133 MHz trên RP2040 (xem §4 & §5.2).
- **Ctrl+K Command Palette `buildCommandPaletteEntries()` (L11622–11668):**
  - Mới có nhánh từ khóa cho `esp32`, `avr`, `stm32`; cần thêm nhánh `family === "rp2"` với các từ khóa: `pico`, `pico2`, `pico 2`, `raspberry`, `rpi`, `rp2`, `rp2040`, `rp2350`, `cortex-m0+`, `cortex-m33`, `pico sdk`, `arduino-pico`, `gp25`.

### 1.2. `web-ui/config.js` (H2 — Cấu hình chân, Clock & Ngoại vi)
- **`_renderClockView()` (L1334–1623) — lỗi nghiêm trọng nhất với M4:**
  - L1345–1350 đang tính `isFixedClock` như sau:
    ```js
    const isFixedClock = Boolean(
      tree?.fixed === true ||
      prof?.clock_tree?.fixed === true ||
      (tree && !isEsp && tree.hclk == null && tree.pclk1 == null && tree.sysclk != null) ||
      fam === "avr"
    );
    ```
  - **Hậu quả trực tiếp:** Trên `rp2`, `isEsp === false` và cây xung nhịp không có `hclk` / `pclk1` kiểu STM32 (chỉ có `sysclk`). Biểu thức dòng L1348 sẽ **ép nhầm `isFixedClock = true`**, khiến tab Clock của Pico/Pico 2 bị khóa cứng vào khung chỉ đọc `#cfg-clock-fixed` (*"Thạch anh ngoài cố định — không đổi trong phần mềm"*), trái ngược hoàn toàn với §39.2 & §39.5!
  - Ngay cả khi bỏ dòng L1348, nhánh `else` hiện tại (L1412–1544) vẽ toàn bộ form PLL STM32 (`HSI/HSE/PLL`, `M/N/P/Q`, `AHB/APB1/APB2`) và bảng phải (L1569–1576) liệt kê 6 bus STM32 (`SYSCLK, HCLK, PCLK1, PCLK2, TIMCLK1, TIMCLK2`). Cần tách riêng chế độ **clock đổi được theo dải** cho `rp2` (chi tiết ở §4).
- **`_buildInitialPinoutFromReport()` (L590–600):**
  - Khi chưa có `pinout.json`, nhánh `else` (L598) gán cứng `pinout.clock = { sysclk_mhz: 16 }` (mặc định HSI của STM32!). Với `rp2`, phải lấy mặc định từ `repTree.sysclk` hoặc `125` (RP2040) / `150` (RP2350).
- **`_renderCompareView()` (L1926–1935):**
  - `isSingleClock` mới liệt kê `esp32` và `avr` (chỉ có fallback khi `clkCfg` đã tồn tại). Cần thêm `fam === "rp2"` để không vẽ nhầm 4 dòng `HCLK`/`PCLK1`/`PCLK2` trước khi nhận dữ liệu clock.
- **`inferPeriphFromSignal()` (L107–118):**
  - Dòng L113 chỉ khớp `^(TIM\d+|LEDC\d*)_` cho PWM. Trên RP2 (8 slice PWM `0..7` × kênh `A/B`), tín hiệu dạng `PWM0_A`..`PWM7_B` (hoặc `SPI0_*`, `SPI1_*`) sẽ không được nhận diện trong tab Ngoại vi nếu không mở rộng regex.
- **`_renderPinsView()` (L962–1041) — bị sót chân `GP25`:**
  - Hàm chỉ lặp qua `prof.layout.headers[]`. Vì `GP25` là LED onboard (có trong `prof.pins` nhưng **không nằm trên 2 hàng header 20 chân**), `GP25` sẽ không xuất hiện trên Sơ đồ chân H2 nếu không bổ sung thẻ `"Onboard"` cho các chân thuộc `prof.pins` nằm ngoài header.
- **`_renderPeriphView()` (L1660) & chuỗi gợi ý Generic (L873):**
  - L1660 fallback `defaultUart` nên thêm `famLower === "rp2"` → `"UART0"` (dù ưu tiên `prof.uarts`/`prof.uart` trước).
  - L873 thêm `"Raspberry Pi Pico"` vào chuỗi hướng dẫn board Generic.

### 1.3. `web-ui/wiring.js`
- **`_renderPartLibrary()` (L490–650):**
  - `otherBoards` (L491–494) lọc `!fam.startsWith("stm32") && fam !== "esp32" && fam !== "avr"`, khiến 4 board `rp2` rơi vào nhóm `"Khác"` và hiện tách 4 dòng rời thay vì gom **1 mục mỗi chip** (`rp2040`, `rp2350`) dưới tiêu đề `"Raspberry Pi Pico"` (`data-board-family="rp2"`) như §39.5.
  - Cần xây khối nhóm `rp2Boards` theo `chip` tương tự cách làm cho `esp32Boards` ở L496–555: tạo 2 mục (`data-board-item="rp2040"` cho Raspberry Pi Pico, `data-board-item="rp2350"` cho Raspberry Pi Pico 2), tìm được qua từ khóa `pico`, `pico2`, `rp2040`, `rp2350`, `raspberry`, `rpi`, `sdk`, `arduino`.
- **`boardShortDescVi()` (L30–72), `boardFamilySubLabel()` (L74–83) & `_thumbMetaForItem()` (L318–335):**
  - Chưa có nhánh cho `fam === "rp2"` / `chip === "rp2040"` / `chip === "rp2350"` (mô tả ngắn, nhãn phụ `"Raspberry Pi Pico"`, badge `"PICO"` / `"PICO2"` trên nền xanh lá PCB `#0f6b3a`).
- *(Đã tương thích)*: `_renderSerialRow()` (L1328–1369) đã đọc động `Object.keys(profile.uarts)` nên chọn `UART0`/`UART1` hoạt động tự động; `_pinsForNeed()` (L160–175) và `_pinRisk()` (L200–209) đọc động theo `caps` và `p.onboard`.

### 1.4. `web-ui/scene3d.js`
- **Menu chuột phải đổi ngôn ngữ (L4995–5026):**
  - Khóa cứng `const isEsp = prof?.family === "esp32"` và nhãn `"ESP-IDF"` / `"Arduino"`. Cần tổng quát hóa theo chip có nhiều framework để chuột phải vào Pico / Pico 2 đổi được giữa **Pico SDK** và **Arduino**.
- **Danh sách chân nguồn `CONNECTABLE_POWER_RAILS` (L57) & `DISPLAY_POWER_LABELS` (L58–60):**
  - `CONNECTABLE_POWER_RAILS` mới có `3V3`, `5V`, `GND`, `VIN`.
  - `DISPLAY_POWER_LABELS` thiếu `VBUS`, `VSYS`, `3V3_EN`, `ADC_VREF`, `RUN` (các chân đặc trưng trên hàng phải của header 40 chân Pico).
- **Hình học 3D cho Pico:**
  - Chưa hỗ trợ vẽ cạnh **castellated** dọc 2 mép trái/phải PCB.
  - Chưa có nhánh dựng **3 chân SWD (`kind: "swd"`)**: hiện chỉ có `isIcspPart` (L2415–2440, hardcode lưới 2×3). Nếu `boards.json` khai báo `kind: "swd"` mà `scene3d.js` chưa nhận, phần tử này sẽ rơi vào nhánh `else` (L2602) và **bị vẽ nhầm thành một con chip IC đen vuông có 4 hàng chân LQFP**!
  - Nhãn silkscreen board ở đáy PCB (L2038: `z = H / 2 - 6.5`, tức `y ≈ 44.5 mm` trên board dài 51 mm) dễ đè lên dãy 3 chân SWD ở cạnh dưới. Cần dịch vị trí silkscreen khi board có SWD ở đáy (hoặc theo `layout.model === "pico" | "pico2"`).

### 1.5. `web-ui/projectStore.js`
- **`_generateNodeId()` (L1642–1662):** Chưa có nhánh `fam === "rp2"`; hiện rơi vào `"node_1"`. Nên sinh `"pico_1"` (RP2040) / `"pico2_1"` (RP2350) để rõ ràng trong chế độ nhiều board (G1/G2).
- **`formatPinFunction()` (L2077–2084 & L2123):**
  - Thiếu mô tả cho `VBUS`, `VSYS`, `3V3_EN`, `ADC_VREF`, `AGND`, `RUN`.
  - L2123 fallback bus I2C dùng `prof?.family === "esp32" ? "I2C0" : "I2C1"` (khi `prof.i2cs` có khai báo thì L2122 đã lấy đúng `"I2C0"`, nhưng vẫn nên mở rộng fallback cho `"rp2"`).
- *(Đã tương thích)*: `parseExtPinName()` (L1261–1290) bắt buộc có dấu `:` (`MCP0:GPA0`), nên tên chân `GP0`–`GP28` **không xung đột** với chân expander `GPA*`/`GPB*`; logic I2C trong `getWiringObject()` (L3012–3055) và `connectI2cPin()` (L5631–5660) đã dựa trên sự tồn tại của `prof.i2c_buses`.

### 1.6. `web-ui/visualparts.js`, `board.js`, `workbench2d.js`, `project.js`
- **`web-ui/visualparts.js` (L19 & L66–71) — trùng board trang trí `rpi_pico`:**
  - `VISUAL_PARTS_CATALOG` đang có `{ ref: "rpi_pico", name: "Raspberry Pi Pico", size: [51, 6, 21], color: "#15803d" }`, nhưng `VISUAL_TO_SIMULATED_BOARD` chưa có khóa `rpi_pico`.
  - Cần thêm `rpi_pico: "<default_pico_board_id>"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn mục trang trí trùng khỏi nhóm *"Chỉ hình (chưa mô phỏng)"* mà vẫn mở nguyên vẹn các scene F4/F5 cũ.
- **`web-ui/board.js` (đã tương thích tốt):**
  - Đã đọc động `profile.logic_v` (`3.3`) và `profile.specs.adc_bits` (`12`) ở L1312–1313 & L4033–4034.
  - `_profileOnboardLeds()` (L3946–3974) nhận đúng LED `GP25` (`kind: "led", role: "gpio", pin: "GP25"`).
  - `_profileOnboardButtons()` (L3991–4022) bỏ qua mọi nút không có `pin` → `BOOTSEL` sẽ không tạo nút giả trên Bảng mạch ảo khi đặt board trống.
- **`web-ui/workbench2d.js`:**
  - `POWER_RAILS` (L36, L964–968) đang cố định `["3V3", "5V", "GND"]` (xem §5.3 về `VBUS`/`VSYS`).
  - `_computeBoardLayout()` (L945–962) liệt kê toàn bộ `profile.pins` nên `GP25` sẽ có chấm chân trên 2D trong khi 3D chỉ có LED onboard (không có chân header) — cần lưu ý đồng bộ (xem §3.2).
- **`web-ui/project.js` (đã tương thích):**
  - `ALLOWED_EXTS` (L22–35) đã có `.txt` nên `CMakeLists.txt` được giữ khi kéo-thả thư mục/ZIP, còn `build/` và `cmake-build-*` đã bị bỏ qua sẵn ở L14 & L38. (File `.cmake` như `pico_sdk_import.cmake` bị bỏ qua ở trình duyệt — phù hợp vì §39.3 chỉ cần `CMakeLists.txt`.)

---

## 2. Dữ liệu `layout` cho mô hình 3D Raspberry Pi Pico & Pico 2

Giữ nguyên quy ước tọa độ của `boards.json`: gốc `[0, 0]` là góc trên-trái PCB, đơn vị **mm**, `headers[].origin` là chân `(r=0, c=0)`, `pins[]` duyệt row-major.

### 2.1. Quy ước hướng PCB & mã `layout.model`
- `pico_sdk`, `pico_arduino` → **`layout.model: "pico"`**, đặt **dọc** **`size: [21.0, 51.0]`**, `thickness: 1.6` (hoặc `1.0`), `color: "#0f6b3a"` (xanh lá đặc trưng Raspberry Pi Pico).
- `pico2_sdk`, `pico2_arduino` → **`layout.model: "pico2"`**, cùng **`size: [21.0, 51.0]`**, `thickness: 1.6`, `color: "#0d5c33"` (hoặc cùng `#0f6b3a`, phân biệt rõ bằng nhãn chip `"RP2350"` và chữ silkscreen `"Pico 2"`).
- Cạnh trên (`y ≈ 0`): cổng Micro-USB; hai mép trái/phải: 2 hàng 20 chân + cạnh castellated; cạnh dưới (`y ≈ 51`): dãy 3 chân SWD.

### 2.2. Hai hàng 20 chân & cạnh castellated
- **Khoảng cách cơ khí chuẩn board thật:** 2 hàng 20 chân bước `2.54 mm`, khoảng cách tâm ngang giữa 2 hàng đúng **`17.78 mm` (700 mil)**, đối xứng trên bề rộng `21.0 mm` (`x_left = 1.61 mm`, `x_right = 19.39 mm`, `y_start = 1.37 mm` → chân cuối ở `y = 49.63 mm`):
  - `J_LEFT` (`rows: 20, cols: 1, pitch: 2.54`, `style: "male"`, `origin: [1.61, 1.37]`):
    `["GP0","GP1","GND","GP2","GP3","GP4","GP5","GND","GP6","GP7","GP8","GP9","GND","GP10","GP11","GP12","GP13","GND","GP14","GP15"]`
  - `J_RIGHT` (`rows: 20, cols: 1, pitch: 2.54`, `style: "male"`, `origin: [19.39, 1.37]`):
    `["VBUS","VSYS","GND","3V3_EN","3V3","ADC_VREF","GP28","AGND","GP27","GP26","RUN","GP22","GND","GP21","GP20","GP19","GP18","GND","GP17","GP16"]`
- **Cạnh castellated (tùy chọn tương thích ngược):**
  - Đề xuất thêm trường tùy chọn **`castellated: true`** trên `layout` (hoặc trên từng phần tử `headers[]`).
  - Khi bật, `scene3d.js` vẽ thêm các khía/pad bán nguyệt mạ vàng dọc mép trái (`x = -W/2`) và mép phải (`x = +W/2`) ứng với tọa độ `z` của từng chân header (kết hợp vẫn dựng chân đực `style: "male"` để cắm dây 3D rõ ràng và khớp chuẩn `hitMesh` như Nano/ESP32).

### 2.3. Mở rộng nhẹ schema `layout.parts[]` cho Pico / Pico 2 (tương thích ngược 100%)
1. **Cổng USB:** `kind: "usb", variant: "micro", side: "top"` (`pos: [10.5, 2.2], size: [7.5, 5.6]`). *(Lưu ý: §39.1 có ghi `"micro-USB / USB-C... theo board thật"`, còn §39.2 ghi `variant: "micro"`. Cả Raspberry Pi Pico lẫn Pico 2 chính hãng đều dùng **Micro-USB** — đề xuất chốt `variant: "micro"` cho cả hai.)*
2. **LED GP25:** `name: "LED", kind: "led", role: "gpio", pin: "GP25", color: "#22c55e"` (`pos: [4.8, 6.2], size: [1.8, 1.0]`). Khớp hoàn toàn với `_computeOnboardLedState()` và `onboardLeds()` hiện tại của `scene3d.js`.
3. **Nút BOOTSEL (chỉ hình):** `name: "BOOTSEL", kind: "button", color: "#f8fafc"` (**không có `pin`**, `pos: [6.8, 13.5], size: [4.6, 3.6]`). `scene3d.js` L2261 đã xử lý `(kind === "button" && !bp.pin)` như nút chỉ hình không tương tác; truyền `color: "#f8fafc"` để hiện đúng nắp nhựa trắng đặc trưng của Pico.
4. **MCU RP2040 / RP2350 (`variant: "qfn"`):** `name: "MCU", kind: "mcu", variant: "qfn", label: "RP2040"` (hoặc `"RP2350"`, `pos: [10.5, 25.5], size: [7.0, 7.0]`). Đề xuất thêm nhánh `variant: "qfn"` trong `scene3d.js` (thân vuông đen thấp, không vẽ chân gull-wing LQFP thò dài ra ngoài, có chấm pin-1 và nhãn chip sắc nét).
5. **3 chân SWD ở đáy (chỉ hình):** Đề xuất chốt **`kind: "swd"`** (`name: "SWD", kind: "swd", pos: [10.5, 48.5], size: [7.6, 2.5], label: "SWD"`). `scene3d.js` sẽ dựng 1 hàng ngang 3 chân đực/pad mạ vàng bước `2.54 mm` (`SWCLK`, `GND`, `SWDIO`), không tạo `hitMesh` cắm dây và **không bị rơi vào nhánh vẽ chip IC**. *(Không nên dùng `kind: "icsp"` vì ICSP luôn vẽ lưới 2×3.)*

---

## 3. Tên chân `GPn` và các chân đặc thù trên Pico

### 3.1. Xử lý chuỗi tên chân `GP0`–`GP28`
- Phần lớn UI (`projectStore.js`, `wiring.js`, `board.js`, `scene3d.js`, `config.js`) đọc tên chân động từ `profile.pins[]` nên tên `GP0`–`GP22`, `GP26`–`GP28` hoạt động tự nhiên và **không xung đột** với định danh chân expander (`MCP0:GPA0` bắt buộc có tiền tố `MCP0:`).
- **2 chỗ cần bổ sung hỗ trợ `GPn`:**
  1. `app.js` L7333–7342 (`parseArduinoPinToken`): thêm khớp `/^GP(\d+)$/i` trả `m[1]` (VD `GP15` → `15`, khớp quy ước `arduino-pico` chân số = `GPn`).
  2. `config.js` L107–118 (`inferPeriphFromSignal`): bổ sung khớp `^(PWM\d+)_` (cho 8 slice PWM `PWM0_A`..`PWM7_B` của RP2) và `^(SPI\d+)_` nếu `/api/project/pin_choices` có trả tín hiệu SPI.

### 3.2. Chân `GP25` (LED onboard, không có trên header 40 chân)
- Khác với `D13` trên Uno hay `PC13` trên Blue Pill (vừa là LED onboard vừa có chân cắm trên header), **`GP25` trên Pico chỉ nối vào LED trên mạch và không đưa ra header 2×20**.
- Các điểm UI cần nhất quán:
  - **H2 Sơ đồ chân (`config.js`):** Bổ sung nhóm `"Onboard"` cho mọi chân trong `prof.pins` không có mặt trên `layout.headers[]` để người dùng vẫn click chọn và xem trạng thái `GP25` trên tab Sơ đồ chân.
  - **Tự nối dây (`wiring.js`):** Khai báo `onboard: "LED"` trên mục `GP25` trong `boards.json → pins[]` để `_pinRisk()` xếp rủi ro mức 2, tự nối dây sẽ không chiếm nhầm `GP25` khi còn chân header trống.
  - **Tọa độ 3D (`scene3d.js`):** Nếu có bài test gọi `screenPos({ board: "GP25" })` hoặc người dùng chọn nối `GP25`, cần chốt `screenPos` fallback về vị trí mesh LED `GP25` hay trả `null` (khuyến nghị `test_m4_boards.py` kiểm `screenPos` trên các chân header như `GP0`, `GP15`, `GP16`, `GP26`, còn `GP25` kiểm qua `onboardLeds()`).

### 3.3. Chân nguồn / điều khiển trên header phải (`VBUS`, `VSYS`, `3V3`, `3V3_EN`, `ADC_VREF`, `AGND`, `RUN`)
- Cần chốt quy ước nối dây nguồn 3D & H1 cho `VBUS` (5 V từ cổng USB) và `VSYS` (nguồn hệ thống 1.8–5.5 V) — chi tiết ở §5.3.

---

## 4. Thiết kế H2 Clock đổi được trong dải (`set_sys_clock_khz`)

Hiện tại `config.js` mới có 3 dạng giao diện Clock:
1. Cố định chỉ đọc (`avr`, `#cfg-clock-fixed`);
2. Chọn 2–3 nấc rời rạc (`esp32`, `#cfg-clock-esp-mhz`);
3. Form PLL STM32 đầy đủ (`source`/`pll_src`/`m`/`n`/`p`/`q`/`ahb`/`apb1`/`apb2` + 6 bus `HCLK`/`PCLK1`/`PCLK2`…).

RP2040 / RP2350 thuộc **dạng thứ 4 — Tần số hệ thống đổi liên tục trong dải** (mặc định `125 MHz` trên RP2040 / tối đa `133 MHz`, và `150 MHz` trên RP2350 / tối đa `150 MHz`; đổi trong code bằng `set_sys_clock_khz()`):
- **Sửa lỗi nhận diện trong `config.js` L1345–1350:** Bỏ điều kiện suy đoán `(!isEsp && tree.hclk == null && tree.pclk1 == null && tree.sysclk != null)` khỏi `isFixedClock`; chỉ coi clock cố định khi `tree?.fixed === true || prof?.clock_tree?.fixed === true || fam === "avr"`.
- **Giao diện đề xuất cho chế độ đổi trong dải (không hiện form PLL STM32):**
  - Ô nhập số `#cfg-clock-sysclk-mhz` (`SYSCLK (MHz)`, cho phép gõ vượt max như `200` để thấy cảnh báo `clock_over`) + nút `#btn-cfg-clock-apply-mhz` (*"Đặt SYSCLK"*).
  - Hàng nút chọn nhanh (preset) ngay dưới ô nhập:
    - RP2040: `48 MHz`, `125 MHz (mặc định)`, `133 MHz (tối đa)`;
    - RP2350: `48 MHz`, `125 MHz`, `150 MHz (mặc định / tối đa)`.
  - Dòng chú thích nhỏ ghi rõ dải hợp lệ (`VD: dải cho phép 12–133 MHz; đổi trong code bằng set_sys_clock_khz()`).
  - Bảng chỉ số bên phải hiển thị `SYSCLK` (kèm `tối đa 133 MHz` / `150 MHz`), cộng thêm `CLK_PERI` / `CLK_USB` nếu `/api/project/clock_tree` có trả các trường này, và hiển thị đầy đủ `tree.errors[]` (mã `clock_over` màu đỏ khi vượt giới hạn).

---

## 5. Các điểm mơ hồ cần chốt trước khi mở M4

1. **Framework mặc định khi đặt Pico / Pico 2 từ Thư viện linh kiện (Palette trái) & tên nút đổi ngôn ngữ:**
   - §39.5 quy định Palette trái hiện **1 mục mỗi chip** (`Raspberry Pi Pico`, `Raspberry Pi Pico 2`). Cần chốt khi người dùng kéo/click đặt lên bàn, ID mặc định là **`pico_sdk` / `pico2_sdk`** hay **`pico_arduino` / `pico2_arduino`**? (ESP32 đang mặc định `_arduino`, trong khi §39 mở đầu ưu tiên Pico SDK trước.)
   - Xác nhận ánh xạ `VISUAL_TO_SIMULATED_BOARD.rpi_pico` trỏ tới đúng ID mặc định trên.
   - Xác nhận nhãn 2 lựa chọn trong dropdown đổi ngôn ngữ của Inspector & menu chuột phải: `"Pico SDK (C — main)"` ↔ `"Arduino (C++ — setup/loop)"`.
2. **Hợp đồng dữ liệu H2 Clock cho RP2 (`/api/project/clock_tree`, `pinout.json`, `boards.json`):**
   - Chốt tên trường trong `pinout.json → clock`: dùng **`{ "sysclk_mhz": 125 }`** (đồng nhất ô nhập nhanh STM32) hay `{ "sysclk_khz": 125000 }`?
   - Chốt dải hợp lệ `(min, max)` (VD min `12 MHz` hay `48 MHz`; max `133 MHz` cho RP2040, `150 MHz` cho RP2350) và trường phân biệt chế độ từ `/api/project/clock_tree` (đề xuất trả `fixed: false`, `mode: "range"`, `min: { sysclk: ... }`, `max: { sysclk: ... }`, `reset_mhz: 125 | 150`) để `config.js` tự chọn đúng form mà không hardcode theo `family`.
   - Xác nhận khi đặt vượt max (VD `200 MHz`), `/api/project/clock_tree` trả cảnh báo/lỗi `code: "clock_over"` trong `errors[]` như H2 hiện hành.
   - Xác nhận trên RP2040: `specs.clock_mhz` ghi **`133`** (tối đa phần cứng) còn `clock_tree` mặc định `125 MHz` (Pico SDK), để UI hiển thị rõ `"tối đa 133 MHz (mặc định 125 MHz)"`.
3. **Tên chân nguồn trên header 40 chân (`VBUS`, `VSYS`, `AGND`, `3V3_EN`, `ADC_VREF`, `RUN`) & H1 kiểm điện:**
   - Chốt tên chính thức trong `layout.headers[].pins[]`: giữ đúng silkscreen thật (`"VBUS"`, `"VSYS"`, `"3V3"`, `"3V3_EN"`, `"ADC_VREF"`, `"AGND"`, `"RUN"`, `"GND"`) hay chuẩn hóa `"VBUS"` → `"5V"` (kèm nhãn phụ `labels` là `"VBUS"`)?
   - Nếu giữ tên thật `"VBUS"` / `"VSYS"` / `"AGND"`, cần chốt 3D `CONNECTABLE_POWER_RAILS`, 2D `POWER_RAILS` và H1 `/api/electrical/check` có chấp nhận nối dây nguồn từ linh kiện 5 V (HC-SR04, LCD1602, Servo, WS2812) vào `"VBUS"` (tương đương rail 5 V USB) và dây đất vào `"AGND"` không.
4. **Khai báo I2C (`i2cs` vs `i2c_buses`) & hiển thị cảnh báo `pwm_shared`:**
   - Vì `I2C0` và `I2C1` trên RP2 mỗi bus có 6 cặp chân hợp lệ (không cố định 1 cặp như STM32), xác nhận `boards.json` của `rp2` **không** khai báo `i2c_buses`, mà chỉ khai báo `i2cs` (`I2C0`/`I2C1` với mảng `sda`/`scl`) + `wiring.i2c: { "sda": "GP4", "scl": "GP5" }`. Khi đó `projectStore.js` sẽ ghi trực tiếp `sda`/`scl` vào `vhal.json` đúng bản chất mux chân của RP2.
   - Xác nhận cảnh báo **`pwm_shared`** (§39.2) nằm trong `issues[]` của `/api/wiring/check` theo schema `{ level: "warning", code: "pwm_shared", pin, slot, message, fix }`. Lưu ý: hiện `app.js` L5120–5134 mới tự bung toast/log cho `level === "error"`, còn `level === "warning"` hiện trên bảng Đấu dây + bộ đếm cảnh báo thanh trạng thái; cần chốt có yêu cầu hiện thêm toast/log cho `pwm_shared` hay giữ nguyên chuẩn `warning` hiện tại.
5. **Thống nhất chi tiết 3D (USB, SWD, BOOTSEL, castellated) & Serial Monitor trên `pico_arduino`:**
   - Chốt cổng USB là **`variant: "micro"`, `side: "top"`** cho cả `pico` và `pico2` (làm rõ câu `"micro-USB / USB-C..."` ở §39.1).
   - Chốt `kind: "swd"` cho 3 chân SWD chỉ hình ở đáy board, `castellated: true` cho 2 cạnh bên, `mcu.variant: "qfn"`, và `BOOTSEL` dùng `kind: "button"` không có `pin` + `color: "#f8fafc"`.
   - Trên `pico_arduino`, `Serial` là USB CDC (hiện trên Serial Monitor mặc định), còn `Serial1` = `UART0` (`GP0`/`GP1`), `Serial2` = `UART1` (`GP4`/`GP5`). Cần chốt `prof.uart` và danh sách `prof.uarts` cho `pico_arduino` so với `pico_sdk` (VD `pico_arduino` có `uart: "USB"` hoặc `"USB (Serial)"` để dòng *"Tự động (mặc định ...)"* trên Inspector/Đấu dây không gây hiểu nhầm với `UART0`).
6. **Cảnh báo `multicore_launch_core1` & code mẫu `partinfo.js` cho Pico SDK:**
   - Chốt cảnh báo `multicore_launch_core1` (§39.1) trả về trong mảng `warnings[]` của `/api/run` (UI tự hiển thị trong `#compiler-log`) hay in trên Serial.
   - Chốt phạm vi `openPartInfoModal()` (modal Thông tin linh kiện) ở M4: chưa cần viết mới toàn bộ 25 đoạn code mẫu riêng cho Pico SDK trong `partinfo.js`; chỉ cần **không chọn nhầm** code STM32 HAL khi bấm *"Chèn code mẫu"* trên `pico_sdk` / `pico2_sdk` (hiện thông báo tham khảo hoặc chỉ bật chèn nhanh cho `pico_arduino` / `pico2_arduino` sau khi hỗ trợ thay chân `GPn`).

---

## 6. Đề xuất Hook nghiệm thu & Selector DOM cho M4

Để `web-ui/tests/test_m4_boards.py` và `coordination/m4_accept_final.py` thống nhất từ đầu:

1. **`window.__vhalStudio.getActiveBoardId()`** *(đã có)*:
   - Trả `"pico_sdk"`, `"pico_arduino"`, `"pico2_sdk"`, `"pico2_arduino"`.
2. **`window.__vhalScene3d.boardModelId(nodeId?)`** *(đã có từ M1)*:
   - Trả `"pico"` cho `pico_sdk`/`pico_arduino` và `"pico2"` cho `pico2_sdk`/`pico2_arduino`; hoạt động cả 2D và 3D, hỗ trợ nhiều board (`nodeId`).
3. **`window.__vhalScene3d.onboardLeds(nodeId?)`** *(đã có từ M1/M3)*:
   - Trả đúng 1 phần tử cho LED GP25 (hoạt động cả 2D và 3D; `BOOTSEL` không xuất hiện):
     ```json
     [
       { "name": "LED", "pin": "GP25", "role": "gpio", "color": "#22c55e", "on": true, "brightness": 1 }
     ]
     ```
4. **Selector DOM chuẩn cho CDP:**
   - **Bộ chọn board & Palette trái:**
     - `#board-select optgroup[data-board-family="rp2"]` chứa đủ 4 `<option>`: `pico_sdk`, `pico_arduino`, `pico2_sdk`, `pico2_arduino`.
     - Palette trái: `.palette-subhead[data-board-family="rp2"]` (`"Raspberry Pi Pico"`), đúng **2 mục** `.palette-item[data-board-item="rp2040"]` và `.palette-item[data-board-item="rp2350"]`; **không** xuất hiện `.palette-item[data-visual-ref="rpi_pico"]`.
   - **Đổi framework Pico SDK ↔ Arduino:**
     - Trên Board Inspector: `[data-board-lang-select]` (chỉ gồm đúng 2 ID cùng chip `pico_sdk`/`pico_arduino` hoặc `pico2_sdk`/`pico2_arduino`).
   - **Ctrl+K Command Palette:**
     - Gõ `pico`, `pico2`, `rp2040`, `rp2350` trả đúng board tương ứng.
   - **Bảng mạch ảo & Thông tin board:**
     - Đặt board trống: chỉ hiện 1 LED `GP25`, không hiện nút `BOOTSEL`.
     - Chạy `02_button_pwm_adc`: nút `GP16` (`[data-active-low="true"]`), biến trở `GP26` thang `0.00V..3.30V` (`data-adc-vref="3.3"`), LED PWM `GP15`.
     - Modal Thông tin board (`openBoardInfoModal`): hiện `Flash 2 MB` / `4 MB`, `264 KB SRAM` / `520 KB SRAM`, `Logic 3.3 V`, `ADC: 12-bit`, `Clock: tối đa 133 MHz` / `150 MHz`, và lý do chưa có Firmware thật (`M4b`).
   - **H2 Sơ đồ chân & Clock đổi được:**
     - Tab Sơ đồ chân: có các nút `.config-pin-btn[data-config-pin="GP0"]` … `GP22`, `GP26`–`GP28`, và `GP25` (`[data-onboard]`).
     - Tab Clock: **không** xuất hiện `#cfg-clock-fixed`, `#cfg-clock-source`, `#cfg-clock-m`; hiển thị `#cfg-clock-sysclk-mhz` + `#btn-cfg-clock-apply-mhz`; đặt `125` / `133` MHz (Pico) hoặc `150` MHz (Pico 2) hợp lệ; đặt `200` MHz hiện `.config-clock-err[data-clock-error="clock_over"]`.
   - **3D:**
     - `screenPos({ board: "GP0" })`, `screenPos({ board: "GP15" })`, `screenPos({ board: "GP26" })` trả tọa độ màn hình hợp lệ trên cả `pico` và `pico2`.

---

## 7. Tóm tắt danh sách điểm cần chốt trước khi mở M4

1. **Tổng quát hóa nhóm & chuyển framework cho `family: "rp2"`:** Thêm nhóm `"Raspberry Pi Pico"` (`data-board-family="rp2"`), bỏ khóa cứng `family === "esp32"` ở bộ chuyển ngôn ngữ (`app.js`, `scene3d.js`), thêm starter code chuẩn Pico SDK trong `getBlankStarterCode()`, thêm khớp `^GP(\d+)$` cho `parseArduinoPinToken()`, thêm từ khóa Ctrl+K, và ẩn `rpi_pico` trang trí qua `VISUAL_TO_SIMULATED_BOARD`. Chốt ID mặc định khi kéo Pico / Pico 2 từ Palette (`pico_sdk` hay `pico_arduino`).
2. **Sửa lỗi nhận diện H2 Clock & chốt schema đổi theo dải:** Bỏ dòng suy đoán `isFixedClock` trong `config.js` L1348 (đang khóa nhầm `rp2` thành cố định), chốt định dạng `pinout.json → clock` (`sysclk_mhz`), dải `(min, max)` của RP2040 (`133 MHz`, mặc định `125 MHz`) & RP2350 (`150 MHz`), và bổ sung chế độ nhập tần số theo dải không dùng form PLL STM32.
3. **Mô hình 3D Pico / Pico 2 (`21 × 51 mm`):** Chốt `variant: "micro"` (`side: "top"`) cho cả 2 board, `castellated: true` dọc 2 hàng 20 chân (khoảng cách 17,78 mm), `BOOTSEL` là `kind: "button"` không có `pin` (`color: "#f8fafc"`), `MCU` `variant: "qfn"`, và `kind: "swd"` cho dãy 3 chân SWD ở đáy (tránh rơi vào nhánh vẽ IC vuông).
4. **Chân `GP25`, chân nguồn `VBUS`/`VSYS`/`AGND`, I2C & `pwm_shared`:** Chốt cách hiện `GP25` (onboard ngoài header) trong H2 Sơ đồ chân; chốt tên & khả năng nối nguồn 3D/H1 của `VBUS`/`VSYS`/`AGND`; chốt `rp2` không dùng `i2c_buses` (ghi trực tiếp `sda`/`scl` từ `i2cs`); và xác nhận schema cảnh báo `pwm_shared` + `multicore_launch_core1`.
5. **Hook & Selector nghiệm thu:** Chốt `boardModelId()` (`"pico"`/`"pico2"`), `onboardLeds()` (1 phần tử `GP25`), selector Palette 2 mục (`rp2040`/`rp2350`), đổi framework trong Inspector, và kiểm H2 Clock đổi được + cảnh báo `clock_over` khi vượt ngưỡng.
