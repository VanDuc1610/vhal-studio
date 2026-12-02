# Báo cáo triển khai Giai đoạn P2b — 2 mô-đun đo lường I2C: ADS1115, INA219 (`web-ui/`)

## 1. Phạm vi & nguyên tắc thực hiện
- Thực hiện đầy đủ hạng mục UI của Giai đoạn P2b (`PROJECT_SPEC.md` mục 33, đặc biệt 33.2 và 33.4; `coordination/BRIEF_P2B_GEMINI.md`) theo đúng mẫu P2a (`bme280`/`bh1750`) **chỉ trong thư mục `web-ui/`**.
- Không sửa `c-runtime/`, `bridge/`, `coordination/` hay `PROJECT_SPEC.md`.
- Chỉ viết code và kiểm tra tĩnh (`node --check`, `ast.parse`, kiểm tra không có `const`/`let` top-level trong `p.js`, rà soát ID DOM); **không chạy test UI / Chrome / uvicorn**.
- Giữ nguyên toàn bộ hành vi và hợp đồng hồi quy F1–P2a (`test_p1_parts` 8/8, `test_p2a_sensors` 7/7), U1a/U1b, và đảm bảo dự án v5 cũ mở lại giống hệt từng byte `vhal.json`.

---

## 2. Các tệp đã sửa & tạo mới trong `web-ui/`

| Tệp | Thay đổi chính |
|---|---|
| `web-ui/projectStore.js` | Nâng `FALLBACK_PARTS_CATALOG` lên `version: 6`, bổ sung `ads1115` (`address` enum `[72, 73, 74, 75]`, 4 chân đầu đo `a0..a3` có `probe: true`) và `ina219` (`address` enum `[64, 65, 68, 69]`, `shunt_mohm: 100`, 2 chân đầu đo `vin+`/`vin-` có `probe: true`) khớp 100% với `GET /api/parts` `version: 6`. Thêm helper `isProbePin(pinDef)` (và `store.isProbePin`), loại các chân `probe: true` khỏi `getSignalPins()` / `isPlainPinPart()` để các đầu đo không bao giờ bị coi là chân nối MCU. Xác nhận `serializeVhalJson()` không ghi khóa `ads1115`/`ina219` khi chưa dùng nên dự án v5 giữ nguyên byte `vhal.json`. |
| `web-ui/index.html` | Bổ sung 2 khối điều khiển `#ads1115-module` (4 thanh trượt `input[data-env-field="a0|a1|a2|a3"]`, `0..5000 mV`, bước `1`) và `#ina219-module` (2 thanh trượt `input[data-env-field="bus_mv"]` `0..26000 mV` [0..26 V] và `input[data-env-field="current_ma"]` `-3200..3200 mA` [−3,2..3,2 A], kèm hiển thị công suất tính toán và shunt `100 mΩ`); nâng query cache-bust script lên `?v=p2b`. |
| `web-ui/styles.css` | Bổ sung style `.env-meta-row`, `.env-meta-pill` (dùng biến màu `--u-*`) và `.wb2d-inst-pin.is-probe` (màu xanh ngọc phân biệt rõ đầu đo ảo không nối MCU). |
| `web-ui/board.js` | Khởi tạo `_initAds1115()` và `_initIna219()` dùng chung kiến trúc đã kiểm chứng ở P2a: giá trị mặc định đúng §33.4 (`a0..a3 = 0 mV`; `bus_mv = 5000 mV`, `current_ma = 0 mA`), gửi số nguyên chỉ gồm trường thay đổi, tiết lưu **≤ 1 tin / 100 ms** dẫn đầu + theo đuôi (`leading + trailing`) khi kéo, gửi ngay khi `change` kèm khử trùng khi không đổi; bảo vệ không để gói `input_state` phản hồi chậm ghi đè lùi thanh trượt đang kéo (`_ads1115ActiveDragField` / `_ina219ActiveDragField` + giải phóng trên `window` `pointerup`/`pointercancel`/`blur`); đồng bộ `input_state.ads1115`/`ina219`, `applyWiring`, `applyFeatureSupport`, `applyInstanceNames`, `getCurrentSensorEvents`, và giữ nguyên giá trị qua Stop/Run. |
| `web-ui/app.js` | Gắn live widget `#ads1115-module .ads1115-body` và `#ina219-module .ina219-body` vào Ngăn Thuộc tính phải (`findLiveWidgetForInstance`); định dạng nhãn hex + chân chọn địa chỉ cho `select[data-i2c-addr]` (`0x48..0x4B` theo `ADDR→GND/VDD/SDA/SCL` và `0x40/0x41/0x44/0x45` theo `A1/A0`); lọc bỏ chân `p.probe` khỏi danh sách chân MCU trong Inspector và pin-define codegen; đồng bộ `input_state.ads1115`/`ina219` (cả trong `ready` lẫn `input_state`, nhiều node) sang `board` & `scene3d`; bổ sung gợi ý sau Run (`TRY_HINT_LABELS`). |
| `web-ui/wiring.js` | Thêm badge màu cho `ads1115` (`#0284c7`, `ADS`) và `ina219` (`#7c3aed`, `INA`) trong thư viện; lọc bỏ `p.probe` khỏi auto-wire và bảng đấu chân MCU. |
| `web-ui/parts3d.js` | Dựng mô hình 3D theo mục 33: `buildAds1115` (PCB xanh 10 chân vật lý `VDD/GND/SCL/SDA/ADDR/ALRT/A0..A3`, IC MSOP-10, màn hình số sống 4 kênh mV); `buildIna219` (PCB tím, cầu đấu xanh 2 vít đồng `VIN+`/`VIN−`, điện trở shunt `R100`, 4 chân I2C, màn hình số sống V / mA / mW). |
| `web-ui/scene3d.js` | Xử lý chân `probe: true` trên 3D (màu xanh ngọc, không gợi ý nối dây MCU, bấm vào mở Ngăn Thuộc tính kèm thông báo đầu đo ảo); thêm trạng thái `ads1115` & `ina219` vào `createEmptyHwState()`, `onHardwareState()` (giữ nguyên khi `reset`), `_applyAllHardwareStates()`, popover 3D, và mở rộng hook **`window.__vhalScene3d.sensorValues(instId)`** trả `{ a0, a1, a2, a3 }` và `{ bus_mv, current_ma, power_mw }`. |
| `web-ui/workbench2d.js` | Vẽ biểu tượng 2D nhận diện cho `ads1115` (PCB xanh + IC) và `ina219` (PCB tím + cầu đấu xanh 2 vít `VIN+`/`VIN−` + R100); tên thẻ gọn (`ADS1115`, `INA219`) kèm tooltip đầy đủ; hiển thị đầu đo `a0..a3`, `vin+`/`vin-` với class `.is-probe`, không cho kéo dây tới chân MCU (click sẽ chọn linh kiện & mở Ngăn Thuộc tính). |
| `web-ui/partinfo.js` | Viết thẻ thông tin chi tiết cho `ads1115` (chân `ADDR`, **cảnh báo rõ trùng địa chỉ `0x48` với `LM75` và gợi ý đổi sang `0x49`**, `PGA`/Full-Scale, `OS` single-shot, `VDD + 0,3 V`) và `ina219` (địa chỉ `A0/A1`, cầu đấu `VIN+`/`VIN−`, điện trở shunt `R100 = 100 mΩ`, **thanh ghi Calibration `0x05` và lưu ý quên ghi cal thì current/power = 0**) kèm code mẫu đọc thẳng thanh ghi STM32 HAL & ESP32 Arduino `Wire`. |
| `web-ui/tests/test_p2b_measure.py` | Bộ test CDP Chrome headless (`P2B-1`..`P2B-7`) dùng chuột/phím thật (`buttons: 1` trên mọi bước `move_xy` khi kéo thanh trượt, mọi `p.js(...)` đều bọc IIFE): thêm & nối I2C, kiểm đầu đo ảo không nối MCU, kéo thanh trượt ADS1115 & INA219 kiểm nhịp ≤ 1 tin/100 ms + khử trùng + hook `sensorValues`, đổi địa chỉ qua `select[data-i2c-addr]` cập nhật `vhal.json`, kiểm Thẻ thông tin, lưu/tải lại/ZIP/Undo-Redo giữ địa chỉ & không lưu giá trị đo, kiểm dự án v5 giữ nguyên byte (và tự chạy `15_p2b_measure` nếu đã có trong danh sách mẫu), và 1366×768 không tràn ngang & 0 lỗi JS. Tự lấy `.agent_tmp/TEST_LOCK`, dọn profile Chrome tạm và luôn in `SUMMARY: n/m passed`. |

---

## 3. Danh sách ID DOM & Hook nghiệm thu (theo 33 & `BRIEF_P2B_GEMINI.md`)

- **Hook trên `window.__vhalScene3d`:**
  - `sensorValues(instId)`:
    - Với `ads1115`: `{ a0, a1, a2, a3 }` (mV nguyên)
    - Với `ina219`: `{ bus_mv, current_ma, power_mw }` (nguyên)
- **DOM selectors & thuộc tính:**
  - `input[data-env-field="a0"]`, `input[data-env-field="a1"]`, `input[data-env-field="a2"]`, `input[data-env-field="a3"]` (`min=0`, `max=5000`, `step=1`)
  - `input[data-env-field="bus_mv"]` (`min=0`, `max=26000`, `step=10`)
  - `input[data-env-field="current_ma"]` (`min=-3200`, `max=3200`, `step=10`)
  - `select[data-i2c-addr]` (ADS1115: `72, 73, 74, 75`; INA219: `64, 65, 68, 69`)
  - `.wb2d-inst-pin.is-probe` (cho `a0..a3`, `vin+`, `vin-`)
  - `#ads1115-module`, `#ads1115-label`, `#ina219-module`, `#ina219-label`

---

## 4. Kiểm tra tĩnh đã chạy
- `node --check` trên toàn bộ 8 file JS đã sửa (`projectStore.js`, `board.js`, `app.js`, `parts3d.js`, `scene3d.js`, `workbench2d.js`, `wiring.js`, `partinfo.js`): **PASS (`ALL_8_JS_OK`, exit 0)**.
- `python ast.parse` + kiểm tra AST không có `const`/`let` top-level trong `p.js`/`wait_for` + rà soát 26 ID DOM trên `web-ui/tests/test_p2b_measure.py`: **PASS (`AST_OK`, `bad_top_level_const_let=[]`, `missing_ids=[]`)**.
- Đối chiếu trực tiếp `bridge.projects.parts()`: xác nhận runtime đã trả `version: 6` với đúng schema `ads1115` & `ina219` (gồm cờ `probe: true` trên `a0..a3`, `vin+`/`vin-`, `shunt_mohm: 100`, và `address` enum).

---

## 5. Điểm lưu ý khi Claude chạy test UI thật
1. **Ví dụ `15_p2b_measure` (`P2B-6`):** Tại thời điểm viết UI, runtime đã có `parts` `version: 6` nhưng thư mục `15_p2b_measure/` chưa hạ cánh; `P2B-6` luôn kiểm dự án v5 giữ nguyên byte và sẽ tự động mở, Run, kiểm Serial và Stop `15_p2b_measure` ngay khi bài mẫu xuất hiện trong danh sách mẫu.
2. **Đầu đo ảo `probe: true`:** Nếu runtime/bridge thêm part đo lường tương tự ở các pha sau (ví dụ dùng `probe: true`), cả `projectStore.js`, `app.js`, `wiring.js`, `workbench2d.js`, và `scene3d.js` đều đã xử lý tổng quát theo cờ `pinDef.probe`.
