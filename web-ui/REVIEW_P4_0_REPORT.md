# Báo cáo hoàn thành P4.0 — Gemini (`web-ui/`)

- **Ngày:** 04/12/2026
- **Hợp đồng đối chiếu:** `PROJECT_SPEC.md` mục 42 (CHỐT v2, 42.2, 42.3, 42.5, 42.8, 42.10) và `coordination/BRIEF_P4_0_GEMINI.md`.
- **Ghi chú tiếp nối commit `74ae6d1`:** Đã kiểm tra phần commit trước trong `web-ui/projectStore.js` (danh mục `version: 9`, helper `parseSlot` / `formatPinFunction` / `findSpiBusForPins` / `computeMcp3008VrefMv` / serializer) và hoàn thiện đầy đủ toàn bộ các phần còn thiếu trên `web-ui/`.

---

## 1. Tệp đã sửa / tạo

### Sửa đổi
1. **`web-ui/projectStore.js`** *(tiếp nối `74ae6d1`)*
   - Hoàn thiện xử lý `shape === "spi"` trong `_deriveSlotOrderFallback`, `_deriveConnectionsFallback`, `addInstance` (tự kế thừa chân SPI đang dùng ở chế độ 1 board), `_removeSlotFromVhal` (xóa khóa `spi` hoàn toàn khi không còn thiết bị SPI; giải phóng `miso` khi chỉ còn `max7219`), `_tryPromoteDraft`, `setInstancePinsBatch`, `setInstancePin`, `setInstanceProp`, và thêm `setSpiBus()`.
   - Chuẩn hóa `getMcp3008VrefMv()` cho `5V`/`VBUS`/`3V3`; cập nhật `setWire()` và `removePowerWire()` để khi đổi/gỡ dây `vref` hoặc `vcc` của `mcp3008` tự đồng bộ `mcp3008.vref_mv` vào `vhal.json` (`affectsVhal: true`).
2. **`web-ui/workbench2d.js`**
   - Thêm hình 2D cho `max7219` (PCB xanh FC-16, 1–4 module 8×8 LED đỏ ghép ngang, module 0 bên trái, header 5 chân `VCC GND DIN CS CLK` bên trái, `DOUT` chỉ vẽ trang trí bên phải; thu nhỏ ô LED khi `count > 2` để 4 module đạt ~138 đơn vị SVG) và `mcp3008` (breakout DIP-16, hàng chân nguồn/SPI bên trái, `CH0..CH7` bên phải).
   - Cập nhật `fitToContent()` dùng kích thước thẻ thật (`_instanceCardMetrics`).
   - Bỏ qua chân `visual_only` khi nối dây và kiểm tra `pinDef.rails` cho chân nguồn (như `vref` chỉ nhận `3V3`/`5V`).
   - Render và diff-update `.max7219-pixel[data-mod][data-row][data-col][data-on]` (bit D7 = cột trái, opacity `0.22 + 0.78 × intensity/15`), vòng đời `compiling` → đen, `stopped` → giữ ảnh.
3. **`web-ui/parts3d.js`**
   - Thêm `buildMax7219()` (~32 × 32 mm/module, 1–4 module ghép ngang, dựng toàn bộ `count × 64` LED bằng **một `THREE.InstancedMesh` duy nhất**, độ sáng theo công thức opacity `0.22 + 0.78 × intensity/15`, hỗ trợ mờ khi engine chưa hỗ trợ).
   - Thêm `buildMcp3008()` (breakout xanh có IC DIP-16, 16 chân cắm, hàng chân nguồn/SPI và hàng `CH0..CH7`, nhãn cập nhật điện áp kênh).
4. **`web-ui/scene3d.js`**
   - Bổ sung trạng thái `max7219` và `mcp3008` vào `_createEmptyHwState()`, truyền `_count` / `_unsupported` khi dựng 3D `max7219`, xử lý sự kiện `max7219`, `mcp3008` và `reset` (`keepMax7219`).
   - Thêm hook **`window.__vhalScene3d.matrixRows(instId)`** trả mảng `count` chuỗi 16 hex chữ thường (mặc định `"0000000000000000"`, sai id → `null`, đồng nhất 2D/3D), đồng thời hỗ trợ `partVisualState(instId)` cho `max7219` và `sensorValues(instId)` cho `mcp3008`.
5. **`web-ui/index.html`**
   - Thêm `#max7219-module` và `#mcp3008-module` trong Virtual Board (được gắn trực tiếp vào Inspector khi chọn linh kiện).
   - Thêm `#bus-filter-device` (`Tất cả thiết bị`, `MAX7219`, `MCP3008`, `(không CS)`) và `id="bus-log-header"` cho Tab Bus.
6. **`web-ui/board.js`**
   - Hiện thực bảng live `MAX7219` (lưới `.max7219-pixel[data-mod][data-row][data-col][data-on]`, `setMax7219`, `clearMax7219`, `keepMax7219` trong `resetOutputs`) và `MCP3008` (8 thanh trượt `input[type="range"][data-adc-ch="0..7"]` bước 10 mV, miền `0..Vref`, 3 nút nhanh `button[data-adc-quick="0|half|max"][data-adc-ch]`, gửi trên `change` và giới hạn ≤ 1 tin/100 ms khi kéo, `setMcp3008Vref` kẹp thanh trượt và gửi lại khi Vref giảm, `setMcp3008Input(..., { sparse: true })` đưa mọi kênh vắng về 0 khi nhận `input_state.mcp3008 = {}`).
   - Hỗ trợ `applyWiring`, `applyFeatureSupport` (`max7219`/`mcp3008`), `syncDraftP3`, `getCurrentSensorEvents`.
7. **`web-ui/wiring.js`**
   - Thêm biểu tượng thư viện cho `max7219` & `mcp3008`, tự động nối dây SPI trong `_autoWireDraft`, loại chân `visual_only` khỏi danh sách chân tín hiệu, hiển thị nhãn chân SPI qua `formatPinFunction(..., { preferredKind: "spi" })`, gắn `data-max7219-count` cho `<select>` prop `count`, tô đỏ lỗi `spi_pin_role` / `spi_bus_mismatch` / `spi_cs_shared` và ghi chú bus SPI dùng chung.
8. **`web-ui/app.js`**
   - Inspector: gắn `<select data-max7219-count>`, loại chân `visual_only`, thêm bộ chọn Bus SPI (cho board có nhiều bus trong `spis`), tô đỏ lỗi `spi_pin_role` / `spi_bus_mismatch` / `spi_cs_shared`, tôn trọng `pp.rails` ở mục Dây nguồn và gọi `board.setMcp3008Vref(..., { clampAndSend: true })` khi đổi lưới `vref`/`vcc` của MCP3008, gắn live controls của `max7219` & `mcp3008`.
   - WS & vòng đời: xử lý tin `max7219`, `mcp3008`, `input_state.mcp3008`, giữ ảnh `max7219` khi `stopped`, xóa về đen khi `compiling` hoặc đổi board.
   - Tab Bus: chế độ 7 cột (`Thời gian | Thiết bị | CS | TX hex | RX hex | Mode | Tần số`) cho bus `spi-*` (giữ nguyên 6 cột cho I2C/CAN/ESP-NOW); `to: null` hiện `(không CS)`; `len` hiện `… (N B)`; `dropped` cộng vào badge `#bus-dropped-badge`; `#bus-filter-device` chỉ hiện khi đang xem `spi-*`; bus `spi-*` chỉ xuất hiện sau `bus_log` đầu tiên; hoạt động thông suốt với `window.__vhalBus.buses()` và `items(id)`.
9. **`web-ui/config.js`**
   - Thêm chức năng `spi` vào `FUNC_LABELS`, `FUNC_SHORT`, `LEGEND_FUNCS`, mở rộng nhận diện tên bus SPI (`SPI*`, `VSPI`, `HSPI`, `FSPI`) và ghi chú cấu hình ngoại vi SPI.
10. **`web-ui/partinfo.js`**
    - Thêm thẻ thông tin F7 cho `max7219` và `mcp3008` (CS active-low, mode 0–3 và hỗ trợ mode 0/3 MSB-first, nối chuỗi `DOUT→DIN` với module 0 nhận từ cuối, Vref và công thức `round(1024 × Vin / Vref)`, ví dụ STM32 HAL & Arduino `SPI.h`, cảnh báo dòng/điện áp).
11. **`web-ui/styles.css`**
    - Thêm CSS bố cục 7 cột `.bus-log-header.is-spi-mode` / `.bus-log-row.is-spi-mode`, màu `.fn-spi` cho H2, giao diện `.max7219-grid` / `.max7219-pixel`, `.mcp3008-quick-btns`, và kiểu chân `.wb2d-inst-pin.is-visual-only` (dùng biến `--u-*`, tương thích 1366×768).

### Tạo mới
12. **`web-ui/tests/test_p4_0_spi.py`**
    - Suite kiểm thử CDP đầy đủ 6 nhóm (`P4-1`..`P4-6`), theo khuôn `test_p3_onewire_neopixel.py` (chuột thật, `TEST_LOCK`, luôn in `SUMMARY`, tự dọn tiến trình & thư mục profile tạm).
13. **`web-ui/REVIEW_P4_0_REPORT.md`** *(tệp báo cáo này)*.

---

## 2. Kiểm tra đã chạy và kết quả

- **Kiểm cú pháp JS (`node --check`)** toàn bộ tệp `.js` trong `web-ui/` (`app.js`, `board.js`, `config.js`, `markdown.js`, `partinfo.js`, `parts3d.js`, `project.js`, `projectStore.js`, `scene3d.js`, `visualparts.js`, `wiring.js`, `workbench2d.js`, `zip.js`): **ĐẠT** (0 lỗi).
- **Kiểm cú pháp Python (`python -m py_compile web-ui/tests/test_p4_0_spi.py`):** **ĐẠT** (`exit 0`).
- **Test UI / CDP (`web-ui/tests/test_p4_0_spi.py` và các test hồi quy):** **Chưa chạy — cần Claude chạy** (tuân thủ quy tắc trong brief và `AGENTS.md` mục 5).

---

## 3. Điểm lệch khỏi brief / hợp đồng và lý do

- Không có điểm lệch so với hợp đồng `PROJECT_SPEC.md` mục 42 (v2) hay `coordination/BRIEF_P4_0_GEMINI.md`.
- Ghi chú thiết kế nhỏ:
  - Ở `formatPinFunction(pin, { preferredKind: "spi" })`, nếu chân đang là CS của thiết bị SPI thì ưu tiên hiển thị `PB6 · CS · max7219`; với `preferredKind` mặc định (tooltip trên board 2D/3D), vai trò CS vẫn đứng đầu và ghép thêm vai trò khác (nếu có) bằng dấu ` / ` để không che mất thông tin I2C/UART trên cùng chân.
  - Trên Inspector khi board có nhiều bus trong `profile.spis`, có thêm dropdown phụ **Bus SPI** giúp chọn nhanh bộ chân bus (trên ESP32 còn ghi trường `bus` tùy chọn khi chọn khác bộ chân mặc định) song song với các dropdown chân riêng `CLK`/`DIN`/`DOUT`/`CS`.

---

## 4. Lỗi thấy ở phần của agent khác (runtime / bridge)

- Đã đọc kiểm tra `c-runtime/project/project.py` (danh mục `max7219`/`mcp3008`, `_resolve_spi`, `issues[].code`, cảnh báo H1 `mcp3008_vref_gt_vdd`) và `bridge/spi.py` (`validate_max7219`, `validate_spi_item`, `SPIState` chuyển `spi_log` → `bus_log` với bus `"spi-<node>-<port>"`): **không phát hiện lỗi hay mâu thuẫn hợp đồng** giữa runtime/bridge và UI.

---

## Vòng R1

- **Đối chiếu:** `coordination/P4_0_FAILS_GEMINI_R1.md` (lỗi `k7`: thanh trượt MCP3008 dùng bàn phím mất bước — đạt 470 thay vì 600 — và trang bận ~1,9 s).

### Nguyên nhân gốc đã xác định
1. **Sự kiện `change` phá giới hạn 100 ms khi dùng bàn phím:** Trong Chromium, mỗi lần nhấn phím mũi tên (`ArrowRight`/`ArrowLeft`/…) trên `<input type="range">` phát tuần tự `keydown` → `input` → **`change`** → `keyup`. Handler `change` trước đây gọi `_scheduleMcp3008Send({ immediate: true })` và xóa `_mcp3008ActiveDragCh`, khiến 60 lần nhấn phím trong ~2 s gửi tới 60 tin WS `mcp3008` liên tiếp (mỗi 33 ms) thay vì ≤ 1 tin/100 ms.
2. **`input_state` cũ kéo lùi thanh trượt giữa chừng:** Bridge phát lại `input_state` sau mỗi tin `mcp3008`. Do `_mcp3008ActiveDragCh` chỉ đặt ở `pointerdown` (và bị xóa ở `change`), các gói `input_state` đến trễ ghi đè giá trị cũ lên `mcp3008State`, thanh trượt và `scene3d`, làm mất bước (470 thay vì 600).
3. **Trang bận / nghẽn luồng chính (~1,9 s):**
   - Mỗi lần `input`/`change` đều cập nhật toàn bộ 8 kênh DOM (`_renderMcp3008Display`) và gọi `_notifyVisual` trực tiếp (không gộp khung hình).
   - Đồng thời, ở `app.js`, mỗi gói `bus_log` SPI trong lúc chạy firmware đều gọi `syncBusControlsOptions()` (duyệt lại toàn bộ `rec.items` tối đa 2000 mục + dựng lại `<select>`) và `renderBusLog()` đồng bộ (xóa trắng và dựng lại tối đa 2000 dòng × 7 cột DOM + cưỡng bức layout `scrollHeight` ngay cả khi luồng `bus_log` tới dồn dập hoặc tab Bus đang ẩn).

### Tệp đã sửa
1. **`web-ui/board.js`**
   - Theo dõi điều khiển phím (`keydown`/`keyup`/`blur` với các phím điều hướng `Arrow*`/`Home`/`End`/`PageUp`/`PageDown`) kết hợp `_mcp3008ActiveDragCh`, `_mcp3008PointerDragCh`, `_mcp3008KeyNavCh` và `_mcp3008PendingAck[0..7]`.
   - Khi `change` phát sinh từ phím điều hướng đang focus, giữ nguyên giới hạn gửi ≤ 1 tin/100 ms (`immediate: false`) và giữ khóa kênh cho đến khi tin cuối đã gửi và bridge báo lại đúng giá trị đó (đảm bảo vẫn tự mở khóa khi offline, khi `force: true`, hoặc khi nhận reset rỗng `input_state.mcp3008 = {}` ở trạng thái rảnh).
   - Sửa `_scheduleMcp3008Send` kiểm tra lại `elapsed >= 100` trong callback hẹn giờ để chống lệch hẹn giờ sớm; tách `_renderMcp3008Channel(ch)` chỉ cập nhật nhãn đúng kênh đang đổi và `_scheduleMcp3008Visual()` gộp `_notifyVisual` theo `requestAnimationFrame`.
2. **`web-ui/app.js`**
   - Bảo vệ kênh MCP3008 đang thao tác khi đồng bộ `status.input_state`, `mcp3008`, và `input_state` sang `scene3d` (dùng `board.mcp3008State` cho board đang hoạt động để `input_state` cũ không ghi đè `scene3d`).
   - Tối ưu `ingestBusLog` / `syncBusControlsOptions` / `renderBusLog`: lưu tập `rec.nodeIds` tăng dần + đệm chữ ký `dataset.sig` cho `#bus-select`/`#bus-filter-node`, gộp dựng lại bảng Tab Bus qua `scheduleBusLogRender()` (rAF giới hạn 100 ms, bỏ qua dựng DOM dòng khi tab Bus ẩn), và giới hạn hiển thị tối đa `MAX_BUS_RENDER_ROWS = 250` dòng gần nhất trong DOM (vẫn giữ đủ 2000 mục trong `window.__vhalBus.items(id)` và bộ lọc).
3. **`web-ui/scene3d.js`**
   - Bỏ qua cập nhật 3D / `requestRender()` trong `case "mcp3008"` nếu giá trị 8 kênh không đổi.
4. **`web-ui/tests/test_p4_0_spi.py`**
   - Thêm ca **`P4-7`** (giữ nguyên toàn bộ 6 ca `P4-1`..`P4-6`): chọn MCP3008, mở Tab Bus `spi-main-SPI1`, click đầu trái thanh `CH1`, nhấn `ArrowRight` 60 lần cách nhau 33 ms trong lúc chèn các gói `input_state` cũ và `bus_log` SPI xen kẽ; kiểm tra giá trị cuối = `600`, `sensorValues.ch1 == 600`, tin WS cuối có `ch1: 600`, giới hạn tốc độ ≤ 1 tin/100 ms, thời gian phản hồi JS `< 0,5 s`, và sau khi nhận echo khớp `600` thì mở khóa cho cập nhật ngoài bình thường.

### Kiểm tra đã chạy và kết quả
- **`node --check`:** `web-ui/board.js`, `web-ui/app.js`, `web-ui/scene3d.js` → **ĐẠT** (`ALL_JS_OK`, 0 lỗi cú pháp).
- **Test UI / CDP (`web-ui/tests/test_p4_0_spi.py` và `coordination/p4_0_accept_final.py`):** **Chưa chạy — cần Claude chạy** (theo đúng chỉ dẫn vòng R1 và `AGENTS.md` mục 5).

### Điểm lệch / lỗi ở phần agent khác
- Không có điểm lệch so với brief hay hợp đồng `PROJECT_SPEC.md` §42.
- Không phát hiện lỗi mới ở phần runtime/bridge.


---

## Vòng R2

- **Đối chiếu:** `coordination/P4_0_FAILS_GEMINI_R2.md`
  1. **Lỗi 1 — `P4-7` (`web-ui/tests/test_p4_0_spi.py`):** CH1 dừng ở `560` thay vì `600` sau 60× `ArrowRight` xen kẽ `input_state` cũ.
  2. **Lỗi 2 — `G3-2` (`web-ui/tests/test_g3_bus.py`):** Tab Bus Pause flaky (`1/2` lần fail: `paused=154/163, afterClear=9`).

### Nguyên nhân gốc đã xác định
1. **Lỗi 1 (`P4-7`, CH1 dừng ở `560` thay vì `600`):**
   - Khi nhấn 60× `ArrowRight` cách nhau 33 ms, tại mỗi bước thứ 4 (`step_idx % 4 == 0`, ~132 ms ≥ ngưỡng 100 ms), `_flushMcp3008Send()` gửi ngay giá trị hiện tại `V` (`hasUnsent` về `false`), `keyup` xóa `_mcp3008KeyNavCh = null`, và bridge thật lập tức echo `input_state` với `ch1: V` (~1–2 ms sau).
   - Ở `setMcp3008Input`, nhánh `if (ackAlive && clamped === ack.val)` đã mở khóa `_mcp3008PendingAck[ch]` và `_mcp3008ActiveDragCh` **mà không kiểm tra thao tác phím có thực sự kết thúc chưa**. Chỉ vài ms sau, gói `input_state` cũ lùi `40 mV` (`V - 40`, ở bước cuối `600 -> 560`) đi qua toàn bộ điều kiện bảo vệ và kéo lùi thanh trượt.
   - Ngoài ra, `_flushMcp3008Send()` trước đây còn xóa sớm `_mcp3008PendingAck[ch]` khi `!changed`, có nguy cơ làm mất cờ chờ echo trước khi bridge phản hồi.
2. **Lỗi 2 (`G3-2`, Tab Bus Pause flaky):**
   - Nút `#btn-bus-pause` khi chuyển sang trạng thái Pause chưa hủy timer/rAF dựng bảng đã xếp lịch sẵn (`cancelScheduledBusLogRender()`), và callback trong `scheduleBusLogRender()` (`runRaf` / `requestAnimationFrame`) chưa kiểm tra lại `if (busPaused) return;`, nên một lượt vẽ đã lên lịch *trước* khi bấm Pause vẫn chạy *sau* khi Pause và thêm dòng mới vào DOM.
   - `renderBusLog()` cập nhật `busRenderLastMs`/`busRenderDirty`/header/`#bus-dropped-badge` trước khi kiểm tra `if (busPaused && !force) return;`.
   - `ingestBusLog()` vẫn gọi `syncBusControlsOptions()` khi đang Pause, và bất kỳ thao tác bộ lọc/chọn bus nào khi Pause lại gọi `renderBusLog({ force: true })` đọc trực tiếp từ `busLogsByBus` đang tăng dần thay vì ảnh chụp tại thời điểm bấm Pause.
   - `.bus-toolbar` thiếu `flex-shrink: 0` và `.bus-toolbar-right` còn cho phép xuống dòng (`flex-wrap`), dễ gây xô lệch vị trí nút `#btn-bus-pause` khi badge số mục đổi độ rộng trong lúc `bus_log` đổ về dày.

### Tệp đã sửa
1. **`web-ui/board.js`**
   - Chuyển `_mcp3008LastKeyAt` thành mảng theo từng kênh (`new Array(8).fill(0)`).
   - Bổ sung `_isMcp3008ChannelInteracting(ch, now)` (kiểm tra kéo chuột, phím điều hướng đang giữ `_mcp3008KeyNavCh === ch`, hoặc thanh trượt đang focus trong cửa sổ 220 ms sau phím điều hướng gần nhất) và `_hasMcp3008PendingSend(ch)` (kiểm tra lệch `mcp3008State`/`mcp3008SendState`, `tr.timerId !== null`, hoặc lệch giá trị DOM thanh trượt).
   - Sửa `_flushMcp3008Send()`: khi `!changed` chỉ `return;`, không xóa sớm `_mcp3008PendingAck[ch]`.
   - Sửa `_initMcp3008()`: cập nhật `_mcp3008LastKeyAt[ch]` trên `keydown`/`keyup` phím điều hướng, xóa khi bấm nút nhanh / `pointerdown` / `blur`, chỉ đặt `_mcp3008PendingAck[ch]` ở nút nhanh khi giá trị thực sự đổi, và giữ khóa kênh qua `blur`/`change` khi còn tin chưa gửi hoặc chưa được echo.
   - Sửa `setMcp3008Input(rec, { force, sparse })`: khi `force: true` hủy `tr.timerId` và xóa sạch toàn bộ khóa/`_mcp3008LastKeyAt`; khi `interacting || hasPendingSend` bỏ qua hoàn toàn mọi `input_state` của kênh đó (`continue;`, không xóa khóa); khi có `ackAlive` chỉ mở khóa khi đã dừng thao tác, không còn tin chờ gửi, **và** giá trị echo khớp đồng thời giá trị thanh trượt hiện tại, `mcp3008State` và `ack.val`.
   - Đồng bộ `_isMcp3008ChannelControlActive(ch)` và `isSliderDragging()` theo các điều kiện trên.
2. **`web-ui/app.js`**
   - Thêm `busLastRenderedByBus`, `busPausedSnapshot`, và `captureBusPausedSnapshot()`.
   - Khóa `if (busPaused) return;` ở đầu `scheduleBusLogRender()`, trong `runRaf`, và trong callback `requestAnimationFrame`.
   - Đưa `if (busPaused && !force) return;` lên ngay đầu `renderBusLog()`; khi đang Pause và có `busPausedSnapshot`, mọi lượt vẽ cưỡng bức do người dùng đổi bộ lọc/bus chỉ đọc từ `busPausedSnapshot` (được chụp đúng từ dữ liệu lần vẽ cuối `busLastRenderedByBus`, không kéo thêm mục mới đến sau khi Pause).
   - Trong `ingestBusLog()`: vẫn lưu đệm vào `busLogsByBus`, nhưng `return` ngay khi `busPaused` (không gọi `syncBusControlsOptions()` hay `scheduleBusLogRender()`).
   - Trong handler `#btn-bus-pause`: khi bật Pause gọi `cancelScheduledBusLogRender()` và `captureBusPausedSnapshot()`; khi Resume xóa `busPausedSnapshot = null`, gọi `syncBusControlsOptions()` và `renderBusLog({ force: true })`.
   - Dọn `busPausedSnapshot` và `busLastRenderedByBus` trong `clearBusLog()` và `resetBusLogs()`.
3. **`web-ui/styles.css`**
   - Thêm `flex-shrink: 0` cho `.bus-toolbar`, `flex-wrap: nowrap; flex-shrink: 0` cho `.bus-toolbar-right`, `font-variant-numeric: tabular-nums; white-space: nowrap` cho `#bus-stats-badge`, và `flex-shrink: 0; white-space: nowrap` cho `#btn-bus-pause, #btn-bus-clear`.
4. **`web-ui/tests/test_p4_0_spi.py`**
   - Giữ nguyên hoàn toàn ca `P4-7` (không nới tiêu chí).
   - Bổ sung kiểm tra đóng băng Tab Bus khi Pause trong `P4-4`: gửi `bus_log` ngay trước khi bấm `#btn-bus-pause` (tạo rAF/timer đang chờ), gửi thêm 3 gói `bus_log` khi đang Pause, đợi 0,25 s kiểm tra số dòng DOM giữ nguyên tuyệt đối, sửa `#bus-filter-addr` khi đang Pause chỉ lọc trên ảnh chụp đã đóng băng (không lộ dòng mới), và bấm Resume kiểm tra hiển thị đủ cả 5 dòng.

### Kiểm tra đã chạy và kết quả
- **`node --check`:** `web-ui/board.js`, `web-ui/app.js` → **ĐẠT** (`NODE_CHECK_OK`, 0 lỗi cú pháp).
- **Test UI / CDP (`web-ui/tests/test_p4_0_spi.py`, `web-ui/tests/test_g3_bus.py`, `coordination/p4_0_accept_final.py`):** **Chưa chạy — cần Claude chạy** (theo đúng chỉ dẫn vòng R2 và `AGENTS.md` mục 5).

### Điểm lệch / lỗi ở phần agent khác
- Không có điểm lệch so với brief hay hợp đồng `PROJECT_SPEC.md` §42.
- Không phát hiện lỗi ở phần runtime/bridge.
