# Brief M6 — Gemini (`web-ui/`)

M6 thêm board STM32H7 **`nucleo_h743zi2`** (`family:"stm32h7"`). Đây là mô hình bố cục mới **`layout.model:"nucleo144"`**. Có cả Mô phỏng nhanh và Firmware thật (Renode H743, 41.10). Thêm **`nucleo_h563zi`** (`family:"stm32h5"`, cùng `nucleo144`, chỉ Mô phỏng nhanh) — xem mục H563 bên dưới. Mọi đường code phải tổng quát (đọc profile/clock_tree), không rẽ nhánh theo id.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 41**; **41.9** thắng chỗ mâu thuẫn, **41.10** ghi chú triển khai.
- Góp ý của bạn (`web-ui/REVIEW_M6_CONTRACT.md`) được nhận gần hết: `specs.adc_bits`; slider giữ 0–4095; `#cfg-clock-vos`; `vos_limits`; Zio + morpho ở 3D, `pins[]` gọn cho 2D; `emulator.reason`; sửa lỗi gắn nhầm từ khóa `nucleo64`.

Chỉ sửa `web-ui/`. Giữ nguyên hành vi và test cũ.

## Dữ liệu runtime (đọc `/api/boards`, `/api/project/clock_tree`)
- **Profile:**
  - `specs`: `{clock_mhz:480, flash_kb:2048, ram_kb:1024, adc_bits:16, unsimulated:[…]}`; `adc` vẫn là mảng.
  - `layout`: `{model:"nucleo144", size:[70,133.3], headers: CN11/CN12 (morpho, style male, 2×35) + CN8/CN9/CN7/CN10 (Zio, style female), parts: ST-LINK, USB, MCU, LD1 (PB0 #22c55e), LD2 (PE1 #eab308), LD3 (PB14 #ef4444), B1 (PC13, active_low:false), B2, ETH (kind jack, variant rj45), USB_OTG}`.
  - Chân trên header nhưng không có trong `pins[]` là chân "dự trữ" (không nối được).
  - `wiring.leds` bắt đầu bằng PB0, PE1, PB14; `wiring.serial:"USART3"`; `uart:"USART3 · ST-LINK VCP (PD8/PD9)"`.
  - `cans`: FDCAN1 (PD1/PD0, PB9/PB8), FDCAN2 (PB13/PB12, PB6/PB5).
- **Engine:** `emulator:{emulator:"renode", available:true, features:[…]}` → hiện toggle như board STM32 khác. Máy thiếu HAL thì `available:false` + `reason` → ẩn toggle, hiện lý do. Không rẽ nhánh theo `family`.
- **`clock_tree` của H7:**
  - `chip:"h7"`, `reset_mhz:64`;
  - `buses:["apb1","apb2","apb3","apb4"]`, `sources:["hsi","csi","hse","pll"]`, `pll_sources:["hsi","csi","hse"]`;
  - `vos_limits:{"0":{sysclk,hclk,pclk},…,"3":…}` (Hz), `pclk3`, `pclk4`, `pll1q`, `max.pclk3`, `max.pclk4`;
  - `config` có `apb3`, `apb4`, `vos`, `q`.
  - Lỗi `clock_vos` (error). PLL1: `m` 1..63, `n` 4..512, `p` 1 hoặc chẵn 2..128, `q` 1..128.
- **Starter code H7:** chép nguyên phần `SystemClock_Config()` của `c-runtime/examples/nucleo_h743zi2/01_blink.c`, cùng `#include "main.h"` / `stm32h7xx_hal.h`, `HAL_Init`, `MX_GPIO_Init` nháy LD1. Không tự soạn clock.
- **ADC 16 bit (41.9):** slider `max="4095"`, gửi WS 0–4095. Hiển thị số đọc `(val<<4)|(val>>8)` khi `adc_bits=16`, vd 4095 → `65535 (3.30V)`; gắn `data-adc-bits="16"` và `data-adc-val`. AVR 10 bit giữ cách cũ.

## NUCLEO-H563ZI (`nucleo_h563zi`, thêm 03/12/2026 — 41.10)
- `family:"stm32h5"`, `layout.model:"nucleo144"` (cùng mô hình H743: CN11/CN12 morpho + CN7/CN8/CN9/CN10 Zio), 80 chân trong `pins[]`.
- `specs`: 250 MHz, Flash 2 MB, RAM 640 KB, `adc_bits:12`.
- LED: LD1 PB0 (#22c55e), LD2 PF4 (#eab308), LD3 PG4 (#ef4444). B1 PC13 **kích cao** (`active_low:false`). Serial mặc định `USART3` (PD8/PD9 VCP).
- `cans`: FDCAN1 TX PD1/PB9, RX PD0/PB8; FDCAN2 TX PB13/PB6, RX PB12/PB5. **Clock nhân FDCAN mặc định = HSE** (H5 reset); code không bật HSE → `[fdcan_clock_off]`, không gửi.
- **Engine:** chỉ Mô phỏng nhanh. `api.engines()["nucleo_h563zi"]` = `{"emulator":null,"available":false,"features":[],"reason":"Renode 1.17 chưa hỗ trợ STM32H5 — chỉ Mô phỏng nhanh ở M6."}` → xử lý như Pico (không fallback, từ chối emulator trước build kèm `reason`).
- **`clock_tree`:** `chip:"h5"`, `reset_mhz:32` (HSI 64/2), `buses:["apb1","apb2","apb3"]` (**không** `apb4`, `pclk4:null`), `vos_limits` 250/200/150/100 MHz, config có `hsidiv` (1/2/4/8, mặc định 2). Dạng gọn `{"sysclk_mhz":250}` → PLL1 HSI/2 M8 N125 P2, VOS0, mọi bus /1. Codegen sinh `stm32h5xx_hal_msp.c`.
- **Import:** `.ioc STM32H563…` hoặc header `stm32h5xx_hal.h` → `nucleo_h563zi`.
- **Ví dụ (6):** `01_blink`, `02_button_exti` (callback `HAL_GPIO_EXTI_Rising_Callback`, `EXTI13_IRQn`), `03_adc_pwm` (ADC 12 bit, A0 = PA6, in `ADC=4095 DUTY=999` ở tối đa), `04_uart_i2c_lm75`, `05_clock_250mhz` (`SYSCLK=250000000`), `06_fdcan_loopback`.
- **Lab:** lab01–03 `solutions/starter/h5.c` (native đạt tối đa).
- **Starter code H5:** chép `SystemClock_Config()` của `c-runtime/examples/nucleo_h563zi/01_blink.c` (`stm32h5xx_hal.h`, không có `HAL_PWREx_ConfigSupply`).
- UI H5: optgroup `STM32H5`; Ctrl+K `h5`, `h563`, `stm32h5`, `250mhz`, `cortex-m33`; ô `apb4`/`pclk4` **ẩn** (theo `buses`); thêm ô `HSIDIV` khi `config.hsidiv` có trong cây (hoặc `chip:"h5"`/`"g0"` — ưu tiên đọc từ `clock_tree`); ADC readout 12 bit như board khác; engine: ẩn toggle, hiện `reason`.

## Việc
1. `<optgroup>` `STM32H7` (và sẵn `STM32H5`) **sau** `STM32G4`. Palette/Ctrl+K từ khóa `h7`, `h743`, `stm32h7`, `nucleo144`, `480mhz`, `cortex-m7`. **Sửa lỗi** `idName.includes("nucleo")` gắn nhầm `nucleo64` (app.js ~L11841, wiring.js ~L607): gõ `nucleo64` không được ra board Nucleo-144.
2. Mô hình **3D/2D `nucleo144`** theo `layout` (không hardcode chân):
   - 3D vẽ đủ Zio + morpho, 3 LED đúng màu, vạch ST-LINK, nhãn silkscreen không đè cổng dưới, RJ45 `kind jack/variant rj45`;
   - 2D dùng `pins[]` (~76 chân), giữ đọc được ở 1366×768.
3. **H2 Clock:**
   - ô `apb3`/`apb4` theo `clock_tree.buses`; nguồn `csi`; `#cfg-clock-vos` (0..3, nhãn từ `vos_limits`), đổi là `applyPll()` như boost;
   - `DIVP1` 1..128, `DIVQ1`; trần nhập nhanh `SYSCLK` theo `tree.max.sysclk`/`specs.clock_mhz` (đang kẹt 300);
   - thẻ PCLK3/PCLK4 ở cây và bảng So sánh; `clock_vos` hiện như lỗi clock khác;
   - timer APB2 của H7: TIM1/8/15/16/17.
4. **ADC 16 bit:** readout và dropdown H2 Ngoại vi có 16/14 khi `adc_bits=16`; thông tin board hiện `ADC 16-bit`.
5. Starter code H7 (mục trên); thông tin board (Flash 2 MB, RAM 1 MB, 480 MHz, `unsimulated`); `partinfo` CAN nhắc STM32H7 FDCAN1–2.
6. `web-ui/tests/test_m6_boards.py` theo mục 7 trong góp ý của bạn (gồm cả H563):
   - optgroup và từ khóa (gồm `nucleo64` không lẫn);
   - `boardModelId()==="nucleo144"`, `onboardLeds().length===3`;
   - starter; B1 `data-active-low="false"`; Serial USART3;
   - ADC readout 65535 khi kéo tối đa;
   - H2: VOS1 + 480 MHz → `clock_vos`, đổi VOS0 → hết; `> 480` → `clock_over`; có `apb3`/`apb4`/`pclk3`/`pclk4`;
   - engine: `available:true` hiện toggle; giả lập `available:false` + `reason` thì ẩn toggle và hiện lý do;
   - chạy `01_blink` thấy LD1 nháy; 0 lỗi JS.
   - **H563:** optgroup `STM32H5`, Ctrl+K `h563`; `nucleo144` 3 LED (PB0/PF4/PG4); starter H5; H2 không có `apb4`, reset 32 MHz, 250 MHz VOS1 → `clock_vos`; engine ẩn toggle + reason; ADC readout 4095 ở 12 bit; chạy `01_blink` LD1 nháy.

**Quy tắc:** chỉ `node --check` + test ngắn < 2 phút, không chạy test UI dài (Claude chạy). Không git. Giới hạn 60 phút. Báo cáo vào `web-ui/REVIEW_M6_REPORT.md`.
