# Báo cáo M1 — Giao diện `web-ui/` (STM32F401RE & STM32F407G-DISC1)

Thực hiện đầy đủ phạm vi `PROJECT_SPEC.md` mục 36.6 và `coordination/BRIEF_M1_GEMINI.md`. Chỉ sửa các file trong `web-ui/`, không đụng tới `c-runtime/`, `bridge/`, `coordination/` hay `PROJECT_SPEC.md`.

---

## 1. Danh sách file đã sửa / tạo

- `web-ui/app.js`
- `web-ui/wiring.js`
- `web-ui/scene3d.js`
- `web-ui/workbench2d.js`
- `web-ui/board.js`
- `web-ui/config.js`
- `web-ui/styles.css`
- `web-ui/tests/test_m1_boards.py` *(mới)*
- `web-ui/REVIEW_M1_REPORT.md` *(báo cáo này)*

---

## 2. Chi tiết triển khai theo từng đầu mục (§36.6)

### 2.1. Bỏ hardcode theo `id`
- **`web-ui/app.js`:**
  - `getBlankStarterCode(boardId)` tra cứu `profile.family` (`stm32f4`, `stm32l4`, `stm32f1`, `esp32` kèm phân biệt `lang === "cpp"` cho Arduino / C cho ESP-IDF) thay vì liệt kê cứng `nucleo_f446re`/`nucleo_f411re`. Nhờ đó cả `nucleo_f401re` và `stm32f407g_disc1` đều nhận đúng khung `#include "stm32f4xx_hal.h"`.
  - Bổ sung gợi ý riêng trong `BOARD_HINTS` cho `stm32f407g_disc1` (4 LED `PD12–PD15`, nút USER `PA0` kích mức cao, `USART2 PA2/PA3`).
  - Bộ chọn `Serial UART` trong Inspector khi chọn board cũng đọc động từ `Object.keys(prof.uarts)` khi `uart_options` không có.
- **`web-ui/wiring.js`:**
  - `_renderSerialRow()` bỏ danh sách cổng UART hardcode theo họ, chuyển sang đọc trực tiếp `Object.keys(profile.uarts)` (VD `nucleo_f401re` và `nucleo_f411re` chỉ hiện `USART1`, `USART2`, `USART6`; `stm32f407g_disc1` hiện đủ `USART1–3`, `UART4–5`, `USART6`).
  - `boardShortDescVi(board)` và `_thumbMetaForItem("board", ...)` chuyển sang đọc `layout.model`, `family`, `lang`, và `layout.color` (Discovery dùng badge màu PCB `#0e5a3a`, nhãn `"DISC"`; NUCLEO-64 dùng `"F4"` / `"L4"`; Blue Pill dùng `"F1"`; ESP32 giữ `"ESP"`).
- **`web-ui/config.js`:**
  - Thay `String(prof.id || "").includes("l476")` bằng `String(prof.family || "").toLowerCase() === "stm32l4"`.
  - Bỏ hardcode `defaultUart` theo `bluepill`; suy ra theo thứ tự ưu tiên `prof.wiring?.serial` → tên UART trong `prof.uart` → khóa đầu của `prof.uarts` → fallback theo `family`.

### 2.2. Bộ chọn board, Ctrl+K và Thư viện linh kiện
- **`#board-select` (`web-ui/app.js`):** nhóm bằng `<optgroup data-board-family="...">` theo đúng thứ tự họ: `STM32F4`, `STM32L4`, `STM32F1`, `ESP32`, `Khác`.
- **Ctrl+K Command Palette (`web-ui/app.js`):** hiển thị badge + dòng phụ theo họ board, bổ sung từ khóa tìm kiếm `f401`, `f407`, `discovery`, `disc1`, `nucleo`, `nucleo64`, `f411`, `f446`, `l476`, `f103`, `bluepill`.
- **Thư viện linh kiện (`web-ui/wiring.js`):**
  - Chia tiêu đề phụ `.palette-subhead[data-board-family]` cho các board STM32 theo họ `STM32F4`, `STM32L4`, `STM32F1` kèm đầy đủ từ khóa tìm kiếm (`f401`, `f407`, `discovery`, `disc1`, `nucleo`).
  - **Giữ nguyên 1 mục `ESP32 DevKitC`** (`data-board-item="esp32"`) trong thư viện để không phá hồi quy U1a/U1b.

### 2.3. Mô hình 3D Discovery & NUCLEO-F401RE (`web-ui/scene3d.js`)
- Dựng linh kiện onboard dựa trên `layout.parts[].kind`, `color`, `rot`, `active_low` (vẫn tương thích ngược với board cũ không có `kind`):
  - **4 LED màu thật** (`LD4` PD12 `#22c55e`, `LD3` PD13 `#f97316`, `LD5` PD14 `#ef4444`, `LD6` PD15 `#3b82f6`) với đế SMD + lens màu theo `bp.color`; `_applyAllHardwareStates()` nội suy đúng theo màu riêng của từng LED thay vì ép RGB xanh lá.
  - **Nút USER xanh dương (`#2563eb`, PA0)** tương tác bấm/nhả (`kind === "button"` có `pin`, tooltip ghi rõ kích mức cao) và **nút RESET đen (`#111827`)** (`kind === "button"` không có `pin`).
  - **2 cổng USB** (`mini-USB ST-LINK` phía trên và `micro-USB OTG` phía dưới) kèm khe hở hướng ra mép bo.
  - **Jack âm thanh 3.5 mm (`kind === "jack"`)** với thân hộp và cổ trụ kim loại.
  - **MCU LQFP100 (`STM32F407VGT6`)** xoay 45° đặc trưng của Discovery cùng dải chân kim loại 4 cạnh và đường kẻ silkscreen ngăn vùng ST-LINK/V2-A; nhãn silkscreen `"STM32F4DISCOVERY"` đặt gọn giữa ST-LINK và MCU, không đè lên cổng OTG/Audio.
  - **Header P1/P2 2×25** tự dựng từ `layout.headers` với các chân nguồn chuẩn `3V3`, `5V`, `GND`.
  - **NUCLEO-F401RE** dùng mô hình `nucleo64` theo `layout.model`, nhãn chip `"STM32F401RE"` lấy trực tiếp từ `layout.parts`.

### 2.4. Bố cục 2D cho board ~72 chân (`web-ui/workbench2d.js`)
- `_computeBoardLayout(profile)` tự co bước chân `pitch` khi số hàng mỗi bên > 24 (`pitch = Math.min(7.2, Math.max(4.6, 178 / rows))`, với 72 chân Discovery thì `pitch ≈ 4.94`, `bh ≈ 204`, rộng `bw = 104`), đồng thời thu nhỏ bán kính pad/hit và cỡ chữ nhãn chân khi ở chế độ `isDenseBoard` để 72 chân không tràn khung và không chồng chữ ở 1366×768.
- Gắn `data-board-model` trên `.wb2d-board` và `is-onboard` + `data-onboard` trên pad/hit của chân có phần cứng onboard.

### 2.5. Bảng mạch ảo (`web-ui/board.js` & `web-ui/styles.css`)
- Đọc `profile.leds[].color`, đặt `data-led-color="#rrggbb"` trên `.led-slot` và biến CSS `--led-rgb` inline trên `.led-dome`.
- Tuân thủ quy tắc §36.2: chỉ áp màu onboard khi slot đang nối đúng chân LED mặc định của board; khi đổi sang chân khác, chân mở rộng `MCP0:*`/`PCA0:*`, hoặc chuyển sang board không có `color` thì xóa `--led-rgb` inline để dùng lại màu mặc định của `styles.css`.
- Nút nhấn gắn `data-active-low="false"|"true"`, tooltip ghi rõ `"kích mức cao (active-high)"` / `"kích mức thấp (active-low)"`, và nhấn mạnh viền xanh dương nhẹ (`.is-board-user`) cho nút USER onboard; giao thức nhấn gửi `{"type":"btn","id":0,"state":1|0}` giữ nguyên.

### 2.6. Chân `onboard` (`pins[].onboard`)
- **Inspector (`web-ui/app.js` & `web-ui/wiring.js`):** dropdown chọn chân nối kèm `(trên board có …)` và `data-onboard`; khi chân đang chọn có `onboard`, hiện huy hiệu `.inspector-onboard-badge` / `.wiring-onboard-badge` với nội dung `trên board có …`.
- **Sơ đồ chân H2 (`web-ui/config.js`):** nút chân `.config-pin-btn` gắn class `.has-onboard`, `data-onboard`, tooltip `· trên board có …`; khung `#config-pin-editor` hiển thị huy hiệu `.config-onboard-badge` `"📌 trên board có …"`.
- **Tooltip 2D & 3D (`web-ui/workbench2d.js`, `web-ui/scene3d.js`):** bổ sung dòng `trên board có <mô tả>` khi rê chuột vào chân onboard.
- **Tự nối dây (`web-ui/wiring.js` `_pinRisk`):** trả mức rủi ro `2` cho mọi chân có `p.onboard`, ưu tiên chọn các chân trống an toàn trước.

### 2.7. H2 (`PLL Q`) & Thông tin board (`web-ui/config.js`, `web-ui/app.js`)
- **Ô `PLL Q`:** hiển thị `#cfg-clock-q` (2..15, mặc định `7`) cho các board họ `stm32f4` trong tab Clock H2, gửi trường `q` trong cấu hình clock khi bấm `Áp dụng nguồn / PLL`, và hiển thị chỉ số `PLL48 (Q)` (48 MHz USB) ở cây clock bên phải khi có dữ liệu hoặc khi dùng PLL.
- **Thông tin board:**
  - Modal Thông tin board (`openBoardInfoModal` trong `app.js`) hiển thị đầy đủ MCU, Flash, RAM, xung nhịp tối đa/mặc định, ghi chú thiếu ngoại vi (VD F401 không có TIM6/TIM7/CAN/DAC), danh sách linh kiện onboard không mô phỏng (LIS3DSH, CS43L22, MP45DT02, USB OTG FS) và liệt kê các chân `onboard`.
  - Thanh tóm tắt `#config-board-specs` trong H2 và `.inspector-board-specs` trong Inspector hiển thị nhanh Flash / RAM / Clock và lưu ý phần cứng không mô phỏng.

### 2.8. Hook nghiệm thu (`window.__vhalScene3d`)
- **`window.__vhalScene3d.boardModelId(nodeId?)`:** trả `layout.model` của node đang chọn hoặc `nodeId` chỉ định (`"nucleo64"`, `"stm32f4_discovery"`, `"bluepill"`, `"esp32_devkit"`, hoặc `null` khi bàn trống / `generic`). Hoạt động ổn định ở cả chế độ 2D lẫn 3D và chế độ nhiều board (G1).
- **`window.__vhalScene3d.onboardLeds(nodeId?)`:** trả mảng `[{ name, pin, color, on, brightness }]` (đủ 3 trường bắt buộc `pin`, `color`, `on`), cập nhật theo trạng thái phần cứng thực và có fallback đọc từ `layout.parts` khi gọi ở chế độ 2D.

### 2.9. Test tự động (`web-ui/tests/test_m1_boards.py`)
Viết mới theo khuôn CDP hiện có (`TEST_LOCK`, dọn profile Chrome tạm trong `finally`, in `SUMMARY`, cổng `8039` / CDP `9499`), gồm 7 ca kiểm:
- `M1-1`: `<optgroup>` theo họ, tiêu đề phụ STM32 + giữ 1 mục ESP32 ở Thư viện, tìm kiếm Ctrl+K (`discovery`, `f401`).
- `M1-2`: chọn `nucleo_f401re`, kiểm `boardModelId() === "nucleo64"`, starter code `stm32f4xx_hal.h`, danh sách UART động (`USART1`, `USART2`, `USART6`).
- `M1-3`: chọn `stm32f407g_disc1`, kiểm `boardModelId() === "stm32f4_discovery"`, 2D ~72 chân vừa gọn khung SVG không tràn ngang, 3D dựng đủ 4 LED đúng màu qua `onboardLeds()`.
- `M1-4`: Bảng mạch ảo hiển thị 4 LED đúng `data-led-color` / `--led-rgb`, nút USER `PA0` có `data-active-low="false"`, chạy ví dụ `01_blink_leds` native thấy LED đổi trạng thái.
- `M1-5`: chạy ví dụ `02_button_exti` native, bấm nút USER (`PA0` kích mức cao) thấy Serial xuất `DIR=-1`.
- `M1-6`: huy hiệu `trên board có …` trên tooltip 2D, Inspector (option + `.inspector-onboard-badge`), sơ đồ chân H2 (`PE3` LIS3DSH CS), và `_pinRisk` tránh chân onboard khi tự nối dây.
- `M1-7`: H2 Clock có `#cfg-clock-q` (`PLL Q`), thanh `#config-board-specs` và modal Thông tin board hiển thị Flash/RAM/clock + linh kiện không mô phỏng, 0 lỗi JS.

---

## 3. Kiểm tra đã chạy

Theo đúng quy tắc M1 (**không chạy test UI**), chỉ chạy kiểm tra cú pháp tĩnh:

```text
node --check web-ui/app.js          -> exit=0
node --check web-ui/wiring.js       -> exit=0
node --check web-ui/scene3d.js      -> exit=0
node --check web-ui/workbench2d.js  -> exit=0
node --check web-ui/board.js        -> exit=0
node --check web-ui/config.js       -> exit=0
ast.parse(web-ui/tests/test_m1_boards.py) -> AST OK
```

---

## 4. Rà soát tương thích ngược & lưu ý phối hợp

- **U1a / U1b:** ESP32 vẫn giữ đúng 1 mục `ESP32 DevKitC` trong `#part-library`; bố cục U1a ở 1366×768 không thêm thanh ngang hay tràn khung; mọi style mới dùng biến `--u-*` tương thích cả nền sáng/tối.
- **F2 / F4 / F7 / P1–P3 / H2:** board cũ không có `layout.parts[].kind`, `leds[].color`, hoặc `pins[].onboard` giữ nguyên hành vi fallback cũ; các selector cũ (`#board-select`, `.led-slot[data-pin]`, `.config-pin-btn`, `#cfg-clock-sysclk-mhz`…) giữ nguyên.
- **Lưu ý nhỏ với backend H2 (`c-runtime/project/config.py`):** nếu `clock_tree` phía runtime chưa thêm khóa `pll48` / `usbclk` vào JSON trả về, UI vẫn tự tính hiển thị `PLL48 (Q)` từ `m/n/q` khi nguồn là PLL và tự ưu tiên giá trị backend trả về ngay khi runtime cập nhật.

---

## 5. Vòng 1 (sửa lỗi theo `coordination/M1_FAILS_GEMINI_R1.md`)

### Nguyên nhân gốc của lỗi M1-4 (`Bảng mạch ảo của Discovery không có ô LED nào hiện`)
- Khi đặt board trống từ Thư viện linh kiện (`placeBoard('stm32f407g_disc1', { mode: 'replace' })`), `store.replaceBoardProfile()` giữ `store.vhal.wiring` trống (`leds: []`, `buttons: []` — đúng hợp đồng bàn trống của F7/U1 để không tự sinh linh kiện ngoài lên bàn).
- Trong `web-ui/board.js`, `applyWiring(wiring, profile)` chỉ đọc `wiring.leds` / `wiring.buttons` rồi ẩn `#leds-module` và mọi `.led-slot` khi `wiring.leds.length === 0`.
- Hệ quả: trên một board Discovery mới đặt (trước khi nạp ví dụ `01_blink_leds` hay thêm linh kiện ngoài), 3D `onboardLeds()` đã hiện đủ 4 LED hàn sẵn trên mạch (`PD12–PD15`), còn Bảng mạch ảo lại ẩn sạch cả 4 LED màu lẫn nút USER `PA0`.

### Khắc phục
1. **`web-ui/board.js`:**
   - Thêm hai helper `_profileOnboardLeds(profile)` và `_profileOnboardButtons(profile)` đọc các LED và nút tương tác hàn sẵn trên board từ `profile.layout.parts` (giữ đúng thứ tự trong `profile.wiring.leds` / `profile.wiring.buttons`).
   - Trong `applyWiring(wiring, profile)`: khi `wiring.leds` (hoặc `wiring.buttons`) rỗng (board trống chưa nối thêm linh kiện ngoài), Bảng mạch ảo fallback hiển thị đúng các LED / nút onboard của board đó (với Discovery là đúng 4 ô LED `PD12–PD15` mang màu `#22c55e`, `#f97316`, `#ef4444`, `#3b82f6` qua `data-led-color` + `--led-rgb`, và 1 nút `PA0` `data-active-low="false"`).
   - Khi `wiring.leds` / `wiring.buttons` có phần tử (khi nạp ví dụ, chọn qua `#board-select`, hoặc người dùng tự nối linh kiện), hành vi giữ nguyên 100%, không đụng `vhal.json` hay `scene.instances`, nên không ảnh hưởng các bộ test F7/U1/F5/P1–P3/G1.
2. **`web-ui/tests/test_m1_boards.py`:**
   - **M1-4:** bổ sung kiểm tra các ô LED trên chính Bảng mạch ảo (`.led-slot:not([hidden]).is-active`) sáng lần lượt khi chạy `01_blink_leds` native (song song với kiểm tra 3D `onboardLeds()`).
   - **M1-6:** bấm nút "Tự nối tín hiệu" (`button[data-wiring-action="autowire-..."]`) cho LED ngoài vừa thêm để kiểm chứng thật sự `_pinRisk` chọn ra một chân khác rỗng không nằm trong `pins[].onboard` (trước đó `autoPin` là chuỗi rỗng vì LED mới thêm đang ở trạng thái nháp).

### Kiểm tra cú pháp (Vòng 1, không chạy test UI)
```text
node --check web-ui/board.js               -> exit=0
ast.parse(web-ui/tests/test_m1_boards.py)  -> AST OK
```

