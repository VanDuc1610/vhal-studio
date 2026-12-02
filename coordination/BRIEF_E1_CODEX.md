# Brief giai đoạn E1 cho Codex — `bridge/`

Đọc **PROJECT_SPEC mục 13** (hợp đồng), nhất là 13.2, 13.3, 13.6 và 13.9. Chỉ sửa trong `bridge/`. Mục tiêu chung: `coordination/ROADMAP.md`.

## Bối cảnh
- Người dùng giờ mở **cả thư mục dự án** (CubeMX, sketch Arduino nhiều file, PlatformIO, ESP-IDF) và tự **đấu dây** bằng `vhal.json`.
- **Mọi luật dự án nằm ở runtime**: `c-runtime/project/project.py`. Bridge gọi `analyze` / `plan` / `files_from_code` / `write_project`, **không** tự suy luận file nào được biên dịch hay chân nào nối gì.
- Công thức build native tham chiếu cho dự án: `build_project()` trong `c-runtime/tests/check_project.py`. Ví dụ dự án chạy được ngay:
  - `c-runtime/examples/nucleo_f446re/05_cubemx_uart_adc_dma/`: CubeMX thật; UART ngắt, ADC DMA, PWM PC8, EXTI; đấu dây riêng.
  - `c-runtime/examples/esp32_arduino/04_multi_file_sketch/`: 2 file `.ino` + `.cpp`/`.h`; LED1 đấu GPIO27.
- Dữ liệu mẫu: `coordination/samples/api_project_analyze.json`, `api_project_analyze_error.json`, `api_boards_e1.json`, `events_e1.json`.

## Phần 1 — E1.1 (runtime đã sẵn, kiểm live được ngay)
1. **`files` trong `POST /api/run` và `POST /api/grade`** (13.2):
   - Nhận `"files": [{"path", "content"}]` thay cho `code`. Có cả hai → lỗi. Giới hạn kích thước request hợp lý trước khi parse, VD 6 MB.
   - `code` cũ → `project.files_from_code(board, code)`. Như vậy board Arduino một file cũng được tự sinh prototype (13.4).
2. **`POST /api/project/analyze`** (13.9): trả `analysis` và `plan` rút gọn. Hình dạng xem `api_project_analyze.json`; lỗi xem `api_project_analyze_error.json`.
3. **Build native theo `plan`:**
   - `project.write_project(plan, dir)` vào thư mục tạm ASCII.
   - Biên dịch từng `units[i]` với đúng `lang` và `force_include` của nó.
   - `-I` của dự án (đường dẫn tuyệt đối trong thư mục tạm) đứng **trước** `-I` của board.
   - Nguồn runtime của board và cache object runtime giữ như cũ. Lưu ý `boards.json` vừa thêm `src/vhal_wiring.c` và `boards/stm32f4/src/stm32f4_hal_ext.c`.
   - Link bằng CXX nếu có unit `cpp` hoặc board là `lang: cpp`.
4. **`plan.env`** (hiện là `VHAL_WIRING`): đặt cho firmware ở **cả** Run lẫn chấm bài, kể cả khi không có `vhal.json` (luôn có giá trị mặc định).
5. **Firmware thật:** ghi file dự án (nguyên trạng, chưa qua plan) vào một thư mục tạm, rồi gọi `api.build(board, <thư mục>, out_dir)`. Runtime tự lập plan, ghi `wiring.json` và thêm `--wiring` vào lệnh runner. `ProjectError` / `BuildError` → lỗi như build native.
6. **`GET /api/examples`**: thư mục con trong `examples_dir` là dự án → `{"name": "<tên>/", "board", "files": [...]}`. Bỏ các file mà `project.ignore_reason(path)` trả lý do. Ví dụ một file giữ nguyên như cũ.
7. **`GET /api/boards`**: thêm `wiring`, `pins`, `i2c_buses`, đúng như `boards.json`.
8. Lỗi dự án (`project.ProjectError`, `analysis.errors`) → `{"ok": false, "error": "<thông điệp tiếng Việt của runtime>"}`; không build.

## Phần 2 — E1.2 / E1.3 (hợp đồng đã chốt; runtime đang làm; test bằng firmware giả trước)
9. Input mới `dht` và `distance` (13.6): kiểm kiểu và phạm vi, cache, replay trước `sync` như `temp`.
10. Chấm bài (13.6):
    - Bước `{"dht": {"temp", "hum"}}`, `{"distance": mm}`; `initial` nhận thêm `dht`, `distance`.
    - Điều kiện `lcd` (`is` / `re`; `0xDF` → `°`, CGRAM 0–7 → `\u0000`–`\u0007`), `servo` (góc = (us − 500) / 2000 × 180, kẹp 0–180), `rgb` (`tol` mặc định 10). Các điều kiện này dùng được trong `hold`.
    - Sự kiện `lcd`, `servo`, `rgb` chuyển nguyên lên `/ws`.
    - Validate kịch bản như 10.3: khóa lạ, dòng LCD ngoài 0..1, servo ngoài 0..1.
11. `lab06_lcd_dht`: Claude sẽ thêm. Test chấm qua bridge sẽ chạy khi lab có mặt.

## Test bắt buộc (`bridge/tests`)
- `/api/project/analyze` với dự án CubeMX ví dụ (kéo kèm `Drivers/`, có thư mục gốc chung) → `kind: cubemx`, board f446re, `Drivers/` nằm trong `ignored`.
- Run dự án CubeMX ví dụ, live, native:
  - Serial có `@ 180 MHz`.
  - Gửi `adc` 4095/1000 rồi `uart_rx` `adc\n` → Serial có `ADC0=4095 ADC1=1000`.
  - PWM LED1 ≥ 250.
  - Nhấn nút 0 → LED0 = 1.
- Cùng dự án đó ở `engine: emulator` (Renode) cho kết quả như trên.
- Run sketch nhiều file ví dụ, native: LED1 (GPIO27) nhấp nháy; `ping` → `pong`.
- `code` một file Arduino có hàm dùng trước khi định nghĩa → build được (prototype tự sinh).
- Lỗi đấu dây (`vhal.json` trùng chân) → `ok: false`, thông điệp chứa tên chân; không chạy firmware.
- Đường dẫn độc hại (`../x.c`, `C:/x.c`) → lỗi, không ghi file ra ngoài thư mục tạm.
- `files` và `code` cùng lúc → lỗi.
- `/api/examples` có mục dự án với `files`; `/api/boards` có `pins` / `wiring`.
- Phần 2 bằng firmware giả: replay `dht` / `distance`; điều kiện `lcd` / `servo` / `rgb` đúng và sai; validate kịch bản.
- Toàn bộ test cũ vẫn xanh (native, emulator, chấm bài).

## Báo cáo
Ghi vào `bridge/REVIEW_E1_REPORT.md`: file thay đổi, lệnh test và kết quả thật, thời gian build dự án, điểm lệch so với spec. Log test để trong thư mục tạm, **không** để trong `bridge/`.

## Bổ sung 2026-11-20 (sau khi runtime E1.2 xong)
- Runtime E1.2 đã có ở **Mô phỏng nhanh**:
  - Sự kiện `lcd` / `servo` / `rgb`; input `dht` / `distance` (13.6).
  - Ví dụ chạy được: `nucleo_f446re/05_lcd_dht_sr04.c`, `06_servo_rgb.c` (và bản F411), `esp32_idf/04_lcd_dht_sr04_servo.c`, `examples/05_lcd_dht_servo.c` (generic).
- `lab06_lcd_dht` đã có (generic, 2 Nucleo, ESP-IDF; bản Arduino sẽ có ở E1.3). Bridge chấm phải khớp `check_labs.py`: lời giải 10/10, `wrong/threshold_ge.c` 9/10, `wrong/no_negative.c` 8/10.
- **Mới:** `lab.json` có thể có `"requires": [...]` (13.6). Chấm bằng `engine: emulator` mà `features` của board thiếu mục nào → `ok: false` kèm thông điệp nêu mục thiếu. Renode hiện chưa có `dht`, nên chấm lab06 trên Renode phải bị từ chối.
- Renode `features` có thêm `lcd`, `servo`, `rgb`.
- Bộ chấm tham chiếu `c-runtime/tests/check_labs.py` đã có bước `dht` / `distance` và điều kiện `lcd` / `servo` / `rgb` (hàm `lcd_row`, `servo_angle`): dùng làm chuẩn đối chiếu.

## Bổ sung 2026-11-20 (sau khi runtime E1.3 xong)
- Thư viện Arduino thật (13.7) có ở cả hai chế độ. `plan` của sketch có `#include <LiquidCrystal_I2C.h>`, `<Adafruit_SSD1306.h>`, `<TM1637Display.h>`, `<ESP32Servo.h>`... trả về:
  - `plan.libraries`: tên thư viện.
  - `plan.include_dirs`: có thêm thư mục thư viện, là đường dẫn **tuyệt đối** (`C:\vhal-tools\arduino-libs\...`). Đừng nối chúng với thư mục dự án.
  - `plan.units`: có thêm unit `{"path": <tuyệt đối>, "user": false, "library": "<tên>"}`. Biên dịch unit có `library` với `-w`; nên cache object của chúng (khóa: lệnh dịch + mtime/kích thước file thư viện), vì Adafruit GFX/SSD1306 dịch khá lâu.
  - `DHT.h` ở Mô phỏng nhanh vẫn dùng bản tương thích của shim (board tự có header nên không kéo thư viện thật).
- Ví dụ mới để test: `examples/esp32_arduino/05_thu_vien_lcd_dht_servo.ino` (LCD + DHT + OLED + TM1637 + HC-SR04 + servo bằng thư viện thật).
  - Native: gửi `dht` 30500/65000, `distance` 150 → LCD dòng 0 `T:30.5\xdfC H:65%`, dòng 1 `D:15.0cm`.
  - Firmware thật (QEMU): kết quả như trên (`check_emu.py --only project`). Build lần đầu ~45 s, lần sau ~20 s nhờ cache object thư viện trong `api.build`. Nhớ timeout build đủ dài.
- QEMU `features` có thêm `i2c`, `oled`, `temp`, `seg7`, `lcd`, `servo`, `rgb`, `dht`, `hcsr04`. Vẫn không có `virtual_clock`, nên chấm bài trên QEMU vẫn bị từ chối như 12.4 (kiểm `virtual_clock` trước `requires`).
- Bridge không phải đổi gì cho QEMU: input `dht` / `distance`, sự kiện `lcd` / `servo` / `rgb` / `seg7` / `oled` đã đi qua `qemu_runner.py` theo đúng giao thức.
