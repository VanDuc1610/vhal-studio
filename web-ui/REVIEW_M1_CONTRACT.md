# Góp ý hợp đồng Giai đoạn M1 — STM32F401 & STM32F407 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 36 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `board.js`, `wiring.js`, `scene3d.js`, `workbench2d.js`, `config.js`, `styles.css`, `projectStore.js`). Không sửa mã nguồn; tập trung vào các vị trí UI đang hardcode board/layout, nhu cầu dữ liệu `layout` cho mô hình 3D Discovery, bảng mạch ảo 4 LED màu, các điểm mơ hồ cần chốt và hook nghiệm thu.

---

## 1. Các vị trí `web-ui/` đang hardcode board / layout / ngoại vi

### 1.1. `web-ui/app.js`
- **`getBlankStarterCode(boardId)` (L2416–2433):** đang hardcode `boardId === "nucleo_f446re" || boardId === "nucleo_f411re"` cho STM32F4. Nếu đặt `nucleo_f401re` hoặc `stm32f407g_disc1`, UI sẽ rơi xuống nhánh mặc định `#include "vhal.h"` thay vì `#include "stm32f4xx_hal.h"`. Cần chuyển sang tra theo `profile.family` (`stm32f4` / `stm32l4` / `stm32f1` / `esp32`).
- **Bộ chọn `#board-select` (L5610–5616):** đang render phẳng `<option>`, chưa nhóm `<optgroup>` theo họ (`STM32F4`, `STM32L4`, `STM32F1`, `ESP32`, `Khác`) như §36.6 yêu cầu.
- **Ctrl+K Command Palette (L10657–10666):** `searchText` chỉ nối `"stm32 hal"`, thiếu từ khóa tìm nhanh (`f401`, `f407`, `discovery`, `disc1`, `nucleo`) và dòng `sub` chưa ghi rõ nhóm họ.
- **`BOARD_HINTS` (L639–645):** chỉ có 1 chuỗi chung cho `stm32f4`. Discovery có 4 LED `PD12–PD15` và nút `PA0` kích mức cao (khác Nucleo `PA5`/`PC13`), nên có gợi ý riêng cho `stm32f407g_disc1` (hoặc đọc trường `hint` từ `boards.json`).
- **`openBoardInfoModal` (L7823–7839):** chưa hiển thị bộ nhớ Flash/RAM, xung nhịp tối đa và ghi chú các linh kiện onboard không mô phỏng (LIS3DSH, CS43L22, MP45DT02, USB OTG) của Discovery.

### 1.2. `web-ui/wiring.js`
- **`_renderSerialRow()` (L1176–1195) — lỗi hardcode nghiêm trọng:** hiện hardcode danh sách cổng UART theo `family` (`stm32f4` luôn liệt kê `USART1, USART2, USART3, UART4, UART5, USART6`), **không đọc `Object.keys(profile.uarts)`**. Hậu quả: `nucleo_f401re` (và cả `nucleo_f411re`) vẫn hiện `USART3`, `UART4`, `UART5` dù chip không có. Khi vào M1 sẽ đổi sang đọc động từ `profile.uarts`.
- **`boardShortDescVi(board)` (L30–41) & `_thumbMetaForItem("board", id)` (L257–262):** đang hardcode theo `id`. `stm32f407g_disc1` không bắt đầu bằng `nucleo` nên bị rơi về badge xám `"MCU"`. Cần hỗ trợ nhóm Discovery (badge riêng, VD `"F407"` / màu PCB từ `layout.color`) và mô tả ngắn cho F401/F407.
- **`_renderPartLibrary()` (L412–459):** đang gộp mọi board STM32 dưới một tiêu đề phụ `"STM32"` và `matchesQuery` chỉ có `"nucleo"` (thiếu `"discovery"`, `"disc1"`, `b.family`). Với 6 board STM32, cần chia nhóm phụ theo họ (`STM32F4`, `STM32L4`, `STM32F1`) — đồng thời giữ nguyên cách gộp 1 mục `ESP32 DevKitC` cho `esp32_arduino`/`esp32_idf` để không vỡ hồi quy U1b.
- **`_pinRisk(p)` (L145–152):** mới tránh chân `power.strap` và regex `LD\d|LED|USER|SDA|SCL` trên `p.label`; cần nâng mức rủi ro cho các chân bị phần cứng onboard chiếm dụng (LIS3DSH / CS43L22 / USB OTG) để tính năng tự nối dây không cắm đè lên chúng.

### 1.3. `web-ui/scene3d.js`
- **Nhận diện linh kiện onboard theo tên cứng (L2173–2184, L2257):**
  - `isLedPart` chỉ nhận `LD2`, `LED`, `LED_*`, `PC13*` → **4 LED `LD3`, `LD4`, `LD5`, `LD6` của Discovery sẽ rơi vào nhánh `else` và bị vẽ thành IC đen!**
  - `isBtnPart` chỉ nhận `B1` và `BOOT` → nếu `name` là `"USER"` sẽ không tạo được nút nhấn tương tác 3D.
  - `nameUpper === "USB"` chỉ khớp đúng chuỗi `"USB"` → Discovery có **2 cổng USB** (mini-USB ST-LINK và micro-USB OTG); nếu đặt tên phân biệt (`USB_STLINK`, `USB_OTG`) sẽ bị vẽ thành IC đen.
- **Màu LED onboard 3D hardcode xanh lá (L2186–2191 & L6409–6410):**
  - `MeshStandardMaterial` lúc tạo ép `color: 0x166534, emissive: 0x22c55e`.
  - `_applyAllHardwareStates()` ép `bp.mat.color.setRGB(0.1 + b * 0.2, 0.38 + b * 0.62, 0.16 + b * 0.2)`.
  - Phải đổi sang đọc màu từ `bp.color` (fallback xanh lá `#22c55e` cho board cũ).
- **Màu mũ nút onboard 3D (L2213):** chỉ tô xanh dương (`0x2563eb`) nếu `nameUpper === "B1"`, chưa đọc `bp.color`.
- **Tên chân nguồn nối được `CONNECTABLE_POWER_RAILS` (L57):** chỉ nhận `["3V3", "5V", "GND", "VIN"]`. Nếu header P1/P2 của Discovery ghi `"3V"` (theo silkscreen board thật) thay vì `"3V3"`, chân đó sẽ bị coi là `reserved` và không nối dây nguồn được.
- **Tooltip chân 3D (L4180–4186):** gọi `.toUpperCase()` lên mọi phần tử của `pinInfo.caps` (xem §4.2 bên dưới).
- **Chưa có hook `__vhalScene3d.boardModelId()`** (hiện chỉ có `boardModelKey = "board_" + profile.id` nội bộ cho loader `.glb`).

### 1.4. `web-ui/board.js` & `web-ui/styles.css`
- **`styles.css` (L932–939):** hardcode màu 8 LED theo chỉ số slot `data-pin="0..7"` (`0=đỏ, 1=vàng, 2=xanh lá, 3=xanh lơ, 4..7=xanh ngọc`) → **lệch hoàn toàn** với 4 LED thật của Discovery (`PD12 xanh lá, PD13 cam, PD14 đỏ, PD15 xanh dương`).
- **`board.js` (`applyProfile` L1354–1362, `applyWiring` L3943–3973):** chưa đọc trường màu của `profile.leds[i]`, chưa đặt `--led-rgb` / `data-led-color` cho từng slot LED; nút nhấn (`L1364–1370`, `L3976–3990`) chưa có chỉ báo rõ kích mức cao (`active-high`) hay `data-active-low`.

### 1.5. `web-ui/workbench2d.js`
- **`_computeBoardLayout(profile)` (L866–890):** chia đều toàn bộ `profile.pins` thành 2 cột với `pitch = 7.2`, `bw = 96`. Với F407 (~80 chân cổng A–E), `bh` sẽ phình lên **~314 px** (gần gấp đôi Nucleo 177 px), dễ tràn khung khi chưa fit-view ở 1366×768. Nên co `pitch` động khi `pins.length > 50` (VD `5.4`) và dùng `layout.color` cho viền/nền board 2D.
- **`_formatBoardPinTooltip` (L256–265):** chỉ đọc 3 token `pwm`, `adc`, `input_only` trong `caps`, nên sẽ bỏ sót nếu ghi chú onboard được nhét vào `caps`.

### 1.6. `web-ui/config.js` (H2)
- **L1253:** `const isL4 = String(prof.id || "").includes("l476")` — hardcode theo `id`, nên đổi sang `prof.family === "stm32l4"`.
- **L1511:** `defaultUart` đang hardcode `bluepill ? "USART1" : "USART2"` (tuy khớp F401/F407 nhưng nên suy ra từ `prof.wiring?.serial` hoặc `prof.uarts`).
- **L1379–1416:** form PLL hiện có `M, N, P, AHB, APB1, APB2`, chưa có ô `PLL Q` (F407 168 MHz dùng `Q=7`).
- **L920–990 (`_renderPinsView`):** hỗ trợ tốt header `cols: 2`, nhưng chưa hiển thị nhãn/huy hiệu `"trên board có …"` trên nút chân và khung `_renderPinEditor`.

---

## 2. Dữ liệu `layout` trong `boards.json` cần cho mô hình 3D Discovery (và dùng lại NUCLEO-64)

`bridge/server.py` đang trả nguyên object board từ `boards.json` qua `/api/boards`, nên bổ sung trường trong `boards.json` sẽ đi thẳng tới UI không cần đổi API.

Quy ước tọa độ hiện có của `scene3d.js`: đơn vị **mm**, mặt trên PCB tại `y = T` (`1.6 mm`), gốc `[0, 0]` của `layout` là góc trên-trái PCB; `headers[].origin` là tọa độ `[x, y]` của chân đầu tiên `(r=0, c=0)`, mảng `pins[]` duyệt theo **row-major** (`r * cols + c`).

### 2.1. Trường `layout.model` (chuẩn hóa mô hình 3D & hook `boardModelId()`)
Đề xuất thêm `layout.model` cho mọi board có layout 3D trong `boards.json`:
- `"nucleo64"`: dùng chung cho `nucleo_f446re`, `nucleo_f411re`, `nucleo_l476rg`, **`nucleo_f401re`** (nhãn chip lấy từ `layout.parts` mục `MCU.label`, VD `"STM32F401RE"`).
- `"stm32f4_discovery"`: mô hình mới cho **`stm32f407g_disc1`**.
- `"bluepill"`: `bluepill_f103`.
- `"esp32_devkit"`: `esp32_arduino`, `esp32_idf`.

UI ưu tiên đọc `profile.layout.model`; board cũ thiếu trường này có thể suy fallback, nhưng chốt trực tiếp trong `boards.json` sẽ làm nguồn sự thật duy nhất và tránh lệch test.

### 2.2. Hình học `layout` cho `stm32f407g_disc1`
1. **Kích thước & hướng PCB:**
   - Đề xuất đặt **dọc** **`size: [66.0, 97.0]`** (rộng 66 mm × dài 97 mm, `thickness: 1.6`), nhất quán với Nucleo `[70.0, 82.5]` và ESP32 `[27.94, 54.4]`:
     - Cạnh trên (`y ≈ 0`): vùng **ST-LINK/V2** và cổng **mini-USB**;
     - Hai mép trái/phải: hai header **P1** và **P2** (`rows: 25, cols: 2, pitch: 2.54`, tổng dài `60.96 mm`), bắt đầu từ khoảng `y ≈ 26 mm` tới `y ≈ 87 mm`;
     - Giữa bo: chip **STM32F407VGT6** (LQFP100 `14×14 mm`, có thể thêm `rot: 45` để xoay chéo 45° đặc trưng của Discovery), bao quanh bởi **4 LED LD3/LD4/LD5/LD6** theo 4 hướng Bắc/Tây/Đông/Nam, phía trên/dưới có nút **USER** xanh dương và **RESET** đen;
     - Cạnh dưới (`y ≈ 95 mm`): cổng **micro-USB OTG** (và tùy chọn jack âm thanh 3.5 mm trang trí nếu có trong `layout.parts`).
   - **Màu PCB `layout.color`:** chốt mã hex rõ ràng (xem §4.1).
2. **Header `P1` và `P2` (2×25 = 50 chân/header):**
   - Mỗi header có `name: "P1" | "P2"`, `origin: [x, y]`, `rows: 25`, `cols: 2`, `pitch: 2.54`, `pins: [50 tên chân theo row-major]`.
   - Tên chân nguồn trên P1/P2 **chuẩn hóa thành `"3V3"`, `"5V"`, `"GND"`** (không viết `"3V"` hay `"3.0V"`), các chân không nối được ghi `"VDD"`, `"NRST"`, `"BOOT0"`, `"PH0"`, `"PH1"`, `"NC"`.
3. **Mở rộng schema `layout.parts[]` (tương thích ngược với board cũ):**
   Thêm trường tùy chọn `kind`, `color`, `variant`, `rot`, `active_low` để `scene3d.js` không phải đoán theo `name`:
   ```json
   "parts": [
     {"name": "ST-LINK", "kind": "stlink", "pos": [33.0, 12.0], "size": [34.0, 14.0], "label": "ST-LINK/V2"},
     {"name": "USB_STLINK", "kind": "usb", "variant": "mini", "pos": [33.0, 2.5], "size": [9.0, 7.5], "label": "Mini-USB"},
     {"name": "USB_OTG", "kind": "usb", "variant": "micro", "pos": [33.0, 94.5], "size": [8.0, 5.5], "label": "Micro-USB OTG"},
     {"name": "MCU", "kind": "mcu", "pos": [33.0, 56.0], "size": [14.0, 14.0], "rot": 45, "label": "STM32F407VGT6"},
     {"name": "LD4", "kind": "led", "pos": [21.0, 56.0], "size": [2.0, 1.2], "pin": "PD12", "color": "#22c55e", "label": "LD4"},
     {"name": "LD3", "kind": "led", "pos": [33.0, 44.0], "size": [2.0, 1.2], "pin": "PD13", "color": "#f97316", "label": "LD3"},
     {"name": "LD5", "kind": "led", "pos": [45.0, 56.0], "size": [2.0, 1.2], "pin": "PD14", "color": "#ef4444", "label": "LD5"},
     {"name": "LD6", "kind": "led", "pos": [33.0, 68.0], "size": [2.0, 1.2], "pin": "PD15", "color": "#3b82f6", "label": "LD6"},
     {"name": "B1", "kind": "button", "pos": [24.0, 79.0], "size": [6.0, 6.0], "pin": "PA0", "color": "#2563eb", "active_low": false, "label": "USER"},
     {"name": "B2", "kind": "reset", "pos": [42.0, 79.0], "size": [6.0, 6.0], "color": "#1e293b", "label": "RESET"}
   ]
   ```
   *(Tọa độ `pos` trên chỉ là minh họa bố cục; Claude chốt tọa độ chính xác theo bản vẽ cơ khí UM1472 của ST khi điền `boards.json`.)*

---

## 3. Bảng mạch ảo (`board.js`) — 4 LED màu thật & nút USER kích mức cao

### 3.1. Trường `color` trong `boards.json → leds[]`
Đề xuất bổ sung trường tùy chọn `color` (mã hex `#rrggbb`) trên từng phần tử `profile.leds[]`:
```json
"leds": [
  {"label": "PD12 · LD4 Xanh lá", "color": "#22c55e"},
  {"label": "PD13 · LD3 Cam",     "color": "#f97316"},
  {"label": "PD14 · LD5 Đỏ",      "color": "#ef4444"},
  {"label": "PD15 · LD6 Xanh dương", "color": "#3b82f6"}
]
```
- **Quy tắc áp màu theo chân (giống quy tắc `active_low` đã chốt ở P2c):**
  - `board.js` lập bảng ánh xạ từ `profile.wiring.leds[k]` → `profile.leds[k].color`.
  - Khi slot LED `i` đang nối đúng chân LED onboard đó (VD `PD12`), `.led-dome` gán `--led-rgb` theo hex đó (`34, 197, 94` / `249, 115, 22` / `239, 68, 68` / `59, 130, 246`) và `.led-slot` gắn `data-led-color="#22c55e"`.
  - Khi người dùng gắn thêm LED ngoài (slot 4..7) hoặc chuyển dây sang chân khác / chân mở rộng `MCP0:*`/`PCA0:*`, slot đó bỏ `--led-rgb` inline và dùng lại bảng màu mặc định của `styles.css`.
  - Các board cũ không có `color` (hoặc có `LD2` xanh lá nếu muốn gắn `#22c55e` sau) hoạt động nguyên như cũ, không vỡ hồi quy.

### 3.2. Độ dài `wiring.leds` và `wiring.buttons` mặc định của Discovery
- §36.2 ghi *"`wiring` mặc định: `leds` PD12–PD15 + 4 chân trống"*.
- **Đề xuất chốt:** `wiring.leds` là mảng **đúng 4 phần tử** `["PD12", "PD13", "PD14", "PD15"]` (tương tự `bluepill_f103` chỉ có `["PC13"]`), **không** đệm `null` hay `""` cho 4 slot còn lại.
  - Khi mới đặt board Discovery, Bảng mạch ảo hiển thị gọn đúng 4 LED màu thật; khi người dùng thêm LED ngoài trên bàn, các slot 4..7 tự mở dần tới tối đa 8.
  - Tránh tạo 4 phần tử rỗng gây lỗi đồng bộ instance `led` trong `projectStore.js`.
- Tương tự, `wiring.buttons` là mảng **1 phần tử** `[{"pin": "PA0", "active_low": false}]`, `buttons` là `[{"label": "PA0 · B1 USER", "default_active_low": false}]`.

### 3.3. Nút USER (`PA0`) kích mức cao
- Trên Bảng mạch ảo (`board.js`): gắn `data-active-low="false"` (hoặc `"true"`) lên `.tactile-btn`, hiển thị nhãn/tooltip rõ `"kích mức cao (active-high)"` khi `active_low === false` (và mũ nút có điểm nhấn xanh dương cho nút `USER` onboard).
- Giao thức gửi tin `/ws` giữ nguyên `{"type":"btn","id":0,"state":1|0}` theo mục 5 & 9.1 (shim/Renode tự xuất mức HIGH khi `state=1`).

---

## 4. Các điểm mơ hồ cần chốt trước khi mở M1

1. **Hướng & màu PCB của STM32F4DISCOVERY (`layout.size`, `layout.color`):**
   - §36.6 ghi *"bo xanh 97×66 mm"*: cần chốt hướng **dọc `[66.0, 97.0]`** (ST-LINK trên, OTG dưới, P1/P2 dọc hai mép — đồng nhất với Nucleo/ESP32) hay **ngang `[97.0, 66.0]`**?
   - "Bo xanh" là **xanh lá** (màu PCB thật của STM32F407G-DISC1, VD `#0f6b47`) hay **xanh dương**? Cần chốt mã hex trong `layout.color`.
2. **Nơi lưu ghi chú phần cứng onboard (`caps` vs trường riêng `onboard`):**
   - §36.1 ghi *"`caps` ghi rõ 'trên board có …'"*. Nhưng hiện tại `scene3d.js` gọi `.toUpperCase()` lên từng phần tử `caps`, còn `wiring.js` / `workbench2d.js` coi `caps` là tập token kỹ thuật (`gpio`, `pwm`, `adc`, `input_only`).
   - **Đề xuất chốt:** Giữ `caps` thuần token kỹ thuật (`gpio`, `pwm`, `adc`, `dac`, `input_only`) và thêm trường riêng **`onboard`** (chuỗi mô tả ngắn, VD `"LIS3DSH (SPI1 CS)"`, `"CS43L22 (I2C1 @0x4A)"`, `"USB OTG FS"`, `"MP45DT02 (mic)"`) trên từng phần tử `pins[]`.
   - UI sẽ hiển thị thống nhất nhãn **`"trên board có <onboard>"`** tại Inspector (dropdown chọn chân), sơ đồ chân H2 (`config.js`), tooltip 2D/3D, đồng thời hạ ưu tiên các chân này trong `_pinRisk()` khi tự nối dây.
3. **Danh sách chân ADC mặc định của Discovery & `wiring.leds`:**
   - Chốt chính thức `wiring.leds = ["PD12", "PD13", "PD14", "PD15"]` (4 phần tử, không đệm `null`/`""`) và `wiring.buttons = [{"pin": "PA0", "active_low": false}]`.
   - Chốt cặp chân ADC mặc định của Discovery (ghi chú §36.2 đã nêu tránh `PA2` vì trùng `USART2 TX` → xác nhận dùng `["PC1", "PC2"]` hay `["PA1", "PC1"]`?).
   - Chốt tên chân nguồn trên header P1/P2 là `"3V3"`, `"5V"`, `"GND"` (không dùng `"3V"`).
4. **Giá trị trả về chuẩn của `__vhalScene3d.boardModelId()`:**
   - Chốt bảng mã `layout.model` trả về từ hook:
     - `nucleo_f446re`, `nucleo_f411re`, `nucleo_l476rg`, `nucleo_f401re` → `"nucleo64"`
     - `stm32f407g_disc1` → `"stm32f4_discovery"`
     - `bluepill_f103` → `"bluepill"`
     - `esp32_arduino`, `esp32_idf` → `"esp32_devkit"`
     - `generic` hoặc bàn trống → `null`.
   - Xác nhận `boardModelId(nodeId?)` hoạt động ở cả chế độ 2D lẫn 3D (đọc từ `profile.layout.model` của node đang hoạt động) và hỗ trợ nhiều board (G1).
5. **Phân nhóm họ board trên UI & tương thích test U1b:**
   - Trong `#board-select` và Ctrl+K: nhóm theo họ `STM32F4`, `STM32L4`, `STM32F1`, `ESP32`, `Khác`.
   - Trên Palette trái (`wiring.js`): giữ nguyên gộp `esp32_arduino`/`esp32_idf` thành 1 mục `ESP32 DevKitC` (để không vỡ test U1b), còn khối STM32 chia tiêu đề phụ theo họ `STM32F4` / `STM32L4` / `STM32F1`? Cần xác nhận để đồng bộ selector với test U1b và `test_m1_boards.py`.
6. **H2 Clock (`PLL Q`) cho STM32F407:**
   - Xác nhận khi UI gửi cấu hình PLL thủ công từ tab Cấu hình H2 (`{source, pll_src, m, n, p, ahb, apb1, apb2}`), backend `clock_tree` có tự tính/mặc định `q` hay UI cần bổ sung ô nhập `PLL Q` (VD `Q=7` cho 168 MHz / 48 MHz USB)?
7. **Rà soát `bluepill_f103` phía UI:**
   - Xác nhận phần F103 không hỗ trợ (không có FPU…) chỉ ghi vào `features`/thông tin board (`openBoardInfoModal`), không cần thêm trạng thái UI riêng ngoài cơ chế làm mờ linh kiện theo `emulator.features` đã có.

---

## 5. Đề xuất Hook nghiệm thu & Selector DOM cho M1

Để `web-ui/tests/test_m1_boards.py` và `coordination/m1_accept_final.py` không bị lệch tên/kiểu dữ liệu:

1. **`window.__vhalStudio.getActiveBoardId()`** *(đã có)*:
   - Trả ID board đang đặt trên bàn (`"nucleo_f401re"`, `"stm32f407g_disc1"`, …) hoặc `""` khi bàn trống.
2. **`window.__vhalScene3d.boardModelId(nodeId?)`** *(mới, §36.6)*:
   - Trả chuỗi định danh mô hình 3D (`"nucleo64"`, `"stm32f4_discovery"`, `"bluepill"`, `"esp32_devkit"`), hoặc `null` khi bàn trống / board không có `layout` 3D (`generic`).
   - Hỗ trợ tham số tùy chọn `nodeId` (mặc định node đang chọn / node chính).
3. **`window.__vhalScene3d.onboardLeds(nodeId?)`** *(đề xuất bổ sung)*:
   - Trả mảng `[{ name, pin, color, brightness }]` của các LED onboard đã dựng trong 3D (VD trên Discovery trả đúng 4 mục `LD4/PD12/#22c55e`, `LD3/PD13/#f97316`, `LD5/PD14/#ef4444`, `LD6/PD15/#3b82f6`; `brightness` trong `0..1`). Rất tiện để nghiệm thu ví dụ `01_blink_leds` và `03_adc_pwm` trên cả 3D lẫn Bảng mạch ảo.
4. **Selector DOM chuẩn cho CDP:**
   - Bộ chọn board & Palette:
     - `#board-select optgroup[data-board-family="stm32f4"]`
     - `#board-select option[value="nucleo_f401re"]`, `#board-select option[value="stm32f407g_disc1"]`
     - `.palette-item[data-board-id="nucleo_f401re"]`, `.palette-item[data-board-id="stm32f407g_disc1"]`
   - Bảng mạch ảo (Discovery):
     - 4 LED màu thật: `.led-slot[data-pin="0"][data-led-color="#22c55e"]`, `data-pin="1"` `"#f97316"`, `data-pin="2"` `"#ef4444"`, `data-pin="3"` `"#3b82f6"` (và CSS `--led-rgb` trên `.led-dome`).
     - Nút USER kích mức cao: `.tactile-btn[data-btn-id="0"][data-active-low="false"]`.
   - Sơ đồ chân H2 & Inspector:
     - `.config-pin-btn[data-config-pin="PD12"]`, `.config-pin-btn[data-config-pin="PE3"][data-onboard]`
     - Chuỗi `"trên board có …"` hiển thị trong `#config-pin-editor`, tooltip 2D/3D và option chọn chân của Inspector.
   - Tương tác 3D: `screenPos({ board: "PD12" })`, `screenPos({ board: "PE3" })` (đã hỗ trợ tự động theo `layout.headers`).

---

## 6. Tóm tắt danh sách điểm cần chốt trước khi mở M1

1. **`layout.model` & `boardModelId()`:** Chốt mã mô hình (`"nucleo64"`, `"stm32f4_discovery"`, `"bluepill"`, `"esp32_devkit"`, `null`) đưa vào `boards.json` để dùng chung giữa runtime, UI và test.
2. **Hình học & màu Discovery:** Chốt `size: [66.0, 97.0]` (dọc) hay `[97.0, 66.0]` (ngang), mã hex `layout.color` (xanh lá hay xanh dương), và chuẩn hóa tên chân nguồn trên P1/P2 là `"3V3"`, `"5V"`, `"GND"`.
3. **Schema `layout.parts[]` & `leds[].color`:** Chốt thêm trường tùy chọn `kind`, `variant`, `color`, `rot`, `active_low` trong `layout.parts[]` và `color` (`#rrggbb`) trong `leds[]` để 3D và Bảng mạch ảo hiển thị đúng 4 LED màu, 2 cổng USB và nút USER xanh dương mà không phải đoán theo tên.
4. **`wiring` mặc định của Discovery:** Chốt `wiring.leds` đúng 4 phần tử `["PD12", "PD13", "PD14", "PD15"]` (không đệm rỗng), `wiring.buttons` 1 phần tử `[{"pin": "PA0", "active_low": false}]`, và cặp chân ADC mặc định tránh `PA2`.
5. **Ghi chú chân có phần cứng onboard:** Chốt tách trường `pins[].onboard` riêng khỏi `pins[].caps` (giữ `caps` chỉ gồm token kỹ thuật) để UI hiển thị sạch `"trên board có …"` ở mọi nơi và tránh khi tự nối dây.
6. **Phân nhóm board & H2 PLL Q:** Xác nhận cách nhóm họ STM32F4/L4/F1 trên `#board-select` / Palette (giữ gộp ESP32 trên Palette cho U1b) và xem có cần ô nhập `PLL Q` trên form Clock H2 hay không.
