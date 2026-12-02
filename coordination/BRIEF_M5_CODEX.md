# Brief M5 — Codex (`bridge/`)

M5 thêm 3 board STM32 dòng G: `nucleo_g071rb` (`family:"stm32g0"`), `nucleo_g431rb`, `nucleo_g474re` (`family:"stm32g4"`). Có cả Mô phỏng nhanh và Firmware thật (Renode).
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 40**. Đọc 40.1–40.7 và **40.8**: các quyết định trong 40.8 thắng chỗ mâu thuẫn.
- Góp ý của bạn (`bridge/REVIEW_M5_CONTRACT.md`) được nhận gần hết. Các điểm đã chốt ở 40.8: thứ tự ưu tiên Serial; feature G071 đầy đủ (có EXTI); CAN tối đa 2 slot; nguồn clock nhân FDCAN; khung FD bị từ chối; kênh cảnh báo; `clock.boost`; codegen tự sinh boost.
- **Runtime đã xong và chạy được** trên runtime thật:
  - `check_project` `t_m5*`: 42/42.
  - `check_labs`: lab01–03 × 3 board đạt điểm tối đa.
  - Ví dụ: 16/16 native, 15/15 Renode.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Hành vi runtime cần biết
- `api.engines()` cho 3 id: `{"emulator":"renode","available":true,"features":[…, "btn","exti","adc","i2c","virtual_clock", …]}`, như các STM32 khác (không có `ws2812`, không có `can`).
- Serial:
  - G071 mặc định `USART2`; G431/G474 mặc định `LPUART1` (`wiring.serial` trong profile, giống Blue Pill).
  - `VHAL_WIRING` của G4 có `ser=6` (ô LPUART1 của shim). Renode G4 nối `sysbus.lpuart1`.
- B1: G071 kích thấp, G4 kích cao. WS `btn.state=1` luôn là "đang nhấn"; runtime tự đổi ra mức điện.
- FDCAN (G4, chỉ native):
  - port `FDCAN1..3` đi qua `VHAL_LINK_CAN` / `can_cfg` / `can_tx` / `can_rx` như bxCAN mục 25.
  - Chế độ: `normal`, `silent` (bus monitoring), `loopback` (internal/external).
  - Khung FD hoặc BRS: không gửi, stderr `[vhal] WARN … [fdcan_fd_unsupported]`.
- H2:
  - `clock_tree` của G0/G4 có thêm `chip:"g0"|"g4"` và `reset_mhz:16`. G0 có `pclk2 = timclk2 = null`.
  - `clock.boost` (bool, tùy chọn) cho G4. Dạng rút gọn `{"sysclk_mhz":170}` tự đặt `boost:true`.
  - `clock_boost`: issue mức `error`, nguồn `from: config|code`.
  - Codegen HAL của G0/G4 sinh `stm32g0xx_hal_msp.c` / `stm32g4xx_hal_msp.c`.
- Import:
  - `.ioc` `STM32G071…` / `STM32G431…` / `STM32G474…` cho ra board tương ứng.
  - Header `stm32g0xx_hal.h` → `nucleo_g071rb`.
  - Header `stm32g4xx_hal.h` → `nucleo_g431rb`; nếu code nhắc `G474` hoặc `FDCAN2/3` → `nucleo_g474re`.
- Ví dụ:
  - G071: `01_blink`, `02_button_exti`, `03_adc_pwm`, `04_uart_i2c_lm75`, `05_clock_64mhz`.
  - G431: như trên, nhưng `05_clock_170mhz`.
  - G474: như G431, thêm `06_fdcan_loopback` (chỉ native).
- Lab: lab01–03 có `solutions/starter` `g0.c` (G071), `g4.c` (G431 + G474).

## Việc
1. Rà mọi câu báo lỗi / nhánh bridge còn giả định F4/L4/F1 hoặc QEMU, theo mục 1 trong góp ý của bạn: thông báo fallback "CMSIS/HAL F4", thông báo thiếu `virtual_clock` "QEMU". Sửa thành câu chung, ưu tiên `reason` của runtime. Không thêm nhánh `family`.
2. Kiểm tuyến FDCAN qua `bridge/buses.py`:
   - tên port `FDCAN1..3` (không giả định `CAN\d`);
   - gắn slot `can.i` theo cặp chân TX/RX cùng controller;
   - giữ tối đa 2 slot.
3. `bridge/tests/test_phase_m5.py` theo bảng mục 6 của góp ý, đã chỉnh theo 40.8:
   - manifest + `/api/boards` cho 3 id; engines Renode;
   - `/api/examples`: đúng tên 5/5/6; ví dụ chạy native;
   - `/api/labs`: lab01–03 × 3 grade native đạt điểm tối đa; lab04 bị từ chối trước compile;
   - cực tính B1 (nhấn/nhả, cạnh G0);
   - console TX+RX trên `USART2` (G071) và `LPUART1` (G4);
   - import `.ioc`/header;
   - H2: `clock_boost`/`clock_over`/G0 `pclk2:null`/codegen biên dịch được;
   - FDCAN: hai G474 + transceiver nối `FDCAN1` (native), FD frame cảnh báo, G071 có transceiver → báo không có CAN;
   - G071 dùng FDCAN / G431 dùng FDCAN2 → build lỗi, `/api/run` `ok:false`;
   - Renode: grade lab01 trên 3 board (`jobs=1`) khi Renode sẵn sàng;
   - firmware thật + dây CAN → HTTP 409.

   Tách test giao thức (fake) khỏi test native thật / Renode thật.

**Quy tắc:** không chạy được venv, Claude chạy test. Không git commit. Giới hạn 60 phút.

## Báo cáo
`bridge/REVIEW_M5_REPORT.md`: tệp sửa, test viết, điểm lệch, lỗi thấy ở runtime/UI.
