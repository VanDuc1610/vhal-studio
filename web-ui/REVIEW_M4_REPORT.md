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
