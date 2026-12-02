# Báo cáo triển khai Giai đoạn P1 — 5 linh kiện GPIO/ADC (`web-ui/`)

## 1. Phạm vi & nguyên tắc thực hiện
- Thực hiện đầy đủ hạng mục UI của Giai đoạn P1 (`PROJECT_SPEC.md` mục 31, đặc biệt 31.7 và bố cục U1 mục 30; `coordination/BRIEF_P1_GEMINI.md`) **chỉ trong thư mục `web-ui/`**.
- Không sửa `c-runtime/`, `bridge/`, `coordination/` hay `PROJECT_SPEC.md`.
- Chỉ viết code và kiểm tra tĩnh (`node --check`, `ast.parse`, rà soát ID DOM); **không chạy test UI / Chrome / uvicorn**.
- Giữ nguyên toàn bộ hành vi và hợp đồng hồi quy F1–H2, U1a/U1b và khả năng mở lại dự án v3 cũ không sinh khóa `joysticks` rỗng.

---

## 2. Các tệp đã sửa & tạo mới trong `web-ui/`

| Tệp | Thay đổi chính |
|---|---|
| `web-ui/projectStore.js` | Nâng `FALLBACK_PARTS_CATALOG` lên `version: 4` và thêm 5 linh kiện (`limit_switch`, `hall_a3144`, `vibration_sw420`, `tilt`, `joystick`) với đủ trường `title`, `detect`, `detect_mode`, `category`, `tags`, `elec`, `pins`, `props`. Thêm `"joysticks"` vào `F6_OMIT_WHEN_EMPTY_KEYS` để dự án v3 cũ giữ nguyên byte `vhal.json`; đánh dấu chân `sw` của `joystick` là tùy chọn (`isOptionalSignalPin`); thêm helper `getPartDetectMode()`. |
| `web-ui/index.html` | Thêm khối `#joystick-module` (`#joystick-label`, `#joystick-bank`) trên Bảng mạch ảo để điều khiển và reparent sang Ngăn Thuộc tính phải khi chọn Joystick; nâng query cache-bust script lên `?v=p1`. |
| `web-ui/styles.css` | Bổ sung style cho `.joystick-unit`, thanh trượt X/Y và nút `Về giữa` / `SW` dùng biến màu `--u-*` (tương thích cả nền sáng/tối U1), giới hạn `max-width: 260px` cho màn 1366×768; thêm style `.tactile-btn.is-hold-sensor`. |
| `web-ui/board.js` | **Đọc `detect_mode` từ danh mục (không hard-code theo `type`):** mặc định `"toggle"` khi thiếu; nút `.tactile-btn` gán `data-detect-mode="hold|toggle"` và luôn đồng bộ `aria-pressed`; chế độ `hold` nhả chuột/phím/blur sẽ gửi `state: 0`, chế độ `toggle` giữ trạng thái. Gán nhãn nút gọn theo 31.7 (`Chạm`, `Nam châm`, `Rung`, `Nghiêng`). **Joystick:** tạo `.joystick-unit[data-joystick-id]` gồm `input[data-joy-axis="x|y"]` (giữ vị trí, không tự về giữa), `button[data-joy-action="center"]` (`Về giữa`) và `button[data-joy-action="sw"]` (nhấn giữ); gộp X/Y vào 1 tin, không gửi `sw` khi chỉ kéo trục, khử trùng giá trị không đổi, tiết lưu tối đa 1 tin / 30 ms khi kéo, gửi ngay khi nhả / `change` / đổi `sw`; đồng bộ `input_state.joysticks`, `applyWiring`, `applyFeatureSupport`, `applyInstanceNames`, và chỉ reset `sw = 0` khi Stop/Run (giữ `x`/`y`). |
| `web-ui/parts3d.js` | Dựng mô hình 3D cho cả 5 linh kiện trong `PARTS3D_REGISTRY`: `limit_switch` (thân + cần gạt riêng `lever`), `hall_a3144` (module KY-003 + phần tử TO-92 `sensor`), `vibration_sw420` (PCB + ống rung `sensor`), `tilt` (ống SW-520D xoay 45° quanh bản lề trong, đế và 2 chân đứng yên tuyệt đối để dây không lệch), `joystick` (PCB KY-023 + đế gimbal `base` + mũ cần `stick` nghiêng tối đa 28°, nhấn SW lún cap). |
| `web-ui/scene3d.js` | Xử lý tương tác 3D đúng 31.7: kéo `stick` > 5 px điều khiển X/Y (kéo phải tăng X, kéo lên tăng Y, bán kính chuẩn 55 px, miền vuông 0..4095, không gửi `sw`); click ≤ 5 px gửi `sw: 1` rồi sau 100 ms gửi `sw: 0`; giữ yên > 150 ms gửi `sw: 1` tới khi nhả; nhả về (2048, 2048) trừ khi giữ Shift lúc nhả; `pointercancel`/`blur` luôn về giữa; kéo `base` di chuyển module. 4 part số thao tác đúng theo `detect_mode` trên `lever`/`sensor` (body của part `hold` không bị kích nhầm). Bổ sung đầy đủ hook nghiệm thu 31.7 trên `window.__vhalScene3d`. |
| `web-ui/workbench2d.js` | Vẽ biểu tượng 2D nhận diện cho 5 linh kiện, hiển thị đúng tên chân (`VRx`, `VRy`, `SW`, `C`, `OUT`, `DO`…), tên thẻ 2D ngắn không bị cắt cụt (`Hành trình`, `Hall A3144`, `Rung SW-420`, `Nghiêng 520D`, `Joystick`) kèm tên đầy đủ trong `<title>` tooltip; click thẻ 2D mở ngay Ngăn Thuộc tính phải. |
| `web-ui/wiring.js` | Bổ sung badge màu cho 5 linh kiện trong thư viện; cập nhật tooltip bộ đếm chung của khóa `buttons` thành `"Đã dùng n / tối đa 8 (ngõ vào số)"`. |
| `web-ui/partinfo.js` | Viết thẻ thông tin chi tiết cho cả 5 linh kiện (giải thích `active_low`, điện trở kéo lên pull-up, chế độ hold/toggle, chiều trục X/Y và lưu ý 5 V quá áp VRx/VRy của joystick) kèm đoạn code mẫu STM32 HAL & ESP32 Arduino. |
| `web-ui/app.js` | Gắn live widget `.joystick-unit[data-joystick-id]` vào Ngăn Thuộc tính phải (`findLiveWidgetForInstance`); đồng bộ `input_state.joysticks` sang 3D cho cả node nền; nâng cấp `substituteWiredPinsInSnippet()` để `"Chèn vào code"` thay đủ cả 3 chân joystick (`VRx`/`VRy`/`SW`) trên cả STM32 HAL lẫn ESP32 Arduino (tránh lỗi ký tự `Y` trùng trong `JOY_X`); thêm gợi ý sau Run (`TRY_HINT_LABELS`) cho cả 5 linh kiện P1. |
| `web-ui/tests/test_p1_parts.py` | Bộ test CDP Chrome headless (`P1-1`..`P1-8`) dùng chuột/phím thật: thêm & nối 5 part, kiểm tra 2D/3D (đóng ngăn phải + Fit trước khi bấm thẻ/3D để không bị che), nút `"Chèn vào code"` thay đủ 3 chân joystick (`#btn-part-info-insert-code`), chạy `13_p1_inputs_mix`, Lưu → tải lại → mở `.zip` (`#input-open-zip`) → Undo/Redo, dự án v3 cũ, 1366×768 không tràn ngang & 0 lỗi JS; khóa `.agent_tmp/TEST_LOCK` (900s), dọn profile Chrome tạm trong `finally`, bọc `try/except` từng check và luôn in `SUMMARY: n/m passed`. |

---

## 3. Danh sách ID DOM & Hook nghiệm thu (theo 31.7)

- **Hooks trên `window.__vhalScene3d`:**
  - `screenPos({ inst, part: "stick" | "lever" | "sensor" | "base" })`
  - `joystickPose(instId)` → `{ x, y, sw, tiltXDeg, tiltZDeg }`
  - `tiltDeg(instId)` → `0` hoặc `45`
  - `partVisualState(instId)` → `{ active }`
- **DOM selectors & thuộc tính:**
  - `#joystick-module`, `#joystick-label`, `#joystick-bank`
  - `.joystick-unit[data-joystick-id]` (rộng `<= 260px`)
  - `input[data-joy-axis="x"]`, `input[data-joy-axis="y"]`
  - `button[data-joy-action="sw"]`, `button[data-joy-action="center"]`
  - `.tactile-btn[data-detect-mode="hold|toggle"]` kèm `aria-pressed="true|false"`
  - Bộ đếm `buttons` trong thư viện: `.part-lib-count[title*="ngõ vào số"]`

---

## 4. Kiểm tra tĩnh đã chạy
- `node --check` trên toàn bộ 8 file JS đã sửa (`projectStore.js`, `board.js`, `parts3d.js`, `scene3d.js`, `workbench2d.js`, `wiring.js`, `partinfo.js`, `app.js`): **PASS (exit 0)**.
- `python ast.parse` trên `web-ui/tests/test_p1_parts.py`: **PASS (`AST OK`)**.
- Rà soát ID DOM của `test_p1_parts.py` đối chiếu `index.html` + `app.js` + `board.js` + `wiring.js`: **26/26 tồn tại, 0 thiếu**.
- Đối chiếu `bridge.projects.parts()` trực tiếp: xác nhận runtime đã trả `version: 4` khớp đủ 5 linh kiện mới và `13_p1_inputs_mix/` đã có cho `nucleo_f446re`, `esp32_arduino`, `esp32_idf`.

---

## 5. Điểm còn cần lưu ý / theo dõi khi Claude chạy test UI thật
1. **Nhịp gửi tin joystick trên CDP headless (`P1-3`):** Trong môi trường headless CPU chậm hoặc event loop bị jitter, khoảng thời gian thực tế giữa 2 khung `Network.webSocketFrameSent` có thể lệch vài ms so với timer 30 ms trong `board.js` (`test_p1_parts.py` hiện kiểm `min(dts) >= 20.0 ms`, và đảm bảo mỗi tin gộp X+Y và không phát `sw` khi kéo). Nếu máy chạy rất chậm hoặc timer nén lại, cần xem log `dts` khi Claude chạy.
2. **Góc nhìn 3D sau khi đặt 5 part cạnh nhau (`P1-3` & `P1-4`):** Khi thêm 5 linh kiện mới liên tiếp trên 2D rồi chuyển 3D và bấm `#btn-3d-fit`, có thể một dây nối hoặc mũ cần lớn của joystick che một phần góc `base` nếu camera góc thấp. `screenPos({ inst, part: "base" })` đã thử 8 điểm quanh mép đế PCB và kiểm raycast khớp `hitKind === "instBody"`, nên sẽ tìm ra điểm bấm hợp lệ; vẫn nên xác minh trên run thật.
3. **Chọn dây qua Inspector trong `test_p1_parts.py` (`wire_inst_in_inspector`):** Đã ưu tiên dùng `select` trong `#inspector-body` theo `data-wiring-key` và có fallback gọi `store.setInstancePin()` nếu nhãn role khác nhau giữa các phiên bản catalog. Cần xác nhận khi chạy thật rằng cả 5 linh kiện đều vào đúng slot (`joysticks.0` và `buttons.0..3`).
4. **Cảnh báo H1 khi cấp nguồn 5V cho joystick hoặc công tắc thiếu pull-up:** UI dùng chung đường dẫn hiển thị cảnh báo H1 sẵn có (huy hiệu 2D/3D, tab Nguồn, Báo cáo khả thi) nên tự hiện ngay khi runtime trả lỗi H1 mà không cần mã riêng.


---

## Round 1 (`coordination/P1_FAILS_GEMINI_R1.md` — sau lần chạy 4/8)

### Phân loại & chi tiết sửa từng mục

| Mục | Case | Phân loại | Nguyên nhân gốc & bản sửa |
|---|---|---|---|
| **1** | `P1-2`, `P1-3` | **Lỗi app (App bug)** | Sau mỗi gói `joystick` hợp lệ, bridge phát lại `input_state` chỉ có `joysticks[i] = { x, y }` (không có `sw` theo mục 31.6). `board.js` (`setJoystickInput`) trước đây gọi `setJoystickState(i, { x, y, sw: 0 }, { send: false })`, làm ghi đè cả `joystickStates[i].sw = 0` lẫn `joystickSendState[i].sw = 0`, khiến nhánh nhả nút 2D (`relSw`), xung 100 ms sau short-click 3D và nhánh nhả hold 3D đều bị chặn không gửi `sw: 0`. Tương tự, `app.js` trong `case "input_state"` gửi `sw: 0` sang `scene3d.onHardwareState`.<br>**Đã sửa:**<br>• `web-ui/board.js`: `setJoystickInput` chỉ cập nhật `{ x, y }` (không đụng `sw`); `setJoystickState(..., { send: false })` chỉ đồng bộ vào `joystickSendState` đúng các trường có mặt trong `partial`; thêm cờ `forceSw: true` vào `_flushJoystickSend` / `setJoystickState` để luôn gửi `sw` khi đổi trạng thái nút; nút 2D `btnSw` theo dõi trạng thái con trỏ cục bộ `swDownByPointer` và gửi `sw: 0` với `forceSw: true` bất kể trạng thái đồng bộ từ `input_state`.<br>• `web-ui/app.js`: bỏ `sw: 0` khi chuyển tiếp `input_state.joysticks` sang `scene3d.onHardwareState`.<br>• `web-ui/scene3d.js`: truyền `forceSw: true` cho mọi nhánh thay đổi `sw` 3D (short-click `sw: 1` & xung `100 ms` `sw: 0`, hold `>150 ms` `sw: 1` & nhả `sw: 0`, hủy `swHeld` khi chuyển sang kéo trục). |
| **2** | `P1-4` | **Lỗi app + Lỗi test (App bug + Test bug)** | **Phía test:** Trong `P1-4`, bấm vào cần `limit_switch` gọi `store.selectInstance()` làm tự mở Ngăn phải (`#studio-right-drawer`, rộng ~360 px, phủ `x >= 1006` trên màn 1366×768 theo §30.2 #3). Ngay sau đó `P1-4` hỏi `screenPos({ inst: hall_id, part: "sensor" })` mà không đóng Ngăn phải trước, nên `hall_a3144` ở `x = 1104.9` bị `_isPointCoveredByRightDrawer` trả `visible: false`. Ngoài ra 5 linh kiện chưa được dàn đều vị trí sau khi thêm.<br>**Phía app:** `scene3d.js` `screenPos({ inst, part: "stick"|"lever"|"sensor" })` trước đây chỉ kiểm đúng 1 điểm tâm `anchorMesh.getWorldPosition()`, dễ trả `visible: false` nếu huy hiệu cảnh báo H1, chân cắm hoặc dây cắt qua đúng tâm.<br>**Đã sửa:**<br>• `web-ui/scene3d.js`: nâng cấp nhánh `3d` của `screenPos` cho `"stick" | "lever" | "sensor"` thử điểm tâm trước rồi lấy mẫu thêm 14 điểm phân bố trên bounding box của `anchorMesh` (theo `matrixWorld`), trả về điểm đầu tiên raycast đúng `hitKind === "instSubInteract"` (tương tự `base`).<br>• `web-ui/tests/test_p1_parts.py`: dàn 5 part ra các tọa độ tách biệt quanh board trong `P1-1` (`joystick: [-95,-30]`, 4 part số bên phải cách nhau 45 mm); thêm helper `locate_3d_part()` đóng `#studio-right-drawer`, bấm `#btn-3d-fit` và có fallback xoay nhẹ camera `#workbench-3d-canvas`, gọi trước **mỗi** thao tác linh kiện trong `P1-4`. |
| **3** | `P1-7` | **Lỗi test (Test bug)** | `P1-7` mở mẫu `10_h1_power_demo` rồi chờ `getActiveBoardId() === 'nucleo_f446re'`, nhưng board hiện tại vốn **đã là `nucleo_f446re`** từ `p1_roundtrip.zip` của `P1-6` nên điều kiện thỏa ngay lập tức trước khi mẫu mới nạp (log ghi `Đã mở 3 file từ p1_roundtrip.zip.`). Đã kiểm tra `web-ui/projectStore.js`: `F6_OMIT_WHEN_EMPTY_KEYS` đã chứa `"joysticks"` và `getWiringObject()`/`serializeVhalJson()` luôn bỏ qua khóa `joysticks` khi rỗng trên mọi đường dẫn.<br>**Đã sửa:**<br>• `web-ui/tests/test_p1_parts.py`: trong `P1-7`, tạo một tệp `.zip` dự án v3 thật (`legacy_v3_project.zip` không có part P1, `vhal.json` không có khóa `joysticks`), xóa trắng bàn bằng `#btn-project-new`, mở `legacy_v3_project.zip` qua `#input-open-zip`, chờ đúng `led_v3` & `btn_v3` (không có `joystick`) xuất hiện rồi so sánh **byte-for-byte** `serializeVhalJson()` trước và sau khi mở. |
| **4** | Chẩn đoán `[FAIL]` | **Cải tiến test (Test diagnostics)** | Cập nhật `Page` (lưu `joy_ws_history` không bị xóa bởi `clear_ws_sent`) và `fail_diag(p)` trong `web-ui/tests/test_p1_parts.py` để mọi dòng `[FAIL]` in thêm: 5 khung WS `joystick` gần nhất kèm timestamp (`last5JoyFrames`), `board.joystickStates`, và trạng thái `visible`/`hidden` của `#studio-right-drawer`. |

### Kiểm tra tĩnh sau Round 1
- `node --check web-ui/board.js`, `web-ui/app.js`, `web-ui/scene3d.js`: **PASS (`JS_OK`, exit 0)**.
- `python ast.parse` + rà soát ID DOM trên `web-ui/tests/test_p1_parts.py`: **PASS (`AST_OK`, 18/18 ID DOM hợp lệ, 0 thiếu)**.
- Chỉ chỉnh sửa tệp trong `web-ui/` (`board.js`, `app.js`, `scene3d.js`, `tests/test_p1_parts.py`, `REVIEW_P1_REPORT.md`); không chạy test UI, Chrome hay uvicorn.
