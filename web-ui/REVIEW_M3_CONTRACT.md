# Góp ý hợp đồng Giai đoạn M3 — Arduino AVR: Uno, Nano, Mega 2560 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 38 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `wiring.js`, `scene3d.js`, `projectStore.js`, `config.js`, `board.js`, `workbench2d.js`, `visualparts.js`, `index.html`). Không sửa mã nguồn, không chạy test; tập trung vào các vị trí UI đang hardcode `esp32`/`stm32`, dữ liệu `layout` cho mô hình 3D của 3 board AVR (khe lệch 160 mil, jack DC, USB-B, 4 LED `L`/`TX`/`RX`/`ON`), thiết kế hiển thị `avr_check` và thanh Flash/RAM, các điểm mơ hồ cần chốt và hook nghiệm thu.

---

## 1. Các vị trí `web-ui/` đang hardcode `esp32` / `stm32` (ảnh hưởng `family: "avr"`)

### 1.1. `web-ui/app.js`
- **`getBlankStarterCode(boardId)` (L2591–2614) — lỗi hardcode nghiêm trọng:**
  - Hiện chỉ rẽ nhánh `stm32f4`, `stm32l4`, `stm32f1`, `esp32`. Khi đặt `uno_r3`, `nano_v3`, `mega2560_r3` (`family: "avr"`, `framework: "arduino"`), hàm rơi xuống nhánh mặc định `#include "vhal.h"` thay vì khung `#include <Arduino.h>` (`setup()`/`loop()`).
  - Cần ưu tiên kiểm tra `getBoardFrameworkKey(prof) === "arduino"` (áp dụng chung cho cả ESP32 Arduino lẫn AVR, với baud mặc định `9600` hoặc `115200` nhất quán).
- **`BOARD_FAMILY_GROUPS` (L688–694) & `getBoardFamilyGroupKey()` (L696–700):**
  - Chỉ nhận `stm32f4`, `stm32l4`, `stm32f1`, `esp32`; mọi họ khác rơi vào `"other"` (`"Khác"`). Cần thêm `{ key: "avr", label: "Arduino AVR" }` để `#board-select` dựng `<optgroup data-board-family="avr" label="Arduino AVR">`.
- **Bộ chọn Serial UART trong Board Inspector (L9302–9315) — lỗi trên Mega 2560:**
  - Nhánh tự sinh danh sách từ `prof.uarts` khi có > 1 UART đang khóa cứng `String(prof.family || "").startsWith("stm32")` (L9306). Mega 2560 có 4 cổng (`UART0`–`UART3` / `Serial`–`Serial3`) nhưng `family === "avr"` nên sẽ bị ẩn mất chọn UART trong Inspector. Cần bỏ điều kiện `startsWith("stm32")`, chỉ kiểm `prof.uarts && Object.keys(prof.uarts).length > 1`.
- **`substituteWiredPinsInSnippet()` (L6740–6776) & `openPartInfoModal()` (L6882):**
  - `parseEspNum` (L6740–6743) chỉ khớp `/^GPIO(\d+)$/i`, nên không tự thay được chân `D13`, `D2`, `A0`… của AVR vào đoạn code mẫu Arduino. Cần hỗ trợ thêm `^D(\d+)$` (trả số chân) và `^A(\d+)$` (giữ nguyên `A0`–`A15`).
  - L6882 ghi cứng tiêu đề `"Đoạn code mẫu — ESP32 Arduino (C++)"`, cần đổi tổng quát thành `"Đoạn code mẫu — Arduino (C++)"`.
- **`BOARD_HINTS` (L639–650), `BOARD_SPECS_TABLE` (L710–756) & `getBoardSpecsMeta()` (L768–815):**
  - Thiếu gợi ý & thông số AVR (`ATmega328P`, `ATmega2560`, LED `L` D13, logic 5 V, Nano `A6`/`A7` chỉ analog, Mega `Serial1`–`3`).
  - `getBoardSpecsMeta()` chưa đọc **`specs.eeprom_kb`** và **`prof.logic_v`**, đồng thời L798–800 luôn gắn chữ `"tối đa <clock_mhz> MHz"` (với AVR 16 MHz cố định nên ghi `"16 MHz cố định"`).
- **`openBoardInfoModal()` (L8016–8085):**
  - Chưa hiển thị `EEPROM`, `Mức logic (5 V / 3.3 V)`, thanh dùng bộ nhớ Flash/RAM từ `avr_check`, mục **"Hạn chế Mô phỏng nhanh"** cho AVR, và lý do chưa có Firmware thật (`prof.emulator?.available === false` với `reason`, VD `"M3b"`).
- **Ctrl+K Command Palette (L10954–10991):**
  - Chỉ có nhánh từ khóa cho `esp32` và `stm32`, thiếu nhánh `family === "avr"` với từ khóa `uno`, `nano`, `mega`, `mega2560`, `avr`, `arduino`, `328p`, `atmega328p`, `2560`, `atmega2560`, `5v`.
- **Luồng nhận `avr_check` & nháy LED `TX`/`RX` UART0:**
  - `runFirmware()` (L6525), `runNode()` (L6339), `analyzeProject()` (L4619) và `handleBoardMessage()` (L2005–2340) chưa xử lý trường/sự kiện `avr_check`.
  - `case "uart_tx":` (L2301) và `serialForm` submit `uart_rx` (L6658–6662) chưa báo sang `scene3d` để kích hoạt xung nháy LED `TX`/`RX` tối thiểu 50 ms.

### 1.2. `web-ui/config.js` (H2 — Cấu hình chân, Clock & Ngoại vi)
- **`_renderClockView()` (L1328–1586) — lỗi hardcode nghiêm trọng:**
  - Đang rẽ nhị phân `if (isEsp) { ... } else { /* form PLL STM32: nguồn HSI/HSE/PLL, M/N/P/Q, AHB/APB1/APB2 */ }` (L1352–1509).
  - Bảng chỉ số bên phải (L1530–1539) cũng rẽ `isEsp ? [SYSCLK, APB] : [SYSCLK, HCLK, PCLK1, PCLK2, TIMCLK1, TIMCLK2]`.
  - Hậu quả: với `family === "avr"`, tab Clock sẽ vẽ nhầm toàn bộ form PLL và các bus của STM32! Cần thêm nhánh **clock cố định / chỉ đọc** (khi `fam === "avr"` hoặc `tree?.fixed === true`): hiển thị thẻ chỉ đọc `16 MHz (thạch anh ngoài cố định, không đổi trong phần mềm)` và chỉ 1 chỉ số `SYSCLK / F_CPU = 16 MHz`.
- **`_renderCompareView()` (L1884–1886):**
  - `String(prof.family || "") === "esp32" ? [["SYSCLK / CPU", "sysclk"]] : [SYSCLK, HCLK, PCLK1, PCLK2]` — AVR cần đi theo nhánh 1 dòng `SYSCLK / F_CPU` thay vì 4 dòng STM32.
- **`_buildInitialPinoutFromReport()` (L590–597) & `_renderPeriphView()` (L1179, L1622, L1793–1809):**
  - L1622 fallback `defaultUart` ghi `esp32 ? "UART0" : "USART2"` (nên ưu tiên `prof.uarts` rồi mới fallback theo họ).
  - L1179 & L1800 mặc định độ phân giải ADC là `12-bit`; với AVR nên mặc định `10-bit` (và khóa chỉ đọc nếu chip cố định 10-bit).
  - L870 chuỗi gợi ý Generic mới nhắc `"STM32 (Nucleo / Blue Pill) hoặc ESP32"`, cần bổ sung `"Arduino AVR"`.

### 1.3. `web-ui/projectStore.js`
- **Phân nhánh I2C cứng theo `isEsp = prof?.family === "esp32"` (L2996, L3031–3038, L5182–5201, L5379–5396) — lỗi hardcode nghiêm trọng:**
  - Mọi board không phải `esp32` đều bị ép vào nhánh `else` của STM32; đặc biệt L3037 trong `getWiringObject()` ép `serI2c.bus = ... || "I2C1"` và bỏ qua `sda`/`scl`.
  - Nếu `boards.json` của AVR không khai báo `i2c_buses` (mà khai báo `sda: "A4", scl: "A5"`), UI sẽ ghi sai `"bus": "I2C1"` vào `vhal.json`!
  - Cần thay cả 3 chỗ `isEsp` bằng kiểm tra theo dữ liệu board: **`const hasFixedI2c = Boolean(prof?.i2c_buses && Object.keys(prof.i2c_buses).length > 0)`** (giống `connectI2cPin` ở L5615 đã làm đúng).
- **`formatPinFunction()` (L2071–2075, L2111, L2173):**
  - L2111: `const busLbl = wI2c.bus || (prof?.family === "esp32" ? "I2C0" : "I2C1");` — giả định non-ESP32 luôn là `I2C1`.
  - L2071–2074: mới có mô tả cho `GND`, `3V3`, `5V`, `VIN`; chưa có `IOREF` và `AREF`.
  - L2173: fallback cuối luôn trả `` `${pin} · GPIO` `` — sai với `A6`/`A7` của Nano (chỉ có `caps: ["adc"]`, không có `"gpio"` → cần hiện `"Chỉ ADC"`).
- **`_generateNodeId()` (L1642–1648):**
  - Mới có tiền tố `"esp32"` và `"stm32"`; AVR rơi vào `"node"`. Nên bổ sung nhánh `fam === "avr"` dùng tiền tố rõ ràng (VD `"uno"` / `"nano"` / `"mega"` theo `layout.model`, hoặc `"avr"`) để trực quan khi nối G2 Mega ↔ Uno.

### 1.4. `web-ui/wiring.js`
- **`_eligiblePins()` (L135–147) — lỗi nghiêm trọng với chân chỉ-ADC (`A6`, `A7` của Nano):**
  - Hiện `need === "out"` chỉ kiểm `!p.caps.includes("input_only")`, và `need === "in"` trả toàn bộ `pins`.
  - Vì `A6`/`A7` trên Nano có `caps: ["adc"]` (không có `"gpio"`), chúng sẽ **vẫn xuất hiện trong danh sách chọn chân của LED, nút nhấn, relay, còi…** và có thể bị tính năng tự nối dây chọn nhầm!
  - Cần lọc rõ:
    - `need === "out"`: yêu cầu `p.caps.includes("gpio") && !p.caps.includes("input_only")` (khi `p.caps` có dữ liệu);
    - `need === "in"`: yêu cầu `p.caps.includes("gpio") || p.caps.includes("input_only")` (loại bỏ chân chỉ-`adc`).
- **`_renderSerialRow()` (L1262–1268) — lỗi trên Mega 2560:**
  - Chặn cứng `const isStm32 = String(profile?.family || "").toLowerCase().startsWith("stm32"); if (!isStm32) return null;`. Cần đổi sang kiểm `uartKeys.length > 1` để Mega 2560 hiện chọn `UART0`–`UART3` trong bảng Đấu dây.
- **`_renderPartLibrary()` (L458–463, L565–583, L599–602), `boardShortDescVi()` (L30–60), `boardFamilySubLabel()` (L62–70), `_thumbMetaForItem()` (L288–308):**
  - Hiện chỉ tách `stm32*` và `esp32`, dồn mọi họ khác vào `otherBoards` dưới tiêu đề `"Khác"` với badge xám `"MCU"`.
  - Cần thêm nhóm riêng `"Arduino AVR"` (`data-board-family="avr"`), giữ 1 mục riêng cho từng board (`uno_r3`, `nano_v3`, `mega2560_r3`), badge `"UNO"` / `"NANO"` / `"MEGA"` theo `layout.color`, và đầy đủ từ khóa tìm kiếm `uno`, `nano`, `mega`, `avr`, `arduino`, `328p`, `2560`.

### 1.5. `web-ui/scene3d.js`
- **LED onboard `L`, `TX`, `RX`, `ON` (L2246–2281, L6712–6728, L7464–7559) — lỗi nghiêm trọng:**
  - L6712 (`else if (bp.kind === "led" && bp.pin)`) và L7545 (`if (!isLed || !bp.pin) continue;`) bắt buộc LED onboard phải có `bp.pin` và tra trong `wiring.leds`.
  - Hậu quả: 3 LED `TX`, `RX`, `ON` (không gắn với slot `wiring.leds`) sẽ **không bao giờ sáng trong 3D và bị loại khỏi mảng trả về của `onboardLeds()`** (cả 2D lẫn 3D).
  - Cần hỗ trợ thêm LED không theo GPIO (theo `role`: `"power"` cho `ON`, `"uart_tx"`/`"uart_rx"` cho `TX`/`RX` với bộ hẹn giờ giữ sáng ≥ 50 ms khi nhận/gửi byte UART0).
- **Hướng cổng USB & jack DC trên board ngang (L2353–2422) — lỗi nghiêm trọng trên Uno & Mega:**
  - L2360 (`isUsbPart`): `const faceSign = lz >= 0 ? 1 : -1;` luôn đặt miệng cổng USB quay theo trục `±Z` (cạnh trên/dưới). Trên Uno & Mega đặt ngang (`68,6 × 53,4` và `101,6 × 53,3`), cổng USB-B và jack DC nằm ở **cạnh trái (`-X`)**, nên miệng cổng sẽ bị xoay sai 90°!
  - L2353–2397 chưa có hình học **`variant: "usbb"`** (khối vuông kim loại cao ~10,8 mm, gấp ~3 lần micro/mini USB).
  - L2398–2422 (`isJackPart`) đang hardcode **jack âm thanh 3.5 mm màu xanh lá** (`0x14532d`, cao 4,4 mm, quay hướng `+Z`) của STM32F4DISCOVERY — không thể dùng nguyên trạng cho **jack nguồn DC 2.1 mm vỏ đen** (cao ~10,8 mm, quay hướng `-X`) của Uno/Mega!
- **Header cái & nhãn nguồn `AREF` (L58–60, L2084–2141):**
  - `DISPLAY_POWER_LABELS` (L58–60) thiếu `"AREF"` (đã có `"IOREF"`, `"3V3"`, `"5V"`, `"GND"`, `"VIN"`).
  - Header 3D hiện dựng chân đực (male pin) cho mọi board; cần hỗ trợ header cái (female block đen cao ~8,5 mm có lỗ cắm) cho Uno và Mega.
- **Hình dáng MCU DIP-28 trên Uno (L2474–2493):**
  - Mọi chip `kind: "mcu"` (trừ module RF ESP32) đang vẽ 4 cạnh chân LQFP; nên hỗ trợ `variant: "dip"` cho ATmega328P-PU (2 hàng chân dọc cạnh dài).

### 1.6. `web-ui/board.js`, `web-ui/workbench2d.js` & `web-ui/visualparts.js`
- **`web-ui/board.js` (L7–8, L786–787) — hardcode `ADC_VREF = 3.3` & `ADC_MAX = 4095`:**
  - Thanh trượt ADC luôn hiển thị `(0.00V..3.30V)` và thang `0..4095`. Trên board AVR (`logic_v: 5`, ADC 10-bit `0..1023`), điện áp hiển thị sẽ sai (`3.30V` thay vì `5.00V`). Cần đọc `profile?.logic_v || 3.3` (xem §4.4).
- **`web-ui/workbench2d.js` (L257–262):**
  - Tooltip chân 2D chưa nhận diện chân chỉ-ADC (`caps` có `"adc"` nhưng không có `"gpio"` → cần hiện `"Chỉ ADC (không digital)"` cho `A6`/`A7` của Nano).
- **`web-ui/visualparts.js` (L14–15, L66–69) — trùng board trang trí:**
  - `VISUAL_PARTS_CATALOG` đang có sẵn `{ ref: "arduino_uno", ... }` và `{ ref: "arduino_nano", ... }`, trong khi `VISUAL_TO_SIMULATED_BOARD` mới có `bluepill_f103` và `esp32_s3_devkit`.
  - Cần bổ sung `arduino_uno: "uno_r3"` và `arduino_nano: "nano_v3"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn bản trang trí trùng khỏi mục *"Chỉ hình (chưa mô phỏng)"* mà vẫn mở được scene F4/F5 cũ.

---

## 2. Dữ liệu `layout` trong `boards.json` cần cho mô hình 3D 3 board AVR

### 2.1. Quy ước hướng PCB & mã `layout.model`
Giữ quy ước gốc `[0, 0]` là góc trên-trái mặt PCB, đơn vị **mm**, `headers[].origin` là chân `(r=0, c=0)`, `pins[]` duyệt row-major:
- `uno_r3` → **`layout.model: "arduino_uno"`**, đặt **ngang** **`size: [68.6, 53.4]`**, `thickness: 1.6`, `color: "#006699"` (cạnh trái `x ≈ 0`: USB-B ở trên, jack DC ở dưới; cạnh trên `y ≈ 2.54`: dãy digital; cạnh dưới `y ≈ 50.8`: nguồn + analog).
- `nano_v3` → **`layout.model: "arduino_nano"`**, đặt **dọc** **`size: [18.0, 45.0]`**, `thickness: 1.6`, `color: "#006699"` (hoặc `"#0284c7"`; cạnh trên `y ≈ 0`: Mini-USB; 2 dãy header đực 1×15 dọc mép trái/phải; cạnh dưới `y ≈ 43`: ICSP 2×3).
- `mega2560_r3` → **`layout.model: "arduino_mega"`**, đặt **ngang** **`size: [101.6, 53.3]`**, `thickness: 1.6`, `color: "#006699"` (phần trái `x = 0..68.6` giữ đúng tương thích shield của Uno; phần mở rộng bên phải có thêm dãy `D14`–`D21`, `A8`–`A15` và header 2×18 `D22`–`D53` dọc cạnh phải `x ≈ 96`).

### 2.2. Cách biểu diễn khe lệch 160 mil (4,064 mm) giữa `D7` và `D8`
`scene3d.js` đặt từng header theo tọa độ tuyệt đối `origin: [x, y]` và `pitch: 2.54`, nên **không cần đổi thuật toán lưới** — chỉ cần tách dãy digital cạnh trên của Uno và Mega thành **2 khối header độc lập**:
- Khối trái `J_D8_13` (`rows: 1, cols: 10, pitch: 2.54`): chân cuối bên phải là `D8` tại `x_D8`.
- Khối phải `J_D0_7` (`rows: 1, cols: 8, pitch: 2.54`): chân đầu bên trái là `D7` tại **`x_D7 = x_D8 + 4.064`** (đúng **160 mil**, thay vì `2.54 mm` / 100 mil giữa các chân thường — lệch thêm đúng `1,524 mm` = 60 mil như bản vẽ cơ khí Arduino Uno/Mega R3).
- *(Lưu ý trên bản vẽ R3 thật: nhìn từ mặt trên với USB-B bên trái, thứ tự từ trái sang phải cạnh trên là `SCL, SDA, AREF, GND, D13..D8` — khe 160 mil — `D7..D0`, nên `origin.x` tăng dần từ trái sang phải với `cols: 10` và `cols: 8`, `rows: 1`.)*

### 2.3. Mở rộng tùy chọn trên schema `layout.headers[]` và `layout.parts[]` (tương thích ngược 100%)
1. **Trên `layout.headers[]`:**
   - **`style`: `"female" | "male"`** (tùy chọn, mặc định `"male"` cho board cũ):
     - Uno & Mega dùng **`"female"`** → 3D dựng khối nhựa đen cao ~8,5 mm có lỗ cắm vuông phía trên (điểm cắm dây `pyTop` đặt ngay miệng lỗ cắm).
     - Nano dùng **`"male"`** (2 hàng 1×15 bước 2,54 mm, rộng cách nhau 15,24 mm = 600 mil chuẩn cắm breadboard).
2. **Trên `layout.parts[]`:**
   - **`side`: `"left" | "right" | "top" | "bottom"`** (tùy chọn): chỉ rõ hướng miệng cổng của `kind: "usb"` và `kind: "jack"` (Uno & Mega: `"left"`; Nano: `"top"`). Khi vắng mặt, `scene3d.js` giữ fallback theo `lz >= 0` như board cũ.
   - **`kind: "usb"` + `variant: "usbb"`** (Uno, Mega): vỏ kim loại bạc hình hộp vuông cao ~10,8 mm (`size: [16.0, 12.0]`), có miệng cắm hình thang/bo góc đặc trưng USB-B hướng ra cạnh `"left"`. Nano dùng **`variant: "mini"`** (`size: [7.6, 9.2]`, `side: "top"`).
   - **`kind: "jack"` + `variant: "dc"`** (Uno, Mega): jack nguồn DC 2,1 mm vỏ nhựa đen `#111827`, cao ~10,8 mm (`size: [14.0, 9.0]`), có lỗ tròn + lõi kim loại giữa hướng ra cạnh `"left"`. *(Tách khỏi jack âm thanh 3,5 mm màu xanh lá của F407 Discovery — giữ mặc định khi `variant` không phải `"dc"`.)*
   - **`kind: "led"` + `role`** (tùy chọn, mặc định `"gpio"` khi có `pin`):
     - `role: "gpio"`, `pin: "D13"`, `color: "#f59e0b"` → LED **`L`** (điều khiển bởi trạng thái GPIO/PWM chân `D13`).
     - `role: "uart_tx"`, `uart: "UART0"`, `color: "#f59e0b"` → LED **`TX`** (nháy ≥ 50 ms khi UART0 phát byte).
     - `role: "uart_rx"`, `uart: "UART0"`, `color: "#f59e0b"` → LED **`RX`** (nháy ≥ 50 ms khi UART0 nhận byte).
     - `role: "power"`, `color: "#22c55e"` → LED **`ON`** (luôn sáng khi board có nguồn).
   - **`kind: "mcu"` + `variant: "dip" | "tqfp"`** (tùy chọn):
     - Uno: `"dip"` (`size: [35.5, 7.6]`, 2 hàng chân dọc cạnh dài);
     - Nano: `"tqfp"`, `rot: 45` (`size: [7.0, 7.0]`, đặt xoay chéo 45° đặc trưng giữa board hẹp 18 mm);
     - Mega: `"tqfp"` (`size: [14.0, 14.0]`).
   - **`kind: "reset"`** (hoặc `kind: "button"` không có `pin`): nút RESET chỉ hình, không tương tác nút nhấn mô phỏng (§38.2).
   - **`kind: "icsp"`** (tùy chọn): khối 6 chân đực 2×3 trang trí chuẩn ICSP.

### 2.4. Phác thảo cấu trúc `layout.parts[]` & `headers[]` gợi ý cho 3 board
- **Arduino Uno R3 (`"arduino_uno"`, `size: [68.6, 53.4]`):**
  - `headers`: `J_D8_13` (1×10, `style: "female"`, `origin: [16.5, 2.54]`), `J_D0_7` (1×8, `style: "female"`, `origin: [43.42, 2.54]` → khoảng cách tâm `D8` tới `D7` đúng `4,064 mm` = 160 mil), `J_PWR` (1×8, `style: "female"`, `pins: ["NC", "IOREF", "RESET", "3V3", "5V", "GND", "GND", "VIN"]`), `J_ANALOG` (1×6, `style: "female"`, `pins: ["A0", "A1", "A2", "A3", "A4", "A5"]`).
  - `parts`: `USB` (`kind: "usb", variant: "usbb", side: "left"`), `DC_JACK` (`kind: "jack", variant: "dc", side: "left"`), `MCU` (`kind: "mcu", variant: "dip", label: "ATmega328P"`), `RESET` (`kind: "reset"`), `L` (`role: "gpio", pin: "D13", color: "#f59e0b"`), `TX` (`role: "uart_tx", uart: "UART0", color: "#f59e0b"`), `RX` (`role: "uart_rx", uart: "UART0", color: "#f59e0b"`), `ON` (`role: "power", color: "#22c55e"`), `ICSP` (`kind: "icsp"`).
- **Arduino Nano (`"arduino_nano"`, `size: [18.0, 45.0]`):**
  - `headers`: `J_LEFT` (15×1, `style: "male"`, `origin: [1.38, 4.7]`, `pins: ["D13", "3V3", "AREF", "A0", "A1", "A2", "A3", "A4", "A5", "A6", "A7", "5V", "RESET", "GND", "VIN"]`), `J_RIGHT` (15×1, `style: "male"`, `origin: [16.62, 4.7]`, `pins: ["D12", "D11", "D10", "D9", "D8", "D7", "D6", "D5", "D4", "D3", "D2", "GND", "RESET", "D0", "D1"]`).
  - `parts`: `USB` (`kind: "usb", variant: "mini", side: "top"`), `MCU` (`kind: "mcu", variant: "tqfp", rot: 45, label: "ATmega328P"`), `RESET` (`kind: "reset"`), 4 LED `L` (`D13`), `TX`, `RX`, `ON`, `ICSP` ở đáy bo.
- **Arduino Mega 2560 R3 (`"arduino_mega"`, `size: [101.6, 53.3]`):**
  - `headers`: giữ đúng 4 khối tương thích Uno bên trái (`J_D8_13`, `J_D0_7` có khe 160 mil, `J_PWR`, `J_A0_7` 1×8), cộng thêm `J_COMM` cạnh trên (`D14`–`D21`, 1×8), `J_A8_15` cạnh dưới (`A8`–`A15`, 1×8), và khối `J_D22_53` cạnh phải (`rows: 18, cols: 2, style: "female"`, gồm `5V, 5V, D22..D53, GND, GND`).
  - `parts`: `USB` (`variant: "usbb", side: "left"`), `DC_JACK` (`variant: "dc", side: "left"`), `MCU` (`variant: "tqfp", label: "ATmega2560"`), `RESET`, 4 LED `L` (`D13`), `TX`, `RX`, `ON`, `ICSP`.

*(Tọa độ chính xác từng header/part theo bản vẽ cơ khí Arduino R3 sẽ do Claude chốt khi điền `boards.json`.)*

---

## 3. Thiết kế hiển thị `avr_check`, thanh Flash/RAM và "Hạn chế Mô phỏng nhanh"

### 3.1. Chẩn đoán `avr_check` trong khung Log biên dịch (`#compiler-panel`, ngăn phải → tab `Code`)
Hiện `#compiler-panel` (`index.html` L1450–1465) chỉ có `<pre id="compiler-log">` dạng văn bản thuần. Để đáp ứng §38.4 & §38.8 mà không làm chật khung 1366×768:
1. **Dải trạng thái `#avr-check-banner` (nằm ngay trên `<pre id="compiler-log">`, ẩn với board không phải AVR):**
   - `status === "error"`: **dải nền đỏ** ghi rõ `"Không nạp được vào <tên board> thật — Mô phỏng nhanh vẫn chạy được"` kèm tóm tắt Flash/RAM.
   - `status === "warn"`: dải vàng nhẹ ghi `"Kiểm AVR: có N cảnh báo"` kèm tóm tắt Flash/RAM.
   - `status === "ok"`: dòng gọn màu xanh `"Kiểm AVR đạt · <tool>"` kèm tóm tắt Flash/RAM.
   - `status === "unavailable"`: **dòng màu xám** `"Chưa kiểm được với avr-gcc"`.
   - Khi đang chờ `avr-gcc` chạy song song: dòng xám `"Đang kiểm mã với avr-gcc…"`.
2. **Danh sách chẩn đoán bấm nhảy dòng `#avr-check-diagnostics` (ngay dưới banner, trên `#compiler-log`):**
   - Render mỗi mục trong `avr_check.diagnostics[]` thành nút/dòng có thể click:
     - Badge cấp độ (`error` đỏ / `warning` vàng), mã chẩn đoán (`avr_int16`, `avr_ram_full`, `avr_ram_low`, `avr_flash_full`, `avr_compile`, `avr_gcc`), vị trí `file:line:col`, và nội dung `message` (tooltip hiện chuỗi `raw` gốc từ `avr-gcc`).
     - Click vào dòng chẩn đoán gọi lại **`openFileAtLine(diag.file, diag.line, nodeId)`** (`app.js` L2971–3014) để mở đúng tệp, chuyển ngăn phải sang tab `Code`, chọn và cuộn tới đúng dòng lỗi/cảnh báo.
3. **Thông báo khi ngăn phải đang đóng:**
   - Khi `avr_check.status === "error"` hoặc có cảnh báo (`avr_int16`, `avr_ram_low`, …), tự mở rộng `#compiler-panel` (`setCompilerLogCollapsed(false)`), cập nhật số cảnh báo trên thanh trạng thái `#sb-warnings-btn` và chấm màu trên tab `Code` để người dùng đang nhìn bàn 3D vẫn nhận ra ngay sau khi bấm Run.

### 3.2. Thanh dùng bộ nhớ Flash / RAM (đổi màu ở 75% và 100%)
Hiển thị đồng bộ ở **3 chỗ** (cùng 1 hàm dựng thanh):
1. **Board Inspector (`#inspector-avr-memory`)** — ngay dưới dòng thông số board khi chọn board AVR.
2. **Modal Thông tin board (`openBoardInfoModal`, `#board-info-avr-memory`)** — kèm đầy đủ `specs` (`Flash`, `SRAM`, `EEPROM`, `Clock 16 MHz cố định`, `Logic 5 V`).
3. **Tóm tắt 1 dòng trong `#avr-check-banner` (tab `Code`)** — để khi đang viết code thấy ngay mức chiếm Flash/RAM sau mỗi lần bấm Run mà không phải chuyển tab.

Quy tắc ngưỡng màu thanh tiến độ (§38.4 & §38.8):
- `pct = used / max * 100` (độ rộng thanh kẹp tối đa `100%`):
  - **`< 75%`**: xanh lá (`data-mem-level="ok"`);
  - **`≥ 75%` và `≤ 100%`** (hoặc `> 75%` đến `≤ 100%`, khớp `avr_ram_low`): vàng/cam (`data-mem-level="warn"`);
  - **`> 100%`** (khớp `avr_flash_full` / `avr_ram_full`): đỏ (`data-mem-level="error"`), ghi rõ số byte vượt (`VD: 3.120 / 2.048 B (152% — vượt 1.072 B)`).
- Chưa có dữ liệu `avr_check`: hiển thị thanh rỗng `"Bấm Run để đo Flash/RAM bằng avr-gcc"`. Khi `unavailable`: hiển thị dòng xám `"Chưa kiểm được với avr-gcc"`.

### 3.3. "Hạn chế Mô phỏng nhanh" cho board AVR
- Trong **Modal Thông tin board (`openBoardInfoModal`)**: thêm mục riêng **`Hạn chế Mô phỏng nhanh`** (`.board-info-native-limits`) khi `prof.family === "avr"`, ghi rõ:
  - *`int` chạy ở độ rộng 32 bit trên Mô phỏng nhanh (AVR thật là 16 bit — hãy chú ý cảnh báo `avr_int16` từ kiểm AVR);*
  - *Chưa mô phỏng thanh ghi timer/ngắt trực tiếp (`TCCR*`, `TIMSK*`, `OCR*`, `ISR(...)`), `sleep`, `watchdog`, `SoftwareSerial` (dành cho Firmware thật M3b).*
- Trong **Inspector board** & **tooltip pill board trên thanh tiêu đề**: gắn nhãn gọn `"Mô phỏng nhanh · 5V"` có tooltip nêu ngắn 2 hạn chế trên.

### 3.4. Vòng đời dữ liệu `avr_check`
- Lưu theo node: `avrCheckByNode = new Map()` (`nodeId -> avr_check`), hỗ trợ cả đơn board (`"main"`) lẫn nhiều board (G1).
- Cập nhật từ cả 3 nguồn: phản hồi `/api/run` (`data.avr_check`), phản hồi `/api/project/analyze` (`data.avr_check` / `data.nodes[nid].avr_check`), và sự kiện WS `avr_check` (khi chạy song song xong sau `/api/run`).
- Khi bắt đầu Run mới (`compiling`): đánh dấu đang kiểm (`pending`) để không lẫn kết quả cũ; khi đổi sang board khác hoặc xóa board: xóa bản lưu cũ của node đó.

---

## 4. Các điểm mơ hồ cần chốt trước khi mở M3

1. **Hợp đồng chi tiết của `avr_check` qua HTTP & WebSocket (Claude + Codex):**
   - **Tên file `diagnostics[].file`:** Ví dụ §38.4 ghi `"file": "sketch.ino"`, còn UI đặt tên tệp mặc định là `"firmware.ino"` (và ở dự án nhiều board là `<node_dir>/firmware.ino`). Đề xuất backend ánh xạ lại về đúng tên tệp trong `files[]` của người dùng; phía UI cũng sẽ fallback về `mainFilePath` / tệp `.ino` của node nếu tên không khớp 100%.
   - **Cấu trúc tin WS `avr_check`:** Chốt định dạng phẳng `{"type": "avr_check", "node": "main", "status": ..., "flash": ..., "ram": ..., "diagnostics": ..., "tool": ..., "ms": ...}` hay lồng `{"type": "avr_check", "node": "main", "avr_check": {...}}`?
   - **Chống kết quả đến trễ (race condition):** Khi người dùng bấm Run liên tiếp 2 lần (sửa code xong bấm Run ngay trong lúc `avr-gcc` lần 1 chưa xong), đề xuất kèm mã định danh lượt build (VD `seq` hoặc `build_id`) hoặc backend tự hủy tiến trình `avr-gcc` cũ trước khi chạy lượt mới để `avrCheck()` không bị ghi đè bởi kết quả cũ.
   - **Ngưỡng chính xác 75% và 100%:** §38.4 ghi `avr_ram_low` khi `> 75%`, §38.8 ghi *"đổi màu ở 75 % và 100 %"*. Xác nhận thanh đổi sang vàng từ `used / max >= 0.75` (hoặc `> 0.75`) và sang đỏ khi `used > max` (`> 100%`), đồng nhất với mã `avr_ram_low` / `avr_ram_full` / `avr_flash_full` từ backend.

2. **LED onboard `L`, `TX`, `RX`, `ON` — nguồn kích hoạt & hợp đồng `onboardLeds()`:**
   - **Schema `layout.parts[]`:** Chốt dùng trường `role: "gpio" | "uart_tx" | "uart_rx" | "power"` (và `uart: "UART0"` cho `TX`/`RX`) + màu hex rõ ràng (`L`: `#f59e0b`, `TX`: `#f59e0b`, `RX`: `#f59e0b`, `ON`: `#22c55e`) để UI không suy đoán từ tên.
   - **Điều kiện sáng của `ON`:** Xác nhận `ON` sáng (`on: true`) ngay khi board đặt trên bàn và rail `5V` có điện (không chờ bấm Run), chỉ tắt khi nguồn cấp lỗi/mất điện trong H1?
   - **Sự kiện nháy `TX`/`RX` trên UART0 (kể cả khi nối G2 Mega `Serial1` → Uno `Serial`):**
     - Trên Mega 2560, `TX`/`RX` chỉ gắn với **UART0** (USB-UART), không gắn với `Serial1`–`Serial3`. Xác nhận tin WS `uart_tx` có mang tên cổng (hoặc mặc định chỉ nháy khi cổng đang chọn là `UART0`/mặc định)?
     - Khi Mega gửi dữ liệu qua dây G2 (`Serial1` → `D0/RX` của Uno trong `m3_accept_final.py`), bridge có gửi tin hiệu hoạt động UART0 (`uart_rx` / `bus_log`) để LED `RX` của Uno nháy trên 3D không, hay LED `RX` chỉ nháy khi gửi từ Serial Monitor?
   - **Bảng mạch ảo khi đặt board trống:** §38.2 đặt `wiring.leds = ["D13","D12","D11","D10"]`, nhưng board thật chỉ có 1 LED onboard `L` (`D13`). Xác nhận khi bàn trống (chưa kéo LED ngoài), Bảng mạch ảo chỉ hiện **1 LED `L (D13)`** (nhờ `_profileOnboardLeds()` lọc theo `layout.parts`), còn `D12`/`D11`/`D10` chỉ hiện khi dự án/ví dụ hoặc người dùng gắn LED ngoài (khớp §38.8 *"Bảng mạch ảo: LED L"*).

3. **Khai báo I2C của AVR trong `boards.json` & 2 chân `SDA`/`SCL` nhân bản trên header Uno/Mega:**
   - Vì AVR có chân I2C phần cứng **cố định** (`A4`/`A5` trên Uno/Nano; `D20`/`D21` trên Mega), đề xuất chốt `boards.json` có **`"i2c_buses": {"I2C": ["A5", "A4"]}`** (Uno/Nano) và **`{"I2C": ["D21", "D20"]}`** (Mega) — hoặc nếu muốn giữ `wiring.i2c` dạng `{ "sda": "A4", "scl": "A5" }` không dùng `i2c_buses` thì cần chốt rõ để UI và `projectStore.js` xử lý nhất quán (tránh lỗi L3037 ép `bus: "I2C1"`).
   - Trên header cạnh trên của Uno R3 và Mega 2560 có 2 lỗ `SDA`/`SCL` cạnh `AREF` nối song song với `A4`/`A5` (Uno) hoặc `D20`/`D21` (Mega). Chốt tên 2 lỗ này trong `layout.headers[].pins[]` là **`"A4"`, `"A5"`** (Uno) và **`"D20"`, `"D21"`** (Mega) để người dùng cắm dây I2C 3D trực tiếp vào cạnh trên được ngay (`scene3d.js` đã hỗ trợ nhiều chân cùng tên), hay để nhãn `"SDA"`/`"SCL"` không nối dây được?

4. **ADC 10-bit / 5 V trên giao thức `/ws` và Bảng mạch ảo (`board.js`):**
   - Xác nhận giao thức `/ws` `{"type": "adc", "ch": 0, "val": 0..4095}` **giữ nguyên khoảng chuẩn `0..4095`** (runtime AVR quy đổi ra `0..1023` và mV theo `5 V`), còn `board.js` đọc `profile.logic_v` (`5`) để hiển thị đúng **`(0.00V..5.00V)`** (và có thể kèm giá trị 10-bit `0..1023` khi `adc_bits === 10` hoặc `family === "avr"`).
   - Nếu cần UI đọc độ phân giải ADC động (không đoán theo `family`), đề xuất thêm trường tùy chọn `specs.adc_bits` (`10` cho AVR, `12` cho STM32/ESP32).

5. **Dữ liệu H2 Clock cố định & hướng/màu PCB 3 board:**
   - Xác nhận `/api/config/clock_tree` cho AVR trả cờ **`fixed: true`** (hoặc `editable: false`) cùng `sysclk: 16000000`, không trả `hclk`/`pclk1`/`pclk2`, để `config.js` hiển thị chế độ chỉ đọc mà không hardcode theo `family`.
   - Xác nhận hướng PCB: Uno `[68.6, 53.4]` và Mega `[101.6, 53.3]` đặt **ngang** (USB-B & jack DC cạnh trái `-X`), Nano `[18.0, 45.0]` đặt **dọc** (Mini-USB cạnh trên `-Z`); ẩn `arduino_uno` và `arduino_nano` trang trí qua `VISUAL_TO_SIMULATED_BOARD`.
   - Xác nhận 2 mã H1 mới ở §38.5 (`level_mismatch`, `weak_pullup`) dùng nguyên schema `issues[]` của `/api/electrical/check` hiện có (`level`, `code`, `message`, `fix`, `node`, `slot`) để tab Nguồn và Báo cáo khả thi tự hiển thị mà không cần thêm nhánh đặc biệt.

---

## 5. Đề xuất Hook nghiệm thu & Selector DOM cho M3

Để `web-ui/tests/test_m3_boards.py` và `coordination/m3_accept_final.py` thống nhất ngay từ đầu:

1. **`window.__vhalStudio.getActiveBoardId()`** *(đã có)*:
   - Trả `"uno_r3"`, `"nano_v3"`, `"mega2560_r3"`, …
2. **`window.__vhalScene3d.boardModelId(nodeId?)`** *(đã có từ M1)*:
   - Trả `"arduino_uno"`, `"arduino_nano"`, `"arduino_mega"`; hoạt động ở cả 2D và 3D, hỗ trợ nhiều board (`nodeId`).
3. **`window.__vhalScene3d.onboardLeds(nodeId?)`** *(mở rộng cho LED không dùng GPIO `TX`/`RX`/`ON`)*:
   - Trả đủ 4 phần tử theo `layout.parts[]` (hoạt động cả 2D và 3D, hỗ trợ `nodeId`):
     ```json
     [
       { "name": "L",  "pin": "D13", "role": "gpio",    "color": "#f59e0b", "on": true,  "brightness": 1 },
       { "name": "TX", "pin": null,  "role": "uart_tx", "color": "#f59e0b", "on": false, "brightness": 0 },
       { "name": "RX", "pin": null,  "role": "uart_rx", "color": "#f59e0b", "on": false, "brightness": 0 },
       { "name": "ON", "pin": null,  "role": "power",   "color": "#22c55e", "on": true,  "brightness": 1 }
     ]
     ```
   - Khi nhận `uart_tx` (hoặc gửi `uart_rx`) trên UART0, phần tử `TX` (hoặc `RX`) có `on: true, brightness: 1` trong ít nhất **50 ms** rồi tự tắt.
4. **`window.__vhalStudio.avrCheck(nodeId?)`** *(mới, §38.8)*:
   - Trả bản sao sâu (deep clone) của object `avr_check` mới nhất cho `nodeId` (mặc định node đang chọn / `"main"`):
     `{ status, tool, flash: { used, max }, ram: { used, max }, diagnostics: [...], ms }`
   - Trả `null` khi chưa có kết quả hoặc node không phải board AVR.
5. **Selector DOM chuẩn cho CDP:**
   - **Bộ chọn board, Palette & Ctrl+K:**
     - `#board-select optgroup[data-board-family="avr"]` chứa 3 `<option>`: `uno_r3`, `nano_v3`, `mega2560_r3`.
     - Palette trái: `.palette-subhead[data-board-family="avr"]` ("Arduino AVR"), `.palette-item[data-board-id="uno_r3"]`, `nano_v3`, `mega2560_r3`; **không** xuất hiện `.palette-item[data-visual-ref="arduino_uno"]` hay `arduino_nano`.
     - Ctrl+K: gõ `uno`, `nano`, `mega`, `avr`, `328p`, `2560` trả đúng board AVR tương ứng.
   - **Khung `avr_check` & nhảy tới dòng:**
     - `#avr-check-banner[data-avr-status="ok|warn|error|unavailable"]`
       - `error`: chứa chuỗi `"Không nạp được vào"` (kèm tên board);
       - `unavailable`: chứa chuỗi `"Chưa kiểm được với avr-gcc"`.
     - `#avr-check-diagnostics .avr-diag-item[data-diag-code="avr_int16"][data-diag-line="..."]` — click nhảy tới đúng dòng trong `#code-editor` (cập nhật `#editor-cursor` và `window.__vhalConfigLastJump`).
   - **Thanh Flash / RAM & Thông tin board:**
     - `[data-avr-mem="flash"][data-mem-level="ok|warn|error"]` và `[data-avr-mem="ram"][data-mem-level="ok|warn|error"]` (có cả trong Inspector `#inspector-avr-memory` và Modal Thông tin board `#board-info-avr-memory`).
     - Modal Thông tin board: hiện EEPROM (`1 KB` / `4 KB`), `5 V`, và khối `.board-info-native-limits` nêu hạn chế `int` 32 bit & không có thanh ghi timer/ngắt.
   - **Bảng mạch ảo, H2 & 3D:**
     - Bảng mạch ảo: LED L hiển thị nhãn `D13`; biến trở `A0` hiện thang áp `0.00V..5.00V`.
     - H2 Clock: `#cfg-clock-fixed` hiển thị chỉ đọc `16 MHz` (không xuất hiện `#cfg-clock-source` / `#cfg-clock-m`).
     - Nano `A6`/`A7`: không xuất hiện trong dropdown chọn chân của LED (`need="out"`), chỉ xuất hiện cho cảm biến/biến trở (`need="adc"`).
     - Mega 2560: chọn được `UART0`–`UART3` trong Inspector & bảng Đấu dây; nối G2 `Serial1` (`D18`/`D19`) sang `Uno` `Serial` (`D0`/`D1`).
     - 3D: `screenPos({ board: "D13" })`, `screenPos({ board: "A0" })` trả tọa độ hợp lệ trên cả 3 board.

---

## 6. Tóm tắt danh sách điểm cần chốt trước khi mở M3

1. **Bỏ toàn bộ nhánh nhị phân `esp32 ? ... : stm32`:** Chốt hướng chuẩn hóa đọc theo metadata (`framework`, `i2c_buses`, `uarts`, `logic_v`, `specs.eeprom_kb`, `clock_tree.fixed`) cho `app.js`, `config.js`, `projectStore.js`, `wiring.js`, `board.js` — đặc biệt sửa lỗi I2C (`getWiringObject`), Clock H2 (chỉ đọc 16 MHz), Starter code `.ino`, Mega multi-UART và lọc chân chỉ-ADC `A6`/`A7` trên Nano.
2. **Schema `layout` 3D cho Uno / Nano / Mega:** Chốt hướng PCB (Uno/Mega ngang, Nano dọc), tách 2 header cạnh trên cho khe lệch **160 mil (4,064 mm)** giữa `D7`–`D8`, bổ sung trường tùy chọn `headers[].style` (`"female"|"male"`), `parts[].side` (`"left"|"top"`), `usb.variant: "usbb"`, `jack.variant: "dc"`, `mcu.variant: "dip"|"tqfp"`, và ẩn `arduino_uno`/`arduino_nano` trang trí qua `VISUAL_TO_SIMULATED_BOARD`.
3. **4 LED onboard `L`, `TX`, `RX`, `ON` & `onboardLeds()`:** Chốt trường `role: "gpio"|"uart_tx"|"uart_rx"|"power"` trong `layout.parts[]`, điều kiện sáng của `ON`, phạm vi nháy `TX`/`RX` trên UART0 (kể cả khi nối G2 Mega → Uno), và cấu trúc 4 phần tử trả về của `onboardLeds()`.
4. **Hợp đồng `avr_check` & nhảy dòng:** Chốt đường dẫn `diagnostics[].file` khớp tên tệp người dùng, định dạng sự kiện WS `avr_check` + chống race condition khi Run liên tiếp, ngưỡng đổi màu thanh Flash/RAM 75%/100%, và vị trí hook **`window.__vhalStudio.avrCheck(nodeId?)`**.
5. **I2C cố định & thang ADC 5 V:** Chốt AVR khai báo `i2c_buses` (hay `sda`/`scl`), tên chân `SDA`/`SCL` nhân bản trên header Uno/Mega (`"A4"`/`"A5"` và `"D20"`/`"D21"` hay `"SDA"`/`"SCL"`), và giữ nguyên thang `/ws` `adc` `0..4095` trong khi UI hiển thị điện áp theo `logic_v: 5`.
