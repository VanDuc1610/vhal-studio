# Báo cáo Giai đoạn F5 — 11 linh kiện mới, Blue Pill & Thẻ tra cứu (`web-ui/`)

- **Phạm vi chỉnh sửa:** Chỉ chỉnh sửa/tạo file trong `web-ui/` (không đụng `bridge/`, `c-runtime/`, `coordination/`).
- **Trạng thái runtime khi nghiệm thu:** Bridge đã có `parts.version = 2` (25 linh kiện), board `bluepill_f103` (STM32F103C8T6) và bài mẫu `08_smart_home` / `01_blink_uart.c` — toàn bộ kiểm thử F5 đã chạy **thật end-to-end (0 SKIP)**.

---

## 1. Các file đã thay đổi / thêm mới trong `web-ui/`

| File | Thay đổi chính |
|---|---|
| `web-ui/partinfo.js` *(mới)* | Cơ sở dữ liệu tĩnh `window.VhalPartInfo` cho đủ **25 loại linh kiện** (14 cũ + 11 mới): mô tả ngắn, sơ đồ chân, nguyên lý hoạt động, đoạn code mẫu STM32 HAL (C) & ESP32 Arduino (C++), lưu ý thực tế. |
| `web-ui/index.html` | Thêm `<script defer src="partinfo.js">`, thêm modal `#part-info-modal` (ARIA dialog), cập nhật nhãn cụm `BUTTONS / DIGITAL (0..7)` và `ADC / ANALOG SENSORS`. |
| `web-ui/visualparts.js` | Xuất `VISUAL_TO_SIMULATED_PART` (`pir_hcsr501→pir`, `mq2→mq2`, `soil_moisture→soil`, `relay_1ch→relay`) và `VISUAL_TO_SIMULATED_BOARD` (`bluepill_f103→bluepill_f103`) lên `window.VhalVisualParts`; giữ nguyên mục trong `VISUAL_PARTS_CATALOG` để mở lại cảnh F4 cũ không lỗi. |
| `web-ui/projectStore.js` | Nâng `FALLBACK_PARTS_CATALOG` lên `version: 2` (25 linh kiện); thêm `countInstancesForPart()` đếm chung theo `key` cho `shape === "list"` (`buttons` tối đa 8, `adc` tối đa 4, `leds` tối đa 8) và dùng trong `addInstance` / `duplicateInstance`; khử trùng lặp khóa `list` trong `_deriveConnectionsFallback`; giữ tương thích byte-for-byte cho `vhal.json` cũ khi không dùng `lcd2004`/`ds1307`. |
| `web-ui/board.js` | Mở rộng `BTN_COUNT = 8`, `ADC_COUNT = 4` (ẩn slot phụ khi không nối); thêm công thức quy đổi tuyến tính `analogPhysicalToAdc` / `adcToAnalogPhysical` (`window.VhalBoardUtils`); cảm biến số (`detect`) dùng nút bật/tắt giữ trạng thái (`is-toggle-sensor`, không tự nhả trên `pointerup`/`blur`); cảm biến analog (`analog`) trượt theo đơn vị vật lý (`lux`, `%`, `ppm`) kèm số ADC 12-bit bên cạnh; relay (`active_level: 0`) bắt đầu ở trạng thái **MỞ**, đóng khi `gpio === 0`, mở khi `gpio === 1`; hỗ trợ LED onboard `active_low: true` (Blue Pill `PC13`); LCD 2004 tự đổi canvas động `98×20` ↔ `122×38` và cập nhật `dataset.row0..row3`; DS1307 dùng chung widget `#ds3231-module`. |
| `web-ui/parts3d.js` | Dựng 11 mô hình 3D procedural bằng `MeshLambertMaterial` (`pir`, `line`, `obstacle`, `reed`, `ldr`, `soil`, `mq2`, `rain`, `relay`, `lcd2004`, `ds1307`) với đủ điểm neo chân đúng vai trò; thêm `createResizableCanvasScreen()` tái tạo `THREE.CanvasTexture` an toàn khi `#lcd-canvas` đổi kích thước 16×2 ↔ 20×4. |
| `web-ui/scene3d.js` | Mở rộng `hwState` (`btns[8]`, `adcs[4]`, `ledsRaw[8]`, `ledsSeen[8]`); click ngắn trên cảm biến số 3D đảo trạng thái `0 ↔ 1` (đồng bộ ngược `VirtualBoard`), sáng LED báo trên mô-đun; click ngắn cảm biến analog / DS1307 mở popover trực tiếp; relay 3D đổi nhãn `OPEN`/`CLOSED` + LED báo theo mức kích thấp; hỗ trợ LED onboard `active_low` (Blue Pill `PC13`) và render linh kiện trên board Blue Pill (`RESET`, jumper `BOOT`, thạch anh `XTAL`). |
| `web-ui/wiring.js` | Gom 25 linh kiện thành 5 nhóm (**Cảm biến số**, **Cảm biến analog**, **Đầu ra**, **Màn hình**, **Thời gian**); hiển thị đếm chung `count/max` theo `key`; thêm nút `"i"` trên mỗi thẻ thư viện & mỗi dòng bảng đấu dây (không lồng `<button>`); tự ẩn các mẫu chỉ hình đã có bản mô phỏng thật khỏi lưới "chưa mô phỏng"; bổ sung `stm32f1` (`USART1..3`) vào mục chọn Serial Monitor. |
| `web-ui/workbench2d.js` | Dùng `countInstancesForPart()` cho trạng thái nút nhân bản trên inspector 2D. |
| `web-ui/app.js` | Thêm gợi ý `stm32f1` vào `BOARD_HINTS`; xuất `window.__vhalBoards`; truyền `store` vào `board.applyInstanceNames(store.scene.instances, store)`; triển khai bộ điều khiển modal `#part-info-modal` dùng thuần `textContent` (0 `innerHTML`, đóng bằng nút `×`, click nền hoặc phím `Esc`). |
| `web-ui/styles.css` | Bổ sung style cho 5 nhóm linh kiện, nút `"i"`, `#part-info-modal`, nút cảm biến giữ trạng thái, ô relay và tỷ lệ khung hình `122/38` cho LCD 2004. |
| `web-ui/tests/test_f5_parts.py` *(mới)* | Bộ kiểm thử tự động CDP (Chrome SwiftShader) cho toàn bộ tiêu chí F5 và chụp 3 ảnh nghiệm thu. |

---

## 2. Kết quả kiểm thử (chạy tuần tự)

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/partinfo.js web-ui/visualparts.js web-ui/projectStore.js web-ui/board.js web-ui/parts3d.js web-ui/scene3d.js web-ui/wiring.js web-ui/workbench2d.js web-ui/app.js
```
Kết quả: **JS_SYNTAX_OK (9/9 file, exit code 0)**.

### 2.2. Kiểm thử F5 — `web-ui/tests/test_f5_parts.py`
Lệnh chạy:
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . web-ui
```
Kết quả thật (**11/11 PASS, 0 SKIP, exit code 0**):
- `[PASS] F5-1` Danh mục v2 (25 linh kiện), 5 nhóm (`7, 7, 5, 4, 2`), đếm chung `buttons`: 2 nút + 1 PIR = `3/8`, đủ `8/8` khóa nút thêm & chặn phần tử thứ 9 theo `part.max`; 4 mục chỉ hình cũ (`pir_hcsr501`, `mq2`, `soil_moisture`, `relay_1ch`) biến mất khỏi lưới "chưa mô phỏng"; mở lại cảnh F4 cũ có `pir_hcsr501` vẫn hiển thị bình thường.
- `[PASS] F5-2` Đủ 11/11 mô hình 3D procedural và điểm neo chân khớp danh mục.
- `[PASS] F5-3` Click thật trên 3D nối PIR `OUT → PA10` (`buttons.0`, `active_low: false`), nối LDR `PA4`, Relay `PB12`, LCD 2004 & DS1307 trên `I2C1`; xuất & mở lại file ZIP giữ nguyên đúng `type` (`pir`, `ldr`, `relay`, `lcd2004`, `ds1307`).
- `[PASS] F5-4a` Click thật trên PIR 3D đảo `btn` `0 → 1 → 0` (giữ trạng thái latched).
- `[PASS] F5-4b` Click LDR 3D mở popover; đặt `50 lux` → gửi `{type: "adc", ch: 0, val: 3815}` đúng công thức tuyến tính, hiển thị `50 lux · ADC 3815`.
- `[PASS] F5-4c` Relay `active_level: 0`: `MỞ` trước khi nhận `gpio`, `ĐÓNG` khi `gpio = 0`, `MỞ` khi `gpio = 1`.
- `[PASS] F5-4d` LCD 2004 mở rộng canvas `122×38`, hiện đủ 4 hàng `dataset.row0..row3`; DS1307 dùng chung RTC và mở popover 3D.
- `[PASS] F5-5` Thẻ tra cứu `"i"` đủ 25/25 linh kiện, xác minh chống XSS (render chuỗi chứa `<img onerror=...>` thuần bằng `textContent`, 0 phần tử HTML chèn vào), đóng bằng phím `Esc`.
- `[PASS] F5-6` Chạy thật bài mẫu `08_smart_home/` trên NUCLEO-F446RE đặt trên tấm fomex 300×200 mm cùng PIR, LDR, MQ-2, Relay (`PB5`), LCD 2004, DS1307, Buzzer, LED: kéo LDR `40 lux` + bật PIR + MQ-2 `2000 ppm` → Relay đóng (`closed`), còi `2000 Hz`, LCD 2004 hiển thị 4 hàng thật: `["00:00:01  01/01", "Anh sang: 40 lux", "Den: BAT", "CANH BAO GAS"]`.
- `[PASS] F5-7` Chọn board thật `bluepill_f103`, mục chỉ hình `bluepill_f103` tự ẩn khỏi "chưa mô phỏng", chạy thật `01_blink_uart.c` (`72 MHz` trên Serial USART1), gửi `off` / `on` → LED onboard `PC13` (active-low) tắt/sáng đúng trên cả board ảo và board 3D (`emissive = 2.55`).
- `[PASS] F5-8` **0 lỗi JS không bắt được** suốt toàn bộ phiên chạy.

### 2.3. Kiểm thử hồi quy (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả thật | Ghi chú |
|---|---|---|---|
| **F4** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . web-ui` | **15/15 PASS** (exit 0) | Gồm cả G-F4-1, G-F4-2, hiệu năng 30 tấm + Final = **36 FPS** SwiftShader |
| **F3** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . web-ui` | **10/10 PASS** (exit 0) | Máy cho ăn, `pivot_door`, vỏ trong suốt, **33 FPS** SwiftShader |
| **F2** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . web-ui` | **17/17 PASS** (exit 0) | 3D wiring, `.glb` fallback, No-WebGL 2D fallback, **49 FPS** SwiftShader |
| **F1** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py .` | **13/13 PASS** (exit 0) | Đã đổi `dataset.partType` → `dataset.widgetPartType` trên widget board ảo để không trùng selector `[data-part-type="button"]` của F1 |
| **ui_check** | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . web-ui` | **56/58 PASS** | 2 mục không qua thuộc ngoài phạm vi `web-ui/`: (1) `ui_check.py` cũ kiểm đếm 6 board trong khi F5 đã thêm board thứ 7 `bluepill_f103`; (2) còn tiến trình Renode/QEMU tồn dư trên máy từ trước. Toàn bộ 56 kiểm tra giao diện (1366×768, 420px, flood, Renode, QEMU, CubeMX, chấm bài lab05/lab06) đều PASS. |

---

## 3. Ảnh chụp nghiệm thu (đã kiểm tra trực quan)

1. **Nhà thông minh trên tấm fomex (`08_smart_home` đang chạy thật — PIR, LDR, MQ-2, Relay đóng, LCD 2004 4 hàng, DS1307, Buzzer):**
   - `web-ui/ui_f5_smart_home.png` (220 KB)
2. **Board Blue Pill STM32F103C8T6 (`01_blink_uart.c` đang chạy thật — PCB xanh 53×22.8 mm, 2×20 chân, LED `PC13` sáng, jumper `BOOT`, thạch anh 8 MHz):**
   - `web-ui/ui_f5_bluepill.png` (236 KB)
3. **LCD 2004 (4×20 ký tự sắc nét trên 3D) cùng Relay, DS1307, LDR và NUCLEO-F446RE:**
   - `web-ui/ui_f5_lcd2004.png` (170 KB)

---

## 4. Sau nghiệm thu — G-F5-1 (Chuyển sang bối cảnh lab & cảnh báo đấu dây dự án)

### 4.1. Nguyên nhân & phạm vi sửa (chỉ trong `web-ui/`)
- **Nguyên nhân:** Khi đang mở dự án khác có `vhal.json` (ví dụ robot dò line) rồi bấm thẻ `.lab-card` (ví dụ `lab08_smart_home`), `vhal.json` cũ vẫn còn trong `projectFiles` và `gradeCurrentLab()` vẫn gửi `files` kèm `vhal.json` cũ (ghi đè `lab.wiring` phía bridge), khiến bài giải đúng bị chấm `0/10`.
- **Thay đổi trong `web-ui/`:**
  - `web-ui/index.html`: Thêm phần tử thông báo `#lab-project-wiring-notice` (`role="status"`, mặc định `hidden`) ngay dưới `#lab-grade-support` trong vùng bài tập.
  - `web-ui/styles.css`: Thêm style `.lab-project-wiring-notice` (nền cảnh báo hổ phách, `[hidden] { display: none; }`).
  - `web-ui/app.js`:
    - Thêm trạng thái `activeLabContext`, `projectOverridesLabWiring` và các hàm `isUsingProjectWiringForLab()`, `updateLabWiringNotice()`, `applyLabContextWiring(lab)`, `switchToLabContext(lab)`.
    - Khi người dùng bấm thẻ `.lab-card` (`selectLab(..., { persist: true, userTriggered: true })`): nếu dự án đang mở có thay đổi/cấu hình riêng (`isCustomProject`, có `vhal.json`/`scene.json`, nhiều file, lịch sử Undo hoặc editor đang dirty), hỏi xác nhận `window.confirm(...)` trước; nếu đồng ý thì chuyển về **bối cảnh lab** (code một file + đấu dây từ `lab.wiring` hoặc mặc định board, bỏ `vhal.json`/`scene.json` cũ khỏi `projectFiles` và IndexedDB). Tự động chọn lab khi đổi board (`refreshLabsForBoard`) giữ `userTriggered: false` nên không đè dự án đang mở.
    - `gradeCurrentLab()`: khi đang ở bối cảnh lab một file (không có `vhal.json` dự án đè lên), gửi `{ code, board, lab, engine, grade_id }` để runtime áp `lab.wiring` (hoặc mặc định board); khi người dùng mở dự án (zip/thư mục/kéo-thả) hoặc sửa `vhal.json` **sau khi** chọn lab, giữ ưu tiên đấu dây dự án, gửi `{ files, ... }` và hiển thị thông báo `"Đang chấm theo đấu dây của dự án, không phải của lab"`.
    - `runFirmware()`: trong bối cảnh lab một file có `lab.wiring`, tự gửi `vhal.json` tạm thời chứa `lab.wiring` tới `/api/run` mà không làm bẩn `projectFiles`.
  - `web-ui/tests/test_f5_parts.py`: Bổ sung `F5-8 (G-F5-1)` (dựng mạch robot 2 `line` + 2 `relay` có `vhal.json` riêng → bấm `lab08_smart_home` → Cancel giữ `vhal.json`, Confirm bỏ `vhal.json`/`scene.json` và áp `lab.wiring` → dán lời giải `lab08_smart_home/solutions/nucleo.c` → chấm **10/10** → mở zip dự án có `vhal.json` sau khi chọn lab → hiện đúng thông báo cảnh báo); bổ sung bước chờ danh sách option của `#board-select` trong `pickBoard` để tránh race khi trang khởi tạo.

### 4.2. Kết quả kiểm thử G-F5-1 (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả thật |
|---|---|---|
| **Kiểm tra cú pháp** | `node --check web-ui/app.js` | **PASS (exit 0)** |
| **Nghiệm thu toàn bộ F5** | `bridge\.venv\Scripts\python.exe coordination\f5_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f5_accept_out` | **17/17 PASS (exit 0)** — `s1` (7/7), `s2` (ESP32 native + QEMU), `s3` (robot dò line), `s4` (Blue Pill native + Renode), `s5` (**Lab08 qua UI: 10/10 Mô phỏng nhanh + 10/10 Renode, `no_gas` 8/10**), `s6` (8/8 nút, 4/4 ADC, xung đột LCD/RTC, mở `06_pet_feeder` giữ nguyên byte `vhal.json`), `Không lỗi JS`, `dialogs: []` |
| **Kiểm thử UI F5 + G-F5-1** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . web-ui` | **12/12 PASS (0 SKIP, exit 0)** — gồm `F5-8 (G-F5-1)` (`hadVhalBefore: true`, `keptVhalOnCancel: true`, `hasVhalAfterLab: false`, `hasSceneAfterLab: false`, `noticeHiddenInLab: true`, `lcdVisibleForLab: true`, `gradeSummary: "Xuất sắc! Đạt điểm tối đa.10 / 10 đ"`, `noticeVisibleAfterZip: true`, `noticeTextAfterZip: "Đang chấm theo đấu dây của dự án, không phải của lab"`) và `F5-9 Zero uncaught JS errors` |
