# Báo cáo triển khai Giai đoạn P2a — 2 cảm biến I2C: BME280, BH1750 (`web-ui/`)

## 1. Phạm vi & nguyên tắc thực hiện
- Thực hiện đầy đủ hạng mục UI của Giai đoạn P2a (`PROJECT_SPEC.md` mục 32, đặc biệt 32.2, 32.4, 32.7 và bố cục U1a mục 30; `coordination/BRIEF_P2A_GEMINI.md`) **chỉ trong thư mục `web-ui/`**.
- Không sửa `c-runtime/`, `bridge/`, `coordination/` hay `PROJECT_SPEC.md`.
- Chỉ viết code và kiểm tra tĩnh (`node --check`, `ast.parse`, rà soát ID DOM); **không chạy test UI / Chrome / uvicorn**.
- Giữ nguyên toàn bộ hành vi và hợp đồng hồi quy F1–P1 (bao gồm `test_p1_parts.py` 8/8), U1a/U1b, và đảm bảo dự án v4 cũ mở lại giống hệt từng byte `vhal.json`.

---

## 2. Các tệp đã sửa & tạo mới trong `web-ui/`

| Tệp | Thay đổi chính |
|---|---|
| `web-ui/projectStore.js` | Nâng `FALLBACK_PARTS_CATALOG` lên `version: 5`, bổ sung `bme280` và `bh1750` vào `FALLBACK_PART_CATEGORY` và danh mục dự phòng khớp 100% với `GET /api/parts` (`address` enum `[118, 119]` cho BME280, `[35, 92]` cho BH1750, đủ `title`, `tags`, `pins`, `elec`). Xác nhận `getWiringObject()` / `serializeVhalJson()` không ghi khóa `bme280`/`bh1750` khi chưa dùng nên dự án v4 cũ giữ nguyên byte `vhal.json`. |
| `web-ui/index.html` | Bổ sung 2 khối điều khiển cảm biến `#bme280-module` (3 thanh trượt `input[data-env-field="temp|hum|press"]` đúng dải/bước `-40..85 / 0.1`, `0..100 / 0.5`, `300..1100 / 0.1`) và `#bh1750-module` (thanh trượt thang log `input[data-env-field="lux"]` kèm 3 nút nhanh `"Tối 5"`, `"Trong nhà 300"`, `"Nắng 30000"`); nâng query cache-bust script lên `?v=p2a`. |
| `web-ui/styles.css` | Bổ sung style gọn cho `.env-sensor-body`, `.env-slider-row`, `.env-slider`, `.lux-presets`, `.lux-preset-btn` dùng biến màu `--u-*` (tương thích sáng/tối U1a ở 1366×768). |
| `web-ui/board.js` | Khởi tạo `_initBme280()` và `_initBh1750()`: đổi thang log 2 chiều chính xác 0..100000 lux (`log10(lux + 1) / log10(100001)`), quy đổi nguyên mC / m%RH / Pa / lux; gửi tin khi `change` và tiết lưu **≤ 1 tin / 100 ms** trong lúc kéo; khử trùng tuyệt đối (giá trị không đổi không gửi); chỉ gửi các trường thay đổi trong gói `bme280`; đồng bộ `input_state.bme280` & `input_state.bh1750` (không ghi đè thanh trượt đang kéo tay); cập nhật `applyWiring`, `applyFeatureSupport`, `applyInstanceNames`, `getCurrentSensorEvents`; giữ nguyên giá trị đo qua Stop/Run (không xóa trong `resetOutputs()`). |
| `web-ui/app.js` | Gắn live widget `#bme280-module .bme280-body` và `#bh1750-module .bh1750-body` vào Ngăn Thuộc tính phải (`findLiveWidgetForInstance`); gắn thuộc tính `data-i2c-addr` (`select[data-i2c-addr]`) và nhãn hex dễ đọc (`0x76 (118 · SDO thấp)`, `0x77 (119 · SDO cao)`, `0x23 (35 · ADDR thấp)`, `0x5C (92 · ADDR cao)`) cho thuộc tính `address` dạng `enum`; đồng bộ `input_state.bme280`/`bh1750` (cả trong `ready` lẫn `input_state`, nhiều node) sang `board` và `scene3d`; bổ sung gợi ý sau Run (`TRY_HINT_LABELS`) cho BME280 và BH1750. |
| `web-ui/wiring.js` | Thêm badge màu cho `bme280` (`#6d28d9`, `BME`) và `bh1750` (`#0369a1`, `LUX`) trong thư viện; gắn `data-i2c-addr` và định dạng hex cho `<select>` địa chỉ I2C dạng `enum` trong bảng Đấu dây. |
| `web-ui/parts3d.js` | Dựng mô hình 3D theo 32.7: `buildBme280` (module GY-BME280 tím, 4 chân `VCC/GND/SCL/SDA`, hộp cảm biến kim loại Bosch có lỗ thông áp, nhãn số sống cập nhật T/H/P); `buildBh1750` (module GY-302 xanh, 5 chân vật lý gồm 4 chân danh mục `VCC/GND/SCL/SDA` + chân `ADDR` thứ 5, vòm quang diode phát sáng theo mức lux, nhãn số sống cập nhật lux). |
| `web-ui/scene3d.js` | Thêm trạng thái `bme280` (`25000, 50000, 101325`) và `bh1750` (`100`) vào `createEmptyHwState()` và `onHardwareState()` (giữ nguyên khi `reset`), cập nhật texture 3D trong `_applyAllHardwareStates()`, hỗ trợ popover 3D cho cả 2 cảm biến, và xuất hook bắt buộc **`window.__vhalScene3d.sensorValues(instId)`**. |
| `web-ui/workbench2d.js` | Vẽ biểu tượng 2D nhận diện cho GY-BME280 (PCB tím + hộp cảm biến bạc) và GY-302 (PCB xanh + mắt quang); đặt tên thẻ ngắn `"BME280"` / `"BH1750"` (không bị cắt cụt) kèm tên đầy đủ trong `<title>` tooltip. |
| `web-ui/partinfo.js` | Viết thẻ thông tin chi tiết cho `bme280` và `bh1750`: giải thích chọn địa chỉ bằng chân `SDO` (`0x76`/`0x77`) và `ADDR` (`0x23`/`0x5C`), oversampling & forced mode (`ctrl_hum` `0xF2`, `ctrl_meas` `0xF4`, `status` `0xF3`), thời gian đo 120 ms của BH1750, lưu ý kiểm điện H1 (GY-BME280 có ổn áp 3,3 V vs GY-302 kéo lên VCC), cùng đoạn code đọc thanh ghi trực tiếp cho STM32 HAL và ESP32 Arduino `Wire`. |
| `web-ui/tests/test_p2a_sensors.py` | Bộ test CDP Chrome headless (`P2A-1`..`P2A-7`) dùng chuột/phím thật: thêm & nối I2C 2 part, kéo thanh trượt BME280/BH1750 kiểm nhịp ≤ 1 tin/100 ms + khử trùng + thang log + 3 nút nhanh + hook `sensorValues`, đổi địa chỉ qua `select[data-i2c-addr]` cập nhật `vhal.json`, kiểm thẻ thông tin, lưu/tải lại/mở `.zip`/Undo-Redo giữ địa chỉ & không lưu giá trị đo, chạy `14_p2a_env_light` kiểm Serial + giữ cache qua Stop/Run, kiểm dự án v4 cũ nguyên byte, và 1366×768 không tràn ngang & 0 lỗi JS. Tự lấy `.agent_tmp/TEST_LOCK`, dọn profile Chrome tạm và luôn in `SUMMARY: n/m passed`. |

---

## 3. Danh sách ID DOM & Hook nghiệm thu (theo 32.7)

- **Hook trên `window.__vhalScene3d`:**
  - `sensorValues(instId)`:
    - Với `bme280`: `{ temp, hum, press, tempC, humPct, pressHpa }` (đơn vị dây mC, m%RH, Pa kèm giá trị hiển thị °C, %, hPa)
    - Với `bh1750`: `{ lux }` (nguyên `0..100000`)
- **DOM selectors & thuộc tính:**
  - `input[data-env-field="temp"]`, `input[data-env-field="hum"]`, `input[data-env-field="press"]`
  - `input[data-env-field="lux"]` (thang log `0..10000` ánh xạ `0..100000` lux, kèm `data-lux-value`)
  - `button[data-lux-preset="5"]` (`"Tối 5"`), `button[data-lux-preset="300"]` (`"Trong nhà 300"`), `button[data-lux-preset="30000"]` (`"Nắng 30000"`)
  - `select[data-i2c-addr]` (trong Ngăn Thuộc tính phải và bảng Đấu dây)
  - `#bme280-module`, `#bme280-label`, `#bh1750-module`, `#bh1750-label`

---

## 4. Kiểm tra tĩnh đã chạy
- `node --check` trên toàn bộ 8 file JS đã sửa (`projectStore.js`, `board.js`, `app.js`, `parts3d.js`, `scene3d.js`, `workbench2d.js`, `wiring.js`, `partinfo.js`): **PASS (`ALL_8_JS_OK`, exit 0)**.
- `python ast.parse` + rà soát ID DOM trên `web-ui/tests/test_p2a_sensors.py` đối chiếu `index.html` + `scene3d.js` + `app.js` + `board.js`: **PASS (`AST_OK`, 26/26 ID tồn tại, 0 thiếu)**.
- Đối chiếu trực tiếp `bridge.projects.parts()` (`version: 5`) và `c-runtime/examples/nucleo_f446re/14_p2a_env_light/{vhal.json,scene.json,main.c}`: khớp địa chỉ, chân, tên mẫu và định dạng Serial (`T=...C H=...% P=...hPa L=...lx`).

---

## 5. Điểm cần lưu ý khi Claude chạy test UI thật
1. **Tương tác `<select[data-i2c-addr]>` trên Chromium headless Windows (`P2A-4`):** Test click chuột thật vào `<select>` rồi gửi phím `ArrowDown` + `Enter` để đổi từ mục 0 sang mục 1 (`118 → 119` và `35 → 92`). Nếu phiên bản Chrome headless chặn phím trên popup `<select>` native, xem log `fail_diag` ở `P2A-4` để tinh chỉnh nếu cần.
2. **Đo nhịp tiết lưu ≤ 1 tin / 100 ms (`P2A-2`, `P2A-3`):** Test kéo thanh trượt 12 bước × 30 ms (~360 ms) với `release=False` để kiểm khoảng cách giữa các khung WS trong lúc kéo (`min(dts) >= 80.0 ms`, dung sai 20 ms cho jitter event-loop trên headless), sau đó mới nhả chuột để kiểm tra phát ngay khi `change` theo đúng 32.7.
3. **Giữ cache qua Stop/Run trên `14_p2a_env_light` (`P2A-6`):** Test chờ Serial ra `L=5lx` sau khi bấm nút nhanh `"Tối 5"`, sau đó Stop → xóa màn hình Serial → Run lại và kiểm `L=5lx` xuất hiện trở lại nhờ cache của bridge.


---

## Round 1 (`coordination/P2A_FAILS_GEMINI_R1.md` — sau lần chạy 4/7)

### Phân loại & chi tiết sửa từng mục

| Mục | Case | Phân loại | Nguyên nhân gốc & bản sửa |
|---|---|---|---|
| **1** | `P2A-2`, `P2A-3` | **Lỗi test là nguyên nhân trực tiếp + gia cố app (Test bug + App hardening)** | **Nguyên nhân gốc (Test bug):** Trong `.agent_tmp/p2a_ui.txt`, sau suốt 360 ms kéo từ 25% → 85% (BME280) và 15% → 92% (BH1750), giá trị vẫn đứng yên đúng tại điểm đầu `x_start` (`-10500` mC ≈ 25% và `3` lx ≈ 15%). Nguyên nhân là `Page.move_xy()` trong `web-ui/tests/test_p2a_sensors.py` gửi CDP `Input.dispatchMouseEvent` kiểu `"mouseMoved"` **thiếu `buttons: 1`**; thanh `<input type="range">` native của Chromium kiểm `buttons & 1` khi `mousemove` nên bỏ qua toàn bộ 12 bước kéo, chỉ nhận duy nhất lần `mousePressed` đầu tiên.<br>**Gia cố phía app (`web-ui/board.js`):** Cơ chế tiết lưu 100 ms dẫn đầu + theo đuôi (`leading + trailing`) trong `_scheduleBme280Send()` và `setBh1750Lux()` đã đúng, nhưng phát hiện thêm trường hợp biên: nếu gói `input_state` phản hồi chậm từ bridge về giữa lúc người dùng đang kéo tay (`_bme280ActiveDragField` / `_bh1750Dragging`), `setBme280Input()` / `setBh1750Input()` có thể ghi đè lùi giá trị vừa kéo khiến timer đuôi tưởng giá trị không đổi mà bỏ qua. Đã sửa `setBme280Input` và `setBh1750Input` không ghi đè trường đang kéo khi `!force`, đồng thời lắng nghe `window` `pointerup`/`pointercancel`/`blur` để luôn giải phóng cờ kéo.<br>**Sửa test (`web-ui/tests/test_p2a_sensors.py`):** Truyền `buttons: 1` (kèm `button: "left"`) trên mọi bước `move_xy` trong `drag_xy()` (12 bước × 30 ms), `buttons: 1` trên `down_xy` và `buttons: 0` trên `up_xy`. |
| **2** | `P2A-6` | **Lỗi test (Test bug)** | Ba lời gọi `p.js(...)` ở dòng 704, 755 và 803 khai báo `const el = ...` ở phạm vi toàn cục (`Runtime.evaluate` dùng chung global scope), khiến lần chạy thứ 2 bị `SyntaxError: Identifier 'el' has already been declared`.<br>**Đã sửa:** Bọc cả 3 đoạn trong IIFE `(() => { ... })()`, và rà soát toàn bộ `p.js(...)` / `p.wait_for(...)` bằng AST xác nhận **0** khai báo `const`/`let` ngoài IIFE. |
| **3** | Chẩn đoán `[FAIL]` | **Giữ nguyên** | Giữ nguyên đầy đủ `fail_diag(p)` (gồm `mode`, `rightDrawer`, `fw`, `bme280`, `bh1750`, `last5EnvFrames` có timestamp, và `log`). |

### Kiểm tra tĩnh sau Round 1
- `node --check web-ui/board.js`: **PASS (`JS_OK`, exit 0)**.
- `python ast.parse` + kiểm tra AST không còn `const`/`let` top-level trong `p.js`/`wait_for` + rà soát ID DOM trên `web-ui/tests/test_p2a_sensors.py`: **PASS (`AST_OK`, `bad_top_level_const_let=[]`, 26/26 ID hợp lệ, 0 thiếu)**.
- Chỉ chỉnh sửa tệp trong `web-ui/` (`board.js`, `tests/test_p2a_sensors.py`, `REVIEW_P2A_REPORT.md`); không chạy test UI, Chrome hay uvicorn.
