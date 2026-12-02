# Góp ý hợp đồng Giai đoạn P3 — DS18B20 (1-Wire) & WS2812 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 35 dựa trên kiến trúc thực tế của `web-ui/` (`projectStore.js`, `board.js`, `workbench2d.js`, `scene3d.js`, `parts3d.js`, `wiring.js`, `app.js`). Không sửa mã nguồn; tập trung vào nhu cầu UI, các điểm còn mơ hồ và đề xuất chốt cụ thể trước khi mở P3.

---

## 1. Các điểm mơ hồ cần chốt trước khi mở P3

### 1.1. Mô hình instance DS18B20: 1 instance có prop `sensors` (1..4) hay nhiều instance nối chung 1 chân?
- §35.2 viết `"onewire": {"pin": "PA1", "sensors": 2}` và *"mỗi khóa `max: 1` mỗi node"*, nhưng §35.6 ghi *"bộ đếm `n/4 cảm biến trên dây`"* — dễ hiểu nhầm là kéo 4 instance `ds18b20` độc lập lên bàn rồi nối chung vào 1 chân MCU.
- Trong `projectStore.js` và `check_wiring`, luật hiện tại cấm 2 linh kiện dùng chung 1 chân MCU (trừ bus I2C/SPI). Nếu để nhiều instance rời, vừa mâu thuẫn `max: 1`, vừa khó định nghĩa `sensorValues(instId)` trả mảng `temps` cho **một** `instId`.
- **Đề xuất chốt:** Dùng **1 instance `ds18b20` (`shape: "single"`, `key: "onewire"`, `max: 1` mỗi node)** với thuộc tính `sensors` (số nguyên `1..4`, mặc định `1`) — tương tự `ws2812` có prop `count`.
  - Trên thư viện linh kiện: bộ đếm instance là `0/1` hoặc `1/1`; trong Inspector và thẻ 2D hiển thị rõ bộ đếm `n/4 cảm biến trên dây`.
  - Khi chưa gắn `ds18b20` / `ws2812`: **bỏ qua khóa** `"onewire"` và `"ws2812"` trong `vhal.json` (như `F6_OMIT_WHEN_EMPTY_KEYS`) để dự án v7 giữ nguyên byte-for-byte.

### 1.2. Cách chọn cảm biến theo ROM và render thanh nhiệt độ từng cảm biến
- §35.6 yêu cầu cả *"Inspector chọn cảm biến theo ROM `28-000000000001`, thanh nhiệt độ −55..125 °C cho từng cảm biến"* lẫn selector DOM `input[data-env-field="temp"][data-sensor-id="0"]`.
- **Rủi ro lệch test:** Nếu UI chỉ render **1** thanh trượt theo cảm biến đang chọn trong dropdown ROM, test CDP tìm trực tiếp `input[data-env-field="temp"][data-sensor-id="1"]` mà không đổi dropdown trước sẽ fail.
- **Đề xuất chốt:**
  - Render **đồng thời đủ `n` hàng cảm biến (`n = 1..4`)** trong widget DS18B20 (4 hàng rất gọn ở 1366×768). Mỗi hàng hiển thị nhãn ROM (`28-000000000001`..`0004`), số đọc °C, và thanh trượt riêng `input[data-env-field="temp"][data-sensor-id="i"]` (`min="-55" max="125" step="0.1"`, throttle ≤ 1 tin / 100 ms khi kéo, gửi ngay khi `change`).
  - Bộ chọn ROM (`select[data-ds18b20-rom]` hoặc click dòng ROM) dùng để **chọn/highlight đầu dò tương ứng trên 3D** và focus nhanh vào hàng nhiệt độ đó, không ẩn các hàng còn lại.
  - Xác nhận định dạng ROM trên UI là `28-` + 12 ký tự hex chữ thường (`28-000000000001` cho `id=0` đến `28-000000000004` cho `id=3`, không gồm byte CRC8).

### 1.3. Định dạng `input_state.ds18b20` và mặc định 25 °C vs 85 °C
- §35.3 ghi `input_state.ds18b20 = [t0, t1, ...]` (kiểu mảng, khác kiểu object `{"0": ...}` của `weight`/`joysticks`).
- **Cần chốt:**
  - Mảng `input_state.ds18b20` luôn có độ dài bằng `sensors`, phần tử là **số nguyên m°C**, cảm biến chưa đặt trả mặc định `25000` (hay `null`? UI đề xuất **`25000`** để khớp §35.5 *"Mỗi test bắt đầu 25 °C"* và tránh xử lý mảng thưa).
  - Tin vào `{"type":"ds18b20","id":i,"temp":mC}` có `id >= sensors` bị bridge bỏ qua.
  - Khi đổi chân hoặc đổi `sensors` làm xóa cache, bridge **broadcast `input_state` mới** để mọi tab đồng bộ thanh trượt về 25,0 °C.
  - Trên UI, thanh trượt luôn khởi đầu ở **25,0 °C**; giá trị **85,0 °C** chỉ là trạng thái scratchpad trước lần `Convert T` đầu tiên (thẻ thông tin F7 giải thích rõ để sinh viên không nhầm UI bị lệch).

### 1.4. Snapshot khung WS2812 cho tab mới / reconnect & `count` mặc định
- §35.3 ghi *"Bridge giữ khung cuối trong snapshot node để tab mới thấy ngay"*. Hiện tại frame `status` ban đầu trong `app.js` chỉ nhận `input_state`, chưa có trường `output_state` từ bridge.
- **Đề xuất chốt cơ chế snapshot WS2812:**
  - **Phương án 1 (UI khuyến nghị):** Khi client `/ws` mới kết nối mà node đang chạy và đã có khung WS2812 cuối, bridge **gửi lại trực tiếp 1 frame `{"type":"ws2812","node":...,"pixels":"...","ts":...}`** ngay sau frame `status`. Không phải đổi schema `status`, `app.js` dùng lại đúng nhánh `case "ws2812"`.
  - Nếu bridge muốn đặt trong `status.output_state.ws2812`, cần ghi rõ tên trường và cấu trúc trong §35.3.
- **Chốt thêm 3 chi tiết WS2812:**
  1. `count` mặc định trong `/api/parts` v8 là **`8`** (khớp ví dụ `18_p3_onewire_neopixel` ở §35.4) hay **`16`** (khớp ví dụ JSON ở §35.2)? Đề xuất mặc định **`8`** (gọn khi mới kéo ra bàn).
  2. Chuỗi `pixels` luôn là `rrggbb` chữ thường, cách nhau 1 dấu cách; khi nhận `compiling` / `stopped` UI tự tắt hết về `"000000"`. Nếu khung đến có độ dài khác `count` đang hiển thị, UI cắt/pad `"000000"` an toàn.
  3. Hành vi khi **đã đặt `ws2812` rồi chuyển sang engine Renode**: ngoài làm mờ trong thư viện (`wiring.js`) và Bảng mạch ảo (`board.js` `.is-unsupported`), xác nhận bấm Run trên Renode có bị bridge/runtime chặn lỗi hay vẫn cho chạy (chỉ cảnh báo và bỏ qua WS2812)?

### 1.5. Metadata `GET /api/parts` v8, chân mở rộng & kiểm điện H1
- Đề xuất khóa chuẩn trong `/api/parts` `version: 8`:
  - `ds18b20`: `key: "onewire"`, `shape: "single"`, `max: 1`, `feature: "ds18b20"`, `category: "sensor"`, `group: "sense"`, chân `pin` (`field: "pin"`, `label: "DQ"`, `need: "out"`), `vcc`, `gnd`; `props`: `[{ field: "sensors", label: "Số cảm biến trên dây", type: "int", min: 1, max: 4, default: 1 }]`.
  - `ws2812`: `key: "ws2812"`, `shape: "single"`, `max: 1`, `feature: "ws2812"`, `category: "display"`, `group: "display"`, chân `pin` (`field: "pin"`, `label: "DIN"`, `need: "out"`), `vcc` (`label: "VCC (5V)"`), `gnd`; `props`: `[{ field: "count", label: "Số LED", type: "int", min: 1, max: 64, default: 8 }]`.
- Xác nhận cả hai part **không** nối được chân mở rộng `MCP0:*` / `PCA0:*` (`ext` rỗng) do yêu cầu thời gian mức µs.
- Làm rõ H1 cho thẻ thông tin:
  - §35.2 ghi *"P3 coi module 3 chân có sẵn điện trở"* nhưng §35.4 lại có bài sai *"quên pull-up → không có presence"* → chốt rõ khi nào H1 cảnh báo `no_pullup` và khi nào runtime không trả presence.
  - Dòng `elec` của WS2812 có tính theo `count` (tối đa 60 mA/LED → 64 LED vượt nguồn 5V USB) để H1 cảnh báo quá dòng rail 5V không?

---

## 2. Những gì `web-ui/` cần triển khai

### 2.1. DS18B20 — 2D/3D, Inspector & Thẻ thông tin
- **3D (`parts3d.js`):** cụm `1..4` đầu dò TO-92 / ống thép chống nước nối chung 1 bus 3 dây (`DQ/VCC/GND`), hiển thị nhãn ngắn `#1..#4` và highlight đầu dò đang chọn trên Inspector.
- **2D (`workbench2d.js`) & Bảng mạch ảo (`board.js`):** thẻ 2D gọn hiển thị `n/4 cảm biến` + nhiệt độ hiện tại; bảng Thuộc tính & Bảng mạch ảo dùng biến màu `--u-*`, giữ gọn trong 1366×768.
- **Thẻ thông tin (F7/U1b):** giải thích 1-Wire (Reset/Presence, Search ROM 64-bit + byte CRC8 cuối, Convert T 94–750 ms, lý do đọc ra 85 °C khi chưa Convert, pull-up 4,7 kΩ) và bổ sung từ khóa `code_pins` (`ONEWIRE`, `DS18B20`, `NEOPIXEL`, `WS2812`, `LED_STRIP`).

### 2.2. Dải LED WS2812 — hiển thị 2D/3D tới 64 LED ở 30 FPS không khựng cảnh
- **Bố trí tự gập theo `count` để không tràn khung hình:**
  - Nếu xếp 64 LED thành 1 thanh thẳng, thanh sẽ dài gấp ~6 lần board MCU và văng khỏi camera 3D / màn 1366×768.
  - Đề xuất:
    - **2D & Bảng mạch ảo:** tự chia hàng tối đa **8 LED/hàng** (1–8 LED = 1 hàng; 16 LED = 2×8; 64 LED = 8×8, mỗi ô ~8–12 px có tooltip `#i #RRGGBB`).
    - **3D:** `1..16` LED xếp 1 dải thẳng; `17..64` LED tự gập thành nhiều hàng song song tối đa 16 LED/hàng (VD 64 LED = 4×16) trên cùng 1 đế dải.
- **Kiến trúc hiệu năng 30 FPS:**
  - **3D (`parts3d.js`):** dùng **1 `THREE.InstancedMesh` duy nhất** cho tối đa 64 bóng LED (`setColorAt` + `instanceColor.needsUpdate = true` → đúng **1 draw call**, **không** tạo `PointLight` hay 64 material riêng), kèm 1 lớp phát sáng mềm trên `CanvasTexture` nếu cần quầng sáng.
  - **2D / DOM:** cập nhật theo diff (chỉ đổi màu ô LED nào đổi giá trị) hoặc vẽ `<canvas>`, không tạo lại DOM mỗi khung.
  - **Coalesce theo `requestAnimationFrame`:** buffer khung `pixels` mới nhất từ WS và chỉ đẩy render tối đa 30 FPS trên `rAF`, đảm bảo không gây khựng camera 3D và không làm trễ thao tác kéo thanh trượt/nút nhấn.
- **Renode dimming:** đăng ký `[this.ws2812ModuleEl, "ws2812"]` trong `board.applyFeatureSupport`, đồng bộ làm mờ nhãn trên 2D/3D và thư viện linh kiện (`wiring.js`) khi `features` không có `"ws2812"`.

### 2.3. Hook nghiệm thu đề xuất chốt chặt trong §35.6
Để `test_p3_onewire_neopixel.py` và `coordination/p3_accept_final.py` không lệch kiểu hay đơn vị:

1. **`window.__vhalScene3d.ws2812Pixels(instId)`:**
   - Trả mảng `string[]` độ dài đúng bằng `count`, định dạng `"rrggbb"` chữ thường không có `#` (VD `["ff0000", "00ff00", ...]`).
   - Khi chưa nhận khung nào hoặc sau `reset`/Stop: trả mảng `count` phần tử `"000000"`. Sai `instId` trả `null`. Chạy giống nhau ở cả 2D và 3D.
2. **`window.__vhalScene3d.sensorValues(instId)` cho `ds18b20`:**
   - Cần chốt rõ đơn vị của `temps` (**m°C nguyên**, đồng nhất với `bme280.temp`, `lm75.temp`, `dht.temp` hiện có trong `scene3d.js`):
     ```json
     {
       "temps": [25000, 30000],
       "tempsC": [25.0, 30.0],
       "roms": ["28-000000000001", "28-000000000002"],
       "sensors": 2,
       "selectedId": 0
     }
     ```
3. **`window.__vhalScene3d.partVisualState(instId)` cho `ws2812`:**
   - Trả `{ active: litCount > 0, litCount, count }`.
4. **Selector DOM chuẩn cho CDP:**
   - Thanh nhiệt độ từng cảm biến: `input[data-env-field="temp"][data-sensor-id="0..3"]` (luôn render đủ `sensors` phần tử; lưu ý `#bme280-temp-slider` cũng có `data-env-field="temp"` nhưng không có `data-sensor-id`).
   - Bộ chọn ROM & nhãn ROM từng dòng: `select[data-ds18b20-rom]` và `[data-rom="28-000000000001"]`.
   - Prop Inspector: `input[data-inspector-prop="sensors"]` và `input[data-inspector-prop="count"]` (khớp quy ước `data-inspector-prop` hiện có của `app.js`; lưu ý `app.js` hiện mới ép kiểu số cho `pr.type === "number"`, khi vào P3 UI sẽ bổ sung parse số nguyên cho `pr.type === "int"`).
   - Ô LED 2D/Bảng mạch ảo: `.ws2812-pixel[data-led-index="0"][data-rgb="ff0000"]`.
   - Trạng thái làm mờ trên Renode: `[data-part-type="ws2812"].is-unsupported` (thư viện) và `#ws2812-module.is-unsupported` (Bảng mạch ảo).

---

## 3. Tóm tắt danh sách điểm cần chốt trước khi mở P3

1. **DS18B20 instance:** Chốt `1` instance `shape: "single"` (`key: "onewire"`, `max: 1`) có prop `sensors: 1..4` (mặc định `1`), và bỏ qua khóa `"onewire"`/`"ws2812"` khi không gắn để giữ nguyên dự án v7.
2. **Hiển thị nhiều DS18B20:** Render đủ `n` thanh nhiệt độ `input[data-env-field="temp"][data-sensor-id="0..n-1"]` cùng lúc; bộ chọn ROM dùng để highlight/focus, không ẩn các cảm biến khác.
3. **`input_state.ds18b20`:** Mảng m°C độ dài bằng `sensors`, mặc định `25000`; xóa cache khi đổi chân/số cảm biến và broadcast `input_state` mới.
4. **Snapshot WS2812 cho tab mới:** Bridge phát lại trực tiếp 1 frame `ws2812` cuối ngay sau `status` (hay nhúng vào `status.output_state.ws2812`)? Và `count` mặc định trong `/api/parts` v8 là `8` hay `16`?
5. **Đơn vị `sensorValues(instId).temps`:** Chốt là mảng **m°C nguyên** (kèm `tempsC`, `roms`, `sensors`, `selectedId`), và `ws2812Pixels(instId)` luôn trả đủ `count` chuỗi `"rrggbb"` (`"000000"` khi tắt).
6. **H1 & Renode:** Chốt điều kiện kích hoạt `no_pullup` (DS18B20) / quá dòng nguồn 5V (WS2812), và xác nhận bấm Run trên Renode khi có `ws2812` sẽ cảnh báo + chạy hay chặn lỗi.
