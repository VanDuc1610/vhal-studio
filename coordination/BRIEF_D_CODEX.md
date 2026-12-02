# Brief giai đoạn D cho Codex — `bridge/`

Đọc **PROJECT_SPEC mục 12** (hợp đồng). Chỉ sửa trong `bridge/`. Mục tiêu chung nằm ở `coordination/ROADMAP.md`.

## Claude đã làm xong (dùng, không sửa)
- **Toolchain đã cài** (người dùng duyệt): `C:\vhal-tools` (Renode 1.17, QEMU-Espressif 9.2, arduino-cli + core ESP32 4.0, CMSIS/HAL F4 của ST, bản build mồi ESP32), `arm-none-eabi-gcc` 16.2 trong MSYS2 ucrt64.
- **`c-runtime/emu/`:**
  - `api.py`: điểm vào duy nhất cho bridge (`engines()`, `build()`, `pool_cmd()`, `BuildError`).
  - `build_stm32.py`, `build_esp32.py`: build firmware thật.
  - `renode_runner.py`, `qemu_runner.py`: runner nói đúng giao thức JSON-lines của firmware native.
  - `renode_pool.py`: pool Renode hâm nóng sẵn (ready 17 s → 0,4 s).
- **`c-runtime/targets/`:** phần board cho firmware thật (main.h, cấu hình HAL, linker script, IRQ/MSP mặc định cho STM32; agent cho ESP32).
- **Kiểm tra:** `python c-runtime/tests/check_emu.py --pool` → 17/17:
  - STM32: 4 ví dụ × 2 board (UART, nút, EXTI, ADC, PWM, thanh ghi, I2C LM75/OLED, buzzer) + lab05 khớp native (`004f866d` + 2000 Hz; `005bdb3f` + im) và tất định.
  - ESP32: 3 ví dụ Arduino + 3 ví dụ ESP-IDF (nút, ADC → PWM, boot không crash).
- Đường native **không đổi gì** (không đụng `boards.json`, `src/`, `boards/`).

## Việc cần làm
1. **`engine` trong `/api/run`** (12.6):
   - `engine: "emulator"`: gọi `api.build(board, file_code, out_dir)` **trong thread** (đừng chặn event loop; ESP32 ~15 s, lần đầu STM32 ~30 s). `out_dir` ASCII trong `%TEMP%`.
   - Chạy `cmd` trả về như chạy `firmware.exe`: cùng đọc stdout/stderr, replay, `sync`, chuyển sự kiện lên `/ws`.
   - Timeout `ready` 60 s cho emulator.
   - **Dừng:** đóng stdin → chờ ≤ 5 s → mới kill cả cây (`taskkill /T /F`). Kiểm tra không còn `renode.exe` / `qemu-system-xtensa.exe` mồ côi sau Stop/Run 10 lần liên tiếp.
   - Board/engine không hợp lệ hoặc `available: false` → `{"ok": false, "error": ...}` nói rõ.
2. **Pool Renode** (12.3): khi server khởi động mà `api.engines()` báo STM32 `available`, chạy `api.pool_cmd()`, đọc dòng `VHAL_RENODE_POOL <port>`, đặt `VHAL_RENODE_POOL` cho mọi runner. Giữ stdin của pool mở; tắt server thì đóng stdin (pool tự dọn). Không có Renode thì bỏ qua, không lỗi.
3. **`/api/boards`:** thêm `"emulator": api.engines().get(id)` cho mỗi board (`null` với `generic`). `engines()` tốn vài ms; cache được.
4. **Chấm bài với emulator** (`/api/grade` + CLI `bridge.grade --engine emulator`):
   - Chỉ board có `virtual_clock` (STM32); ESP32 trả lỗi như 12.6.
   - Build **một lần** cho mọi test của bài (như native), mỗi test chạy một runner riêng với `VHAL_CLOCK=virtual`.
   - Watchdog 60 s cho emulator.
   - Tối đa 2 emulator cùng lúc.
5. **Test bắt buộc** (bỏ qua có lý do nếu máy không có toolchain, dùng `api.engines()` để quyết định):
   - `/api/run` engine emulator, `nucleo_f446re`, ví dụ `01_blink_button_hal.c`: nhận `ready` có `emulator: "renode"`, thấy UART `NUCLEO-F446RE`, nhấn BTN0 → `gpio pin 0` lên 1.
   - `nucleo_f446re/04_timer_i2c_thermo.c` qua `/ws`: gửi `temp` 31500 → thấy `oled` và `tone` 2000.
   - `esp32_idf/02_tasks_queue_adc.c`: gửi `adc` ch 0 = 3000 → `pwm pin 0` duty ≈ 187 (chờ boot QEMU ~5 s).
   - Build lỗi (thiếu `;`) với cả hai emulator → `ok: false` + log compiler.
   - Stop/Run 10 lần → 0 process mồ côi.
   - `/api/grade` lab05 `nucleo_f446re` engine emulator → 10/10; hai mutant của lab05 trượt **đúng các test** như khi chấm native (so từng test passed/failed, chấp nhận `t_end` lệch).
   - `/api/grade` engine emulator với `esp32_idf` → lỗi rõ ràng.

## Lưu ý môi trường
- Máy dev có **ReasonLabs EDR** (`rsEDRSvc.exe`). Nó thỉnh thoảng giữ file `.exe` vừa build, và có lúc làm chuỗi `arduino-cli → cmd → esptool` treo rất lâu. Đường build hằng ngày **không** gọi arduino-cli (chỉ gọi gcc + esptool trực tiếp); vẫn nên giữ thử lại khi gặp `PermissionError` như giai đoạn C.
- Runner Renode in lỗi hạ tầng ra stderr với tiền tố `[vhal-renode]`, QEMU với `[vhal-qemu]`.

## Báo cáo
Ghi vào `bridge/REVIEW_D_REPORT.md`: file thay đổi, output pytest thật, thời gian build/ready đo được cho từng engine, điểm lệch so với spec. Thấy spec hoặc runner sai thì ghi lại và báo.
