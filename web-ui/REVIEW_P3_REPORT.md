# Báo cáo hoàn thành Giai đoạn P3 — DS18B20 (1-Wire) & Dải LED WS2812 (`web-ui/`)

Hoàn tất toàn bộ phần giao diện, mô hình 2D/3D, tương tác và kiểm thử tự động trong `web-ui/` cho 2 linh kiện mới của Giai đoạn P3 (`ds18b20` và `ws2812`) theo đúng hợp đồng đã chốt tại `PROJECT_SPEC.md` mục 35 (35.1, 35.2, 35.3, 35.6) và `coordination/BRIEF_P3_GEMINI.md`. Chỉ sửa các tệp trong `web-ui/`, giữ nguyên tương thích ngược với các dự án v7 trở về trước và toàn bộ kiểm thử F1–P2c.

---

## 1. Tóm tắt các thay đổi theo tệp

### 1.1. Danh mục v8, schema `vhal.json`, ROM 1-Wire & thư viện (`web-ui/projectStore.js`, `web-ui/wiring.js`, `web-ui/visualparts.js`)
- **Fallback catalog `version: 8` (`projectStore.js`):**
  - Bổ sung `ds18b20` (`key: "onewire"`, `shape: "single"`, `max: 1`, `feature: "ds18b20"`, `category: "sensor"`, `group: "sense"`, chân `pin`/`DQ`, `vcc`, `gnd`; props `sensors` `type: "int"` 1..4 mặc định 1, `pullup` `type: "bool"` mặc định `true`, không nhận chân mở rộng `ext`).
  - Bổ sung `ws2812` (`key: "ws2812"`, `shape: "single"`, `max: 1`, `feature: "ws2812"`, `category: "display"`, `group: "display"`, chân `pin`/`DIN`, `vcc` 5V, `gnd`; prop `count` `type: "int"` 1..64 mặc định **8**, không nhận chân mở rộng `ext`).
- **Bảo toàn dự án v7 & chuẩn hóa wiring:**
  - Thêm `"onewire"` và `"ws2812"` vào `F6_OMIT_WHEN_EMPTY_KEYS` để không ghi hai khóa này vào `vhal.json` khi không lắp.
  - Chuẩn hóa `normalizeIncomingWiring`: loại bỏ `onewire_roms` (do runtime resolve) khỏi đối tượng `vhal.wiring` để không lọt ra `vhal.json` khi lưu.
  - Bổ sung hàm `window.VhalDs18b20Rom(i)` tính chính xác ROM 64-bit theo §35.2 (`0x28`, sê-ri 48-bit little-endian `id + 1`, CRC8 Maxim đa thức phản `0x8C`, nhãn `28-000000000001..0004`).
- **Thư viện & làm mờ Renode (`wiring.js`, `visualparts.js`):**
  - Thêm biểu tượng thư viện cho `ds18b20` (`1W°C`) và `ws2812` (`RGB`); kẹp giá trị `min..max` cho prop `int` trong `_makePropControl`.
  - Bổ sung class `.is-unsupported` (cùng `.is-emu-unsupported`) lên thẻ thư viện `[data-part-type="ws2812"].is-unsupported` khi engine hiện tại thiếu `feature` (Renode thiếu `"ws2812"`).
  - Ánh xạ `ws2812b_strip: "ws2812"` trong `VISUAL_TO_SIMULATED_PART` (giữ nguyên mục gốc trong `VISUAL_PARTS_CATALOG` để cảnh F4/F5 cũ vẫn mở nguyên vẹn).

### 1.2. Widget Bảng mạch ảo DS18B20 & WS2812 (`web-ui/index.html`, `web-ui/styles.css`, `web-ui/board.js`)
- **DS18B20 (`#ds18b20-module`):**
  - Luôn render **đủ `sensors` hàng** (1..4), không ẩn cảm biến khác khi đổi bộ chọn ROM.
  - Mỗi hàng có nhãn ROM `[data-rom="28-000000000001"]`, số °C và thanh trượt `input[data-env-field="temp"][data-sensor-id="i"]` (`-55..125`, bước `0.1`, khởi đầu `25.0 °C`).
  - Khi kéo (`input`): throttle tối đa **1 tin / 100 ms** theo từng cảm biến, gửi `{"type":"ds18b20","id":i,"temp":mC}` (số nguyên m°C); khi `change`: gửi ngay.
  - Bộ chọn `select[data-ds18b20-rom]` dùng để chọn/highlight hàng và đầu dò tương ứng trên 2D/3D + focus nhanh thanh trượt.
  - Nhận `input_state.ds18b20` (mảng m°C) để đồng bộ lại thanh trượt và hiển thị; tự reset toàn bus về `25000` khi đổi pin, đổi số cảm biến, đổi board hoặc bỏ part; đồng bộ được cả khi instance đang ở trạng thái nháp (`syncDraftP3`).
- **WS2812 (`#ws2812-module`):**
  - Lưới `.ws2812-pixel[data-led-index="i"][data-rgb="rrggbb"]` bố trí tối đa **8 LED/hàng**, cập nhật **theo diff** (chỉ chạm DOM ở ô LED đổi màu) và gộp khung theo `requestAnimationFrame` ≤ 30 khung/giây.
  - Cắt/đệm `"000000"` an toàn khi độ dài khung khác `count` đang hiển thị.
  - Đăng ký `[this.ds18b20ModuleEl, "ds18b20"]` và `[this.ws2812ModuleEl, "ws2812"]` trong `applyFeatureSupport` → Renode gắn `#ws2812-module.is-unsupported` và hiện ghi chú chưa hỗ trợ.
  - Vòng đời theo §35.3: `resetOutputs({ keepWs2812 })` xóa dải về đen khi `compiling` (`keepWs2812: false`) và **giữ nguyên khung cuối** khi `stopped` (`keepWs2812: true`).

### 1.3. Inspector, định tuyến WebSocket & vòng đời (`web-ui/app.js`)
- **Inspector (`renderStudioInspector`):** bổ sung xử lý prop `type: "int"` (input `number`, `step="1"`, kẹp `min..max`, làm tròn nguyên) cùng `type: "bool"` (checkbox), gắn đầy đủ `data-inspector-prop` cho `sensors`, `count`, `pullup` và gợi ý số cảm biến / dòng cực đại 60 mA·LED.
- **Định tuyến tin WebSocket (`handleBoardMessage`):**
  - Xử lý `case "ws2812"` (cập nhật `board`, `scene3d`, `workbench2d`, và snapshot theo node).
  - Xử lý `case "ds18b20"` và đồng bộ `input_state.ds18b20` (cả trong frame `status` lẫn `input_state`).
  - Xử lý vòng đời: `status` `"compiling"` gọi `resetOutputs({ keepWs2812: false })` xóa dải về đen; `status` `"stopped"` và `stopFirmware`/`stopNode` gọi `resetOutputs({ keepWs2812: true })` giữ khung cuối.
  - `applyEngineUI` đồng bộ lại cả `scene3d` khi chuyển engine để nhãn 3D làm mờ cập nhật ngay.
  - Hỗ trợ `code_pins` qua endpoint `/api/project/code_pins` (từ khóa `ONEWIRE`, `DS18B20`, `NEOPIXEL`, `WS2812`, `LED_STRIP` do runtime đã hỗ trợ) và bổ sung gợi ý chạy thử `TRY_HINT_LABELS.ds18b20`.

### 1.4. Mặt bàn 2D (`web-ui/workbench2d.js`)
- Thẻ 2D `ds18b20`: hiển thị cụm 1..4 đầu dò trên bus chung, highlight đầu dò đang chọn và nhãn sống `n/4 · XX.X°C`.
- Thẻ 2D `ws2812`: lưới SVG `.ws2812-pixel[data-led-index="i"][data-rgb="rrggbb"]` tối đa **8 LED/hàng**, cập nhật **theo diff** gộp theo rAF ≤ 30 FPS mà không phải vẽ lại toàn bộ SVG.
- Khi engine không hỗ trợ (Renode), gắn class `.is-unsupported` và nhãn `"Chưa hỗ trợ"` trên thẻ 2D.

### 1.5. Mô hình 3D, gộp rAF & Hook nghiệm thu (`web-ui/parts3d.js`, `web-ui/scene3d.js`)
- **`PARTS3D_REGISTRY` (`parts3d.js`):** đăng ký đủ `ds18b20: buildDs18b20` và `ws2812: buildWs2812` cùng toàn bộ neo chân (`pin`, `vcc`, `gnd`) → phủ trọn 44/44 part của danh mục v8 (giúp `test_f2_scene3d` xanh lại).
  - `buildDs18b20`: mạch nối có điện trở 4,7 kΩ + cụm 1..4 đầu dò ống thép trên bus 3 dây chung, nhãn `#1..#4`, highlight phát sáng đầu dò đang chọn (`selectedId`) và bảng nhiệt độ sống.
  - `buildWs2812`: 1..16 LED xếp một dải thẳng; 17..64 LED gập thành nhiều hàng ≤ 16 LED trên cùng đế; dùng **đúng 1 `THREE.InstancedMesh`** (`setColorAt` + `instanceColor.needsUpdate`, không tạo đèn hay material riêng từng bóng); làm mờ đế & hiện nhãn `"Renode chưa hỗ trợ"` khi `unsupported`.
- **`scene3d.js`:**
  - Gộp khung `ws2812` theo `requestAnimationFrame` ≤ 30 FPS (`_scheduleWs28123dFlush`) để không làm khựng camera; cập nhật trạng thái logic đồng bộ ngay khi nhận tin.
  - Hook nghiệm thu đúng §35.6 (hoạt động nhất quán ở cả 2D và 3D):
    - `window.__vhalScene3d.ws2812Pixels(instId)` → `string[]` dài đúng `count`, `"rrggbb"` chữ thường (`"000000"` khi chưa có khung hoặc sau `compiling`, `null` nếu sai `instId`);
    - `window.__vhalScene3d.sensorValues(instId)` cho `ds18b20` → `{ temps, tempsC, roms, sensors, selectedId }`;
    - `window.__vhalScene3d.partVisualState(instId)` cho `ws2812` → `{ active, litCount, count }`.

### 1.6. Thẻ thông tin F7 (`web-ui/partinfo.js`)
- Bổ sung đầy đủ 6 trường (`summary`, `pins`, `principle`, `stm32`, `arduino`, `notes`) cho cả `ds18b20` và `ws2812` → phủ trọn 44/44 part (giúp `test_f5_parts` và `test_f6_parts` xanh lại):
  - `ds18b20`: giải thích Reset/Presence, Search ROM (`0xF0`), Match/Skip ROM, Convert T 94–750 ms, lý do scratchpad khởi đầu ở **85 °C** trước lần Convert đầu tiên (trong khi thanh trượt môi trường bắt đầu ở 25,0 °C), và điện trở kéo lên **4,7 kΩ**.
  - `ws2812`: giải thích xung 800 kHz, thứ tự byte **GRB** (lỗi tráo đỏ/xanh lá nếu gửi RGB), `vhal_ws2812_show` / shim `Adafruit_NeoPixel`, dòng tối đa **60 mA/LED** trên rail 5V và hành vi trên **Renode**.

### 1.7. Kiểm thử tự động (`web-ui/tests/test_p3_onewire_neopixel.py`)
- Viết mới theo khuôn `test_p2c_expanders.py` (lấy/nhả `.agent_tmp/TEST_LOCK`, dọn profile Chrome tạm, luôn in `SUMMARY`), gồm 6 kịch bản `P3-1..P3-6`:
  - `P3-1`: Thêm `ds18b20` và `ws2812` từ thư viện, nối chân, kiểm `vhal.json` mặc định (`sensors=1`, `pullup=true`, `count=8`), Inspector `data-inspector-prop`, và 3D 1 `InstancedMesh` + `screenPos`.
  - `P3-2`: Đặt `sensors=2` trong Inspector → render đúng 2 thanh trượt `data-env-field="temp"[data-sensor-id]`, nhãn ROM `[data-rom="28-000000000001..0002"]`, `select[data-ds18b20-rom]`, checkbox `pullup`, và `sensorValues`.
  - `P3-3`: Kéo thanh trượt `#1` gửi tin WS `ds18b20` đúng `id: 1`, `temp` nguyên và throttle ≤ 1/100 ms; nhận `input_state.ds18b20` đồng bộ lại cả 2 thanh trượt.
  - `P3-4`: Giả tin WS `ws2812` → `ws2812Pixels`, `partVisualState`, và ô `.ws2812-pixel` 2D/Bảng mạch ảo đúng màu; kiểm cắt/đệm an toàn; `stopped` giữ khung cuối và `compiling` xóa về đen.
  - `P3-5`: Chuyển sang Renode làm mờ `[data-part-type="ws2812"].is-unsupported`, `#ws2812-module.is-unsupported`, và thẻ 2D; chuyển về Mô phỏng nhanh xóa làm mờ.
  - `P3-6`: Lưu/mở lại dự án ZIP giữ nguyên `onewire` & `ws2812`; dự án không có part P3 (v7) không ghi khóa `onewire`/`ws2812` (giống từng byte); kiểm thẻ thông tin F7, 1366×768 không tràn ngang và 0 lỗi JS console.

---

## 2. Kiểm tra đã chạy (không chạy test UI)
- `node --check` trên toàn bộ 9 tệp JS đã sửa (`projectStore.js`, `wiring.js`, `visualparts.js`, `board.js`, `app.js`, `workbench2d.js`, `parts3d.js`, `scene3d.js`, `partinfo.js`): **PASS (0 lỗi cú pháp)**.
- Kiểm tra cú pháp Python (`ast.parse`) cho `web-ui/tests/test_p3_onewire_neopixel.py`: **PASS (`AST OK`)**.
- Kiểm tra logic thuần Node (`.agent_tmp/check_p3_logic.mjs`):
  - Danh mục v8 + kiểm CRC8 ROM 4 cảm biến DS18B20 khớp chính xác §35.2 (`2801000000000029`..`28040000000000c2`): **PASS**.
  - `window.VhalPartInfo` phủ đủ toàn bộ 44/44 part: **PASS**.
  - `ProjectStore` thêm/nối chân/đổi prop/xóa/bỏ khóa khi trống & nạp ví dụ `c-runtime/examples/nucleo_f446re/18_p3_onewire_neopixel` (`id="ds"`, `id="strip"`, không rò `onewire_roms` vào `vhal.json`): **PASS**.
  - `PARTS3D_REGISTRY` phủ đủ 44/44 part cùng mọi neo chân; `buildWs2812` với `count = 8 / 16 / 64` dùng đúng **1 `InstancedMesh`**, `getVisualState()` đúng cho trạng thái thường và `unsupported`: **PASS**.
- **Không chạy test UI** theo đúng quy tắc; sẵn sàng cho bước nghiệm thu tổng hợp.

---

## 3. Vòng 1 — Sửa lỗi `P3-1`, `P3-3` & fixture `P3-6`

### Nguyên nhân xác định được
1. **`P3-1` (Click thẻ 2D không mở Inspector):** Trong `web-ui/workbench2d.js`, khi click một thẻ 2D **đã được chọn sẵn** (như `ws2812` vừa thêm từ thư viện rồi đóng ngăn phải), handler `pointerdown` trên thẻ `g` gọi `this.svg.setPointerCapture(e.pointerId)`. Khi nhả chuột mà không kéo (`!st.moved`), Chrome chuyển hướng sự kiện `click` tổng hợp về `this.svg` thay vì `g` → rơi vào nhánh `if (e.target === this.svg)` làm **bỏ chọn** linh kiện thay vì mở lại ngăn Thuộc tính.
2. **`P3-3` (Kéo thanh nhiệt độ DS18B20 không gửi tin WS):** Hai nguyên nhân cộng hưởng:
   - Sau khi đổi `pullup` ở cuối `P3-2`, debounced `POST /api/wiring/check` (180 ms) trả về giữa lúc `P3-3` đang kéo thanh trượt → `renderBuilderViews()` gọi `restoreInspectorLiveWidget()` tháo `.ds18b20-body` ra khỏi `#inspector-live-controls` rồi gắn lại, cắt đứt phiên kéo `<input type="range">` của trình duyệt.
   - Trong `web-ui/tests/test_p3_onewire_neopixel.py`, `drag_xy` gửi `mouseMoved` có `buttons: 1` nhưng **thiếu `"button": "left"`** (khác `test_p2a_sensors.py`), đồng thời điểm nhấn đầu `0.45` trùng đúng vị trí thumb `25.0 °C` (`80/180 = 0,444`), khiến Chrome không kéo được thanh trượt.
3. **`P3-6` (Fixture v7 thiếu khóa `"serial"`):** UI luôn ghi `"serial": "USART2"` cho board STM32 từ trước P3, trong khi `v7_vhal_doc` trong test thiếu khóa này.

### Đã sửa
- `web-ui/workbench2d.js`:
  - Trong `endDrag`: khi `!st.moved` và `!this.wiringStart`, ghi nhận `_suppressNextBgClickAt = performance.now()` và chủ động chọn lại instance/object/board + gọi `window.__vhalStudio?.openRightDrawer?.("inspector")`.
  - Trong listener `click` của `this.svg`: bỏ qua click nền tổng hợp trong cửa sổ 250 ms sau `endDrag` để không vô tình xóa chọn sau `setPointerCapture`.
- `web-ui/board.js` & `web-ui/app.js`:
  - Thêm `board.isSliderDragging()` và giữ nguyên `_rebuildDs18b20Rows()` không phá DOM thanh trượt khi `_ds18b20ActiveDragId !== null`.
  - Truyền `reason` từ `store.onChange` vào `renderBuilderViews({ reason })`: khi `reason === "check"` (kiểm đấu dây nền) và người dùng đang kéo/focus widget trong `#inspector-live-controls`, giữ nguyên widget tại chỗ (`preserveLiveWidget: true`) thay vì tháo ra gắn lại; đồng thời mở rộng `findLiveWidgetForInstance` tìm `.ds18b20-body`/`.ws2812-body` ở cả `#inspector-live-controls`.
- `web-ui/tests/test_p3_onewire_neopixel.py`:
  - Bổ sung `move_xy` có `params["button"] = "left"` khi `buttons & 1`, đồng bộ `pump_events` theo mẫu `test_p2a_sensors.py`, kéo thanh trượt DS18B20 #1 từ `0.25 → 0.80` với kiểm tra throttle giữa lúc kéo (`release=False` rồi `up_xy`).
  - Thêm `"serial": "USART2"` vào `v7_vhal_doc["wiring"]` ở `P3-6` (vẫn kiểm không có `onewire`/`ws2812` và so khớp từng byte).

### Kiểm tra sau sửa vòng 1 (không chạy test UI)
- `node --check web-ui/workbench2d.js web-ui/board.js web-ui/app.js`: **PASS (0 lỗi cú pháp)**.
- `ast.parse` cho `web-ui/tests/test_p3_onewire_neopixel.py`: **PASS (`AST OK`)**.

---

## 4. Vòng 2 — Sửa lỗi CSS SVG trên thẻ 2D `ws2812` (`P3-1`)

### Nguyên nhân xác định được (lỗi ở code UI `web-ui/styles.css`, không phải ở test)
- Trong `web-ui/workbench2d.js`, các ô LED 2D dùng SVG `<rect class="ws2812-pixel" width="6.2" height="6.2">` bên trong `<g class="wb2d-part">` (cùng tên class `.ws2812-pixel` với các `<span class="ws2812-pixel">` HTML trong `#ws2812-grid`).
- Trong `web-ui/styles.css`, rule `.ws2812-pixel` trước đó không giới hạn selector vào `.ws2812-grid` và đặt `width: 100%; aspect-ratio: 1 / 1; min-width: 10px; max-width: 18px;`. Theo chuẩn CSS/SVG2 trên Chromium, thuộc tính CSS `width: 100%` (specificity `(0,1,0)`) **ghi đè** thuộc tính trình bày SVG `width="6.2"` (specificity `0`), kéo phồng mỗi `<rect class="ws2812-pixel">` ra bằng 100% chiều rộng `viewBox` của `<svg>` (~600 đơn vị SVG).
- Hệ quả: `getBoundingClientRect()` của `<g class="wb2d-part">` chứa `ws2812` bị kéo dài hàng trăm px về phía phải vượt khỏi thẻ và khỏi khung nhìn 1366×768; khi `select_part_2d_mouse` click tâm `(cx, cy)` của thẻ `ws2812` thì chuột bấm ra ngoài thẻ nên không kích hoạt handler chọn/mở Inspector (trong khi `ds18b20` không có `.ws2812-pixel` nên `P3-2` vẫn pass bình thường).

### Đã sửa
- `web-ui/styles.css`: giới hạn rule lưới HTML sang `.ws2812-grid .ws2812-pixel` và `.ws2812-grid .ws2812-pixel.is-lit` để không ghi đè kích thước hình học SVG của `<rect class="ws2812-pixel">` trong mặt bàn 2D.
- Không cần sửa test (`test_p3_onewire_neopixel.py` click tâm thẻ 2D hoàn toàn hợp lệ; sau khi bỏ ghi đè CSS, tâm thẻ nằm đúng giữa thân thẻ `96 × 52` và mọi click vào thân thẻ lẫn ô `.ws2812-pixel` đều nổi bọt lên `<g class="wb2d-part">` mở Inspector).

### Kiểm tra sau sửa vòng 2 (không chạy test UI)
- Rà soát `web-ui/styles.css` (không còn rule nào khác ảnh hưởng hình học SVG `.wb2d-part`) và kiểm tra cân bằng dấu ngoặc CSS + `node --check` các tệp JS liên quan: **PASS**.


