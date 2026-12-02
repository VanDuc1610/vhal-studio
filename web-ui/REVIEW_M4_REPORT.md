# Báo cáo hoàn thành Giai đoạn M4 — `web-ui/` (Gemini)

> Đối chiếu hợp đồng: `PROJECT_SPEC.md` mục 39 (39.1, 39.2, 39.5, 39.7), `coordination/BRIEF_M4_GEMINI.md`, và selector/hook nghiệm thu tại `web-ui/REVIEW_M4_CONTRACT.md` mục 6.

---

## 1. Tệp đã sửa / tạo (chỉ trong `web-ui/`)

### Đã sửa (7 tệp)
1. **`web-ui/app.js`**
   - Thêm nhóm `{ key: "rp2", label: "Raspberry Pi Pico" }` vào `BOARD_FAMILY_GROUPS` và `getBoardFamilyGroupKey()` → `#board-select` dựng `<optgroup data-board-family="rp2" label="Raspberry Pi Pico">` chứa 4 ID (`pico_sdk`, `pico_arduino`, `pico2_sdk`, `pico2_arduino`).
   - Tổng quát hóa bộ chuyển framework cùng chip theo `(family, chip)` có ≥ 2 `framework` khác nhau (`getSiblingFrameworkBoards`, `switchBoardFramework`, `getShortChipTitle`, `getFrameworkOptionLabel`/`ShortLabel`/`ToastLabel`):
     - Giữ nguyên alias `window.__vhalGetSiblingEsp32Boards`, `switchEsp32Language`, action `switchEsp32Lang`, và `#inspector-esp32-lang` cho ESP32 để không vỡ hồi quy M2.
     - Thêm thuộc tính chung `[data-board-lang-select]` trên dropdown đổi ngôn ngữ của Board Inspector; nhãn chuẩn `"Pico SDK (C — main)"` ↔ `"Arduino (C++ — setup/loop)"`.
     - Rút gọn tên trên thanh trạng thái/tiêu đề (`updateStudioChrome`): `"Pico (SDK)"`, `"Pico (Arduino)"`, `"Pico 2 (SDK)"`, `"Pico 2 (Arduino)"`.
   - Thêm khung code khởi tạo chuẩn Pico SDK trong `getBlankStarterCode()` (`#include <stdio.h>`, `#include "pico/stdlib.h"`, `stdio_init_all()`, `sleep_ms(100)`).
   - Cập nhật `parseArduinoPinToken()` nhận thêm chân `^GP(\d+)$` cho `pico_arduino` / `pico2_arduino`.
   - Cập nhật `openPartInfoModal()`: trên board Pico SDK (`framework === "pico_sdk"`), không chèn nhầm snippet STM32 HAL (ẩn nút chèn nhanh `#part-info-footer` và hiển thị ghi chú tham khảo API Pico SDK / đổi sang Arduino).
   - Bổ sung `BOARD_HINTS`, `BOARD_SPECS_TABLE` (`rp2040`, `rp2350`), đọc động `specs.unsimulated[]` trong `getBoardSpecsMeta()`, hiển thị rõ ngôn ngữ `C (Pico SDK)`, xung nhịp mặc định/tối đa (`133 MHz` / `150 MHz`), danh sách thành phần chưa mô phỏng và lý do chưa có Firmware thật (`M4b`) trong `openBoardInfoModal()`.
   - Thêm nhánh `family === "rp2"` trong Ctrl+K Command Palette (`buildCommandPaletteEntries`) với từ khóa `pico`, `pico2`, `pico 2`, `rp2040`, `rp2350`, `rp2`, `raspberry`, `rpi`, `pico sdk`, `arduino-pico`, `gp25`, `cortex-m0+`, `cortex-m33`.

2. **`web-ui/wiring.js`**
   - Cập nhật `boardShortDescVi()`, `boardFamilySubLabel()` (`"Raspberry Pi Pico"`), và `_thumbMetaForItem()` (badge `PICO` / `PICO2`, nền xanh lá PCB).
   - Cập nhật `_renderPartLibrary()`: tách nhóm `rp2Boards` khỏi `otherBoards`, gom 1 mục mỗi chip dưới tiêu đề `.palette-subhead[data-board-family="rp2"]` (`"Raspberry Pi Pico"`): đúng 2 mục `data-board-item="rp2040"` (mặc định `pico_arduino`) và `data-board-item="rp2350"` (mặc định `pico2_arduino`), tìm được bằng từ khóa `pico`, `pico2`, `rp2040`, `rp2350`, `raspberry`, `rpi`, `sdk`, `arduino`.

3. **`web-ui/visualparts.js`**
   - Thêm ánh xạ `rpi_pico: "pico_arduino"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn mục trang trí trùng `.palette-item[data-visual-ref="rpi_pico"]` khỏi thư viện linh kiện mà vẫn giữ mở được scene cũ.

4. **`web-ui/projectStore.js`**
   - Cập nhật `_generateNodeId()`: sinh `pico_1` (RP2040) và `pico2_1` (RP2350) cho chế độ nhiều board.
   - Cập nhật `formatPinFunction()`: thêm mô tả tiếng Việt cho `AGND`, `VBUS`, `VSYS`, `3V3_EN`, `ADC_VREF`, `RUN`, và mở rộng fallback bus I2C mặc định `I2C0` cho `family === "rp2"`.

5. **`web-ui/scene3d.js`**
   - Đọc rail nguồn động từ `profile.power_rails` qua `resolvePowerRail()` (`VBUS`/`VSYS` → `5V`, `AGND` → `GND`, `3V3` → `3V3`; `3V3_EN`/`ADC_VREF`/`RUN` chỉ hiển thị trong `DISPLAY_POWER_LABELS`, không nối nguồn); cập nhật `_getBoardPinWorldPos()` tự ánh xạ rail chuẩn (`5V`/`GND`) về chân header vật lý tương ứng (`VBUS`/`VSYS`/`AGND`) khi vẽ dây nguồn 3D.
   - Vẽ cạnh **castellated** mạ vàng dọc 2 mép trái/phải PCB khi `layout.castellated` bật.
   - Thêm nhánh dựng **`kind: "swd"`** (1 hàng ngang 3 chân/pad SWD mạ vàng, chỉ hình, không `hitMesh`, không rơi vào nhánh chip IC).
   - Thêm nhánh dựng MCU **`variant: "qfn"`** (thân vuông đen thấp, tiếp điểm biên sát mạch, chấm pin-1, nhãn `RP2040`/`RP2350`, không vẽ chân gull-wing LQFP).
   - Giữ nút `BOOTSEL` (`kind: "button"`, không `pin`, màu `#f8fafc`) ở nhánh chỉ hình (không tạo nút tương tác, không vào `onboardLeds()`).
   - Dịch vị trí nhãn silkscreen trên board có SWD ở cạnh dưới / `layout.model === "pico" | "pico2"` (`"Pico"` / `"Pico 2"`) để không đè lên dãy 3 chân SWD.
   - Tổng quát hóa menu chuột phải 3D đổi framework bằng `window.__vhalGetSiblingFrameworkBoards` và action `switchBoardFramework` (hoạt động cho cả ESP32 và Pico/Pico 2).
   - Kiểm tra `boardModelId()` (trả `"pico"`/`"pico2"`) và `onboardLeds()` (trả đúng 1 phần tử LED `GP25`, không có `BOOTSEL`).

6. **`web-ui/workbench2d.js`**
   - Đọc danh sách rail nguồn động từ `profile.power_rails` (`getBoardPowerRails`, `resolvePowerRail2D`) khi bố trí rail 2D, vẽ dây nguồn, ánh xạ liên kết `resolveBoardPin2D`, và dropdown dây nguồn trên Inspector.

7. **`web-ui/config.js`**
   - Sửa `isFixedClock` trong `_renderClockView()`: bỏ suy đoán cũ dựa trên `hclk == null && pclk1 == null`, chỉ cố định khi `fixed === true` hoặc `fam === "avr"`.
   - Thêm chế độ form clock theo dải khi `clock_tree.mode === "range"` / `fam === "rp2"`: hiển thị `#cfg-clock-sysclk-mhz`, nút `#btn-cfg-clock-apply-mhz`, các nút preset `48 / 125 / 133 MHz` (RP2040) và `48 / 125 / 150 MHz` (RP2350), bảng chỉ số chỉ hiện `SYSCLK` (kèm `CLK_PERI`/`CLK_USB` nếu có) thay vì 6 bus STM32, và lỗi `.config-clock-err[data-clock-error="clock_over"]` khi vượt ngưỡng.
   - Sửa `_buildInitialPinoutFromReport()`: lấy xung nhịp mặc định từ `clock_tree` (`reset_mhz`/`sysclk`) cho RP2 thay vì gán cứng `16 MHz`.
   - Bổ sung thẻ nhóm `"Onboard"` trong `_renderPinsView()` cho các chân thuộc `prof.pins` nằm ngoài header (`GP25` có `[data-onboard="LED"]`).
   - Mở rộng `inferPeriphFromSignal()` nhận tín hiệu `PWMn_A|B` (`PWM\d+_`) và `SPI\d+_`; cập nhật `_renderCompareView()` (`isSingleClock` cho `rp2`/`mode === "range"`), fallback `defaultUart` = `"UART0"`, và câu gợi ý board Generic.

### Đã tạo (2 tệp)
8. **`web-ui/tests/test_m4_boards.py`**
   - Bộ test nghiệm thu CDP (1366×768, tự dọn uvicorn/Chrome/thư mục tạm/`TEST_LOCK`) phủ 5 nhóm `M4-1` đến `M4-5` theo mục 6 của `web-ui/REVIEW_M4_CONTRACT.md` và `coordination/BRIEF_M4_GEMINI.md` (selector optgroup/palette/Ctrl+K, 3D `boardModelId`/`screenPos`/`onboardLeds`, đổi framework `[data-board-lang-select]`, starter code, Part Info & Board Info modal, chạy ví dụ `01_blink`, `02_button_pwm_adc` với GP16/GP26/GP15, `03_i2c_lm75`, `pico2_arduino`, H2 Pinout Onboard GP25 & Clock range + `clock_over`, multi-board `pico_1`/`pico2_1`, I2C `sda`/`scl`, 0 lỗi JS).
9. **`web-ui/REVIEW_M4_REPORT.md`** (báo cáo này).

---

## 2. Kiểm tra đã chạy

- Kiểm cú pháp toàn bộ 7 tệp JS đã sửa bằng `node --check`:
  - `web-ui/app.js`: **OK**
  - `web-ui/config.js`: **OK**
  - `web-ui/wiring.js`: **OK**
  - `web-ui/projectStore.js`: **OK**
  - `web-ui/scene3d.js`: **OK**
  - `web-ui/workbench2d.js`: **OK**
  - `web-ui/visualparts.js`: **OK**
- Kiểm cú pháp Python `web-ui/tests/test_m4_boards.py` bằng `ast.parse`: **OK**.
- **Test UI/CDP (`web-ui/tests/test_m4_boards.py`) chưa chạy** theo quy tắc không chạy test UI dài — **cần Claude chạy** cùng hồi quy M2/M3.

---

## 3. Điểm lệch khỏi brief / hợp đồng

- **Không có điểm lệch phá hợp đồng.**
- Lưu ý nhỏ tương thích ngược: trên ESP32, dropdown đổi ngôn ngữ giữ cả `id="inspector-esp32-lang"` (cho test M2) và `data-board-lang-select="true"` (cho selector tổng quát M4); trên RP2 dùng `id="inspector-board-lang"` kèm `data-board-lang-select="true"`.

---

## 4. Lỗi thấy ở phần của agent khác

- Chưa phát hiện lỗi chặn đường ở `c-runtime/` hay `bridge/` trong phạm vi kiểm tra tĩnh `boards.json`, `c-runtime/project/config.py`, và ví dụ `c-runtime/examples/pico*` (đã đối chiếu dữ liệu `power_rails`, `layout`, `specs.unsimulated`, `clock_tree` `mode:"range"` khớp hoàn toàn với hợp đồng mục 39).

---

## 5. R1 — Khắc phục lỗi từ `coordination/M4_FAILS_GEMINI_R1.md`

### M4-2 — Board Info modal cho `rp2040` / `rp2350` & starter code khi thay board
- **Nguyên nhân (Board Info modal):** Mục Pico/Pico 2 trong `#part-library` có nút ⓘ với cấu trúc DOM giống hệt STM32/ESP32/AVR (`web-ui/wiring.js`: `.palette-item-wrap` chứa `.palette-item` và `.part-info-btn`, click gọi `openBoardInfoModal(item.boardId)` mở `#part-info-modal`). Lỗi xảy ra do selector trong `web-ui/tests/test_m4_boards.py` viết nhầm `.palette-info-btn` thay vì `.part-info-btn`. (Xác nhận dữ liệu thật từ `boards.json` + `EmulatorBackend`: Board Info hiển thị đầy đủ `2 MB`/`4 MB`, `264 KB SRAM`/`520 KB SRAM`, `Logic 3.3 V`, `ADC: 12-bit`, `tối đa 133 MHz`/`tối đa 150 MHz`, `PIO`, và lý do `M4b`.)
- **Nguyên nhân (Ghi chú phụ — starter code):** Khi thay board đang chọn qua `placeBoard('pico2_arduino', { mode: 'replace' })` (`applyReplaceActiveBoard()` trong `web-ui/app.js`), code chỉ gọi `store.replaceBoardProfile()` mà chưa kiểm tra trường hợp `!isMulti && !isEditorDirty` và code hiện tại vẫn là khung starter chưa chỉnh sửa của board cũ (`wasBlank`), nên khi đổi từ `pico_sdk` (starter C) sang `pico2_arduino` (Arduino) vẫn giữ `firmware.c` chứa `#include "pico/stdlib.h"`.
- **Đã sửa:**
  - `web-ui/tests/test_m4_boards.py`: sửa selector `.palette-info-btn` → `.part-info-btn`, bổ sung kiểm tra `setup()` trong `code` sau khi thay sang `pico2_arduino`.
  - `web-ui/app.js`: cập nhật `applyReplaceActiveBoard()` tương tự hành vi `switchBoardFramework()` ở M2 — nếu ở chế độ 1 board, editor chưa chỉnh sửa (`!isEditorDirty`) và nội dung tệp chính khớp nguyên mẫu `getBlankStarterCode(prevBoardId)`, tự đổi tệp chính (`firmware.c` ↔ `firmware.ino`) và thay bằng `getBlankStarterCode(targetBoardId)`; nếu người dùng đã sửa code hoặc đang mở bài mẫu thì giữ nguyên.

### M4-3 — Nút GP16 trong `02_button_pwm_adc`
- **Nguyên nhân:** Khi mở ví dụ đơn tệp `02_button_pwm_adc`, `setSingleFileProject()` (`web-ui/app.js`) đã gán `resolvedWiring = profile.wiring` (có `buttons: [{ pin: "GP16", active_low: true }]`), và `board.applyWiring()` (`web-ui/board.js`) đã dựng nút GP16 kèm `data-active-low="true"` trên Virtual Board giống ESP32/AVR. Tuy nhiên, phần tử nút trong `web-ui/board.js` dùng class `.hw-btn-unit` (không phải `.button-unit`), nên các selector `#button-bank .button-unit` trong `web-ui/tests/test_m4_boards.py` đều trả về `null`.
- **Đã sửa:**
  - `web-ui/tests/test_m4_boards.py`: sửa cả 3 chỗ `#button-bank .button-unit` → `#button-bank .hw-btn-unit` (kiểm tra bàn trống M4-2 có 0 nút và kiểm tra nút GP16 active-low trong M4-3).

### Kiểm tra sau R1
- `node --check web-ui/app.js`: OK.
- Kiểm cú pháp Python (`ast.parse`) `web-ui/tests/test_m4_boards.py`: OK.
- Test UI/CDP dài (`web-ui/tests/test_m4_boards.py`): chưa chạy theo quy tắc `AGENTS.md` — cần Claude chạy lại vòng kiểm nghiệm.
