# Rà soát hợp đồng P1 (bản nháp §31) — Góc nhìn UI (`web-ui/`)

- **Phạm vi:** Rà soát chỉ đọc đối chiếu `PROJECT_SPEC.md` (§31, §20.7, §21, §30), `coordination/EXPANSION_PHASES.md`, và mã nguồn UI hiện tại (`web-ui/`).
- **Mục tiêu:** Liệt kê điểm cần sửa trong UI cho §31.7, chỉ rõ các chỗ mơ hồ/khó triển khai, chốt hook nghiệm thu chuột thật, đề xuất câu chữ sửa cho §31, và cảnh báo rủi ro với U1a/U1b.

---

## 1. Danh sách file và hàm UI phải đổi để làm §31.7

| File | Hàm / Thành phần cần thêm hoặc sửa | Việc cần làm |
|---|---|---|
| `web-ui/parts3d.js` | `buildLimitSwitch`, `buildJoystick`, `buildHallA3144`, `buildVibrationSw420`, `buildTilt`, `PARTS3D_REGISTRY` | Dựng 5 mô hình 3D thủ công theo kích thước thật, đúng `anchors` theo danh mục v4:<br>• `joystick`: nhóm xoay gimbal 2 trục (`stickPivot`) + mũ nhấn lún (`sw`), trả `interactiveMeshes: [{ mesh: stickHitMesh, subKind: "joystickStick" }]`.<br>• `limit_switch`: cần gạt có bản lề xoay (`leverPivot`), trả `interactiveMeshes: [{ mesh: leverHitMesh, subKind: "limitLever" }]` để bấm cần không kéo nhầm thân.<br>• `hall_a3144`: PCB KY-003 + cảm biến TO-92 + LED báo + khối nam châm ảo tiến lại gần khi `detected: true`.<br>• `vibration_sw420`: PCB SW-420 + ống cảm biến + biến trở + LED báo DO + hiệu ứng rung nhẹ khi đang rung.<br>• `tilt`: **nhóm xoay nội bộ (`tiltBodyPivot`) tách rời phần đế/header chân** để khi nghiêng ~45° không bung dây và không hỏng `attach`. |
| `web-ui/scene3d.js` | `createInitialHwState()` | Thêm `joysticks: [{ x: 2048, y: 2048, sw: false }, { x: 2048, y: 2048, sw: false }]`. |
| `web-ui/scene3d.js` | `_bindEvents()` (`pointerdown`, `window pointermove`, `finishPointer`) | • Xử lý `instSubInteract` cho `joystickStick` (kéo 2 trục, lò xo về `(2048, 2048)` khi nhả trừ lúc giữ `Shift`, phân biệt click SW vs kéo trục) và `limitLever` (nhấn giữ `state=1`, nhả `state=0`).<br>• Trong `instBody` (`pointerdown` dòng 4663 & `finishPointer` dòng 5142): **tách phân nhánh `detect` giữ (hold) vs bật/tắt (toggle)** thay vì ép mọi `partDef?.detect` thành `toggleButtonState`.<br>• Truyền kèm `node: instNodeId` khi `store.isMultiMode()` cho sự kiện `btn`/`joystick` từ 3D. |
| `web-ui/scene3d.js` | `_updateTooltip()`, `_openSensorPopover()`, `dblclick` | • Tooltip cho `joystickStick` ("Kéo 2 trục · Giữ Shift để giữ vị trí · Click nhấn SW") và `limitLever` ("Nhấn giữ cần gạt").<br>• Thêm `"joystick"` vào danh sách part mở floating popover khi ngăn phải đóng (cùng nhóm với `pot`, `encoder`). |
| `web-ui/scene3d.js` | `onHardwareState()`, `_applyAllHardwareStates()` | • Thêm `case "joystick":` cập nhật `hs.joysticks[ev.id]`. Trong `case "reset":` chỉ đặt `sw = false`, **giữ nguyên `x`, `y`** (như `adcs`).<br>• Trong `_applyAllHardwareStates()`: thêm nhánh `inst.type === "joystick"` gọi `built.updateState(hs.joysticks[idx])`. |
| `web-ui/scene3d.js` | `screenPos(target)`, `_publishHook()` | Thêm hỗ trợ `screenPos({ inst, part: "stick" })`, `screenPos({ inst, part: "lever" })` và getter hình học 3D (`joystickPose`, `tiltDeg`, xem mục 3). |
| `web-ui/board.js` | `constructor`, `_initJoysticks()`, `setJoystickAxes()`, `setJoystickSw()`, `setJoystickInput()`, `_scheduleJoystickSend()`, `_flushJoystickSend()` | Dựng tối đa 2 widget `.joystick-unit` (2 thanh trượt X/Y `0..4095` có số đọc + nút `SW` nhấn giữ + nút `Về giữa`, có thể kèm pad kéo 2D nhỏ), dùng cơ chế throttle `30 ms` tương tự `ADC_THROTTLE_MS` và luôn flush tin cuối. |
| `web-ui/board.js` | `_initButtons()`, `_initKeyboardShortcuts()`, `applyInstanceNames()` | Phân biệt `btnMeta[i]` kiểu **nhấn giữ (`hold`)** cho `limit_switch`, `vibration_sw420` (bấm `state=1`, nhả/leave/blur `state=0`) vs **bật/tắt (`toggle`)** cho `hall_a3144`, `tilt` (và `pir`, `line`, `obstacle`, `reed`). Hiển thị đúng nhãn nút theo hợp đồng. |
| `web-ui/board.js` | `applyWiring()`, `applyFeatureSupport()`, `resetOutputs()`, `applyInputState()`, `_syncIndexedInstanceValues()`, `getCurrentSensorEvents()` | • Ẩn/hiện `#joystick-module` theo `wiring.joysticks`, bật `phaseESectionEl`, khóa widget khi engine thiếu feature `"joystick"`.<br>• `resetOutputs()`: thả `sw = false` (giữ `x`, `y`).<br>• `applyInputState()`: khôi phục `joysticks` từ snapshot bridge.<br>• `_syncIndexedInstanceValues()`: giữ giá trị joystick theo `inst.id` khi slot dịch chuyển.<br>• `getCurrentSensorEvents()`: **có** xuất `{ type: "joystick", id, x, y, sw: 0 }` (khác `encoder`/`keypad`) để giữ giá trị trục khi đặt lúc dừng rồi Run. |
| `web-ui/index.html` | `#phase-e-modules` | Thêm `<div id="joystick-module" class="pcb-module joystick-module" hidden>` chứa `#joystick-label` và `#joystick-bank` để `app.js` / `scene3d.js` reparent từng `.joystick-unit` vào ngăn phải Thuộc tính hoặc popover 3D (không nhân đôi widget). |
| `web-ui/projectStore.js` | `FALLBACK_PART_CATEGORY`, `FALLBACK_PARTS_CATALOG`, `F6_OMIT_WHEN_EMPTY_KEYS`, `isOptionalSignalPin()` | • Nâng fallback catalog lên `version: 4` với 5 part mới (phòng bridge cũ 404).<br>• Thêm `"joysticks"` vào `F6_OMIT_WHEN_EMPTY_KEYS` để `vhal.json` v3 cũ không bị thêm `"joysticks": []`.<br>• Thêm `joystick.sw` vào `isOptionalSignalPin()`. |
| `web-ui/app.js` | `handleBoardMessage()`, `findLiveWidgetForInstance()`, `TRY_HINT_LABELS`, `substituteWiredPinsInSnippet()` | • Thêm `case "joystick":` trong `handleBoardMessage()`.<br>• Thêm nhánh `inst.type === "joystick"` trong `findLiveWidgetForInstance()`.<br>• Thêm 5 dòng gợi ý sau Run vào `TRY_HINT_LABELS` (U1b #7).<br>• Xác nhận `substituteWiredPinsInSnippet()` thay được chân đang nối cho cả 5 part (nhất là 3 chân `x`/`y`/`sw` của `joystick` trên STM32). |
| `web-ui/wiring.js` | `_thumbMetaForItem()` (`PART_THUMBS`) | Thêm nhãn icon/màu cho 5 part mới (`limit_switch`, `joystick`, `hall_a3144`, `vibration_sw420`, `tilt`) trong bảng linh kiện trái. |
| `web-ui/workbench2d.js` | `_renderInstance()` | Xem lại cắt nhãn 16 ký tự (`slice(0, 16)`) dễ cắt cụt tên tiếng Việt dài của 5 part P1; hiển thị thêm trạng thái ngắn (nếu hợp đồng yêu cầu) hoặc xác nhận 2D giữ thẻ sơ đồ chuẩn và điều khiển qua ngăn phải. |
| `web-ui/partinfo.js` | `PART_INFO` | Thêm 5 mục mới đủ 6 trường (`summary`, `pins`, `principle`, `stm32`, `arduino`, `notes`), nêu rõ cực tính `active_low` và pull-up cho từng part (và vượt qua bài kiểm tra đủ `VhalPartInfo` như T5 của F6). |
| `web-ui/styles.css` | `.joystick-unit`, `.tactile-btn.is-hold-sensor` | Style widget joystick gọn trong ngăn phải `300–360 px` và kiểu nút nhấn giữ phân biệt với nút toggle, dùng biến màu U1a (`--u-*`) đạt tương phản trên cả nền sáng và nền tối. |

*(Ghi chú: `web-ui/visualparts.js` **không cần đổi**, vì 32 mục chỉ-hình hiện tại không có mục nào trùng với 5 part P1.)*

---

## 2. Chỗ hợp đồng còn mơ hồ hoặc khó làm

### 2.1. Kéo cần joystick 2 trục trên 3D bằng chuột (§31.7)
1. **Hệ tọa độ và chiều trục X/Y chưa chốt:**
   - Trong 3D người dùng xoay camera tự do và có thể xoay module (`rot` 0/90/180/270°). Hợp đồng chưa nói **kéo chuột sang phải / lên trên** ứng với chiều tăng hay giảm của `x`, `y`:
     - Trên màn hình, `clientY` tăng khi kéo xuống. Nếu không chốt rõ *"kéo lên trên → `y` tăng lên 4095 hay giảm về 0?"*, UI 3D, thanh trượt Thuộc tính và ví dụ `11_inputs_mix` rất dễ bị ngược chiều nhau.
   - **Chiếu theo màn hình vs chiếu lên mặt bàn 3D:** Nếu raycast mặt phẳng cục bộ của joystick, khi camera ở góc thấp gần ngang bàn, di chuyển chuột vài pixel sẽ nhảy ra vô cực. Cách ổn định nhất là **tính theo độ lệch pixel màn hình `(dx, dy)` tính từ điểm `pointerdown`** với bán kính chuẩn `R ≈ 50–60 px` (hoặc chiếu vector phải/lên của camera sang hệ trục XZ cục bộ của module rồi chuẩn hóa theo `R`).
   - **Miền hình tròn hay hình vuông:** Nếu kẹp hình tròn (`hypot(nx, ny) <= 1`), kéo chéo 45° chỉ đạt tối đa ~3496 ở cả X và Y, không chạm được `(4095, 4095)`. Nên **kẹp độc lập từng trục theo hình vuông** `[0..4095]` cho giá trị ADC gửi đi, còn góc nghiêng hình học 3D kẹp tổng ≤ 28° cho tự nhiên.
2. **Xung đột "Click núm nhấn SW" vs "Kéo cần 2 trục" (lỗi nghiêm trọng nếu chép nguyên cách làm `encoderKnob`):**
   - Ở `scene3d.js:4468`, `encoderKnob` gửi `sw: 1` **ngay lúc `pointerdown`**, sau đó nếu kéo > 8 px mới gửi `sw: 0`.
   - Nếu làm y hệt cho `joystick`, **mỗi lần kéo cần sẽ bắn 1 xung giả `sw: 1 → 0` kích EXTI cạnh xuống** — trong ví dụ `11_inputs_mix` (*"nhấn SW thì về giữa"*), kéo joystick sẽ kích nhầm lệnh về giữa!
   - Cần chốt 1 trong 2 cách không bắn xung giả:
     - **Cách khuyến nghị:** Ở `pointerdown` trên `stickHitMesh` **chưa gửi `sw: 1` ngay**. Nếu di chuyển > 5 px → vào chế độ kéo 2 trục (tuyệt đối không gửi `sw`). Nếu nhả chuột (`pointerup`) mà di chuyển ≤ 5 px → gửi xung click `sw: 1`, sau ~80–100 ms gửi `sw: 0`. Nếu đứng yên (≤ 5 px) quá ~150 ms → gửi `sw: 1` để hỗ trợ giữ SW trên 3D và thả `sw: 0` ở `pointerup`. (Ngoài ra, nút `SW` trong bảng Thuộc tính luôn là nhấn giữ trực tiếp không trễ.)
3. **"Lò xo về giữa" và "Giữ Shift thì cần ở yên chỗ":**
   - Chưa rõ kiểm tra `Shift` ở thời điểm nào: nên chốt là **kiểm tra `e.shiftKey` tại thời điểm `pointerup`** (thả chuột trong khi đang giữ `Shift` thì giữ nguyên `(x, y)`, không giữ `Shift` thì trả ngay về `(2048, 2048)`). Khi `pointercancel` hoặc cửa sổ `blur` → luôn bật về `(2048, 2048)` để tránh kẹt cần.
   - **Thanh trượt X/Y trong bảng Thuộc tính** phải **giữ nguyên** giá trị vừa kéo (không tự bật lò xo về giữa), nếu không người dùng không thể chỉnh cùng lúc cả X và Y ở chế độ 2D, và cũng mâu thuẫn với yêu cầu Stop/Run giữ giá trị (§31.6). Nên thêm nút `"Về giữa"` để đưa nhanh về `(2048, 2048)`.
   - Chưa rõ kéo phần nào để **di chuyển module joystick** trên bàn 3D: cần chốt kéo **mũ cần (`joystickStick`)** khi đã nối dây = điều khiển trục; kéo **đế PCB (`instBody`)** = di chuyển/gắn module.

### 2.2. Tần suất gửi tin `joystick` khi kéo
- §31.3 và §31.7 chưa quy định giới hạn tần suất gửi tin. Màn hình 120–240 Hz bắn `pointermove` rất dày; gửi thô mỗi frame sẽ làm nghẽn `/ws` và hàng đợi QEMU/Renode.
- **Đề xuất chốt theo chuẩn `ADC_THROTTLE_MS` đang dùng trong `board.js`:**
  - Gửi gộp cả 2 trục trong **1 tin** `{"type": "joystick", "id": i, "x": ..., "y": ...}` với throttle **30–50 ms** (khuyến nghị `30 ms` thống nhất với `pot`, bỏ qua nếu `(x, y)` không đổi).
  - **Luôn gửi ngay (flush, bỏ qua throttle)** khi: nhả chuột `pointerup` (cả trường hợp bật về `2048, 2048` lẫn giữ `Shift`), sự kiện `change` của thanh trượt, và mọi thay đổi `sw` (`0 ↔ 1`).

### 2.3. Hình nghiêng của cảm biến nghiêng (`tilt`, SW-520D)
- §31.7 chỉ ghi *"hình 3D nghiêng theo"*, còn 3 điểm cần chốt:
  1. **Nghiêng nội bộ, không nghiêng `node.root`:** Nếu xoay cả instance, các chân `pinMeshes` và đầu dây sẽ xoay lệch khỏi mặt bàn/lơ lửng và hỏng gắn bề mặt (`inst.attach`). Cần chốt: **đế và hàng chân đứng yên, chỉ thân ống cảm biến bên trên bản lề nội bộ nghiêng một góc cố định (VD `45°`)** quanh trục Z cục bộ.
  2. **Click trực tiếp trên 3D:** Giống `pir`/`reed` (§20.7), click ngắn lên thân cảm biến `tilt` trên 3D cũng bật/tắt trạng thái nghiêng, đồng bộ với nút `"Nghiêng"` trong Thuộc tính.
  3. **Ở chế độ 2D (mặc định U1a):** Thẻ sơ đồ 2D không xoay theo — người dùng quan sát và bấm `"Nghiêng"` ở ngăn phải Thuộc tính (có thể thêm chấm/nhãn màu nhỏ trên thẻ 2D nếu muốn, nhưng không bắt buộc xoay thẻ 2D vì sẽ làm rối dây nối).

### 2.4. Nút "Rung" (SW-420), "Công tắc hành trình" (`limit_switch`) — giữ vs bật/tắt và thiếu trường trong catalog
- **Mâu thuẫn với kiến trúc `detect` hiện tại:** Trong `board.js:422` và `scene3d.js:5144`, **bất kỳ part nào có `part.detect` đều tự động chạy kiểu bật/tắt (toggle)**.
- Ở P1 (§31.2 + §31.7), cả 4 part dùng `buttons` đều có `detect`, nhưng chia 2 hành vi khác hẳn nhau:
  - **Nhấn giữ (momentary/hold):** `limit_switch` (*"click cần gạt thì chạm, nhả thì thôi"*), `vibration_sw420` (*"nút 'Rung' (giữ để rung)"*).
  - **Bật/tắt (toggle):** `hall_a3144` (*"Đưa nam châm lại gần (bật/tắt)"*), `tilt` (*"Nghiêng (bật/tắt)"*).
- **Thiếu khóa dữ liệu trong `GET /api/parts`:** Nếu runtime không thêm trường như `detect_mode: "hold" | "toggle"` (mặc định `"toggle"` cho F5 cũ), UI buộc phải hard-code tên `type` rải rác ở 3 file (`board.js`, `scene3d.js`, `app.js`).
- **Tương tác 3D với `vibration_sw420` và `limit_switch` khi kéo di chuyển vật:**
  - Hiện `button` (`scene3d.js:4665`) gửi `btn state=1` ngay lúc `pointerdown` trên `instBody`, nên kéo di chuyển nút lúc đang chạy sẽ bấm nhầm nút.
  - Với `limit_switch`: tách sub-mesh cần gạt (`limitLever`) giải quyết triệt để (giữ cần gạt = chạm, kéo thân = di chuyển).
  - Với `vibration_sw420`: cần chốt có tách sub-mesh ống rung trên 3D để nhấn giữ không, hay trên 3D chỉ nhấn giữ nút `"Rung"` ở bảng Thuộc tính (hoặc giữ trên ống cảm biến 3D tách khỏi đế PCB — khuyến nghị tách sub-mesh ống cảm biến để nhất quán với `limit_switch` và dễ test chuột thật trên 3D).
- **Nhãn nút trên `board.js`:** §31.2 ghi `detect` của Hall là `"Có nam châm"`, còn §31.7 ghi nút là `"Đưa nam châm lại gần"` (khá dài trong ô nút `.tactile-btn`). Cần chốt dùng chung chuỗi ngắn hoặc tách rõ `detect` (trạng thái) và nhãn nút.

### 2.5. Các điểm chưa khớp khác phát hiện khi đối chiếu code
1. **Chưa chốt tên `role` và `field` của chân trong danh mục v4 (§31.2 vs §31.3):**
   - Bảng §31.2 ghi `C`, `OUT`, `DO`, `Chân`, `VRx`, `VRy`, `SW`, trong khi `vhal.json` ở §31.3/§31.4 dùng `pin` (cho 4 part `buttons`) và `x`, `y`, `sw` (cho `joystick`).
   - Toàn bộ 4 part `buttons` ở F5 (`pir`, `line`, `obstacle`, `reed`) đều dùng `role: "pin"`, `field: "pin"` và chỉ đổi `label`. Cần ghi rõ `role` chính xác để `parts3d.js` (`anchors`) và `p1_accept_final.py` (`screenPos({ inst, role })`) không lệch tên.
2. **Nhầm lẫn câu chữ *"như `encoder`"* ở §31.6 và thiếu schema `input_state` cho `joystick`:**
   - §21.6 và `test_f6_parts.py` T4 quy định **`encoder` không cache giá trị lúc dừng**. Thứ cần làm theo cho `joystick` là **`adc` (`pot`)** (chỉ giữ `x`, `y`; không giữ `sw` khi Stop/Run lại).
   - §31.6 chưa quy định tên khóa và cấu trúc của `joystick` trong gói `input_state` (bridge → UI) để `board.applyInputState()` khôi phục đúng khi tải lại trang hoặc đổi node ở G1 (VD: `input_state.joysticks = [{"x": 2048, "y": 2048, "sw": 0}]`).
3. **Ví dụ `11_inputs_mix` bắt buộc kèm `scene.json`:**
   - Vì 4 part P1 dùng chung `buttons` trong `vhal.json`, nếu chỉ mở `vhal.json` không có `scene.json`, `projectStore.js` sẽ dựng chúng thành `button` thường thay vì `limit_switch`/`hall_a3144`/`vibration_sw420`/`tilt`.

---

## 3. Hook mới cần cho nghiệm thu chuột thật (`p1_accept_final.py`)

Theo quy ước hiện có trong `scene3d.js:5895-6214` (`screenPos({ inst, knob: true })`, `screenPos({ inst, key })`, `motorDeg`, `stepperDeg`), cần bổ sung các hook sau:

### 3.1. Mở rộng `window.__vhalScene3d.screenPos(target)`
| Gọi hook | Mục tiêu trả về `{ x, y, visible }` | Dùng trong nghiệm thu chuột thật |
|---|---|---|
| `screenPos({ inst, part: "stick" })` *(alias `{ inst, stick: true }`)* | Tâm mũ cần gạt 3D của `joystick` (`subKind: "joystickStick"`, có kiểm che khuất raycast) | CDP `click_xy` để nhấn `sw`; CDP `mousePressed` → `mouseMoved` → `mouseReleased` (có/không giữ `Shift`) để kéo 2 trục |
| `screenPos({ inst, part: "lever" })` *(alias `{ inst, lever: true }`)* | Tâm cần gạt kim loại 3D của `limit_switch` (`subKind: "limitLever"`) | CDP `mousePressed` (chạm → dừng motor) → `mouseReleased` (nhả) |
| `screenPos({ inst, part: "sensor" })` *(tùy chọn cho SW-420)* | Tâm ống rung trên PCB `vibration_sw420` (`subKind: "vibSensor"`) nếu hỗ trợ nhấn giữ rung trực tiếp trên 3D | CDP nhấn giữ rung trên 3D không bị kéo nhầm module |
| `screenPos({ inst, part: "base" })` | Đế PCB (`hitKind === "instBody"`) không trúng `instSubInteract` | CDP kéo di chuyển `joystick`/`limit_switch` trên bàn 3D mà không bấm nhầm cần gạt |
| `screenPos({ inst, role })` *(đã có)* | Chân cắm 3D (`x`/`y`/`sw`/`pin`/`vcc`/`gnd`) | CDP click nối dây 3D (gồm cả nối `vcc` vào `5V` để kiểm cảnh báo H1!) |

*(Lưu ý: với `hall_a3144` và `tilt`, `screenPos({ inst })` hiện có đã đủ để click bật/tắt trên 3D.)*

### 3.2. Getter trạng thái hình học 3D trên `window.__vhalScene3d`
- `joystickPose(instId)` → `{ x, y, sw, tiltXDeg, tiltZDeg }`: xác minh cần 3D thực sự nghiêng khi kéo, tự trả về `(2048, 2048)` / `(0°, 0°)` khi nhả chuột, và giữ nguyên góc + giá trị khi thả kèm `Shift`.
- `tiltDeg(instId)` → `number` (VD `0` hoặc `45`): xác minh tự động yêu cầu *"hình 3D nghiêng theo"* mà không phải chỉ kiểm tra bằng mắt.
- `partVisualState(instId)` *(hoặc `limitPressed(instId)`)*: trả `{ active: boolean }` cho 4 part `buttons` (cần gạt đang gập, nam châm đang áp sát, ống rung đang rung/LED sáng, cảm biến đang nghiêng).

### 3.3. Thuộc tính DOM ổn định cho ngăn phải Thuộc tính (chế độ 2D và 3D)
- Widget `.joystick-unit[data-joystick-id="<idx>"]`:
  - `input[data-joy-axis="x"]`, `input[data-joy-axis="y"]` (giá trị `0..4095`);
  - `button[data-joy-action="sw"]` (có `aria-pressed`);
  - `button[data-joy-action="center"]` (nút về giữa).
- Nút cảm biến số `.tactile-btn[data-btn-id="<idx>"]`: giữ `data-widget-part-type`, thêm `data-detect-mode="hold|toggle"` và `aria-pressed="true|false"`.
- **Lưu ý U1a:** Vì bàn mạch mở mặc định ở **2D**, `screenPos(...)` trả `visible: false` khi `mode === "2d"`; `p1_accept_final.py` cần chuyển sang 3D trước khi thao tác trên mô hình 3D, đồng thời có thể kiểm thêm 1 lượt điều khiển bằng ngăn phải ở 2D.

---

## 4. Đề xuất câu chữ sửa cho mục 31

### Đề xuất 1 — §31.2: Chốt `role`/`field` và thêm `detect_mode`
- **Sửa/bổ sung vào §31.2:**
  > - Quy ước chân (`role` / `field` trong danh mục và `vhal.json`):
  >   - 4 part dùng `buttons`: `role: "pin"`, `field: "pin"`, `need: "in"` (chỉ khác nhãn hiển thị `label`: `C`, `OUT`, `DO`, `Chân`) và `role: "gnd"` (thêm `vcc` cho `hall_a3144`, `vibration_sw420`).
  >   - `joystick`: `x` (`label: "VRx"`, `need: "adc"`), `y` (`label: "VRy"`, `need: "adc"`), `sw` (`label: "SW"`, `need: "in"`, `optional: true`), `vcc`, `gnd`.
  > - Trường `detect_mode` cho các part có `detect`: `"hold"` (nhấn giữ) với `limit_switch` và `vibration_sw420`; `"toggle"` (bật/tắt, mặc định nếu bỏ trống) với `hall_a3144`, `tilt` và các part F5 cũ.
  > - `popular`: mặc định `false` cho cả 5 part mới (giữ gọn tab "Hay dùng" của U1b).
- **Lý do:** Tránh lệch tên chân giữa runtime, `parts3d.js` và script `screenPos({inst, role})`; loại bỏ việc hard-code phân loại giữ/bật-tắt rải rác trong `board.js` và `scene3d.js`.

### Đề xuất 2 — §31.3: Chốt chiều trục, miền giá trị và tần suất gửi tin `joystick`
- **Bổ sung vào §31.3:**
  > - Quy ước trục khi kéo trên UI: tâm nghỉ `(2048, 2048)`; kéo sang phải tăng `x` (`0 → 4095`), kéo lên trên tăng `y` (`0 → 4095`) *(hoặc giảm `y` về `0` nếu bám sát chiều biến trở KY-023 — chọn thống nhất một chiều cho cả UI và `11_inputs_mix`)*. Miền giá trị ADC kẹp theo hình vuông `0..4095` mỗi trục để kéo chéo đạt biên tối đa; góc nghiêng 3D kẹp hình tròn ≤ 28°.
  > - Tần suất gửi tin từ UI: gộp 2 trục vào 1 tin `{"type": "joystick", "id": i, "x": ..., "y": ...}`, giới hạn tối đa mỗi **30 ms** một tin khi đang kéo (bỏ qua nếu không đổi); luôn gửi ngay (không chờ throttle) tin cuối khi nhả chuột, khi `change` thanh trượt, và mọi thay đổi `sw`.
- **Lý do:** Đảm bảo không ngược trục giữa UI và ví dụ, không nghẽn WebSocket/Renode/QEMU khi kéo chuột nhanh, và tin cuối cùng luôn tới firmware.

### Đề xuất 3 — §31.6: Sửa câu *"như `encoder`"* và chốt schema `input_state`
- **Sửa dòng 1 của §31.6:**
  > - Tin `joystick` chuyển tiếp xuống firmware. Cache giá trị trục `(x, y)` cuối theo `node` + `id` và phát lại khi Run lại (16.6, 23.x), **như `adc` (biến trở)**; `sw` luôn đặt về `0` khi Stop/Run lại.
  > - Trong gói `input_state` gửi lên UI, thêm trường `"joysticks": [{"x": 2048, "y": 2048, "sw": 0}, ...]` theo thứ tự `id`.
- **Lý do:** Theo §21.6, `encoder` không cache giá trị lúc dừng; việc chỉ định rõ schema `input_state.joysticks` giúp Codex và Gemini khớp ngay vòng đầu.

### Đề xuất 4 — §31.7: Làm rõ thao tác 3D/2D và hành vi `Shift`, `tilt`, `limit_switch`, `vibration_sw420`
- **Thay phần điều khiển trong §31.7 bằng:**
  > - Hình 2D/3D cho 5 part, đúng chân theo danh mục (ở 2D dùng thẻ sơ đồ chuẩn và điều khiển qua tab Thuộc tính ở ngăn phải).
  > - `joystick`: trên 3D, kéo mũ cần (> 5 px) điều khiển 2 trục (không kích nhầm `sw`); nhả chuột tự về `(2048, 2048)` trừ khi đang giữ `Shift` lúc nhả chuột (`pointerup`). Click ngắn vào mũ cần (≤ 5 px) gửi xung nhấn `sw`; muốn nhấn giữ `sw` lâu dùng nút `SW` ở Thuộc tính (hoặc giữ yên mũ cần > 150 ms). Kéo phần đế PCB di chuyển module. Bảng Thuộc tính có 2 thanh trượt X/Y (giữ nguyên vị trí, không tự bật lò xo), nút `Về giữa` và nút `SW` (nhấn giữ).
  > - `limit_switch`: trên 3D nhấn giữ cần gạt (vùng hit riêng tách khỏi thân để kéo thân không gây chạm nhầm), nhả thì thôi; nút trong Thuộc tính cũng là nhấn giữ (`"Chạm"`).
  > - `hall_a3144`: nút `"Nam châm"` / `"Đưa nam châm lại gần"` (bật/tắt) trong Thuộc tính và click trên thân 3D đồng bộ bật/tắt.
  > - `vibration_sw420`: nút `"Rung"` (**giữ để rung**) trong Thuộc tính (và nhấn giữ ống cảm biến trên 3D).
  > - `tilt`: nút `"Nghiêng"` (bật/tắt) trong Thuộc tính và click trên thân 3D đồng bộ bật/tắt; phần thân ống cảm biến bên trên bản lề nội bộ nghiêng **45°** (đế và chân cắm giữ nguyên vị trí dây).
  > - Thẻ thông tin linh kiện (`partinfo.js`) có đủ 6 mục, giải thích rõ `active_low` và pull-up cho từng part; cập nhật gợi ý sau Run (U1b) cho 5 part mới.
- **Lý do:** Loại trừ toàn bộ lỗi tương tác dễ gặp (kéo joystick bấm nhầm SW, kéo công tắc chạm nhầm, nghiêng module bung dây, thanh trượt 2D tự nảy về giữa).

### Đề xuất 5 — §31.5 & §31.8: Ghi rõ `scene.json`, `code_pins` và hook nghiệm thu
- **Bổ sung vào §31.5:**
  > - Mỗi ví dụ `11_inputs_mix` đi kèm `scene.json` khai báo đúng `type` của 4 part dùng chung `buttons`.
  > - Bổ sung từ khóa nhận dạng hằng chân cho 5 part P1 vào `project.code_pins` (U1b) để "Nối theo code" hoạt động nhất quán.
- **Bổ sung vào §31.8 mục 5:**
  > - `p1_accept_final.py` chạy bằng chuột thật qua hook `screenPos({inst, part: "stick"|"lever"})`, `joystickPose(instId)`, `tiltDeg(instId)` (chuyển sang chế độ 3D trước khi thao tác trực tiếp trên mô hình 3D).
- **Lý do:** Đảm bảo ví dụ mở lên đúng hình 5 part mới và giữ trải nghiệm liền mạch với U1b.

---

## 5. Rủi ro với U1a / U1b (bố cục, ngăn phải, bảng linh kiện)

1. **Ngăn phải (`#studio-right-drawer`, mặc định `360 px`, kéo hẹp tới `300 px`) ở màn hình chuẩn `1366×768`:**
   - **Độ cao và tràn ngang của widget Joystick:** Khi chọn `joystick` trong ngăn phải, phần trên đã có Tên + 3 chân tín hiệu (`VRx`, `VRy`, `SW`) + 2 dây nguồn (`VCC`, `GND`) + khối `Điện` H1 (nếu có cảnh báo 5 V trên board 3,3 V) + hàng 5 nút thao tác → đẩy `#inspector-live-wrap` xuống dưới nếp gấp. Ở `min-width: 300 px`, bố cục `.joystick-unit` phải thật gọn (2 thanh trượt xếp dọc + 1 hàng nút `SW` & `Về giữa`, rộng ≤ `260 px`, không dùng hàng ngang nhiều phần tử dễ tràn).
   - **Tương phản 2 chủ đề Sáng / Tối (`light` / `dark` của U1a):** Các widget board cũ có nhiều màu cứng nền tối; widget `.joystick-unit` và nút `.is-hold-sensor` mới **bắt buộc dùng biến CSS `--u-*` của U1a** để đạt tương phản WCAG AA trên cả hai nền.
   - **Ngăn phải overlay che mục tiêu 3D:** Vì `#studio-right-drawer` nổi đè bên phải (`position: absolute; right: 0; z-index: 45`), linh kiện mới được `findFreeTablePos()` đặt bên phải board có thể nằm dưới ngăn phải khi ngăn đang mở. Test chuột thật cần đóng ngăn phải (hoặc căn lại camera) trước khi kéo cần 3D.
   - **Trường hợp mở đồng thời công cụ H2 dưới bàn (cao 40%) + ngăn phải:** Khoảng trống bàn 3D bị thu hẹp theo cả 2 chiều; cần đảm bảo vùng kéo cần `R ≈ 50 px` vẫn nằm gọn trong vùng canvas nhìn thấy.

2. **Bảng linh kiện trái (`#studio-palette`, rộng `240 px`, tab `Hay dùng · Tất cả · Vật liệu`):**
   - **Độ dài nhóm & tên hiển thị:** Nhóm `Nhập liệu` tăng 4 → 6 mục, nhóm `Cảm nhận` tăng 11 → 14 mục. Cần đặt `title` ngắn kiểu U1b ("Chức năng — Mã", VD `"Cảm biến Hall — A3144"`, `"Cảm biến rung — SW-420"`) để thẻ không phình thành 3 dòng trong cột `240 px`.
   - **Tab `Hay dùng`:** Không nên tự bật `popular: true` cho cả 5 part mới để tránh làm loãng danh sách cốt lõi của U1b.
   - **Bộ đếm `buttons` dùng chung (`max: 8`):** U1b ẩn `0/8` và hiện khi `≥ 1`. Vì 9 loại linh kiện cùng chia sẻ `key: "buttons"`, khi đặt 1 `hall_a3144` thì cả 8 thẻ kia cũng đồng loạt hiện `1/8`. Đây là hành vi đúng quy tắc, nhưng tooltip nên ghi rõ `"Đã dùng 1 / tối đa 8 (nhóm ngõ vào số)"` để người mới không nhầm.
   - **Tìm kiếm không dấu & `Ctrl+K` (U1b #2, #3):** Phụ thuộc hoàn toàn vào `tags` runtime trả từ `GET /api/parts`; cần đủ từ khóa tiếng Việt không dấu (`"hanh trinh"`, `"can gat"`, `"nam cham"`, `"rung"`, `"nghieng"`) và mã module (`"ky023"`, `"a3144"`, `"sw420"`, `"sw520"`).

3. **Bàn 2D mặc định (U1a) và tính năng U1b ("Nối theo code", Thẻ thông tin, Gợi ý sau Run):**
   - **Cắt nhãn trên thẻ 2D (`workbench2d.js:1601`):** `slice(0, 16)` sẽ cắt cụt các tên như `"Công tắc hành trình"` → `"Công tắc hành tr"` hoặc `"Cảm biến nghiêng SW-520D"` → `"Cảm biến nghiêng"`. Nên rút gọn tên mặc định của instance hoặc nới nhẹ hiển thị/tooltip trên thẻ 2D khi triển khai P1.
   - **Khả năng khám phá điều khiển ở 2D:** Vì U1a mặc định mở 2D, người dùng đặt `joystick` ở 2D sẽ không thấy cần 3D để kéo ngay. Bắt buộc cập nhật `TRY_HINT_LABELS` (U1b #7) và mở sẵn tab Thuộc tính khi click thẻ 2D để người dùng thấy ngay thanh X/Y, nút `SW`, nút `Rung`, `Nghiêng`, `Nam châm`.
   - **Thay thế chân sống trong Thẻ thông tin (`app.js:6169`):** `substituteWiredPinsInSnippet()` hiện mới thay chân STM32 khi có 1 chân (`entries.length === 1`). Với `joystick` (3 chân), cần viết code mẫu khớp quy tắc hoặc mở rộng nhẹ hàm này để nút `"Chèn vào code"` của U1b #8 dùng đúng chân người dùng đã nối.
