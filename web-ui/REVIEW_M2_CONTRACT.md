# Góp ý hợp đồng Giai đoạn M2 — ESP32-S3 & ESP32-C3 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 37 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `wiring.js`, `scene3d.js`, `board.js`, `config.js`, `projectStore.js`, `visualparts.js`, `workbench2d.js`). Không sửa mã nguồn, không chạy test; tập trung vào các vị trí UI đang hardcode `esp32`, dữ liệu `layout` cho mô hình 3D của 2 board mới, thiết kế LED RGB WS2812 trên board (`onboardLeds` + `ws2812`), các điểm mơ hồ cần chốt và hook nghiệm thu.

---

## 1. Các vị trí `web-ui/` đang hardcode `esp32`

### 1.1. `web-ui/app.js`
- **`switchEsp32Language(nextBoardId, nodeId)` (L8173–8218) — lỗi hardcode nghiêm trọng:**
  - Chặn cứng `if (nextBoardId !== "esp32_arduino" && nextBoardId !== "esp32_idf") return;` (L8174).
  - Kiểm tra starter trống bằng `nextBoardId === "esp32_idf" ? "esp32_arduino" : "esp32_idf"` (L8191) và in toast/log cố định `"ESP32"` (L8214, L8217).
  - Hậu quả: trên `esp32s3_*` và `esp32c3_*`, thao tác chuyển Arduino ↔ ESP-IDF sẽ bị chặn hoặc nhảy nhầm về `esp32_arduino`/`esp32_idf` cũ. Cần tìm cặp board cùng chip/model (`*_arduino` ↔ `*_idf`) một cách tổng quát.
- **Bộ chọn ngôn ngữ trong Inspector `#inspector-esp32-lang` (L8970–8986) — lỗi hardcode nghiêm trọng:**
  - Bất kỳ board nào có `prof.family === "esp32"` đều dựng cố định 2 `<option>` giá trị `"esp32_arduino"` và `"esp32_idf"` (L8976–8977). Trên S3/C3, chọn đổi ngôn ngữ sẽ đổi sang board ESP32 cũ! Cần dựng động cặp ID tương ứng với chip đang chọn (`esp32s3_arduino`/`esp32s3_idf`, `esp32c3_arduino`/`esp32c3_idf`).
- **`getDefaultUserFile(profile)` (L2544–2547):**
  - Hardcode `if (profile?.id === "esp32_arduino") return "firmware.ino";`. Với `esp32s3_arduino` và `esp32c3_arduino`, UI sẽ rơi xuống `firmware.cpp` thay vì `firmware.ino`. Cần đổi sang kiểm `profile?.lang === "cpp"` (hoặc `family` thuộc họ ESP32 + `lang === "cpp"`).
- **`BOARD_HINTS` (L639–646) & `BOARD_SPECS_TABLE` (L711–722):**
  - Chỉ có khóa cố định `"esp32_arduino"` và `"esp32_idf"`. Thiếu gợi ý (LED RGB GPIO48/GPIO8, BOOT GPIO0/GPIO9) và thông số cho S3 (Xtensa LX7 2 nhân, 240 MHz, 8 MB Flash, 8 MB PSRAM, không có DAC) và C3 (RISC-V 1 nhân, 160 MHz, 4 MB Flash, không có DAC/touch).
- **Nhãn ngắn trên thanh tiêu đề `updateStudioHeader()` (L6855–6856) & `openBoardInfoModal()` (L7973–7978):**
  - L6855–6856 chỉ rút gọn `esp32_arduino` / `esp32_idf`; L7976 in cứng `"ESP32 DevKitC hỗ trợ cả Arduino..."` cho mọi board `family === "esp32"` (cần hiện đúng tên board S3/C3).
- **Ctrl+K Command Palette (L10838–10861):**
  - Mới chỉ thêm từ khóa `"wifi", "arduino", "esp-idf", "devkit"` cho `family === "esp32"`, thiếu từ khóa tìm nhanh `s3`, `c3`, `esp32s3`, `esp32c3`, `riscv`, `devkitc`, `devkitm`, `ws2812`, `rgb`.
- **Kiểm tra `family === "esp32"` rải rác:**
  - `getBoardFamilyGroupKey()` (L658), `getBlankStarterCode()` (L2527), tự mở mục `Nâng cao (MAC · ESP-NOW · Wi-Fi)` khi có ≥ 2 board ESP32 (L9151–9152). Cần chốt `family` của S3/C3 (xem §4.1).

### 1.2. `web-ui/wiring.js`
- **`_renderPartLibrary()` (L446–473) — lỗi hardcode nghiêm trọng:**
  - Hiện lọc toàn bộ `allBoards.filter((b) => b.family === "esp32")` rồi **gộp tất cả thành duy nhất 1 mục** `"ESP32 DevKitC"` (`itemKey: "esp32"`, L452–473).
  - Hậu quả: nếu S3 và C3 cùng dùng `family: "esp32"`, cả 4 ID mới sẽ bị nuốt mất khỏi thư viện linh kiện bên trái!
  - Cần gom theo từng chip/mô hình (VD theo `layout.model` hoặc tiền tố chip `esp32` / `esp32s3` / `esp32c3`), tạo đúng **3 mục** dưới tiêu đề phụ `ESP32`:
    1. `ESP32 DevKitC` (`data-board-item="esp32"`, mặc định `esp32_arduino`)
    2. `ESP32-S3-DevKitC-1` (`data-board-item="esp32s3"`, mặc định `esp32s3_arduino`)
    3. `ESP32-C3-DevKitM-1` (`data-board-item="esp32c3"`, mặc định `esp32c3_arduino`)
  - Giữ `ESP32 DevKitC` đứng đầu với `data-board-item="esp32"` để **không vỡ** bài test hồi quy `test_m1_boards.py` (kiểm `espCount == 1` trên `[data-board-item="esp32"]`) và `u1b_accept_final.py` (`[data-board-id^="esp32"]`).
- **`boardShortDescVi(board)` (L34–36) & `_thumbMetaForItem("board", id)` (L285):**
  - Đều gom chung mọi `fam === "esp32"` thành badge `"ESP"` và cùng 1 dòng mô tả. Nên phân biệt badge `"S3"` / `"C3"` và mô tả ngắn (VD `"ESP32-S3 · Wi-Fi, RGB WS2812"`, `"ESP32-C3 RISC-V · Wi-Fi, RGB WS2812"`).

### 1.3. `web-ui/scene3d.js`
- **Ánh xạ cứng chân UART0 `TX0`/`RX0` (L2118) — lỗi sai chân trên S3/C3:**
  - `const espAlias = isEsp32 ? (upPin === "TX0" ? "GPIO1" : upPin === "RX0" ? "GPIO3" : upPin) : upPin;`
  - Trên ESP32 cũ UART0 là `GPIO1/GPIO3`, nhưng trên S3 là **`GPIO43/GPIO44`**, trên C3 là **`GPIO21/GPIO20`**. Nếu header 3D S3/C3 ghi nhãn `"TX0"`/`"RX0"` hay `"TX"`/`"RX"`, UI sẽ tra sai chân. Cần đọc động từ `profile.uarts?.UART0?.tx?.[0]` và `rx?.[0]`.
- **Menu chuột phải đổi ngôn ngữ (L4629–4635) — lỗi hardcode nghiêm trọng:**
  - `const isAr = prof.id === "esp32_arduino";` và `nextBoardId: isAr ? "esp32_idf" : "esp32_arduino"`. Chuột phải vào board S3/C3 sẽ hiện sai nhãn và chuyển nhầm về board ESP32 cũ! Cần đổi sang tra động cặp Arduino/IDF theo chip hiện tại.
- **Dựng chi tiết onboard 3D (L2184–2401):**
  - Chưa có nhánh dựng **LED RGB WS2812** trên board (hiện chỉ có `kind === "led"` đơn sắc nối `wiring.leds`).
  - L2318–2334 chưa phân biệt cổng **USB-C** (2 cổng cạnh nhau trên S3) với micro-USB/mini-USB.
  - L2376–2389 vẽ 4 hàng chân LQFP xung quanh mọi `kind === "mcu"` kể cả module RF bọc kim loại của ESP32 (`WROOM`/`MINI`).
- **Cập nhật trạng thái `_applyAllHardwareStates()` (L6508–6542) & `onboardLeds()` (L7272–7341):**
  - Chỉ đọc `wiring.leds` + `hs.leds[]`, chưa nối với khung `hs.ws2812` cho LED RGB trên board (cả nhánh 3D lẫn nhánh fallback 2D L7313–7340).

### 1.4. `web-ui/projectStore.js`
- **Ánh xạ cứng `TX0`/`RX0` (L2079):**
  - `prof?.family === "esp32" ? (up === "TX0" ? "GPIO1" : up === "RX0" ? "GPIO3" : up) : up;` — cùng lỗi với `scene3d.js` L2118; cần tra động từ `prof.uarts?.UART0`.
- **Kiểm tra `prof?.family === "esp32"` ở I2C & sinh mã node (L1645, L2102, L2987, L3016, L5105, L5302):**
  - Dùng `isEsp` để ghi trực tiếp `sda`/`scl` vào `vhal.json` thay vì `bus: "I2C1"`, và đặt tiền tố tên node `esp32_1` (cần khớp với lựa chọn `family` ở §4.1).
- **Đồng bộ `ws2812` giữa board mặc định và part rời (L1367, L3284–3292, L3329–3335):**
  - `F6_OMIT_WHEN_EMPTY_KEYS` đang bỏ trống `"ws2812"` khi bàn chưa lắp dải rời, còn `_collectSlotsInOrder` / `_deriveConnectionsFallback` coi mọi khóa `wiring.ws2812` khác `false` là 1 part `ws2812` rời (xem phân tích chi tiết ở §3).

### 1.5. `web-ui/config.js` (H2)
- **Hardcode tần số 240 MHz cho mọi ESP32 (L591, L1314, L1329–1336) — lỗi sai trên ESP32-C3:**
  - Khởi tạo mặc định `{ cpu_mhz: 240 }` (L591, L1314) và dựng `<select id="cfg-clock-esp-mhz">` cố định `[80, 160, 240]` (L1330).
  - Trên **ESP32-C3 (tối đa 160 MHz)**, mở tab Cấu hình Clock sẽ mặc định gửi `240 MHz` (gây báo lỗi `clock_over` ngay lập tức) và vẫn hiển thị tùy chọn `240 MHz` sai phần cứng!
  - Cần đọc giới hạn tối đa từ `tree?.max?.sysclk` hoặc `prof.clock_mhz` để lọc danh sách (`[80, 160]` cho C3, mặc định `160`; `[80, 160, 240]` cho ESP32/S3, mặc định `240`).
- **Tiêu đề thẻ Clock (L1323):** ghi cứng `"Cấu hình xung nhịp ESP32"`, nên đổi thành `Cấu hình xung nhịp (${prof.name || prof.id})`.

### 1.6. `web-ui/board.js`
- **Ẩn `#ws2812-module` khi bàn trống (L4505–4531):**
  - Hiện chỉ hiển thị `#ws2812-module` khi `wiring.ws2812` có `pin`. Với S3/C3 mới đặt lên bàn (`store.getWiringObject()` bỏ trống `ws2812`), Bảng mạch ảo sẽ **ẩn mất** LED RGB trên board trước khi có `resolvedWiring` từ server (khác với LED thường có fallback `_profileOnboardLeds(profile)` ở L4036).
- **`_profileOnboardLeds(profile)` (L3921–3947):**
  - Nếu LED RGB trên board được khai báo `kind: "ws2812"`, hàm này sẽ bỏ qua đúng; cần đảm bảo không nhầm lẫn với LED GPIO thường.

### 1.7. `web-ui/visualparts.js`
- **Trùng board trang trí `esp32_s3_devkit` (L18 & L66–68):**
  - `VISUAL_PARTS_CATALOG` đang có `{ ref: "esp32_s3_devkit", name: "ESP32-S3 DevKit", ... }`, nhưng `VISUAL_TO_SIMULATED_BOARD` (L66–68) mới chỉ có `bluepill_f103`.
  - Cần bổ sung `esp32_s3_devkit: "esp32s3_arduino"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn bản trang trí khỏi mục *"Chỉ hình (chưa mô phỏng)"* mà vẫn mở được các scene F4/F5 cũ không vỡ.

---

## 2. Dữ liệu `layout` trong `boards.json` cần cho mô hình 3D 2 board mới

Quy ước tọa độ giữ nguyên như M1/F2: đơn vị **mm**, gốc `[0, 0]` là góc trên-trái PCB, cạnh trên (`y ≈ 0`) là đầu ăng-ten RF, cạnh dưới (`y ≈ H`) là cạnh cổng USB; `headers[].origin` là chân `(r=0, c=0)`, `pins[]` duyệt row-major.

### 2.1. Mã `layout.model` & mở rộng nhẹ schema `layout.parts[]`
- `layout.model`:
  - `esp32s3_arduino`, `esp32s3_idf` → **`"esp32s3_devkitc"`**
  - `esp32c3_arduino`, `esp32c3_idf` → **`"esp32c3_devkitm"`**
- Mở rộng tùy chọn trên `layout.parts[]` (tương thích ngược 100% với board cũ):
  - **`kind: "ws2812"`**: đánh dấu LED RGB WS2812 trên board (SMD 5050/3535 thân trắng + mắt LED tròn đổi màu theo khung `ws2812` pixel 0, tách biệt hoàn toàn khỏi `kind: "led"` đơn sắc dùng `wiring.leds`). Trường đi kèm: `pin` (`"GPIO48"` hoặc `"GPIO8"`), `label` (`"RGB"`).
  - **`variant` trên `kind: "usb"`**: `"usbc"` (bo tròn hai đầu, mỏng hơn — cho 2 cổng USB-C của S3) hoặc `"micro"` (cho C3 và ESP32 cũ).
  - **`variant` trên `kind: "mcu"`** (tùy chọn): `"wroom"` / `"mini"` để 3D dựng nắp chụp RF kim loại bạc + dải ăng-ten PCB ở đầu bo, không vẽ 4 cạnh chân LQFP như STM32.

### 2.2. Hình học `layout` cho ESP32-S3-DevKitC-1 (`"esp32s3_devkitc"`)
- **PCB:** **`size: [27.94, 62.74]`** (hoặc `[25.4, 62.74]` theo chuẩn khoảng cách 2 hàng chân 22,86 mm / 25,4 mm của DevKitC-1), `thickness: 1.6`, `color: "#1b2430"`.
- **2 header 1×22 (`J1` trái, `J3` phải, tổng 44 chân):** `rows: 22, cols: 1, pitch: 2.54` (dài 53,34 mm, bắt đầu khoảng `y ≈ 4.5 mm`).
  - Chuẩn hóa tên chân nguồn trên header là **`"3V3"`, `"5V"`, `"GND"`** (khớp `CONNECTABLE_POWER_RAILS`, không viết `"5V_IN"` hay `"3V3_OUT"`).
  - Chân UART0 ghi thẳng **`"GPIO43"`**, **`"GPIO44"`** (không ghi `"TX"`/`"RX"` hoặc `"TX0"`/`"RX0"` để khớp 1-1 với `pins[]` và `uarts.UART0`).
  - Các chân flash/PSRAM (`GPIO35`–`GPIO37` trên bản N8R8 nếu có trên silkscreen) hoặc `"RST"`, `"NC"` không nằm trong `pins[]` sẽ tự được 3D tô xám `reserved` (không cắm dây được).
- **`layout.parts[]` đề xuất:**
  ```json
  "parts": [
    {"name": "MCU", "kind": "mcu", "variant": "wroom", "pos": [13.97, 13.5], "size": [18.0, 25.5], "label": "ESP32-S3-WROOM-1"},
    {"name": "RGB", "kind": "ws2812", "pos": [19.5, 42.5], "size": [3.5, 3.5], "pin": "GPIO48", "label": "RGB"},
    {"name": "CP2102", "kind": "chip", "pos": [13.97, 48.0], "size": [5.0, 5.0], "label": "CP2102"},
    {"name": "BOOT", "kind": "button", "pos": [19.5, 53.5], "size": [4.0, 3.0], "pin": "GPIO0", "active_low": true, "label": "BOOT"},
    {"name": "RST", "kind": "reset", "pos": [8.5, 53.5], "size": [4.0, 3.0], "label": "RST"},
    {"name": "USB_OTG", "kind": "usb", "variant": "usbc", "pos": [8.5, 60.5], "size": [8.5, 5.0], "label": "USB"},
    {"name": "USB_UART", "kind": "usb", "variant": "usbc", "pos": [19.5, 60.5], "size": [8.5, 5.0], "label": "UART"}
  ]
  ```

### 2.3. Hình học `layout` cho ESP32-C3-DevKitM-1 (`"esp32c3_devkitm"`)
- **PCB:** **`size: [25.4, 54.4]`**, `thickness: 1.6`, `color: "#1b2430"`.
- **2 header 1×15 (`J1` trái, `J3` phải, tổng 30 chân):** `rows: 15, cols: 1, pitch: 2.54` (dài 35,56 mm, bắt đầu khoảng `y ≈ 11.5 mm`).
  - Chuẩn hóa tên chân nguồn **`"3V3"`, `"5V"`, `"GND"`**; chân UART0 ghi thẳng **`"GPIO21"`** (TX), **`"GPIO20"`** (RX).
- **`layout.parts[]` đề xuất:**
  ```json
  "parts": [
    {"name": "MCU", "kind": "mcu", "variant": "mini", "pos": [12.7, 9.5], "size": [13.2, 16.6], "label": "ESP32-C3-MINI-1"},
    {"name": "RGB", "kind": "ws2812", "pos": [12.7, 29.0], "size": [3.5, 3.5], "pin": "GPIO8", "label": "RGB"},
    {"name": "CP2102", "kind": "chip", "pos": [12.7, 38.0], "size": [5.0, 5.0], "label": "CP2102"},
    {"name": "BOOT", "kind": "button", "pos": [18.5, 46.5], "size": [4.0, 3.0], "pin": "GPIO9", "active_low": true, "label": "BOOT"},
    {"name": "RST", "kind": "reset", "pos": [6.9, 46.5], "size": [4.0, 3.0], "label": "RST"},
    {"name": "USB", "kind": "usb", "variant": "micro", "pos": [12.7, 52.4], "size": [8.0, 5.0], "label": "USB"}
  ]
  ```
*(Tọa độ `pos` trên là gợi ý bố cục theo bản vẽ cơ khí Espressif; Claude chốt chính xác khi điền `boards.json`.)*

---

## 3. LED RGB WS2812 trên board (`onboardLeds` + `ws2812`) & tương tác với P3

Đây là điểm giao nhau quan trọng nhất giữa M2 và P3 vì giao thức P3 (§35.1, §35.3) chỉ có **một** kênh `wiring.ws2812` và tin `{"type":"ws2812","pixels":"...","ts":...}` không chứa tên chân. UI đề xuất chốt rõ 4 quy tắc sau:

### 3.1. Không tự sinh dải LED rời trên bàn cho LED RGB onboard
- Khi người dùng đặt board S3/C3 lên bàn trống, `vhal.wiring` chưa ghi `ws2812` (do `F6_OMIT_WHEN_EMPTY_KEYS`), nên runtime/bridge tự resolve về mặc định của board (`GPIO48`/`GPIO8`, `count: 1`).
- Khi mở ví dụ/dự án có `"ws2812": {"pin": "GPIO48", "count": 1}` (trên S3) hoặc `{"pin": "GPIO8", "count": 1}` (trên C3), **UI không tự tạo thêm một thanh dải LED `ws2812` rời nối dây bên ngoài trên bàn 2D/3D** — vì bóng LED đó nằm ngay trên mặt PCB của board.
- Chỉ khi người dùng chủ động kéo part `ws2812` từ thư viện vào bàn (hoặc `wiring.ws2812` có `pin` khác chân onboard, hoặc `count > 1`) thì mới dựng dải LED rời trên bàn 2D/3D.

### 3.2. Quy tắc phân tuyến khi có cả LED RGB onboard và dải WS2812 ngoài
- **Trạng thái mặc định (không lắp dải ngoài):** `wiring.ws2812` dùng chân onboard (`GPIO48` / `GPIO8`, `count: 1`). Khung `ws2812` đến sẽ tô màu cho LED RGB trên mặt board 3D (`kind: "ws2812"`), cập nhật `onboardLeds()`, và tô ô pixel 0 trong `#ws2812-module` trên Bảng mạch ảo.
- **Khi người dùng kéo dải `ws2812` ngoài nối sang chân khác (VD `GPIO12`, `count: 8`):**
  - `wiring.ws2812` chuyển sang `{"pin": "GPIO12", "count": 8}`.
  - Dải ngoài trên bàn 2D/3D và `#ws2812-module` hiện đủ 8 LED theo khung `ws2812`.
  - **LED RGB onboard (`GPIO48` / `GPIO8`) giữ tắt** (`color: "#000000"`, `on: false`) vì kênh `ws2812` không nối tới chân onboard.
- **Khi người dùng xóa dải `ws2812` ngoài khỏi bàn:** `vhal.wiring.ws2812` trở về rỗng → tự quay lại dùng LED RGB onboard (`GPIO48` / `GPIO8`, `count: 1`).
- *(Trường hợp biên: người dùng nối dải ngoài `count > 1` vào chính chân onboard `GPIO48`/`GPIO8` — đề xuất cho phép pixel 0 hiển thị cả trên LED onboard hoặc chốt rõ trong §4.3.)*

### 3.3. Hiển thị trên Bảng mạch ảo (`board.js`)
- Bổ sung fallback `_profileOnboardWs2812(profile)` (tương tự `_profileOnboardLeds(profile)` ở M1): khi bàn đang chọn S3/C3 và `wiring.ws2812` chưa bị ghi đè/tắt hẳn (`!== false`), `#ws2812-module` luôn hiện với **1 ô LED** (`.ws2812-pixel[data-led-index="0"][data-rgb="..."]`) và nhãn rõ `"1 LED RGB trên board · DIN=GPIO48"` (S3) hoặc `"1 LED RGB trên board · DIN=GPIO8"` (C3).
- Vòng đời khung giữ đúng P3 (§35.3): `compiling` đặt lại `"000000"`, `stopped` giữ màu cuối để quan sát/nghiệm thu.

### 3.4. Quy ước dữ liệu trả về của `__vhalScene3d.onboardLeds(nodeId?)`
- Với board có phần tử `kind: "ws2812"` trong `layout.parts[]`:
  - Luôn trả phần tử tương ứng trong mảng `onboardLeds(nodeId?)`, hoạt động đồng nhất ở **cả chế độ 2D lẫn 3D**:
    ```json
    [
      {
        "name": "RGB",
        "pin": "GPIO48",
        "color": "#ff0000",
        "on": true,
        "brightness": 1,
        "kind": "ws2812"
      }
    ]
    ```
  - **Khi tắt / chưa có khung / đang `compiling` / kênh `ws2812` đang nối chân ngoài khác:** trả `color: "#000000"`, `on: false`, `brightness: 0`.
  - **Khi sáng:** `color` là `"#" + hex` chữ thường lấy từ `pixels[0]`; `on = (hex !== "000000")`; `brightness = Math.max(r, g, b) / 255` (giữ tương thích trường `brightness` đã có ở M1).

---

## 4. Các điểm mơ hồ cần chốt trước khi mở M2

1. **Giá trị trường `family` trong `boards.json` của 4 ID mới:**
   - Dự thảo §37.2 chưa nêu rõ `family` của S3/C3 là `"esp32"` (dùng chung nhóm với `esp32_arduino`/`esp32_idf`) hay tách `"esp32s3"` / `"esp32c3"`.
   - **Đề xuất chốt:** Giữ **`"family": "esp32"`** cho cả 6 ID ESP32 (tái sử dụng toàn bộ luồng I2C ma trận chân, Wi-Fi, ESP-NOW, nhóm `#board-select`, starter code), kết hợp **`layout.model`** (`"esp32_devkit"` / `"esp32s3_devkitc"` / `"esp32c3_devkitm"`) hoặc thêm trường **`chip`** (`"esp32"` / `"esp32s3"` / `"esp32c3"`) để UI gom 3 mục trên Palette và ghép đúng cặp Arduino ↔ ESP-IDF.
2. **Cách hiển thị 3 chip ESP32 trên Palette trái & tương thích hồi quy M1/U1b:**
   - Xác nhận Palette trái tách đúng **3 mục** dưới tiêu đề `ESP32` (`data-board-item`: `"esp32"`, `"esp32s3"`, `"esp32c3"`), mỗi mục mặc định bản `_arduino` và cho phép chuyển Arduino ↔ ESP-IDF trong Inspector / menu chuột phải.
   - Xác nhận ẩn `esp32_s3_devkit` trong `VISUAL_TO_SIMULATED_BOARD` (`visualparts.js`).
3. **Quan hệ giữa LED RGB WS2812 onboard và dải WS2812 ngoài + kiểm điện H1:**
   - Xác nhận 3 quy tắc ở §3.1–§3.2 (không tự tạo dải rời cho `ws2812` onboard; dải ngoài khác chân sẽ tắt LED onboard; xóa dải ngoài tự quay về onboard).
   - Xác nhận trường hợp người dùng đặt dải ngoài `count > 1` vào chính chân onboard (`GPIO48`/`GPIO8`): pixel 0 có sáng đồng thời trên LED onboard không?
   - Xác nhận **H1 kiểm điện**: 1 LED WS2812 onboard (~60 mA trên 5V) có được tính sẵn vào dòng rail 5V của board S3/C3 khi bàn trống không, hay chỉ tính khi có part `ws2812` ngoài?
4. **Trùng chân trong bản dự thảo `wiring` mặc định của S3 (§37.2) & trạng thái `#leds-module` khi bàn trống:**
   - Trong §37.2 hiện có trùng chân nhỏ ở S3: `adc = ["GPIO1", "GPIO8"]` trùng `I2C SDA = GPIO8`. Đề xuất đổi `adc` sang `["GPIO1", "GPIO10"]` (tránh `GPIO3` strap và `GPIO8/9` I2C).
   - §37.1 ghi *"Hai board đều không có LED thường trên mạch... Slot `leds[0]` mặc định nối ra một chân trống (S3: GPIO2, C3: GPIO3)"*, và §37.3 có ví dụ `01_blink_rgb` (*"LED RGB trên board đổi màu... + LED GPIO nháy"*). Cần chốt:
     - Khi mới đặt board S3/C3 trên bàn trống, Bảng mạch ảo chỉ hiện `#ws2812-module` (1 LED RGB) + nút `BOOT`, còn `#leds-module` ẩn cho tới khi có LED ngoài (hoặc ví dụ `01_blink_rgb` có `vhal.json` khai báo `leds: ["GPIO2"]`/`["GPIO3"]`) — hay luôn hiện sẵn `leds[0]` như một LED mặc định trên Bảng mạch ảo?
5. **Dữ liệu xung nhịp H2 cho ESP32-C3 (tối đa 160 MHz) & thông số board:**
   - Xác nhận `/api/config/clock_tree` (và/hoặc `boards.json` với `clock_mhz`) trả rõ `max.sysclk` = `160000000` cho C3 và `240000000` cho S3, cùng danh sách mức hợp lệ (`[80, 160]` cho C3) để `config.js` không hardcode 240 MHz.
   - Đề xuất thêm trường tùy chọn `flash_kb`, `ram_kb`, `psram_kb`, `clock_mhz` trong `boards.json` để `openBoardInfoModal()` và thanh thông số Inspector đọc động thay vì bảo trì bảng `BOARD_SPECS_TABLE` thủ công trong `app.js`.
6. **Chuẩn hóa chân header 3D S3/C3 & tính năng không dây / tên file Arduino:**
   - Chốt header 3D S3/C3 dùng tên chân chuẩn `"GPIO43"/"GPIO44"` (S3), `"GPIO21"/"GPIO20"` (C3), và nguồn `"3V3"/"5V"/"GND"`.
   - Xác nhận `features` trên QEMU của S3/C3 vẫn giữ `"ws2812"`, `"ds18b20"`, `"wifi"`, `"espnow"`, `"can"` (TWAI), và UI giữ nguyên mục `Nâng cao (MAC · ESP-NOW · Wi-Fi)` (kể cả ghép nhiều board hỗn hợp ESP32 + S3 + C3).
   - Xác nhận tên file mặc định cho `esp32s3_arduino` và `esp32c3_arduino` là `"firmware.ino"` (đồng nhất `esp32_arduino`).

---

## 5. Đề xuất Hook nghiệm thu & Selector DOM cho M2

Để `web-ui/tests/test_m2_boards.py` và `coordination/m2_accept_final.py` đồng bộ ngay từ đầu:

1. **`window.__vhalStudio.getActiveBoardId()`** *(đã có)*:
   - Trả `"esp32s3_arduino"`, `"esp32s3_idf"`, `"esp32c3_arduino"`, `"esp32c3_idf"`, …
2. **`window.__vhalScene3d.boardModelId(nodeId?)`** *(đã có từ M1)*:
   - Trả `"esp32s3_devkitc"` cho S3, `"esp32c3_devkitm"` cho C3, `"esp32_devkit"` cho ESP32 cũ; hoạt động ở cả 2D và 3D, hỗ trợ nhiều board (`nodeId`).
3. **`window.__vhalScene3d.onboardLeds(nodeId?)`** *(mở rộng từ M1 cho `kind: "ws2812"`)*:
   - Trả mảng chứa LED RGB onboard:
     - S3: `[{ name: "RGB", pin: "GPIO48", color: "#rrggbb", on: true|false, brightness: 0..1, kind: "ws2812" }]`
     - C3: `[{ name: "RGB", pin: "GPIO8", color: "#rrggbb", on: true|false, brightness: 0..1, kind: "ws2812" }]`
   - Khi tắt / sau `compiling` / khi dải `ws2812` ngoài chiếm sang chân khác: `color: "#000000"`, `on: false`, `brightness: 0`. Hoạt động cả 2D lẫn 3D.
4. **Selector DOM chuẩn cho CDP:**
   - Bộ chọn `#board-select`:
     - `#board-select optgroup[data-board-family="esp32"]` chứa đủ 6 `<option>`: `esp32_arduino`, `esp32_idf`, `esp32s3_arduino`, `esp32s3_idf`, `esp32c3_arduino`, `esp32c3_idf`.
   - Palette trái:
     - `.palette-item[data-board-item="esp32"][data-board-id="esp32_arduino"]` (đúng 1 mục — giữ xanh M1/U1b)
     - `.palette-item[data-board-item="esp32s3"][data-board-id="esp32s3_arduino"]`
     - `.palette-item[data-board-item="esp32c3"][data-board-id="esp32c3_arduino"]`
     - Không xuất hiện `.palette-item[data-visual-ref="esp32_s3_devkit"]`.
   - Đổi ngôn ngữ Arduino ↔ ESP-IDF theo đúng chip:
     - Trên S3: `#inspector-esp32-lang` chỉ có `esp32s3_arduino` và `esp32s3_idf`.
     - Trên C3: `#inspector-esp32-lang` chỉ có `esp32c3_arduino` và `esp32c3_idf`.
   - Bảng mạch ảo:
     - LED RGB onboard: `#ws2812-module:not([hidden])`, `#ws2812-grid .ws2812-pixel[data-led-index="0"][data-rgb="ff0000"]` (khớp `onboardLeds()[0].color`).
     - Nút BOOT kích mức thấp: `.tactile-btn[data-btn-id="0"][data-active-low="true"]` (S3 `GPIO0`, C3 `GPIO9`).
   - Sơ đồ chân & Clock H2:
     - S3: `.config-pin-btn[data-config-pin="GPIO48"][data-onboard]`, `#cfg-clock-esp-mhz` có `80 / 160 / 240`.
     - C3: `.config-pin-btn[data-config-pin="GPIO8"][data-onboard]`, `.config-pin-btn[data-config-pin="GPIO9"][data-onboard]`, `#cfg-clock-esp-mhz` chỉ có `80 / 160` (mặc định `160`).
   - Ctrl+K: gõ `s3`, `c3`, `riscv` trả đúng board S3/C3; 3D `screenPos({ board: "GPIO48" })` (S3) và `screenPos({ board: "GPIO8" })` (C3).

---

## 6. Tóm tắt danh sách điểm cần chốt trước khi mở M2

1. **`family` & nhóm chip:** Giữ `family: "esp32"` cho cả 6 ID ESP32, phân biệt 3 chip qua `layout.model` (`esp32_devkit`, `esp32s3_devkitc`, `esp32c3_devkitm`) và/hoặc `chip` để UI bỏ toàn bộ hardcode `esp32_arduino`/`esp32_idf` (đổi ngôn ngữ, Palette 3 mục, `firmware.ino`, `TX0/RX0` alias) mà không vỡ hồi quy M1/U1b.
2. **Schema `layout.parts[]` cho LED RGB & USB-C:** Chốt `kind: "ws2812"` cho đèn RGB trên board (`GPIO48` trên S3, `GPIO8` trên C3), `variant: "usbc"|"micro"` cho USB (S3 có 2 cổng USB-C), và dùng tên chân chuẩn `"GPIO43"/"GPIO44"`, `"GPIO21"/"GPIO20"`, `"3V3"/"5V"/"GND"` trên header 3D.
3. **Quan hệ LED RGB onboard ↔ dải WS2812 ngoài (P3):** Chốt không tự sinh dải rời cho LED onboard; khi lắp dải ngoài chân khác thì LED onboard tắt (`#000000`, `on: false`); khi xóa dải ngoài thì quay về LED onboard; và làm rõ cách tính dòng 60 mA của LED onboard trong H1.
4. **Hợp đồng `onboardLeds()` & Bảng mạch ảo:** Chốt trả `{ name, pin, color, on, brightness, kind: "ws2812" }` (tắt = `"#000000"`, `on: false`, hoạt động cả 2D & 3D, giữ màu khi `stopped`, xóa khi `compiling`); chốt việc hiện/ẩn `#leds-module` khi bàn trống trên S3/C3 và sửa trùng chân `GPIO8` (ADC vs I2C SDA) trong `wiring` mặc định của S3.
5. **H2 Clock cho ESP32-C3 (160 MHz) & thông số board:** Chốt nguồn dữ liệu giới hạn xung nhịp (`160 MHz` cho C3, `240 MHz` cho S3) và tùy chọn `flash_kb`/`ram_kb`/`psram_kb`/`clock_mhz` trong `boards.json` để `config.js` và modal Thông tin board không phải hardcode.
