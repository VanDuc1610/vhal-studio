# Brief M5 — Gemini (`web-ui/`)

M5 thêm 3 board STM32 dòng G: `nucleo_g071rb` (`family:"stm32g0"`), `nucleo_g431rb`, `nucleo_g474re` (`family:"stm32g4"`). Board Nucleo-64 có Mô phỏng nhanh và Firmware thật (Renode).
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 40**. Đọc 40.6 và **40.8**: các quyết định trong 40.8 thắng chỗ mâu thuẫn.
- Góp ý của bạn (`web-ui/REVIEW_M5_CONTRACT.md`) được nhận. Đã chốt ở 40.8: `kind` cho mọi `layout.parts` (G071 LED tên `LD4`); B1 đồng bộ 3 nơi; `uart`/`uarts`/`cans`; starter dùng HSI16; nhóm G0/G4 xếp **sau** F1; `clock.boost`; G0 `pclk2:null`; `can_xcvr` tối đa 2.
- **Runtime đã xong**: `/api/boards` trả 3 profile mới, đọc từ `boards.json`.

Chỉ sửa `web-ui/`. Không hardcode id board; đọc `family` / `layout` / `uarts` / `cans` từ profile.

## Việc (theo mục 1–7 góp ý của bạn)
1. **Nhóm board:**
   - `BOARD_FAMILY_GROUPS` + `getBoardFamilyGroupKey` nhận `stm32g0` / `stm32g4`;
   - `<optgroup data-board-family="stm32g0|stm32g4">` đặt sau `stm32f1`;
   - Palette: `stmFamilyRank`, badge `G0`/`G4`, `extraKeys`;
   - `boardShortDescVi`;
   - Ctrl+K từ khóa `g0 g071 stm32g0 g4 g431 g474 stm32g4 nucleo fdcan lpuart`;
   - thông tin board đọc `specs`.
2. **Starter code** (`getBlankStarterCode`) theo `family`:
   - `#include "stm32g0xx_hal.h"` / `"stm32g4xx_hal.h"`;
   - `SystemClock_Config()` HSI16 16 MHz, không PLL. Mẫu: `c-runtime/examples/nucleo_g071rb/01_blink.c` và `…/nucleo_g431rb/01_blink.c` (phần `SystemClock_Config`).
3. **LED/nút:**
   - fallback `LD\d+` khi part có `pin`;
   - chuỗi fallback `active_low`: part → `wiring.buttons` → `buttons[].default_active_low` (board.js `_profileOnboardButtons`, scene3d tooltip).
4. **H2** (`config.js`):
   - `inferPeriphFromSignal` nhận `LPUART\d+` và `(FD)?CAN\d+`;
   - nhận `stm32g0` / `stm32g4` (hoặc `tree.chip`);
   - ô `#cfg-clock-p` nhãn `PLL R (PLLR)`, thêm `data-pll-role="pllr"` cho L4/G0/G4 (giữ khóa `p`);
   - mặc định M/N/P lấy từ `tree.config`;
   - checkbox `#cfg-clock-boost` (chỉ G4) gửi `clock.boost`;
   - `this.render()` sau `fetchClockTree` ở hai nút apply;
   - ẩn APB2/PCLK2/TIMCLK2 khi `pclk2 === null` (G0);
   - timer APB2 của G4 là TIM1/8/15/16/17/20;
   - lỗi `.config-clock-err[data-clock-error="clock_boost"]` như `clock_over`.
5. **CAN `can_xcvr`:**
   - lọc chân `link:true` (CANH/CANL) khỏi dropdown / auto-wire;
   - nhãn chân TXD/RXD từ `prof.cans` (`PA12 (FDCAN1_TX)`);
   - auto-wire ưu tiên cặp TX/RX đầu của controller còn trống;
   - `partinfo` có ghi chú FDCAN và "G071 không có CAN".
6. **Hook:** `boardModelId()` = `nucleo64`; `onboardLeds()` cho 1 phần tử (G071 `LD4`, G4 `LD2`, `pin` `PA5`).
7. **Test** `web-ui/tests/test_m5_boards.py`, dùng selector/hook mục 7 góp ý của bạn:
   - optgroup/palette/Ctrl+K;
   - starter code;
   - Serial mặc định LPUART1 / USART2;
   - B1 `data-active-low` (G071 `true`, G4 `false`);
   - H2 PLLR + `clock_boost`/`clock_over` + ẩn APB2 trên G0;
   - chạy `01_blink` G071 thấy LED PA5 nháy;
   - nhãn FDCAN trên chân PA12.

**Quy tắc:** không chạy test UI dài (`node --check` + test ngắn < 2 phút). Không git. Giới hạn 60 phút.

## Báo cáo
`web-ui/REVIEW_M5_REPORT.md`: tệp sửa, test viết, điểm lệch, lỗi thấy ở runtime/bridge.
