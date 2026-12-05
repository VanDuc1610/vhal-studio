# Góp ý hợp đồng Giai đoạn P4a — Màn TFT SPI (ST7735, ST7789, ILI9341) & Cảm ứng XPT2046 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 43 (v1, 05/12/2026; nền mục 42 P4.0) đối chiếu với mã nguồn hiện tại của `web-ui/` (`workbench2d.js`, `scene3d.js`, `parts3d.js`, `projectStore.js`, `app.js`, `wiring.js`, `styles.css`, `index.html`). Không sửa mã nguồn, không chạy git; tổ chức theo 3 nhóm **Đồng ý**, **Đề nghị đổi / làm rõ**, **Rủi ro**, kèm trả lời trực tiếp tất cả các mục đánh dấu **[hỏi]**.

---

## 1. Đồng ý

1. **Tách `xpt2046` thành part riêng dùng chung bus SPI (§43.1, §43.2):** Hợp lý với phần cứng thật (có `CS` và `IRQ` riêng), tránh nhồi 14 chân vào một thẻ duy nhất và giữ đúng mô hình bus SPI nhiều thiết bị của P4.0.
2. **Định dạng khung `tft` theo vùng bẩn `rects` RGB565 little-endian + base64 (§43.4):** Phù hợp để vẽ từng phần không vẽ lại toàn khung; trần 20 khung/giây ở bridge + gộp hình chữ nhật bao và snapshot khi kết nối lại khớp hoàn toàn luồng `max7219`/`ws2812` hiện có.
3. **Vòng đời Stop giữ ảnh cuối, Run mới xóa đen, không cache `touch` khi Stop (§43.4, §43.5):** Tự nhiên cho học viên quan sát ảnh sau khi dừng và nhất quán với §42.5.
4. **Dùng chung 1 `<canvas>` giữa 2D và `THREE.CanvasTexture` 3D (§43.9):** Khớp mô hình `#oled-canvas` / `#lcd-canvas` ở `parts3d.js` L626–650 nhưng cần tách nguồn canvas theo từng `node` / `instId` (xem mục 2.1).
5. **Độ tối 85 % khi tắt đèn nền `bl = 0` (§43.9):** Giúp phân biệt trực quan giữa "màn đang chạy nhưng tắt đèn nền" (vẫn thấy mờ 15 %) với "DISPOFF / sleep" (đen 100 %).
6. **Không đổi byte dự án v9 (§43.2, §43.10):** Giữ quy ước bỏ qua khóa `tft`/`xpt2046` trong `vhal.json` khi không lắp (khớp `F6_OMIT_WHEN_EMPTY_KEYS` ở `projectStore.js` L1478 và `getWiringObject` L3552).

---

## 2. Đề nghị đổi / làm rõ trước khi chốt hợp đồng

### 2.1. Vẽ canvas RGB565 2D/3D & Giao thức khung `tft` (§43.3, §43.4, §43.9)

1. **Sửa quy tắc `rects: []` khi đổi `INV` hoặc `MADCTL` (§43.4):**
   - Dự thảo §43.4 ghi: *"Đổi `on`/`bl`/INV/MADCTL mà không đổi pixel → tin có `rects: []`"*.
   - **Vấn đề:** Bản tin `tft` không mang cờ `inv` hay `madctl`; UI chỉ nhận pixel đã qua `INV`/`MADCTL` từ runtime. Nếu đổi `INVON`/`INVOFF` hoặc `MADCTL` mà chỉ gửi `rects: []`, UI không thể tự đảo màu hay xoay lại nội dung cũ.
   - **Đề nghị đổi:** Chỉ gửi `rects: []` khi đổi **`on`** hoặc **`bl`**. Khi đổi **`INV`** hoặc **`MADCTL`**, runtime/bridge đánh dấu bẩn toàn khung và gửi 1 rect phủ toàn màn.
2. **Chốt hành vi giữ buffer khi `on: false` → `on: true` với `rects: []`:**
   - Khi nhận `on: false, rects: []`, UI **giữ nguyên** buffer RGB565 nội bộ và chỉ phủ màn đen 100 % lên lớp hiển thị (để khi firmware gửi `DISPON` → `on: true, rects: []`, ảnh cũ hiện lại ngay đúng như chip thật).
3. **Chốt công thức giải nén RGB565 → RGB888 & chuẩn đèn nền `bl`:**
   - Little-endian u16 `v = lo | (hi << 8)`: `r5 = (v >> 11) & 0x1F`, `g6 = (v >> 5) & 0x3F`, `b5 = v & 0x1F`; nhân rộng bit chuẩn `r8 = (r5 << 3) | (r5 >> 2)`, `g8 = (g6 << 2) | (g6 >> 4)`, `b8 = (b5 << 3) | (b5 >> 2)` (đảm bảo `0xFFFF → ffffff`, `0xF800 → ff0000`, `0x07E0 → 00ff00`, `0x001F → 0000ff`).
   - Đèn nền PWM `bl` (`0..255`): nội suy tuyến tính độ sáng `0.15 + 0.85 * (bl / 255)` (tức lớp phủ đen có `opacity = (1 - bl / 255) * 0.85` trong 2D; `screenMat.color.setScalar(0.15 + 0.85 * bl / 255)` trong 3D). Không ghi đè giá trị pixel gốc trong canvas để không phải vẽ lại 76.800 pixel khi PWM `bl` đổi.
4. **Bổ sung trường `"node"` tùy chọn cho tin `tft` ra từ bridge (§43.4, §43.5):**
   - Ví dụ JSON §43.4 chưa ghi `"node"` ở tin `tft` (chỉ ghi ở `touch`). Cần chốt bridge luôn gắn `"node"` vào tin `tft` và snapshot khi reconnect (giống `max7219` ở §42.5) để chạy đúng chế độ nhiều board (G1).
5. **Làm rõ kiến trúc `<canvas>` bền vững trong SVG 2D + 3D:**
   - `workbench2d.js` dựng lại toàn bộ cây SVG mỗi khi `render()` (kéo dây, chọn thẻ, đổi thuộc tính). UI cần giữ **1 `<canvas>` bền vững theo `instId`/`node`** (không tạo mới khi 2D rebuild) rồi gắn vào `<foreignObject>` trong 2D và dùng chung cho `THREE.CanvasTexture` ở 3D. Khi đổi `st7789.variant` làm đổi `w × h`, bắt buộc tạo mới `CanvasTexture` + `dispose()` texture cũ vì WebGL không tự resize texture.

### 2.2. Chạm bằng chuột trong 2D và 3D (§43.2, §43.4, §43.9)

1. **Làm rõ câu *"UI tự đổi từ chỗ click trên ảnh đã xoay"* (§43.4):**
   - Trong thực tế phần cứng, XPT2046 gắn cố định lên mặt kính nên **không biết `MADCTL`**; runtime đã xoay ảnh theo `MADCTL` vào khung `w × h` gốc của panel.
   - Phép xoay duy nhất UI cần quy đổi ngược là **phép xoay vật lý của thẻ TFT trên bàn mạch** (`inst.rot` = `0°/90°/180°/270°` khi người dùng bấm `↻ Xoay 90°`, và góc nhìn camera 3D):
     - **3D:** Raycast lên mesh màn hình (`PlaneGeometry`) và đọc trực tiếp **`hit.uv`** → `x = clamp(floor(uv.x * w), 0, w - 1)`, `y = clamp(floor((1 - uv.y) * h), 0, h - 1)`. `hit.uv` tự động bất biến với `inst.rot` và camera.
     - **2D:** Không dùng `canvas.getBoundingClientRect()` trực tiếp khi `inst.rot !== 0` (vì AABB bị đảo trục); phải đổi qua ma trận nghịch đảo cục bộ (`getScreenCTM().inverse()` hoặc `_clientToSvg` + `rotate(-rot)`) về tọa độ cục bộ vùng kính màn hình rồi ánh xạ sang `0..w-1, 0..h-1`.
   - **Đề nghị viết rõ lại câu này trong §43.4** để tránh hiểu nhầm thành UI phải đảo ngược `MADCTL`.
2. **Chốt quan hệ tương tác giữa mặt màn TFT và part `xpt2046` + tránh xung đột kéo thẻ / xoay camera:**
   - Người dùng chạm lên **mặt kính của thẻ TFT** (cùng node có `xpt2046`), không phải lên thẻ breakout XPT2046.
   - **Khi node có `xpt2046` và đang chạy (`running`)** (không trong chế độ nối dây):
     - **2D (`workbench2d.js` L2698):** `pointerdown` trên vùng kính màn hình gọi `stopPropagation()` để vào chế độ chạm cảm ứng (không khởi động kéo thẻ `dragState`); kéo di chuyển thẻ TFT vẫn thực hiện bằng **viền PCB / tiêu đề thẻ**.
     - **3D (`scene3d.js` L4077, L5498):** Mặt màn hình đăng ký vào `subInteractHitMeshes` (`subKind: "tftScreen"`). Khi nhấn trúng, tạm khóa `this.controls.enabled = false` để kéo ngón tay không xoay camera `OrbitControls`; kéo di chuyển module thực hiện qua viền PCB (`instBody`).
   - **Khi chưa gắn `xpt2046` hoặc đang `stopped`:** Click/kéo mặt TFT hoạt động như chọn/di chuyển thẻ bình thường để học viên dễ mở Inspector và sắp xếp bàn mạch. *(Ghi chú: nếu test muốn chạm thử ngay cả khi `stopped`, cần chốt ngược lại — nhưng khuyến nghị chỉ kích hoạt chạm khi đang `running` hoặc có nút/chỉ báo rõ ở viền PCB).*
3. **Chốt biên sự kiện `touch` & tránh kẹt trạng thái chạm:**
   - Tin `pressed: true` (ở `pointerdown`) và `pressed: false` (ở `pointerup`, rời khỏi mặt màn, `pointercancel`, `blur`, đổi 2D↔3D, hoặc bấm Stop) **luôn gửi ngay lập tức (không bị throttle 30 ms nuốt mất)**.
   - Trong lúc kéo: throttle `≤ 1 tin / 30 ms` và **bỏ qua nếu `(x, y)` không đổi**.
   - Khi gửi `pressed: false`, luôn gửi kèm `(x, y)` nguyên hợp lệ cuối cùng trong `0..w-1, 0..h-1` để qua validator của bridge.
   - Trường hợp có `xpt2046` nhưng **chưa đặt TFT** trên node: chốt bridge/runtime dùng kích thước mặc định `240×320` (hoặc không cho chạm khi chưa có TFT).

### 2.3. Inspector, Danh mục v10 & Đấu dây (§43.2, §43.6, §43.9)

1. **Giải quyết mâu thuẫn chân `bl` (vừa là GPIO vừa là lưới nguồn) và `bl_mode` (§43.2):**
   - Dự thảo §43.2 dòng 4792 ghi *"`bl` vắng = nối lưới nguồn, luôn sáng"*, nhưng dòng 4794 lại ghi *"`bl_mode` là `'gpio'`, `'rail'` hoặc `'none'`"*. Hiện tại trong `app.js` (L10980 vs L11158), chân tín hiệu (`!p.power`) và chân nguồn (`p.power`) nằm ở **hai mục tách biệt** và lưu ở **hai tệp khác nhau** (`vhal.json` vs `scene.wires`).
   - **Đề nghị chốt một trong hai hướng (khuyến nghị Hướng A):**
     - **Hướng A (gọn nhất):** Trong `/api/parts` v10, khai báo `bl` là chân tín hiệu tùy chọn có thêm cờ `allow_rails: ["3V3", "5V"]`. Inspector & Đấu dây render **1 `<select data-inspector-pin="bl">` duy nhất** gồm 2 `<optgroup>`: `Lưới nguồn (3V3 / 5V — luôn sáng)` và `Chân MCU (GPIO / PWM)`. Khi chọn `3V3`/`5V` thì UI xóa `vhal.spi.tft.bl` và ghi dây rail vào `scene.wires` (`bl_mode = "rail"`); khi chọn GPIO thì xóa dây rail và ghi `vhal.spi.tft.bl = "<PIN>"` (`bl_mode = "gpio"`); khi để trống `""` thì `bl_mode = "none"` nhưng cần chốt rõ `"none"` là **tắt đèn (`bl = 0`)** hay **giả định luôn sáng (`bl = 255`)**! Khuyến nghị: để trống = giả định luôn sáng `255` (để học viên mới đặt TFT không gặp màn tối đen khó hiểu), hoặc "Tự nối tín hiệu" tự nối `bl` vào `3V3`.
     - **Hướng B:** Cho phép `vhal.json.spi.tft.bl` nhận cả `"3V3"`/`"5V"`/`"GND"` lẫn tên chân GPIO; vắng = luôn sáng.
2. **Tách `feature` theo từng chip TFT thay vì gộp chung `"tft"` (§43.2 vs §43.6):**
   - **Phát hiện xung đột thực tế trong `web-ui/projectStore.js` L7266:** `getUnsupportedInstances(engine, profile)` kiểm tra đúng một khóa `part.feature` trong `profile.emulator.features`.
   - Nếu §43.6 chốt QEMU chỉ hỗ trợ `st7735` mà chưa hỗ trợ `st7789`/`ili9341`, nhưng cả 3 part ở §43.2 đều mang chung `feature: "tft"`, UI **không thể** phân biệt để gắn cảnh báo "chưa hỗ trợ trên QEMU" riêng cho `st7789`/`ili9341` mà không hard-code tên part!
   - **Đề nghị đổi:** Đặt `feature` riêng cho từng chip: `"st7735"`, `"st7789"`, `"ili9341"`, `"xpt2046"` (đồng nhất hoàn toàn với `"max7219"`, `"mcp3008"` ở P4.0). Khi đó QEMU ESP32 chỉ liệt kê `"st7735"`, `"xpt2046"` trong `features` là toàn bộ UI (badge 2D/3D, Inspector, cảnh báo chạy) tự hoạt động chính xác mà không cần nhánh đặc biệt.
3. **Chốt khóa nhóm `max: 1` dùng chung cho 3 loại TFT (`spi.tft`):**
   - Hiện `projectStore.js` L2256 (`getEffectivePartMax`, `countWiredForPartOnNode`) đếm theo `part.type`. Để 3 part `st7735`, `st7789`, `ili9341` chia sẻ chung giới hạn `max: 1` và slot `"spi.tft"` mà không hard-code danh sách loại TFT, đề nghị `/api/parts` v10 thêm trường chuẩn (VD `"slot_key": "tft"` hoặc `"key": "spi.tft"`).
4. **Chốt tên `role` trong `/api/parts` v10, `issues[]`, và nhãn chân `formatPinFunction()`:**
   - Khẳng định tên `role` cho TFT: `sck`, `mosi`, `miso` (chỉ ILI9341, `optional: true`), `cs`, `dc`, `rst` (`optional: true`), `bl` (`optional: true`), `vcc`, `gnd`. Cho XPT2046: `sck`, `mosi`, `miso` (nhãn `T_CLK`, `T_DIN`, `T_DO`), `cs`, `irq` (`optional: true`), `vcc`, `gnd`.
   - Xác nhận `spi.miso` trong `vhal.json` là **tùy chọn** khi node chỉ có TFT không nối `miso` (như MAX7219 ở §42.3), chỉ bắt buộc khi có `xpt2046`, `mcp3008`, hoặc nối `miso` của `ili9341`.
   - Chốt `issues[]` cho 2 mã mới: `tft_dc_missing` (`slot: "spi.tft"`, `role: "dc"`), `tft_pin_shared` (`slot: "spi.tft"`, `role: "dc" | "rst" | "bl" | "cs"`) để Inspector/Đấu dây tự tô đỏ đúng dropdown (`app.js` L10981, `wiring.js` L2023).
   - Mở rộng nhãn `formatPinFunction()` (§43.9) cho đủ các chân phụ: `PB6 · CS · ili9341`, `PA8 · DC · ili9341`, `PA9 · RST · ili9341`, `PC7 · BL · ili9341`, `PB5 · CS · xpt2046`, `PB4 · IRQ · xpt2046`.
   - Chốt `st7789.variant` luôn ghi vào `vhal.json.spi.tft.variant` (kể cả giá trị mặc định `"240x240"`) hay lược bỏ khi mặc định để tránh lệch diff khi mở/lưu dự án.

### 2.4. Tab Bus & Trường `dc` (§43.4, §43.5)

1. **Ghép `dc` vào cột `Thiết bị` (không thêm cột thứ 8) — xem trả lời chi tiết ở mục 4.4.**
2. **Bổ sung yêu cầu ở §43.5 (Bridge):** Ghi rõ bridge chuyển nguyên trường tùy chọn `dc` (`"cmd" | "data" | "mixed"`) vào từng mục của `bus_log`, và trường `to` / `dev` của TFT dùng **tên chip cụ thể** (`"st7735"`, `"st7789"`, `"ili9341"`) chứ không dùng chuỗi chung `"tft"`.
3. **Sinh động bộ lọc `#bus-filter-device` (`index.html` L633):** Hiện `#bus-filter-device` đang hard-code chỉ 2 thiết bị `max7219` và `mcp3008`. UI sẽ chuyển sang tự cập nhật các option thiết bị từ `wiring.spi` + dữ liệu `bus_log` thực tế (thêm `st7735`/`st7789`/`ili9341`/`xpt2046`), đồng thời cho phép ô `#bus-filter-addr` (`app.js` L2045) tìm kiếm cả từ khóa `cmd`, `data`, `mixed`.

### 2.5. Hook test & Selector DOM chuẩn (§43.9, §43.10)

1. **Bổ sung hook tọa độ màn hình theo pixel để test chuột thật 2D & 3D không phải đoán offset:**
   - Hiện `window.__vhalScene3d.screenPos({ inst })` (`scene3d.js` L7714) chỉ trả tâm cả module, không đủ để click chính xác vào 1 trong 4 ô màu ở ví dụ `18_p4a_tft_touch` trên 3D (hay trên thẻ 2D bị xoay/zoom).
   - **Đề nghị thêm:** `window.__vhalScene3d.tftScreenPos(instId, x, y)` (hoặc mở rộng `screenPos({ tftPixel: [instId, x, y] })`) → trả `{ x, y, visible }` là tọa độ viewport `(clientX, clientY)` của đúng pixel `(x, y)` trên màn TFT, hoạt động đồng nhất ở **cả 2D và 3D** (trong 3D có kiểm tra raycast không bị che).
2. **Chốt chi tiết giá trị trả về của 2 hook đã nêu trong §43.9:**
   - `window.__vhalScene3d.tftPixel(instId, x, y)`:
     - Hoạt động ở **cả 2D và 3D**; trả chuỗi **6 ký tự hex chữ thường `"rrggbb"`** (không dấu `#`, khớp `ws2812Pixels`).
     - Tính từ **pixel gốc RGB565** (sau `on`/`INV`/`BGR`, **không** nhân tối theo `bl`) để test so màu không bị sai lệch bởi độ sáng đèn nền.
     - Trả `"000000"` khi chưa nhận khung nào hoặc khi `on === false`; trả `null` nếu `instId` sai / không phải TFT / `(x, y)` ngoài miền `0..w-1, 0..h-1`.
   - `window.__vhalScene3d.tftInfo(instId)`:
     - Trả `{ w, h, on, bl, frames }` (mặc định trước khi có khung: `{ w, h, on: false, bl: 255, frames: 0 }`, reset `frames = 0` khi `compiling`/Run mới; sai `instId` trả `null`).
3. **Chốt Selector DOM cho CDP:**
   - `canvas[data-tft-inst="<instId>"]` (kèm `data-tft-w`, `data-tft-h`, `data-tft-type`): đề nghị **luôn giữ tồn tại trong DOM** (ở 2D gắn trong thẻ 2D; ở 3D gắn trong vùng ẩn/offscreen hoặc bộ đệm chung) để `querySelector('canvas[data-tft-inst]')` không bị `null` khi chuyển sang 3D.
   - Chọn biến thể ST7789: `select[data-tft-variant]` (cùng `data-inspector-prop="variant"`).
   - Chấm chạm: `.tft-touch-dot[data-tft-inst]` (hoặc thuộc tính `data-touch-active="0|1"`).
   - Chân DC/RST/BL: `select[data-inspector-pin="dc"|"rst"|"bl"]`.

### 2.6. Hiệu năng & Bố cục `1366×768` (§43.9, §43.10 tiêu chí 6)

1. **Chiến lược giải mã & vẽ đạt tiêu chí 60 s vẽ liên tục, độ trễ click < 100 ms:**
   - Dùng **bảng tra cứu tính sẵn `LUT_RGB565_U32 = new Uint32Array(65536)`** (tốn đúng 256 KB RAM một lần duy nhất) ghi thẳng vào `Uint32Array(fullImageData.data.buffer)` theo từng `rect` → giải mã cả khung `240×320` (76.800 pixel) chỉ mất `< 0,5 ms` và **0 cấp phát rác GC**.
   - Dùng `ctx.putImageData(fullImageData, 0, 0, rx, ry, rw, rh)` (dirty rect) để tránh tạo mới `ImageData` mỗi gói tin.
   - **Gom cập nhật theo `requestAnimationFrame`:** nếu nhiều tin `tft` tới giữa 2 nhịp rAF, ghi pixel vào buffer trước nhưng chỉ gọi `putImageData` (gộp vùng bẩn) và đặt `CanvasTexture.needsUpdate = true` tối đa 1 lần mỗi nhịp rAF.
   - **Tắt mipmap WebGL (bắt buộc):** đặt `screenTex.generateMipmaps = false; screenTex.minFilter = THREE.LinearFilter; screenTex.magFilter = THREE.NearestFilter;` và chỉ upload texture khi `mode === "3d"` (khi chuyển 2D → 3D thì set `needsUpdate = true` một lần).
2. **Kích thước thẻ 2D/3D ở `1366×768`:**
   - Ở `1366×768` (vùng bàn mạch 2D rộng `~740–766 px`, `viewBox.w ≥ 480`), đề xuất kích thước thẻ 2D đúng tỷ lệ mà vẫn vừa vặn cạnh Nucleo F446 + XPT2046:
     - `st7735` (`128×160`): màn `~52×65`, thẻ `~88×92` SVG-unit.
     - `st7789 240x240`: màn `~68×68`, thẻ `~104×94`.
     - `st7789 135x240`: màn `~45×80`, thẻ `~84×106`.
     - `st7789 240x320` / `ili9341` (`240×320`): màn `~66×88`, thẻ `~102×114` (tương đương ~`102×136 px` trên màn hình ở zoom chuẩn, mỗi ô trong 4 ô màu rộng ~`50×68 px` dễ bấm chuột thật).
     - `xpt2046`: thẻ gọn `~88×72` SVG-unit.
   - Không nhân đôi thêm một `<canvas>` TFT thứ hai trong bảng mạch ảo bên ngăn phải (340 px) để tránh tốn diện tích `1366×768` và tránh vẽ lặp.

---

## 3. Rủi ro cần lưu ý sớm

1. **Rủi ro hiệu năng trên headless Chromium / SwiftShader (CDP test tiêu chí 60 s):**
   - Trong môi trường test tự động không có GPU rời (SwiftShader), upload `CanvasTexture` 3D `240×320` ở 20 fps kết hợp tạo mipmap hoặc mở song song **Tab Bus** (200 mục `spi_log`/giây) có thể đẩy thời gian khung lên > 50–80 ms, sát ngưỡng trễ click 100 ms.
   - **Giảm thiểu:** Tắt mipmap bắt buộc, gom bẩn theo rAF, bỏ render WebGL khi ở 2D, giữ throttle Tab Bus 100 ms và chỉ render khi Tab Bus hiển thị (`busLogList.offsetParent !== null`, `app.js` L2136).
2. **Rủi ro `<foreignObject>` chứa `<canvas>` trong SVG 2D (`workbench2d.js`):**
   - Trên Chromium, `<foreignObject>` nằm trong `<g transform="translate(...) rotate(...)">` đôi khi bị mờ nếu thiếu `image-rendering: pixelated` và lệch hit-test nếu dùng `getBoundingClientRect()` khi thẻ đã xoay 90°/180°/270°. Cần dùng phép biến đổi nghịch đảo SVG CTM và viết ca test chạm sau khi xoay thẻ 90° trong `test_p4a_tft.py`.
3. **Rủi ro xung đột `touch` và `OrbitControls` / kéo thẻ / kẹt chạm:**
   - Nếu `pointerup` xảy ra ngoài cửa sổ trình duyệt hoặc người dùng bấm Stop / chuyển 2D↔3D khi đang giữ chuột trên màn TFT mà quên gửi `pressed: false`, firmware sẽ nghĩ người dùng giữ tay mãi (`IRQ = 0`). UI phải bắt đủ `window.pointerup`, `pointercancel`, `blur`, sự kiện đổi chế độ 2D↔3D và sự kiện Stop để luôn giải phóng chạm.
4. **Rủi ro `JSON.parse` lớn khi burst nhiều node hoặc khung đầy 200 KB base64:**
   - 20 khung/giây × 200 KB base64 ≈ 4 MB/s chuỗi JSON trên main thread. Phía bridge (§43.5 & §43.10 tiêu chí 6) cần đảm bảo **backpressure / không xếp quá 2 khung chờ mỗi client** để tránh nghẽn WS queue khi browser đang xử lý thao tác khác.
5. **Rủi ro kích thước khung không khớp khi đổi `st7789.variant`:**
   - Nếu đang có khung cũ `240×240` rồi người dùng đổi `variant` sang `135×240` (hoặc nhận gói `tft` trễ từ Run cũ có `w`/`h` khác), UI phải kiểm tra `msg.w`/`msg.h` khớp cấu hình hiện tại (hoặc resize an toàn theo `msg.w`/`msg.h`) trước khi ghi vào `ImageData` để không văng ngoại lệ tràn bộ đệm.

---

## 4. Trả lời các mục đánh dấu `[hỏi]` trong mục 43

| Vị trí | Câu hỏi trong dự thảo | Ý kiến từ `web-ui/` |
| --- | --- | --- |
| **§43.2** | `xpt2046`: có cần thuộc tính `swap_xy`, `invert_x`, `invert_y` hay để code tự hiệu chỉnh? | **Không cần ở P4a — để code tự hiệu chỉnh.** Thêm 3 checkbox trên Inspector dễ gây rối với `↻ Xoay 90°` và `MADCTL`, làm mất mục đích giáo dục về hiệu chỉnh `map()` (đã nêu ở §43.3). Nếu cần mô phỏng tấm cảm ứng ngược trục, có thể bổ sung sau dưới dạng trường tùy chọn tương thích ngược. |
| **§43.2** | AVR 5 V lái thẳng TFT 3,3 V (`tft_5v_logic`): chặn hay chỉ cảnh báo? | **Chỉ cảnh báo (`warning`) ở H1, không chặn.** Chính §43.8 dự kiến chạy ví dụ 18 trên Uno R3 + ST7735, và VHAL Studio chưa có linh kiện bộ chuyển mức logic. Cảnh báo H1 giải thích rõ `Vì sao` + `Cách sửa` là hợp lý nhất (như `weak_high` của MAX7219). |
| **§43.3** | ST7735: hỗ trợ tab xanh offset 2/1/3 không? | **Chưa cần ở P4a.** Giữ mặc định Black/Red Tab offset 0 (`INITR_BLACKTAB`), ghi rõ trong thẻ thông tin để Inspector gọn cho người mới. Có thể thêm `tab` tùy chọn sau mà không phá tương thích. |
| **§43.4** | Tab Bus trường `dc`: cột riêng hay ghép vào cột Thiết bị? | **Ghép vào cột `Thiết bị`** dạng badge gọn (VD `ili9341` + `[CMD 2A]` / `[DATA]` / `[MIX]`), **giữ nguyên 7 cột** của P4.0 (`styles.css` L5664 hiện đã cần tối thiểu ~640 px trên `1366×768`). Cột riêng sẽ bỏ trống vô ích cho MAX7219/MCP3008/XPT2046 và có nguy cơ phá test 7 cột của P4.0. |
| **§43.6** | QEMU ESP32 chỉ hỗ trợ ST7735 + XPT2046 ở P4a (chủ dự án quyết định) | **Ủng hộ về mặt UI**, nhưng **bắt buộc tách `feature`** thành `"st7735"`, `"st7789"`, `"ili9341"` (xem mục 2.3.2) để `getUnsupportedInstances()` tự gắn cảnh báo đúng cho từng loại TFT trên QEMU mà không hard-code. |
| **§43.7** | Tải 3 thư viện Arduino (`Adafruit_ST7735/ST7789`, `Adafruit_ILI9341`, `XPT2046_Touchscreen`) | Thuộc quyền chủ dự án (AGENTS.md §2.2 & §7). `web-ui/` chỉ cập nhật nội dung thẻ thông tin `partinfo.js` theo phương án được duyệt (ghi chú rõ nếu chưa có bản offline). |

---

## 5. Tóm tắt các điểm đề nghị Claude chốt trước khi viết brief P4a

1. **Giao thức `tft` (§43.4):** Đổi `INV`/`MADCTL` phải gửi full frame (chỉ `on`/`bl` mới gửi `rects: []`); giữ buffer khi `on: false → true`; thêm `"node"` vào tin `tft` cho multi-board; chốt công thức RGB565 → RGB888 (bit replication) và độ sáng `bl = 0.15 + 0.85 × (bl / 255)`.
2. **Tương tác chạm (§43.4, §43.9):** Sửa câu mô tả xoay thành quy đổi theo `inst.rot` / UV 3D (không đảo theo `MADCTL`); chốt chạm lên mặt kính TFT khi node có `xpt2046` & đang chạy, kéo thẻ/xoay camera qua viền PCB; bypass throttle cho `pointerdown` và mọi nhánh nhả/rời màn (`pressed: false`).
3. **Danh mục v10 & Inspector (§43.2):** Tách `feature` thành `"st7735"`, `"st7789"`, `"ili9341"`, `"xpt2046"`; thêm khóa nhóm chung cho `spi.tft` (`max: 1`); chốt cơ chế 1 dropdown duy nhất cho chân `bl` (GPIO + rail `3V3`/`5V`) và ý nghĩa `bl_mode: "none"`; chốt tên `role` và `issues[].slot/role` cho `tft_dc_missing`, `tft_pin_shared`.
4. **Tab Bus & Hook test (§43.4, §43.9):** Ghép `dc` vào cột `Thiết bị` (giữ 7 cột P4.0), bridge giữ nguyên trường `dc` và dùng tên chip cụ thể ở `to`; bổ sung hook `tftScreenPos(instId, x, y)` (hoặc `screenPos({ tftPixel })`) cùng chuẩn `tftPixel`/`tftInfo` (không nhân tối `bl`, hoạt động cả 2D và 3D) để test chuột thật CDP ổn định.
