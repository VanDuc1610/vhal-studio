# Brief M3 (2) — Codex: module `c-runtime/project/avr_check.py`

Claude đang làm runtime M3 (boards.json, shim native AVR, project.py). Để chạy song song, bạn viết **một module độc lập** cho PROJECT_SPEC **38.4** (đọc kỹ). Lần này được sửa **chỉ** file mới `c-runtime/project/avr_check.py` và file test mới `c-runtime/tests/avr_check_selftest.py`. Không sửa file nào khác (Claude nối vào `project.py`).

## API
```python
def avr_check(profile: dict, files: dict[str, str], *, timeout: float = 30, cancel: "threading.Event | None" = None,
              root: str | None = None) -> dict
```
- `profile`: profile board trong `boards.json`. Claude bảo đảm có `profile["avr"] = {"mcu": "atmega328p"|"atmega2560", "variant": "standard"|"eightanaloginputs"|"mega", "board_define": "ARDUINO_AVR_UNO"|"ARDUINO_AVR_NANO"|"ARDUINO_AVR_MEGA2560", "flash_max": int, "ram_max": int}` và `profile["fqbn"]`.
- `files`: `{đường dẫn tương đối dự án: nội dung}` (vd `firmware.ino`, `node2/firmware.ino`, `lib/x.h`, `src/a.cpp`). Chỉ biên dịch file của node: `.ino` (ghép theo thứ tự tên như Arduino: file `.ino` trùng tên thư mục/`firmware.ino` trước, rồi theo chữ cái), `.cpp`, `.c`; header chỉ include. Bỏ `vhal.json`, `scene.json`, `sketch.yaml`, `platformio.ini`.
- Trả dict đúng schema 38.4 (`status`, `reason`, `tool`, `flash`, `ram`, `diagnostics`, `ms`, `cached`).

## Yêu cầu
- Công cụ: `VHAL_AVR_ROOT` env hoặc `C:\vhal-tools\avr` (`core\` = arduino:avr 1.8.7: `cores/arduino`, `variants/*`, `libraries/*`, `boards.txt`; `gcc\bin\avr-g++.exe`, `avr-gcc.exe`, `avr-size.exe`, `avr-ar.exe`). Thiếu → `unavailable` + `reason`.
- Gọi thẳng avr-gcc (KHÔNG qua arduino-cli). Cờ theo 38.4. Ghép `.ino`: thêm `#include <Arduino.h>` + **tự sinh prototype** cho hàm định nghĩa trong `.ino` (như arduino-builder; làm bằng regex đơn giản là đủ cho ví dụ M3, ghi hạn chế) + `#line N "firmware.ino"` để chẩn đoán trỏ đúng file/dòng người dùng.
- Thư viện: lõi + `core/libraries/{Wire,EEPROM,SPI,SoftwareSerial,HID}` + `C:\vhal-tools\arduino-libs\*` có `library.properties` mà `architectures` gồm `avr` hoặc `*`. Chọn thư viện theo `#include <X.h>` trong mã người dùng (tìm header ở `src/` hoặc gốc thư viện, đệ quy include của thư viện như arduino-builder đơn giản).
- **Servo**: không có bản AVR offline → tạo stub `Servo.h` + `Servo.cpp` trong thư mục tạm (API: `attach(pin)`, `attach(pin,min,max)`, `write`, `writeMicroseconds`, `read`, `readMicroseconds`, `attached`, `detach`) và thêm chẩn đoán `avr_lib_stub` (`level:"info"`).
- Bộ nhớ: link ELF rồi `avr-size -A` (hoặc đọc section) → flash = `.text + .data`, RAM = `.data + .bss`; max từ `profile["avr"]`. Link lỗi do tràn (`region 'text' overflowed` / `data`) → vẫn cố đọc số từ thông báo ld; không được thì `null`.
- Mã chẩn đoán đúng 38.4 (`avr_int16`, `avr_compile`, `avr_flash_full`, `avr_ram_full`, `avr_ram_low` > 0.75, `avr_lib_stub`, `avr_gcc`). `file` là đường dẫn người dùng, file core/lib thành `<core>/...` hoặc `<lib>/Name/...`; không có vị trí → `null`.
- Cache: object lõi + thư viện theo khóa 38.4 trong `%TEMP%\vhal-avr-cache` (ghi nguyên tử: build vào thư mục tạm rồi `os.replace`); kết quả kiểm sketch theo hash. Không cache `unavailable`.
- `cancel` (threading.Event): kiểm định kỳ, khi bật thì **kill tiến trình gcc đang chạy** (Popen + poll), dọn temp, trả `unavailable` `reason:"cancelled"`. Hết `timeout` → `unavailable` `reason:"timeout"`.
- Dọn thư mục tạm của sketch sau khi xong (memory dự án: test từng rò 80 GB `%TEMP%`).
- Đường dẫn chỉ ASCII ở phía avr-gcc (thư mục dự án có dấu `vọc_code`, nên mọi file đưa vào gcc phải nằm trong `%TEMP%`).

## Self-test
`c-runtime/tests/avr_check_selftest.py` (chạy bằng python thường, không cần pytest), in `[PASS]/[FAIL]`:
- `int x = 300 * 200;` → `avr_int16` đúng dòng; `int t; if (t > 40000)` → `avr_int16`;
- `volatile char buf[3000]` có dùng: Uno `avr_ram_full`, Mega không;
- sketch gọi `WiFi.begin()` → `avr_compile`;
- Blink cơ bản `ok`, flash/RAM khác null;
- `#include <Servo.h>` → `avr_lib_stub`; `#include <LiquidCrystal_I2C.h>` biên dịch được;
- lần 2 cùng mã: `cached:true`, nhanh hơn;
- `VHAL_AVR_ROOT` trỏ chỗ trống → `unavailable`.
Profile giả trong self-test lấy theo mô tả `profile["avr"]` ở trên (đừng đọc boards.json, Claude đang sửa).

Thử chạy self-test trong sandbox (python hệ thống, avr-gcc ở `C:\vhal-tools\avr`); nếu sandbox không chạy được gcc thì ghi rõ, Claude chạy.

## Báo cáo
`bridge/REVIEW_M3_AVRCHECK_REPORT.md` (tiếng Việt).
