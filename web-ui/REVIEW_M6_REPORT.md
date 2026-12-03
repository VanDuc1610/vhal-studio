# Báo cáo triển khai Giai đoạn M6 — `web-ui/` (Gemini)

> Cập nhật: 03/12/2026 · Phạm vi: `web-ui/` theo `PROJECT_SPEC.md` mục 41 (41.9 & 41.10) và `coordination/BRIEF_M6_GEMINI.md` cho hai board **`nucleo_h743zi2`** (`stm32h7`) và **`nucleo_h563zi`** (`stm32h5`).

---

## 1. Tệp đã sửa / tạo

- **`web-ui/app.js`**
  - Thêm `<optgroup>` `STM32H7` và `STM32H5` ngay sau `STM32G4` trong `BOARD_FAMILY_GROUPS`.
  - Bổ sung `BOARD_HINTS` và `BOARD_SPECS_TABLE` cho `stm32h7`, `stm32h5`, `nucleo_h743zi2` (Flash 2 MB, RAM 1 MB, 480 MHz, ADC 16-bit, LD1/LD2/LD3 PB0/PE1/PB14, B1 PC13 kích cao, USART3, FDCAN1–2) và `nucleo_h563zi` (Flash 2 MB, RAM 640 KB, 250 MHz, ADC 12-bit, LD1/LD2/LD3 PB0/PF4/PG4, B1 PC13 kích cao, USART3, FDCAN1–2).
  - Thêm starter code cho `stm32h7` và `stm32h5` trong `getBlankStarterCode()`: chép nguyên phần `SystemClock_Config()` từ `c-runtime/examples/nucleo_h743zi2/01_blink.c` (kèm `#include "main.h"`, `#include "stm32h7xx_hal.h"`, `HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)`, `MX_GPIO_Init` nháy LD1) và `c-runtime/examples/nucleo_h563zi/01_blink.c` (kèm `#include "main.h"`, `#include "stm32h5xx_hal.h"`, không có `HAL_PWREx_ConfigSupply`, `MX_GPIO_Init` nháy LD1).
  - Bổ sung `ADC ${adc_bits}-bit` vào `.inspector-board-specs`; thêm dòng thông báo `.inspector-engine-reason[data-engine-reason="1"]` hiển thị `emulator.reason` trong Inspector khi `emulator.available === false` (song song với mục `"Firmware thật"` trong Modal Thông tin board — không rẽ nhánh theo `family`).
  - **Sửa lỗi gắn nhầm từ khóa `nucleo64`** trong `buildCommandPaletteEntries()` (Ctrl+K): tách điều kiện `idName.includes("nucleo")` khỏi `model === "nucleo64"`; thêm từ khóa `nucleo144`, `nucleo-144`, `zio`, `h7`, `h743`, `stm32h7`, `480mhz`, `cortex-m7`, `16bit`, `mb1364`, `h5`, `h563`, `stm32h5`, `250mhz`, `cortex-m33`, `mb1404`, `fdcan`.
  - Xuất thêm hook `window.__vhalStudio.refreshEngineUI()` phục vụ kiểm thử động trạng thái `emulator.available` / `reason`.

- **`web-ui/wiring.js`**
  - Cập nhật `boardShortDescVi()`, `boardFamilySubLabel()`, `_thumbMetaForItem()` (badge `H7` / `H5` cho `layout.model === "nucleo144"`), `stmFamilyRank()` (`stm32h7` → 5, `stm32h5` → 6 ngay sau `stm32g4`).
  - **Sửa lỗi gắn nhầm từ khóa `nucleo64`** trong tìm kiếm Palette trái; thêm từ khóa cho `nucleo144`, `stm32h7`, `h743`, `stm32h5`, `h563`.

- **`web-ui/scene3d.js`**
  - Hỗ trợ đầy đủ mô hình 3D `layout.model === "nucleo144"` theo dữ liệu động trong `layout`:
    - Vẽ vạch silkscreen phân cách khối ST-LINK ở phía trên (tương phản màu PCB sáng `#f2f5f8`) và đặt nhãn silkscreen (`NUCLEO-H743ZI2` / `NUCLEO-H563ZI`) ở vùng trống giữa MCU và hàng LED/nút để không đè cổng RJ45 / USB cạnh dưới.
    - Dựng vỏ kim loại cổng Ethernet **RJ45** (`kind: "jack"`, `variant: "rj45"`) kèm miệng cắm và 2 LED báo trạng thái trang trí.
    - Tự nhận diện cổng **USB-C** khi `variant === "usbc"` hoặc nhãn chứa `USB-C` (cho `nucleo_h563zi`).
    - Bổ sung nhãn nguồn hiển thị `NRST`, `5V_EXT`, `5V_STLK` vào `DISPLAY_POWER_LABELS`.
    - Các đầu nối Zio (`female`) + morpho (`male`), 3 LED màu onboard (`LD1`/`LD2`/`LD3`), và B1 kích cao (`active_low: false`) đều dựng động theo `layout.headers` và `layout.parts`.

- **`web-ui/workbench2d.js`**
  - Giữ bố cục 2D gọn theo `profile.pins[]` (76 chân H743 / 80 chân H563, đọc được ở 1366×768) với `data-board-model="nucleo144"`; thêm vạch nhận diện `ST-LINK` phía trên và 3 chấm chỉ báo màu LED onboard ở giữa bo 2D (không đè cột chân).

- **`web-ui/config.js`**
  - Thanh `#config-board-specs`: bổ sung hiển thị `ADC ${adc_bits}-bit` (VD `ADC 16-bit` trên H743).
  - **H2 Clock (`_renderClockView`):**
    - Nới trần ô nhập nhanh `#cfg-clock-sysclk-mhz` động theo `tree.max.sysclk` / `specs.clock_mhz` (không còn kẹt ở 300 MHz); fallback tần số reset đọc từ `tree.reset_mhz` (`64` MHz cho H7, `32` MHz cho H5).
    - Đọc động nguồn `#cfg-clock-source` và `#cfg-clock-pll-src` từ `tree.sources` / `tree.pll_sources` (gồm `csi`).
    - Mở rộng `DIVP1` (`#cfg-clock-p`: `1..128`), `DIVQ1` (`#cfg-clock-q`: `1..128`) và hiển thị thẻ `PLL1Q` khi có.
    - Dựng động `#cfg-clock-apb3` / `#cfg-clock-apb4` và thẻ `[data-clock-metric="pclk3"]` / `[data-clock-metric="pclk4"]` theo `tree.buses` (H563 tự ẩn `apb4` và `pclk4`).
    - Thêm `#cfg-clock-vos` (`0..3`) với nhãn lấy động từ `tree.vos_limits`, đổi giá trị gọi ngay `applyPll()` (giống `#cfg-clock-boost`); lỗi `clock_vos` hiển thị qua `.config-clock-err[data-clock-error="clock_vos"]`.
    - Thêm `#cfg-clock-hsidiv` khi `config.hsidiv` có trong cây hoặc `chip` là `h5` / `g0` (H5 mặc định `/2` = 32 MHz, G0 mặc định `/1`), đổi giá trị gọi ngay `applyPll()`.
  - **H2 So sánh (`_renderCompareView`):** tự thêm dòng `PCLK3` (`clock:pclk3`) và `PCLK4` (`clock:pclk4`) khi chip có các bus tương ứng.
  - **H2 Ngoại vi (`_renderPeriphView`):**
    - Cập nhật bản đồ timer APB2 cho H7/H5: `TIM1, TIM8, TIM15, TIM16, TIM17`.
    - Cập nhật dropdown độ phân giải ADC `[data-periph-field="bits"]`: khi `specs.adc_bits === 16` cho phép chọn `[16, 14, 12, 10, 8]` (hoặc đọc `specs.adc_resolutions` nếu có).

- **`web-ui/board.js` & `web-ui/index.html`**
  - Giữ slider ADC `max="4095"` và WS `0..4095` theo 41.9.
  - Tổng quát hóa `_updateAdcVisual()` với `_scaleAdcDisplay(val, bits)`: khi `adc_bits === 16` hiển thị `(val << 4) | (val >> 8)` (0 → `00000`, 2048 → `32776`, 4095 → `65535 (3.30V)`), gắn `data-adc-bits` và `data-adc-val` trên `.adc-readout` (giữ `data-adc10` cho AVR 10-bit).
  - Thêm `id="adc-subtitle"` cho `<span class="silk-sub">` trong `#adc-module` ở `web-ui/index.html` để khớp selector nghiệm thu.

- **`web-ui/partinfo.js`**
  - Cập nhật thẻ `pot` (nhắc ADC 16-bit `0..65535` trên STM32H7) và `can_xcvr` (nhắc STM32H7/H5 FDCAN1–2 và lưu ý clock nhân FDCAN mặc định HSE).

- **`web-ui/tests/test_m6_boards.py`** *(tạo mới)*
  - Bộ test CDP nghiệm thu M6 gồm 6 nhóm kiểm thử (`M6-1` đến `M6-6`) cho cả `nucleo_h743zi2` và `nucleo_h563zi` ở khung hình 1366×768.

---

## 2. Kiểm thử đã viết và kết quả chạy

- **Đã chạy (nhanh < 2 phút theo quy tắc):**
  - `node --check` cho cả 7 tệp JS đã sửa (`app.js`, `wiring.js`, `scene3d.js`, `workbench2d.js`, `config.js`, `board.js`, `partinfo.js`): **ĐẠT (0 lỗi cú pháp)**.
  - `bridge\.venv\Scripts\python.exe -m py_compile web-ui\tests\test_m6_boards.py`: **ĐẠT**.
  - Kiểm tra công thức ADC 16/14/12/10-bit bằng Node (`0→0`, `2048→32776`, `4095→65535` ở 16-bit; `4095→4095` ở 12-bit; `4095→1023` ở 10-bit): **ĐẠT**.
  - Kiểm tra đầu ra thực tế của `project.clock_tree` và `project.config_report` cho `nucleo_h743zi2` và `nucleo_h563zi` để đối chiếu schema với UI: **ĐẠT**.
- **Chưa chạy — cần Claude chạy:**
  - `web-ui/tests/test_m6_boards.py` (test UI/CDP dài với uvicorn + Chrome headless; theo `AGENTS.md` mục 5 và prompt M6, Gemini không chạy test CDP dài).

---

## 3. Điểm lệch khỏi brief / hợp đồng

- **Không có điểm lệch phá tương thích.**
- Bổ sung nhỏ thuận tiện cho kiểm thử:
  - Thêm `id="adc-subtitle"` vào thẻ `.silk-sub` của `#adc-module` trong `web-ui/index.html` (khớp selector đề xuất ở `REVIEW_M6_CONTRACT.md` mục 7).
  - Thêm `window.__vhalStudio.refreshEngineUI()` để `test_m6_boards.py` giả lập nhanh trạng thái `emulator.available = false` + `reason` trên `nucleo_h743zi2` rồi khôi phục lại nguyên trạng mà không cần khởi động lại server.

---

## 4. Lỗi / lưu ý thấy ở phần của agent khác (không tự sửa)

- Không phát hiện lỗi chặn đường trong `c-runtime/` hay `bridge/`.
- *Ghi chú nhỏ tham khảo cho runtime (`c-runtime/project/config.py`):* Ở `normalize_clock("nucleo_h563zi", None)`, `clock_tree.config` hiện chưa điền sẵn khóa `"hsidiv": 2` khi ở trạng thái reset (dù `osc("hsi")` mặc định chia 2 → 32 MHz). UI đã xử lý dự phòng bằng cách đọc `config.hsidiv` trước rồi fallback theo `chip === "h5"` (mặc định `/2`), nên hoạt động đầy đủ và không bị ảnh hưởng.
