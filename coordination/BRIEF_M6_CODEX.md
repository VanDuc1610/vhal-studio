# Brief M6 — Codex (`bridge/`)

M6 thêm board STM32H7 **`nucleo_h743zi2`** (`family:"stm32h7"`, Nucleo-144). Có **cả hai engine**: Mô phỏng nhanh và Firmware thật (Renode H743, HAL H7 đã tải — 41.10). Thêm **`nucleo_h563zi`** (`family:"stm32h5"`, chỉ Mô phỏng nhanh) — xem mục H563 bên dưới.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 41**; **41.9** thắng chỗ mâu thuẫn, **41.10** ghi chú triển khai.
- Góp ý của bạn (`bridge/REVIEW_M6_CONTRACT.md`) được nhận gần hết: ADC giữ WS 0–4095, bảng engine, VOS/`clock_vos`, FDCAN kế thừa 40.8.
- **Runtime đã xong và chạy được:**
  - `check_project` `t_m6*` và F2/wiring: 81/81.
  - `check_boards --only nucleo_h743zi2`: 17/17.
  - `check_labs --board nucleo_h743zi2`: lab01–03 đạt điểm tối đa.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Hành vi runtime cần biết
- **Engine:** `api.engines()["nucleo_h743zi2"]` = `{"emulator":"renode","available":true,"features":[… "virtual_clock" …]}` khi máy có HAL H7. Thiếu HAL → `available:false` + `reason` ("Thiếu HAL STM32H7 …"): chọn `engine:"emulator"` phải bị từ chối **trước build**, trả nguyên `reason`, không fallback ngầm.
- **Serial:** mặc định `USART3` (PD8/PD9 VCP, không ra header); `VHAL_WIRING` có `ser=3`.
- **B1:** kích cao (`active_low:false` ở 3 chỗ). WS `btn.state=1` vẫn là "đang nhấn".
- **ADC 16 bit (41.9):**
  - `specs.adc_bits:16`; WS vẫn `{type:"adc",ch,val}` với `val` 0..4095.
  - Firmware đọc `(val<<4)|(val>>8)` ở `ADC_RESOLUTION_16B`, tức mặc định H7: 0→0, 2048→32776, 4095→65535. Ở 12 bit giữ nguyên `val`.
- **FDCAN:**
  - port `FDCAN1`, `FDCAN2`; `cans`: FDCAN1 TX PD1/PB9, RX PD0/PB8; FDCAN2 TX PB13/PB6, RX PB12/PB5.
  - Clock nhân mặc định = HSE 8 MHz (reset H7), hoặc PLL1Q / PLL2Q nếu code chọn. Nguồn chưa chạy → `[fdcan_clock_off]`, không gửi.
  - Khung FD/BRS → `[fdcan_fd_unsupported]` như M5.
- **H2:**
  - `clock_tree` có `chip:"h7"`, `reset_mhz:64`, `pclk3`, `pclk4`, `pll1q`, `buses`, `sources`, `pll_sources`, `vos_limits`.
  - `config` đã chuẩn hóa có `apb3`, `apb4`, `vos` (và `q` khi dùng PLL).
  - `clock_vos` là issue `error`, `from: config|code`; runtime native in `[clock_vos]` khi chạy.
  - Dạng gọn `{"sysclk_mhz":480}` → VOS0, AHB /2, APB /2.
  - Codegen sinh `stm32h7xx_hal_msp.c`.
- **Import:** `.ioc` `STM32H743…` hoặc header `stm32h7xx_hal.h` → `nucleo_h743zi2`. `.ioc` chip H7 khác (VD H723) → chưa hỗ trợ.
- **Ví dụ:** `01_blink`, `02_button_exti`, `03_adc_pwm` (in `ADC=65535 DUTY=999` khi val 4095), `04_uart_i2c_lm75`, `05_clock_480mhz`, `06_fdcan_loopback`, `07_cache_mpu` (in `CACHE OK`).
- **Lab:** lab01–03 `solutions/starter/h7.c`. Lab03 H7 đặt ADC 12 bit nên kịch bản giữ nguyên.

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

## Việc
1. Kiểm `bridge/` không có chỗ nào giả định ADC 12 bit hoặc `adc.bits` cho board. Thang WS giữ 0–4095. Không mở rộng validator.
2. Đường chọn engine: board có `emulator` nhưng `available:false` phải từ chối trước build với `reason` (kiểm bằng engines giả cho H743), như Pico/AVR. Khi `available:true`: chạy và chấm bằng Renode như các board STM32 khác.
3. `bridge/tests/test_phase_m6.py`, theo 41.9 "Kiểm thử bổ sung" (gồm cả H563):
   - manifest + `/api/boards` (layout `nucleo144`, `specs.adc_bits` 16); engines (từ chối emulator trước build);
   - `/api/examples` đúng 7 tên, chạy native;
   - `/api/labs` lab01–03 grade native đạt tối đa; lab04 bị từ chối;
   - B1 kích cao thả→nhấn→thả + EXTI + replay;
   - Serial USART3 TX/RX echo, override, restart;
   - ADC xuyên WS → cache/replay → firmware: 0/2048/4095 ra 0/32776/65535 (dùng `03_adc_pwm` hoặc chương trình nhỏ in `HAL_ADC_GetValue`);
   - H2 lưu/đọc lại `apb3`/`apb4`/`vos` qua HTTP; `clock_vos` từ config và từ code; `clock_over`; codegen build được;
   - FDCAN: H743 ↔ G474 qua transceiver, **hai clock nhân khác nhau cùng bitrate** (H743 HSE 8 MHz prescaler 1; G474 PCLK1 16 MHz prescaler 2; cùng 500 kbit/s);
   - FDCAN2 / slot đảo thứ tự; cặp chân sai bị từ chối;
   - firmware thật + dây CAN → HTTP 409.
   - **Renode thật** (bỏ qua khi `available:false`): chạy `01_blink` engine emulator thấy LD1 nháy + USART3; ADC qua WS 0/2048/4095 → `03_adc_pwm` in 0/32776/65535 (giống native); chấm `lab01_blink` `h7.c` bằng emulator `jobs=1` đạt tối đa (như `test_real_renode_lab01_full_score_jobs_one` của M5).
   - **H563:** manifest/`/api/boards` (`family:"stm32h5"`, `adc_bits` 12); engine emulator bị từ chối trước build với nguyên `reason`; `/api/examples` đúng 6 tên chạy native; lab01–03 grade native tối đa; B1 kích cao + `02_button_exti` in `PRESS 1`; Serial USART3; H2 `hsidiv`/`apb3`/`vos` lưu-đọc lại qua HTTP, không có `apb4`; `clock_vos` khi 250 MHz ở VOS1; CAN H563 ↔ G474 (FDCAN1 ↔ FDCAN1) native với `06_fdcan_loopback` đã bỏ loopback hoặc chương trình nhỏ (H563 bật HSE 8 MHz).

   Tách test giao thức (fake) khỏi test native thật.

**Quy tắc:** không chạy được venv, Claude chạy test. Không git. Giới hạn 60 phút. Ghi báo cáo vào `bridge/REVIEW_M6_REPORT.md`.
