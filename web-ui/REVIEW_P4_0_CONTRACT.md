# Góp ý hợp đồng Giai đoạn P4.0 — Nền SPI thiết bị: MAX7219 & MCP3008 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 42 (v1, 04/12/2026) dựa trên mã nguồn hiện tại của `web-ui/` (`projectStore.js`, `app.js`, `board.js`, `wiring.js`, `workbench2d.js`, `parts3d.js`, `scene3d.js`, `config.js`, `partinfo.js`, `index.html`, `styles.css`). Không sửa mã nguồn, không chạy test, không chạy git; tập trung vào các điểm còn mơ hồ cần chốt ở hợp đồng, tương tác giao diện thực tế, bố cục `1366×768` và hai câu hỏi mở `Q2`, `Q3` ở mục 42.10.

---

## 1. Các điểm mơ hồ / xung đột cần chốt trước khi mở P4.0

### 1.1. Danh mục `/api/parts` v9, `shape: "spi"` & giữ nguyên byte dự án v8
- **Hiện trạng `web-ui/projectStore.js`:**
  - Hiện tại `FALLBACK_PARTS_CATALOG.version` là `8` (L115), `F6_OMIT_WHEN_EMPTY_KEYS` liệt kê các khóa `single`/`list` cần bỏ qua khi trống (L1367), còn `shape` hiện chỉ có `"list"`, `"single"`, `"i2c"`.
- **Cần chốt trong hợp đồng `/api/parts` v9:**
  1. **Chốt `shape: "spi"`, `key: "spi"`, `max: 1`** cho cả `max7219` và `mcp3008` (giống mô hình `shape: "i2c"` hiện có), để `projectStore.js` dùng chung một bus SPI mỗi node và mỗi loại tối đa 1 thiết bị.
  2. **Không ghi khóa `"spi"` vào `vhal.json`** khi node không có `max7219`/`mcp3008` (tương tự `F6_OMIT_WHEN_EMPTY_KEYS`, **không** ghi `"spi": false` như `i2c` ở `projectStore.js` L3283) để dự án v8 mở/lưu lại giữ nguyên từng byte (§42.1).
  3. **Chân `max7219.dout` (§42.3 & §42.6):**
     - §42.3 ghi `dout` là *(ra module kế, chỉ vẽ)*, nhưng dòng tiếp theo lại ghi *"dout của MAX7219 nối vào MCU là lỗi `spi_pin_role`"*.
     - **Cần chốt rõ:** Nếu `dout` mang `visual_only: true` (chỉ vẽ đầu nối bên phải FC-16 để minh họa nối chuỗi, **không** đưa vào dropdown chọn chân MCU ở Inspector/Đấu dây và không nối dây trên canvas), thì lỗi `spi_pin_role` cho `max7219` chỉ phát sinh khi nối `din` vào MISO hoặc `clk` không phải SCK. Ngược lại, nếu cho phép nối nhầm `dout` lên canvas để kiểm `spi_pin_role`, cần khai báo `dout` như một `signalPin` có `optional: true, role: "dout"` (nhưng lúc đó dropdown Inspector sẽ hiện thêm mục `DOUT` dễ gây hiểu nhầm cho sinh viên). **UI đề xuất:** để `dout` là chân chỉ vẽ (`visual_only: true`) trên module, không xuất hiện trong dropdown nối tới MCU.
  4. **Chân `mcp3008.vdd` và `mcp3008.vref` (§42.3 & §42.4):**
     - `app.js` L10798 hiện xây dựng dropdown "Dây nguồn" theo quy tắc `pp.role === "gnd" ? ["GND"] : ["3V3", "5V", "GND"]`, với mặc định khi mới đặt linh kiện là `"-- Chưa nối (giả định) --"` (không có dây trong `scene.wires`).
     - Trong khi đó §42.4 ghi *"`vref` chưa nối → lỗi đấu dây `mcp3008_vref`"*. Nếu `mcp3008` mới kéo ra bàn mà `scene.wires` chưa có dây cho `vref`, người dùng sẽ gặp lỗi `mcp3008_vref` ngay trước khi kịp cấu hình.
     - **Đề xuất chốt:**
       - Khai báo `vdd` dùng `role: "vcc"` (nhãn `"VDD"`, `power: true`) để đồng nhất với H1 và các part hiện có (`ads1115`, `lm75`, `ws2812`), hoặc nếu giữ `role: "vdd"` thì ghi rõ trong hợp đồng để UI & H1 cùng đọc.
       - Khai báo `vref` với `power: true` (chỉ cho chọn rail `["3V3", "5V"]` — không có `GND`, ví dụ `rails: ["3V3", "5V"]`), và chốt hành vi mặc định khi vừa đặt `mcp3008` lên bàn: UI có tự động gắn dây nguồn `vref` (và `vcc`/`gnd`) theo `logic_v` của board như `_autoWireDraft` hay để trống để người dùng chủ động nối (lưu ý nếu test `t_p4_0` muốn thử lỗi `mcp3008_vref` bằng cách tháo dây `vref`, việc tự gán `vref` khi đặt part mới có thể vừa tiện cho sinh viên vừa không cản trở test tháo dây!).
  5. **Xác nhận chân `cs` không nối qua expander `MCP0:*` / `PCA0:*`:** giữ `ext` rỗng như `ds18b20` / `ws2812` để khớp API GPIO ảo của `vhal_spi_xfer`.

### 1.2. Xung đột selector `select[data-max7219-count]` vs bộ render `type: "int"` trong `app.js`
- **Phát hiện cụ thể trong mã nguồn:**
  - Trong `web-ui/app.js` L10541–10563 (Inspector) và `web-ui/wiring.js`, thuộc tính khai báo `type: "int"` được render thành **`<input type="number" data-inspector-prop="count">`** (giống `sensors` của `ds18b20` và `count` của `ws2812`).
  - Trong khi đó, §42.8 yêu cầu hook DOM là **`select[data-max7219-count]`** (tức thẻ `<select>`!).
- **Đề xuất chốt:** Khai báo thuộc tính `count` của `max7219` trong `/api/parts` là **`type: "enum", values: [1, 2, 3, 4], default: 1`** (hoặc giữ `type: "int"` nhưng `app.js` và `wiring.js` render riêng `max7219.count` thành `<select data-max7219-count data-inspector-prop="count">`, nhãn `"1 module"`..`"4 module"`). Chốt rõ điều này để tránh test CDP tìm `select[data-max7219-count]` bị `null`.

### 1.3. Schema `vhal.json.spi` trên ESP32 & bảng thuộc tính dây theo `spis`
- **Đấu dây SPI cố định (STM32 / AVR / Pico) vs GPIO matrix (ESP32):**
  - Hiện tại trên Pico (`boards.json` L1155), `i2c_buses` không tồn tại mà chỉ có `i2cs`; ở P4.0, mọi board chỉ có `spis` (không có `spi_buses`). UI (`projectStore.js`, `wiring.js`, `app.js`) cần đọc trực tiếp từ `prof.spis` (không hard-code tên bus hay chân).
  - Với STM32/AVR/Pico: chọn bus SPI hoặc nối chân đầu tiên thuộc `spis` tự suy ra `bus` (`"SPI1"`, `"SPI"`, `"SPI0"`...), và các chân còn lại kiểm tra phải thuộc cùng `bus`.
  - **Với ESP32 (`spis` cho phép chân tùy ý khi code dùng `SPI.begin(sck, miso, mosi)`):**
    - Cần chốt định dạng `vhal.json.spi` trên ESP32: có luôn ghi `"sck"`, `"mosi"`, `"miso"` (như `sda`/`scl` của I2C ESP32), hay dùng `"bus": "VSPI"` khi đúng bộ mặc định?
    - **Quan trọng:** Khi node ESP32 **chỉ gắn `max7219`** (không gắn `mcp3008`), §42.3 ghi *"MAX7219 không cần MISO"*. Cần chốt `vhal.json.spi` có cho phép thiếu trường `"miso"` (chỉ có `"sck"`, `"mosi"`, `"max7219"`) hay không — nếu không cho phép thiếu, UI sẽ buộc người dùng chọn chân MISO thừa dù không có thiết bị đọc nào trên bàn!
- **Bảng thuộc tính dây & nhãn vai trò (`PA7 · SPI1 MOSI`, `CS · max7219`):**
  - Hiện tại `store.formatPinFunction()` (`projectStore.js` L2265–2390) mới đọc `prof.i2cs`, `prof.uarts`, `prof.cans`, chưa đọc `prof.spis`.
  - Khi click chọn 1 dây trong 2D (`workbench2d.js` L2804) hoặc 3D (`scene3d.js` L5634), 2D hiện dải `.wb2d-insp-group` đổi màu/điểm gấp (`Dây ${role.toUpperCase()}`), còn Inspector bên phải (`app.js`) hiện thông tin linh kiện.
  - Để đáp ứng đúng §42.8 (*"bảng thuộc tính dây ghi vai trò theo `spis` (`PA7 · SPI1 MOSI`); chân CS ghi `CS · max7219`"*):
    - Mở rộng `store.formatPinFunction()` đọc `prof.spis` (trả `<PIN> · <BUS> SCK|MOSI|MISO` khi `preferredKind === "spi"` hoặc theo vai trò khớp), và dùng chung trong cả **dải thuộc tính dây 2D/3D** (bổ sung hiển thị dòng nhãn dây đang chọn vào Inspector phải khi `selectedWire` khác `null`), **dropdown chọn chân** ở Inspector/Đấu dây, và **tooltip chân** trên canvas.
    - Với dây có `role === "cs"`, nhãn hiển thị dạng `<PIN> · CS · ${inst.type}` (VD `PB6 · CS · max7219`).
- **Chuẩn `slot` và `role` cho lỗi đấu dây (`spi_pin_role`, `spi_cs_shared`, `mcp3008_vref`):**
  - `wiring.js` (L1955/L2001) và `app.js` (L10631/L10770) tô đỏ ô `<select>` dựa vào `issue.slot` và `issue.role`.
  - Đề xuất chốt backend trả `issues[]` với:
    - `spi_pin_role`: `slot: "spi.max7219"` hoặc `"spi.mcp3008"`, `role` khớp tên `role` trong `/api/parts` (`"din"`, `"clk"`, `"dout"`, ...), `level: "error"`.
    - `spi_cs_shared`: trả đủ ở **cả hai** slot (`"spi.max7219"` và `"spi.mcp3008"`), `role: "cs"`, `level: "error"`.
    - `mcp3008_vref`: `slot: "spi.mcp3008"`, `role: "vref"`, `level: "error"`. (Phía UI sẽ cập nhật L10787 của `app.js` để tô đỏ cả `<select data-inspector-power-pin="vref">` khi có lỗi ở `role === "vref"`, vì hiện tại mới tô đỏ `signalPins`.)

### 1.4. Tab Bus SPI — Lệch schema cột & bộ lọc so với I2C / CAN / ESP-NOW hiện tại
- **Phát hiện cụ thể trong `web-ui/app.js`, `index.html`, `styles.css`:**
  - `index.html` L649–656 và `styles.css` L5638–5645 hiện cố định **6 cột** cho I2C/CAN/ESP-NOW: `Thời gian | Từ → Đến | Addr / ID / MAC | Hex | ASCII | TT`.
  - `renderBusLog()` (`app.js` L2037–2108) hiện **không đọc** `item.rx`, `item.cs`, `item.mode`, `item.hz`, và `formatBusItemAddr()` (`app.js` L1828) chỉ đọc `addr`/`id`/`dst` nên cột 3 sẽ hiện `"-"`.
  - Thanh lọc hiện tại (`index.html` L627–639) chỉ có `#bus-select`, `#bus-filter-node`, `#bus-filter-addr` (tìm theo `addr`/`id`/`dst` ở `matchesBusFilters` L1983), **chưa có bộ lọc theo thiết bị** cho SPI!
- **Đề xuất chốt cho Tab Bus SPI:**
  1. **Giữ 6 cột cũ cho `i2c-*` / `can-*` / `espnow`**, và khi `selectedBusId.startsWith("spi-")` thì bật chế độ **7 cột** khớp §42.8 (dùng class `.bus-log-wrap.is-spi` đổi header & lưới cột):
     `Thời gian` (`t`) | `Thiết bị` (`to`) | `CS` (`cs`) | `TX hex` (`hex`) | `RX hex` (`rx`) | `Mode` (`M0`..`M3`) | `Tần số` (`hz`).
  2. **Chuẩn giá trị `to` khi không có CS (`dev: null` ở runtime §42.4):** Chốt bridge gửi `"to": null` (hoặc `""`) trong item `bus_log`; UI hiển thị `"(không CS)"` với màu cảnh báo nhẹ, và cột `RX hex` hiện `ff...` đúng như runtime trả về.
  3. **Giữ trường `"len"` và `"dropped"` qua bridge:** Khi `tx`/`rx` bị cắt ở 64 byte (§42.5), đề xuất bridge giữ nguyên `"len"` sang `bus_log` để UI hiển thị `... (${item.len} B)` và giữ `"dropped"` để `#bus-dropped-badge` đếm đúng.
  4. **Bộ lọc theo thiết bị:** Thêm `<select id="bus-filter-device">` (chỉ hiện khi đang xem bus `spi-*`, gồm: `Tất cả thiết bị`, `max7219`, `mcp3008`, `(không CS)`), đồng thời cho phép `#bus-filter-addr` tìm thêm theo tên thiết bị, chân CS, `mode` và chuỗi hex TX/RX.
  5. **Liệt kê sẵn bus SPI trước khi có log (tùy chọn):** Hiện `collectAvailableBusIds()` (`app.js` L1887) chỉ tự liệt kê link I2C/CAN/ESP-NOW và bus đã nhận ít nhất 1 `bus_log`. Với bus SPI nội node (`spi-<node>-<bus>`), nếu node đã nối thiết bị SPI trong `vhal.wiring.spi` có thể liệt kê sẵn vào `#bus-select` (hoặc đợi frame `bus_log` đầu tiên tới như I2C trong một node hiện nay — cần thống nhất cách test `test_p4_0_spi.py` kiểm tra).

### 1.5. Tin `max7219` & đồng bộ `mcp3008` khi chạy / dừng / mất kết nối
- **Thang độ sáng `intensity` (`0..15`) trên ma trận MAX7219:**
  - Theo datasheet MAX7219, `intensity = 0` tương ứng duty cycle 1/32 (LED sáng **rất mờ nhưng vẫn thấy**, khác với shutdown `rows = "0000000000000000"`).
  - Đề xuất chốt công thức UI khi bit = 1: `opacity = 0.22 + 0.78 * (intensity / 15)` (hoặc nội suy màu đỏ từ `#7f1d1d` ở `0` lên `#ff2a2a` ở `15`), còn bit = 0 là màu tắt tối `#1f171b`. Như vậy bài lab đặt `intensity = 0` vẫn phân biệt rõ điểm sáng vs điểm tắt.
- **Vòng đời `compiling` / `stopped` / `reconnect`:**
  - Khớp §42.8 *"Stop → tắt hết"*: khi nhận `status.state === "compiling"` hoặc `"stopped"` (và khi bấm Stop/Reset), UI xóa trạng thái `max7219` hiện tại về tắt hết (`"0000000000000000"` × `count`), giống `ws2812` ở `app.js` L2697–2704.
  - Nếu client WS reconnect trong lúc firmware đang `running`, xác nhận bridge có gửi lại 1 frame `max7219` cuối ngay sau `status` (như P3) hay không.
- **Đồng bộ thanh trượt `mcp3008` khi bridge xóa cache:**
  - §42.5 ghi *"đổi đấu dây làm mất MCP3008 thì xóa cache"*. Xác nhận bridge gửi lại `input_state.mcp3008 = {}` (hoặc sự kiện reset) và UI đặt lại 8 thanh trượt về `0 mV`.
  - Khi người dùng đổi rail nguồn `vref` trên UI (VD từ `5V` xuống `3V3`), `Vref` đổi từ `5000 mV` về `3300 mV`: các kênh đang lớn hơn `Vref` mới cần được kẹp về `Vref` (và gửi lại lên bridge) để `slider.value` luôn khớp giá trị thực.
  - Lưu ý bước `step="10"` với nút `½ Vref`: với `3300 mV` thì `½ = 1650 mV` và với `5000 mV` thì `½ = 2500 mV` — cả hai đều chia hết cho 10, khớp ví dụ `1650` trong §42.7.

---

## 2. Trả lời các câu hỏi mở ở mục 42.10 (`Q2`, `Q3`)

### 2.1. Câu hỏi Q2 (Gemini) — *Ghép 4 module FC-16 ngang có vừa bàn mạch 1366×768 ở 2D không, hay cần thu nhỏ khi `count` > 2?*
- **Phân tích từ kích thước thực tế trong `web-ui/workbench2d.js`:**
  - Ở `1366×768` (U1a), khi mở cả Palette trái và ngăn phải, vùng bàn mạch 2D ở giữa rộng khoảng `~740–766 px`. `fitToContent()` (`workbench2d.js` L877) đặt `viewBox.w` tối thiểu `480` SVG-unit (`1 SVG-unit ≈ 1.55 px`).
  - Nếu vẽ mỗi module FC-16 rộng cố định `~48` SVG-unit (`8` chấm × `4.4` + gap), thẻ `count = 4` sẽ dài **`~210–220` SVG-unit** (~330 px trên màn hình, bằng ~43% chiều rộng vùng giữa và gấp > 3× chiều ngang board Uno `68.6`!), ép `fitToContent()` phải thu nhỏ toàn cảnh làm nhãn chân board khó đọc.
- **Đề xuất chốt cho Q2:**
  1. **Giữ xếp ngang 1 hàng (`1..4` module liền nhau, module `0` ở trái, DIN trái → DOUT phải)** ở cả **2D và 3D** — **không** gập 2×2 vì mạch FC-16 ngoài đời dùng để chạy chữ ngang `32×8`.
  2. **Tại 2D (`workbench2d.js`), thu nhỏ kích thước ô LED thích nghi khi `count > 2`:**
     - `count = 1`: ô LED `4.2 × 4.2` (pitch `5.2`), thẻ `w ≈ 76, h ≈ 76`.
     - `count = 2`: ô LED `3.6 × 3.6` (pitch `4.4`), thẻ `w ≈ 110, h ≈ 70`.
     - `count = 3..4`: thu gọn ô LED còn `2.3 × 2.3` (pitch `3.1`, mỗi ma trận `24.8 × 24.8`) → 4 module ghép ngang chỉ dài **`~132–138` SVG-unit** (tương đương bề rộng thẻ `mcp23017`/`pca9685` `w = 132` đang dùng tốt ở `1366×768`!). Từng chấm trong `32×8` vẫn tách bạch rõ, không làm `fitToContent()` bị zoom out quá mức.
     - Đồng thời cập nhật `fitToContent()` (`workbench2d.js` L869–875) đọc nửa bề rộng thực tế từ `_instanceCardMetrics(part, inst).w / 2 + 25` thay vì hard-code `65` cho mọi instance.
  3. **Tại 3D (`parts3d.js`):** giữ đúng tỷ lệ vật lý FC-16 (`~32 × 32 mm` mỗi module; 4 module = `128 × 32 mm`, vừa vặn bên cạnh Nucleo/Uno trên bàn 3D như dải `ws2812` 16 LED `113 mm`). Dựng toàn bộ `count × 64` LED (tối đa 256 điểm) bằng **1 `THREE.InstancedMesh` duy nhất** (1 draw call, không tạo 256 material hay `PointLight`, tương tự `buildWs2812` ở `parts3d.js` L3411–3434).

### 2.2. Câu hỏi Q3 (cả hai) — *Bước chấm so ảnh MAX7219 bằng chuỗi hex có đủ thân thiện cho lab, hay cần thêm dạng "cột sáng" (`{"bar": 4}`)?*
- **Đề xuất chốt từ góc nhìn UI & bài thực hành:**
  - **Nên bổ sung thêm dạng `"bar"`** bên cạnh `"rows"` hex, không thay thế `"rows"`:
    - `{"max7219": {"mod": 0, "rows": "3c42a59981a5423c"}}` (tùy chọn thêm `"intensity"?`): dùng cho lab vẽ ký tự / biểu tượng cần đúng từng pixel.
    - `{"max7219": {"mod": 0, "bar": 4}}`: kiểm tra đúng **4 cột sáng** (mỗi cột có ít nhất 1 LED bật) mà không ép sinh viên phải vẽ đúng chiều trái→phải hay đúng độ cao cột cố định (tương tự ví dụ `17_p4_spi_matrix_adc` chỉ yêu cầu thanh mức 0–8 cột). Khi cần phân biệt 0 cột (tối hoàn toàn), `{"bar": 0}` rất ngắn gọn và dễ hiểu trong báo cáo chấm bài hiển thị trên UI.

---

## 3. Những gì `web-ui/` sẽ triển khai & kiểm tra bố cục `1366×768`

### 3.1. Hình 2D / 3D & Bảng mạch ảo
- **MAX7219 FC-16 (`parts3d.js`, `workbench2d.js`):**
  - **3D:** PCB xanh lá (`#15803d`) ghép `count` (`1..4`) khối vuông `32 × 32 mm` nằm ngang; mỗi khối có khung đế nhựa đen chứa ma trận 8×8 LED tròn đỏ dựng qua **1 `THREE.InstancedMesh`** (tối đa 256 LED), header 5 chân đực trái (`VCC, GND, DIN, CS, CLK`) và 5 lỗ/header phải (`DOUT` chỉ vẽ), chữ silkscreen `FC-16` + chỉ số `#0..#count-1`.
  - **2D:** thẻ PCB xanh lá gọn theo thang thích nghi ở mục 2.1, các chốt nối bên trái (`VCC, GND, DIN, CS, CLK`), đầu ra `DOUT` vẽ trang trí ở mép phải, ma trận LED đỏ cập nhật diff theo `requestAnimationFrame` (giống cơ chế `ws2812` ở `workbench2d.js` L2884–2949).
  - **Bảng mạch ảo (`board.js` / `index.html`):** thêm khối `#max7219-module` hiển thị gọn `1..4` ma trận 8×8 khi gắn `max7219`, tự đẩy vào `#inspector-live-controls` khi chọn `max7219` trên bàn mạch (L9498).
- **MCP3008 (`parts3d.js`, `workbench2d.js`):**
  - **3D:** breakout PCB (~`26 × 20 mm`), IC **DIP-16** đen ở giữa có khuyết chân 1 + nhãn `MCP3008`, hàng chân nguồn/SPI (`VDD, VREF, GND, CLK, DOUT, DIN, CS`) và hàng probe `CH0..CH7`, kèm nhãn canvas nhỏ cập nhật nhanh các kênh khác 0 mV (như `buildAds1115` ở `parts3d.js` L2757).
  - **2D:** thẻ breakout gọn với biểu tượng DIP-16 ở giữa, chân nối ở một cạnh và chỉ báo `Vref` + kênh đang hoạt động.

### 3.2. Thanh trượt 8 kênh MCP3008 trên `1366×768`
- Đặt trong widget `#mcp3008-module` (và đẩy vào `#inspector-live-controls` của ngăn phải khi chọn `mcp3008`, dùng biến màu `--u-*`).
- Do ngăn phải rộng ~`340–360 px` trên màn hình `1366×768`, mỗi kênh `CH0..CH7` thiết kế thành **1 hàng nén** (~`28–30 px`/hàng, tổng ~`240 px` cho cả 8 kênh — vừa khít không tràn):
  - `[CH0]` · `<input type="range" data-adc-ch="0" min="0" max="<Vref>" step="10">` · readout `1650 mV` · 3 nút nhanh `[0]` `[½]` `[Max]` (`0` / `round(Vref/2)` / `Vref`).
  - Throttle khi kéo `≤ 1 tin / 100 ms`, gửi ngay khi `change` (tái sử dụng đúng mẫu `_scheduleAds1115Send` ở `board.js` L3115–3131).

### 3.3. H2 Sơ đồ chân & Ngoại vi (`config.js`), Thẻ thông tin (`partinfo.js`)
- **`config.js`:** Bổ sung `"spi"` vào `FUNC_LABELS`, `FUNC_SHORT`, `LEGEND_FUNCS` (L4–35), màu `.fn-spi` trong `styles.css`, và nhánh `kind === "spi"` trong `formatPeriphSide` / `_renderPeriphView` (hiển thị ghi chú cấu hình tốc độ/mode SPI trong code HAL và xem giao dịch tại tab Bus, tương tự `kind === "can"` ở L2192). Kiểm tra `inferPeriphFromSignal` (L117) đã có sẵn `SPI\d+_`.
- **`partinfo.js`:** Thêm 2 mục `max7219` và `mcp3008` giải thích rõ: chân **CS** (active-low, chọn thiết bị trên bus dùng chung), **SPI Mode 0–3** (CPOL/CPHA, cả hai cần Mode 0, MSB-first), cách **nối chuỗi `DOUT → DIN`** trên FC-16 (module 0 ở trái nhận từ cuối cùng), và ý nghĩa **`Vref`** của MCP3008 + công thức `round(1024 × Vin / Vref)`.

---

## 4. Đề xuất Hook & Selector DOM chuẩn cho P4.0 (`test_p4_0_spi.py`)

Để đồng bộ giữa `web-ui/` và bộ kiểm thử `web-ui/tests/test_p4_0_spi.py` / `coordination/p4_0_accept_final.py`:

1. **Hook JS trên `window.__vhalScene3d` (khớp `ws2812Pixels` ở `scene3d.js` L7831):**
   - `window.__vhalScene3d.matrixRows(instId)` → trả `string[]` có độ dài đúng bằng `count` (`1..4`), mỗi phần tử là chuỗi **16 ký tự hex chữ thường** (`"3c42a59981a5423c"`), mặc định / sau Stop trả `"0000000000000000"`; sai `instId` trả `null`; hoạt động đồng nhất ở cả **2D và 3D**.
   - *(Tùy chọn hỗ trợ thêm `window.__vhalScene3d.partVisualState(instId)` cho `max7219` trả `{ active, litCount, count, intensity }` như `ws2812`.)*
2. **Hook JS Tab Bus trên `window.__vhalBus` (`app.js` L12819):**
   - `window.__vhalBus.buses()` chứa `"spi-<node>-<bus>"` khi có bus SPI; `window.__vhalBus.items("spi-<node>-<bus>")` trả mảng giao dịch `{ t, from, to, cs, hex, rx, mode, hz }`.
3. **Selector DOM cho CDP:**
   - Chọn số module MAX7219: `select[data-max7219-count]` (giá trị `"1".."4"`).
   - 8 thanh trượt kênh MCP3008: `input[type="range"][data-adc-ch="0"]` .. `input[type="range"][data-adc-ch="7"]`.
   - 3 nút nhanh mỗi kênh MCP3008: `button[data-adc-quick="0|half|max"][data-adc-ch="0..7"]`.
   - Ô ma trận MAX7219 trên 2D/Bảng mạch ảo: `.max7219-pixel[data-mod="0..3"][data-row="0..7"][data-col="0..7"][data-on="0|1"]`.
   - Tab Bus SPI: `#bus-select option[value^="spi-"]`, `#bus-filter-device`, `#bus-log-list .bus-log-row`.

---

## 5. Tóm tắt các điểm đề nghị Claude chốt trước khi giao brief P4.0

1. **`/api/parts` v9:** Chốt `shape: "spi"`, `key: "spi"`, `max: 1`; bỏ qua `"spi"` trong `vhal.json` khi không có part SPI (giữ byte-for-byte dự án v8); chốt `max7219.dout` là `visual_only: true` (hoặc cách nối để kiểm `spi_pin_role`); chốt `mcp3008.vdd` (`role: "vcc"` hay `"vdd"`) và `vref` (`rails: ["3V3", "5V"]`, có auto-wire hay không); chốt `count` của `max7219` là `type: "enum", values: [1, 2, 3, 4]` (hoặc render `<select data-max7219-count>`).
2. **`vhal.json.spi` trên ESP32 & lỗi đấu dây:** Xác nhận `"miso"` tùy chọn khi node ESP32 chỉ gắn `max7219`; chốt `slot` và `role` trong `issues[]` cho `spi_pin_role`, `spi_cs_shared` (ở cả hai slot), và `mcp3008_vref` (`role: "vref"`).
3. **Tab Bus SPI:** Chốt `to: null` khi không có CS (`dev: null`), giữ `"len"` và `"dropped"` qua `bus_log`, và UI đổi header/lưới sang 7 cột + thêm `#bus-filter-device` riêng cho bus `spi-*` mà không ảnh hưởng 6 cột I2C/CAN/ESP-NOW cũ.
4. **Ma trận MAX7219 & MCP3008:** Chốt thang `intensity = 0` vẫn sáng mờ (không tắt hẳn), xóa khung khi `compiling`/`stopped` (và hỏi rõ có phát lại snapshot khi WS reconnect không), và xác nhận bridge broadcast lại `input_state.mcp3008` khi đổi đấu dây xóa cache.
5. **Câu hỏi mở Q2 & Q3:**
   - **Q2:** Giữ xếp ngang 1 hàng `1..4` FC-16 ở cả 2D và 3D; **2D thu nhỏ ô LED khi `count > 2`** (~`132–138` SVG-unit cho 4 module) để vừa màn `1366×768` và sửa `fitToContent()` dùng bề rộng card thật.
   - **Q3:** Giữ `"rows"` hex cho kiểm tra chính xác pixel, đồng thời **thêm dạng `"bar": N`** cho bài lab thanh mức cột (như ví dụ 17).
