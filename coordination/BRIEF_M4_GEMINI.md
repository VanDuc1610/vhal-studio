# Brief M4 — Gemini (`web-ui/`)

M4 thêm 4 board Raspberry Pi Pico, `family:"rp2"`: `pico_sdk`, `pico_arduino` (RP2040), `pico2_sdk`, `pico2_arduino` (RP2350). Chỉ Mô phỏng nhanh.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 39** (đọc 39.1, 39.2, 39.5 và **39.7** — ghi chú khi làm runtime).
- Góp ý của bạn (`web-ui/REVIEW_M4_CONTRACT.md`) được nhận gần như toàn bộ; selector/hook nghiệm thu theo mục 6 của góp ý đó.
- **Runtime đã xong và chạy được** (dữ liệu thật trong `/api/boards`, `/api/project/clock_tree`, `/api/project/pin_choices`): không cần dữ liệu giả.

Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi cũ và test cũ (M2 ESP32 đổi framework, M3 AVR).

## Dữ liệu runtime cần dùng
- Profile: `chip` `rp2040|rp2350`, `framework` `pico_sdk|arduino`, `specs.unsimulated[]`, `power_rails` (`VBUS`/`VSYS` → `5V`, `AGND` → `GND`), `pins[]` có `GP25` `onboard:"LED"` (không trên header).
- `layout`: `model` `pico|pico2`, `castellated:true`, `J_LEFT`/`J_RIGHT` 20×1; `parts`: USB `variant:"micro"` `side:"top"`, LED `role:"gpio"` `pin:"GP25"`, BOOTSEL `kind:"button"` **không `pin`**, MCU `variant:"qfn"`, SWD `kind:"swd"` (mới).
- `wiring.i2c` dạng `{"sda","scl",…}` như ESP32 (không `bus`, không `i2c_buses`).
- `clock_tree`: `mode:"range"`, `fixed:false`, `sysclk`, `reset_mhz`, `min.sysclk`, `max.sysclk` (Hz), lỗi `clock_over` khi vượt; `pinout.json → clock = {"sysclk_mhz": N}`.
- Tín hiệu PWM: `PWMn_A|B`. Codegen style `pico_sdk` (board SDK) / `arduino`.
- Board mặc định khi đặt từ thư viện: `pico_arduino` / `pico2_arduino`.

## Việc
1. Nhóm `"Raspberry Pi Pico"` (`data-board-family="rp2"`) trong `#board-select`; thư viện linh kiện 2 mục `data-board-item="rp2040"|"rp2350"`; `VISUAL_TO_SIMULATED_BOARD.rpi_pico → "pico_arduino"`.
2. Tổng quát hóa đổi framework cùng chip theo `(family, chip)` (bỏ khóa cứng `family === "esp32"` ở 6 chỗ bạn liệt kê, menu chuột phải 3D); giữ id/alias M2, thêm `[data-board-lang-select]`; nhãn `"Pico SDK (C — main)"` ↔ `"Arduino (C++ — setup/loop)"`.
3. `getBlankStarterCode` cho Pico SDK; `parseArduinoPinToken` nhận `GPn`; code mẫu linh kiện trên board SDK không chèn snippet STM32.
4. 3D: `castellated`, `kind:"swd"`, MCU `qfn`, BOOTSEL chỉ hình, silkscreen không đè SWD; rail nguồn đọc `profile.power_rails` (3D + 2D).
5. H2: `isFixedClock` chỉ khi `fixed === true`/AVR; form dải khi `mode === "range"` (`#cfg-clock-sysclk-mhz`, `#btn-cfg-clock-apply-mhz`, preset 48/125/133 hoặc 48/125/150, lỗi `.config-clock-err[data-clock-error="clock_over"]`); clock mặc định lấy từ `clock_tree`; nhóm "Onboard" cho `GP25`; nhận `PWMn_A|B`.
6. Thông tin board (`specs`, `specs.unsimulated`, lý do M4b), Ctrl+K (`pico`, `pico2`, `rp2040`, `rp2350`, `raspberry`), node id `pico_1`/`pico2_1`.
7. Hook: `boardModelId()` (`pico`/`pico2`), `onboardLeds()` (1 phần tử GP25).
8. `web-ui/tests/test_m4_boards.py` (CDP, 1366×768) theo mục 6 góp ý của bạn. Ví dụ chạy được: `examples/<id>/01_blink`, `02_button_pwm_adc` (nút GP16 kích thấp, biến trở GP26 → LED GP15), `03_i2c_lm75`.

**Quy tắc:** chỉ sửa code, không chạy test UI dài (Claude chạy rồi gửi lỗi lại). Không git commit.

## Báo cáo
`web-ui/REVIEW_M4_REPORT.md`.
