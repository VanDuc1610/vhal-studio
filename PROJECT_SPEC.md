# Virtual Peripheral Sandbox cho Embedded C

> Điều phối: Claude. Mọi thay đổi hợp đồng (mục 4–6, 8) phải qua điều phối và được ghi vào file này trước khi code theo.

## 1. Mục tiêu dự án
Xây dựng một công cụ thực hành & kiểm thử firmware **Embedded C** chạy trực tiếp trên PC (Windows / Linux) dành cho sinh viên ngành Kỹ thuật Nhúng.
- Sinh viên viết code C thuần thông qua lớp thư viện giả lập phần cứng **`vhal`** (GPIO, PWM, Button, ADC, UART, OLED 128x64).
- Code C được biên dịch bằng `gcc`/`clang` trên máy tính và kết nối với giao diện mạch ảo trên trình duyệt qua Python Backend.
- Cho phép **tự động hóa kiểm thử (Headless Test)** bằng cách bơm sự kiện phần cứng vào `stdin` và kiểm tra đầu ra ở `stdout` mà không cần cắm board thật.

> **Phạm vi:** Mô phỏng ở mức **HAL-level Host Simulator** (biên dịch native C trên PC), **không** giả lập tập lệnh CPU ARM hay thanh ghi phần cứng cấp thấp.

---

## 2. Kiến trúc tổng thể

```text
+---------------------------+       stdin / stdout        +----------------------------+       HTTP / WS        +------------------------+
|   Firmware C + vhal.c     |  <--- (JSON Lines) ------>  |   Python Bridge (FastAPI)  |  <------------------>  |   Virtual Board UI     |
|  (Compiled Native Binary) |                             |   compiler.py + runner.py  |      localhost:8000      |  (HTML / CSS / JS)     |
+---------------------------+                             +----------------------------+                        +------------------------+
```

### Cấu trúc thư mục (`vọc_code/`)
```text
vọc_code/
├── PROJECT_SPEC.md              # File đặc tả chung này (nguồn sự thật duy nhất)
├── coordination/                # [Điều phối] Brief cho từng agent + bảng trạng thái
├── c-runtime/                   # [Claude] Thư viện C vhal + bài lab mẫu + C unit tests
│   ├── include/vhal.h
│   ├── src/vhal.c               # (+ src/vhal_internal.h: hook chỉ dành cho test)
│   ├── examples/01_blink_button.c, 02_traffic_fsm.c, 03_oled_adc_uart.c
│   └── tests/test_vhal.c
├── bridge/                      # [Codex] Python Backend, Compiler & Runner
│   ├── __init__.py
│   ├── requirements.txt
│   ├── compiler.py
│   ├── runner.py
│   ├── server.py
│   └── tests/
│       ├── conftest.py
│       ├── test_compiler.py
│       ├── test_runner.py
│       └── test_e2e_scenario.py
└── web-ui/                      # [Gemini] Giao diện Board ảo (Static HTML/CSS/JS)
    ├── index.html
    ├── styles.css
    └── app.js
```

---

## 3. Phân chia nhiệm vụ giữa các Agent

### Agent 1 — Claude (`c-runtime/`) — ✅ đã hoàn thành
- Thiết kế và cài đặt `vhal.h` / `vhal.c` chuẩn **C11** (`-Wall -Wextra` không warning).
- Hỗ trợ cross-platform **Windows (MinGW/GCC)** và **Linux/macOS**:
  - Đọc `stdin` bằng background thread (`CreateThread` + `CRITICAL_SECTION` trên `#ifdef _WIN32`; `pthread` trên POSIX). **Không** dùng `fcntl`/`select` trên `stdin` vì không hoạt động với Windows pipe.
  - Gọi `setvbuf(stdout, NULL, _IONBF, 0)` (và `fflush(stdout)` sau mỗi dòng JSON) để tránh nghẽn buffer.
- Viết sẵn 3 bài lab mẫu trong `c-runtime/examples/` và unit test trong `c-runtime/tests/test_vhal.c`.

### Agent 2 — Codex (`bridge/`)
- Cài đặt backend **Python 3.10+** dùng **FastAPI + Uvicorn + WebSockets**.
- `compiler.py`: tự tìm `gcc` hoặc `clang`, biên dịch code C người dùng cùng `c-runtime/src/vhal.c` (`-std=c11 -Wall -Wextra -Ic-runtime/include`).
  - Link flags: Windows (`sys.platform == "win32"`) dùng `-lm` (không truyền `-lpthread`); Linux/macOS dùng `-lpthread -lm`.
  - Hỗ trợ đường dẫn có ký tự Unicode (`vọc_code`) và binary `.exe` trên Windows — **xem 8.6**.
- `runner.py`: chạy tiến trình firmware bằng `asyncio.create_subprocess_exec` (UTF-8), stream JSON Lines từ `stdout` sang WebSocket, ghi input từ WebSocket vào `stdin`, dọn dẹp process sạch sẽ khi `stop`/`reset`.
- `server.py`: cung cấp REST + WebSocket API và serve tĩnh thư mục `web-ui/` tại `/`.
- Viết `pytest` test suite, bao gồm cả **Headless Scenario Test** (gửi event `btn`/`adc` vào firmware và assert output `gpio`/`oled`).

### Agent 3 — Gemini (`web-ui/`)
- Xây dựng giao diện Board thực hành Nhúng bằng **HTML / CSS / Vanilla ES6 JS** (không cần bước build Node/Vite).
- Hiển thị Code Editor, Lab Selector, 8 LED (hỗ trợ GPIO & độ sáng PWM), 4 nút nhấn, 2 thanh trượt ADC (0..4095), màn hình OLED 128x64 (`<canvas>`), và Serial Monitor.

---

## 4. Đặc tả C API (`c-runtime/include/vhal.h`)

```c
// Hệ thống & Thời gian
void vhal_init(void);
void vhal_delay_ms(uint32_t ms);   // Sleep theo chunk nhỏ (~5ms), không block reader thread
uint32_t vhal_millis(void);

// GPIO & PWM (pin: 0..7)
void vhal_gpio_write(uint8_t pin, uint8_t val);   // val: 0 hoặc 1 (khác 0 coi là 1)
void vhal_pwm_write(uint8_t pin, uint8_t duty);   // duty: 0..255

// Input ngoại vi
uint8_t vhal_button_read(uint8_t id);             // id: 0..3 -> trả về 0 hoặc 1
uint16_t vhal_adc_read(uint8_t ch);               // ch: 0..1 -> trả về 0..4095 (12-bit)

// UART
void vhal_uart_print(const char *str);
int vhal_uart_available(void);
int vhal_uart_read(void);                         // trả về byte (0..255) hoặc -1 nếu rỗng

// OLED 128x64
void vhal_oled_clear(void);
void vhal_oled_pixel(uint8_t x, uint8_t y, uint8_t on);
void vhal_oled_text(uint8_t x, uint8_t y, const char *str); // Font ASCII 5x7, bước 6px, '\n' xuống 8px
void vhal_oled_flush(void);
```

---

## 5. Hợp đồng giao thức JSON Lines (`stdin` / `stdout` & `WS /ws`)
Mỗi thông điệp là **1 JSON object hợp lệ trên 1 dòng**, kết thúc bằng `\n` (firmware xuất `\n` thuần, không phải `\r\n`, kể cả trên Windows).

### A. Firmware -> Bridge (`stdout`)
| Sự kiện | Định dạng JSON | Ghi chú |
| :--- | :--- | :--- |
| Khởi động | `{"type":"ready","ts":0}` | Phát ra ngay cuối `vhal_init()` |
| GPIO | `{"type":"gpio","pin":0,"val":1,"ts":120}` | `pin`: `0..7`, `val`: `0\|1` |
| PWM | `{"type":"pwm","pin":0,"duty":128,"ts":125}` | `pin`: `0..7`, `duty`: `0..255` |
| UART TX | `{"type":"uart_tx","text":"Hello\\n","ts":130}` | Bắt buộc JSON-escape `\"`, `\\`, `\n`, `\r`, `\t` |
| OLED | `{"type":"oled","w":128,"h":64,"layout":"row_major_msb","data":"<2048 hex chars>","ts":140}` | 1024 bytes dạng hex |

**Quy ước tọa độ OLED (`row_major_msb`, 1024 bytes):** với mọi pixel `(x, y)` (`0 <= x < 128`, `0 <= y < 64`):
- `byte_index = y * 16 + (x >> 3)`
- `bit_mask = 1 << (7 - (x & 7))`

### B. Bridge -> Firmware (`stdin`)
| Sự kiện | Định dạng JSON | Ghi chú |
| :--- | :--- | :--- |
| Button | `{"type":"btn","id":0,"state":1}` | `id`: `0..3`, `state`: `1` (nhấn) / `0` (nhả) |
| ADC | `{"type":"adc","ch":0,"val":2048}` | `ch`: `0..1`, `val`: `0..4095` |
| UART RX | `{"type":"uart_rx","text":"ping\\n"}` | Chuỗi đã JSON-escape; C parser unescape về byte gốc |

### C. Bridge -> Browser (`WS /ws` bổ sung)
- `{"type":"status","state":"compiling|running|stopped|error","message":"..."}`

---

## 6. HTTP & WebSocket API (`bridge/server.py`, cổng `8000`)
- `GET /`: Serve `web-ui/index.html` và tài nguyên tĩnh trong `web-ui/` (không crash nếu `web-ui/` chưa tồn tại).
- `GET /api/examples`: Trả về danh sách bài lab mẫu `[{"name": "01_blink_button.c", "code": "..."}]` (đọc `c-runtime/examples/*.c`, sắp theo tên).
- `POST /api/run`: Nhận `{"code": "..."}`, compile và chạy firmware. Trả về `{"ok": true, "message": "..."}` hoặc `{"ok": false, "error": "<compiler log>"}`.
- `POST /api/stop`: Dừng tiến trình firmware đang chạy, trả về `{"ok": true}` (gọi khi không có gì chạy vẫn trả `ok: true`).
- `WS /ws`: Kênh song công stream JSON events giữa Firmware và Browser.

---

## 7. Tiêu chí hoàn thành (Definition of Done)
1. **Claude (`c-runtime/`):** Biên dịch và chạy pass `test_vhal.c`, biên dịch sạch cả 3 file trong `examples/` bằng `gcc -std=c11 -Wall -Wextra`. ✅
2. **Codex (`bridge/`):** Chạy `pytest bridge/tests` (từ gốc `vọc_code/`) pass toàn bộ, khởi chạy được `uvicorn bridge.server:app` từ gốc `vọc_code/`, compile & chạy thành công các bài lab từ `c-runtime/examples/`.
3. **Tích hợp End-to-End:** Mở `http://localhost:8000`, chọn `03_oled_adc_uart.c`, bấm **Build & Run**, kéo thanh trượt ADC thấy thanh OLED thay đổi, bấm nút ảo thấy LED đổi trạng thái, và gửi/nhận chữ qua Serial Monitor.

---

## 8. Quy ước tích hợp bổ sung (điều phối chốt — bắt buộc)

### 8.1 Ngữ nghĩa phát sự kiện của firmware (`vhal.c` đã cài đặt như sau)
- `gpio` / `pwm`: **chỉ phát khi giá trị đổi**; lần ghi đầu tiên của mỗi pin luôn phát (kể cả ghi 0).
- `oled`: `vhal_oled_flush()` **bỏ qua nếu framebuffer không đổi** so với lần gửi trước. Hex là **chữ thường**; phía đọc phải chấp nhận cả hoa/thường.
- `uart_tx`: một lần `vhal_uart_print` dài có thể bị **chia thành nhiều thông điệp** (≤256 byte thô mỗi cái, không cắt giữa ký tự UTF-8). Phía hiển thị **nối thẳng** `text`, không tự chèn xuống dòng.
- `ts`: mili-giây kể từ `vhal_init()` (uint32, có thể tràn sau ~49 ngày). Chỉ dùng để hiển thị/sắp xếp, không dùng để đồng bộ.
- Firmware khởi động với mọi nút = 0, mọi ADC = 0, buffer UART RX rỗng (1024 byte, tràn thì bỏ byte mới).
- Firmware bỏ qua im lặng mọi dòng `stdin` sai (không phải JSON, sai kiểu, `id`/`ch` ngoài phạm vi, dòng > 4096 byte). ADC ngoài 0..4095 bị kẹp.

### 8.2 Hiển thị LED (UI)
Mỗi LED hiển thị theo **sự kiện mới nhất** của pin đó, bất kể loại: `gpio val=1` → sáng 100%, `val=0` → tắt, `pwm duty=d` → độ sáng `d/255`.

### 8.3 Đồng bộ trạng thái input khi firmware (re)start — **bridge chịu trách nhiệm**
- Bridge giữ cache trạng thái input mới nhất nhận từ browser: `btn[0..3]`, `adc[0..1]`.
- Ngay khi nhận `{"type":"ready"}` từ firmware mới, bridge **replay** cache vào `stdin` (chỉ các giá trị khác mặc định 0). Nhờ vậy thanh trượt ADC đang ở 2048 thì firmware mới cũng đọc 2048.
- `uart_rx` **không** được cache/replay.
- **Đảm bảo hội tụ, không đảm bảo tức thời (chốt vòng 2):** `vhal_init()` trả về ngay sau khi phát `ready`, nên code chạy ngay sau `vhal_init()` có thể vẫn đọc giá trị mặc định 0. Giá trị replay có hiệu lực trong vòng vài ms; test chỉ được yêu cầu kết quả đúng trong ≤ 500 ms. (Có thể nâng cấp bằng handshake `sync` nếu cần; chưa nằm trong hợp đồng.)
- UI không cần tự gửi lại trạng thái.

### 8.4 Kênh WebSocket `/ws`
- **Browser → Bridge:** chỉ `btn`, `adc`, `uart_rx` theo đúng định dạng 5.B. Bridge validate (kiểu số nguyên, phạm vi, `text` là string ≤ 2048 ký tự); sai → bỏ qua (có thể log). Nếu firmware chưa chạy: vẫn cập nhật cache (8.3), không ghi đi đâu cả.
- **Bridge → Browser:** chuyển tiếp nguyên văn mọi sự kiện JSON hợp lệ từ firmware + sự kiện `status`.
- Dòng `stdout` **không phải JSON** (VD sinh viên dùng `printf`) và mọi dòng `stderr` → bọc thành `{"type":"uart_tx","text":"<dòng>\n","ts":null,"raw":true}` để hiện trên Serial Monitor (UI có thể tô màu khác khi `raw:true`).
- Nhiều tab browser cùng kết nối: broadcast tới tất cả. Khi một client mới kết nối, bridge gửi ngay `status` hiện tại.

#### Đồng bộ cache khi mở lại trang (chốt Codex, 2026-11-21)
- Chọn **giữ cache và gửi trạng thái cho client mới**, không xóa cache khi mất client cuối. Nhờ vậy đóng/mở trang hoặc reconnect không làm cân về 0 hay làm mất giờ DS3231 có pin nuôi. Cache thuộc một bridge process, dùng chung cho các tab.
- Frame `status` đầu tiên của mỗi kết nối `/ws` có thêm `input_state`: `{"weight":{"0":1199000,"1":0},"rtc":"2026-11-21T08:00:03"}`. Đơn vị cân là mg; luôn có cả hai kênh, kênh chưa đặt hiện 0. `rtc` là giờ người dùng đặt đã cộng số giây monotonic trôi qua, hoặc `null` nếu chưa đặt. Đọc snapshot không đặt lại mốc thời gian, không ghi stdin và không đánh dấu kênh chưa đặt thành đã đặt.
- Sau mỗi input `weight` hoặc `rtc` hợp lệ, bridge broadcast `{"type":"input_state","weight":{...},"rtc":...}` tới **mọi tab**, kể cả tab gửi, ngay cả khi firmware dừng. Input sai không đổi cache và không phát frame này. Sự kiện đồng bộ là control event, không bị loại để nhường chỗ cho UART/GPIO flood.
- UI áp dụng snapshot/status và `input_state` vào ô số, thanh trượt cân và đồng hồ, **không gửi ngược input** và không lấy giá trị 0 mặc định của trang mới để ghi đè cache. Cân có mg ngoài khoảng thanh trượt vẫn hiện đúng ở ô số. Không hủy input người dùng đang chờ throttle khi áp dụng snapshot. Mốc giờ bridge tiếp tục chạy cả khi firmware dừng hoặc không còn client; sự kiện `rtc` từ firmware không cập nhật cache bridge.
- Khi firmware mới gửi `ready`, replay vẫn dùng đúng cache này trước `sync`. Không tự trừ bì hoặc đặt cân về 0 khi mở trang/Run. Nếu muốn firmware lấy mốc cân 0, người dùng phải đặt cân 0 trên UI trước khi Run; giá trị hiển thị phải trùng giá trị được replay.

### 8.5 Vòng đời & `status`
- Chỉ **một** firmware chạy tại một thời điểm; `POST /api/run` khi đang chạy → dừng cái cũ trước.
- Trình tự: `compiling` → (`error` kèm compiler log | `running`) → `stopped` (khi `/api/stop`, hoặc khi process tự thoát — `message` ghi exit code).
- Compile thành công nhưng có warning: `ok: true`, `message` chứa log warning để UI hiển thị.
- Firmware không phát `ready` trong 3 giây → coi là lỗi: kill, `status: error`.

### 8.6 Biên dịch trên Windows (đã kiểm chứng trên máy dev)
- MinGW.org **GCC 6.3 không mở được file qua đường dẫn tuyệt đối chứa `ọ`** (`v?c_code ... Invalid argument`).
- Cách đã chạy được: `cwd` = gốc `vọc_code/`, truyền `c-runtime/src/vhal.c` và `-Ic-runtime/include` dạng **đường dẫn tương đối**; code người dùng và file `.exe` đặt trong thư mục tạm **ASCII** (`tempfile.mkdtemp()`).
- Lệnh chuẩn: `gcc -std=c11 -Wall -Wextra -O0 -g -Ic-runtime/include <tmp>/main.c c-runtime/src/vhal.c -o <tmp>/fw.exe -lm` (+ `-lpthread` trên Linux/macOS).
- Timeout compile 30 s. Dọn thư mục tạm của lần chạy trước khi bắt đầu lần mới hoặc khi stop.

### 8.7 Runner
- Ưu tiên `asyncio.create_subprocess_exec`. Trên Windows cần `ProactorEventLoop` (mặc định Python ≥ 3.8); chạy `uvicorn` **không** `--reload`. Nếu môi trường vẫn ném `NotImplementedError`, chuyển sang `subprocess.Popen` + thread đọc, giữ nguyên interface.
- `StreamReader` limit ≥ 1 MB (dòng OLED ~2.2 KB, nhưng code sinh viên có thể in dòng dài). Dòng vượt giới hạn → bỏ, không crash.
- Chống ngập: firmware có thể in liên tục không delay. Hàng đợi gửi WS có giới hạn; khi đầy, ưu tiên bỏ khung `oled` cũ (chỉ giữ khung mới nhất), không bao giờ bỏ `status`.
- Stop: đóng stdin → `terminate()` → đợi 1 s → `kill()`; không để lại process mồ côi (kể cả khi server tắt).

### 8.8 Môi trường Python
- Máy dev có Python 3.14 và `site-packages` toàn cục đang hỏng (`pydantic_core`) → **bắt buộc venv riêng** `bridge/.venv`.
- `requirements.txt` dùng phiên bản hỗ trợ Python 3.14: `fastapi>=0.115`, `uvicorn[standard]>=0.32`, `pydantic>=2.12`, `httpx`, `pytest`, `pytest-asyncio` (nếu dùng).
- Chạy server: từ gốc `vọc_code/`, `bridge/.venv/Scripts/python -m uvicorn bridge.server:app --port 8000`.

### 8.9 Quy tắc phối hợp (áp dụng cho mọi giai đoạn)
- Mỗi agent **chỉ sửa thư mục của mình**. Cần đổi hợp đồng / phát hiện lỗi ở module khác → báo điều phối, không tự sửa chéo.
- Khi xong việc, agent báo cáo: file đã tạo, lệnh test + kết quả thật, điểm lệch so với spec (nếu có).

---

## 9. Giai đoạn B — Board profile (STM32 Nucleo / ESP32) (lộ trình: `coordination/ROADMAP.md`)

### 9.1 Board profile
- Danh sách và **công thức build** nằm trong `c-runtime/boards/boards.json` (nguồn sự thật, do `c-runtime` sở hữu). Bridge và UI **đọc file này**, không hardcode.
- Các id: `generic` (mặc định, tương thích ngược), `nucleo_f446re`, `nucleo_f411re`, `esp32_arduino` (C++), `esp32_idf`.
- Mỗi board có đúng 8 LED, 4 nút, 2 ADC, 1 UART, 1 OLED như board ảo hiện tại. `leds[i]` / `buttons[i]` / `adc[i]` ứng với `pin` / `id` / `ch` = `i` trong giao thức JSON Lines. **Giao thức mục 5 không đổi.**
- **Chiều nút nhấn:** giao thức vẫn quy ước `state:1` = đang nhấn. Shim tự đảo mức logic: pull-up thì nhấn đọc ra 0; pull-down thì nhấn đọc ra 1; không pull thì dùng `default_active_low` (B1 của Nucleo và BOOT của ESP32 có điện trở kéo lên sẵn trên board, nên là active-low).
- **Chân chưa nối với linh kiện ảo nào:** đọc ra 0, ghi thì bỏ qua. Shim in **một lần cho mỗi chân** ra stderr: `[vhal] WARN: PB7 khong noi voi linh kien ao nao`. Bridge hiển thị dòng này dạng `raw` (8.4).

### 9.2 Build (bridge)
- Theo `boards.json → build.rules`:
  - Nguồn `.c` biên dịch bằng `CC -std=c11`; nguồn `.cpp` bằng `CXX -std=gnu++17`.
  - `-I` / `-D` áp dụng cho mọi file.
  - `-include` (`force_include`) **chỉ áp dụng cho file người dùng**.
  - Board `lang=cpp` liên kết bằng `CXX`.
- Compiler: `CC` = `VHAL_CC` hoặc `gcc`/`clang`. `CXX` = `VHAL_CXX` nếu đặt, nếu không thì suy ra từ `CC` (`gcc`→`g++`, `clang`→`clang++`, cùng thư mục).
- `-include vhal_prelude.h` chuyển hướng `printf` / `puts` / `putchar` sang UART ảo (giống board thật đã retarget printf ra UART). Nhờ vậy không còn output thô xen giữa các dòng JSON. Dùng `fprintf(stdout, ...)` / `fwrite(stdout)` trực tiếp thì **không được hỗ trợ**: dòng JSON có thể bị hỏng.
- Toolchain: board `generic` chạy được với mọi GCC/clang (kể cả MinGW.org 6.3). Các board STM32/ESP32 cần mingw-w64 GCC ≥ 8 hoặc clang (MinGW.org 6.3 không link được hàm `weak` khi được gọi từ file khác). Công thức build tham chiếu: `c-runtime/tests/check_boards.py`.
- Ngắt GPIO (EXTI `HAL_GPIO_EXTI_Callback`, `attachInterrupt`, `gpio_isr_handler_add`) đã có ở giai đoạn B: callback chạy trên luồng đọc stdin, các callback được tuần tự hóa. Ngắt timer vẫn để giai đoạn C.
- Board ESP32 Arduino: phải khai báo hàm trước khi dùng (công cụ không tự sinh prototype như Arduino IDE). File `.ino` được lưu thành `firmware.cpp`.

### 9.3 API thay đổi
- `POST /api/run`: `{"code": "...", "board": "nucleo_f446re"}`. Thiếu `board` thì dùng `generic`; board không tồn tại thì trả `{"ok": false, "error": "Unknown board ..."}`.
- `GET /api/boards`: trả mảng `boards` trong `boards.json`. Bridge được phép bỏ các khóa build (`sources`, `include_dirs`, `defines`, `force_include`); phải giữ `id`, `name`, `family`, `lang`, `leds`, `buttons`, `adc`, `uart`, `oled`.
- `GET /api/examples`: `[{"name": "01_blink_button.c", "board": "generic", "code": "..."}]`. Lấy các file `*.c`, `*.cpp`, `*.ino` **trực tiếp** trong `examples_dir` của từng board (không đệ quy; `generic` dùng `examples/`). Sắp theo thứ tự board trong `boards.json`, rồi theo tên.

### 9.4 Handshake `sync` (thay cho mục "hội tụ" ở 8.3)
- Bridge → firmware: ngay sau khi nhận `ready` và ghi xong replay (8.3), bridge **luôn** gửi `{"type":"sync"}`, kể cả khi không có gì để replay.
- `vhal_init()` chờ `sync` tối đa `VHAL_SYNC_TIMEOUT_MS` (mặc định 300 ms; biến môi trường cùng tên ghi đè; `0` = không chờ) rồi mới trả về. Nhờ vậy dòng code ngay sau `vhal_init()` / `HAL_Init()` / `setup()` đọc đúng giá trị input đã đặt sẵn.
- Firmware cũ không biết `sync` sẽ bỏ qua nó (8.1). Chạy firmware tay ngoài terminal thì khởi động chậm thêm 300 ms.

### 9.5 Đa luồng
- `vhal` an toàn khi gọi từ nhiều luồng (task FreeRTOS giả lập bằng thread thật). Lệnh vẽ OLED từ nhiều task cùng lúc vẫn là trách nhiệm của code người dùng, giống như trên board thật.


## 10. Giai đoạn A — Chấm bài tự động (lộ trình: `coordination/ROADMAP.md`)

### 10.1 Tổng quan
- Chấm một bài = build **một lần**, sau đó mỗi test chạy trong **một process firmware mới** với `VHAL_CLOCK=virtual`.
- Bộ chấm chạy **tách biệt** với runner tương tác (mục 8.7): chấm bài không dừng firmware đang chạy trên UI và không gửi gì ra `/ws`.
- Kịch bản chấm viết theo **chỉ số logic** (`LED0`, `BTN0`, `ADC0`…), nên một kịch bản dùng chung được cho mọi board.
- Tham chiếu chạy được: `c-runtime/tests/check_labs.py` (Claude viết). Đây là bộ diễn giải kịch bản tham chiếu. **Khi văn bản mục này và tham chiếu khác nhau, báo điều phối**, không tự chọn.

### 10.2 Đồng hồ ảo (giao thức bổ sung, chỉ khi `VHAL_CLOCK=virtual`)
- **Bật:** biến môi trường `VHAL_CLOCK=virtual`. Khi đó firmware gửi `{"type":"ready","ts":0,"clock":"virtual"}`. Nếu `ready` không có `"clock":"virtual"` thì runtime đã cũ, bộ chấm báo lỗi và **không** chấm.
- **Thời gian đứng yên ở 0** cho tới khi bridge cấp thêm. Trình tự khởi động không đổi: `ready` → replay `initial` (10.3) → `sync` (9.4). Sau đó bridge gửi `run`.
- **Bridge → firmware:** `{"type":"run","until":T}`, với T là ms ảo **tuyệt đối**. T phải tăng dần; giá trị nhỏ hơn hoặc bằng giới hạn hiện tại bị bỏ qua.
- **Firmware → bridge:** `{"type":"time","t":T}` khi đồng hồ chạm T **và** mọi luồng firmware đều đang chờ.
  - Mọi output đứng trước dòng này trên stdout đều có `ts ≤ T`.
  - Sau đó firmware đứng yên. Input gửi lúc này có hiệu lực **đúng tại T**: luồng đọc xử lý theo thứ tự, và callback ngắt GPIO chạy ngay khi nhận input.
- **`ts`** của mọi sự kiện là ms ảo.
- **Ngữ nghĩa thời gian:**
  - `delay` / `sleep` tốn đúng thời lượng yêu cầu.
  - Mỗi lần đọc thời gian hoặc gọi một API vhal tốn 1 µs ảo, nên vòng lặp bận (`while (HAL_GetTick() - t < 500);`, poll nút liên tục) vẫn tiến.
  - `HAL_Delay(n)` kéo dài n+1 ms như HAL thật. Người viết kịch bản đặt dung sai cho phù hợp.
- **Đa luồng:** task FreeRTOS là luồng thật nhưng thời điểm thức là tất định. Đồng hồ chỉ tiến khi mọi task đều đang chờ.
- **Không bao giờ trả thời gian:** vòng lặp không gọi API nào (`while (1) {}`) hoặc firmware kẹt sẽ không gửi `time`. Bridge phát hiện bằng **watchdog thời gian thực** (10.4).

### 10.3 Kịch bản chấm (`scenario.json`)
```json
{
  "version": 1,
  "title": "Lab 02 — Nút nhấn đảo LED",
  "tests": [
    {
      "name": "Nhấn BTN0 lần 1 → LED0 sáng",
      "points": 2,
      "initial": {"btn": {"0": 0}, "adc": {"0": 0, "1": 0}},
      "steps": [
        {"wait": 300},
        {"btn": 0, "state": 1, "desc": "Nhấn BTN0"},
        {"expect": {"gpio": 0, "is": 1}, "within": 100},
        {"btn": 0, "state": 0}
      ]
    }
  ]
}
```
- Khóa cấp kịch bản: `version` (bắt buộc, = 1), `title`, `tests`, `real_timeout_s` (tùy chọn, watchdog 10.4).
- `initial` (tùy chọn) được gửi như replay, trước `sync`. Mặc định mọi nút = 0 và mọi ADC = 0.
- Thời gian bắt đầu mỗi test là t = 0. "Bây giờ" (`now`) là thời gian ảo mà firmware đang đứng.
- Mỗi bước có đúng **một** khóa hành động và tùy chọn thêm `"desc"`, là mô tả hiện ra trong báo cáo.

| Bước | Ý nghĩa | `now` sau bước |
| :--- | :--- | :--- |
| `{"wait": N}` | Chạy thêm N ms | `now + N` |
| `{"btn": i, "state": 0\|1}` | Đặt nút (1 = nhấn) | không đổi |
| `{"press": i, "ms": H}` | = nhấn, `wait H` (mặc định 100), nhả | `now + H` |
| `{"adc": ch, "val": v}` | Đặt ADC (0..4095) | không đổi |
| `{"uart": "text"}` | Gửi `uart_rx` | không đổi |
| `{"expect": COND, "within": W}` | Đạt khi COND đúng tại một mốc ms nào đó trong `[now, now + W]`. `within` mặc định 0, tức kiểm tra ngay | mốc ms **đầu tiên** COND đúng |
| `{"hold": COND, "for": D}` | COND phải đúng tại **mọi** mốc ms trong `[now, now + D]` | `now + D` |
| `{"period": {"gpio": i}, "ms": P, "tol": T, "cycles": C, "within": W}` | Chờ (≤ W ms) đủ C + 1 cạnh lên của LED i **sau** `now`. Mọi khoảng giữa hai cạnh lên liên tiếp phải nằm trong `[P - T, P + T]` | thời điểm cạnh lên cuối |

- **Độ phân giải 1 ms:** với `expect`, `hold` và `period`, bridge cho firmware chạy **từng 1 ms** (`run until now+1`) và kiểm tra sau mỗi `time`. Được phép tối ưu, miễn kết quả giống hệt.
- **Điều kiện COND:**
  - `{"gpio": i, "is": 0|1}`: trạng thái LED i theo sự kiện `gpio` mới nhất có `ts ≤ now`. Chưa từng ghi thì coi là 0.
  - `{"pwm": i, "is": d}` hoặc `{"pwm": i, "min": a, "max": b}`: duty PWM mới nhất. Chưa từng ghi thì coi là 0.
  - `{"uart": "chuỗi"}`: chuỗi xuất hiện trong **văn bản UART** (`uart_tx` không có `raw`), tính từ **con trỏ UART**. Khi khớp, con trỏ dời tới ngay sau chỗ khớp, nên hai lần `expect` cùng chuỗi phải thấy hai lần xuất hiện. Con trỏ bắt đầu ở 0 mỗi test.
  - `{"uart_re": "regex"}`: giống `uart` nhưng dùng biểu thức chính quy (cú pháp Python `re`, tìm bằng `search`).
  - `{"oled": [x, y], "is": 0|1}`: pixel của khung OLED mới nhất (`row_major_msb`).
  - `{"all": [COND, ...]}` / `{"any": [COND, ...]}`: kết hợp điều kiện.
  - Trong `hold` **không** được dùng `uart` / `uart_re`, kể cả lồng trong `all` / `any`. Kịch bản như vậy là kịch bản lỗi.
- **Test đạt** khi mọi bước đạt. Gặp bước fail đầu tiên thì dừng test. Điểm test là `points` (mặc định 1) hoặc 0.
- **Validate trước khi chạy:** khóa lạ, thiếu khóa hoặc chỉ số ngoài phạm vi (LED 0..7, nút 0..3, ADC 0..1, pixel 128 × 64) thì trả lỗi kịch bản, nêu rõ test và bước.

### 10.4 Lỗi khi chạy một test (test đó được 0 điểm, các test khác vẫn chạy)
| Tình huống | Thông điệp gợi ý |
| :--- | :--- |
| Không có `ready` trong 10 s thật (rộng hơn Run vì máy có thể đang quét exe mới build) | "Firmware không gọi vhal_init() / HAL_Init() / setup() …" |
| Sau một `run`, không nhận được **dòng output nào** trong `real_timeout_s` (mặc định 5 s thật). Mỗi dòng output đều làm thời gian ảo tiến, nên firmware còn in ra thì chắc chắn sẽ tới `time`; vì vậy chờ theo từng dòng là đủ | "Firmware treo ở t=… ms (vòng lặp không gọi delay/API nào?)" |
| stdout đóng (EOF) trước khi test xong. Lấy mã thoát bằng cách chờ process tối đa 0,5 s, vì trên Windows pipe có thể đóng trước khi process báo thoát; **không** được báo nhầm thành "treo" | "Firmware thoát (mã …) ở t=… ms", hoặc "… trước khi gửi ready" |
| Mọi trường hợp trên | Kill + chờ process, kể cả khi lỗi xảy ra ngay trong handshake |

### 10.5 Gói bài lab (`c-runtime/labs/<lab_id>/`, do Claude sở hữu)
| File | Nội dung |
| :--- | :--- |
| `lab.json` | `{"id", "title", "summary", "order", "solutions": {board: path}, "starters": {board: path}}`. Board hỗ trợ = các khóa của `solutions`; mọi lời giải tham chiếu phải đạt điểm tối đa. `starters` là tùy chọn |
| `README.md` | Đề bài, Markdown tối giản: `#` / `##` / `###`, đoạn văn, danh sách `-` và `1.`, `**đậm**`, `` `code` ``, khối ```` ``` ````, bảng `\|` |
| `scenario.json` | Kịch bản chấm (10.3) |
| `wrong/` | Bài sai mẫu dùng để test bộ chấm. `lab.json` có `"mutants": [{"file", "board", "must_fail": ["tên test", ...]}]` |

- `starter/` được **sinh** từ `solutions/` bằng `c-runtime/labs/make_starters.py`: mỗi khối `/* BEGIN SOLUTION: … */ … /* END SOLUTION */` thành `/* TODO: … */`. Không sửa tay.
- Hiện có 4 lab (`lab01_blink`, `lab02_button`, `lab03_adc_pwm`, `lab04_uart_cmd`) cho cả 5 board. `check_labs.py` chứng minh: lời giải đạt điểm tối đa, bài sai bị bắt đúng test, starter build được.

### 10.6 Bridge
- **CLI:**
  ```
  python -m bridge.grade BAI.c [BAI2.c ...] --board B (--lab ID | --scenario FILE) [--json OUT] [--jobs N]
  ```
  - In bảng điểm ra màn hình, ghi báo cáo JSON (một object, hoặc mảng nếu chấm nhiều bài).
  - Mã thoát: 0 nếu mọi bài đạt điểm tối đa; 1 nếu có bài chưa đạt; 2 nếu sai tham số hoặc kịch bản lỗi.
- **`GET /api/labs`:**
  ```json
  [{"id", "title", "summary", "order", "boards": [...], "readme": "markdown",
    "starters": {"board": "code"}, "tests": [{"name", "points"}], "max_score"}]
  ```
  Không trả `steps`, để học viên không đọc được đáp án.
- **`POST /api/grade`:** nhận `{"code", "board", "lab"}`, trả **báo cáo** dưới đây.
  - Chấm tối đa 2 bài cùng lúc. Nhiều hơn thì xếp hàng, không từ chối.
  - Board không thuộc lab trả `{"ok": false, "error": "..."}`.
- **Báo cáo:**
  ```json
  {"ok": true, "lab": "lab02_button", "board": "generic", "score": 7, "max_score": 10,
   "build_log": "warning ...",
   "tests": [{"name": "...", "points": 2, "passed": false, "earned": 0, "t_end": 1200,
              "failure": {"step": 3, "desc": "...", "message": "LED0 = 0 (đổi lần cuối ở t=0 ms)", "t": 1200},
              "uart": "≤ 2000 ký tự UART cuối", "warnings": ["[vhal] WARN: ..."]}]}
  ```
  - `failure` là `null` khi test đạt. `step` đánh số từ 1.
  - Build lỗi: `{"ok": false, "error": "<compiler log>", "lab", "board", "score": 0, "max_score", "tests": []}`.
- **Cache build runtime:** từ giai đoạn A, chấm bài build rất nhiều lần. Bridge cache file `.o` của runtime (không cache file người dùng) theo khóa (board, CC/CXX + version, cờ build, hash nội dung nguồn và header). Áp dụng cho cả `/api/run`.

### 10.7 UI
- **Panel "Bài tập"** đặt cạnh bộ chọn ví dụ:
  - Danh sách lab hỗ trợ board đang chọn, sắp theo `order`.
  - Hiện đề bài (render Markdown tối giản 10.5, **không** dùng CDN).
  - Nút "Nạp code mẫu" nạp starter, có hỏi xác nhận khi editor đã sửa.
- **Nút "Chấm bài":**
  - Gửi `POST /api/grade` với code hiện tại.
  - Trong lúc chấm: khóa nút và hiện trạng thái đang chấm.
  - Kết quả: tổng điểm và từng test (đạt / không đạt, điểm, `failure.message` kèm `desc` của bước fail). Bấm vào một test thì xem `uart` và `warnings` của test đó.
  - Build lỗi: hiện log như khi Run.
- Không làm hỏng chức năng hiện có. Bridge không có `/api/labs` thì ẩn panel.


## 11. Giai đoạn C — Ngoại vi nâng cao (lộ trình: `coordination/ROADMAP.md`)

### 11.1 Linh kiện mới trên board ảo (nguồn sự thật: `boards.json`, khóa `i2c`, `seg7`, `buzzer`, `temp`)
| Linh kiện | generic | NUCLEO-F446RE / F411RE | ESP32 (Arduino + IDF) |
| :--- | :--- | :--- | :--- |
| OLED SSD1306 @0x3C (I2C) | `vhal_oled_*` hoặc `vhal_i2c_*` | I2C1: PB8 SCL / PB9 SDA | SDA 21 / SCL 22 |
| Cảm biến nhiệt độ LM75 @0x48 (I2C) | `vhal_i2c_*`, `vhal_temp_read_mc()` | I2C1 | SDA 21 / SCL 22 |
| LED 7 đoạn 4 số TM1637 | `vhal_seg7_write()` | CLK PA4 / DIO PB0 | CLK 16 / DIO 17 |
| Buzzer | `vhal_tone()` | PB4 = TIM3_CH1 (AF2) | GPIO32 (LEDC / `tone()`) |

- Mọi board đều có cùng bộ linh kiện. Bộ cũ (8 LED, 4 nút, 2 ADC, UART, OLED) **không đổi**.
- Địa chỉ I2C trong `boards.json` ghi bằng số thập phân (60 = 0x3C, 72 = 0x48).

### 11.2 Giao thức bổ sung
**Firmware → bridge** (bridge chuyển nguyên vẹn lên `/ws`):

| Sự kiện | Ý nghĩa |
| :--- | :--- |
| `{"type":"tone","freq":2000,"ts":…}` | Buzzer kêu ở `freq` Hz. `0` = im. Chỉ gửi khi đổi |
| `{"type":"seg7","data":"004f866d","on":1,"ts":…}` | 4 byte hex, chữ số trái → phải; `on: 0` = tắt màn hình. Chỉ gửi khi đổi |
| `oled` | Không đổi. SSD1306 qua I2C được làm tươi ~40 Hz, và chỉ gửi khi khung hình đổi |

Mã một chữ số của `seg7`:
- bit0..bit6 = đoạn a..g.
- **bit7 của chữ số 1** (đếm từ 0) là **dấu hai chấm** giữa chữ số 1 và 2.
- **bit7 của các chữ số khác** là **dấu chấm thập phân** ngay sau chữ số đó.

Ví dụ: `004f866d` = `" 31.5"`, `06db4f66` = `"12:34"`.

**Bridge → firmware:**
- `{"type":"temp","val":25500}`: nhiệt độ cảm biến, đơn vị **m°C**, số nguyên trong `−55000..125000`.
- Trình duyệt gửi lên qua `/ws` như `adc`. Bridge kiểm tra kiểu và phạm vi, lưu cache, và **replay** như `btn` / `adc` (8.3, 9.4).
- Firmware chưa nhận giá trị nào thì mặc định 25 °C.

### 11.3 Ngắt và đồng hồ ảo (bổ sung 10.2)
- **Ngắt timer**:
  - STM32: `HAL_TIM_Base_Start_IT` → `HAL_TIM_PeriodElapsedCallback`, chu kỳ = (PSC+1)(ARR+1)/f_TIM, f_TIM = PCLK×2 nếu bộ chia APB ≠ 1; `SysTick_Config` → `SysTick_Handler`.
  - ESP-IDF: `esp_timer`, `gptimer`, FreeRTOS `xTimer*`.
  - Arduino: `timerBegin` / `timerAlarm` (core 3.x) và `timerBegin(num, div, up)` / `timerAlarmWrite` (core 2.x).
  - generic: `vhal_timer_start`.
- **ISR không bao giờ chạy chồng nhau** (EXTI, timer). `__disable_irq` / `noInterrupts` / `portENTER_CRITICAL` chặn ISR thật.
- **Đồng hồ ảo:**
  - Khi ISR và luồng thường tới hạn **cùng một mốc**, ISR chạy trước (như ngắt đang chờ được NVIC phục vụ).
  - `esp_timer` (task ưu tiên cao) cũng được ưu tiên như vậy nhưng không giữ khóa ngắt.
- **Vòng lặp quay chờ không gọi API** (`while (!flag) {}`, `while (ms_ticks - s < n) {}`): bộ phá kẹt cho thời gian ảo tiến, mỗi bước tối đa 1 ms, sau mỗi ~2 ms **CPU** quay vòng của luồng.
  - Đo bằng thời gian CPU, nên luồng chỉ bị hệ điều hành tạm dừng không bị coi là kẹt, và kết quả vẫn tất định khi máy bận.
  - Hệ quả 1: vòng lặp như vậy chạy chậm hơn thời gian thực khi chấm, khoảng 1 ms ảo cho mỗi ~2 ms CPU.
  - Hệ quả 2: chương trình `while (1) {}` thuần không còn bị báo "treo". Thời gian vẫn trôi, và test trượt vì không có output đúng. Watchdog 10.4 chỉ còn bắt process thật sự kẹt.

### 11.4 I2C
- Địa chỉ 7 bit ở `vhal_i2c_*`, ESP-IDF, `Wire`. **HAL STM32 dùng địa chỉ 8 bit** (`0x3C << 1`). Truyền nhầm 7 bit thì nhận **NACK** như chip thật, kèm cảnh báo chỉ cách sửa.
- Không có thiết bị ở địa chỉ đó → NACK:
  - HAL trả `HAL_ERROR` + `HAL_I2C_ERROR_AF`;
  - IDF trả `ESP_FAIL` / `ESP_ERR_NOT_FOUND` (probe);
  - `Wire.endTransmission()` trả `2`.
- Sai chân (không phải I2C1 / SDA21-SCL22) → mọi giao dịch NACK, kèm cảnh báo.
- **SSD1306:** mô phỏng ở mức chip.
  - Control byte `0x00` / `0x40` / Co.
  - Ba chế độ địa chỉ: ngang, dọc, page.
  - Lệnh `21` / `22` / `B0-B7` / `A0-A1` / `C0-C8` / `A6-A7` / `AE-AF` / `A4-A5`. Các lệnh khác (contrast, charge pump…) được nhận nhưng không mô phỏng.
  - **A1 + C8 cho hình đúng chiều**, như khởi tạo của Adafruit và u8g2.
  - Tham số lệnh được ghép qua nhiều giao dịch.
- **LM75:** thanh ghi `0` nhiệt độ (11 bit bù 2, 0,125 °C, căn trái), `1` config, `2` THYST, `3` TOS.

### 11.5 Thanh ghi trực tiếp (STM32)
- `GPIOx->MODER/OTYPER/PUPDR/IDR/ODR/BSRR` và `SysTick->CTRL/LOAD/VAL` hoạt động như chip thật:
  - `BSRR` đọc ra 0, set ưu tiên reset.
  - `IDR` đọc đúng mức chân **tại thời điểm đọc**.
  - `COUNTFLAG` tự xóa khi đọc `CTRL`.
- **Chưa bật `RCC->AHB1ENR` thì ghi GPIO không có tác dụng**, kèm cảnh báo. `__HAL_RCC_GPIOx_CLK_ENABLE()` bật đúng bit đó, nên HAL và thanh ghi dùng chung trạng thái.
- `stm32f4xx.h` có các tên bit CMSIS thông dụng, cả cũ (`GPIO_MODER_MODER5_0`, `GPIO_ODR_ODR_5`, `GPIO_BSRR_BS_5`) lẫn mới (`MODE5_0`, `OD5`, `BS5`).
- Startup tự chạy trước `main()` (như `Reset_Handler` → `SystemInit`), nên code không gọi `HAL_Init` vẫn kết nối board ảo.
- **Cơ chế:**
  - Windows x64 / Linux x86-64: bắt **từng lệnh** (khóa trang + single-step), không lỡ lần ghi nào.
  - Nền tảng khác (macOS, ARM, Cygwin/MSYS POSIX): thăm dò mỗi 1 ms, có thể lỡ các lần ghi sát nhau, và không dùng để chấm bài.
- Chưa hỗ trợ ở mức thanh ghi: TIM, USART, ADC, EXTI/NVIC (dùng HAL cho các ngoại vi này).

### 11.6 Chấm bài (bổ sung 10.3)
- **Bước** `{"temp": 31.5}`: gửi `temp` (°C, số thực −55..125; bridge đổi sang m°C, làm tròn). `initial` nhận thêm `"temp": 25.5`.
- **Điều kiện mới** (dùng được cả trong `hold`):
  - `{"tone": 2000}`: tần số đúng bằng; `{"tone": 0}`: im.
  - `{"tone": {"min": 1900, "max": 2100}}`: tần số trong khoảng.
  - `{"seg7": "31.5"}`: chữ trên LED 7 đoạn (giải mã theo 11.2, bỏ khoảng trắng hai đầu) bằng chuỗi này. `""` = màn hình tắt.
- Bảng giải mã ký tự và mọi chi tiết khác: tham chiếu `check_labs.py` (`SEG7_CHARS`, `seg7_text`). Ký tự không có trong bảng thành `?`.
- Lab mới: `lab05_thermo_alarm` (5 board).


## 12. Giai đoạn D — Chạy firmware THẬT trên emulator (lộ trình: `coordination/ROADMAP.md`)

### 12.1 Tổng quan
- Ngoài đường **native** (mục 8–11: code biên dịch cho PC, gọi API giả), board STM32/ESP32 có thêm đường **emulator**: code được biên dịch bằng toolchain thật thành firmware cho chip thật, rồi chạy trong emulator.
  | Board | Toolchain | Emulator | Ghi chú |
  | :--- | :--- | :--- | :--- |
  | `nucleo_f446re`, `nucleo_f411re` | `arm-none-eabi-gcc` + HAL/CMSIS chính hãng ST | Renode 1.17 | Mức thanh ghi thật cho mọi ngoại vi Renode có |
  | `nucleo_l476rg` (E4.2) | `arm-none-eabi-gcc` + HAL/CMSIS STM32L4 của ST | Renode 1.17, platform tự viết (15.9) | Như F4 |
  | `esp32_arduino`, `esp32_idf` | `xtensa-esp32-elf` + core Arduino-ESP32 4.0 (ESP-IDF 5.x build sẵn) | QEMU-Espressif 9.2 | CPU/FreeRTOS/IDF thật; GPIO/ADC/LEDC qua agent (12.5) |
  | `generic` | — | — | Chỉ native |
- Runner emulator nói **đúng giao thức JSON-lines của firmware native** (8, 9, 10.2, 11.2): bridge chạy nó thay cho `firmware.exe`. Sự kiện như cũ; `ready` có thêm `"emulator":"renode"|"qemu"`.
- Toolchain nằm ở `C:\vhal-tools` (đổi bằng `VHAL_TOOLS`), `arm-none-eabi-gcc` ở MSYS2 ucrt64. Mọi đường dẫn tìm qua `c-runtime/emu/tools.py`.

### 12.2 API Python cho bridge (`c-runtime/emu/api.py`, Claude sở hữu)
```python
import sys; sys.path.insert(0, "c-runtime/emu"); import api
api.engines()        # {"nucleo_f446re": {"emulator": "renode", "available": true, "features": [...]}, ...}
log, cmd = api.build(board, src_path, out_dir)   # chặn; lỗi biên dịch -> api.BuildError(e.log)
api.pool_cmd()       # lệnh chạy pool Renode (12.3)
```
- `src_path`: file code của người dùng — STM32: nội dung `main.c` (CubeMX hoặc thanh ghi); `esp32_arduino`: sketch `.ino`; `esp32_idf`: `.c` có `app_main`. Tên file tùy ý.
- `out_dir`: thư mục build riêng cho mỗi lần (nên là đường dẫn ASCII, VD trong `%TEMP%`). Runner chép những gì nó cần, nên bridge xóa được `out_dir` sau khi runner thoát.
- Thời gian build: STM32 ~1 s (HAL được cache sau lần đầu ~30 s/board); ESP32 ~15 s.
- `log`: warning của compiler (hiện như build native). Lỗi: `BuildError.log` = log compiler, hiện như lỗi build native.
- `cmd`: list argv; chạy bằng `subprocess.Popen(cmd, stdin=PIPE, stdout=PIPE, stderr=PIPE)`. stderr (lỗi hạ tầng, VD thiếu Renode) bọc thành `uart_tx` raw như 8.5.

### 12.3 Vòng đời runner
- **Dừng:** bridge **đóng stdin** của runner rồi chờ tối đa 5 s; runner thấy EOF thì tự tắt Renode/QEMU và thoát. Quá hạn mới kill **cả cây process** (`taskkill /T /F`). Kill thẳng runner sẽ bỏ lại Renode/QEMU mồ côi.
- **`ready`:** đến sau ~0,4 s nếu có pool, ~17–30 s nếu khởi động lạnh (Renode .NET), ~1,5 s với QEMU. Timeout `ready` cho emulator: **60 s**. Native: Run **3 s** (người dùng chốt 2026-11-19), chấm bài 10 s (10.4).
- **Pool Renode** (`renode_pool.py`): giữ sẵn mỗi board STM32 một Renode đã nạp platform.
  - Bridge chạy `api.pool_cmd()` một lần khi khởi động (nếu `engines()` báo STM32 `available`), đọc dòng `VHAL_RENODE_POOL <port>` từ stdout, rồi đặt biến môi trường `VHAL_RENODE_POOL=<port>` cho mọi runner Renode.
  - Giữ stdin của pool mở suốt đời server; đóng stdin = pool tự kill mọi instance và thoát. Pool cần ~30–40 s để hâm nóng lúc đầu và sau mỗi lần giao; trong lúc đó runner tự khởi động lạnh.
- **Replay input** (8.3, 9.4, 11.2): như native. Runner Renode chờ `sync` tối đa 3 s rồi mới chạy CPU; QEMU chạy CPU ngay (ROM + bootloader mất ~3 s nên input replay vẫn tới trước `setup()`).
- Một firmware tương tác tại một thời điểm (8.7). Chấm bài: tối đa 2 emulator cùng lúc (mỗi Renode ~300 MB RAM).

### 12.4 Ngoại vi theo emulator (`features` trong `api.engines()`)
| Ngoại vi | Renode (STM32) | QEMU (ESP32) |
| :--- | :--- | :--- |
| LED (`gpio`), PWM (`pwm`) | ✅ ODR thật; PWM tính từ thanh ghi TIM (CCR/ARR) | ✅ qua agent (`gpio_set_level`, LEDC) |
| Nút (`btn`), ngắt EXTI | ✅ mức chân thật → EXTI/NVIC thật | ✅ qua agent; ISR chạy trong task ưu tiên cao |
| ADC (`adc`) | ✅ ADC1 kênh 0/1 | ✅ qua agent (`adc_oneshot_*`, `analogRead`) |
| UART | ✅ USART2, hoặc UART theo `wiring.serial` từ E4.2 (không mô phỏng baud) | ✅ UART0, kể cả log ROM/bootloader thật |
| Cân HX711 (`hx711`), DS3231 (`ds3231`) | ✅ từ E4.2 (15.9) | ❌ |
| I2C: OLED SSD1306, LM75 (`temp`) | ✅ I2C1 (model C# `vhal_i2c.cs`) | ❌ |
| TM1637 (`seg7`) | ✅ giải mã từ mức dây PA4/PB0 | ❌ |
| Buzzer (`tone`) | ✅ TIM3_CH1 trên PB4 | ✅ LEDC trên GPIO32 |
| Đồng hồ ảo (`virtual_clock`) → chấm bài | ✅ tất định | ✅ từ E3 (14.2; thời điểm có thể lệch ±1 ms giữa các lần) |
- Cây clock: runner đọc RCC (PLL/HPRE/PPRE) và đặt lại tần số SysTick/timer, nên code chạy HSI 16 MHz hay PLL 180 MHz đều đúng thời gian. CPU ảo chạy 20 MIPS (`VHAL_RENODE_MIPS`): delay bằng vòng lặp rỗng chậm hơn chip thật, delay bằng SysTick/HAL/timer thì đúng.
- Sự kiện có `ts` theo đồng hồ của firmware (ms). QEMU khởi động chậm hơn thời gian thực ~3–4 s (ROM + bootloader thật).

### 12.5 Agent ESP32 (`c-runtime/targets/esp32/vhal_esp32_agent.c`)
- Model GPIO của QEMU-Espressif chỉ là vỏ (không lưu `GPIO_OUT`, không có input), và không có ADC. Vì firmware do ta build, agent được link kèm bằng `-Wl,--wrap=` các hàm `gpio_set_level/get_level/config/set_intr_type/isr_handler_add/remove`, `ledc_*`, `adc_oneshot_read/get_calibrated_result`.
- Agent trao đổi qua vùng RAM `vhal_mb`; runner đọc/ghi vùng đó bằng kênh qtest của QEMU.
- Giới hạn: code ghi thẳng thanh ghi GPIO ESP32 (`GPIO.out_w1ts`, `REG_WRITE`) **không** được thấy.

### 12.6 Bridge
- `POST /api/run` và `POST /api/grade` nhận thêm `"engine": "native" | "emulator"` (mặc định `native`).
  - `emulator` với board không có, hoặc `available: false` → `{"ok": false, "error": "..."}` nói rõ thiếu gì.
  - Chấm bài với `emulator` chỉ khi board có `virtual_clock`; ngược lại trả lỗi "Chấm bài trên QEMU chưa hỗ trợ, hãy dùng chế độ mô phỏng nhanh".
  - Watchdog 10.4 khi chấm bằng emulator: **60 s** không có output (Renode chạy chậm hơn native; một bước `run` dài có thể mất vài chục giây).
- `GET /api/boards`: mỗi board có thêm `"emulator": api.engines()[id]` (hoặc `null`).
- `/ws`: không đổi. Build emulator có thể mất tới ~2 phút ở lần đầu: `/api/run` vẫn trả lời khi build xong như hiện tại, UI tự hiện trạng thái chờ.

### 12.7 UI
- Với board có `emulator.available`, cạnh nút Run có công tắc **"Mô phỏng nhanh / Firmware thật"** (nhớ theo board trong `localStorage`); gửi `engine` tương ứng.
- Đang build/khởi động ở chế độ firmware thật: hiện trạng thái rõ ràng ("Đang biên dịch firmware thật…", "Đang khởi động Renode/QEMU…"). Khi `ready` có `emulator`, hiện nhãn `Renode` / `QEMU` trên board.
- Linh kiện không có trong `features` bị làm mờ, tooltip "Chưa hỗ trợ trên <emulator>" (VD OLED, nhiệt độ, LED 7 đoạn khi chạy QEMU).
- Nút "Chấm bài" ở chế độ firmware thật: chỉ bật khi có `virtual_clock`.
- Không đổi gì ở chế độ native.


## 13. Giai đoạn E1 — Dự án thật: nhiều file, đấu dây, linh kiện và thư viện mới (lộ trình: `coordination/ROADMAP.md`)

### 13.1 Tổng quan
Mục tiêu: mở **nguyên thư mục dự án** (project CubeMX, sketch Arduino, project PlatformIO hay ESP-IDF), board tự nhận ra, chân linh kiện theo đúng cách người dùng đấu dây, bấm Run là chạy. Áp dụng cho cả **Mô phỏng nhanh** lẫn **Firmware thật**. Làm theo 3 bước, mỗi bước đều kiểm được riêng:

| Bước | Nội dung | Mục |
| :--- | :--- | :--- |
| E1.1 | Dự án nhiều file, nhận diện board, đấu dây `vhal.json` | 13.2–13.5 |
| E1.2 | Linh kiện mới: LCD 1602 I2C, DHT11/22, servo, HC-SR04, LED RGB | 13.6 |
| E1.3 | Thư viện Arduino phổ biến (bản thật), I2C + TM1637 cho QEMU | 13.7–13.8 |

**Mọi luật về dự án nằm ở runtime** (`c-runtime/project/project.py`, Claude sở hữu): file nào được biên dịch, board nào, đấu dây ra sao. Bridge và UI gọi API này, không tự suy luận lại.

### 13.2 Dự án
- Một dự án là danh sách file văn bản UTF-8: `[{"path": "Core/Src/main.c", "content": "..."}]`.
  - `path`: tương đối, dùng `/`, không có `..`, không bắt đầu bằng `/` hay ổ đĩa (`C:`), không chứa ký tự điều khiển. Sai → lỗi dự án, không build.
  - Giới hạn: tối đa **300 file** và **4 MB** tổng nội dung (sau khi đã bỏ các file trong danh sách bỏ qua bên dưới); mỗi file tối đa 1 MB.
- **Danh sách bỏ qua** (UI không cần tải lên, runtime cũng bỏ qua nếu có): `.git/`, `.pio/`, `.vscode/`, `.settings/`, `build/`, `Debug/`, `Release/`, `cmake-build-*/`, `Drivers/`, `Middlewares/`, `managed_components/`; mọi file có đuôi khác `.c .h .cpp .hpp .hh .ino .ioc .ini .json .txt .md .csv`; file `.json` khác `vhal.json`.
  - `Drivers/` (HAL/CMSIS mà CubeMX chép vào) được thay bằng HAL của ta: shim ở Mô phỏng nhanh, HAL chính hãng ST (đã cache) ở Firmware thật.
- `"code": "..."` (mục 9.3) vẫn được nhận: tương đương dự án một file, lấy bằng `project.files_from_code(board, code)` (tên `user_file` của board; riêng board Arduino là `firmware.ino` để được tự sinh prototype).
- Dự án mẫu: thư mục con trong `examples_dir` của board (VD `examples/nucleo_f446re/05_cubemx_lcd_dht/`) là một dự án; file lẻ vẫn là ví dụ một file như trước.

### 13.3 API runtime (`c-runtime/project/project.py`)
```python
import sys; sys.path.insert(0, "c-runtime/project"); import project
info = project.analyze(files)                       # files: {path: content}
plan = project.plan(board, files, engine="native")  # lỗi -> project.ProjectError(message)
```
- `analyze` (nhanh, không biên dịch) trả:
  - `kind`: `"cubemx" | "platformio" | "arduino" | "idf" | "single"`.
  - `board`: id board đoán được hoặc `null`; `board_reason`: chuỗi giải thích (VD `"Mcu.UserName=STM32F446RETx trong blink.ioc"`).
  - `config`: nội dung `vhal.json` (đã kiểm) hoặc `null`; `errors`: lỗi dự án/`vhal.json` (mảng chuỗi, rỗng nếu ổn).
- `plan` trả mọi thứ cần để build và chạy:
  - `units`: `[{"path", "lang": "c"|"cpp", "user": bool, "force_include": [...]}]`. `path` tương đối so với thư mục dự án, hoặc tuyệt đối (thư viện ngoài dự án, 13.7).
  - `generated`: `{path: content}` file sinh thêm (VD sketch `.ino` gộp lại thành `.ino.cpp` có prototype và `#line`). Bridge ghi các file này vào thư mục dự án trước khi build.
  - `include_dirs`: thư mục `-I` của dự án, đặt **trước** `include_dirs` của board. `defines`: `-D` thêm.
  - `ignored`: `[{"path", "reason"}]` để UI hiện; `warnings`: mảng chuỗi.
  - `wiring`: đấu dây đã phân giải (13.5). `env`: biến môi trường bridge phải đặt cho firmware (VD `VHAL_WIRING`); bridge không cần hiểu nội dung.
  - `libraries`: tên các thư viện Arduino được thêm vào (13.7).
  - `files`: file dự án đã bỏ thư mục gốc chung (người dùng kéo cả thư mục `Blink/` thì `Blink/Core/Src/main.c` thành `Core/Src/main.c`). `project.write_project(plan, dir)` ghi `files` + `generated` ra đĩa, đúng bố cục mà `units` và `include_dirs` tham chiếu.
- Công thức build native tham chiếu cho dự án: `build_project()` trong `c-runtime/tests/check_project.py`.
- Emulator: `api.build(board, project_dir, out_dir)` nhận thêm **thư mục dự án** thay cho một file. Runtime tự gọi `plan(..., engine="emulator")` và đưa đấu dây vào lệnh runner; `src_path` một file như 12.2 vẫn chạy.

### 13.4 Nhận diện board và chọn file
Thứ tự nhận diện (lấy dấu hiệu đầu tiên tìm được; `vhal.json` có `"board"` thì luôn thắng):

| Dấu hiệu | `kind` | Board |
| :--- | :--- | :--- |
| `*.ioc` có `Mcu.UserName=STM32F446…` / `STM32F411…` | `cubemx` | `nucleo_f446re` / `nucleo_f411re` |
| `platformio.ini` có `board = nucleo_f446re` / `nucleo_f411re` / `esp32*` (+ `framework = arduino` hay `espidf`) | `platformio` | tương ứng |
| Có file `.ino` | `arduino` | `esp32_arduino` |
| `main/` có `app_main`, hoặc có `sdkconfig` | `idf` | `esp32_idf` |
| Chỉ một file nguồn | `single` | theo nội dung (`HAL_Init` → STM32; `setup()` → Arduino; `app_main` → IDF), không chắc thì `null` |

Chọn file biên dịch (mọi kiểu dự án; file trong danh sách bỏ qua 13.2 đã bị loại):
- Biên dịch mọi `.c`/`.cpp` của dự án. `-I` = mọi thư mục có chứa `.h`/`.hpp`.
- STM32: bỏ thêm `startup_*.s`, `system_stm32f4xx.c`, `syscalls.c`, `sysmem.c`, file linker `.ld` (ta dùng bản của mình). **Giữ** `stm32f4xx_it.c` và `stm32f4xx_hal_msp.c`: ở Mô phỏng nhanh, shim cung cấp các hàm `HAL_*_IRQHandler` mà chúng gọi; ở Firmware thật chúng thay bản weak của ta (12, `vhal_target_stm32.c`).
- Arduino: `.ino` gộp theo luật Arduino IDE (file trùng tên thư mục, hoặc file có `setup()`, đứng đầu; các file còn lại theo thứ tự tên), thêm `#include <Arduino.h>`, prototype tự sinh và `#line` để báo lỗi đúng dòng gốc. Từ giai đoạn này, **Mô phỏng nhanh cũng tự sinh prototype** như Arduino IDE (bỏ hạn chế ở 9.2).
- `force_include` của board chỉ áp cho đơn vị người dùng **cùng ngôn ngữ phù hợp**: `Arduino.h` chỉ vào `.ino`/`.cpp`, không vào `.c`.
- PlatformIO: `src/`, `include/`, `lib/*/` (+ `lib/*/src`). ESP-IDF: `main/`, `components/*/` (+ `include/`). `CMakeLists.txt` bị bỏ qua.

### 13.5 Đấu dây (`vhal.json`)
```json
{
  "board": "nucleo_f446re",
  "wiring": {
    "leds":    ["PA5", "PB0"],
    "buttons": [{"pin": "PC13", "active_low": true}, "PA1"],
    "adc":     ["PA0"],
    "buzzer":  "PB4",
    "seg7":    {"clk": "PA4", "dio": "PB1"},
    "i2c":     {"bus": "I2C1", "oled": 60, "lm75": 72, "lcd1602": 39},
    "dht":     {"pin": "PA8", "type": "DHT22"},
    "servo":   ["PA6"],
    "hcsr04":  {"trig": "PA9", "echo": "PA10"},
    "rgb":     {"r": "PC6", "g": "PC8", "b": "PC9", "common_anode": false}
  }
}
```
- File tùy chọn, ở gốc dự án. **Khóa thiếu = đấu dây mặc định của board** (`boards.json` → `wiring`), tức là giống hệt hiện nay. Đặt `false` để gỡ một linh kiện (VD `"seg7": false`). `"wiring": "default"` = toàn bộ mặc định.
- Tên chân: STM32 `PA0`…`PH1`; ESP32 `GPIO2`, `2` hoặc `"2"`. Giới hạn: `leds` ≤ 8, `buttons` ≤ 4, `adc` ≤ 2, `servo` ≤ 2. Thứ tự trong mảng = chỉ số trong giao thức (`gpio` pin i, `btn` id i, `adc` ch i, `servo` id i), nên giao thức mục 5 giữ nguyên.
- Nút: `"PA1"` ngắn gọn = `{"pin": "PA1"}`; `active_low` bỏ trống thì theo luật pull ở 9.1.
- I2C: STM32 chọn `"bus"` là `I2C1` (PB8/PB9), `I2C1_ALT` (PB6/PB7), `I2C2` hoặc `I2C3` (chân theo `boards.json → i2c_buses`); ESP32 chọn chân tùy ý bằng `"sda"` / `"scl"` thay cho `bus` (VD `{"sda": "GPIO21", "scl": "GPIO22", "oled": 60}`). Giá trị thiết bị (`oled`, `lm75`, `lcd1602`) = địa chỉ 7 bit (thập phân hoặc chuỗi `"0x27"`), `false` = không gắn.
- `boards.json` của mỗi board có thêm:
  - `wiring`: đấu dây mặc định (cùng dạng như trên).
  - `pins`: mọi chân dùng được, kèm khả năng: `{"name": "PA5", "label": "PA5 · D13 · LD2", "caps": ["gpio", "pwm", "adc"]}`. UI dùng để hiện ô chọn chân; runtime dùng để kiểm tra.
- **Kiểm tra** (lỗi → `analyze.errors`, và `plan` ném `ProjectError`): chân không tồn tại; một chân dùng cho hai linh kiện (trừ khi trùng chính linh kiện mặc định đã bị gỡ); ADC trên chân không có `adc`; servo/RGB/buzzer trên chân không có `pwm` (chỉ cảnh báo, vì code có thể bit-bang); hai thiết bị I2C trùng địa chỉ.
- Firmware nhận đấu dây qua `plan.env` (bridge đặt nguyên vẹn). Không có `vhal.json` thì `env` vẫn có giá trị mặc định, nên bridge **luôn** đặt `env`.
- Nhãn chân trên board ảo lấy từ `wiring` đã phân giải (13.9): đấu LED0 vào PB0 thì nhãn là `PB0 · D14…`, không còn `PA5`.

### 13.6 Linh kiện mới (E1.2)
| Linh kiện | Mô phỏng | Mặc định |
| :--- | :--- | :--- |
| LCD 1602 qua PCF8574 @0x27 (I2C) | Mức chip: byte I2C → 4 bit → HD44780 (DDRAM, CGRAM, lệnh clear/home/entry/display/shift/function/set address, đèn nền bit 3). Từ E4: sau clear / return home chip **bận 1,52 ms**, mọi lần ghi trong lúc đó bị bỏ qua như HD44780 thật (lệnh thường 37 µs không mô phỏng) | Cùng bus với OLED |
| DHT11 / DHT22 | Mức chân: sau xung kéo thấp ≥ 1 ms (DHT22) / ≥ 18 ms (DHT11) của MCU, chân phát đúng dạng sóng 80/80 µs + 40 bit (26–28 µs = 0, 70 µs = 1) theo đồng hồ µs của firmware | `boards.json` |
| Servo SG90 (tối đa 2) | Đo độ rộng xung PWM (µs) trên chân, mọi cách tạo PWM (HAL TIM, LEDC, `Servo`/`ESP32Servo`, thanh ghi ở Renode) | `boards.json` |
| HC-SR04 | Mức chân: xung TRIG ≥ 10 µs → ECHO lên mức cao trong `mm × 5,83` µs (= 2·d/343 m/s); `mm = 0` = không có vật (ECHO cao 38 ms) | `boards.json` |
| LED RGB | 3 kênh, mỗi kênh là PWM hoặc mức số; `common_anode` đảo mức | `boards.json` |

- Mô hình "mức chân" chạy theo đồng hồ µs của firmware: đúng ở chế độ thời gian thực, và ở đồng hồ ảo khi chờ bằng hàm API (`delayMicroseconds`, `pulseIn`, `HAL_Delay`, `__HAL_TIM_GET_COUNTER`…). Vòng lặp đếm lệnh thuần thì không đo được thời gian ở đồng hồ ảo (11.3). Riêng thư viện `DHT` và hàm `pulseIn` có đường tắt ở mức API nên luôn chấm được.

**Firmware → bridge** (bridge chuyển nguyên vẹn lên `/ws`; chỉ gửi khi đổi):

| Sự kiện | Ý nghĩa |
| :--- | :--- |
| `{"type":"lcd","rows":["<32 hex>","<32 hex>"],"cgram":"<128 hex>","bl":1,"on":1,"cursor":[r,c,m],"ts":…}` | 16 mã ký tự đang hiện trên mỗi dòng (đã tính dịch màn hình); `cgram` 8 ký tự tự định nghĩa × 8 byte (5 bit thấp); `bl` đèn nền; `on` bật hiển thị; `m` = 0 tắt con trỏ, 1 gạch dưới, 2 nhấp nháy, 3 cả hai. Tối đa ~40 Hz |
| `{"type":"servo","id":i,"us":1500,"ts":…}` | Độ rộng xung (µs), `0` = không có xung. Gửi khi đổi ≥ 2 µs |
| `{"type":"rgb","r":0,"g":128,"b":255,"ts":…}` | Độ sáng 0–255 mỗi kênh (đã xử lý `common_anode`) |

- Font LCD: UI vẽ được `0x20`–`0x7E` (ASCII), `0xDF` (`°`), `0x00`–`0x07` (CGRAM); mã khác vẽ ô đặc. Góc servo = `(us − 500) / 2000 × 180°`, kẹp 0–180°.

**Bridge → firmware** (kiểm kiểu/phạm vi, lưu cache và replay như `temp`, 11.2):
- `{"type":"dht","temp":25500,"hum":60000}`: m°C trong `−40000..80000`, m%RH trong `0..100000`. Mặc định 25 °C, 60 %.
- `{"type":"distance","mm":1234}`: `0` hoặc `20..4000`. Mặc định 1000.

**Chấm bài** (bổ sung 10.3, 11.6):
- Bước: `{"dht": {"temp": 30.5, "hum": 65}}` (°C, %), `{"distance": 150}` (mm). `initial` nhận thêm `"dht"`, `"distance"`.
- Điều kiện (dùng được trong `hold`):
  - `{"lcd": 0, "is": "Temp: 30.5"}`: dòng 0/1 sau khi bỏ khoảng trắng cuối. `0xDF` đọc là `°`; CGRAM `0`–`7` đọc là `\u0000`–`\u0007`; mã khác ≥ `0x80` đọc là `?`. LCD tắt hiển thị (`on: 0`) hoặc chưa có sự kiện `lcd` → dòng là `""`.
  - `{"lcd": 0, "re": "regex"}`: dùng `search`.
  - `{"servo": i, "min": 85, "max": 95}`: góc (độ) theo công thức trên.
  - `{"rgb": [255, 0, 0], "tol": 10}`: từng kênh lệch không quá `tol` (mặc định 10).
- Lab mới: `lab06_lcd_dht` (Claude).
- `lab.json` có thể có `"requires": ["lcd", "dht"]`: chấm bằng `engine: emulator` khi `features` của board thiếu một mục trong đó → bridge trả `{"ok": false, "error": "Chấm bài <lab> trên <emulator> chưa hỗ trợ <mục thiếu>, hãy dùng chế độ mô phỏng nhanh"}`. UI khóa nút Chấm bài tương tự (tooltip nêu mục thiếu).

### 13.7 Thư viện Arduino (E1.3)
| `#include` | Thư viện | Mô phỏng nhanh | Firmware thật (QEMU) |
| :--- | :--- | :--- | :--- |
| `Adafruit_SSD1306.h`, `Adafruit_GFX.h` | Adafruit SSD1306 + GFX (+ BusIO) | bản thật, qua `Wire` của shim | bản thật |
| `LiquidCrystal_I2C.h` | LiquidCrystal_I2C | bản thật | bản thật |
| `TM1637Display.h` | TM1637Display | bản thật | bản thật |
| `DHT.h` | DHT sensor library (Adafruit) | bản tương thích API (đọc thẳng giá trị UI, chấm bài được) | bản thật (mức chân, 13.6) |
| `ESP32Servo.h`, `Servo.h` | ESP32Servo | bản thật trên `ledc*` của shim | bản thật |

- Mã nguồn thư viện thật nằm ở `C:\vhal-tools\arduino-libs` (biến môi trường `VHAL_ARDUINO_LIBS` đổi được; mỗi thư viện một thư mục có `library.properties`, mã ở `src/` hoặc ở gốc; bỏ `examples/`, `extras/`, `test/`...). Runtime lập chỉ mục theo tên header ở gốc thư mục mã, rồi lần các dòng `#include <…>` của dự án **và của chính thư viện** (để kéo phụ thuộc, VD SSD1306 → GFX → BusIO).
- Thư viện tìm được → `plan.libraries` (tên), thư mục mã thêm vào `plan.include_dirs` (đường dẫn **tuyệt đối**), mỗi `.c/.cpp` thành một unit `{"path": <tuyệt đối>, "user": false, "library": "<tên>", "force_include": []}`. Bridge biên dịch unit có `library` với `-w` (cảnh báo của thư viện không phải lỗi của học viên) và có thể cache object của chúng theo đường dẫn + mtime.
- Header mà board đã tự cung cấp ở Mô phỏng nhanh (shim: `Arduino.h`, `Wire.h`, `DHT.h`...) **không** kéo thư viện thật khi `engine: native`. Thư viện người dùng tự đưa vào dự án (`libraries/`, `lib/`) được ưu tiên.
- `#include` một thư viện không có trong bảng và không có trong dự án → lỗi biên dịch bình thường, kèm gợi ý "chưa hỗ trợ thư viện X, hãy chép mã nguồn thư viện vào thư mục `lib/` của dự án".

### 13.8 Emulator (bổ sung 12.4)
- Đấu dây (`vhal.json`) áp dụng cho cả Renode và QEMU.
- Renode: thêm `lcd` (model C# PCF8574 + HD44780), `servo`, `rgb` (đọc thanh ghi TIM). I2C trên bus/địa chỉ khác mặc định dùng platform sinh riêng (khởi động lạnh, không qua pool).
- Renode, `dht` + `hcsr04` (giai đoạn E2): mô hình mức chân trong `vhal_renode.py`, cùng số liệu với `src/vhal_devices.c`. Mức chân DHT/ECHO được tính **tại đúng thời điểm ảo của lần đọc IDR** (hook sau khi đọc thanh ghi GPIO); MCU kéo/nhả dây và TRIG được bắt qua hook đổi trạng thái chân, và kiểm lại mỗi lần đọc (đổi MODER không phát hook). Đo được: chính xác tới µs, tất định (hai lần chạy giống hệt từng sự kiện), nên chấm bài được.
- HC-SR04 (mọi engine): nhận xung TRIG từ **8 µs** (datasheet 10 µs), vì `delay_us(10)` đếm bằng timer 1 MHz có thể ngắn hơn một nhịp.
- STM32F411 không có USART3, UART4/5, ADC2/3, TIM6/7/8/12/13/14. Shim Mô phỏng nhanh cũng không định nghĩa chúng cho `nucleo_f411re` (lỗi biên dịch như firmware thật). Code µs dùng chung hai Nucleo nên dùng TIM2.
- Renode, ADC + DMA: model DMA của Renode chép một lần rồi dừng, nên runner tự ghi giá trị các kênh vào mảng đích mỗi lần lấy sự kiện. Giá trị đúng, nhưng callback DMA của ADC (`HAL_ADC_ConvCpltCallback`) **không** được gọi trên Renode.
- Mô phỏng nhanh, thời gian thực: trong lúc DHT trả lời / ECHO đang đo, đồng hồ firmware co giãn (mỗi lần đọc giờ tiến tối đa 4 µs) để việc Windows tạm dừng luồng không làm hỏng phép đo µs. Hết giao dịch thì về lại giờ thật.
- QEMU: agent nhận thêm I2C (wrap ở cả ba tầng: `i2c*` của Arduino/`Wire`, driver IDF cũ kể cả cmd link, driver IDF mới `i2c_master_*`), TM1637, DHT, HC-SR04 (mức chân, wrap `gpio_*`). Mô hình thiết bị viết **một lần bằng C** (`src/vhal_devices.c`), dùng chung cho native và agent ESP32. `features` của QEMU có thêm `i2c`, `oled`, `temp`, `lcd`, `seg7`, `servo`, `rgb`, `dht`, `hcsr04` (và `virtual_clock` từ E3, 14.2).
- QEMU, thời gian của DHT / HC-SR04: QEMU chạy giờ thật nhưng hay khựng (dịch mã lần đầu, Windows giành CPU) hàng trăm µs đến vài ms. Trong một **giao dịch** (DHT đang trả lời; HC-SR04 từ lúc nhận TRIG tới hết ECHO; cộng 200 µs đệm), agent dùng **giờ ảo**: mỗi lần chương trình quan sát thời gian (đọc chân có mô hình, `esp_timer_get_time`/`micros`/`delayMicroseconds`) tiến đúng 3 µs. Nhờ vậy cả thư viện đếm vòng (Adafruit DHT) lẫn code tự đo bằng `esp_timer` (IDF) đều cho kết quả tất định. `pulseIn` (đo bằng CCOUNT) được wrap để trả đúng độ rộng ECHO của mô hình. Hết giao dịch, `esp_timer` chạy ×2 (hoặc ×½) để khớp lại giờ thật: không nhảy, không lùi, không lệch lâu dài (alarm của `esp_timer` cũng dùng hàm này). Giới hạn: code tự đo bằng CCOUNT (`esp_cpu_get_cycle_count`) hay chờ bằng `esp_rom_delay_us` **trong** giao dịch không thấy giờ ảo; độ rộng servo đọc từ LEDC lệch ≈1 % so với số µs thư viện yêu cầu.
- `features` mới chung: `lcd`, `dht`, `servo`, `hcsr04`, `rgb`. UI làm mờ theo `features` như 12.7.

### 13.9 Bridge
- `POST /api/run`, `POST /api/grade`: nhận `"files": [...]` (13.2) thay cho `code`; có cả hai → lỗi. Kiểm `path`/giới hạn ở 13.2 trước khi ghi đĩa.
- **Mới** `POST /api/project/analyze` `{"files": [...], "board": "…" (tùy chọn)}` → `{"ok": true, "analysis": analyze(...), "plan": {"board", "units", "ignored", "warnings", "wiring", "libraries"}}`. `board` lấy theo thứ tự: tham số, `analysis.board`, board đang chọn ở UI. Lỗi → `{"ok": false, "error": "...", "analysis": ...}`.
- Build native theo `plan`: ghi file dự án + `generated` vào thư mục tạm ASCII, biên dịch `units` (kèm `force_include` của từng unit) cùng nguồn runtime của board; `-I` dự án đứng trước `-I` board; cache object runtime như cũ.
- Đặt `plan.env` cho firmware ở **cả** Run lẫn chấm bài.
- Input mới `dht`, `distance`: kiểm, cache, replay (13.6). Bước/điều kiện chấm mới (13.6).
- `GET /api/examples`: thêm mục dự án `{"name": "05_cubemx_lcd_dht/", "board": "...", "files": [...]}` (đã áp danh sách bỏ qua).
- `GET /api/boards`: thêm `wiring` và `pins` của mỗi board.

### 13.10 UI
- **Dự án:** cây file bên cạnh editor; mở nhiều file bằng tab; thêm, đổi tên, xóa file; đánh dấu file chính.
  - **Mở dự án**: chọn thư mục, kéo-thả thư mục, hoặc file `.zip`. Áp danh sách bỏ qua 13.2 ngay ở trình duyệt, nên `Drivers/` của CubeMX (hàng nghìn file) không bị tải lên.
  - Sau khi mở, gọi `analyze`: board đoán được khác board đang chọn thì hỏi trước khi đổi; hiện kiểu dự án, số file bị bỏ qua (xem được danh sách và lý do) và lỗi nếu có.
  - Run/chấm bài gửi `files`. Dự án được nhớ qua lần tải lại (IndexedDB, bọc lỗi); xuất ra `.zip` được.
- **Đấu dây:** bảng linh kiện ↔ chân, mỗi ô là danh sách chọn lấy từ `pins` (lọc theo `caps`); bật/tắt từng linh kiện. Sửa bảng = sửa `vhal.json` trong dự án (tạo file nếu chưa có), và ngược lại. Lỗi đấu dây hiện ngay (gọi `analyze`).
- **Board ảo động:** chỉ hiện linh kiện có trong `wiring`; nhãn chân lấy từ `wiring`.
- **Linh kiện mới:** LCD 16×2 (màu xanh, đèn nền, CGRAM, con trỏ), DHT (2 thanh trượt: nhiệt độ, độ ẩm), servo (cánh tay quay theo góc), HC-SR04 (thanh trượt khoảng cách, nút "không có vật"), LED RGB (màu trộn).
- Ví dụ dự án (`files`) nạp thành dự án, ví dụ một file như trước.

## 14. Giai đoạn E3 — Chấm bài ESP32 trên QEMU + tiến độ chấm (lộ trình: `coordination/ROADMAP.md`)

### 14.1 Tổng quan
- Mục tiêu: 6 lab chấm được ở Firmware thật trên `esp32_arduino` và `esp32_idf` (QEMU), khớp native từng test, tất định. Đồng thời chấm bài có **tiến độ** và **hủy được** ở mọi engine, vì chấm trên emulator mất từ vài chục giây tới vài phút.
- Thứ tự (người dùng chốt 2026-11-21): Codex và Gemini làm trước (14.3, 14.4, test tự bật); Claude làm runtime (14.2) sau.

### 14.2 Runtime QEMU (Claude)
- Với `VHAL_CLOCK=virtual`, runner QEMU nói đúng giao thức 10.2: `ready` có `"clock":"virtual"` và `"emulator":"qemu"`, nhận `run`, trả `time`, `ts` là ms ảo. `features` QEMU có thêm `virtual_clock`, và luật chấm hiện có (12.6, 13.9) tự cho chấm.
- Bridge **không** cần biết QEMU giữ đồng hồ ảo bằng cách nào. Không có pool (mỗi test một QEMU mới). Watchdog 60 s (12.6) giữ nguyên.
- Cách làm (`qemu_runner.py` + agent):
  - QEMU chạy `-icount shift=3,sleep=off`: thời gian = số lệnh (~125 triệu lệnh/s ảo, gần chip 240 MHz), CPU rảnh thì nhảy tới timer kế tiếp. Tất định, và thường nhanh hơn thời gian thực.
  - Thời điểm 0 = đầu `setup()` (Arduino; code IDF chạy từ `setup()` sinh tự động), như native: khởi động core trước đó không tính.
  - Agent dừng **cả** máy ảo (breakpoint gdbstub) ở thời điểm 0, ở mốc `until`, và khi hàng đợi sự kiện gần đầy. Lúc dừng, runner đọc hết sự kiện (thời điểm µs), UART, màn hình rồi mới gửi `time`; input ghi lúc dừng có hiệu lực đúng tại thời điểm đó (ngắt GPIO gọi ngay khi chạy tiếp; `uart_rx` chờ vào RX FIFO, tối đa 128 byte một lần).
  - Mỗi lần dừng tốn ~10 ms thật (gdbstub xóa bộ đệm mã dịch). Bước `run` mà runner chứng minh được là yên lặng (không task FreeRTOS nào sẵn sàng hay sắp thức, không esp_timer nào nổ, UART không đang truyền, không có input mới) được trả lời ngay, không chạy máy ảo; có input thì máy ảo được đưa tới đúng thời điểm trước khi ghi.
- Thời gian đo được: khởi động mỗi test ~7 s; build ESP32 ~15 s một lần mỗi lượt chấm; một lab 1–2 phút (2 test song song).
- Giới hạn:
  - Chữ UART được tính vào bước mà byte ra khỏi chân (truyền theo baud, chậm hơn lúc gọi `print` ~2 ms / 20 ký tự). Ngắt GPIO vẫn chạy trong task (như 12.5), không phải ISR thật.
  - **Tất định ở mức kết quả, chưa tuyệt đối như Renode:** QEMU chạy 2 core lần lượt; khi cả hai cùng bận, thứ tự đan xen phụ thuộc giờ thật, nên thời điểm sự kiện có thể lệch ~1 ms giữa các lần chạy (đo: 6 lab × 2 board × 2 lần, điểm và từng test giống hệt, 9/12 trùng tới từng ms, còn lại lệch ≤ 1 ms). Kịch bản chấm nên có dung sai ≥ 5 ms (các lab hiện có đều vậy). Agent giảm lệch bằng cách chỉ dừng khi core kia đang rảnh (hoãn tối đa 6 ms; runner giữ lại sự kiện sau mốc đã báo).
  - Thư viện đếm vòng (Adafruit DHT) và HC-SR04 dùng giờ ảo giao dịch như khi chạy thời gian thực (13.8), vì core đang đọc chân có thể bị QEMU dừng cả quãng.

- **Watchdog ngắt (IWDT) theo chế độ (bổ sung 2026-11-26):**
  - **Thời gian thực** (Run tương tác): agent **tắt** IWDT (TIMG1) ngay sau `VT_BOOT`. QEMU không icount nên giờ ảo theo giờ thật; máy chủ quá tải (VD Chrome vẽ 3D bằng CPU) bỏ đói CPU ảo > 300 ms giữa một ISR là IWDT nổ "Interrupt wdt timeout" và chip khởi động lại, dù code không sai. Đánh đổi: ở Run tương tác, ISR treo thật không còn làm chip khởi động lại; nó chỉ treo.
  - **Đồng hồ ảo** (chấm bài, `-icount`): **giữ** IWDT như chip thật; giờ ảo đếm theo lệnh nên máy chủ chậm không làm nó trôi.
  - Giới hạn còn lại khi máy chủ quá tải ở thời gian thực: CPU ảo chạy chậm, phím nhấn ngắn (~100 ms) có thể bị lỡ. Chấm bài không bị ảnh hưởng.

### 14.3 Bridge: tiến độ và hủy chấm bài (mọi engine)
- `POST /api/grade` nhận thêm `"grade_id"` (tùy chọn): chuỗi 1–64 ký tự `[A-Za-z0-9_-]`; sai định dạng → `{"ok": false, "error": "..."}`. Trùng với một lượt chấm **đang chạy** → `{"ok": false, "error": "grade_id đang được dùng"}`. Không có `grade_id` → như cũ, không phát tiến độ.
- Trong lúc chấm, bridge broadcast trên `/ws` tới mọi client (UI tự lọc theo `grade_id` của mình):
  - `{"type":"grade_progress","grade_id":ID,"phase":"queued"}`: chỉ khi phải chờ chỗ trống (tối đa 2 lượt chấm cùng lúc).
  - `{"type":"grade_progress","grade_id":ID,"phase":"build"}`: bắt đầu biên dịch.
  - `{"type":"grade_progress","grade_id":ID,"phase":"tests","done":0,"total":N}`: biên dịch xong, bắt đầu chạy test.
  - Sau **mỗi** test xong (theo thứ tự xong, không phải thứ tự kịch bản): `{"type":"grade_progress","grade_id":ID,"phase":"tests","done":k,"total":N,"index":i,"test":"<tên>","passed":true|false}`. `index` là vị trí test trong kịch bản (từ 0).
  - Lỗi biên dịch: không có sự kiện `tests`; phản hồi cuối như cũ. Phản hồi cuối của `POST /api/grade` không đổi.
  - Đây là thứ **duy nhất** của lượt chấm được gửi ra `/ws`; sự kiện firmware khi chấm vẫn không ra `/ws` (10.1).
- **Mới** `POST /api/grade/cancel` `{"grade_id": ID}` → `{"ok": true}`, kể cả khi ID không tồn tại hoặc đã xong (gọi lại nhiều lần vô hại).
  - Đang chờ chỗ / đang biên dịch: không chạy test nào nữa (biên dịch dở có thể chạy nốt nhưng kết quả bị bỏ).
  - Đang chạy test: dừng **cả cây process** của mọi test đang chạy (firmware native, runner, Renode/QEMU), không bắt đầu test mới, trả chỗ chấm, dọn thư mục build.
  - `POST /api/grade` của lượt đó trả `{"ok": false, "cancelled": true, "error": "Đã hủy chấm bài"}`.
  - Firmware tương tác trên UI không bị ảnh hưởng.

### 14.4 UI: tiến độ và hủy chấm bài
- Mỗi lượt chấm sinh một `grade_id` mới (VD `crypto.randomUUID()`), gửi kèm `POST /api/grade`.
- Trong lúc chấm: hiện giai đoạn ("Đang chờ…", "Đang biên dịch…", "Đang chạy test k/N"), thanh tiến độ, và danh sách test của lab điền dần đạt/không đạt theo `index` khi sự kiện tới. Kết quả cuối vẫn lấy từ phản hồi `POST /api/grade` (sự kiện chỉ để hiển thị sớm).
- Nút **Hủy** cạnh nút Chấm bài trong lúc chấm, gọi `/api/grade/cancel`. Phản hồi `cancelled: true` hiện "Đã hủy chấm bài" kiểu trung tính, **không** hiện như bài bị 0 điểm.
- Mất kết nối `/ws` khi đang chấm: vẫn chờ phản hồi cuối bình thường, chỉ không có tiến độ. Demo Mode (`?mock=1`) không gọi các API này.

## 15. Giai đoạn E4 — NUCLEO-L476RG, cân HX711, đồng hồ DS3231 (lộ trình: `coordination/ROADMAP.md`)

### 15.1 Tổng quan
- Mục tiêu (người dùng yêu cầu 2026-11-21): mở được dự án STM32CubeIDE cho **STM32L476RG** (ví dụ `Final.zip`: máy cho thú cưng ăn — 2 cân HX711, DS3231, LCD 1602 I2C, servo, bơm, nút trừ bì, UART1) và chạy, chấm ở **Mô phỏng nhanh**.
- **E4.1** (giai đoạn này): board `nucleo_l476rg` ở Mô phỏng nhanh; linh kiện mới HX711, DS3231; chọn UART cho Serial Monitor; `lab07_pet_feeder`.
- **E4.2** (người dùng đồng ý tải HAL ST 2026-11-21): Firmware thật cho L476 trên Renode, cùng HX711 + DS3231 + `serial` trên Renode cho mọi board STM32 (15.9). `api.engines()` có `nucleo_l476rg` (`available` khi đã có HAL/CMSIS L4).

### 15.2 Board `nucleo_l476rg` (Claude)
- `boards.json`: `family: "stm32l4"`, tên `NUCLEO-L476RG`, sơ đồ chân Arduino/Morpho như hai Nucleo F4 (LD2 = PA5, B1 = PC13 kích mức thấp, USART2 = PA2/PA3 nối ST-LINK). `wiring` mặc định giống `nucleo_f446re`; `pins` sinh bằng `gen_pins.py`.
- Shim `stm32l4xx_hal.h` (+ `stm32l4xx.h`, `stm32l4xx_nucleo.h` tối thiểu): GPIO, EXTI, TIM (Base/PWM/IC/OC, IT), UART/USART (1–3, UART4–5, IT/DMA), I2C (khởi tạo bằng `Init.Timing`, `I2CEx_Config*Filter`), ADC (L4: `HAL_ADCEx_Calibration_Start`, `SingleDiff`), SPI, RCC/PWR của L4 (MSI/PLL, `HAL_PWREx_ControlVoltageScaling`). `SystemCoreClock` đọc từ cấu hình RCC như F4 (80 MHz cho `Final`). Ngoại vi không có trên L476 → lỗi biên dịch như HAL thật.
- Nhận diện (13.4): `.ioc` `Mcu.Name=STM32L476…`; `platformio.ini` `board = nucleo_l476rg`; code `#include "stm32l4xx_hal.h"`. Runtime bỏ qua `system_stm32l4xx.c` như với F4. `.ioc` chỉ dùng để nhận board: `Final.ioc` lệch với code (`.ioc` ghi USART2/PA5, code dùng USART1/PA1) — **code là chuẩn**.

### 15.3 Serial Monitor nối UART nào (mọi board STM32)
- `vhal.json → wiring.serial`: `"USART1" | "USART2" | "USART3" | "UART4" | "UART5"`, thêm `"USART6"` (F4) / `"LPUART1"` (L4). Env firmware: `ser=N` chỉ có khi khác USART2 (1..5, 6 = USART6/LPUART1).
- Bỏ trống: nếu code khởi tạo **đúng một** UART (`huartN.Instance = USARTn`/`UARTn`) thì dùng UART đó, không thì `USART2`. `plan.wiring.serial` luôn có giá trị đã phân giải; `plan.warnings` ghi rõ khi tự chọn (VD "Serial Monitor nối USART1 (code chỉ dùng USART1)").
- UART khác `serial`: truyền/nhận vẫn trả `HAL_OK` nhưng không đi đâu (như chân không nối).

### 15.4 Cân HX711 (`hx711`, mọi board)
- Đấu dây: `"hx711": [{"sck": "PC0", "dt": "PC1", "scale": 420, "offset": 0, "rate": 10}, …]`, tối đa 2 kênh. `scale` = số đếm / gam (mặc định 420), `offset` = số đếm khi trống, `rate` 10 hoặc 80 mẫu/s. Mặc định board: không gắn.
- Mô hình mức chân (`vhal_devices.c`): giá trị = `offset + round(gam × scale)`, kẹp 24 bit có dấu. DT xuống thấp khi có mẫu mới (theo `rate`); 24 xung SCK đẩy ra MSB trước (DT đổi sau cạnh lên); xung 25/26/27 chọn kênh/hệ số cho lần sau (chấp nhận, bỏ qua); SCK cao > 60 µs = ngủ (DT lên ngay; lần đọc sau bắt đầu lại, chờ đủ một chu kỳ).
  - Ngưỡng ngủ: **60 µs** ở đồng hồ ảo (chấm bài, đúng datasheet); **50 ms** ở thời gian thực, vì hệ điều hành có thể tạm dừng luồng firmware vài ms giữa hai lần lái SCK. Nếu dùng 60 µs ở thời gian thực, lần đọc bị cắt giữa chừng và ra số rác (VD `F:19972`). Bài kiểm tra "ngủ" của HX711 chỉ tin được ở đồng hồ ảo.
  - Đồng hồ ảo: mỗi lần đọc DT khi chưa có mẫu tốn tối đa 100 µs ảo (vòng `while (DT)` không tốn hàng triệu bước).
- Giao thức: browser → bridge → firmware `{"type":"weight","ch":0,"mg":125500}` (mg, số nguyên −5 000 000 … 50 000 000). Bridge kiểm, cache theo kênh, replay như `adc` (8.3). Firmware không phát sự kiện cân.
- Kịch bản (10.3): bước `{"weight": {"ch": 0, "g": 120}}`; `initial` `{"weight": {"0": 0, "1": 50}}` (g, cho phép số thập phân; bridge đổi sang mg).

### 15.5 Đồng hồ DS3231 (`ds3231`, mọi board có I2C)
- Đấu dây: `"i2c": {…, "ds3231": 104}` (0x68). Mặc định board: không gắn.
- Mô hình thanh ghi 0x00–0x12: giờ/ngày BCD (bit 12/24 giờ), 2 báo thức (lưu, cờ A1F/A2F trong 0x0F khi khớp), control 0x0E, status 0x0F (OSF = 1 khi chưa được đặt giờ), aging 0x10, nhiệt độ 0x11–0x12 = giá trị LM75/`temp` (25 °C mặc định). Con trỏ thanh ghi tự tăng, quay vòng sau 0x12.
- Giờ chạy theo **đồng hồ của firmware** (đồng hồ ảo khi chấm → tất định). Mặc định khi khởi động: `2000-01-01T00:00:00`, OSF = 1 (như chip mới mất nguồn).
- Giao thức:
  - browser → bridge → firmware `{"type":"rtc","time":"2026-11-21T07:59:55"}` (giờ địa phương, đến giây): đặt giờ.
  - firmware → browser `{"type":"rtc","time":"…","ts":…}`: khi giờ đổi do firmware ghi thanh ghi 0x00–0x06, và ngay sau khi nhận `rtc` từ bridge. UI tự chạy tiếp đồng hồ theo `ts`.
  - Bridge cache `rtc` **kèm thời điểm nhận**; khi replay (firmware khởi động lại) gửi giờ đã cộng thêm thời gian trôi, như DS3231 có pin nuôi.
- Kịch bản: bước `{"rtc": "2026-01-01T07:59:55"}`; `initial` `{"rtc": "…"}`. Khi chấm, bridge gửi nguyên giá trị (không cộng thời gian trôi).

### 15.6 Bridge (Codex)
- Kiểm, cache, replay `weight`, `rtc` theo 15.4/15.5; bước/initial mới trong bộ chấm (tham chiếu: `check_labs.py`).
- `GET /api/boards`: board mới tự có (đọc `boards.json`), `emulator: null`.

### 15.6b Mô phỏng ở đâu
- HX711, DS3231, `serial`: có ở **Mô phỏng nhanh** của mọi board (mô hình chung `vhal_devices.c`), và từ E4.2 ở **Renode** cho mọi board STM32 (15.9; `features` Renode có `hx711`, `ds3231`, `serial`). QEMU (ESP32) chưa có: lab cần chúng không chấm được trên QEMU (luật `requires` sẵn có).

### 15.8 Đấu dây riêng của lab (`lab.json → wiring`)
- Tùy chọn, cùng dạng `vhal.json → wiring` (13.5). Lab cần linh kiện mà đấu dây mặc định của board không gắn (VD `lab07_pet_feeder`: HX711 + DS3231) thì ghi ở đây.
- Chấm / chạy code một file của lab: coi như dự án có thêm `vhal.json` = `{"wiring": lab.wiring}` (`project.files_from_code(board, code, wiring)`). Dự án đã có `vhal.json` thì dùng file của dự án.
- `GET /api/labs` trả thêm `wiring` (bridge đọc nguyên từ `lab.json`). UI chọn lab có `wiring` thì dùng đấu dây đó cho board ảo (hiện cân, DS3231) và gửi kèm khi Run / chấm.
- **Chọn lab khi đang mở một dự án khác** (bổ sung sau nghiệm thu F5, 2026-11-23). Lỗi tìm ra: dựng robot dò line (dự án có `vhal.json` riêng), bấm lab08, dán lời giải rồi chấm thì bị 0/10, vì bộ chấm dùng đấu dây của dự án cũ (không có LCD); thông báo lỗi chỉ là "LCD dòng 0 = ''".
  - Chọn một lab card nghĩa là **làm lab**: UI chuyển sang bối cảnh của lab, gồm code một file và `lab.wiring` (hoặc đấu dây mặc định của board nếu lab không có `wiring`); `vhal.json`/`scene.json` của dự án đang mở không được dùng khi chấm lab.
  - Dự án đang mở có thay đổi chưa lưu (code, đấu dây, cảnh) thì hỏi trước, như khi đổi board.
  - Người dùng tự mở dự án (zip/thư mục) sau khi chọn lab thì dự án đó thắng (luật cũ của 15.8 giữ nguyên). Khi đó khu lab ghi rõ "Đang chấm theo đấu dây của dự án, không phải của lab".

### 15.7 UI (Gemini)
- Linh kiện **HX711**: mỗi kênh một thanh trượt 0–5000 g + ô số (bước 0,1 g), nhãn chân SCK/DT; gửi `weight`. Chỉ hiện khi `wiring.hx711` có kênh.
- Linh kiện **DS3231**: hiện ngày giờ đang chạy (theo sự kiện `rtc` + `ts`), ô đặt giờ + nút "Lấy giờ máy"; gửi `rtc`. Chỉ hiện khi `wiring.i2c.ds3231`.
- Bảng đấu dây: thêm `hx711` (tối đa 2 kênh: SCK, DT, scale), `ds3231` (địa chỉ), `serial` (chọn UART). Serial Monitor ghi rõ đang nối UART nào.
- Board `NUCLEO-L476RG` trong danh sách (tự từ `/api/boards`). Từ E4.2 có công tắc Firmware thật như F4 (tự theo `api.engines()`, không cần sửa UI).

### 15.9 E4.2 — Firmware thật cho L476 + HX711/DS3231/`serial` trên Renode (Claude)
- **HAL/CMSIS STM32L4** của ST (GitHub `stm32l4xx-hal-driver`, `cmsis-device-l4`) ở `C:\vhal-tools\stm32\`, cạnh bản F4. `build_stm32.py` chọn theo dòng chip (`BOARDS[...]["fam"]`); target `c-runtime/targets/stm32l4/` (linker 1 MB/96 KB, `hal_conf` mẫu của ST, `vhal_target_stm32.c` bản L4: `printf`→USART2 kiểu ISR/TDR, IRQ L4, MSP mặc định; `stm32l4xx_nucleo.h` tối thiểu vì CubeIDE L4 hay include). Lần build đầu biên dịch HAL ~60 s rồi cache.
- **Platform** `c-runtime/emu/renode/nucleo_l476rg.repl` (Renode 1.17 không có STM32L4), theo bản đồ địa chỉ RM0351: GPIO A–H @0x48000000 + SYSCFG/EXTI (định tuyến theo EXTICR), USART1–3/UART4–5/LPUART1 + I2C1–3 kiểu mới (model F7), TIM1–8/15–17, ADC1 (model L5, thanh ghi trùng L4), DMA1/2.
  - RCC tự viết (PythonPeripheral): model `STM32L5_RCC` bỏ bit `MSIRANGE` nên HAL tính `SystemCoreClock` sai (2 MHz thay 80 MHz). Bản tự viết giữ mọi thanh ghi, cờ RDY = bit ON, SWS = SW.
  - ADC: model lượng tử hóa theo mV, nên đặt Vref ảo 4,095 V (1 mV = 1 LSB); runner gửi `val × 1000` µV, firmware đọc đúng 0..4095. Firmware không thấy khác biệt (chỉ đọc mã ADC).
  - Runner đọc cây clock L4 (MSI/HSI/HSE/PLL, HPRE/PPRE1/PPRE2) để đặt SysTick/timer; bảng AF→timer lấy từ `boards/gen_pins.py` (`L476_TIM`), kênh ADC từ `L476_ADC`.
- **HX711 trên Renode** (mọi board STM32): model C# `VhalHX711` (`vhal_i2c.cs`, gắn ở ô địa chỉ dành riêng 0x5FF00000 chỉ để có tên), cùng logic `vd_hx711_*`, ngưỡng ngủ **60 µs** (Renode luôn là thời gian ảo).
  - Thời gian ảo của máy chỉ nhảy theo quantum 100 µs: xung SCK vắt qua ranh giới quantum trông như cao > 60 µs → chip "ngủ" giữa lần đọc → số rác. SCK (hook Python, ~50 lần/lần đọc) dùng thời gian chính xác = mốc (thời gian, số lệnh) lúc máy dừng + số lệnh đã chạy / MIPS, kẹp trong [thời gian đồng bộ, +1 quantum].
  - DT trả qua hook đọc IDR bằng **delegate C#** (không qua IronPython): firmware hay chờ DT bằng vòng `while (ReadPin)` chặt, hook Python mỗi lần đọc làm Renode chậm ~15 lần. Đường đọc dùng thời gian đồng bộ (≤ thời gian thật) nên không bao giờ báo ngủ sai.
- **DS3231 trên Renode**: model C# `VhalDS3231` (port 1-1 `vd_ds3231_*`), giờ theo thời gian ảo của máy. Input `rtc` → `SetTime` + runner phát `rtc`; firmware ghi 0x00–0x06 → sự kiện `rtc`. `temp` đặt luôn nhiệt độ 0x11/0x12.
- **LCD trên Renode**: model C# thêm thời gian bận 1,52 ms sau clear/home như native (15.4 ghi chú LCD), để mẫu `lcd_init` thừa nửa byte (VD `Final`) hiện giống native.
- **`serial` trên Renode**: Serial Monitor nối UART theo `wiring.serial` (mọi board STM32); pool vẫn móc sẵn USART2.
- Pool Renode giữ sẵn cả `nucleo_l476rg`. Platform riêng (khởi động lạnh) khi có DS3231 hoặc I2C khác mặc định, như trước.
- Kiểm: `check_emu.py --only l4` (blink, ADC/PWM/EXTI, máy cho ăn HX711+DS3231+LCD+servo+bơm+USART1, tất định); `python -m bridge.grade … --board nucleo_l476rg|nucleo_f446re --engine emulator --lab lab07_pet_feeder`.

## 16. Giai đoạn F1 — Trình dựng dự án: linh kiện theo instance, `scene.json`, danh mục linh kiện (lộ trình: `coordination/ROADMAP.md`; đề xuất gốc: `web-ui/PROPOSAL_3D_SANDBOX.md`)

### 16.1 Tổng quan
- Mục tiêu (người dùng chốt hướng 2026-11-22): công cụ dựng dự án tự do. Người dùng chọn board, thêm/bớt/nhân bản/đổi tên linh kiện, nối chân, sắp xếp, lưu/mở, rồi Run. Đích cuối là giao diện 3D. Đề xuất gốc ở `web-ui/PROPOSAL_3D_SANDBOX.md`.
- Chia giai đoạn:
  - **F1** (mục này): mô hình dữ liệu, API runtime và trình dựng trên giao diện 2D. Phần 2D này cũng là chế độ dự phòng khi không có WebGL.
  - **F2**: renderer 3D đọc cùng dữ liệu (16.9). Hợp đồng viết khi F1 đóng.
  - Liên kết cơ–điện (Mức 2) và ESP32-CAM: chưa cam kết.
- Nguyên tắc:
  1. **`vhal.json` là nguồn sự thật duy nhất về điện.** `scene.json` chỉ giữ danh tính linh kiện (ID, tên), bố cục và cách vẽ dây. Firmware, bộ chấm và bridge (ngoài việc kiểm) không đọc `scene.json`.
  2. **Mọi luật đấu dây nằm ở runtime** (như 13.1): danh mục linh kiện, giới hạn số lượng, kiểm chân, danh sách dây. UI không hard-code từng loại linh kiện hay con số giới hạn.
  3. Mỗi phiên chỉ có một MCU. Số linh kiện chạy được bằng số slot của runtime (`max`, 16.2). Editor không cho vượt.
  4. Board `generic` (linh kiện cố định, không đấu dây) không có scene ở F1.

### 16.2 Danh mục linh kiện: `project.parts()` → `GET /api/parts`
```json
{"version": 1, "parts": [
  {"type": "hx711", "name": "Cân HX711", "key": "hx711", "shape": "list", "max": 2, "feature": "hx711",
   "pins":  [{"role": "sck", "label": "SCK", "field": "sck", "need": "out"},
             {"role": "dt",  "label": "DT",  "field": "dt",  "need": "in"},
             {"role": "vcc", "label": "VCC", "power": true},
             {"role": "gnd", "label": "GND", "power": true}],
   "props": [{"field": "scale",  "label": "Hệ số (đếm/g)", "type": "number", "default": 420},
             {"field": "offset", "label": "Offset", "type": "int", "default": 0, "min": -8388608, "max": 8388607},
             {"field": "rate",   "label": "Tốc độ (mẫu/s)", "type": "enum", "values": [10, 80], "default": 10}]}
]}
```
- Danh mục gồm mọi khóa `WIRING_KEYS` trừ `serial`, cùng 4 thiết bị I2C `oled`, `lm75`, `lcd1602`, `ds3231`. `serial` là thuộc tính của board, giữ ô chọn như 15.7.
- `shape` quy định cách linh kiện nằm trong `vhal.json`:
  - `list`: `wiring[key]` là mảng, slot là `key.i` (`hx711.0`).
    - `leds`, `adc`, `servo`: phần tử là một chân, nên `field` là `"."`.
    - `hx711`: phần tử là object.
    - `buttons`: phần tử là object `{pin, active_low}`. Runtime vẫn nhận dạng chuỗi ngắn.
  - `single`: `wiring[key]` là một chân (`buzzer`, `field: "."`) hoặc một object (`seg7`, `dht`, `hcsr04`, `rgb`). Slot là `key`.
  - `i2c`: thiết bị trên bus chung `wiring.i2c`, giá trị là địa chỉ. Slot là `i2c.<type>`, và địa chỉ là một mục `props`.
    - Chân `sda`/`scl` có `"bus": true`.
    - STM32: runtime suy ra `i2c.bus` từ cặp chân theo `boards.json → i2c_buses`. Cặp chân không khớp bus nào là lỗi.
    - ESP32: ghi thẳng vào `i2c.sda` / `i2c.scl`.
    - Mọi thiết bị I2C dùng chung một cặp chân. Đổi chân của một thiết bị là đổi cho tất cả, và UI phải báo điều đó.
- `need` nhận `out`, `in`, `adc` hoặc `pwm`, theo đúng luật kiểm 13.5 (sai `pwm` chỉ là cảnh báo). `in` là chân nào cũng được, kể cả `input_only`.
- 14 loại (danh mục `version` 1), `type` → `key`:
  - `led` → `leds`, `button` → `buttons`, `pot` (biến trở) → `adc`, `servo` → `servo`, `hx711` → `hx711`;
  - `buzzer`, `seg7`, `dht`, `hcsr04`, `rgb` (mỗi loại `key` trùng `type`);
  - `oled`, `lm75`, `lcd1602`, `ds3231`, cả bốn đều → `i2c`.
- Thuộc tính địa chỉ I2C có `field: "address"`, giá trị nằm ở `wiring.i2c.<type>`. UI dùng `need` để làm sáng chân hợp lệ theo `caps`; runtime vẫn kiểm lại.
- `power: true`: chân nguồn, chỉ để vẽ (16.5).
- `max`: số instance tối đa, bằng giới hạn runtime (`LIMITS`, HX711 = 2). Thiết bị `single`/`i2c` có `max: 1`.
- `feature`: tên tương ứng trong `api.engines()[board].features`. Mô phỏng nhanh hỗ trợ mọi part trên board khác `generic`. Nếu engine đang chọn thiếu `feature` của một part, UI báo trước khi Run nhưng không chặn việc dựng.
- `props`: thuộc tính sửa được, đi kèm mặc định và khoảng hợp lệ. Thêm mới: thuộc tính lấy `default`, chân để trống → instance ở trạng thái nối dở (16.4). Part chỉ có một chân tín hiệu (`field: "."` hoặc `pin`) dùng `role: "pin"`.
- Danh mục có `version`. Thêm part mới không được đổi các part cũ.

### 16.3 Kiểm đấu dây có cấu trúc: `project.check_wiring(board, wiring)` → `POST /api/wiring/check`
- Input: `{"board": "...", "wiring": {...}}`, cùng dạng `vhal.json → wiring`. Hàm chạy nhanh, không cần file dự án, dùng được khi kéo/thả. Mục tiêu dưới 20 ms.
- Output:
```json
{"ok": false, "wiring": {"...": "đã phân giải, như plan.wiring"},
 "issues": [{"level": "error", "slot": "hx711.0", "role": "sck", "pin": "PA5",
             "message": "Chân PA5 đang dùng cho cả LED 0 và HX711 0 SCK"},
            {"level": "error", "slot": "leds.0", "role": "pin", "pin": "PA5", "message": "…"}],
 "connections": [{"slot": "hx711.0", "role": "sck", "pin": "PC0"},
                 {"slot": "i2c.lcd1602", "role": "sda", "pin": "PB7"}]}
```
- `issues` gom **mọi** lỗi, không dừng ở lỗi đầu.
  - Chân trùng sinh một issue cho mỗi slot liên quan.
  - Lỗi không gắn được với một chân có `role`/`pin` là `null`. Lỗi toàn cục (VD khóa lạ) có `slot` là `null`.
  - Lỗi thuộc tính có thêm `"field"` (VD `"rate"`, `"scale"`, `"type"`, `"active_low"`; địa chỉ I2C là `"address"`).
  - Lỗi của `wiring.serial` có `slot: "serial"`.
  - Lỗi bus I2C (bus sai, chân bus bị trùng) gắn vào **mọi** thiết bị I2C đang gắn, `role` là `sda`/`scl`.
  - `level` là `"error"` hoặc `"warning"`.
  - Thứ tự và nội dung lỗi đầu tiên giống hệt bản E4, nên `plan`/`analyze.errors` không đổi.
- `connections` là **danh sách dây để vẽ**, kể cả linh kiện đến từ đấu dây mặc định của board (khóa thiếu = mặc định, 13.5). Thứ tự ổn định. UI không tự suy dây từ `vhal.json`.
- `ok` là đúng khi không có issue mức `error`.
- `analyze` (13.3) thêm `issues` và `connections` cùng dạng. `errors` (mảng chuỗi) giữ nguyên để tương thích. `plan` vẫn ném `ProjectError`, với thông điệp là lỗi đầu tiên.

### 16.4 `scene.json` (schema 1)
- File tùy chọn ở gốc dự án, tối đa 256 KB. Không biên dịch, không gửi cho firmware.
- Bộ lọc 13.2 ở **cả** UI (`project.js`) lẫn runtime đổi thành "file `.json` khác `vhal.json` và `scene.json`".
```json
{
  "schema_version": 1,
  "board": {"pos": [0, 0], "rot": 0},
  "instances": [
    {"id": "p7f3a", "type": "hx711",   "name": "Cân thức ăn", "slot": "hx711.0",     "pos": [120, 40], "rot": 0},
    {"id": "p91c2", "type": "lcd1602", "name": "LCD",         "slot": "i2c.lcd1602", "pos": [0, -80],  "rot": 0},
    {"id": "p0b44", "type": "servo",   "name": "Servo cửa",   "slot": null, "draft": {"pin": "PA0"}, "pos": [200, 0], "rot": 90}
  ],
  "wires": [{"inst": "p7f3a", "role": "sck", "color": "#d33", "via": [[60, 20]]},
            {"inst": "p7f3a", "role": "vcc", "to": "3V3"}],
  "view": {}
}
```
- Trường của mỗi instance:
  - `id`: duy nhất, khớp `[A-Za-z0-9_-]{1,32}`. Không đổi khi di chuyển, đổi tên hay đổi slot.
  - `name`: tối đa 40 ký tự.
  - `pos`: tọa độ mm trên mặt bàn, gồm 2 số. F2 có thể thêm số thứ 3 cho độ cao.
  - `rot`: góc xoay quanh trục đứng, đơn vị độ.
- `view`: góc nhìn và zoom. UI dùng tự do; runtime không kiểm nội dung.
- `slot`: vị trí linh kiện trong `vhal.json` (16.2).
  - `null` nghĩa là linh kiện đã đặt trên bàn nhưng chưa nối đủ chân. Khi đó linh kiện không có trong `vhal.json` và không chạy.
  - `draft` giữ các chân đã nối dở (`{role: pin}`), và chỉ được có khi `slot` là `null`.
  - Khi đủ các chân bắt buộc, UI ghi phần tử vào `vhal.json`, gán `slot` và xóa `draft`, tất cả trong **một** lệnh Undo.
- `wires` chỉ là **cách vẽ** (màu, điểm gấp `via`) của dây đã có trong `connections`.
  - Dây không có mục ở đây thì vẽ tự động.
  - Mục trỏ tới dây không còn tồn tại thì bị bỏ qua.
  - Mục có `to` là dây nguồn (16.5).
- Luật đồng bộ: UI thực hiện, runtime kiểm ở mục dưới.
  - Mỗi slot có linh kiện trong `connections` ứng với **đúng một** instance.
  - Slot chưa có instance thì UI tự tạo instance với ID mới và tự xếp chỗ. Các nguồn sinh ra slot như vậy: dự án cũ, lab có `lab.wiring`, `vhal.json` sửa tay, đấu dây mặc định của board.
  - Instance trỏ tới slot không còn thì về `slot: null`: vẫn giữ trên bàn và hiện nhãn "chưa nối".
  - Xóa một instance `list` ở giữa mảng thì các instance cùng khóa phía sau lùi chỉ số (`hx711.1` → `hx711.0`) trong cùng lệnh. STM32/ESP32 không bị ảnh hưởng vì firmware dùng chân, không dùng chỉ số. Chỉ số chỉ đổi kênh của sự kiện UI và cache bridge (16.6).
  - Đổi chân hay thuộc tính, dù qua bảng, qua mặt bàn hay sửa `vhal.json` bằng tay, **không đổi instance**.
- Kiểm tra: `analyze` trả thêm `scene: {"ok": bool, "warnings": [...], "instances": n}`. Kết quả này **không bao giờ** chặn build hay Run. Các trường hợp bị cảnh báo:
  - JSON hỏng;
  - `schema_version` lạ (lớn hơn 1 thì báo "dự án tạo bằng phiên bản mới hơn");
  - `id` trùng hoặc sai dạng;
  - `type` không có trong danh mục;
  - `slot` sai dạng hoặc không khớp `type`;
  - hai instance cùng một slot;
  - có `draft` trong khi `slot` khác `null`.
- Lệch với đấu dây hiện tại thì chỉ cảnh báo, `ok` vẫn là `true` vì UI tự đồng bộ theo luật ở trên. Hai trường hợp: instance trỏ tới slot không còn, và slot chưa có instance.
- `ok: false` chỉ dành cho scene hỏng cấu trúc (các trường hợp liệt kê ở trên). Board `generic` cũng chỉ nhận cảnh báo.
- Scene hỏng: UI báo lỗi và mở như dự án không có scene, nhưng **không ghi đè `scene.json`** cho tới khi người dùng đồng ý.

### 16.5 Dây nguồn
- Chân `power` (VCC, GND…) vẽ được. Dây nguồn lưu trong `wires` với `"to"` là `"3V3"`, `"5V"` hoặc `"GND"`.
- F1 **không** mô phỏng nguồn. Dây nguồn không được kiểm. Linh kiện thiếu dây nguồn vẫn chạy, và UI ghi rõ "dây nguồn chỉ để vẽ".

### 16.6 Bridge
- Thêm `GET /api/parts` và `POST /api/wiring/check`. Cả hai gọi runtime, bridge không tự kiểm.
- `/api/project/analyze` trả thêm `issues`, `connections`, `scene` (lấy nguyên từ `analyze`).
- `files` chứa `scene.json` vẫn qua kiểm đường dẫn/giới hạn như mọi file. Run và chấm bài không dùng file này.
- **Cache input theo đấu dây** (bổ sung 8.3, 15.4):
  - Mỗi lần Run, so `plan.wiring` với lần Run trước. Slot nào đổi chân hoặc biến mất thì xóa cache input của slot đó: `buttons[i]`, `adc[i]`, `weights[ch]`, `dht`, `distance`, `temp` (khi đổi `lm75`), `rtc` (khi đổi `ds3231`).
  - Đổi board thì xóa toàn bộ.
  - **Ngoại lệ (sửa 2026-11-22 sau nghiệm thu):** giá trị nhận được khi **không có firmware chạy**, tức sau lần Run trước đã dừng hoặc trước lần Run đầu, là giá trị người dùng đặt cho cấu hình sắp chạy. Những giá trị này **không bị xóa**, kể cả khi đổi board.
    - Chỉ xóa giá trị nhận được trong hoặc trước lần chạy trước.
    - Ví dụ: đổi board, kéo thanh trượt DHT lên 30.5 °C rồi Run → firmware phải đọc 30.5 °C. Đây là ca E2 của `ui_check`.
  - `input_state` phản ánh cache sau khi xóa.
  - Mục đích: cân mới không nhận lại giá trị của cân cũ chỉ vì dùng lại kênh 0.
- Chấm bài: không đổi.

### 16.7 UI
- `projectStore.js` giữ trạng thái `{files, vhal, scene}` ở một nguồn duy nhất.
  - Mọi thao tác dựng là một command có do/undo.
  - Undo/Redo dùng Ctrl+Z / Ctrl+Y, tách riêng khỏi lịch sử của editor code, giữ tối thiểu 100 bước.
  - Lưu IndexedDB như 13.10.
  - `board.js`, `wiring.js` và mặt bàn đều đọc từ store.
- **Thư viện linh kiện** đọc `/api/parts`:
  - thêm, nhân bản, xóa, đổi tên;
  - part đã đủ `max` thì làm mờ và ghi lý do;
  - part mà engine đang chọn thiếu `feature` thì đánh dấu.
- **Bảng đấu dây** dựng lại theo danh mục, không hard-code từng khóa.
  - Mỗi dòng là một instance, hiện tên và ID ngắn.
  - Ô chọn chân lọc theo `need`/`caps`.
  - Lỗi hiện ngay tại dòng/ô theo `issues`, gọi `/api/wiring/check` có debounce.
- **Mặt bàn 2D**:
  - Board ở giữa, các instance kéo thả quanh board, xoay theo bước 90°.
  - Dây vẽ theo `connections` cùng `wires`.
  - Đây là bản dự phòng cố định cho F2.
- Board ảo hiện có vẫn là bảng điều khiển (thanh trượt, LCD…). Mỗi widget ghi tên instance.
- **Lưu/mở**:
  - Zip có kèm `scene.json`.
  - Dự án không có scene, hoặc lab có `lab.wiring`, thì sinh scene từ `connections`.
  - Round-trip không được mất ID, vị trí hay dây.
- Sau khi Run với đấu dây đã đổi, UI gửi lại giá trị đang hiện của mọi cảm biến theo slot mới. Lúc này cache của bridge đã bị xóa (16.6). **Đổi board cũng tính là đổi đấu dây**: UI gửi lại giá trị đang hiện trên widget của board mới.

### 16.8 Tiêu chí đóng F1
1. **Dựng `Final` từ dự án trống** (`nucleo_l476rg`), chỉ dùng thư viện linh kiện, bảng đấu dây và mặt bàn, không sửa `vhal.json` bằng tay. Mạch gồm: 2 HX711, LCD, DS3231, servo, LED làm bơm, Serial USART1. Dán code `Final` rồi Run: hành vi như tiêu chí E4.1.
2. **Dựng từ đầu thêm ba tổ hợp khác** và Run được:
   - trạm nhiệt độ: `nucleo_f446re` + LM75 + LCD + buzzer;
   - barie: `esp32_arduino` + HC-SR04 + servo + nút;
   - `esp32_idf` + DHT + RGB + TM1637.
3. **Instance và cache:** thêm 2 HX711 rồi xóa cái đầu.
   - Cái còn lại giữ ID và tên, chuyển sang slot `hx711.0`.
   - Firmware nhận đúng giá trị thanh trượt của nó, không nhận giá trị cũ của cái đã xóa.
   - Undo trả về đúng 2 cân với chân, vị trí và dây như trước. Redo hoạt động.
4. **Giới hạn lấy từ runtime:** cân thứ 3 bị chặn, lý do lấy từ `max`. Thử đổi `LIMITS` ở runtime thì UI đổi theo mà không cần sửa UI.
5. **Lưu/mở:**
   - Xuất zip rồi mở lại: `vhal.json` và `scene.json` tương đương JSON.
   - Dự án và ví dụ E1–E4 (không có scene) mở và Run như cũ.
   - `scene.json` hỏng thì có thông báo và file không bị ghi đè.
6. **Báo engine thiếu tính năng trước Run** (VD ESP32 QEMU + HX711).
7. **Test và hồi quy:** test không cần GPU ở cả 3 module; toàn bộ hồi quy xanh; chấm bài không đổi kết quả.

### 16.9 F2 và sau đó (chưa phải hợp đồng)
- **F2:**
  - Renderer 3D (three.js vendor trong `web-ui/vendor/`, mesh dựng bằng code) đọc cùng `projectStore`.
  - Nối dây bằng cách click chân trên mô hình 3D, kèm góc nhìn từ trên xuống.
  - Mặt bàn 2D của F1 là bản dự phòng.
  - Smoke test WebGL bằng Chrome headless + SwiftShader.
- **Sau F2, theo nhu cầu:**
  - Liên kết cơ–điện (Mức 2): vòng lặp môi trường đặt ở bridge, chạy theo đồng hồ ảo, chấm bài được.
  - ESP32-CAM: khảo sát việc agent QEMU wrap `esp_camera_init` / `esp_camera_fb_get` để cấp ảnh mẫu; câu hỏi mở là QEMU có PSRAM hay không.
  - Motor/encoder.

## 17. Giai đoạn F2 — Trình dựng 3D (lộ trình: `coordination/ROADMAP.md`; nền: mục 16)

### 17.1 Tổng quan
- Mục tiêu (người dùng yêu cầu 2026-11-22): dựng và chạy dự án trên **bàn làm việc 3D**. Người dùng thấy board thật với header thật, đặt linh kiện, nối dây bằng cách click chân, rồi xem LED sáng, servo quay, LCD hiện chữ ngay trong cảnh.
- **F2 chỉ là một lớp hiển thị và thao tác mới**, đọc và ghi cùng `projectStore` của F1. Dữ liệu, luật đấu dây, `vhal.json`, `scene.json`, bridge và firmware không đổi. Mọi thứ dựng được trong 3D đều dựng được trong 2D và ngược lại.
- **Ngoài phạm vi F2:**
  - physics, va chạm;
  - breadboard, dây nối dây với dây;
  - liên kết cơ–điện (Mức 2);
  - ESP32-CAM;
  - việc **bắt buộc** phải có model `.glb` (chỉ nạp tùy chọn, 17.4b; bản thân file model do người dùng cung cấp riêng);
  - nhiều MCU;
  - hot-plug khi đang chạy (vẫn phải Stop rồi Run như 16).
- Board `generic` không có 3D, như 16.1.

### 17.2 Hình học board: `boards.json → layout` (Claude)
Mỗi board khác `generic` có thêm khóa `layout`, là kích thước thật và vị trí header thật, đơn vị mm:
```json
"layout": {
  "size": [70.0, 82.5], "thickness": 1.6, "color": "#ffffff",
  "headers": [
    {"name": "CN7", "origin": [3.0, 10.0], "rows": 19, "cols": 2, "pitch": 2.54,
     "pins": ["PC10", "PC11", "PC12", "PD2", "VDD", "E5V", "...", "PC0"]}
  ],
  "parts": [{"name": "MCU", "pos": [35, 41], "size": [10, 10], "label": "STM32F446RE"},
            {"name": "LD2", "pos": [40, 30], "size": [2, 1.2], "pin": "PA5"},
            {"name": "B1",  "pos": [20, 45], "size": [6, 6], "pin": "PC13"}]
}
```
(Số trong ví dụ chỉ minh họa; số thật nằm trong `boards.json`.)
- **Hệ tọa độ của board:** gốc ở góc trên-trái mặt trên board, `x` sang phải, `y` xuống dưới (cùng chiều SVG 2D), đơn vị mm. Board đặt sao cho tâm của nó trùng gốc của mặt bàn (17.3).
- **`headers[].pins`** liệt kê theo thứ tự hàng trước: `rows × cols` phần tử, phần tử `[r][c]` là `pins[r*cols + c]`. Mỗi phần tử là một trong ba dạng:
  - một tên chân có trong `pins` của board, nối được;
  - một nhãn nguồn `"3V3" | "5V" | "GND" | "VIN" | "E5V" | "IOREF" | "AVDD" | "AGND" | "U5V" | "VBAT" | "VDD"`, là đích của dây nguồn (16.5). Trong đó dây nguồn chỉ được đổ vào `3V3`, `5V`, `GND`; các nhãn còn lại chỉ hiển thị;
  - nhãn khác (`"RESET"`, `"BOOT0"`, `"NC"`, `"EN"`…) hoặc `null`: chỉ hiển thị, không nối được.
- `parts`: linh kiện có sẵn trên board, chỉ để vẽ. Linh kiện có `pin` (LED LD2, nút B1) hiện trạng thái theo chân đó.
- **Nguồn dữ liệu (đã làm 2026-11-22):** `c-runtime/boards/gen_pins.py` (`nucleo_layout`, `ESP32_LAYOUT`) sinh khóa `layout` vào `boards.json`. Thứ tự chân theo UM1724 và tài liệu DevKitC V4. Khoảng cách chuẩn: 2,54 mm giữa chân, 48,26 mm giữa hai hàng Arduino, 25,4 mm giữa hai hàng DevKitC. Vị trí tuyệt đối của header trên bo là **ước lượng ±1 mm**, chưa đo bo thật.
- **Kiểm (Claude, `check_project.py` → `t_f2_layout`):**
  - mọi chân trong `pins` của board xuất hiện **ít nhất một lần** trong header;
  - mọi tên dạng `Pxn` / `GPIOn` trong header phải có trong `pins` hoặc nằm trong danh sách chân bị giữ của board (VD PA2/PA3 cho ST-LINK, PA13/PA14 SWD, GPIO6–11 flash), những chân này hiện nhưng không nối được;
  - header không chồng nhau và nằm trong `size`.
- **Board có layout:**
  - ba Nucleo-64 (`nucleo_f446re`, `nucleo_f411re`, `nucleo_l476rg`): Morpho CN7/CN10 và Arduino CN5/CN6/CN8/CN9 theo UM1724;
  - hai ESP32 DevKitC V4 38 chân (`esp32_arduino`, `esp32_idf`, chung một layout).

### 17.3 Không gian 3D và quan hệ với `scene.json`
- **Một đơn vị three.js = 1 mm.** Mặt bàn là mặt phẳng `Y = 0`.
- **Ánh xạ tọa độ:** `scene.json` `pos [x, y]` (hoặc `[x, y, z]`) ứng với three.js `(X, Y, Z) = (x, z ?? 0, y)`, nghĩa là `y` của scene là trục `Z` của 3D. Nhờ vậy cùng một `scene.json` mở ở 2D và 3D cho cùng bố cục.
- `rot` (độ) là góc quay quanh trục `Y`, chiều kim đồng hồ khi nhìn từ trên xuống, giống 2D.
- Board có tâm tại gốc tọa độ, nằm trên mặt bàn, với `scene.board.pos/rot` như F1.
- Trong F2, `pos` chỉ có `x, y` thay đổi khi kéo thả (thả trên mặt bàn). Số thứ 3 được giữ nguyên nếu có, nhưng F2 không cho chỉnh.
- **`scene.json` không đổi `schema_version`.** Chỉ thêm quy ước cho `view`, trường mà runtime không kiểm nội dung:
```json
"view": {"mode": "3d", "camera": {"pos": [0, 260, 220], "target": [0, 0, 0], "ortho": false}, "zoom2d": 1.0}
```
- `view.mode` là `"2d"` hoặc `"3d"`, là chế độ mở lần sau. Giá trị này chỉ là lưu tiện lợi, không phải thao tác dựng: đổi `view` **không** tạo bước Undo.

### 17.4 Hình 3D của linh kiện: registry trong `web-ui/` (Gemini)
- File `web-ui/parts3d.js` ghi theo `type` của danh mục 16.2:
  - kích thước thân (mm);
  - hàm dựng mesh bằng code (procedural, không cần file model);
  - **điểm neo của từng chân** (`role` → tọa độ mm trong hệ của linh kiện);
  - cách thể hiện trạng thái.
- Kích thước lấy theo module thật phổ biến. Ví dụ: LCD 1602 I2C 80×36 mm; HX711 ~35×21 mm; SG90 23×12×29 mm; HC-SR04 45×20 mm; DHT22 15×25 mm; OLED 0.96" ~27×27 mm.
- **`type` chưa có trong registry** (danh mục runtime thêm part mới): vẽ hộp xám có nhãn `name`, chân xếp thành một hàng theo `pins` của danh mục. Như vậy không bao giờ lỗi, và thêm part ở runtime không bắt buộc phải sửa 3D.
- Mọi chân có trong `pins` của danh mục đều phải có điểm neo, kể cả chân `power`.

### 17.4b Model `.glb` tùy chọn (Gemini nạp, Claude/người dùng cung cấp file)
Hình dựng bằng code ở 17.4 luôn là mặc định và luôn có. File `.glb` là **lớp thay thế tùy chọn**: có file thì dùng cho đẹp hơn, không có hoặc lỗi thì dùng hình dựng bằng code. F2 đóng được mà không cần file `.glb` nào.

- **Vị trí và tên:** `web-ui/models/<type>.glb` cho linh kiện (`<type>` là `type` của danh mục 16.2, VD `hx711.glb`) và `web-ui/models/board_<board_id>.glb` cho board (VD `board_nucleo_l476rg.glb`).
- **Danh sách:** `web-ui/models/manifest.json`, chứa `{"version": 1, "models": {"hx711": {"file": "hx711.glb", "source": "…", "license": "…", "verified": false}}}`.
  - `verified: true` chỉ khi kích thước chân đã đối chiếu bản vẽ hoặc đo thật.
  - Chỉ nạp file có trong manifest.
  - Không có `manifest.json` thì coi như chưa có model nào.
- **Quy ước file** (đã thử với model HX711 ngày 2026-11-22):
  - glTF 2.0 nhị phân, **đơn vị mm** (không phải mét), trục **+Y hướng lên**, không xoay ở node gốc;
  - gốc tọa độ ở tâm tấm bo (linh kiện), hoặc tâm board (khớp 17.2/17.3); mặt trên bo ở `y = +độ dày/2`;
  - `asset.extras` ghi `{"units": "mm", "up": "+Y", "origin": "…"}`.
- **Điểm neo chân:** mỗi chân của danh mục có một node rỗng tên **`anchor_<role>`**, với `role` đúng như `pins[].role` ở 16.2 (VD `anchor_sck`, `anchor_dt`; so khớp không phân biệt hoa thường).
  - Chân nào có node này thì dùng vị trí node, **thay** điểm neo trong `parts3d.js`.
  - Chân không có node thì giữ điểm neo của `parts3d.js`.
  - Chân của model nhưng không có trong danh mục (VD E+/E−/A−… của HX711) thì chỉ để hiển thị, không nối được.
- **Giới hạn:** mỗi file ≤ **300 KB**, cả thư mục `models/` ≤ **6 MB**. Vượt thì không nạp và ghi cảnh báo trong console (không lỗi JS). Dùng vật liệu đơn giản, không texture ảnh.
- **Dự phòng:** nạp lỗi, thiếu node, hoặc kích thước thân lệch hơn 10 % so với `parts3d.js` thì bỏ file đó, dùng hình dựng bằng code, ghi cảnh báo. Không bao giờ để cảnh trống.
- **Nạp:** `GLTFLoader` vendor cạnh three.js (17.7), nạp chậm (lần đầu cần tới loại đó), cache theo `type`. Cảnh vẽ ngay bằng hình dựng bằng code, thay bằng `.glb` khi nạp xong.
- **Nguồn gốc:** model do người dùng tự tạo (VD bằng `text-to-cad`, MIT) hoặc nguồn có giấy phép cho phép. Công cụ tạo **không** là phụ thuộc của dự án: dự án chỉ chứa file kết quả. Mỗi file ghi `source` và `license` trong manifest.
- **Linh kiện trong cảnh vẫn dùng chung dữ liệu F1:** `.glb` chỉ đổi hình, không đổi `type`, `slot`, chân hay `scene.json`.

### 17.5 Thao tác trong 3D
- **Camera:**
  - quay, zoom, pan (OrbitControls);
  - nút **"Nhìn từ trên"** (camera trực giao từ trên xuống, như ghi chú 2 của đề xuất);
  - nút **"Vừa khung"**;
  - camera không đi xuống dưới mặt bàn.
- **Chọn, kéo, xoay:**
  - click chọn linh kiện;
  - kéo trên mặt bàn, bắt lưới 1 mm, giữ Shift để bắt lưới 5 mm;
  - phím `R` xoay 90°;
  - `Delete` xóa linh kiện;
  - `Ctrl+D` nhân bản.
  - Tất cả gọi **command của `projectStore`**: một lần kéo (từ lúc nhấn tới lúc thả) là **một** bước Undo.
- **Nối dây:**
  1. Click một chân của linh kiện. Chân hợp lệ trên header board sáng lên theo `need` của chân linh kiện và `caps` của chân board, như ô chọn F1. Chân không hợp lệ bị làm mờ, chân bị giữ không nhấn được.
  2. Click chân board để nối, hoặc nhấn `Esc` để hủy. Làm theo chiều ngược lại (click chân board trước) cũng phải được.
  - Hover một chân hiện tooltip phóng to gồm tên linh kiện, `role`, nhãn chân board (`label` trong `pins`) và lỗi hiện có của chân (`issues`).
  - Nối chân tín hiệu gọi `setInstancePin`. Kết quả hiện ngay qua `/api/wiring/check`, giống F1.
- **Nối I2C:**
  - STM32: nối SDA hoặc SCL vào một chân sẽ chọn bus có chân đó đúng vai trò (`i2c_buses[bus] = [scl, sda]`). Nếu chân đó không thuộc bus nào ở đúng vai trò thì báo ngay và không nối. Nối chân thứ hai thì kiểm tra xem có khớp bus đã chọn không.
  - ESP32: ghi thẳng `sda`/`scl`.
  - Dây I2C của mọi thiết bị trên bus vẽ về cùng hai chân, như F1.
- **Nối nguồn:** chân `power` của linh kiện nối vào header `3V3` / `5V` / `GND` gọi `setWire(…, {to})`. Header nào cũng được, nhưng `to` chỉ ghi loại nguồn, không ghi chân cụ thể.
- **Tháo dây:**
  - Click chọn một dây (dây được tô sáng), rồi nhấn `Delete` để tháo.
  - Tháo dây tín hiệu của linh kiện đang chạy được: linh kiện bị gỡ khỏi `vhal.json`, về `slot: null`, các chân còn lại giữ trong `draft`. Tất cả trong **một** lệnh Undo (16.4 theo chiều ngược). Các slot cùng loại phía sau lùi chỉ số như khi xóa (16.4).
  - Tháo dây I2C (SDA hoặc SCL) của **một** thiết bị: chỉ thiết bị đó về nháp; bus và các thiết bị khác giữ nguyên.
- Đổi màu dây và điểm gấp (`wires[].color/via`) dùng chung dữ liệu với 2D. Ở F2 đường dây 3D là đường cong mặc định đi trên mặt bàn; F2 không bắt buộc sửa điểm gấp trong 3D.

### 17.6 Trạng thái khi chạy và tương tác (dùng lại F1, không làm lại)
- **Đầu ra hiện trên cảnh**, lấy từ đúng các sự kiện mà board ảo đang nhận:
  - LED (`gpio`/`pwm`): phát sáng theo độ sáng; LD2 trên board cũng sáng.
  - LED RGB: màu.
  - Servo: cánh tay quay theo góc 13.6.
  - LCD 1602 và OLED: **dùng chính canvas của board ảo làm `CanvasTexture`**, không vẽ lại font.
  - TM1637: các đoạn sáng.
  - Buzzer: hiệu ứng khi có tiếng.
  - DS3231: giờ trên nhãn.
- **Đầu vào:**
  - Nút nhấn và B1: nhấn chuột là nhấn, thả chuột là nhả. Gửi đúng `btn` như board ảo.
  - Cảm biến (biến trở, cân, DHT, khoảng cách, LM75): click mở **popover chứa chính widget của board ảo** (thanh trượt, ô số). Giá trị dùng chung một nguồn, nên kéo ở 3D thì 2D đổi theo và ngược lại, và luật gửi lại sau Run (16.7) vẫn đúng.
- Board ảo dạng bảng (F1) vẫn còn.

### 17.7 Chuyển chế độ, dự phòng và hiệu năng
- Nút **2D / 3D** nằm trên khung mặt bàn. Lần đầu mở: dùng `view.mode` nếu có, không có thì dùng 3D khi có WebGL. Dự án trước F2 mở như cũ, có thêm nút chuyển.
- **Không có WebGL** (tạo context thất bại, mất context, hoặc người dùng tắt): tự về 2D, hiện một dòng thông báo, không lỗi JS. `webglcontextlost` cũng xử lý như vậy.
- **Vẽ theo yêu cầu:** chỉ render khi cảnh, camera hoặc trạng thái chạy thay đổi. Tab ẩn thì dừng vẽ. Mục tiêu đo được: mạch `Final` khi chạy đạt ≥ 30 fps trên GPU tích hợp. Ghi số đo vào báo cáo.
- **Thư viện:**
  - three.js **vendor** trong `web-ui/vendor/three/`, một phiên bản cố định ghi rõ trong `web-ui/vendor/three/VERSION`, kèm `LICENSE` (MIT). Chỉ chép các file cần: `three.module.min.js` và các addon dùng tới (OrbitControls, `GLTFLoader` cho 17.4b…).
  - Không CDN, không build step.
  - Nạp bằng `<script type="module">`. Các file script thường hiện có không đổi cách nạp.
  - File three.js tải một lần từ npm (gói `three`) và ghi checksum vào `VERSION`.

### 17.8 Móc cho kiểm thử (bắt buộc, để nghiệm thu bằng chuột thật)
`window.__vhalScene3d` có:
- `ready`: `true` khi đã vẽ xong khung hình đầu tiên;
- `mode`: `"3d"` hoặc `"2d"`, theo chế độ thực tế (sau dự phòng);
- `screenPos(target)`: trả `{x, y, visible}` là tọa độ client (CSS px) của điểm cần click. `target` là một trong:
  - `{inst, role}`: chân linh kiện;
  - `{board: "PA5"}` hoặc `{board: "GND", index: 0}`: chân header;
  - `{inst}`: thân linh kiện;
  - `{wire: [inst, role]}`: điểm giữa dây;
- `frames`: số khung đã vẽ, để kiểm "vẽ theo yêu cầu".

Kịch bản nghiệm thu của điều phối click bằng **sự kiện chuột thật của CDP** vào các tọa độ này. Không gọi thẳng `projectStore`.

### 17.9 Tiêu chí đóng F2
1. **Dựng `Final` chỉ trong 3D:**
   - mở `Final.zip` gốc, bấm "Mạch trống";
   - chỉ dùng thư viện linh kiện + click chân + kéo thả trong cảnh 3D (không dùng bảng đấu dây);
   - `vhal.json` sinh ra giống hệt kịch bản F1 (`f1_accept_final.py`);
   - Run code thật: thấy servo quay, bơm (LED PA1) sáng/tắt, LCD hiện chữ trên cảnh 3D, giống tiêu chí E4.1.
2. **Nhất quán 2D ↔ 3D:**
   - kéo linh kiện ở 3D thì `scene.json` đổi và 2D thấy cùng vị trí; ngược lại cũng vậy;
   - nối dây ở 3D thì bảng đấu dây F1 đổi theo;
   - Undo/Redo chung một lịch sử.
3. **Tháo dây:** tháo SCK của cân A trên cảnh → cân A về nháp, cân B lùi thành `hx711.0`, firmware nhận đúng giá trị của B (như 16.8 mục 3). Undo → về như cũ.
4. **I2C bằng click:**
   - L476: nối SDA của LCD vào PB7 → chọn `I2C1_ALT`;
   - nối vào PB9 → chọn `I2C1`;
   - nối vào PA0 → báo lỗi, không nối.
5. **Dự phòng:** Chrome chạy `--disable-gpu --disable-software-rasterizer` (không WebGL) → tự về 2D, có thông báo, 0 lỗi JS. Mất context giả lập (`WEBGL_lose_context`) → về 2D.
6. **Smoke WebGL:** Chrome headless + SwiftShader:
   - canvas có pixel khác nền;
   - `screenPos` của chân PA5 khi click thì chọn được đúng chân;
   - ảnh chụp mạch `Final` khi chạy.
7. **Hiệu năng:** cảnh đứng yên → `frames` không tăng (vẽ theo yêu cầu); số fps khi chạy `Final` có trong báo cáo.
8. **Model `.glb` tùy chọn (17.4b):** với một file mẫu (Claude đặt `hx711.glb` + `manifest.json` + script nguồn `hx711.py` ở `coordination/assets/models/`; Gemini chép `hx711.glb` và `manifest.json` vào `web-ui/models/`):
   - có file → cảnh hiện model, dây nối đúng vào `anchor_sck`/`anchor_dt`;
   - xóa file hoặc làm hỏng file → vẫn hiện hình dựng bằng code, 0 lỗi JS, có cảnh báo trong console;
   - file quá 300 KB hoặc lệch kích thước > 10 % → không nạp;
   - không có `manifest.json` → mọi thứ như chưa có tính năng này.
9. **Hồi quy:** F1 (`f1_accept_final`, `f1_accept_combos`, `test_f1_workbench`), `ui_check`, `check_boards` (có kiểm layout), `pytest bridge/tests` đều xanh; chấm bài không đổi.

## 18. Giai đoạn F3 — Thiết bị hoàn chỉnh: vỏ máy, gắn linh kiện, chuyển động hiển thị (lộ trình: `coordination/ROADMAP.md`; nền: mục 16, 17)

### 18.1 Tổng quan
- **Mục tiêu** (người dùng yêu cầu 2026-11-22): dựng dự án thành **một thiết bị có trước có sau**. Ví dụ máy cho thú cưng ăn: thân máy, phễu, cửa xả, khay, bình nước. Board và linh kiện điện được gắn vào đúng chỗ trên vỏ, và khi firmware chạy thì cửa xả mở theo servo.
- **Bắt đầu sau khi F2 đóng.** Lúc viết mục này F2 còn ba việc: `boards.json → layout` (Claude), nạp `.glb` 17.4b (Gemini), nghiệm thu F2 bằng chuột thật (Claude).
- **Nguyên tắc:**
  1. Vỏ máy (**vật thể**, `object`) **không có điện**: không vào `vhal.json`, không vào danh mục linh kiện 16.2, không ảnh hưởng firmware, bridge hay chấm bài.
  2. Chuyển động trong F3 **chỉ để hiển thị**: cửa xả quay theo độ rộng xung servo mà firmware phát ra. Không có physics, không có vòng phản hồi (khối lượng thức ăn rơi vào khay **không** tự đổi số cân; đó là Mức 2, chưa cam kết).
  3. File model do người dùng tạo bên ngoài (VD `text-to-cad`). Dự án chỉ chứa file `.glb` kết quả, không phụ thuộc công cụ tạo.
- **Ngoài phạm vi F3:**
  - liên kết cơ–điện có phản hồi (Mức 2);
  - va chạm;
  - nhiều thiết bị chuyển động phức tạp;
  - người dùng tự dựng vỏ trong UI (chỉ đặt model có sẵn);
  - ESP32-CAM.

### 18.2 Thư viện model vật thể (`web-ui/models/manifest.json`, mở rộng 17.4b)
```json
{"version": 2, "models": {
  "hx711":  {"kind": "part", "file": "hx711.glb", "source": "…", "license": "…", "verified": false},
  "feeder": {"kind": "object", "file": "feeder.glb", "name": "Máy cho thú cưng ăn", "source": "…", "license": "…",
             "size": [288, 342, 277]}
}}
```
- **`kind`:** `"part"` là model thay hình linh kiện (17.4b, khóa trùng `type` của danh mục), còn `"object"` là vật thể trang trí. Manifest `version: 1` không có `kind`: mọi mục coi là `"part"`.
- **Giới hạn của vật thể:** mỗi file ≤ **1 MB**; cả thư mục `models/` ≤ **8 MB**. Linh kiện vẫn ≤ 300 KB. Vượt thì không nạp, cảnh báo console, không lỗi JS.
- **`size`:** hộp bao (mm, x × y × z theo hệ GLB). UI dùng để vẽ ở 2D và để kiểm file, lệch hơn 10 % thì bỏ file.
- **Quy ước file** giống 17.4b: glTF 2.0 nhị phân, mm, +Y lên, không xoay/scale ở node gốc, gốc ở **tâm đáy** của vật thể, mặt trước quay về **+Z**.
- **Node có nghĩa** (tên đúng như dưới, so khớp không phân biệt hoa thường):
  - **`pivot_<tên>`**: node rỗng là bản lề. Con của nó quay quanh **trục X cục bộ** của node. Góc 0 là trạng thái trong file. Có thể ghi `extras: {"min_deg": -90, "max_deg": 0}`.
  - **`mount_<tên>`**: node rỗng là chỗ gắn. Gốc của node là điểm đặt, trục Y cục bộ hướng ra khỏi bề mặt, trục Z cục bộ là hướng "trước" của vật được gắn.
  - **Node khác:** chỉ hiển thị. Tên node được giữ để hiện tooltip.
- **Không có node `mount_*`** thì vật thể vẫn đặt được, chỉ là không gắn được gì vào.

### 18.3 `scene.json` schema 2
```json
{
  "schema_version": 2,
  "board": {"pos": [0, 0], "rot": 0, "attach": {"object": "o1", "mount": "mount_board"}},
  "objects": [
    {"id": "o1", "model": "feeder", "name": "Máy cho ăn", "pos": [0, 0], "rot": 0,
     "anim": {"pivot_door": {"follow": {"inst": "p0b44", "map": [[1000, 0], [2000, -90]]}}}}
  ],
  "instances": [
    {"id": "p0b44", "type": "servo", "slot": "servo.0", "pos": [0, 0, 0], "rot": 0,
     "attach": {"object": "o1", "mount": "mount_servo"}}
  ],
  "wires": [], "view": {}
}
```
- **Khi nào ghi version 2:** chỉ khi có `objects` không rỗng, hoặc có `attach` ở đâu đó. Không có thì UI vẫn ghi `schema_version: 1` như F1/F2, nên dự án không dùng F3 không đổi gì.
- **Tương thích ngược:** runtime trước F3 gặp version 2 thì báo "phiên bản mới hơn", trả `ok: false`, và UI cũ không ghi đè (16.4). Đây là hành vi mong muốn: bản cũ không làm mất vật thể.
- **`objects[]`:**
  - `id`: theo cùng luật với instance (16.4), và **duy nhất trên cả `objects` lẫn `instances`**;
  - `model`: khóa `kind: "object"` trong manifest;
  - `name`: tối đa 40 ký tự;
  - `pos`, `rot`: như instance;
  - `anim`: tùy chọn (18.5).
  - Model không có trong manifest hoặc nạp lỗi: vẫn giữ trong scene, vẽ thành hộp xám theo `size` (nếu có) hoặc 100 mm, có nhãn. **Không bao giờ tự xóa.**
- **`attach`** (có ở instance và `board`): `{"object": id, "mount": "mount_<tên>"}`.
  - Khi có `attach`, `pos`/`rot` của instance hoặc board được hiểu **trong hệ của node mount**: `pos` là `[x, y, z]` mm dọc theo trục của mount, `rot` là góc quay quanh trục Y của mount.
  - Di chuyển hoặc xoay vật thể thì mọi thứ gắn vào đi theo, không cần ghi lại `pos` của chúng.
  - Mount không tồn tại trong model (đổi file, nạp lỗi): đặt tại gốc vật thể, hiện cảnh báo. Không xóa `attach`.
  - **Mỗi mount nhận tối đa 1 thứ.** Gắn thứ thứ hai vào mount đã có chủ là lỗi.
- **`anim`:** khóa là tên node `pivot_*` của model.
  - `follow.inst`: id của một instance kiểu `servo`.
  - `follow.map`: các cặp `[µs, độ]`, tăng dần theo µs, nội suy tuyến tính và kẹp ở hai đầu.
  - Servo chưa có xung (`us = 0`) hoặc instance không tồn tại: giữ góc 0.
- **Kiểm (Claude, `check_scene`, mở rộng 16.4):** `ok: false` (scene hỏng, không ghi đè) khi:
  - `objects` sai kiểu;
  - id trùng giữa objects và instances;
  - `attach` trỏ tới object không tồn tại, hoặc `mount` không bắt đầu bằng `mount_`;
  - hai thứ cùng một mount;
  - `anim` có khóa không bắt đầu bằng `pivot_`, `follow.inst` không tồn tại hoặc không phải `servo`, hoặc `map` không tăng dần / có ít hơn 2 điểm.
  - Runtime **không** đọc file `.glb`, nên không kiểm mount hay pivot có thật trong model hay không (việc đó UI báo).

### 18.4 Thao tác (2D và 3D)
- **Thư viện vật thể:** danh sách các model `kind: "object"` trong manifest, có ảnh xem trước nếu manifest có `preview` (tùy chọn). Thêm, xóa, nhân bản, đổi tên, kéo, xoay vật thể đều là command của `projectStore`, có Undo.
- **Gắn:**
  - kéo instance hoặc board vào gần một mount (≤ 15 mm) thì mount sáng lên; thả ra thì gắn (1 bước Undo). Gắn xong, `pos` của nó về `[0, 0, 0]` cục bộ.
  - Menu chuột phải hoặc nút "Gỡ khỏi vỏ": gỡ ra, giữ nguyên **vị trí thế giới** hiện tại (đổi sang hệ mặt bàn).
  - Xóa vật thể: mọi thứ đang gắn được gỡ ra, giữ vị trí thế giới, trong **một** lệnh Undo. **Không** xóa linh kiện.
- **Hiển thị mount:** khi đang kéo, hoặc khi bật nút "Hiện điểm gắn", mỗi mount là một vòng tròn nhỏ có nhãn tên (bỏ tiền tố `mount_`).
- **Bảng thuộc tính của vật thể:** chọn servo cho từng `pivot_*` của model và nhập `map`. Mặc định `[[1000, 0], [2000, -90]]`, hoặc `min_deg/max_deg` từ `extras` của pivot.
- **Dây:** dây từ linh kiện gắn trên vỏ tới board vẫn vẽ như F2 (đường cong). F3 **không** bắt buộc dây đi vòng tránh vỏ; dây được phép xuyên qua vỏ.
- **Xem bên trong vỏ:** nút "Vỏ trong suốt" (bật/tắt), để vỏ không che chân khi nối dây. `screenPos` (17.8) trả `visible: false` nếu chân bị vỏ che khi vỏ không trong suốt.
- **2D:** vật thể là hình chữ nhật theo `size` (nhìn từ trên), có tên, kéo/xoay được. Thứ gắn vào vỏ vẽ ở vị trí thế giới, có biểu tượng ghim. Gắn và gỡ làm được ở 2D bằng menu (chọn mount theo tên).

### 18.5 Chuyển động hiển thị
- Khi firmware chạy, mỗi sự kiện `servo` của instance trong `follow` sẽ đặt góc của node pivot theo `map`. Góc đổi mượt (nội suy ≤ 150 ms), và sau đó vẽ theo yêu cầu (17.7).
- Stop: giữ góc cuối, như servo thật giữ vị trí. Run lại: góc theo sự kiện mới.
- Chuyển động **không** ghi vào `scene.json`, không tạo Undo.
- `window.__vhalScene3d` thêm `pivotDeg(objectId, pivotName)`, trả góc đang hiện (độ), để nghiệm thu.

### 18.6 Model mẫu
- Claude đặt `feeder.glb`, `manifest.json` (version 2) và script nguồn ở `coordination/assets/models/`. Gemini chép vào `web-ui/models/`.
- File `feeder.glb` hiện có (2026-11-22) đã có `pivot_door`, nhưng **chưa có node `mount_*`**. Trước khi nghiệm thu, người dùng tạo lại file có các mount:
  - `mount_board` (trong khoang sau, đặt vừa Nucleo-64 70 × 82,5 mm);
  - `mount_servo` (cạnh cửa xả);
  - `mount_scale_A`, `mount_scale_B` (trên bệ cân, nơi đặt module HX711);
  - `mount_lcd` (mặt trước, vừa LCD 1602 80 × 36 mm);
  - `mount_pump` (cạnh bình nước).

### 18.7 Tiêu chí đóng F3
1. **Dựng thiết bị `Final` hoàn chỉnh:**
   - mở `Final.zip`, dựng mạch như F2 mục 1;
   - thêm vật thể `feeder`;
   - gắn board vào `mount_board`, servo vào `mount_servo`, hai HX711 vào `mount_scale_A/B`, LCD vào `mount_lcd`;
   - đặt `pivot_door` theo servo;
   - `vhal.json` **giống hệt** khi không có vỏ (vỏ không đổi điện).
2. **Chuyển động:** Run code thật. Tới giây chia hết cho 10, khi thức ăn 0 g, servo 1500 µs làm `pivotDeg('o1', 'pivot_door')` bằng −45°. Đặt cân 120 g thì servo về 1000 µs và góc về 0°.
3. **Di chuyển cả thiết bị:** kéo hoặc xoay vật thể ở 3D thì board, servo, cân, LCD đi theo; `pos` của chúng trong `scene.json` **không đổi** (vẫn là tọa độ cục bộ). Một bước Undo đưa cả cụm về chỗ cũ.
4. **Gắn/gỡ:**
   - gỡ servo thì giữ vị trí thế giới;
   - xóa vật thể thì linh kiện còn nguyên, giữ vị trí, Undo trả lại đủ;
   - gắn hai thứ vào cùng một mount thì bị chặn.
5. **Tương thích:**
   - dự án F1/F2 không có vật thể vẫn ghi `schema_version: 1`, không đổi byte nào khi mở rồi lưu lại;
   - runtime báo scene v2 hỏng đúng các ca 18.3;
   - model thiếu hoặc lỗi thì vẽ hộp xám, giữ dữ liệu.
6. **2D:** mọi thao tác ở mục 1, 3, 4 thấy được và làm được ở 2D, đồng bộ với 3D; Undo dùng chung.
7. **Hiệu năng:** `Final` trong vỏ khi chạy đạt ≥ 30 fps; cảnh đứng yên thì `frames` không tăng.
8. **Hồi quy:** F1, F2, `ui_check`, `check_project` (có ca scene v2), `pytest bridge/tests` đều xanh; chấm bài không đổi.

## 19. Giai đoạn F4 — Bàn làm việc tự do: tấm bìa, khối, gắn ở bất kỳ đâu (lộ trình: `coordination/ROADMAP.md`; nền: mục 16–18)

### 19.1 Tổng quan
- **Mục tiêu** (người dùng nhấn mạnh 2026-11-22): trình dựng là **bàn làm việc chung**, không gói gọn trong một dự án. Người dùng tự lấy tấm bìa (fomex trắng), khối, board, linh kiện và thiết bị; đặt, xếp, ghép, gắn ở bất kỳ đâu để tự dựng dự án của mình. Máy cho thú cưng ăn chỉ là một ví dụ.
- F4 thêm ba thứ:
  1. **Vật liệu dựng sẵn** (`prim`): tấm và khối có kích thước tùy chỉnh, không cần file model.
  2. **Gắn lên bề mặt ở vị trí tự do:** gắn vào bất kỳ điểm nào trên mặt một vật thể, không chỉ vào `mount_*` làm sẵn. Gắn được vật thể lên vật thể, để ghép tấm thành hộp, kệ, vách.
  3. **Gắn vào trục servo** (`horn`): một tấm gắn lên servo sẽ quay theo servo khi chạy (cần barie, cánh tay, cửa…). Chỉ để hiển thị, như 18.5.
- **Giữ nguyên các nguyên tắc 18.1:**
  - vật thể không có điện;
  - chuyển động chỉ để hiển thị;
  - không physics, không va chạm;
  - model `.glb` (F3) vẫn dùng được, và `mount_*` trở thành **điểm gợi ý để bắt dính**.
- **Ngoài phạm vi F4:**
  - khoét lỗ, cắt tấm;
  - uốn cong;
  - keo/vít mô phỏng lực;
  - lưu "nhóm" thành mẫu dùng lại (làm sau nếu cần);
  - chỉnh độ cao tự do của vật đặt trên mặt bàn (vật luôn nằm trên mặt bàn hoặc trên bề mặt được gắn vào).

### 19.2 Vật liệu dựng sẵn: `objects[].prim`
```json
{"id": "p1", "name": "Đế fomex", "prim": {"type": "panel", "size": [250, 180], "thick": 5, "color": "#ffffff", "material": "foam"},
 "pos": [0, 0], "rot": 0, "tilt": 0}
```
- **Mỗi vật thể có đúng một trong hai:** `model` (file `.glb`, F3) hoặc `prim` (vật liệu dựng sẵn).
- **`prim.type`** (cùng với `"visual"` ở 19.2b):
  - `"panel"` — tấm phẳng: `size: [rộng (x), sâu (z)]` mm, `thick` mm (độ dày theo trục y). Mặc định 200 × 150 × 5, trắng, `foam`. Giới hạn: mỗi cạnh 5–1000 mm, dày 1–20 mm.
  - `"block"` — khối hộp: `size: [x, y, z]` mm. Mặc định 50 × 50 × 50. Giới hạn mỗi cạnh 2–1000 mm.
  - `"bar"` — thanh: là `panel` hẹp, `size: [dài, rộng]`, `thick`. Mặc định 150 × 15 × 3, dùng làm cần gạt, tay đòn.
- **`material`:** `"foam"` (fomex, mặc định) | `"mdf"` | `"acrylic"` (trong suốt) | `"plastic"`. Đây chỉ là cách vẽ (màu, độ bóng, độ trong); `color` ghi đè màu.
- **Hệ tọa độ của prim** (giống quy ước model 18.2): gốc ở **tâm mặt đáy**, +Y lên, +Z là phía trước. Panel/bar chiếm `y` từ 0 tới `thick`.
- **Mặt (`face`)** của prim: `"+y"` (mặt trên), `"-y"`, `"+x"`, `"-x"`, `"+z"`, `"-z"`.
- **`tilt`** (chỉ có ở vật thể): góc (độ) quay quanh trục X cục bộ, áp **sau** `rot`. UI cho 0/90/180/270. `tilt: 90` là dựng đứng tấm. Mặc định 0.
- Giới hạn cảnh: tối đa **200 vật thể**.

### 19.2b Linh kiện chỉ hình: `prim.type = "visual"` (gộp vào F4 ngày 2026-11-22)
- **Mục đích:** đặt lên bàn **bất kỳ** linh kiện hay board nào chưa được mô phỏng (điện trở, breadboard, Arduino Uno, Blue Pill, ESP32-CAM, động cơ, relay…), để dựng dự án đúng hình thật ngay. Chúng **không có điện**: không chân nối, không vào `vhal.json`, không chạy, và luôn mang nhãn **"chưa mô phỏng"**.
- **Dữ liệu:** `{"type": "visual", "ref": "breadboard_830", "size": [165, 10, 55], "label": "Breadboard 830"}`.
  - `ref` là khóa trong registry hình của UI, khớp `[a-z0-9_]{1,40}`;
  - `size` (tùy chọn, mm `[x, y, z]`, mỗi cạnh 1–1000) ghi đè kích thước mặc định;
  - `label` (tùy chọn, tối đa 40 ký tự).
- **Registry `web-ui/visualparts.js` (Gemini)** có tối thiểu các mục sau, dựng bằng code với kích thước theo module thật phổ biến:
  - board: `breadboard_830`, `breadboard_400`, `arduino_uno`, `arduino_nano`, `bluepill_f103`, `esp32_cam`, `esp32_s3_devkit`, `rpi_pico`;
  - linh kiện rời: `resistor`, `capacitor_elec`, `transistor_to92`, `ic_dip8`, `ic_dip16`;
  - module: `relay_1ch`, `pir_hcsr501`, `mpu6050`, `bme280`, `mq2`, `soil_moisture`, `ir_receiver`, `keypad_4x4`, `rotary_encoder`, `l298n`, `uln2003_28byj48`, `a4988`, `nema17`, `dc_motor`, `max7219_8x8`, `ws2812b_strip`, `tft_ili9341`, `sd_module`, `rc522`.
  - `ref` không có trong registry: vẽ hộp xám theo `size`, hoặc 30 × 10 × 20 mm nếu không có `size`, kèm nhãn. **Không bao giờ lỗi, không bao giờ xóa dữ liệu.**
  - File `.glb` cho một `ref` (manifest `kind: "visual"`, ≤ 300 KB, khóa = `ref`) dùng được như 17.4b. Khi có mục mới thì thêm vào registry, **không** phải sửa runtime.
- **Thư viện:** nhóm "Linh kiện chỉ hình (chưa mô phỏng)" có ô tìm kiếm. Hình 3D có viền hoặc nhãn nhỏ "chưa mô phỏng". 2D là hình chữ nhật viền đứt.
- Gắn, kéo, xoay, `tilt`, gắn lên bề mặt và gắn vào `horn` giống mọi vật thể (19.3).

### 19.3 Gắn lên bề mặt ở vị trí tự do: `attach` mở rộng
Ngoài dạng F3 `{"object", "mount"}`, `attach` có thêm hai dạng:
```json
{"object": "p1", "at": [40, 5, -20], "normal": [0, 1, 0], "spin": 90}
{"inst": "sv1", "mount": "horn"}
```
- **Gắn bề mặt `{object, at, normal, spin}`:**
  - `at`: điểm (mm) trong hệ cục bộ của vật thể cha, nằm trên bề mặt của nó;
  - `normal`: vector pháp tuyến đơn vị (hệ cục bộ cha) hướng ra khỏi bề mặt;
  - `spin`: góc (độ) quay quanh pháp tuyến.
  - **Khung gắn:** gốc tại `at`; trục Y cục bộ = `normal`; trục Z cục bộ = hình chiếu của +Z của cha lên mặt phẳng (nếu `normal` song song Z thì dùng +Y của cha), sau đó quay `spin`. `pos`/`rot` của thứ được gắn là độ lệch trong khung này (thường `[0, 0, 0]`, 0), giống 18.3.
  - Một bề mặt nhận **nhiều** thứ (khác mount: mỗi mount một thứ). Không kiểm chồng lấn, UI chỉ được phép cảnh báo.
- **Ai gắn được vào đâu:**
  - instance, board **và vật thể** (prim hoặc model) đều gắn được lên vật thể khác;
  - **cấm vòng** (A gắn B, B gắn A, kể cả gián tiếp);
  - độ sâu tối đa **8** tầng.
- **Gắn vào trục servo `{inst, mount: "horn"}`:**
  - chỉ **vật thể** được gắn, và `inst` phải là instance kiểu `servo`;
  - khung gắn ở đầu trục servo; khi firmware chạy, khung quay quanh trục servo theo góc 13.6, `(us − 500)/2000 × 180°`, kẹp 0–180°;
  - servo chưa có xung thì giữ 90°. Stop thì giữ góc cuối.
  - Chuyển động không ghi vào scene, không tạo Undo (như 18.5).
- **`anim` của F3** (pivot trong model theo servo) giữ nguyên.

### 19.4 `scene.json` schema 3
- Ghi `schema_version: 3` **chỉ khi** có `prim`, `tilt` khác 0, attach dạng bề mặt, attach vào `horn`, hoặc vật thể gắn lên vật thể. Không thì ghi 2 hoặc 1 như trước, **y hệt từng byte**.
- Runtime trước F4 gặp version 3 thì báo "phiên bản mới hơn" và UI cũ không ghi đè (16.4, 18.3).
- **Kiểm (Claude, `check_scene`)**, các ca `ok: false`:
  - vật thể có cả `model` lẫn `prim`, hoặc không có cái nào;
  - `prim.type` lạ; `visual` có `ref` sai dạng, `size` không phải 3 số 1–1000, hoặc `label` dài hơn 40 ký tự;
  - `size`/`thick` sai số lượng hoặc ngoài giới hạn 19.2;
  - `material` lạ, `color` không phải `#rrggbb`;
  - `tilt` không phải số;
  - attach bề mặt: `at` không phải 3 số; `normal` không phải 3 số có độ dài 1 ± 0.01; `spin` không phải số; có cả `mount` lẫn `at`;
  - attach `horn`: `inst` không tồn tại hoặc không phải servo; thứ được gắn không phải vật thể;
  - có vòng gắn, hoặc sâu hơn 8 tầng;
  - quá 200 vật thể.
- Runtime **không** kiểm `at` có thực sự nằm trên bề mặt hay không (runtime không biết hình học); UI đặt đúng nhờ raycast.
- **Board phải đi theo zip** (bổ sung sau nghiệm thu F4, 2026-11-22):
  - xuất zip mà dự án chưa có `vhal.json` thì UI ghi kèm `{"board": "<board đang chọn>", "wiring": "default"}`;
  - lý do: ví dụ dùng chung F446/F411 nhắc tên cả hai chip, nên chỉ nhìn code không đoán đúng được board, và `scene.json` gắn board lên tấm sẽ mở lại sai board;
  - `vhal.json` đã có thì giữ nguyên từng byte; `scene.json` không đổi.

### 19.5 Thao tác
- **Thư viện "Vật liệu":**
  - Tấm fomex trắng (A4 210 × 297, 300 × 200, tùy chỉnh);
  - Khối;
  - Thanh;
  - Tấm mica trong.

  Bấm thì vật liệu xuất hiện **cạnh các thứ đã có** trên mặt bàn, không đè lên (sửa góp ý F2/F3).
- **Bảng thuộc tính vật liệu:** tên, kích thước, độ dày, vật liệu, màu, nút "Dựng đứng" (tilt 90°), "Nằm" (tilt 0°), xoay 90°.
- **Kéo để gắn bề mặt** (mọi thứ: linh kiện, board, vật thể):
  - khi kéo qua một bề mặt, hiện bóng mờ tại điểm dưới con trỏ, bắt lưới 1 mm (Shift: 5 mm) theo hệ của mặt đó; `mount_*` gần (≤ 15 mm) thì hít vào mount;
  - phím `R` khi đang kéo: quay `spin` thêm 90°;
  - thả thì gắn, là **một** bước Undo;
  - kéo ra khỏi mọi bề mặt, thả trên mặt bàn, thì gỡ, giữ X/Z thế giới (như 18.4).
- **Kéo vật thể đã gắn trên bề mặt:** trượt trên chính mặt đó (đổi `at`), không bị gỡ, trừ khi kéo hẳn ra ngoài mép.
- **Gắn vào servo:** kéo một vật thể tới đầu trục servo, vòng `horn` sáng thì thả.
- **2D:** vật liệu là hình chữ nhật nhìn từ trên (tấm dựng đứng hiện là hình hẹp theo độ dày). Thứ gắn trên vật thể có ghim. Gắn/gỡ bằng menu như 18.4 (2D không cần chọn điểm tự do; gắn qua menu thì đặt ở tâm mặt `+y`).

### 19.6 Móc kiểm thử (bổ sung 17.8, 18.5)
`window.__vhalScene3d` thêm:
- `screenPos({object: id, local: [x, y, z]})`: tọa độ màn hình của một điểm trong hệ cục bộ của vật thể (để kéo tới đúng chỗ trên bề mặt);
- `screenPos({horn: instId})`: đầu trục servo;
- `worldPose(kind, id)` với `kind` là `"inst" | "object" | "board"`: trả `{pos: [x, y, z], quat: [x, y, z, w]}` trong hệ thế giới;
- `hornDeg(instId)`: góc trục servo đang hiện.

### 19.7 Ví dụ mẫu (Claude)
`c-runtime/examples/esp32_arduino/07_barrier_hcsr04_servo.ino`: barie đơn giản.
- Đọc HC-SR04; có vật dưới 20 cm thì servo 1500 → 2500 µs (mở), không có thì 1500 µs.
- Nhấn nút thì mở cưỡng bức 3 giây.
- In trạng thái ra Serial.

### 19.8 Tiêu chí đóng F4 (nghiệm thu bằng chuột/phím thật, nhiều kiểu dựng khác nhau)
1. **Trạm nhiệt độ trên một tấm fomex** (`nucleo_f446re`):
   - lấy tấm 250 × 180 từ thư viện;
   - kéo board, LM75, LCD, buzzer lên mặt tấm ở các vị trí khác nhau, rồi nối dây;
   - kéo/xoay tấm thì mọi thứ đi theo;
   - Run ví dụ có LCD và LM75: LCD trên cảnh có chữ.
2. **Barie** (`esp32_arduino`, ví dụ 19.7):
   - tấm đế; ESP32, HC-SR04, servo, nút gắn lên đế;
   - một **thanh** gắn vào `horn` của servo.
   - Run: khoảng cách 15 cm thì `hornDeg` 180° và thanh quay theo (kiểm bằng `worldPose`); 100 cm thì 90°.
3. **Hộp 5 mặt:**
   - một tấm đáy và 4 tấm dựng đứng gắn lên mép mặt trên của đáy (bằng kéo thả);
   - Nucleo gắn bên trong lên đáy, LCD gắn lên mặt **ngoài** một vách;
   - kéo cả hộp thì mọi tầng đi theo;
   - Undo từng bước về mạch trống, rồi Redo lại đủ.
4. **Lưu/mở:** xuất zip rồi mở lại cả 3 dự án, `scene.json` tương đương JSON; runtime báo `ok`.
5. **Ghép F3:** vỏ `feeder` đặt lên một tấm fomex lớn; `Final` chạy như F3 (cửa xả −45° rồi 0°).
5b. **Linh kiện chỉ hình (19.2b):**
   - đặt lên tấm fomex một `breadboard_830`, 3 `resistor`, một `bluepill_f103`, một `l298n` + `dc_motor`, và một `ref` lạ `"xyz_unknown"` (hộp xám);
   - cả 5 đều có nhãn "chưa mô phỏng";
   - `vhal.json` không đổi;
   - lưu/mở giữ nguyên; runtime báo `ok`.
6. **Tương thích:** dự án F1–F3 lưu lại y hệt từng byte (version 1/2); runtime báo hỏng đúng các ca 19.4.
7. **Hiệu năng:** cảnh có 30 tấm + `Final` khi chạy đạt năng lực vẽ ≥ 30 fps trên SwiftShader (đo bằng `measureFps`); cảnh đứng yên không vẽ thêm khung.
8. **Hồi quy:** F1–F3 (`f1_accept_*`, `f2_accept_final`, `f3_accept_final`, test của Gemini), `ui_check`, `check_project`, `pytest bridge/tests` đều xanh.

## 20. Giai đoạn F5 — Linh kiện và board mô phỏng thật, đợt 1 (lộ trình: `coordination/ROADMAP.md`; nền: mục 13, 15, 16–19)

### 20.1 Tổng quan
- **Mục tiêu:** thêm linh kiện và board mô phỏng thật: có điện, firmware đọc/ghi được, chấm bài được. Linh kiện chỉ hình (19.2b) vẫn dùng để đặt những thứ chưa có.
- **Đợt 1 (F5):** 11 linh kiện và 1 board:
  - cảm biến số: `pir`, `line`, `obstacle`, `reed`;
  - cảm biến analog: `ldr`, `soil`, `mq2`, `rain`;
  - đầu ra: `relay`;
  - I2C: `lcd2004`, `ds1307`;
  - board `bluepill_f103` (STM32F103C8T6).
- **Nguyên tắc tiết kiệm (bắt buộc):** linh kiện mới **dùng lại cơ chế có sẵn** khi bản chất điện giống nhau:
  - cảm biến số là một chân vào có mức "phát hiện", giống hệt nút nhấn → khóa `buttons`, tin `btn`;
  - cảm biến analog là một kênh ADC, giống biến trở → khóa `adc`, tin `adc`;
  - relay là một chân ra, giống LED → khóa `leds`, tin `gpio`.
  - Nhờ vậy firmware, bridge và luật chấm không cần loại tin mới. Khác biệt chỉ nằm ở danh mục (tên, chân, mặc định) và ở cách UI vẽ, điều khiển.
- **Đợt sau (chưa phải hợp đồng):**
  - động cơ DC + L298N, stepper 28BYJ-48 + ULN2003, encoder, keypad 4×4, IR remote, 74HC595;
  - sau đó là nhóm cần SPI: BME280, MPU6050, MAX7219, ILI9341, RC522.

### 20.2 Danh mục `version` 2
- `PARTS_VERSION = 2`. 14 part cũ **giữ nguyên từng trường**. Thêm 11 part (`type` → `key`):

| type | Tên | key | Chân | Ghi chú |
| --- | --- | --- | --- | --- |
| `pir` | Cảm biến chuyển động PIR HC-SR501 | `buttons` | OUT (`in`), VCC 5V, GND | `active_low` mặc định `false` |
| `line` | Cảm biến dò line TCRT5000 | `buttons` | DO (`in`), VCC, GND | `active_low` mặc định `true` (thấy vạch đen → LOW) |
| `obstacle` | Cảm biến vật cản hồng ngoại | `buttons` | OUT (`in`), VCC, GND | `active_low` mặc định `true` |
| `reed` | Công tắc từ (reed) | `buttons` | Chân (`in`), GND | `active_low` mặc định `true` |
| `ldr` | Cảm biến ánh sáng (quang trở) | `adc` | AO (`adc`), VCC, GND | xem `analog` bên dưới |
| `soil` | Cảm biến độ ẩm đất | `adc` | AO (`adc`), VCC, GND | |
| `mq2` | Cảm biến khí gas MQ-2 | `adc` | AO (`adc`), VCC 5V, GND | |
| `rain` | Cảm biến mưa | `adc` | AO (`adc`), VCC, GND | |
| `relay` | Module relay 1 kênh | `leds` | IN (`out`), VCC 5V, GND | kích mức thấp (cố định) |
| `lcd2004` | LCD 2004 I2C | `i2c` | SDA, SCL, VCC, GND | địa chỉ mặc định 0x27 |
| `ds1307` | Đồng hồ DS1307 | `i2c` | SDA, SCL, VCC, GND | địa chỉ cố định 0x68 |

- **Chung khóa:**
  - nhiều `type` cùng một `key` thì **dùng chung slot và giới hạn**; VD 2 nút + 1 PIR chiếm `buttons.0..2`;
  - UI đếm theo `key`, không theo `type`; `max` của mọi part cùng key bằng nhau.
- **Giới hạn mới** (`LIMITS`):

  | key | Giới hạn |
  | :--- | :--- |
  | `leds` | 8 |
  | `buttons` | **8** (cũ 4) |
  | `adc` | **4** (cũ 2) |
  | `servo` | 2 |
  | `hx711` | 2 |

  Board không đủ chân ADC thì vẫn bị luật chân 13.5 chặn như cũ.
- **`vhal.json` không đổi định dạng:**
  - PIR ghi như một nút `{"pin": "PA8", "active_low": false}`;
  - LDR như một kênh ADC `"PA4"`;
  - relay như một LED `"PB12"`.

  Loại linh kiện (`type`) chỉ nằm trong `scene.json` (16.4). Dự án cũ mở ra giống hệt.
- **Trường mới trong part** (chỉ để mô tả; UI dùng):
  - `analog` (part analog), VD `{"label": "Độ ẩm đất", "unit": "%", "min": 0, "max": 100, "adc_at_min": 4095, "adc_at_max": 1500}`.
    - UI cho kéo theo đơn vị thật, đổi tuyến tính ra giá trị ADC 12 bit (0–4095), rồi gửi tin `adc` như biến trở. Firmware và bộ chấm chỉ thấy số ADC.
    - Giá trị cho từng part:

      | Part | Đại lượng | Khoảng | ADC (min → max) |
      | :--- | :--- | :--- | :--- |
      | `ldr` | "Độ sáng" | 0–1000 lux | 4000 → 300 (sáng thì điện áp AO thấp) |
      | `soil` | "Độ ẩm đất" | 0–100 % | 4095 → 1500 |
      | `mq2` | "Nồng độ gas" | 200–10000 ppm | 400 → 3800 |
      | `rain` | "Mức ướt" | 0–100 % | 4095 → 1000 |
  - `detect` (part cảm biến số): nhãn trạng thái phát hiện, VD `"Có chuyển động"`, `"Thấy vạch đen"`, `"Có vật cản"`, `"Có nam châm"`.
    - Tin `btn` với `state: 1` nghĩa là "đang phát hiện";
    - runtime đổi ra mức chân theo `active_low`, như nút.
  - `active_level` (part `relay`): `0`.
    - UI vẽ relay **đóng** khi chân ở mức 0;
    - chưa có tin `gpio` nào cho chân đó thì relay **mở**.
- `button` vẫn hiển thị là "Nút nhấn".

### 20.3 LCD 2004 và DS1307 (Claude)
- **LCD 2004:**
  - Cùng bộ điều khiển HD44780 + PCF8574 với LCD 1602. Chỉ khác cách đọc DDRAM: hàng 0–3 bắt đầu ở 0x00, 0x40, 0x14, 0x54, mỗi hàng 20 ký tự.
  - `wiring.i2c.lcd2004 = <địa chỉ>`.
  - **Một dự án chỉ có một LCD:** có cả `lcd1602` lẫn `lcd2004` là lỗi đấu dây; `check_wiring` báo ở cả hai slot.
  - Tin `lcd` giữ dạng cũ `{"type": "lcd", "rows": [...]}`. LCD 2004 có `rows` là **4** chuỗi 20 ký tự và thêm `"cols": 20`; LCD 1602 vẫn 2 × 16. UI đọc độ dài `rows`.
  - Bộ chấm: bước `expect` theo chỉ số hàng LCD (đã có) dùng được cho hàng 2 và 3.
- **DS1307:**
  - Cùng địa chỉ 0x68 với DS3231, nên **không** được có cả hai (lỗi đấu dây, như trùng địa chỉ I2C).
  - `wiring.i2c.ds1307 = 104` (0x68, không đổi được).
  - Thanh ghi:
    - 0x00–0x06: thời gian BCD như DS3231;
    - bit 7 của 0x00 là CH (clock halt). **Lúc bật CH = 0**, tức đồng hồ chạy, để hàm `isrunning()` của RTClib trả đúng; firmware ghi CH = 1 thì đồng hồ dừng;
    - 0x07: control;
    - 0x08–0x3F: 56 byte RAM, giữ nguyên trong lúc chạy.

    Không có thanh ghi nhiệt độ. Đọc ngoài 0x00–0x3F trả 0xFF.
  - Tin `rtc` (15.5) dùng chung: đặt giờ cho DS1307 giống DS3231. UI dùng chung widget giờ.
- **Engine:**
  - Mô phỏng nhanh, Renode (C#) và QEMU (agent, dùng chung `vhal_devices.c`) đều có cả hai; `features` thêm `lcd2004`, `ds1307`.
  - `feature` của part mới:

    | Part | `feature` |
    | :--- | :--- |
    | `pir`, `line`, `obstacle`, `reed` | `"btn"` |
    | `ldr`, `soil`, `mq2`, `rain` | `"adc"` |
    | `relay` | `"gpio"` |

  - Engine có `adc` thì có đủ 4 kênh.

### 20.4 Board `bluepill_f103` (Claude)
- **Chip:** STM32F103C8T6, 72 MHz (HSE 8 MHz × PLL 9), 64 KB flash, 20 KB RAM. Ngôn ngữ C, HAL STM32F1 (CubeMX), như các Nucleo.
- **Trên board:**
  - LED PC13 **kích mức thấp**. `boards.json → leds[i].active_low: true` cho PC13: UI vẽ LED trên board sáng khi chân ở mức 0; bộ chấm vẫn so mức chân như cũ.
  - không có nút người dùng;
  - USART1 PA9/PA10 là cổng Serial mặc định (không có ST-LINK VCP).
- **Đấu dây mặc định** (`boards.json → wiring`):
  - `leds: ["PC13"]`, `buttons: []`, `adc: ["PA0", "PA1"]`;
  - I2C1 PB6/PB7 (alt PB8/PB9);
  - buzzer PB0 (TIM3_CH3), servo PA8 (TIM1_CH1);
  - `serial: 1`.
- **Layout 3D** (`boards.json → layout`, mục 17):
  - 2 hàng 20 chân, bước 2,54 mm, thân 53 × 22,8 mm;
  - thứ tự chân theo Blue Pill phổ biến:
    - hàng trên: `B12 B13 B14 B15 A8 A9 A10 A11 A12 A15 B3 B4 B5 B6 B7 B8 B9 5V GND 3V3`;
    - hàng dưới: `VB C13 C14 C15 A0 A1 A2 A3 A4 A5 A6 A7 B0 B1 B10 B11 R 3V3 GND GND`;
  - `C14`/`C15` (thạch anh 32 kHz) và `R` là chân dành riêng.
- **Engine:**
  - **Mô phỏng nhanh:** shim HAL F1 gồm:
    - GPIO CRL/CRH qua `GPIO_InitTypeDef` không có `Alternate`;
    - AFIO remap;
    - RCC PLLMUL;
    - ADC F1 + `HAL_ADCEx_Calibration_Start`;
    - TIM, I2C, UART.
  - **Renode:** platform `stm32f103` có sẵn trong Renode 1.17, nhưng **cần tải STM32CubeF1 (HAL + CMSIS)** để build firmware thật. Phải hỏi người dùng trước khi tải. Chưa tải thì engine Renode của board này `available: false`, có lý do rõ ràng.
- **Ví dụ:** `examples/bluepill_f103/01_blink_uart.c`, `02_pir_relay_ldr.c`.

### 20.5 Ví dụ và lab (Claude)
- **Ví dụ `08_smart_home`** cho `nucleo_f446re` (.c) và `esp32_arduino` (.ino):
  - PIR phát hiện người **và** LDR báo tối (< 100 lux) → relay đèn bật 5 giây; phát hiện lại thì kéo dài;
  - MQ-2 > 1000 ppm → còi kêu, LCD 2004 hàng 3 hiện "CANH BAO GAS";
  - LCD 2004: hàng 0 là giờ từ DS1307, hàng 1 độ sáng, hàng 2 trạng thái đèn;
  - in trạng thái ra Serial.
- **Lab `lab08_smart_home`** (`nucleo_f446re`, `nucleo_f411re`):
  - chấm các ý trên bằng các bước `btn`/`adc`/`rtc`/`expect` hiện có (`expect` LCD dùng được hàng 2, 3);
  - lời giải 10/10, có 2 bài sai cho điểm thấp hơn rõ ràng;
  - chỉ Nucleo vì `lab.json → wiring` là **một** đấu dây chung cho mọi board của lab (15.8); chân STM32 và ESP32 khác nhau. Bản ESP32 là ví dụ `esp32_arduino/08_smart_home` (chạy cả Mô phỏng nhanh lẫn QEMU).

### 20.6 Bridge (Codex)
- **Không có loại tin mới.** Việc của bridge:
  - **Bỏ mọi số cứng** về số nút/kênh ADC (`N_BTN`, `N_ADC`, `range(2)`…). Đọc giới hạn từ runtime (`LIMITS` qua `project.parts()` hoặc API runtime tương đương), để `buttons` 8 và `adc` 4 qua được ở cả ba chỗ: Run, cache giá trị lúc dừng (16.6), luật `lab.json`.
  - Tin `lcd` 4 hàng chuyển qua và được cache nguyên vẹn.
  - **Test Run/chấm** với board `bluepill_f103` (Mô phỏng nhanh) và với dự án dùng 11 part mới.
  - `engines()` mới (feature `lcd2004`, `ds1307`; Renode của Blue Pill có thể `available: false`): bridge chỉ chuyển tiếp.

### 20.7 UI (Gemini)
- **Danh mục:**
  - 11 part mới vào thư viện theo nhóm: Cảm biến số, Cảm biến analog, Đầu ra, Màn hình, Thời gian;
  - đếm giới hạn theo `key`.
- **Hình 2D/3D thật cho từng part mới:**
  - theo kích thước module phổ biến, dựng bằng code như các part cũ; `.glb` tùy chọn như 17.4b;
  - part mới **thay** mục chỉ hình cùng loại trong thư viện: `pir_hcsr501`, `mq2`, `soil_moisture`, `relay_1ch`, `bluepill_f103` không còn trong nhóm "chưa mô phỏng";
  - registry vẫn giữ `ref` cũ để cảnh cũ mở được.
- **Điều khiển:**
  - cảm biến số:
    - nút bật/tắt "phát hiện" theo `detect`;
    - trong 3D, click lên module cũng bật/tắt;
    - đèn báo trên module sáng khi phát hiện;
  - cảm biến analog: thanh trượt theo `analog` (đơn vị thật), hiện kèm giá trị ADC nhỏ bên cạnh;
  - relay: vẽ trạng thái đóng/mở (LED báo, tiếp điểm) theo `active_level`;
  - LCD 2004: màn 4 × 20 trong bảng và trên cảnh 3D;
  - DS1307: dùng chung widget giờ của DS3231.
- **Board `bluepill_f103`:** hình 3D từ `layout`, header 2 × 20, LED PC13 sáng khi chân ở mức 0 (`active_low`).
- Giá trị đặt lúc dừng (16.6), Undo/Redo và lưu/mở giữ đúng như với part cũ.

### 20.8 Tiêu chí đóng F5 đợt 1 (nghiệm thu bằng chuột thật)
1. **Nhà thông minh trên tấm fomex** (`nucleo_f446re`, ví dụ `08_smart_home`):
   - **Dựng:** lấy PIR, LDR, MQ-2, relay, LCD 2004, DS1307, còi từ thư viện; nối dây bằng click chân 3D; gắn lên tấm.
   - **Run:**
     - click PIR + kéo LDR xuống tối → relay đóng, LCD hàng 2 đổi; sau 5 s relay mở;
     - kéo MQ-2 lên 2000 ppm → còi kêu, LCD hiện "CANH BAO GAS";
     - đặt giờ DS1307 → hàng 0 hiện đúng giờ.
2. **Cùng dự án trên `esp32_arduino`** (Mô phỏng nhanh + QEMU): LCD 2004 và DS1307 chạy bằng thư viện Arduino thật (`LiquidCrystal_I2C` 20×4, `RTClib` với `RTC_DS1307`).
3. **Robot dò line đơn giản** (`esp32_arduino` hoặc F446): 2 cảm biến `line` + 2 `relay` (thay motor). Bật/tắt vạch thì relay đổi theo đúng logic.
4. **Blue Pill:**
   - `01_blink_uart` chạy Mô phỏng nhanh: LED PC13 nhấp nháy đúng nghĩa kích mức thấp, Serial ra USART1;
   - `02_pir_relay_ldr` chạy;
   - nếu đã tải CubeF1 thì cả hai cũng chạy trên Renode.
5. **Lab08:** lời giải 10/10 trên Mô phỏng nhanh (F446, F411) và trên Renode; bài sai điểm thấp hơn.
6. **Giới hạn:**
   - 8 cảm biến số/nút và 4 kênh analog cùng lúc chạy đúng;
   - part thứ 9 bị chặn, lý do lấy từ `max`;
   - 1602 + 2004 cùng lúc bị báo lỗi; DS1307 + DS3231 cùng lúc bị báo lỗi.
7. **Tương thích:** dự án và lab trước F5 mở, Run, chấm như cũ; `vhal.json` cũ không đổi một byte.
8. **Hồi quy:** đều xanh:
   - nghiệm thu F1–F4 và test của Gemini;
   - `ui_check`, các `check_*`;
   - `pytest bridge/tests`.

## 21. Giai đoạn F6 — Linh kiện mô phỏng thật, đợt 2: động cơ, bàn phím, encoder, 74HC595 (lộ trình: `coordination/ROADMAP.md`; nền: mục 13, 15, 20)

### 21.1 Tổng quan
- **Đợt 2 (F6):** 5 linh kiện:
  - `motor`: động cơ DC qua 1 kênh L298N;
  - `stepper`: động cơ bước 28BYJ-48 qua ULN2003;
  - `sr595`: IC 74HC595 nối 8 LED;
  - `encoder`: encoder xoay KY-040 (có nút nhấn);
  - `keypad`: bàn phím ma trận 4×4.
- **Khác đợt 1:** nhóm này **không** dùng lại được nút/ADC/LED. Firmware phát hoặc đọc **chuỗi mức chân theo thời gian**:
  - thứ tự pha của động cơ bước;
  - dịch bit vào 74HC595;
  - quét hàng/cột bàn phím;
  - hai xung vuông lệch pha của encoder.
- **Nguyên tắc:**
  - Mỗi linh kiện là một **mô hình mức chân** viết **một lần** bằng C trong `src/vhal_devices.c`. Mô phỏng nhanh và agent QEMU dùng chung, như TM1637/DHT hiện nay. Renode dùng bản port Python trong `vhal_renode.py`.
  - Firmware dùng GPIO/PWM bình thường, không có API riêng. Code chạy được trên board thật thì chạy được ở đây.
- **Để đợt sau:**
  - IR remote: thư viện IRremote dùng timer/RMT phần cứng;
  - nhóm SPI (BME280, MPU6050, MAX7219, ILI9341, RC522).

### 21.2 Danh mục `version` 3 và đấu dây
- `PARTS_VERSION = 3`. 25 part cũ giữ nguyên. Thêm 5 part, mỗi part một **khóa mới** trong `WIRING_KEYS`:

| type | Tên | key / shape | Chân (`role`: `need`) | max |
| --- | --- | --- | --- | --- |
| `motor` | Động cơ DC + L298N (1 kênh) | `motors` / list | `in1`: out, `in2`: out, `en`: pwm (tùy chọn), VCC 5V, GND | 2 |
| `stepper` | Động cơ bước 28BYJ-48 + ULN2003 | `steppers` / list | `in1`..`in4`: out, VCC 5V, GND | 2 |
| `sr595` | IC 74HC595 + 8 LED | `sr595` / list | `ds`: out, `shcp`: out, `stcp`: out, VCC, GND | 2 |
| `encoder` | Encoder xoay KY-040 | `encoders` / list | `clk`: in, `dt`: in, `sw`: in (tùy chọn), VCC, GND | 2 |
| `keypad` | Bàn phím 4×4 | `keypad` / single | `r1`..`r4`: out, `c1`..`c4`: in | 1 |

- **Dạng `vhal.json`:**
  - `"motors": [{"in1": "PB4", "in2": "PB5", "en": "PA8"}]` — `en` để trống nghĩa là jumper ENA cắm sẵn (luôn bật, tốc độ 100 %);
  - `"steppers": [{"in1": "PB12", "in2": "PB13", "in3": "PB14", "in4": "PB15"}]`;
  - `"sr595": [{"ds": "PA7", "shcp": "PA5", "stcp": "PA4"}]`;
  - `"encoders": [{"clk": "PA0", "dt": "PA1", "sw": "PA4"}]` — `sw` tùy chọn;
  - `"keypad": {"rows": ["PB0", "PB1", "PB2", "PB10"], "cols": ["PC0", "PC1", "PC2", "PC3"]}`.
- **Mặc định board** (`boards.json → wiring`): không có 5 khóa này. Dự án cũ không đổi gì, `vhal.json` cũ giữ nguyên từng byte.
- `check_wiring`: luật chân 13.5 như cũ. Chân `en` phải có `pwm`, sai thì chỉ cảnh báo (như servo).

### 21.3 Mô hình và tin (Claude)
Đơn vị thời gian là µs của firmware. Đồng hồ ảo (chấm bài) cho kết quả tất định.

- **`motor`:**
  - chiều quay: `in1 = 1, in2 = 0` → `dir: 1`; `0, 1` → `dir: -1`; bằng nhau → `dir: 0`, trong đó `brake: true` nếu cả hai bằng 1;
  - tốc độ `duty` 0..255: theo PWM trên `en`; `en` là GPIO mức 1 hoặc không nối thì 255;
  - tin ra khi đổi: `{"type": "motor", "id": i, "dir": 1, "duty": 200, "brake": false}`.
- **`stepper`:**
  - 4 cuộn, nhận cả **full-step** (1 hoặc 2 cuộn) lẫn **half-step**;
  - mỗi lần mẫu cuộn chuyển sang mẫu kề trong vòng 8 pha thì `pos` ±1 nửa bước; mẫu nhảy cóc hoặc lạ thì bỏ qua, không đếm;
  - 28BYJ-48 = **4096 nửa bước / vòng**;
  - mẫu cuộn chỉ được chốt khi **đứng yên ≥ 200 µs**: code và thư viện ghi lần lượt từng chân nên giữa hai bước có mẫu "ghi dở", còn bước thật cách nhau ≥ 1 ms;
  - quy ước rôto lúc bật nằm ở pha IN1 (`pos` 0). Lần cấp điện đầu nhảy về pha gần nhất (±3 nửa bước), như motor thật. Bảng half-step bắt đầu từ IN1 ra đúng số bước; thư viện `Stepper` bắt đầu ở pha khác nên lệch ~1 nửa bước;
  - tin ra: `{"type": "stepper", "id": i, "pos": 1024, "deg": 90.0}`, tối đa mỗi 20 ms một tin, và luôn gửi tin cuối khi dừng.
- **`sr595`:**
  - cạnh lên `shcp` dịch `ds` vào thanh ghi dịch (bit vào đầu tiên ra Q7 sau 8 lần dịch);
  - cạnh lên `stcp` chép sang chốt ra;
  - tin ra: `{"type": "sr595", "id": i, "q": 165}` (Q0 = bit 0).
  - Nối chuỗi nhiều IC: đợt sau.
- **`encoder`:**
  - tin vào `{"type": "encoder", "id": i, "steps": 3}` (âm = ngược chiều kim đồng hồ): mỗi nấc phát một chu kỳ cầu phương đầy đủ trên `clk`/`dt`, 4 cạnh cách nhau **2 ms**;
  - KY-040 thật: quay **theo chiều kim đồng hồ thì `clk` đổi mức trước `dt`**. Lúc nghỉ cả hai ở mức 1 (module có trở kéo lên);
  - nhiều tin liên tiếp thì xếp hàng, không chồng lên nhau;
  - nút: `{"type": "encoder", "id": i, "sw": 1}` (1 = đang nhấn, chân `sw` xuống mức 0).
- **`keypad`:**
  - tin vào `{"type": "keypad", "key": "5", "state": 1}`. Phím theo bố cục `1 2 3 A / 4 5 6 B / 7 8 9 C / * 0 # D`; nhấn nhiều phím cùng lúc được;
  - khi firmware đọc cột `cN`: mức 0 nếu có phím đang nhấn ở `(rM, cN)` mà hàng `rM` đang xuất mức 0, ngược lại mức 1 (pull-up). Đúng kiểu quét của thư viện `Keypad`;
  - hàng không xuất (input/Hi-Z) thì không kéo cột.
- **Engine:**
  - Mô phỏng nhanh: đủ cả 5. QEMU (ESP32, agent): đủ cả 5. Renode (STM32): đủ cả 5.
  - Renode, lưu ý EXTI: `platforms/cpus/stm32f4.repl` nối một số chân GPIO sang timer (`N -> timerX@...`, ví dụ PA0, PA1, PA5..PA11, PB0, PB1, PB3..PB11). Nối kiểu này thay mất đường `exti@N`, nên `OnGPIO` trên cổng **không** tới EXTI. `renode_runner.exti_rerouted()` đọc repl để tìm các chân đó; mức vào trên chân ấy (nút, encoder) được đẩy thêm thẳng vào `sysbus.exti`. Chân thường thì không đẩy thêm, để khỏi kích hai lần. Lỗi này có từ trước F6 (nút D2 PA10 của Nucleo cũng dính) và có test hồi quy trong `check_emu --only f6`.
  - `features` thêm `motor`, `stepper`, `sr595`, `encoder`, `keypad`.
- **Thư viện Arduino thật** (Claude tải, nhỏ): `Stepper` (arduino-libraries) và `Keypad` (Mark Stanley / Alexander Brevig), nhận tự động qua `#include` như 13.7.

### 21.4 Chấm bài (Codex, theo runtime)
- **Bước mới** trong `scenario.json`:
  - `{"encoder": 0, "steps": 3}`;
  - `{"encoder_sw": 0, "state": 1}`;
  - `{"key": "5", "ms": 150}` — nhấn rồi thả sau `ms`;
  - `{"key": "5", "state": 1}` — giữ.
- **Điều kiện mới:**
  - `{"motor": 0, "dir": 1, "min": 100, "max": 255}` (`min`/`max` là duty, tùy chọn);
  - `{"stepper": 0, "min": 1000, "max": 1050}` (pos, nửa bước);
  - `{"sr595": 0, "is": 165}`.
- `initial`: thêm `keypad` (danh sách phím đang giữ). Encoder bắt đầu ở nghỉ.
- Bridge chuyển tiếp và cache tin mới như tin cũ (16.6). Giới hạn id lấy từ runtime (`project.parts()` / `LIMITS`), không viết cứng.

### 21.5 Ví dụ và lab (Claude)
- **Ví dụ:**
  - `09_conveyor` cho `nucleo_f446re` và `esp32_arduino`: băng tải. Encoder chỉnh tốc độ motor (PWM `en`); nút encoder đảo chiều; bàn phím nhập số bước cho stepper rồi bấm `#` để chạy; 74HC595 hiện 8 LED tiến độ;
  - `esp32_arduino/10_stepper_keypad_lib.ino`: dùng thư viện `Stepper` + `Keypad` thật.
- **Lab `lab09_door_lock`** (Nucleo F446/F411): khóa cửa bằng mật mã.
  - Bàn phím nhập 4 số, `#` để xác nhận. Đúng mật mã `1234` thì stepper quay 90° (1024 nửa bước) để mở, 3 giây sau quay về.
  - Sai thì 74HC595 nháy cả 8 LED 3 lần. Sai 3 lần liên tiếp thì khóa 10 giây.
  - Encoder chỉnh thời gian mở 1–9 s.
  - Lời giải 10/10, có ít nhất 2 bài sai.
  - Ghi chú: `HAL_Delay(2)` chờ 3 ms (HAL cộng 1 tick), nên 1024 nửa bước mất khoảng 3,1 s. Kịch bản cho mỗi lần quay 4,5 s.

### 21.6 UI (Gemini)
- **Hình 2D/3D** cho 5 part, theo kích thước module thật:
  - L298N tản nhiệt đỏ + động cơ DC vàng có trục quay;
  - 28BYJ-48 + bo ULN2003 có 4 LED pha;
  - 74HC595 DIP-16 + dãy 8 LED;
  - KY-040 có núm vặn;
  - keypad màng 4×4.
- **Hiển thị theo tin ra:**
  - motor: trục quay đúng chiều, tốc độ tỉ lệ `duty`, phanh thì đứng;
  - stepper: trục quay đúng góc `deg` (hiệu ứng mượt ≤ 150 ms như servo), 4 LED pha trên ULN2003;
  - sr595: 8 LED theo `q`.
- **Điều khiển:**
  - encoder: **kéo/lăn chuột trên núm 3D** hoặc nút ◀ ▶ (mỗi nấc gửi `steps: ±1`), click núm = nhấn `sw`;
  - keypad: click phím trên 3D hoặc trên bảng 4×4, nhấn giữ được; phím máy tính `0-9 A-D * #` khi đang trỏ vào keypad.
- Thẻ thông tin linh kiện (`partinfo.js`) cho 5 part mới, có code mẫu HAL + Arduino (`Stepper`, `Keypad`).
- Giá trị đặt lúc dừng (16.6): không áp dụng cho encoder và keypad, vì đó là sự kiện chứ không phải giá trị.

### 21.7 Tiêu chí đóng F6 (nghiệm thu bằng chuột thật)
1. **Băng tải trên tấm fomex** (F446, `09_conveyor`):
   - **Dựng:** lấy 5 part từ thư viện, nối dây bằng click chân 3D, gắn lên tấm.
   - **Run:**
     - lăn encoder 5 nấc → motor quay nhanh dần (duty tăng), trục 3D quay;
     - click nút encoder → đổi chiều;
     - bấm phím `5`, `1`, `2`, `#` → stepper quay đúng 512 nửa bước (45°), trục 3D theo;
     - 8 LED của 74HC595 sáng dần theo tiến độ.
2. **ESP32** `09_conveyor` và `10_stepper_keypad_lib` (thư viện thật) chạy ở Mô phỏng nhanh **và** QEMU.
3. **Renode:** `09_conveyor` F446 chạy đủ 5 linh kiện; firmware thật.
4. **Lab09:** lời giải 10/10 trên Mô phỏng nhanh và Renode; bài sai điểm thấp hơn.
5. **Đúng điện:**
   - stepper chạy full-step 2 cuộn và half-step đều ra 4096 nửa bước/vòng;
   - encoder quay theo chiều kim đồng hồ thì code đếm `clk` trước `dt` ra số dương;
   - keypad giữ 2 phím cùng hàng → đọc được cả hai.
6. **Tương thích:** dự án/lab trước F6 chạy và chấm như cũ; `vhal.json` cũ không đổi.
7. **Hồi quy:** nghiệm thu F1–F5, test của Gemini, `ui_check`, `check_*`, `pytest bridge/tests` đều xanh.

## 22. Giai đoạn F7 — Giao diện "bàn trống": kéo linh kiện theo nhóm, cấu hình bằng click/chuột phải (lộ trình: `coordination/ROADMAP.md`; nền: mục 16–21)

### 22.1 Mục tiêu
Mở tool lên là một **mặt bàn trống**, không có board, không có bài lab. Người dùng tự dựng mạch:
1. chọn linh kiện trong **bảng bên trái, chia theo nhóm** (STM32, ESP32, cảm biến, màn hình…);
2. **cầm và kéo** vào bàn, thả lên bàn, lên tấm fomex hoặc lên vật khác;
3. **click** để chọn và xem/cấu hình ở bảng bên phải; **chuột phải** để mở menu (cấu hình, nối dây, viết code, xóa…);
4. nối dây, viết code, Run; kéo các vật để sắp xếp lại bất cứ lúc nào.

Lab và ví dụ không còn là luồng chính: chúng nằm trong menu "Mẫu & bài tập". Định dạng dữ liệu (`vhal.json`, `scene.json`, zip dự án) **không đổi**; F7 chỉ đổi giao diện, cộng một trường danh mục ở runtime (22.2).

### 22.2 Danh mục có nhóm (Claude, xong 2026-11-23)
- `GET /api/parts` (runtime `project.parts()`) thêm:
  - `categories`: `{"input": "Nút, núm, bàn phím", "sensor": "Cảm biến", "display": "Đèn và màn hình", "actuator": "Động cơ, còi, relay", "module": "Module khác"}`;
  - mỗi part có `category` là một khóa trong `categories`.
  - Trường thêm vào; `version` vẫn là 3.
- Board nhóm theo `family` của `boards.json`: `stm32*` → "STM32", `esp32` → "ESP32", `generic` → "Khác".
  - `esp32_arduino` và `esp32_idf` là **một** mục "ESP32 DevKitC" trong bảng; ngôn ngữ (Arduino / ESP-IDF) chọn ở bảng cấu hình của board.
- Vật liệu (tấm, thanh, khối) và linh kiện chỉ hình: UI tự nhóm (`visualparts.js`), không cần runtime.

### 22.3 Bố cục (Gemini)
Một màn hình cố định, không cuộn cả trang; tối thiểu 1280×720.
- **Thanh trên:**
  - Mới / Mở / Lưu / Xuất zip; Undo / Redo;
  - Run / Stop + chọn engine (Mô phỏng nhanh / Firmware thật) + huy hiệu trạng thái;
  - menu **"Mẫu & bài tập"** (ví dụ và lab cũ).
- **Trái — bảng linh kiện:**
  - ô tìm kiếm lọc mọi nhóm;
  - nhóm gập/mở theo thứ tự:
    1. **Vi điều khiển:** STM32, ESP32 (Khác nếu có);
    2. 5 nhóm `categories`;
    3. **Vật liệu & khung;**
    4. **Chỉ hình (chưa mô phỏng).**
  - Mỗi mục có hình nhỏ, tên, nhãn "mô phỏng" / "chỉ hình";
  - đủ `max` thì mục mờ, tooltip "Đã đủ N (tối đa)".
- **Giữa — mặt bàn:** 3D mặc định, nút chuyển 2D; chiếm phần lớn màn hình.
- **Phải — bảng thuộc tính** (hiện khi đang chọn một vật):
  - tên;
  - các `props` của danh mục;
  - danh sách chân, mỗi chân một ô chọn chân board;
  - gắn / gỡ, xoay, xóa;
  - khi đang Run: điều khiển/giá trị của linh kiện đó (nhiệt độ DHT, khoảng cách HC-SR04, nút giữ…).
- **Dưới — dock gập được, có tab:**
  - **Code** (cây file + editor);
  - **Serial**;
  - **Đấu dây** (bảng tổng);
  - **Bài tập** (chỉ hiện khi mở một lab);
  - **Bảng mạch** (widget board ảo cũ).

### 22.4 Thao tác (Gemini)
- **Khởi động:**
  - bàn trống, không board;
  - lớp gợi ý giữa bàn: "Kéo một board từ bảng bên trái vào bàn để bắt đầu";
  - Run mờ với tooltip đó;
  - "Mở gần đây" nằm trong menu Mở, **không** tự mở dự án cũ.
- **Kéo thả:**
  - nhấn giữ một mục trong bảng rồi kéo vào bàn: bóng mờ của vật bám theo con trỏ trên bề mặt dưới chuột (bàn, tấm, khối);
  - thả thì đặt và gắn lên bề mặt đó, theo luật gắn F4;
  - Esc hoặc thả ra ngoài bàn thì hủy;
  - **click** (không kéo) một mục thì thêm vào chỗ trống gần giữa tầm nhìn, không đè lên vật khác.
- **Một vi điều khiển mô phỏng mỗi dự án:**
  - kéo board đầu tiên vào thì board đó thành board của dự án, tạo code mẫu trống của board đó;
  - kéo board mô phỏng thứ hai thì hỏi: "Thay <A> bằng <B>?";
    - Đồng ý: thay board, giữ linh kiện; dây giữ theo tên chân nếu chân có trên board mới, dây không hợp lệ đánh dấu đỏ;
    - Hủy: không thêm;
  - board chỉ hình (Arduino, Raspberry Pi…) thì thêm thoải mái.
- **Chọn và menu:**
  - click chọn (viền sáng) và mở bảng thuộc tính; click chỗ trống thì bỏ chọn;
  - chuột phải lên **board:** Viết code · Ngôn ngữ (ESP32) · Run/Stop · Đấu dây · Thông tin · Xóa;
  - chuột phải lên **linh kiện:** Cấu hình · Nối dây · Thông tin (`partinfo`) · Nhân bản · Xoay 90° · Gắn lên… / Gỡ khỏi… · Xóa;
  - chuột phải lên **chỗ trống:** Dán · Thêm tấm fomex · Vừa khung · Nhìn từ trên;
  - double-click board thì mở tab Code.
- **Nối dây:**
  - click chân → click chân (như F2), hoặc chọn chân board trong bảng thuộc tính;
  - menu "Nối dây" trên linh kiện tô sáng các chân còn trống của nó và các chân board hợp lệ.
- **Sắp xếp:** kéo vật trên bàn (Shift 5 mm), R xoay, Delete xóa, Ctrl+Z/Y, Ctrl+C/V; như F2–F4.
- **Mẫu & bài tập:**
  - chọn một ví dụ thì dựng cảnh đủ board + linh kiện + dây (dùng `scene.json` nếu ví dụ có, không có thì tự xếp từ `vhal.json`) và mở code;
  - chọn một lab thì như ví dụ, thêm tab Bài tập.
  - Đang có dự án chưa lưu thì hỏi trước khi thay.

### 22.5 Tương thích (Gemini)
- Dự án/zip/`scene.json` cũ mở ra giống trước; `vhal.json` giữ nguyên từng byte nếu người dùng không sửa.
- **Giữ cho test:**
  - `window.__vhalScene3d` (`screenPos`, `motorDeg`, `stepperDeg`…);
  - dataset của widget (`.motor-unit`, `.stepper-unit`, `.sr595-unit`, `.encoder-unit`, `#keypad-module`…);
  - `#serial-output`, `#fw-status-badge`;
  - `#board-select`, `#example-select` vẫn có trong DOM và vẫn hoạt động, dù đã ẩn.
- Các bộ nghiệm thu F1–F6 (`coordination/f*_accept_*.py`) và `ui_check` được phép cần sửa nhỏ do bố cục mới (ví dụ phải mở dock trước khi click widget). Gemini liệt kê thay đổi trong báo cáo; Claude sửa script của mình. Hook không được mất.

### 22.6 Tiêu chí đóng F7 (nghiệm thu bằng chuột thật)
1. **Bàn trống:** mở trang thì không có board, không có lab; có gợi ý; Run mờ.
2. **Dựng từ đầu chỉ bằng chuột (F446):**
   - kéo board từ nhóm STM32;
   - kéo DHT22 (Cảm biến), LCD 1602 (Đèn và màn hình), nút nhấn (Nút…) vào bàn;
   - chuột phải → Cấu hình đổi loại DHT; nối dây bằng click chân;
   - double-click board → Code, dán code; Run (Mô phỏng nhanh);
   - LCD hiện nhiệt độ; đổi nhiệt độ ở bảng thuộc tính DHT thì LCD đổi theo.
3. **Tìm kiếm và nhóm:**
   - gõ "lcd" ra LCD 1602 + LCD 2004 (+ mục chỉ hình khớp);
   - mỗi part runtime nằm đúng nhóm `category`;
   - đủ `max` thì mờ.
4. **Kéo thả:** thả lên tấm fomex thì gắn lên tấm; Esc hủy; click mục thì thêm không đè.
5. **Board:**
   - kéo ESP32 khi đã có F446 thì hỏi thay; đồng ý thì linh kiện còn, dây chân không có đánh dấu;
   - ESP32 đổi ngôn ngữ Arduino ↔ ESP-IDF ở bảng thuộc tính.
6. **Sắp xếp và lưu:** kéo vật, xoay, Undo/Redo; Lưu → tải lại trang (bàn trống) → Mở gần đây → cảnh, dây và code giống hệt.
7. **Mẫu & bài tập:** mở `09_conveyor` thì cảnh đủ 5 part + dây và chạy được; mở lab09 thì chấm 10/10.
8. **Tương thích + hồi quy:** dự án cũ (zip E4 `06_pet_feeder`) mở giống trước; F1–F6 accept, test Gemini, `ui_check`, `check_*`, `pytest bridge/tests` đều xanh (chạy tuần tự).

## 23. Giai đoạn G1 — Nhiều board trong một dự án (lộ trình: `coordination/ROADMAP.md`; nền: mục 13, 16, 19, 22)

### 23.1 Mục tiêu và phạm vi
Người dùng muốn thử một sản phẩm có **nhiều vi điều khiển** (VD STM32 điều khiển chính + ESP32 tay cầm). G1 là nền dữ liệu:
- một dự án có **1–4 board mô phỏng**, mỗi board là một **node** có code, `vhal.json`, linh kiện, Serial, trạng thái Run riêng;
- các node **chạy song song**, Run/Stop từng node hoặc tất cả;
- **chưa** có dây giữa hai board. UART/GPIO giữa board là G2; I2C/SPI/CAN là G3; Wi-Fi/ESP-NOW là G4. `links` trong `system.json` (23.2) đã có chỗ nhưng G1 bỏ qua.

Không đổi:
- dự án **một board** (không có `system.json`) mở, chạy, lưu **y hệt từng byte** như F7;
- chấm bài chỉ trên một node;
- định dạng `vhal.json` của từng node giống 13.5.

### 23.2 `system.json` (Claude kiểm)
File ở gốc dự án. Chỉ có khi dự án có từ 2 board (hoặc người dùng giữ lại sau khi xóa bớt).
```json
{
  "schema_version": 1,
  "nodes": [
    {"id": "main",   "name": "Bộ điều khiển", "dir": ""},
    {"id": "esp32_1", "name": "Tay cầm",      "dir": "esp32_1"}
  ],
  "links": []
}
```
- `nodes`: 1–4 phần tử.
  - `id`: `[a-z][a-z0-9_]{0,15}`, duy nhất. Không đổi khi đổi tên hay đổi board.
  - `name`: tùy chọn, tối đa 40 ký tự.
  - `dir`: thư mục chứa dự án của node, tương đối so với gốc. Hoặc `""` (tối đa **một** node), hoặc **một** đoạn `[A-Za-z0-9_-]{1,32}` không trùng tên thư mục trong danh sách bỏ qua 13.2 (`Drivers`, `build`…). Hai node không cùng `dir`.
- **File thuộc node nào:** file nằm dưới `dir/` của node có `dir` khác rỗng thì thuộc node đó (bỏ tiền tố `dir/`). File còn lại thuộc node có `dir: ""`. Không có node `dir: ""` thì file còn lại bị bỏ qua, có cảnh báo (trừ `system.json`, `scene.json`, `README*.md`).
- Mỗi node là một dự án 13.2 đầy đủ: nhận diện board 13.4, `vhal.json` riêng 13.5. Node không nhận ra board là lỗi của node đó.
- `scene.json` chỉ có **một**, ở gốc. `scene.json` nằm trong thư mục của node bị bỏ qua, có cảnh báo.
- `links`: G1 chỉ nhận mảng. Mảng không rỗng thì cảnh báo "nối giữa board chưa hỗ trợ (G2)" và bỏ qua. **Từ G2: dây giữa board, xem 24.2.**
- Giới hạn 13.2 (300 file, 4 MB) tính cho **cả** dự án.
- `system.json` hỏng (JSON lỗi, sai kiểu, vi phạm luật trên) thì dự án lỗi, không Run được; UI báo lỗi và không ghi đè file cho tới khi người dùng đồng ý (như 16.4).

### 23.3 API runtime (Claude)
```python
sysinfo = project.system(files)            # files: {path: content} của CẢ dự án
nfiles  = project.node_files(files, "esp32_1")   # -> {path: content} của node, đã bỏ tiền tố dir
```
- `system(files)` → `{"ok": bool, "multi": bool, "nodes": [{"id", "name", "dir", "files": n, "board", "kind", "errors": [...]}], "links": [], "errors": [...], "warnings": [...]}`.
  - Không có `system.json`: `multi: false`, một node `{"id": "main", "dir": ""}` chứa mọi file. Mọi chỗ khác hiểu dự án cũ là node `main`.
  - `board`/`kind`/`errors` của node lấy từ `analyze(node_files)`.
- `node_files(files, node)`: node không tồn tại thì `ProjectError`.
- `analyze`/`plan` không đổi; gọi trên `node_files`.
- `check_scene(text, connections, nodes=None)`: `connections` có thể là `{node: [...]}`; `nodes` là danh sách id từ `system`.
- Danh sách bỏ qua 13.2: `system.json` được giữ như `vhal.json`, `scene.json` (runtime đã đổi; **UI phải đổi bộ lọc của `project.js` theo**, nếu không mở thư mục/zip sẽ mất `system.json`).
- Runtime **xong 2026-11-26** (`check_project` `t_g1` + `t_g1_native`).

### 23.4 `scene.json` schema 4
- Ghi `schema_version: 4` **chỉ khi** dự án có `system.json`. Dự án một board ghi 1–3 như trước, y hệt từng byte.
- `board` (object) thay bằng `boards` (mảng): `[{"node": "main", "pos": [...], "rot": 0, "attach": ...}, ...]`. Mỗi phần tử có đúng các trường của `board` ở schema 3, thêm `node`. Có `boards` thì không được có `board`.
- Mỗi instance có thêm `node`: **bắt buộc** khi `slot` hoặc `draft` khác `null`, tùy chọn khi linh kiện chưa nối gì. `slot` duy nhất **trong từng node** (hai node đều có `i2c.lcd1602` là hợp lệ).
- **Kiểm (`ok: false`):** `boards` không phải mảng hoặc phần tử sai; `node` trùng trong `boards`; `node` của board/instance không có trong `nodes` của `system.json`; có cả `board` lẫn `boards`; dùng `boards` hoặc `node` mà `schema_version` < 4; slot trùng trong cùng node.
- Runtime trước G1 gặp version 4 thì báo "phiên bản mới hơn" (đã có từ 16.4).

### 23.5 Bridge (Codex)
- **Node.** Mọi request liên quan đến dự án nhận thêm `node` (chuỗi, mặc định `"main"`).
  - Có `system.json` trong `files`: bridge lấy file của node bằng `project.node_files`, rồi làm như dự án một board. Node không có → 4xx rõ ràng.
  - Không có `system.json`: chỉ nhận `node` vắng hoặc `"main"`.
- **`POST /api/project/system`** `{"files": [...]}` → `{"ok": true, "system": project.system(...)}`. `POST /api/project/analyze` có `system.json` thì thêm `system` và `nodes: {id: {"analysis", "plan"}}`; `analysis`/`plan` ở gốc là của node đầu tiên (tương thích).
- **Runner theo node.** Mỗi node một runner. Run node A không dừng node B; Run lại A thì dừng A cũ trước (8.5 áp cho từng node). Tối đa 4 node chạy cùng lúc.
  - `POST /api/stop` `{"node": "a"}` dừng một node; không có `node` thì dừng **tất cả** (tương thích UI cũ).
  - **G1: tối đa một node chạy Firmware thật cùng lúc.** Node thứ hai xin `engine: emulator` → HTTP 409, `{"ok": false, "error": "Hiện chỉ một board chạy Firmware thật cùng lúc; board khác hãy dùng Mô phỏng nhanh"}`. Bỏ giới hạn này khi runtime kiểm xong nhiều QEMU/Renode song song.
  - Tắt server dừng mọi node, không sót tiến trình (8.7, Job Object).
- **`/ws`.**
  - Bridge → browser: **mọi** sự kiện của firmware và mọi `status` có thêm `"node": "<id>"`. Dự án một board: `"main"`. UI cũ bỏ qua trường lạ nên không vỡ.
  - Browser → bridge: input (`btn`, `adc`, `uart_rx`, `dht`, `weight`…) có thể có `node`; vắng = `"main"`; node lạ thì bỏ qua.
  - **Cache và replay input theo node** (8.3, 16.6 áp cho từng node). Đổi dự án hay xóa node thì xóa cache của node đó.
  - Frame đầu của kết nối: một `status` cho mỗi node đã biết (đang chạy hoặc có cache), mỗi frame có `node` và `input_state` của node đó. `input_state` broadcast sau input cũng có `node`.
- **Chấm bài:** `POST /api/grade` nhận `node`; chấm một node như cũ.

### 23.6 UI (Gemini)
- **Thêm board:** kéo board mô phỏng thứ hai vào bàn thì hỏi: **"Thêm <B> làm board thứ hai"** (mặc định) / **"Thay <A> bằng <B>"** (luật 22.4) / Hủy. Tối đa 4; đủ 4 thì mục board trong bảng mờ, tooltip "Đã đủ 4 board".
  - Khi thêm board thứ hai, dự án một board chuyển sang nhiều board trong **một** lệnh Undo: tạo `system.json` với node cũ `{"id": "main", "dir": ""}` (file cũ không phải dời đi), node mới có `id` = `dir` sinh từ họ board (`esp32_1`, `stm32_1`…), trong thư mục đó tạo `vhal.json` `{"board": …, "wiring": "default"}` và code mẫu trống của board.
  - Xóa bớt còn một board: giữ `system.json` một node (không tự dời file).
- **Mỗi board một node:**
  - nhãn tên node nổi trên board trong 3D/2D (đổi tên bằng bảng thuộc tính, ghi `name`);
  - chuột phải board: thêm **Run board này / Stop board này**, Đổi tên;
  - tab **Code**: cây file nhóm theo node; double-click board mở thư mục node đó;
  - tab **Đấu dây** và bảng thuộc tính theo node của vật đang chọn.
- **Linh kiện thuộc node:**
  - nối chân đầu tiên của linh kiện vào board nào thì linh kiện thuộc node đó (`instance.node`);
  - nối một chân khác của **cùng linh kiện** sang board khác thì từ chối, báo: "Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2.";
  - giới hạn `max` của danh mục tính theo từng node.
- **Run:** nút Run ở thanh trên chạy **tất cả** node (mỗi node một `POST /api/run`); Stop dừng tất cả. Huy hiệu trạng thái hiện từng node (VD `main: đang chạy · esp32_1: lỗi biên dịch`). Lỗi biên dịch hiện theo node.
- **Serial:** tab Serial có ô chọn node + mục "Tất cả" (mỗi dòng có tiền tố tên node). Gửi chữ thì gửi tới node đang chọn.
- **Sự kiện:** widget và hình 3D chỉ nhận sự kiện có `node` khớp node của chúng; điều khiển (thanh trượt DHT, nút…) gửi kèm `node`.
- **Lưu/zip:** đúng bố cục 23.2. Mở zip/thư mục có `system.json` thì dựng đủ các board.
- **Mẫu:** thêm vào "Mẫu & bài tập" ví dụ nhiều board của Claude (23.7) khi có.
- **Hook cho test:** `__vhalStore.nodes()` → `[{id, name, board, dir}]`; `__vhalScene3d.screenPos` nhận `{node, pin}` cho chân board; giữ mọi hook cũ (chân board không ghi node = node đầu tiên).

### 23.7 Ví dụ (Claude, xong 2026-11-26)
`c-runtime/examples_multi/01_two_boards/` (thư mục riêng: thư mục gốc `examples/` là ví dụ của board `generic`):
- `main` (gốc) = NUCLEO-F446RE + DHT22 ở PA0 + LCD 1602 ở I2C1 (PB8/PB9) hiện nhiệt độ/độ ẩm, Serial in mỗi giây;
- `esp32_1/` = ESP32 Arduino + nút GPIO4 + servo GPIO18 (nhấn nút thì servo 0° ↔ 90°).
- Có `system.json`, `scene.json` schema 4; hai board chạy độc lập. `check_project` `t_g1_native` build cả hai và chạy **cùng lúc**.
- **Bridge (Codex):** `GET /api/examples` thêm mỗi thư mục con của `examples_multi/` thành `{"name": "01_two_boards/", "board": null, "multi": true, "files": [...]}` (áp danh sách bỏ qua 13.2; đường dẫn giữ cả thư mục node, VD `esp32_1/esp32_1.ino`). UI cũ lọc ví dụ theo `board` nên không thấy mục này.

### 23.8 Tiêu chí đóng G1 (nghiệm thu bằng chuột thật)
1. **Thêm board:** bàn trống → kéo F446 → kéo ESP32 → chọn "Thêm làm board thứ hai" → có hai board, mỗi board nhãn tên; Undo về một board, Redo lại hai.
2. **Dựng hai mạch:** F446 + DHT22 + LCD; ESP32 + nút + servo; nối dây bằng click chân 3D; nối chân DHT sang ESP32 khi DHT đã nối F446 thì bị từ chối kèm thông báo.
3. **Chạy song song (Mô phỏng nhanh):** Run → cả hai chạy; LCD hiện nhiệt độ, đổi nhiệt độ DHT thì LCD đổi; nhấn nút ESP32 thì servo quay; DHT không ảnh hưởng ESP32 và ngược lại.
4. **Từng node:** Stop board ESP32 (chuột phải) thì F446 vẫn chạy; Run lại ESP32 thì cache input của ESP32 được replay.
5. **Serial:** "Tất cả" có dòng của cả hai board với tiền tố; chọn node thì gửi đúng node.
6. **Firmware thật:** F446 trên Renode + ESP32 Mô phỏng nhanh chạy cùng lúc; xin node thứ hai Firmware thật thì có thông báo 409 rõ ràng.
7. **Lưu/mở:** xuất zip có `system.json`, file F446 ở gốc, ESP32 trong `esp32_1/`, `scene.json` v4; tải lại trang → mở zip → cảnh, dây, code, tên node giống hệt. Mở ví dụ `01_two_boards` từ "Mẫu & bài tập" chạy được.
8. **Tương thích + hồi quy:** dự án một board (F7) lưu ra y hệt từng byte như trước G1, không có `system.json`; F1–F7 accept, test Gemini, `ui_check`, `check_*`, `pytest bridge/tests` đều xanh (chạy tuần tự).

## 24. Giai đoạn G2 — Nối board bằng dây: UART + GPIO + GND (lộ trình: `coordination/ROADMAP.md`; nền: mục 23)

### 24.1 Mục tiêu và phạm vi
Như ngoài đời: người dùng **chỉ nối dây giữa hai chân** của hai board (click chân board A → click chân board B). Hệ thống tự hiểu dây đó là gì:
- **UART:** chân TX của một UART đang dùng nối vào chân RX của UART bên kia → byte đi qua dây. Hai đầu lệch baud/khung thì **báo rõ nguyên nhân, không giao byte** (không giả ký tự rác).
- **GPIO:** một đầu là ngõ ra, đầu kia ngõ vào → mức logic đi qua dây, kích được ngắt (EXTI / `attachInterrupt`) như nút.
- **GND / nguồn:** dây GND–GND là mốc chung. Có dây tín hiệu mà không có GND chung → cảnh báo.

Phạm vi G2:
- chỉ **Mô phỏng nhanh** (native), thời gian thực. Node nào có dây tín hiệu sang board khác mà chạy Firmware thật → bridge trả lỗi rõ ràng (24.4). Firmware thật + dây để sau;
- không mô phỏng thời gian truyền theo baud (byte tới ngay, theo thứ tự); không mô phỏng điện áp (3,3 V/5 V là H1);
- I2C/SPI/CAN giữa board là G3; Wi-Fi/ESP-NOW là G4.

### 24.2 Dây trong `system.json` (Claude kiểm)
```json
"links": [
  {"id": "w1", "a": {"node": "main", "pin": "PA9"},  "b": {"node": "esp32_1", "pin": "GPIO16"}},
  {"id": "w2", "a": {"node": "esp32_1", "pin": "GPIO17"}, "b": {"node": "main", "pin": "PA10"}},
  {"id": "w3", "a": {"node": "main", "pin": "GND"},  "b": {"node": "esp32_1", "pin": "GND"}}
]
```
- `id`: `[A-Za-z0-9_-]{1,32}`, duy nhất; tối đa 32 dây.
- Mỗi đầu: `node` có trong `nodes`; `pin` là chân có trên board đó: chân tín hiệu trong `boards.json → pins`, hoặc chân nguồn (`GND`, `3V3`, `5V`, `VIN`) có trên header (`layout`). Hai đầu khác node (dây trong cùng board không thuộc G2).
- **Phân loại** (runtime trả trong `system().links[i].kind`):
  - `gnd`: GND–GND;
  - `power`: nguồn–nguồn cùng loại (3V3–3V3, 5V–5V); hai nguồn khác loại (3V3–5V) là **lỗi** "nối hai nguồn khác điện áp";
  - `signal`: chân tín hiệu–chân tín hiệu;
  - tín hiệu–nguồn hoặc GND–nguồn: **lỗi** ("chập: GND nối 5V", "chân PA9 nối thẳng vào 5V").
- **Lỗi khác** (`system().errors`, dự án không Run được): chân không có trên board; một chân tín hiệu có hơn một dây sang board khác; chân tín hiệu đang dùng cho linh kiện trong `vhal.json` của node đó ("PA9 đang nối LED0"); `id` trùng; quá 32 dây.
- **Cảnh báo** (`system().warnings`, vẫn Run): có dây `signal` giữa hai node mà không có dây `gnd` giữa chúng ("Thiếu dây GND chung giữa main và esp32_1: tín hiệu không có mốc điện áp chung, mạch thật có thể không chạy").
- Dây đi theo `system.json`; `scene.json` (schema 4) chỉ thêm cách vẽ dây giữa board: `"links": [{"id": "w1", "color": "#d33", "via": [[x, y]]}]`, giống `wires` (16.4).

### 24.3 Runtime (Claude)
- **`boards.json → uarts`** (mỗi board): UART và chân TX/RX có thể dùng, chân đầu là mặc định. STM32: theo AF của chip (VD F446 `USART1: tx [PA9, PB6], rx [PA10, PB7]`). ESP32: `UART0 tx GPIO1 rx GPIO3` (Serial Monitor), `UART1 tx GPIO10 rx GPIO9`, `UART2 tx GPIO17 rx GPIO16`; ESP32 gán lại chân bằng `Serial2.begin(baud, cfg, rx, tx)` / `uart_set_pin`.
- **Env dây của node** (ngoài `plan()`, vì `plan()` chỉ thấy file của một node): `system().nodes[i].env` hoặc `project.node_env(files, node)` → `{"VHAL_LINKS": "PA9:9,PA10:10,PB0:16", "VHAL_LINK_UARTS": "USART1:PA9:PA10"}` (`{}` khi node không có dây). `VHAL_LINKS` = `tên:mã chân` của mọi chân tín hiệu có dây; `VHAL_LINK_UARTS` = `UART:TX:RX` (STM32, chân chọn theo `uarts` khớp dây; ESP32 cũng có nhưng code gán lại được). Bridge **gộp vào `plan.env`** khi Run node đó.
- **Firmware → bridge** (chỉ phát cho chân/UART có trong `VHAL_LINKS`):
  - `{"type":"uart_cfg","port":"USART1","tx":"PA9","rx":"PA10","baud":115200,"frame":"8N1","ts":…}` mỗi lần UART được khởi tạo/cấu hình lại (HAL `UART_Init`; Arduino `SerialN.begin`; IDF `uart_param_config`/`uart_set_pin`). Chân: STM32 lấy từ `VHAL_LINK_UARTS` (chân của `uarts` có dây); ESP32 lấy từ code (`SerialN.begin(baud, cfg, rx, tx)` / `uart_set_pin`, không có thì mặc định UART1 TX10/RX9, UART2 TX17/RX16) — UART chỉ "có dây" khi một trong hai chân có trong `VHAL_LINKS`. `frame`: số bit dữ liệu + `N`/`E`/`O` + số bit dừng (STM32: độ dài từ trừ bit chẵn lẻ).
  - `{"type":"link_tx","port":"USART1","hex":"54...","ts":…}` byte UART gửi ra trên UART có chân TX trong `VHAL_LINKS` (gom theo lô như `uart_tx`, ≤ 256 byte/tin). UART đó **cũng** là Serial Monitor thì vẫn ra `uart_tx` như cũ.
  - `{"type":"pin","pin":"PA5","dir":"out","val":1,"ts":…}` khi chân có dây đổi chế độ hoặc mức (`dir`: `out` hoặc `in`; bản đầu chưa phát `od`/`af` — chân UART nhận biết qua `uart_cfg`).
- **Bridge → firmware:**
  - `{"type":"link_rx","port":"UART2","hex":"…"}`: byte vào bộ đệm RX của UART đó (1024 byte, tràn thì bỏ byte mới); kích `HAL_UART_RxCpltCallback`/IT/DMA, `Serial2.available()`, `uart_read_bytes` như UART Serial Monitor;
  - `{"type":"pin","pin":"GPIO4","val":1}`: mức đặt từ bên ngoài lên chân ngõ vào; đổi mức kích ngắt như nút (11.3).
- Mọi UART của chip giờ **dùng được** khi có dây (STM32 USART1–6/UART4–5/LPUART1; ESP32 UART1/UART2). UART không có dây và không phải Serial Monitor: như 15.3 (trả OK, không đi đâu).
- **Ví dụ** `examples_multi/02_uart_link/`: F446 đọc DHT22, gửi `T=25.0\n` qua USART1 (PA9/PA10) mỗi giây; ESP32 nhận ở `Serial2` (GPIO16/17), hiện lên Serial, quay servo khi > 30 °C, trả `ACK n\n`; F446 nhận ACK, đảo LED; thêm một dây GPIO: F446 PB0 (ngõ ra "báo động") → ESP32 GPIO27 (`attachInterrupt`). Có dây GND.

### 24.4 Bridge (Codex)
- **Bảng định tuyến** tính lại mỗi khi Run/Stop một node, nhận `uart_cfg`/`pin`, hoặc đổi dự án:
  - dây `signal` (A.pin ↔ B.pin): nếu A.pin là TX của UART `u` trên A (theo `uart_cfg` của A) và B.pin là RX của UART `v` trên B → **tuyến UART** A.u → B.v (chiều ngược tương tự). Hai dây TX→RX hai chiều là hai tuyến độc lập;
  - không phải UART: **tuyến GPIO**. Bên `dir: out`/`od` lái bên kia; bên nhận chỉ nhận nếu là `in`/`od`. Hai bên cùng `out` → trạng thái `conflict` ("hai ngõ ra nối nhau: chập khi mức khác nhau"), không chuyển mức.
- **Chuyển:**
  - `link_tx` của A.u → `link_rx` tới B.v, **chỉ khi** baud và `frame` hai đầu khớp. Lệch → không giao, trạng thái `baud_mismatch` với câu rõ ràng ("main USART1 115200 8N1 ≠ esp32_1 UART2 9600 8N1: mạch thật sẽ nhận sai ký tự").
  - `pin` out của A → `pin` tới B.pin (chỉ khi mức đổi). Node nhận chưa chạy: lưu và replay khi `ready` (như 8.3, theo node).
  - Bên nhận chưa chạy: byte UART bỏ đi (như dây thật), đếm vào `dropped`.
- **Trạng thái gửi UI:** `{"type":"link_status","links":[{"id":"w1","kind":"uart","state":"ok|idle|baud_mismatch|conflict|no_gnd|stopped","from":{"node","port","pin"},"to":{…},"baud":[115200,115200],"bytes":123,"dropped":0,"message":"…"}]}` broadcast khi đổi, tối đa 5 lần/giây (bộ đếm byte).
- **Firmware thật:** node có dây `signal` sang board khác mà xin `engine: emulator` → HTTP 409 `{"ok": false, "error": "Dây nối giữa các board hiện chỉ chạy ở Mô phỏng nhanh"}` (G1 giữ nguyên cho node không có dây).
- `GET /api/boards` chuyển nguyên `uarts`.

### 24.5 UI (Gemini)
- **Nối dây giữa board:** click chân board A rồi click chân board B (khác node) → tạo dây trong `system.json → links` (một lệnh Undo). Thay cho câu từ chối của G1 **khi cả hai đầu là chân board**; linh kiện nối sang board khác vẫn bị từ chối như 23.6.
  - Chân nguồn (GND/3V3/5V) trên header click được để nối dây nguồn.
  - Lỗi từ runtime (`system().errors`) hiện ngay, dây lỗi màu đỏ; cảnh báo (thiếu GND) hiện ở thanh trạng thái và trên dây.
- **Vẽ:** dây giữa board là cáp nổi rõ (màu theo loại: GND đen, nguồn đỏ, tín hiệu theo màu chọn), có `via` như dây linh kiện; 2D cũng vẽ.
- **Thông tin dây** (click dây → bảng thuộc tính): hai đầu (node + chân + chức năng chân theo `uarts`, VD "PA9 · USART1 TX"), loại, và khi chạy: trạng thái từ `link_status` (OK / lệch baud kèm câu / chập / thiếu GND / số byte). Có nút Xóa dây.
- **Tab Đấu dây:** mục "Dây giữa các board" liệt kê mọi dây + trạng thái.
- **Serial:** dòng nhận từ board khác không cần hiện riêng (firmware tự in nếu muốn).
- **Hook:** `__vhalStore.links()`, `__vhalScene3d.screenPos({link: id})` (điểm giữa cáp).

### 24.6 Tiêu chí đóng G2 (nghiệm thu bằng chuột thật)
1. **Nối dây:** mở ví dụ hai board (không dây) hoặc dựng F446 + ESP32; click PA9 → GPIO16, GPIO17 → PA10, GND → GND, PB0 → GPIO27; `system.json` có 4 dây, loại đúng (`signal`×3, `gnd`); bảng thuộc tính dây ghi "PA9 · USART1 TX".
2. **UART hai chiều:** Run tất cả; Serial của esp32_1 hiện `T=25.0`; đổi nhiệt độ DHT của main → ESP32 nhận giá trị mới, servo quay khi > 30 °C; F446 nhận `ACK` và đảo LED (`link_status` `ok`, đếm byte tăng).
3. **Lệch baud:** sửa code ESP32 sang 9600 → Run lại esp32_1 → dây w1 báo lệch baud đúng câu, ESP32 không nhận byte nào; sửa lại 115200 → hết cảnh báo.
4. **GPIO:** F446 đổi PB0 → `attachInterrupt` trên ESP32 đếm đúng số cạnh.
5. **GND:** xóa dây GND → cảnh báo thiếu GND chung (vẫn chạy); Undo → hết cảnh báo.
6. **Lỗi đấu:** nối GND → 5V của board kia → báo lỗi chập, không Run được; nối PA5 (đang là LED0) → lỗi "đang nối LED0".
7. **Firmware thật:** đặt main sang Firmware thật khi có dây tín hiệu → thông báo 409 đúng câu 24.4.
8. **Lưu/mở + tương thích:** zip → tải lại → mở: dây, cách vẽ, trạng thái giống hệt; ví dụ `02_uart_link` mở từ menu chạy đúng mục 2; dự án G1 không dây và dự án một board không đổi; hồi quy F1–F7, G1 accept, `ui_check`, `check_*`, `pytest bridge/tests` xanh (tuần tự).

## 25. Giai đoạn G3 — Nối board bằng bus: I2C (master ↔ slave) + CAN (qua transceiver) (lộ trình: `coordination/ROADMAP.md`; nền: mục 23, 24)

### 25.1 Mục tiêu và phạm vi
Vẫn như ngoài đời: người dùng chỉ nối dây. Hệ thống hiểu bus và báo lỗi cấu hình bằng câu rõ ràng.
- **I2C giữa board:** nối SDA ↔ SDA, SCL ↔ SCL (+ GND) giữa hai board. Một board là **master**, các board kia là **slave** có địa chỉ 7 bit do code đặt (`Wire.begin(0x42)`, `hi2c.Init.OwnAddress1` + `HAL_I2C_EnableListen_IT`/`HAL_I2C_Slave_*_IT`, IDF `I2C_MODE_SLAVE`). Master ghi/đọc slave như một thiết bị I2C thật: không board nào có địa chỉ đó → **NACK** (HAL trả `HAL_ERROR` + `HAL_I2C_ERROR_AF`, `endTransmission()` trả 2). Linh kiện I2C có sẵn trên bus của master (LCD, OLED…) vẫn chạy như cũ và được ưu tiên.
- **CAN:** mỗi board cần một **module transceiver CAN** (linh kiện mới `can_xcvr`: SN65HVD230 3,3 V hoặc TJA1050 5 V) nối với chân CAN TX/RX của chip. Bus là dây **CANH ↔ CANH, CANL ↔ CANL** giữa các transceiver (2–4 board). Khung CAN gửi ra đến mọi board trên bus có **cùng bitrate**; bộ lọc của chip được áp dụng (bxCAN filter bank, TWAI acceptance filter). Lệch bitrate → báo rõ, không giao. Gửi mà không board nào nhận (ACK) → lỗi ACK như chip thật.
- Chip: STM32 bxCAN (F446 CAN1/CAN2, L476 CAN1, F103 CAN); **F411 không có CAN** → lỗi. ESP32 TWAI: API IDF `driver/twai.h` (dùng được cả trong Arduino) và thư viện Arduino `CAN.h` (sandeepmistry, phổ biến với sinh viên).
- Chỉ **Mô phỏng nhanh** (native), như G2. Node có dây I2C/CAN sang board khác mà xin Firmware thật → 409 như 24.4.
- Không mô phỏng: thời gian bit, clock stretching, arbitration I2C (một master trên một bus), error frame chi tiết khi lệch bitrate, điện áp (H1). **SPI giữa board để sau** (không có trong nhu cầu người dùng 2026-11-26).

### 25.2 Dây trong `system.json` (Claude kiểm)
- Dây I2C là dây chân–chân như 24.2 (`kind: "signal"`). Runtime biết vai trò SDA/SCL của chân từ `boards.json → i2cs` (STM32) và `vhal.json → wiring.i2c.sda/scl` (ESP32; code đổi chân được):
  - SDA nối SCL (biết vai trò cả hai đầu và ít nhất một đầu đang là bus I2C trong `vhal.json`) → **lỗi** `dây 'w5': SDA nối SCL (main PB9 SDA ↔ esp32_1 GPIO22 SCL) — đổi hai dây`;
  - chân SDA/SCL được nối tới nhiều board (bus 3–4 board) nếu mọi dây đều nối chân cùng vai trò;
  - chân bus I2C của node (đang có LCD/OLED trong `vhal.json`) **được** nối sang board khác nếu đầu kia là chân **cùng vai trò** (chung bus). Đây là ngoại lệ của luật "chân đang dùng cho linh kiện" ở 24.2.
- **Đầu dây là chân linh kiện** (mới, chỉ cho transceiver CAN): `{"node": "main", "part": "can.0", "pin": "CANH"}`. `part` là slot trong `vhal.json` của node đó (`wiring.can[i]` → `can.i`), `pin` ∈ `CANH`, `CANL`. Đầu kia cũng phải là `CANH`/`CANL` của transceiver ở node khác.
  - `kind: "can"`: CANH–CANH hoặc CANL–CANL;
  - **lỗi**: CANH–CANL (`dây 'w7': CANH nối CANL — bus CAN sẽ không chạy`); CANH/CANL nối chân board hoặc nguồn; slot không có (`main không có can.1`);
  - **cảnh báo**: hai node có dây CANH mà không có CANL (hoặc ngược lại) giữa chúng (`Bus CAN giữa main và esp32_1 thiếu dây CANL: CAN là tín hiệu vi sai, cần đủ hai dây`); thiếu GND chung như 24.2 (áp cho cả dây `can`).
- `vhal.json → wiring.can`: `[{"tx": "PA12", "rx": "PA11", "chip": "sn65hvd230"}]` (STM32 tối đa 2, ESP32 1). Chân `tx`/`rx` phải là cặp chân CAN của cùng một bộ CAN theo `boards.json → cans` (STM32; lỗi `CAN 0: PA12/PB12 không phải cặp chân CAN TX/RX của chip (chọn: …)`); ESP32 dùng GPIO ra nào cũng được. Lỗi/cảnh báo này nằm trong kiểm đấu dây của node (`nodes[i].errors`, `/api/wiring/check` → `issues`), không phải `system().errors`:
  - board không có CAN (F411) mà có `can` → lỗi `NUCLEO-F411RE (STM32F411RE, 100 MHz) không có bộ CAN`;
  - TJA1050 (5 V) trên ESP32 → cảnh báo `TJA1050 xuất 5 V vào GPIO4 (chân ESP32 chịu tối đa 3,6 V) — dùng SN65HVD230 hoặc chia áp`.
- `scene.json → links` (cách vẽ) giữ như 24.2.

### 25.3 Runtime (Claude)
- **`boards.json`:**
  - `i2cs` (vai trò rõ ràng): F446 `{"I2C1": {"sda": ["PB9", "PB7"], "scl": ["PB8", "PB6"]}, …}`; ESP32 `{"I2C0": {"sda": ["GPIO21"], "scl": ["GPIO22"]}, "I2C1": {"sda": [], "scl": []}}` (`[]` = chân do code chọn).
  - `cans`: F446 `{"CAN1": {"tx": ["PA12", "PB9"], "rx": ["PA11", "PB8"]}, "CAN2": {"tx": ["PB13", "PB6"], "rx": ["PB12", "PB5"]}}`; F411 `{}`; ESP32 `{"TWAI": {"tx": ["GPIO5"], "rx": ["GPIO4"]}}`.
  - `i2c_buses` cũ giữ nguyên.
- **Linh kiện `can_xcvr`** trong danh mục (nhóm "Module khác"): chân `txd` (field `tx`, → CAN TX của chip), `rxd` (field `rx`), `vcc`, `gnd`, `canh`, `canl` (hai chân cuối có `"link": true`: không đấu vào board, chỉ là đầu dây sang transceiver khác); prop `chip` (`sn65hvd230` | `tja1050`). Slot `can.N`.
- **Env node** (thêm vào 24.3), bridge gộp như 24.3:
  - `VHAL_LINK_I2C="I2C1:PB9:PB8"`: bus:SDA:SCL của các bus có dây. STM32 theo `i2cs`; ESP32 theo wiring (code đổi được);
  - `VHAL_LINK_CAN="CAN1:PA12:PA11"` hoặc `"TWAI:GPIO5:GPIO4"`: transceiver có dây CANH/CANL sang board khác.
- **I2C — firmware → bridge:**
  - `{"type":"i2c_cfg","port":"I2C1","sda":"PB9","scl":"PB8","hz":100000,"addr":66,"local":[39]}` mỗi lần khởi tạo/đổi chế độ. `addr`: địa chỉ slave 7 bit khi firmware **đang nghe** (listen/slave IT/`Wire.begin(addr)`/IDF slave), `null` khi chỉ là master. `local`: địa chỉ các linh kiện ảo trên bus của node này.
  - `{"type":"i2c_xfer","port":"I2C1","id":17,"addr":66,"wr":"0a01","rd":4}` khi master gửi tới địa chỉ **không có linh kiện ảo local**. `wr` = byte ghi (có thể rỗng), `rd` = số byte đọc sau repeated START (0 nếu chỉ ghi). Firmware **chờ** `i2c_done` tối đa 50 ms (đồng hồ thật); hết giờ = NACK.
- **I2C — bridge → firmware:**
  - master: `{"type":"i2c_done","port","id":17,"ack":true,"hex":"01020304"}` (`ack:false` = NACK địa chỉ; `id` là id của `i2c_xfer`).
  - `i2c_cfg.port` của ESP32 là `I2C0`/`I2C1` (Wire/Wire1, `I2C_NUM_0/1`); `i2c_req.port` là port của **slave**.
  - slave: `{"type":"i2c_req","port","id":5,"wr":"0a01","rd":4}`. Firmware slave chạy đường nhận:
    - STM32: `HAL_I2C_AddrCallback` hướng ghi → `Slave_Seq_Receive_IT` → `SlaveRxCpltCallback`/`ListenCpltCallback`, hoặc `HAL_I2C_Slave_Receive_IT` đơn giản;
    - Arduino: `onReceive(n)`;
    - IDF: bộ đệm `i2c_slave_read_buffer`.
  - Nếu `rd > 0`, slave lấy byte trả (STM32 `AddrCallback` hướng đọc → `Slave_Seq_Transmit_IT`, hoặc `HAL_I2C_Slave_Transmit_IT` đã đặt sẵn; Arduino `onRequest` → `Wire.write`; IDF `i2c_slave_write_buffer` đặt sẵn) rồi trả `{"type":"i2c_resp","id":5,"ack":true,"hex":"…"}`.
  - Slave không nghe (chưa bật listen/IT) → `ack:false`. Slave trả thiếu byte → phần thiếu là `0xFF` (bus kéo lên).
  - Callback chạy ở điểm firmware nhường CPU như mọi callback (`HAL_Delay`, `loop()`).
- **CAN — firmware → bridge:**
  - `{"type":"can_cfg","port":"CAN1","tx":"PA12","rx":"PA11","bitrate":500000,"mode":"normal"}` khi `HAL_CAN_Start` / `twai_start` / `CAN.begin(rate)`. STM32: bitrate **tính từ thanh ghi như chip thật** = PCLK1 / (Prescaler × (1 + BS1 + BS2)), nên sai Prescaler thì ra bitrate sai (dạy được). `mode`: `normal` | `loopback` | `silent` | `silent_loopback`.
  - `{"type":"can_tx","port":"CAN1","id":256,"ext":false,"rtr":false,"dlc":2,"hex":"0119"}` mỗi khung gửi (`HAL_CAN_AddTxMessage`, `twai_transmit`, `CAN.endPacket`). Loopback: không lên bus, tự nhận.
- **CAN — bridge → firmware:**
  - `{"type":"can_rx","port","id","ext","rtr","dlc","hex"}` → qua bộ lọc của chip → FIFO:
    - bxCAN 3 khung/FIFO, tràn thì mất khung mới và bật cờ FOV; `HAL_CAN_RxFifo0MsgPendingCallback` khi đã `ActivateNotification`;
    - TWAI hàng đợi `rx_queue_len`;
    - `CAN.h`: `onReceive`/`parsePacket`.
  - `{"type":"can_err","port","what":"no_ack"}` khi không board nào nhận khung:
    - TEC +8, `HAL_CAN_GetError` có `HAL_CAN_ERROR_ACK`, `HAL_CAN_ErrorCallback` nếu bật;
    - TEC ≥ 128 là error passive, ≥ 256 là bus-off (dừng gửi tới khi `HAL_CAN_Start` lại / `twai_initiate_recovery`);
    - khung nhận thành công giảm TEC như chip.
- **Ví dụ:**
  - `examples_multi/03_i2c_slave/`: F446 (master, LCD 1602 local @0x27 trên I2C1) đọc 2 byte từ ESP32 slave @0x42 (giá trị biến trở GPIO34) mỗi 200 ms và hiện lên LCD. Nhấn nút trên F446 → ghi lệnh 1 byte → ESP32 đảo LED.
  - `examples_multi/04_can_bus/`: F446 + L476 + ESP32, mỗi board một SN65HVD230, bus CANH/CANL + GND. F446 gửi nhiệt độ DHT22 id `0x100` mỗi 100 ms; L476 lọc id `0x100` → servo theo nhiệt độ; ESP32 nhận mọi khung, in ra Serial và gửi heartbeat id `0x700` mỗi giây; F446 đếm heartbeat lên Serial.

### 25.4 Bridge (Codex)
- **Bus I2C:** nhóm các node nối với nhau bằng dây SDA–SDA **và** SCL–SCL (theo `i2c_cfg`: chân `sda`/`scl` của node là đầu dây). Thiếu một trong hai dây giữa hai node → trạng thái `incomplete` (`Bus I2C main–esp32_1 thiếu dây SCL`), không giao.
  - `i2c_xfer` từ node A: tìm slave trên bus (node khác, đang chạy, `i2c_cfg.addr == addr`).
    - Không có → `i2c_done ack:false` ngay.
    - Một slave → gửi `i2c_req` (id riêng của bridge), chờ `i2c_resp` ≤ 40 ms rồi trả `i2c_done` cho A. Hết giờ → `ack:false`, trạng thái `timeout`.
    - Hai slave cùng địa chỉ → `conflict` (`esp32_1 và nano_2 cùng địa chỉ 0x42`), NACK.
    - Slave trùng địa chỉ linh kiện local của master (`local`) → `conflict`; linh kiện local thắng (runtime không gửi `i2c_xfer`).
  - Hai node cùng gửi `i2c_xfer` trên một bus (đa master) → trạng thái `conflict` (`Bus I2C chỉ hỗ trợ một master`); bridge xử lý tuần tự, không lỗi.
- **Bus CAN:** nhóm các transceiver nối bằng dây `can` CANH **và** CANL (thiếu một → `incomplete`, không giao).
  - `can_tx` từ A (mode `normal`): gửi `can_rx` tới mọi node khác trên bus đang chạy, có `can_cfg` cùng bitrate và mode không phải loopback. Có ít nhất một node `normal` cùng bitrate nhận → OK; không có → `can_err no_ack` cho A.
  - Node lệch bitrate không nhận; trạng thái `bitrate_mismatch` (`main CAN1 500 kbit/s ≠ esp32_1 TWAI 250 kbit/s: bus thật sẽ đầy khung lỗi`).
  - Thứ tự khung giữ nguyên theo node gửi.
- **`link_status`** (24.4) thêm:
  - dây I2C: `kind:"i2c"`, `bus:{"master":"main","slaves":[{"node":"esp32_1","addr":66}],"xfers":120,"nacks":0}`, `state` thêm `nack|timeout|incomplete`;
  - dây CAN: `kind:"can"`, `bus:{"nodes":[{"node","port","bitrate","tec"}],"frames":340}`, `state` thêm `bitrate_mismatch|no_ack|incomplete`;
  - mọi dây của cùng một bus mang cùng `bus`.
- **Bộ theo dõi bus:**
  - I2C: `{"type":"bus_log","bus":"i2c-1","items":[{"t":1234,"from":"main","to":"esp32_1","addr":66,"wr":"0a","rd":2,"hex":"0119","ack":true}]}`;
  - CAN: `{"type":"bus_log","bus":"can-1","items":[{"t","from":"main","id":256,"ext":false,"rtr":false,"hex":"0119","to":["nucleo_2","esp32_1"]}]}`;
  - gom ≤ 10 lần/giây, ≤ 200 mục/giây/bus (thừa thì bỏ và báo `dropped`). Id `bus` ổn định trong một lần chạy, gắn với `link_status.bus.id`.
- 409 Firmware thật áp cho node có dây `signal` **hoặc** `can`. `GET /api/boards` chuyển nguyên `i2cs`, `cans`.

### 25.5 UI (Gemini)
- **I2C:** nối chân như G2. Bảng thuộc tính dây ghi vai trò theo `i2cs`/wiring (`PB9 · I2C1 SDA`); khi chạy: master, các slave + địa chỉ hex, số giao dịch, NACK/timeout kèm câu.
- **Transceiver CAN:**
  - có trong bảng linh kiện (Module khác); mô hình 3D module nhỏ có header TXD/RXD/VCC/GND và cầu đấu CANH/CANL;
  - nối TXD/RXD/VCC/GND vào board của nó như linh kiện thường;
  - click CANH của transceiver này rồi CANH của transceiver ở board khác → dây `can` (đầu dây có `part`). Màu mặc định: CANH vàng, CANL xanh lá;
  - nối linh kiện khác sang board khác vẫn bị từ chối như 23.6.
- **Tab "Bus"** (dock, cạnh Serial): chọn bus (I2C/CAN); danh sách giao dịch/khung trực tiếp (thời gian, từ → tới, địa chỉ/ID hex, dữ liệu hex + ASCII, ACK/NACK); lọc theo node và ID/địa chỉ; Tạm dừng, Xóa; hiện số mục bị bỏ.
- Lỗi/cảnh báo vẫn lấy nguyên từ `system()`/`link_status`, không tự suy luận.
- Hook: `__vhalStore.links()` (đầu dây có `part`), `__vhalScene3d.screenPos({link})`, `screenPos({inst, role: "canh"})`, `__vhalBus.items(busId)`.

### 25.6 Tiêu chí đóng G3 (nghiệm thu bằng chuột thật)
1. **Nối I2C:** dựng F446 + LCD 1602 (I2C1) và ESP32 + biến trở + LED; click PB9 → GPIO21, PB8 → GPIO22, GND → GND; bảng thuộc tính ghi `PB9 · I2C1 SDA`; nối nhầm PB9 → GPIO22 → lỗi "SDA nối SCL".
2. **I2C chạy:** dán code ví dụ `03_i2c_slave`, Run; kéo biến trở ESP32 → LCD của F446 đổi giá trị; nhấn nút F446 → LED ESP32 đảo; tab Bus hiện giao dịch `0x42`; `link_status` ok + số giao dịch tăng.
3. **NACK:** đổi địa chỉ slave ESP32 sang `0x43`, Run lại → F446 báo lỗi I2C trên Serial, dây báo NACK đúng câu; sửa lại → hết.
4. **Dựng CAN:** F446, L476, ESP32 mỗi board một SN65HVD230, nối TXD/RXD đúng chân; dây CANH–CANH, CANL–CANL giữa ba board + GND; nối CANH → CANL → lỗi; F411 + transceiver → lỗi không có CAN.
5. **CAN chạy:** ví dụ `04_can_bus`: đổi nhiệt độ DHT của F446 → servo L476 quay theo; Serial ESP32 in khung `0x100`; F446 đếm heartbeat `0x700`; tab Bus hiện khung kèm ID.
6. **Lệch bitrate / thiếu dây:** ESP32 sang 250 kbit/s → `bitrate_mismatch` đúng câu, ESP32 không nhận; xóa dây CANL → cảnh báo + `incomplete`, không board nào nhận; Undo → chạy lại.
7. **Firmware thật** với node có dây I2C/CAN → 409 đúng câu.
8. **Lưu/mở + tương thích:** zip → tải lại → mở giống hệt; hai ví dụ mở từ menu chạy đúng; G2 accept 24/24, G1 accept, dự án một board không đổi; hồi quy F1–F7, `ui_check`, `check_*`, `pytest bridge/tests` xanh (tuần tự).

## 26. Giai đoạn H1 — Kiểm điện + báo cáo khả thi (lộ trình: `coordination/ROADMAP.md`; nền: mục 16.5, 23, 24, 25)

### 26.1 Mục tiêu và phạm vi
Mục tiêu là trả lời câu hỏi của sinh viên **trước khi mua linh kiện**: mạch này ngoài đời có chạy không, có cháy gì không, nguồn có đủ không, pin dùng được bao lâu. H1 thêm bốn thứ:
- **Mức điện áp:**
  - mỗi linh kiện được cấp từ đường nguồn nào (3V3/5V);
  - chân ra của linh kiện xuất mức bao nhiêu vào chân chip;
  - chân chip có **chịu 5 V** không;
  - ngõ vào của module có nhận được mức 3,3 V của chip không.
- **Dòng tiêu thụ:**
  - ước lượng dòng từng linh kiện (nghỉ / hoạt động / đỉnh);
  - cộng dòng theo đường nguồn của từng board, so với khả năng của bộ ổn áp và cổng USB;
  - so dòng mỗi chân GPIO với giới hạn của chip;
  - khi chạy: dòng **trực tiếp** theo trạng thái linh kiện (servo đang quay, động cơ chạy, relay đóng, LED sáng).
- **Nguồn vào:**
  - board được cấp bằng USB, pin hay từ board khác;
  - pin cắm vào chân nào (VIN/5V/3V3) và có đúng dải điện áp không;
  - **pin dùng được bao lâu**, theo dòng trung bình đo được khi chạy.
- **Báo cáo khả thi:**
  - danh sách "ngoài đời sẽ lỗi vì…", mỗi mục có mức độ, nguyên nhân và cách sửa;
  - gom cả các lỗi đấu dây sẵn có;
  - xuất được ra Markdown/HTML để nộp hoặc in.

Nguyên tắc:
- **Gần đúng và nói rõ là gần đúng.**
  - Số liệu lấy từ datasheet và các module phổ biến trên thị trường (giá trị điển hình).
  - Báo cáo luôn ghi "ước lượng".
  - Không mô phỏng mạch tương tự (analog), không giải mạch điện, không mô phỏng sụt áp trên dây hay nhiệt.
- **Không giả kết quả rác.** Sai điện áp không làm mô phỏng ra giá trị sai. Logic vẫn chạy như mạch đúng, còn lỗi điện hiện thành mục báo cáo với câu rõ ràng (như 24.4).
- **Không chặn Run** vì lỗi điện của H1, để người dùng vẫn thử được logic. Lỗi đấu dây và chập nguồn đã có (16.3, 24.2, 25.2) vẫn chặn Run như cũ.
- **Phạm vi áp dụng:** dự án một board và nhiều board; phần tĩnh áp cho cả Mô phỏng nhanh và Firmware thật. Dòng trực tiếp chỉ có ở Mô phỏng nhanh (Firmware thật để sau).

### 26.2 Dữ liệu (Claude)
**Danh mục linh kiện:** mỗi part thêm trường `elec`. Đây là thêm trường, không đổi `PARTS_VERSION` (như `category` ở 22.2).
```json
"elec": {"vcc": [4.5, 5.5], "ma": {"idle": 2, "on": 15, "peak": 15}, "on": "always",
         "out": {"echo": "vcc"}, "pullup": [], "vih": null, "pin_ma": {},
         "note": "HC-SR04 dưới 4,5 V đo sai hoặc không trả ECHO"}
```
- `vcc`: dải điện áp nguồn hoạt động [min, max] (V).
  - Vượt `max` là hỏng; dưới `min` là không chạy hoặc chạy sai.
  - Part không có chân nguồn (LED, nút, reed, keypad) thì không có `vcc`.
- `ma`: dòng part lấy từ đường nguồn của nó (mA):
  - `idle`: lúc nghỉ;
  - `on`: lúc đang hoạt động;
  - `peak`: đỉnh ngắn (servo khởi động hoặc kẹt, động cơ khởi động).
- `on`: điều kiện "đang hoạt động", một trong:
  - `always`;
  - `pin_high`: LED, relay (theo `active_level`);
  - `moving`: servo đang đổi xung, stepper có cuộn dây bật;
  - `running`: motor có IN1 ≠ IN2;
  - `tone`: buzzer;
  - `lit`: theo tỉ lệ số đoạn/LED đang sáng.
- `out`: chân **ra** của module và mức điện áp của chân đó:
  - `"vcc"`: bằng điện áp nguồn của module. Ví dụ ECHO của HC-SR04, AO của MQ-2, DO của TCRT5000, DATA của DHT (có điện trở kéo lên);
  - `"3v3"`: module có ổn áp riêng, ví dụ PIR HC-SR501.
- `pullup`: chân có điện trở kéo lên **VCC của module** ngay trên mạch module, nên mức cao trên chân chip bằng VCC module. Ví dụ: I2C của backpack LCD, I2C của ZS-042 (DS3231), CLK/DIO của TM1637, CLK/DT của KY-040.
- `vih`: ngưỡng mức cao của ngõ vào module.
  - Dạng tỉ lệ theo VCC (74HC595, TM1637: 0,7) hoặc dạng volt (`"vih_v": 2.0`).
  - Nếu mức cao 3,3 V của chip thấp hơn ngưỡng → cảnh báo "biên mỏng".
- `pin_ma`: dòng chân chip phải cấp hoặc nhận khi chân đó bật:
  - LED: 4 mA (giả định có điện trở 330 Ω);
  - mỗi kênh LED RGB: 4 mA;
  - còi thụ động: 20 mA.

Giá trị điển hình (bảng đầy đủ nằm trong runtime; `check_project` kiểm bảng Python và bảng C khớp nhau):

| Part | `vcc` (V) | `ma` idle / on / peak | Đặc điểm cần kiểm |
| :--- | :--- | :--- | :--- |
| HC-SR04 | 4,5–5,5 | 2 / 15 / 15 | ECHO ra mức VCC (5 V) |
| Servo SG90 | 4,8–6,0 | 10 / 250 / 650 | dòng đỉnh lớn; nhận được xung 3,3 V |
| DHT11 / DHT22 | 3,3–5,5 / 3,3–6 | 0,1 / 1,5 / 2,5 | DATA kéo lên VCC |
| LCD 1602 / 2004 I2C | 4,5–5,5 | 25 / 25 / 30 (2004: 40) | SDA/SCL kéo lên VCC; ở 3,3 V chữ mờ hoặc không hiện |
| OLED SSD1306 | 3,3–5,5 | 10 / 20 / 30 | có ổn áp trên module |
| DS3231 (ZS-042) / DS1307 | 2,3–5,5 / 4,5–5,5 | 2 / 2 / 3 | DS1307 dưới 4,5 V không chạy; I2C kéo lên VCC |
| LM75 | 2,8–5,5 | 0,3 / 0,3 / 1 | |
| HX711 | 2,6–5,5 | 1,5 / 1,5 / 1,5 | DT ra mức VCC |
| TM1637 | 3,3–5,5 | 3 / 3–80 theo số đoạn sáng | CLK/DIO kéo lên VCC; `vih` 0,7 |
| PIR HC-SR501 | 4,5–20 | 0,05 / 0,05 / 0,1 | OUT luôn 3,3 V (ổn áp trên module) |
| TCRT5000 / vật cản IR | 3,3–5,5 | 20 / 20 / 25 | DO ra mức VCC |
| Module quang trở / độ ẩm đất / mưa | 3,3–5,5 | 5 / 5 / 5 | AO lên tới VCC |
| MQ-2 | 4,9–5,1 | 150 / 150 / 160 | sưởi cần 5 V; AO lên tới VCC |
| Relay 1 kênh 5 V | 4,5–5,5 | 2 / 72 / 75 | kích mức thấp qua opto: mức cao 3,3 V có thể không nhả relay |
| L298N + động cơ DC | 4,5–7 (logic) | 36 / 236 / 1036 | sụt khoảng 2 V trên L298N; động cơ lấy từ cùng đường nguồn |
| 28BYJ-48 + ULN2003 | 4,5–5,5 | 0 / 240 / 260 | |
| 74HC595 + 8 LED | 2–6 | 1 / 1 + 5 × số LED sáng / 41 | `vih` 0,7 (ở 5 V cần 3,5 V) |
| KY-040 | 3,3–5,5 | 0,5 / 0,5 / 1 | CLK/DT kéo lên VCC |
| Biến trở 10 kΩ | — | VCC / 10 kΩ | con chạy lên tới VCC |
| SN65HVD230 / TJA1050 | 3,0–3,6 / 4,75–5,25 | 10 / 17 / 20 — 10 / 70 / 75 | RXD ra mức VCC |

**`boards.json`** thêm hai trường:
- `pins[i].ft`: chân **chịu 5 V**.
  - STM32: `FT`/`FTf` theo bảng chân trong datasheet là chịu 5 V; `TT`/`TTa` là không.
  - Chân FT đang ở chế độ **analog (ADC)** thì không chịu 5 V.
  - ESP32: mọi GPIO đều `ft: false` (tối đa 3,6 V).
- `power`:
```json
"power": {
  "mcu_ma": {"run": 55, "peak": 80},
  "pin_ma_max": 25, "pin_ma_warn": 20, "total_ma_max": 120,
  "rails": {"3V3": {"ma": 500, "from": "5V", "reg": "LD39050"}, "5V": {"ma": 300, "from": "usb"}},
  "inputs": [{"pin": "VIN", "v": [7, 12], "feeds": "5V"}, {"pin": "E5V", "v": [4.75, 5.25], "feeds": "5V"},
             {"pin": "5V", "v": [4.75, 5.25], "feeds": "5V"}, {"pin": "3V3", "v": [3.0, 3.6], "feeds": "3V3"}],
  "strap": {}
}
```
  - Giá trị đường nguồn và chân nhận nguồn theo tài liệu board:
    - Nucleo (UM1724): 5V từ USB ST-LINK ≤ 300 mA; 3V3 qua LD39050 500 mA; VIN 7–12 V.
    - ESP32 DevKitC: 5V = USB ≤ 500 mA; 3V3 qua AMS1117, tính 500 mA; chân 5V nhận 4,4–6 V; chân 3V3 nhận 3,0–3,6 V.
    - Blue Pill: 3V3 ≤ 300 mA.
  - `mcu_ma`: dòng của chip cộng mạch trên board (gần đúng, theo xung nhịp mặc định).
  - Giới hạn dòng chân:
    - STM32: 25 mA mỗi chân (tuyệt đối), tổng 120 mA;
    - ESP32: 40 mA mỗi chân (tuyệt đối), cảnh báo từ 28 mA, tổng 1200 mA.
  - `strap` (chỉ ESP32): mức chân phải có lúc khởi động, `{"GPIO12": "low", "GPIO0": "high", "GPIO2": "low_or_float", "GPIO15": "high"}`.

**Đường nguồn của linh kiện:** từ H1, dây nguồn trong `scene.json → wires` (16.5) **có ý nghĩa**.
- Chân `vcc` của instance nối `"to": "3V3"` hoặc `"to": "5V"` → linh kiện ăn từ đường đó, trên board của nó (`instance.node`, 23.4).
- Chưa vẽ dây nguồn → **giả định** theo nhãn chân (`VCC (5V)` là 5V, còn lại là 3V3). Báo cáo ghi rõ "giả định" bằng một mục `info` gom chung mọi linh kiện chưa nối nguồn.
- Không có `scene.json` (dự án cũ, chấm bài) → giả định cho mọi linh kiện.

**Nguồn vào của board:** `vhal.json → power`, mỗi node một mục; không có thì là USB.
```json
"power": {"source": "battery", "pin": "VIN", "battery": {"kind": "aa4", "mah": 2000}}
```
- `source`, một trong:
  - `usb`;
  - `battery`;
  - `adapter` (kèm `"v": 9`);
  - `link`: nhận nguồn qua dây `power` từ board khác (24.2).
- `battery.kind` (dải điện áp, dung lượng mặc định):

  | `kind` | Loại | Điện áp | Mặc định |
  | :--- | :--- | :--- | :--- |
  | `aa4` | 4×AA | 4,4–6,4 V | 2000 mAh |
  | `aa6` | 6×AA | 6,6–9,6 V | 2000 mAh |
  | `liion1s` | Li-ion 1S | 3,0–4,2 V | 2000 mAh |
  | `liion2s` | Li-ion 2S | 6,0–8,4 V | 2000 mAh |
  | `9v` | Pin 9 V | 6,5–9,6 V | 500 mAh |
  | `lipo1s` | LiPo 1S | 3,0–4,2 V | 1000 mAh |

  `mah` là tùy chọn, ghi đè dung lượng mặc định.
- `pin`: chân nhận nguồn, phải có trong `power.inputs` của board.

### 26.3 Kiểm (Claude)
**`project.electrical(files)`** trả về, cho từng node:
```json
{"node": "main",
 "rails": [{"rail": "5V", "limit_ma": 300, "from": "usb",
            "parts": [{"slot": "servo.0", "type": "servo", "ma": {"idle": 10, "on": 250, "peak": 650}, "assumed": false}],
            "ma": {"idle": 0, "typ": 0, "peak": 0}}],
 "pins": [{"pin": "PA5", "slot": "leds.0", "ma": 4}],
 "source": {"source": "usb"},
 "battery": null,
 "items": []}
```
- `battery` là `{"hours_typ", "hours_min"}` khi node chạy bằng pin, `null` khi không.
- `analyze` và `system()` trả thêm `electrical`.

Mỗi mục trong `items` có dạng `{"level", "code", "node", "slot"?, "pin"?, "message", "why", "fix"}`. `level` là một trong:
- `danger`: có thể **hỏng linh kiện hoặc chip**;
- `warning`: mạch thật **có thể không chạy hoặc chạy sai**;
- `info`: điều cần biết.

Các phép kiểm (`code` cố định để test; câu là mẫu):
1. **`overvolt_pin`** (danger): chân ra mức VCC hoặc chân `pullup` của module cấp 5 V nối vào chân không chịu 5 V.
   - message: "ECHO của HC-SR04 (5 V) vào PA4 của main: PA4 không chịu 5 V".
   - why: "chân STM32 loại TT/TTa chịu tối đa 4 V; ESP32 tối đa 3,6 V".
   - fix: "chia áp 1 kΩ/2 kΩ, dùng module chuyển mức, hoặc chuyển sang chân FT (ví dụ PA8)".
   - Chân FT nhưng đang đọc ADC → vẫn là danger ("PA0 đang đọc ADC: ở chế độ analog chân không chịu 5 V").
   - Chân FT ở chế độ số → chỉ là `info`: "PA8 chịu 5 V (FT): chạy được".
2. **`i2c_pullup_5v`**: module I2C cấp 5 V kéo SDA/SCL lên 5 V.
   - warning trên ESP32 và trên chân không chịu 5 V; info trên chân FT.
   - message: "LCD 1602 cấp 5 V kéo SDA/SCL lên 5 V vào GPIO21/22 của esp32_1".
   - fix: "dùng module chuyển mức I2C, hoặc tháo điện trở kéo lên trên backpack và kéo lên 3,3 V".
3. **`undervolt`** (warning): module được cấp dưới `vcc[0]`.
   - message: "HC-SR04 cần 4,5–5,5 V, đang cấp 3V3: đo sai hoặc không trả ECHO" (lấy từ `note` của part).
4. **`overvolt_supply`** (danger): module được cấp trên `vcc[1]`.
   - message: "SN65HVD230 tối đa 3,6 V, đang cấp 5V".
5. **`weak_high`** (warning): ngõ vào module có `vih` cao hơn mức cao 3,3 V của chip.
   - 74HC595 cấp 5 V: "74HC595 cấp 5 V cần mức cao ≥ 3,5 V; chân 3,3 V của main ở sát ngưỡng, có lúc dịch sai bit".
   - Relay kích mức thấp cấp 5 V, điều khiển bằng chân 3,3 V: "mức cao 3,3 V có thể không nhả relay (opto vẫn sáng)".
   - LED RGB anode chung ở 5V: "kênh không tắt hẳn".
6. **`rail_over`** (warning): tổng dòng `typ` của một đường nguồn vượt `limit_ma`.
   - `typ` = dòng khi mọi linh kiện cùng hoạt động (servo đang quay, động cơ chạy…); khi có số đo thì dùng trung bình đo được.
   - Luôn là warning, không lên danger: quá dòng làm sụt áp, board reset hoặc ổn áp tự ngắt, không làm hỏng linh kiện.
   - message: "5V của main (USB qua ST-LINK, 300 mA): 2 servo + động cơ khoảng 736 mA điển hình, đỉnh 2336 mA".
   - fix: "dùng nguồn ngoài 5 V ≥ 3 A cho servo/động cơ, nối chung GND".
   - Chỉ dòng đỉnh vượt, `typ` không vượt → `info`: "servo khởi động có thể làm board reset".
7. **`pin_current`** và **`total_pin_current`**:
   - `pin_current`: danger khi dòng một chân vượt `pin_ma_max`, warning khi vượt `pin_ma_warn`;
   - `total_pin_current`: tổng dòng các chân vượt `total_ma_max`.
8. **`source_range`**: pin hoặc adapter cắm vào chân `pin` ngoài dải `inputs[].v`.
   - Trên dải → danger: "Li-ion 1S (tới 4,2 V) vào 3V3 của esp32_1: vượt 3,6 V".
   - Dưới dải → warning: "4×AA (4,4–6,4 V) vào VIN của main cần 7–12 V: board không lên".
   - Pin cắm vào chân không có trong `inputs` → lỗi cấu hình, nằm trong `nodes[i].errors`.
9. **`battery_life`** (info), khi chạy bằng pin.
   - message: "4×AA 2000 mAh: khoảng 6,2 giờ (dòng điển hình 258 mA), khoảng 1,4 giờ nếu chạy liên tục ở đỉnh".
   - Công thức: giờ = `mah × 0,8 / ma`. Ổn áp tuyến tính nên dòng pin = dòng tải + dòng tĩnh của ổn áp.
   - Có số đo trực tiếp (26.4) thì dùng số đo thay cho ước lượng.
10. **`strap_pin`** (warning, chỉ ESP32): linh kiện kéo chân strap sai mức lúc khởi động.
    - "KY-040 kéo GPIO12 lên VCC: ESP32 chọn flash 1,8 V và không khởi động".
    - "nút kích mức thấp trên GPIO0: nhấn lúc cấp nguồn thì vào chế độ nạp".
11. **Nhiều board:**
    - **`backfeed`** (warning): dây `power` 5V–5V giữa hai board cùng cấp bằng USB: "hai cổng USB nối chung 5V: dòng chạy ngược giữa hai máy/sạc".
    - Node `source: link` → dòng của node đó cộng vào đường nguồn của board cấp (qua dây `power`).
    - `source: link` mà không có dây `power` → lỗi cấu hình.
12. **`unwired_power`** (info, gom một dòng): "6 linh kiện chưa vẽ dây nguồn; báo cáo giả định theo nhãn chân".

Mỗi phép kiểm chạy cho mọi chân/part liên quan, nhưng `items` gom các mục trùng (cùng `code` + `node` + `slot`).

**`project.feasibility(files, measured=None)`** trả về báo cáo khả thi:
```json
{"verdict": "ok", "summary": "...", "items": [], "electrical": {},
 "generated": "<iso>", "estimate_note": "Số liệu ước lượng theo datasheet…"}
```
- `verdict`, một trong `ok` | `risky` | `fail`:
  - có `danger` hoặc lỗi đấu dây → `fail`;
  - còn lại, có `warning` → `risky`;
  - còn lại → `ok`.
- `summary`: một câu, ví dụ "2 điểm có thể làm hỏng linh kiện, 3 điểm mạch thật có thể không chạy".
- `items` gồm:
  - các mục điện ở trên;
  - lỗi và cảnh báo đấu dây sẵn có (`issues` của node, `system().errors/warnings`), đổi sang cùng dạng với `code: "wiring"`.
- `measured` do bridge truyền vào (26.5): `{"<node>": {"rails": {"5V": {"avg_ma", "peak_ma"}}, "seconds"}}`.
  - Thay số ước lượng trong `rail_over` và `battery_life`.
  - Câu ghi thêm "đo trong N giây chạy".

**`project.feasibility_markdown(report)`** trả về Markdown, gồm:
- tiêu đề và kết luận;
- bảng nguồn theo board;
- danh sách mục theo mức;
- ghi chú ước lượng.

Bridge và UI dùng chung hàm này để xuất.

### 26.4 Runtime native: dòng trực tiếp (Claude)
- Firmware native phát `{"type":"power","ma":{"mcu":55,"servo.0":250,"leds.0":4,"motors.0":236},"ts":…}`.
  - Phát khi dòng của một slot đổi, gom tối đa 5 lần/giây. Mỗi tin là giá trị lớn nhất trong cửa sổ từ lần phát trước (peak-hold, lấy mẫu 50 ms), nên đỉnh ngắn không bị lọt.
  - Dòng tính theo trạng thái linh kiện ảo và bảng `elec` (bản C sinh từ danh mục).
  - `peak` phát một lần ngắn (≤ 200 ms) lúc servo đổi góc lớn hoặc động cơ khởi động.
- Bảng dòng đi qua env `VHAL_POWER="slot:when:idle:on:peak;…"` (`mcu` luôn có). `project.py` sinh env này từ `elec` và scene, nên số liệu chỉ có một nguồn.
  - Có trong `plan.env` (dự án một board), `system().nodes[i].env` và `node_env()` (dự án nhiều board).
  - Từ H1, env của node không còn rỗng khi không có dây giữa board (24.3).
- Firmware thật (Renode/QEMU) không phát `power` (để sau).

### 26.5 Bridge (Codex)
- **Khi Run:** gọi `electrical` của node để có bản đồ slot → đường nguồn và giới hạn.
- **Nhận `power` của từng node:**
  - Tính dòng mỗi đường nguồn: cộng `mcu` vào đường 3V3 và vào đường 5V cấp cho nó; node `source: link` thì cộng vào board cấp.
  - Broadcast `power_status` tối đa 5 lần/giây:
    ```json
    {"type": "power_status", "node": "main",
     "rails": [{"rail": "5V", "ma": 0, "peak_ma": 0, "limit_ma": 300, "state": "ok"}],
     "battery": {"kind": "aa4", "mah": 2000, "used_mah": 0, "avg_ma": 0, "hours_left": 0}}
    ```
    `state` là `ok` | `over` | `peak_over`; `battery` là `null` khi node không chạy bằng pin.
  - Pin: tích phân `used_mah` theo thời gian thực, tính từ lúc Run.
- **`measured`:** giữ dòng trung bình và đỉnh theo node trong lần chạy (reset khi Run lại).
- **API:**
  - `POST /api/project/feasibility` `{"files"}` → `project.feasibility(files, measured)`.
  - `?format=md` → Markdown (`text/markdown`, tải về với tên `bao_cao_kha_thi.md`).
  - `/api/project/analyze` và `/api/project/system` chuyển nguyên `electrical`.
  - `GET /api/boards` và `/api/parts` chuyển nguyên `ft`, `power`, `elec`.

### 26.6 UI (Gemini)
- **Dây nguồn có ý nghĩa:**
  - Bỏ câu "dây nguồn chỉ để vẽ" (16.5).
  - Khi nối VCC của linh kiện, thanh trạng thái ghi đường nguồn, ví dụ "HC-SR04 ăn 5V của main".
  - Linh kiện có mục điện hiện **huy hiệu** trên mô hình 3D/2D (đỏ = danger, vàng = warning). Click vào → bảng thuộc tính hiện `message` + `why` + `fix`.
- **Bảng thuộc tính board** thêm mục "Nguồn", ghi vào `vhal.json → power` (một lệnh Undo):
  - chọn `source`: USB / Pin / Adapter / Từ board khác;
  - loại pin và dung lượng;
  - chân cắm, chỉ cho chọn các chân trong `power.inputs`.
- **Tab "Nguồn"** (dock, cạnh tab Bus), mỗi board một bảng các đường nguồn:
  - thanh dòng so với giới hạn: lúc dừng hiện số điển hình, lúc chạy hiện số trực tiếp từ `power_status`; có vạch đỉnh;
  - danh sách linh kiện trên đường đó kèm dòng;
  - pin: dung lượng còn lại và số giờ còn lại.
- **Báo cáo khả thi:** nút trên thanh công cụ mở khung báo cáo, gồm:
  - kết luận (OK / Rủi ro / Sẽ lỗi) và câu tóm tắt;
  - các mục theo mức; click một mục → chọn linh kiện/dây/chân tương ứng trên cảnh;
  - bảng nguồn;
  - nút "Xuất Markdown" (gọi `?format=md`) và nút "In / PDF" (bản HTML in được);
  - luôn hiện câu `estimate_note`.
- Lỗi và cảnh báo lấy nguyên từ runtime/bridge, UI không tự suy luận.
- **Hook:** `__vhalStore.electrical()` (bản mới nhất), `__vhalPower.status(node)`, `__vhalReport.open()` / `.data()`.

### 26.7 Ví dụ (Claude)
- `examples/nucleo_f446re/10_h1_power_demo` (F446):
  - HC-SR04 (ECHO vào PA8 là chân FT, VCC 5V), 2 servo và LCD 1602 cùng ăn 5V của USB;
  - báo cáo ra `risky` (`rail_over`; info FT cho ECHO và I2C);
  - Run: hai servo tự quay 0° ↔ 180° mỗi 1,5 s → dòng trực tiếp vượt 300 mA lúc quay.
- `examples/esp32_arduino/11_h1_battery` (ESP32):
  - DHT22 và OLED ăn 3V3, relay quạt ăn 5V; nguồn 4×AA vào chân 5V;
  - báo cáo ra `fail`:
    - `overvolt_supply`: 4×AA mới 6,4 V cấp thẳng vào đường 5V, relay 5 V chịu tối đa khoảng 6 V;
    - `weak_high`: relay kích bằng chân 3,3 V;
    - `battery_life`: số giờ dùng pin.
- Lab cũ (`labs/`) và ví dụ cũ:
  - `feasibility` chạy không lỗi;
  - kết quả ghi vào `check_labs`, không đổi kết quả chấm.

### 26.8 Tiêu chí đóng H1 (nghiệm thu bằng chuột thật)
1. **Mức điện áp:** dựng F446 + HC-SR04.
   - VCC → 3V3 → cảnh báo `undervolt` đúng câu.
   - VCC → 5V, ECHO → PA4 → huy hiệu đỏ `overvolt_pin`; click thấy why/fix.
   - Đổi ECHO → PA8 → hết danger, còn info FT.
   - Trên ESP32: ECHO vào GPIO bất kỳ → danger.
2. **I2C 5 V:** ESP32 + LCD 1602.
   - VCC 5V → `i2c_pullup_5v`.
   - VCC 3V3 → `undervolt` (chữ mờ).
3. **Dòng:** F446 + 2 servo + động cơ L298N trên 5V của USB.
   - Lúc dừng, tab Nguồn báo đỏ `rail_over`.
   - Run, quay servo → thanh dòng trực tiếp tăng và có vạch đỉnh.
   - Stop → về số điển hình.
4. **Nguồn vào + pin:** trên ESP32.
   - Chọn pin Li-ion 1S vào chân 3V3 → danger `source_range`.
   - Đổi sang 4×AA vào chân 5V → hết danger, có `battery_life` (số giờ).
   - Run vài giây → số giờ còn lại tính theo số đo.
5. **Strap:** KY-040 CLK → GPIO12 trên ESP32 → `strap_pin`.
6. **Nhiều board:** F446 + ESP32.
   - Nối 5V–5V khi cả hai cấp bằng USB → `backfeed`.
   - ESP32 đặt `source: link` → dòng ESP32 cộng vào 5V của F446 trong tab Nguồn.
7. **Báo cáo:**
   - mở báo cáo → kết luận đúng (`fail` khi có danger);
   - click một mục → chọn đúng linh kiện;
   - Xuất Markdown → file có kết luận, bảng nguồn và mọi mục;
   - In ra HTML.
8. **Tương thích:**
   - zip → tải lại → giống hệt, kể cả `vhal.json → power` và dây nguồn;
   - dự án cũ và mọi ví dụ/lab mở được, Run như cũ;
   - hồi quy xanh (chạy tuần tự): F1–F7, G1–G3 accept, `ui_check`, `check_*`, `pytest bridge/tests`.

## 27. Giai đoạn G4a — ESP-NOW giữa các ESP32 (lộ trình: `coordination/ROADMAP.md`; nền: mục 23, 25)

### 27.1 Mục tiêu và phạm vi
Sinh viên làm điều khiển không dây, trạm cảm biến gửi số đo về trung tâm, hoặc nhiều nút bấm gửi lệnh mà không cần dây. Họ cần thử trước code ESP-NOW trên nhiều ESP32. G4a mô phỏng **ESP-NOW** giữa các node ESP32 trong cùng dự án:
- **Địa chỉ MAC:**
  - mỗi node ESP32 có một địa chỉ MAC station cố định theo node (27.2);
  - `WiFi.macAddress()`, `esp_read_mac`/`esp_wifi_get_mac` trả về đúng địa chỉ đó;
  - UI hiện MAC để sinh viên chép vào code.
- **Kênh:** gửi và nhận giống chip thật:
  - unicast tới MAC của peer, hoặc broadcast `FF:FF:FF:FF:FF:FF`;
  - callback gửi báo **thành công/thất bại** như chip: unicast thất bại khi không có node nào ở MAC đó nhận được (tắt, khác kênh, chưa `esp_now_init`, khác khóa mã hóa); broadcast luôn báo thành công;
  - callback nhận có MAC người gửi và dữ liệu;
  - kênh Wi-Fi phải trùng (`WiFi.channel`/`esp_wifi_set_channel`, mặc định 1);
  - giới hạn như chip: tối đa 250 byte mỗi gói, 20 peer (6 peer mã hóa).
- **Mã hóa (tùy chọn):** peer có `encrypt = true` + LMK. Bên nhận phải khai báo bên gửi là peer với **cùng** LMK, và cùng PMK, thì mới nhận được; lệch khóa thì không nhận và unicast báo thất bại. Không mô phỏng thuật toán mã hóa, chỉ so khóa.
- **API:**
  - Arduino (core 3.x): `WiFi.h` (`WiFi.mode(WIFI_STA)`, `WiFi.macAddress()`, `WiFi.channel()`, `WiFi.disconnect()`) và `esp_now.h`;
  - ESP-IDF: `esp_wifi_*` tối thiểu (`esp_wifi_init/set_mode/start/set_channel/get_mac`) và `esp_now_*`: `init/deinit/register_send_cb/register_recv_cb/add_peer/del_peer/mod_peer/is_peer_exist/send/set_pmk`.
- **Chỉ Mô phỏng nhanh** (native). Node ESP32 dùng ESP-NOW mà xin Firmware thật → 409 (27.4).

Không mô phỏng (để G4b hoặc sau):
- khoảng cách, RSSI thật, mất gói do nhiễu (RSSI cố định −40 dBm);
- thời gian truyền trên không (gói tới ngay, giữ thứ tự theo người gửi);
- Wi-Fi AP/STA kết nối thật, TCP/UDP, MQTT/HTTP ra ngoài (G4b);
- ESP-NOW trên STM32 (không có radio).

### 27.2 Runtime (Claude)
- **MAC của node:** `system().nodes[i].mac` (chỉ node ESP32) = `24:0A:C4:` + 3 byte lấy từ băm của id node.
  - Cùng id thì cùng MAC qua mọi lần mở dự án.
  - Hai node trong một dự án không bao giờ trùng MAC (trùng thì tăng byte cuối).
  - Env node: `VHAL_WIFI_MAC="24:0A:C4:12:34:56"` (gộp vào `nodes[i].env` / `node_env()` như 24.3). Dự án một board: node `main` cũng có MAC.
- **Phát hiện dùng ESP-NOW:** `system().nodes[i].radio = true` khi code của node gọi `esp_now_init`. Dùng cho 409 và để UI vẽ biểu tượng.
- **Firmware → bridge:**
  - `{"type":"espnow_cfg","mac":"24:0A:C4:12:34:56","on":true,"channel":1,"peers":[{"mac":"…","enc":false}],"pmk":"<băm 8 hex>|null"}`:
    - phát khi `esp_now_init`/`deinit`, đổi kênh, thêm/sửa/xóa peer, `set_pmk`;
    - `peers[i].lmk` là băm 8 hex của LMK khi `enc` là true (không gửi khóa thật).
  - `{"type":"espnow_tx","id":7,"dst":"FF:FF:FF:FF:FF:FF","hex":"0102","enc":false}` mỗi lần `esp_now_send`.
    - Firmware kiểm trước như chip: chưa init, gói > 250 byte, hoặc unicast tới MAC chưa là peer → hàm trả lỗi (`ESP_ERR_ESPNOW_NOT_INIT` / `ESP_ERR_ESPNOW_ARG` / `ESP_ERR_ESPNOW_NOT_FOUND`), không phát tin.
    - `dst = NULL` trong IDF = gửi tới mọi peer đã thêm: runtime phát một `espnow_tx` cho mỗi peer.
- **Bridge → firmware:**
  - `{"type":"espnow_sent","id":7,"ok":true}` → gọi send callback (`ESP_NOW_SEND_SUCCESS`/`FAIL`) với MAC đích;
  - `{"type":"espnow_rx","src":"24:0A:C4:…","dst":"…","hex":"…","rssi":-40}` → recv callback. Arduino core 3.x: `esp_now_recv_info_t` có `src_addr`, `des_addr`, `rx_ctrl->rssi`; core 2.x kiểu `(const uint8_t *mac, const uint8_t *data, int len)` cũng biên dịch được.
- Callback chạy ở luồng Wi-Fi như chip (giống `onReceive` của Wire, 25.3). Code dài trong callback vẫn chạy, nhưng runtime cảnh báo một lần khi callback dùng `delay()`.
- **Ví dụ** `examples_multi/05_espnow/`:
  - `remote` (ESP32): 2 nút + biến trở; nhấn nút → gửi unicast lệnh tới `hub`; mỗi 500 ms broadcast giá trị biến trở;
  - `hub` (ESP32): servo theo biến trở của remote, LED đảo khi nhận lệnh, in MAC và gói nhận lên Serial;
  - `sensor` (ESP32): DHT22, broadcast nhiệt độ mỗi giây; hub hiện lên OLED.
  - Code dán MAC của hub bằng hằng `HUB_MAC`; README hướng dẫn chép MAC từ bảng thuộc tính.

### 27.3 Kiểm và cảnh báo (Claude, `system()`)
- **Cảnh báo** (không chặn Run):
  - code gửi unicast tới một MAC hằng (`{0x24, 0x0A, …}`) không khớp MAC của node nào trong dự án → "esp32_1 gửi ESP-NOW tới 24:0A:C4:AA:BB:CC nhưng không board nào trong dự án có MAC này (MAC các board: hub 24:0A:C4:…)";
  - code ESP-NOW trên board không phải ESP32 → lỗi biên dịch như thật (không có `esp_now.h`), không cần kiểm riêng.
- `system().radio`: `{"nodes": [{"node", "mac", "uses_espnow"}]}` cho UI.

### 27.4 Bridge (Codex)
- **Mạng ESP-NOW ảo:** mọi node đang chạy có `espnow_cfg.on` là một trạm; giữ cấu hình mới nhất theo node.
- **Khi nhận `espnow_tx` từ A:**
  - broadcast: gửi `espnow_rx` tới mọi trạm khác cùng kênh (gói `enc` thì không). Trả `espnow_sent ok:true`;
  - unicast tới MAC M: trạm B có MAC M, đang chạy, `on`, cùng kênh, và nếu `enc`: B có peer A với `enc` + cùng `lmk`, A và B cùng `pmk`. Đủ điều kiện → `espnow_rx` tới B, `espnow_sent ok:true` cho A; thiếu → `ok:false`, không giao;
  - `espnow_sent` trả trong ≤ 5 ms (firmware không chặn chờ, như chip).
- **Trạng thái:** `{"type":"radio_status","nodes":[{"node","mac","on","channel","peers":n,"tx":n,"rx":n,"fail":n,"last_fail":"…"}]}` broadcast khi đổi, tối đa 5 lần/giây.
  - `last_fail` là câu rõ nguyên nhân, ví dụ "hub đang dừng", "hub ở kênh 6, remote ở kênh 1", "khóa LMK của remote ≠ hub", "không có board nào ở MAC 24:0A:C4:AA:BB:CC".
- **Bộ theo dõi:** dùng chung `bus_log` của 25.4 với bus `espnow`, mục `{"t","from","dst","to":[nodes],"hex","enc","ok"}`, cùng giới hạn tốc độ.
- **409:** node có `radio: true` xin `engine: emulator` → `{"ok": false, "error": "ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh"}`.
- `GET /api/project/system` chuyển nguyên `mac`, `radio`. Browser không được gửi `espnow_rx`/`espnow_sent`.

### 27.5 UI (Gemini)
- **Bảng thuộc tính board ESP32:**
  - dòng "MAC (Wi-Fi STA)" + nút chép MAC (dạng `{0x24, 0x0A, …}` cho code và dạng chuỗi);
  - khi chạy thì thêm kênh, số peer, đếm gửi/nhận/lỗi và câu `last_fail`.
- **Trên cảnh:** node đang bật ESP-NOW có biểu tượng sóng nhỏ trên board. Khi có gói đi, một đường nét đứt mờ nháy từ board gửi tới board nhận (≤ 5 lần/giây, chỉ trang trí; dữ liệu thật ở tab Bus).
- **Tab Bus:** chọn được bus `espnow`; cột từ → tới (node + MAC), dữ liệu hex + ASCII, OK/FAIL; lọc theo node.
- Lỗi/cảnh báo lấy nguyên từ runtime/bridge.
- **Hook:** `__vhalRadio.status(node)`, `__vhalBus.items("espnow")`, `__vhalScene3d.screenPos({node, radio: true})`.

### 27.6 Tiêu chí đóng G4a (nghiệm thu bằng chuột thật)
1. **MAC:**
   - dựng 2 ESP32 (`remote`, `hub`) từ bàn trống → bảng thuộc tính hiện MAC khác nhau;
   - nút chép ra đúng định dạng;
   - `WiFi.macAddress()` in ra Serial khớp MAC.
2. **Unicast:**
   - dán code ví dụ `05_espnow` (sửa `HUB_MAC` bằng MAC đã chép), Run;
   - nhấn nút remote → LED hub đảo, Serial hub in gói;
   - send callback của remote báo thành công;
   - tab Bus hiện gói OK.
3. **Broadcast:** kéo biến trở remote → servo hub quay theo; sensor DHT 35 °C → OLED hub hiện 35.
4. **Thất bại như thật:**
   - Stop hub → nhấn nút remote → callback FAIL, `last_fail` "hub đang dừng";
   - đổi kênh remote sang 6 → hub không nhận, FAIL, câu nêu đúng kênh;
   - sai MAC → cảnh báo runtime + FAIL "không có board nào ở MAC …".
5. **Mã hóa:** bật `encrypt` với LMK giống nhau → nhận được; đổi LMK một bên → FAIL "khóa LMK … ≠ …".
6. **Firmware thật** cho node dùng ESP-NOW → 409 đúng câu.
7. **Lưu/mở + tương thích:**
   - zip → tải lại → MAC giữ nguyên, chạy lại được;
   - ví dụ 05 mở từ menu chạy đúng;
   - hồi quy G1–G3, H1 accept, `ui_check`, `check_*`, `pytest bridge/tests` xanh (tuần tự).

## 28. Giai đoạn G4b — Wi-Fi + TCP/UDP + MQTT (lộ trình: `coordination/ROADMAP.md`; nền: mục 23, 27)

### 28.1 Mục tiêu và phạm vi
Đồ án IoT của sinh viên thường cần ESP32 vào Wi-Fi, gửi số đo lên MQTT, mở trang web nhỏ hoặc nói chuyện TCP/UDP với board khác/máy tính. G4b mô phỏng **mạng Wi-Fi ảo do bridge quản lý**:
- **Vào Wi-Fi:**
  - `WiFi.begin(ssid, pass)` / `esp_wifi_connect` nối vào điểm truy cập (AP) ảo;
  - nhận IP qua "DHCP" của bridge;
  - sai SSID/mật khẩu thì báo đúng như chip (`WL_NO_SSID_AVAIL`, `WL_CONNECT_FAILED`, sự kiện `WIFI_EVENT_STA_DISCONNECTED` có `reason`).
- **TCP/UDP:**
  - giữa các node trong dự án (theo IP hoặc tên `<node>.local`);
  - tới **máy tính chạy bridge** (`host.local`);
  - tới Internet thật — chỉ khi người dùng bật "Cho ra Internet" trong cấu hình mạng (mặc định **tắt**).
- **MQTT:** bridge có sẵn một broker MQTT 3.1.1 ở `broker.local:1883` (QoS 0/1, retain, will, keep-alive). UI xem được mọi tin và tự publish được (giả lập app điện thoại).
- **API:**
  - Arduino: `WiFi.begin/status/localIP/gatewayIP/subnetMask/dnsIP/RSSI/SSID/disconnect/reconnect/setAutoReconnect`, `IPAddress`, `WiFiClient`, `WiFiServer`, `WiFiUDP`;
  - thư viện do vhal viết theo đúng API phổ biến:
    - `PubSubClient` (knolleary): `setServer/setCallback/connect/publish/subscribe/unsubscribe/loop/connected/state/setKeepAlive/setBufferSize`;
    - `HTTPClient` (lõi ESP32, chỉ `http://`): `begin/GET/POST/PUT/addHeader/getString/getSize/end/errorToString`;
  - ESP-IDF:
    - sự kiện Wi-Fi/IP qua `esp_event` (`WIFI_EVENT_STA_START/CONNECTED/DISCONNECTED`, `IP_EVENT_STA_GOT_IP`);
    - socket BSD của lwIP: `socket/connect/bind/listen/accept/send/recv/sendto/recvfrom/close/shutdown/setsockopt/getaddrinfo/freeaddrinfo/select`, `fcntl O_NONBLOCK`;
    - `inet_pton/ntop`, `lwip_*`.
- **Chỉ Mô phỏng nhanh.** Node dùng Wi-Fi mà xin Firmware thật → 409 như 27.4.

Không mô phỏng ở G4b:
- TLS/HTTPS (`WiFiClientSecure`, `esp_tls`): biên dịch được nhưng kết nối trả lỗi rõ "HTTPS chưa có trong mô phỏng";
- ESP32 làm AP (`softAP`) cho board khác vào: để sau; gọi `softAP` thì cảnh báo, AP không xuất hiện;
- băng thông, độ trễ, mất gói (dữ liệu tới ngay, đúng thứ tự TCP);
- IPv6, mDNS thật (tên `.local` do DNS của bridge trả).

### 28.2 Cấu hình mạng của dự án (Claude kiểm)
`system.json` (hoặc `vhal.json` của dự án một board) thêm khóa `wifi`:
```json
"wifi": {"aps": [{"ssid": "PhongLab", "password": "12345678", "channel": 6, "internet": false}]}
```
- Không có `wifi` → một AP mặc định **nhận mọi SSID**, mật khẩu bất kỳ (≥ 8 ký tự hoặc rỗng), kênh 1, không Internet. Code mẫu của sinh viên chạy ngay, không phải sửa.
- Có `aps`:
  - SSID phải khớp, không khớp → `WL_NO_SSID_AVAIL`;
  - mật khẩu phải đúng, sai → `WL_CONNECT_FAILED`, `reason` 15 (4-way handshake timeout) như chip;
  - tối đa 4 AP; SSID 1–32 ký tự; mật khẩu rỗng hoặc 8–63 ký tự.
- `internet: true` → node vào AP đó được mở TCP/UDP ra host thật (DNS của máy tính).
- Lỗi cấu hình (SSID rỗng, mật khẩu 3 ký tự…) nằm trong `system().errors`.
- Cảnh báo:
  - code gọi `WiFi.begin("X", …)` với SSID hằng không có trong `aps` → "code esp32_1 vào Wi-Fi 'X' nhưng dự án chỉ có AP 'PhongLab'";
  - code dùng `WiFiClientSecure` / `https://` → "HTTPS chưa có trong mô phỏng".
- **IP:** mạng `192.168.4.0/24`. Bridge (gateway + DNS + broker) là `192.168.4.1`. Node thứ i (theo thứ tự `nodes`) là `192.168.4.(10 + i)`. `system().nodes[i].ip`.
- Tên: `<node id>.local` → IP của node đó; `broker.local`, `gateway.local` → `192.168.4.1`; `host.local` → máy tính (qua bridge, cần `internet: true` hoặc `allow_host: true` trong `wifi`).

### 28.3 Runtime (Claude)
- **Firmware → bridge:**
  - `{"type":"wifi_cfg","mode":"sta","ssid":"PhongLab","pass":"<băm 8 hex>","channel":0}` khi `WiFi.begin`/`esp_wifi_connect`; `{"type":"wifi_cfg","mode":"off"}` khi ngắt.
  - Socket (id do firmware cấp, duy nhất trong node):
    - `{"type":"net_open","sock":3,"proto":"tcp|udp"}`;
    - `{"type":"net_connect","sock":3,"host":"broker.local","port":1883}` (host có thể là IP);
    - `{"type":"net_listen","sock":4,"port":80}` (TCP) / `{"type":"net_bind","sock":5,"port":4210}` (UDP);
    - `{"type":"net_send","sock":3,"hex":"…"}` (TCP, ≤ 1460 byte/tin);
    - `{"type":"net_sendto","sock":5,"host":"192.168.4.12","port":4210,"hex":"…"}`;
    - `{"type":"net_close","sock":3}`.
- **Bridge → firmware:**
  - `{"type":"wifi_state","state":"connected","ip":"192.168.4.11","gw":"192.168.4.1","mask":"255.255.255.0","dns":"192.168.4.1","rssi":-55,"channel":6}`;
  - hoặc `{"type":"wifi_state","state":"no_ssid|wrong_pass|disconnected","reason":201}`;
  - `{"type":"net_event","sock":3,"ev":"connected|refused|timeout|dns_fail|closed|reset|listening|in_use|blocked","msg":"…"}`;
  - `{"type":"net_accept","sock":4,"new":7,"ip":"192.168.4.12","port":50123}` — bridge cấp id mới từ 1000 trở lên để không trùng id firmware;
  - `{"type":"net_recv","sock":3,"hex":"…"}` (TCP), `{"type":"net_recv","sock":5,"hex":"…","ip":"…","port":4210}` (UDP).
- Firmware giữ bộ đệm nhận 8 KB/socket (tràn → `net_event reset` như TCP thật cạn bộ đệm, cảnh báo một lần).
- `connect()` của Arduino/lwIP **chặn** tới khi có `net_event` hoặc hết `timeout` (Arduino mặc định 3 s; lwIP theo `SO_SNDTIMEO`, mặc định 18 s như lwIP). Socket `O_NONBLOCK` trả `EINPROGRESS`.
- **Thư viện Arduino:** `WiFiClient` là `Client` chuẩn (`connect/write/print/available/read/peek/flush/stop/connected/setTimeout`), nên `PubSubClient` và `HTTPClient` của vhal chạy trên nó.
- **Ví dụ** `examples_multi/06_wifi_mqtt/`:
  - `sensor` (ESP32 + DHT22) publish `lab/temp` mỗi 2 s;
  - `fan` (ESP32 + relay) subscribe `lab/temp` và `lab/fan/cmd`: tự bật relay khi > 30 °C, hoặc theo lệnh "ON"/"OFF" publish từ UI;
  - `display` (ESP32 + LCD 1602) mở `WiFiServer` cổng 80 trả trang HTML nhỏ, gửi UDP broadcast "hello" mỗi 5 s.

### 28.4 Bridge (Codex)
- **Wi-Fi ảo:**
  - nhận `wifi_cfg` → so cấu hình `wifi` của dự án (lấy từ `project.system(files)["wifi"]`, runtime đã chuẩn hóa) → trả `wifi_state`;
  - IP theo 28.2;
  - node dừng → rời mạng, socket của nó đóng, đầu kia nhận `closed`.
- **TCP giữa node:**
  - `net_connect` tới IP/tên của node B có `net_listen` cổng đó → `net_accept` cho B, `connected` cho A, rồi chuyển `net_send` ↔ `net_recv`;
  - B không nghe → `refused` ngay; node B dừng → `timeout` sau 3 s (như máy tắt);
  - đóng một đầu → `closed` cho đầu kia.
- **UDP:** `net_sendto` tới IP/cổng có `net_bind` → `net_recv` kèm ip/port nguồn. Broadcast `192.168.4.255` → mọi node bind cổng đó (trừ người gửi).
- **MQTT broker** ở `192.168.4.1:1883`, nói đúng giao thức MQTT 3.1.1 trên dòng TCP ảo:
  - CONNECT/CONNACK, PUBLISH QoS 0/1 (PUBACK), SUBSCRIBE/SUBACK có wildcard `+`/`#`, UNSUBSCRIBE, PINGREQ, DISCONNECT;
  - retain, will message, keep-alive ×1,5 thì ngắt;
  - client id trùng → đá client cũ như mosquitto.
- **Tới máy tính / Internet** (chỉ khi AP của node có `internet: true` hoặc `wifi.allow_host`):
  - `net_connect` tới host thật → bridge mở socket thật (asyncio), chuyển dữ liệu hai chiều; DNS thật cho tên không thuộc `.local`;
  - không cho phép → `net_event blocked` "Dự án chưa cho ra Internet (bật trong cấu hình mạng)";
  - giới hạn 16 kết nối thật/node, chỉ TCP/UDP ra ngoài, không mở cổng nghe trên máy thật.
- **Trạng thái UI:**
  - `{"type":"net_status","nodes":[{"node","state","ssid","ip","rssi","socks":[{"sock","proto","local","remote","state","tx","rx"}]}]}` ≤ 2 lần/giây;
  - `{"type":"mqtt_log","items":[{"t","client","node","dir":"pub|sub","topic","payload","qos","retain"}]}` gom ≤ 10 lần/giây;
  - UI publish qua WS: `{"type":"mqtt_publish","topic","payload","retain"}` → broker phát như một client tên `ui`.
- **409:** node có `radio: true` hoặc `wifi: true` (runtime đánh dấu) + Firmware thật → câu như 27.4: "Wi-Fi/ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh".
- Browser không được gửi các tin `wifi_state`/`net_*` (allowlist).

### 28.5 UI (Gemini)
- **Cấu hình mạng** (menu Dự án → Mạng Wi-Fi):
  - bảng AP: SSID, mật khẩu, kênh, ô "Cho ra Internet";
  - không có AP nào → dòng "Nhận mọi SSID (mặc định)";
  - ghi vào `system.json → wifi` (dự án một board: `vhal.json → wifi`).
- **Bảng thuộc tính board ESP32:** trạng thái Wi-Fi (Chưa vào / Đang vào / Đã vào `PhongLab` · `192.168.4.11` / Sai mật khẩu…) cùng IP và danh sách socket đang mở.
- **Tab "Mạng"** (dock):
  - danh sách kết nối TCP/UDP (từ → tới, trạng thái, byte);
  - khung MQTT: luồng tin theo thời gian (topic, payload, ai gửi), lọc topic, ô publish (topic + payload + retain) → `mqtt_publish`.
- **Trên cảnh:** biểu tượng Wi-Fi trên board đã vào mạng (màu theo trạng thái).
- **Hook:** `__vhalNet.status(node)`, `__vhalNet.mqtt()`, `__vhalNet.publish(topic, payload)`.

### 28.6 Tiêu chí đóng G4b (nghiệm thu bằng chuột thật)
1. **Vào Wi-Fi:**
   - ví dụ 06 Run (không cấu hình) → cả 3 board "Đã vào" với IP 192.168.4.11–13;
   - thêm AP `PhongLab` mật khẩu khác code → board báo sai mật khẩu đúng câu; sửa code → vào được.
2. **MQTT:**
   - sensor publish `lab/temp` → tab Mạng hiện tin;
   - kéo DHT lên 35 °C → relay của fan đóng;
   - publish `lab/fan/cmd` = "OFF" từ ô publish → relay mở.
3. **TCP:** display mở cổng 80; một board khác (hoặc test) `GET /` → nhận HTML; tab Mạng hiện kết nối.
4. **UDP:** "hello" broadcast của display tới được node bind cổng đó.
5. **Internet:** mặc định `net_connect` tới `example.com` → `blocked` đúng câu; bật Internet → kết nối được (nghiệm thu tự chạy một server HTTP cục bộ ở `host.local`, không phụ thuộc mạng ngoài).
6. **Dừng board:** Stop display → client đang nối nhận `closed`; Run lại → vào mạng lại cùng IP.
7. **Firmware thật** → 409; zip → tải lại giữ `wifi`; hồi quy G1–G4a, H1, `ui_check`, `check_*`, `pytest bridge/tests` xanh.

## 29. Giai đoạn H2 — Cấu hình kiểu CubeMX: bảng chân, clock, ngoại vi; so với code và đấu dây (lộ trình: `coordination/ROADMAP.md`; nền: mục 13, 16, 23, 26)

### 29.1 Mục tiêu và phạm vi
Sinh viên thường hỏng ở bước cấu hình: để chân là ngõ vào rồi nối LED, bật PWM trên chân không có timer, sai baud, đặt clock vượt giới hạn chip, hoặc dùng ADC2 của ESP32 khi đang bật Wi-Fi. H2 thêm một **bảng cấu hình theo từng board**, giống CubeMX nhưng gọn, rồi **so ba nguồn** với nhau:
1. **Cấu hình dự án:** điều người dùng muốn. Lấy từ:
   - `pinout.json` do UI ghi (29.2);
   - nếu không có `pinout.json` thì đọc `.ioc` của CubeMX thật (chỉ đọc, không ghi `.ioc`).
2. **Code:** điều code khởi tạo, đọc tĩnh từ nguồn (29.3). Có số dòng, để click là nhảy tới code.
3. **Đo khi chạy:** điều firmware thật sự cấu hình lúc chạy, đo ở Mô phỏng nhanh (29.4). Bắt được cả các giá trị code tính lúc chạy, mà đọc tĩnh không thấy.

Ngoài ra còn so cấu hình (và code) với **đấu dây** (`vhal.json`, scene) và **khả năng thật của chân** (`boards.json`).

Mỗi chỗ lệch là một mục `issue` như H1 (26.3): `level`, `code`, `node`, `pin`, `message`, `why`, `fix`; có thêm `file`/`line` khi biết.

Không có cấu hình dự án (không `pinout.json`, không `.ioc`) vẫn có ích: bảng hiện **cấu hình do code đặt**, và vẫn so code ↔ đấu dây ↔ khả năng chân. Đây là trường hợp thường gặp ở sinh viên dùng Arduino.

Phạm vi:
- **Board:** 4 STM32 (F446, F411, L476, F103) và ESP32 (Arduino + IDF). Chỉ các chân có trong `boards.json → pins` (chân ra header).
- **Chức năng chân:** `gpio_out`, `gpio_in`, `exti`, `adc`, `pwm`, `uart`, `i2c`, `can`. Chưa có SPI, DAC, USB.
- **Clock:**
  - STM32: nguồn HSI/HSE/MSI (L4), PLL, chia AHB/APB1/APB2 → SYSCLK/HCLK/PCLK1/PCLK2;
  - ESP32: CPU 80/160/240 MHz.
- **Ngoại vi:** UART (baud, khung), I2C (tốc độ), timer PWM (PSC/ARR → tần số), ADC (độ phân giải).
- **Sinh code khởi tạo** từ cấu hình (29.3), đủ để từ bảng → code chạy được mà không lệch.

Không làm ở H2:
- DMA, NVIC priority, low-power, RTC/LSE, cấu hình middleware (FreeRTOS, USB, FATFS);
- ghi/xuất `.ioc` (để H4);
- SPI và chân không ra header.

### 29.2 `pinout.json` (Claude kiểm)
Mỗi board một file:
- dự án một board: ở gốc;
- dự án nhiều board: trong thư mục của node.

```json
{
  "version": 1,
  "board": "nucleo_f446re",
  "pins": {
    "PA5":  {"func": "gpio_out", "label": "LD2", "level": 0},
    "PC13": {"func": "exti", "edge": "falling", "pull": "none", "label": "B1"},
    "PA0":  {"func": "adc", "signal": "ADC1_IN0"},
    "PC8":  {"func": "pwm", "signal": "TIM3_CH3"},
    "PA2":  {"func": "uart", "signal": "USART2_TX"},
    "PA3":  {"func": "uart", "signal": "USART2_RX"}
  },
  "clock": {"source": "pll", "pll_src": "hsi", "m": 8, "n": 180, "p": 2, "ahb": 1, "apb1": 4, "apb2": 2},
  "periph": {
    "USART2": {"baud": 115200, "bits": 8, "parity": "none", "stop": 1},
    "I2C1": {"hz": 100000},
    "TIM3": {"psc": 89, "arr": 999},
    "ADC1": {"bits": 12}
  }
}
```
- `func` bắt buộc.
- `signal` bắt buộc với `adc`/`pwm`/`uart`/`i2c`/`can`, và phải là chức năng thật của chân:
  - `adc`/`pwm`: có trong `pins[i].funcs`;
  - `uart`/`i2c`/`can`: chân có trong `uarts`/`i2cs`/`cans` của board, đúng vai TX/RX/SDA/SCL.
- `pull`: `none|up|down` (mặc định `none`).
- `edge` (chỉ `exti`): `rising|falling|both`.
- `level` (chỉ `gpio_out`): 0/1, mức đầu.
- `od` (chỉ `gpio_out`): `true` = open-drain.
- `label`: tối đa 24 ký tự `[A-Za-z0-9_]`. Sinh code dùng làm `#define <label>_Pin`, như CubeMX.
- **`clock` dạng gọn:** `{"sysclk_mhz": 84}` cũng hợp lệ; runtime tự chọn PLL.
  - ESP32: `{"cpu_mhz": 240}`.
  - Không có `clock`: chip chạy clock khởi động (F4 HSI 16 MHz, L4 MSI 4 MHz, F1 HSI 8 MHz; ESP32 Arduino 240 MHz, ESP-IDF 160 MHz như `sdkconfig` mặc định). Giá trị ghi trong `boards.json → clock.reset_mhz`.
- **`periph`:** khóa là tên ngoại vi; chỉ ngoại vi có chân dùng tới mới cần.
- `.ioc` được chuyển sang cùng dạng này khi đọc:
  - `PA5.Signal=GPIO_Output` → `gpio_out`; `GPXTI13` → `exti`; `S_TIM3_CH3` → `pwm TIM3_CH3`; `ADCx_INy` → `adc`; `USART2_TX` → `uart`;
  - `PA5.GPIO_Label`, `GPIO_PuPd`, `GPIO_ModeDefaultEXTI` (cạnh);
  - `RCC.*` (PLLM/PLLN/PLLP, `SYSCLKSource`, `AHBCLKDivider`, `APB1CLKDivider`, …, hoặc `SYSCLKFreq_VALUE`);
  - `USARTx.BaudRate`/`WordLength`/`Parity`/`StopBits`, `I2Cx.ClockSpeed`, `TIMx.Prescaler`/`Period`, `ADCx.Resolution`.
  - Khóa không hiểu thì bỏ qua và ghi vào `ignored`.
- **Lỗi file:**
  - JSON hỏng, sai `version`, `board` khác board của node, chân không có, `signal` không thuộc chân, hai chức năng trên một chân, label trùng;
  - các lỗi này vào `config_report().errors`, và **không chặn Run** (khác lỗi đấu dây).
- Có cả `pinout.json` và `.ioc` → dùng `pinout.json`, kèm info "`.ioc` bị bỏ qua vì đã có pinout.json".

### 29.3 Runtime (Claude)
- **`project.pin_choices(board)`** → với mỗi chân, danh sách chức năng chọn được: `[{"func","signal","ok":true}]`, kèm chức năng **không** chọn được và lý do. Ví dụ:
  - PA4 của F446 không có PWM: "PA4 không nối timer nào; chân PWM gần nhất: PA6 (TIM3_CH1), PA7 (TIM3_CH2)";
  - GPIO34 của ESP32 không có `gpio_out`: "GPIO34–39 chỉ vào".
  UI dùng danh sách này cho menu của chân.
- **`project.clock_tree(board, clock)`** → `{"sysclk","hclk","pclk1","pclk2","timclk1","timclk2","max":{...},"errors":[...]}`. Có giới hạn theo chip (F446 180/45/90 MHz, F411 100/50/100, L476 80/80/80, F103 72/36/72) và kiểm dải của PLL M/N/P (VCO input/output). Code HAL dùng lại cùng phép tính.
- **Đọc code tĩnh** (`config_from_code`, best-effort, có `file`/`line`):
  - **HAL (CubeMX và viết tay):**
    - `GPIO_InitStruct.Pin = A|B; .Mode = GPIO_MODE_*; .Pull = …; HAL_GPIO_Init(GPIOx, &…)`;
    - `huartN.Instance = USARTn; .Init.BaudRate = …`;
    - `hi2cN.Init.ClockSpeed`/`Timing`;
    - `htimN.Init.Prescaler`/`Period` + `HAL_TIM_PWM_ConfigChannel(…, TIM_CHANNEL_k)` + chân AF trong `HAL_*_MspInit`;
    - `RCC_OscInitStruct.PLL.PLLM/N/P`, `RCC_ClkInitStruct.*CLKDivider`;
    - `#define LD2_Pin GPIO_PIN_5` / `LD2_GPIO_Port GPIOA` (dùng `main.h`).
  - **Arduino:**
    - `pinMode(p, OUTPUT|INPUT|INPUT_PULLUP|INPUT_PULLDOWN)`, `attachInterrupt(digitalPinToInterrupt(p), …, RISING|FALLING|CHANGE)`;
    - `analogRead(p)`, `analogWrite(p)`, `ledcAttach`/`ledcAttachPin`/`ledcSetup`;
    - `Serial.begin(b)`, `SerialN.begin(b, cfg, rx, tx)`, `Wire.begin(sda, scl)`, `Wire.setClock(hz)`;
    - `setCpuFrequencyMhz(m)`.
    - Hằng: `#define`/`const int` một tầng. Biểu thức phức tạp hơn → `"value": null, "why": "tính lúc chạy"`.
  - **ESP-IDF:**
    - `gpio_config_t` (`pin_bit_mask`, `mode`, `pull_*`, `intr_type`), `gpio_set_direction`;
    - `uart_param_config` + `uart_set_pin`, `i2c_param_config` (`master.clk_speed`), `ledc_timer_config`/`ledc_channel_config`, `adc1_config_channel_atten`/`adc_oneshot_config_channel`.
- **Firmware native phát thêm** (cùng kênh tin, không đổi tin cũ):
  - `{"type":"gpio_cfg","pin":"PA5","mode":"out|out_od|in|exti|analog|af","pull":"none|up|down","edge":"rising|falling|both","af":"TIM3_CH3","ts":…}`:
    - khi `HAL_GPIO_Init`, `pinMode`, `gpio_config`, `ledcAttach`, `analogRead` lần đầu;
    - chỉ phát khi khác lần trước.
  - `{"type":"clock","sysclk":180000000,"hclk":…,"pclk1":…,"pclk2":…,"ts":…}`: khi khởi động và mỗi lần `HAL_RCC_ClockConfig`/`setCpuFrequencyMhz`.
  - `{"type":"pwm_cfg","pin":"PC8","timer":"TIM3","ch":3,"hz":1000.0,"ts":…}`: khi `HAL_TIM_PWM_Start` và khi PSC/ARR đổi; ESP32 LEDC tương tự.
  - `uart_cfg`/`i2c_cfg` (G2/G3) giữ nguyên, dùng làm số đo baud/tốc độ.
- **`project.config_report(files, measured=None)`:**
  - Trả về:
    ```json
    {"nodes":[{"id","board","source":"pinout|ioc|code","file","pins":[…],"clock":{…},"periph":[…],"issues":[…]}],
     "errors":[…], "issues":[…], "summary":{"error":0,"warning":0,"info":0}}
    ```
  - `pins[i] = {"pin","label","cfg":{…}|null,"code":{…,"file","line"}|null,"measured":{…}|null,"wired":[{"slot","part","role"}],"state":"ok|mismatch|unused|conflict"}`.
  - `measured` là dict mà bridge gom theo node: `{"gpio":{pin:{…}},"clock":{…},"pwm":{pin:{…}},"uart":{port:{…}},"i2c":{port:{…}}}`.
  - Đã có `measured` thì "đo khi chạy" đè "code" khi so (code có thể tính lúc chạy). Mục `issue` ghi nguồn: `"from": "code|measured"`.
- **Mã `issue`** (danh sách đóng; câu tiếng Việt có tên chân/label/linh kiện):

  | `code` | Mức | Khi nào |
  | :--- | :--- | :--- |
  | `cfg_code_mode` | warning | chức năng chân trong cấu hình ≠ code/đo (VD cấu hình `gpio_out`, code để `INPUT`) |
  | `cfg_not_init` | warning | cấu hình có chức năng, code không khởi tạo chân đó (code CubeMX thiếu `MX_…_Init`) |
  | `code_extra` | info | code dùng chân không có trong cấu hình (chỉ khi có cấu hình) |
  | `cfg_baud` / `cfg_i2c_hz` / `cfg_pwm_hz` / `cfg_clock` | warning | giá trị trong cấu hình ≠ code/đo; ghi cả hai số |
  | `func_unavailable` | error | chức năng không có trên chân (VD PWM trên PA4, `OUTPUT` trên GPIO34). Kèm `alt`: các chân thay thế |
  | `pin_conflict` | error | hai chức năng trên cùng chân (VD USART1_TX và TIM1_CH2 trên PA9, hoặc code `pinMode(2,OUTPUT)` trên chân đang là SDA) |
  | `wired_mode` | error/warning | linh kiện nối vào chân có chế độ không hợp (bảng dưới) |
  | `wired_bus` | warning | dây UART/I2C/CAN của linh kiện hoặc giữa board nằm trên chân mà ngoại vi code dùng không phải chân đó (VD dây ở PA9/PA10 mà code chỉ mở USART2) |
  | `clock_over` | error | SYSCLK/HCLK/PCLK vượt giới hạn chip, hoặc PLL ngoài dải |
  | `baud_error` | warning | sai số baud thật theo PCLK > 2 % ("ngoài đời dễ lỗi khung"); ghi baud thực tế |
  | `esp32_adc2_wifi` | warning | `analogRead` trên chân ADC2 trong khi node dùng Wi-Fi |
  | `esp32_flash_pin` | error | dùng GPIO6–11 (nối flash) |
  | `strap_pin` | info | dùng lại từ H1 nếu có; không lặp mục |

  `wired_mode` theo vai chân của linh kiện (`parts()` đã có `role`):
  - **out của MCU** (LED, relay, buzzer, servo, ULN2003…) nối chân `gpio_in`/`adc` → warning: "LED `led1` nối PA5 sẽ không sáng: PA5 đang là ngõ vào";
  - **servo/động cơ cần PWM** nối chân không PWM → warning;
  - **in của MCU** (nút, PIR, ECHO…) nối chân `gpio_out` → error "nút `btn1` nối PC13 đang xuất mức: nhấn nút sẽ chập chân ra";
  - **cảm biến analog** nối chân không `adc` → warning "analogRead trên chân không phải ADC";
  - **I2C** nối chân không phải SDA/SCL của ngoại vi I2C nào → error.
- **`project.config_codegen(files, node, style=None)`** → `{"style":"hal|arduino|idf","files":[{"path","content"}],"snippet":"…"}`:
  - HAL: `main.h` (`#define <label>_Pin/_GPIO_Port`), `SystemClock_Config`, `MX_GPIO_Init`, `MX_USARTx_UART_Init`, `MX_I2Cx_Init`, `MX_TIMx_Init` (+ `HAL_TIM_MspPostInit`), `MX_ADCx_Init`, theo đúng bố cục CubeMX (`USER CODE BEGIN/END` giữ chỗ cho code người dùng).
  - Arduino: khối `setup()` (`pinMode`, `Serial.begin`, `Wire.begin`, `ledcAttach`, `setCpuFrequencyMhz`).
  - IDF: hàm `vhal_board_init()` (`gpio_config`, `uart_param_config`…).
  - Code sinh ra phải **biên dịch được và cho `config_report` không lệch** (test trong `check_project`).
- **Dạng dữ liệu đã chốt** (runtime xong 2026-11-29, `c-runtime/project/config.py`):
  - **`pin_choices(board)`:**
    - trả `{"board","mcu","pins":{pin:[{"func","signal","ok","why"?}]}}`;
    - mục `ok` đứng trước;
    - ESP32 có thêm `adc` `ADC2_CHn` và `pwm` `LEDC`.
  - **`clock_tree`:**
    - mọi tần số tính bằng Hz;
    - trả thêm `config`: clock đầy đủ đã giải từ dạng gọn, UI hiện M/N/P từ đây;
    - `errors` là mục `issue` (`code` = `clock_over`).
  - **`config_report`:**
    - mục `node` có thêm `style` (`hal|arduino|idf`), `ignored` (khóa `.ioc` bỏ qua), `wifi` và `has_measured`;
    - `clock` = `{"config": tree|null, "code": tree + {file, line, source:"code|reset"}, "measured": {...}|null}`;
    - `periph[i]` = `{"name","kind":"uart|i2c|tim|adc|can","cfg","code","measured","state"}`; TIM có thêm `hz` tính sẵn;
    - `pins[i].code` có thêm `also` khi code đặt chân nhiều lần.
  - **Trường của issue:**
    - `alt` = `[{"pin","signal"}]`: cùng ngoại vi với tín hiệu cấu hình (VD TIM3) đứng trước, rồi tới chân gần nhất;
    - `baud_error` có `actual` (baud thật);
    - `wired_mode` có `slot`.
  - **`errors`** = `[{"node","file","message"}]`.
  - **`config_codegen`:**
    - trả `{"style","files":[{path,content}],"snippet","notes","source"}`;
    - HAL:
      - sinh 3 file `main.c`, `main.h`, `stm32xxxx_hal_msp.c`, đặt theo bố cục sẵn có (`Core/Src` + `Core/Inc` nếu dự án có `Core/`);
      - runtime **tự giữ** nội dung `USER CODE BEGIN/END` của file cũ, nên UI chỉ cần ghi đè các file trả về;
      - `notes` báo khi file cũ không có `USER CODE` (nội dung cũ sẽ mất, dùng Undo để lấy lại).
    - Arduino/IDF:
      - thay khối `// VHAL CONFIG BEGIN … END` trong `.ino` / file có `app_main`;
      - thêm lời gọi `vhal_config_init()` / `vhal_board_init()` ở đầu `setup()` / `app_main()`.
  - **`uart_cfg`** nay phát cho **mọi** lần khởi tạo UART: UART không có dây thì `tx`/`rx` có thể rỗng. Bridge G2 bỏ qua các tin này vì không có dây.
  - **`gpio_cfg` của STM32:**
    - `af` là số AF (`"AF2"`); runtime đổi sang tín hiệu thật theo bảng AF, VD `PC8 AF2` → `TIM3_CH3`;
    - F1 không có số AF nên `af` rỗng.
- **Ví dụ:**
  - `examples/nucleo_f446re/05_cubemx_uart_adc_dma` có `.ioc` → không lệch;
  - thêm `examples/nucleo_f446re/11_h2_config_mistakes`: cố ý PWM trên PA4, LED trên chân `INPUT`, baud 9600 ≠ 115200, clock 200 MHz;
  - thêm `examples/esp32_arduino/12_h2_pins`: GPIO34 `OUTPUT`, ADC2 + Wi-Fi.
- **Test:** `t_h2` (tĩnh, bảng mã issue, `.ioc` → dạng chuẩn, `clock_tree`, `pin_choices`, codegen biên dịch + không lệch) và `t_h2_native` (tin `gpio_cfg`/`clock`/`pwm_cfg` khớp code, `measured` bắt được baud tính lúc chạy).

### 29.4 Bridge (Codex)
- **API:**
  - `POST /api/project/config` `{files, node?}` → `config_report(files, measured)`, với `measured` là số đo mới nhất bridge giữ cho các node đang chạy hoặc vừa chạy;
  - `GET` cùng đường dẫn dùng dự án đang mở (như `/api/project/system`);
  - `POST /api/project/config/codegen` `{files, node, style?}` → `config_codegen`;
  - `GET /api/project/pin_choices?board=…` → `pin_choices`;
  - `POST /api/project/clock_tree` `{board, clock}` → `clock_tree`.
  - Lỗi đầu vào trả 4xx kèm câu tiếng Việt.
- **Đo khi chạy:**
  - gom `gpio_cfg`/`clock`/`pwm_cfg`/`uart_cfg`/`i2c_cfg` của từng node (Mô phỏng nhanh) vào `measured[node]`;
  - giữ sau khi Stop (UI ghi "đo ở lần chạy trước"); Run mới thì xóa của node đó;
  - phát `{"type":"config_status","node","report":<mục node trong config_report>}` khi kết quả đổi, ≤ 2 lần/giây, chỉ khi đổi (như `net_status`).
- Tin `gpio_cfg`/`clock`/`pwm_cfg` **vẫn chuyển lên UI** như tin thường (UI có thể dùng). Browser không được gửi `config_status` (allowlist).
- Firmware thật (Renode/QEMU): chỉ đọc tĩnh, không có "đo khi chạy". Báo cáo ghi `"measured": null` và câu "Đo khi chạy chỉ có ở Mô phỏng nhanh". Không 409.
- `pinout.json` đi theo dự án như `vhal.json`: zip, examples, upload thư mục; **không** đưa vào danh sách nguồn biên dịch.

### 29.5 UI (Gemini)
- **Công cụ "Cấu hình"** của board đang chọn (dự án nhiều board thì theo board đang chọn trên cảnh hoặc cây file):
  - **Vị trí theo bố cục U1 (mục 30):** một mục mới `#dock-tab-config` "🧩 Cấu hình" trong menu **Công cụ ▾**. Mục này mở trong bảng công cụ dưới bàn (`#studio-dock`), ghim được như các công cụ khác. Ctrl+K cũng có mục "Cấu hình chân/clock" (từ khóa `cau hinh pinout clock cubemx`).
  - Ngăn phải vẫn chỉ có Code/Serial. Click `file:line` thì mở ngăn phải ở tab Code và nhảy tới dòng.
  - Ở 1366×768, bảng chân và ba cột so sánh phải nằm trong bảng công cụ: cuộn dọc bên trong, không tràn ngang.
  - **Sơ đồ chân:**
    - các header theo `boards.json → layout` (Morpho/Arduino của Nucleo, hai hàng của ESP32 và Blue Pill);
    - mỗi chân tô màu theo chức năng (chú thích màu), hiện label;
    - chân lệch có viền đỏ/vàng.
  - **Click chân → menu chức năng** lấy từ `pin_choices`:
    - chức năng không được thì xám, kèm lý do;
    - chọn xong → ghi `pinout.json`;
    - có ô label, pull, cạnh EXTI, mức đầu.
    - Chưa có `pinout.json` thì lần sửa đầu hỏi "Tạo pinout.json từ cấu hình hiện tại (code/.ioc)?". Chọn Có → chép hết rồi sửa.
  - **Clock:**
    - chọn nguồn, PLL M/N/P (hoặc ô "SYSCLK muốn có (MHz)"), các bộ chia;
    - hiện SYSCLK/HCLK/PCLK1/PCLK2 từ `clock_tree`;
    - vượt giới hạn → đỏ, kèm câu;
    - ESP32: chọn 80/160/240.
  - **Ngoại vi:** bảng UART (baud, khung), I2C (tốc độ), TIM (PSC/ARR → Hz), ADC (bit), chỉ những ngoại vi có chân dùng.
  - **Ba cột so sánh** "Cấu hình | Code | Đo khi chạy" cho mỗi chân/ngoại vi/clock; ô lệch tô màu.
  - **Danh sách lệch:**
    - mỗi mục có `message`, bấm mở "Vì sao / Cách sửa";
    - click mục → chọn chân trên sơ đồ và **nhảy tới `file:line`** trong editor;
    - mục có `alt` hiện nút "Dùng PA6" → sửa cấu hình (không sửa code).
  - **Nút "Sinh code":**
    - gọi codegen, hiện khung xem trước;
    - "Chèn vào dự án" chỉ ghi/ghi đè file sau khi người dùng xác nhận, và có Undo;
    - với HAL, chỉ thay phần ngoài `USER CODE BEGIN/END`.
- **Trên cảnh:** board có lệch mức error/warning hiện huy hiệu "Cấu hình" (khác huy hiệu điện của H1); click → mở tab.
- **Báo cáo khả thi (H1)** có thêm nhóm "Cấu hình chân/clock" lấy từ `config_report` (chỉ hiện, không đổi định dạng H1).
- **Hook:** `__vhalConfig.report(node)`, `__vhalConfig.choices(pin)`, `__vhalConfig.select(pin)`, `__vhalConfig.pinout(node)`.

### 29.6 Không đổi
- Run/Grade vẫn chạy như trước khi có lệch cấu hình. Lệch chỉ là mục báo cáo, không chặn và không làm mô phỏng ra giá trị sai.
- Dự án cũ không có `pinout.json` mở và chạy y như trước.
- Chấm bài (lab) không dùng `config_report`.

### 29.7 Tiêu chí đóng H2 (nghiệm thu bằng chuột thật)
1. **`.ioc` thật:**
   - mở ví dụ 05 → tab Cấu hình hiện nguồn ".ioc", PA5 = LD2 (gpio_out), PC13 = B1 (EXTI), PC8 = TIM3_CH3, USART2 115200, SYSCLK 180 MHz;
   - danh sách lệch rỗng;
   - Run → cột "Đo khi chạy" có 180 MHz, 115200 và PWM của PC8.
2. **Lệch code:**
   - sửa `BaudRate = 9600` trong `main.c` → mục `cfg_baud` có `main.c:<dòng>`;
   - click → editor nhảy đúng dòng; sửa lại → mục mất.
3. **Lệch đấu dây:**
   - trên bảng chân, đổi PA5 sang `gpio_in` → hỏi tạo `pinout.json` → Có;
   - xuất hiện `cfg_code_mode`, và `wired_mode` nếu LED nối PA5 trên cảnh;
   - Undo → về như cũ.
4. **Chân không có chức năng:**
   - menu của PA4 (F446) có PWM xám kèm lý do;
   - ví dụ 11 → `func_unavailable` có nút "Dùng PA6" → bấm → `pinout.json` đổi.
5. **Clock:**
   - đặt SYSCLK 200 MHz trên F446 → đỏ `clock_over`;
   - đặt HSI 16 MHz + USART 921600 → `baud_error` ghi baud thực tế.
6. **ESP32 (ví dụ 12):**
   - GPIO34 `OUTPUT` → `func_unavailable`;
   - `analogRead` GPIO4 + Wi-Fi → `esp32_adc2_wifi`.
7. **Giá trị tính lúc chạy:**
   - code `Serial.begin(baud)` với `baud` đọc từ biến → cột Code "tính lúc chạy";
   - Run → cột Đo hiện 9600, mục `cfg_baud` (`from: measured`) xuất hiện trực tiếp.
8. **Sinh code:**
   - dự án F446 trống: chọn PA5 `gpio_out` LED, USART2 115200, SYSCLK 84 MHz → Sinh code → Chèn;
   - Run chạy được, lệch rỗng, cột Đo khớp.
9. **Dự án nhiều board:** mỗi node có `pinout.json` riêng; tab theo board đang chọn.
10. **Hồi quy:** zip → tải lại giữ `pinout.json`; G1–G4, H1, `ui_check`, `check_*`, `pytest bridge/tests` xanh.

## 30. Giai đoạn U1 — Làm lại UI/UX: bàn mạch trung tâm, ngăn Code phải, Công cụ ▾, Ctrl+K, Nối theo code (lộ trình: `coordination/ROADMAP.md`; nền: `coordination/UX_REVIEW_NEWBIE.md`, `coordination/U1_INTERVIEW.md`, mục 22)

### 30.1 Mục tiêu và nguyên tắc
Review người mới (2026-11-28) kết luận: tool đủ mạnh nhưng khó làm quen. Các vấn đề chính:
- topbar dày nút;
- 7 tab dock ngang hàng;
- mở Code thì bàn còn 1/3 màn hình;
- thuật ngữ nội bộ lộ ra;
- không có đường đi sau khi đặt board.

Chủ dự án đã chốt hướng mới qua phỏng vấn (`U1_INTERVIEW.md`):
- **đối tượng:** sinh viên khá / đồ án; **màn hình chuẩn:** 1366×768;
- **bố cục:** bàn mạch trung tâm; Code + Serial ở ngăn phải;
- **phong cách:** phẳng tối giản; nền theo hệ thống + nút đổi;
- **công cụ sâu:** trong "Công cụ ▾";
- **bàn mạch:** 2D mặc định, nhớ lựa chọn;
- **linh kiện:** bảng thu gọn + Ctrl+K;
- **nối dây:** click chân → chân, thêm "Nối theo code";
- **lần đầu dùng:** hai nút lớn + tour ngắn + gợi ý sau Run;
- **ngôn ngữ:** tiếng Việt + tooltip tiếng Anh.

Nguyên tắc:
- **Không bỏ chức năng nào.** Mọi tính năng F1–H1, G1–G4 vẫn tới được, nhiều nhất 2 click từ màn chính.
- **Học bố cục, không chép nhận diện:** tham khảo Wokwi / Tinkercad / Figma / Arduino IDE 2 về luồng; màu, icon, chữ là của VHAL.
- **Giữ hợp đồng test:**
  - giữ id DOM, hook (`__vhalStudio`, `__vhalScene3d`, `__vhalNet`, `__vhalPower`, …) và `openDockTab(name)`. Tab cũ nay ở trong ngăn phải hoặc "Công cụ ▾", nên `openDockTab` mở đúng chỗ mới;
  - trạng thái firmware hiện tiếng Việt, nhưng `#fw-status-text` có `data-state="running|stopped|compiling|error"`;
  - test cũ so `textContent === 'running'` thì sửa sang `dataset.state`. Đây là thay đổi test duy nhất được phép hàng loạt.
- **Chia hai đợt:**
  - U1a: khung giao diện;
  - U1b: tìm linh kiện, người mới, Nối theo code.
  Mỗi đợt có nghiệm thu riêng.

### 30.2 U1a — Khung giao diện (Gemini, `web-ui/`)
- **Bố cục 1366×768:**
  ```
  +----------------------------------------------------------------+
  | ☰ VHAL  Dự án▾  Mẫu▾  ↶ ↷ |  [▶ Chạy] [■]  Nhanh|Thật | Công cụ▾ ◐ ●|
  +------+-----------------------------------------+---------------+
  | Linh |  thanh bàn: 2D|3D  Vừa khung  Thao tác⋯ |  NGĂN PHẢI    |
  | kiện |                                         |  (đóng/mở)    |
  | (thu |          BÀN MẠCH                       |  Thuộc tính   |
  | gọn  |                                         |  | Code       |
  | được)|                                         |  | Serial     |
  +------+-----------------------------------------+---------------+
  | thanh trạng thái: Đã nối máy chủ · ESP32 · Đã dừng · 0 cảnh báo |
  +----------------------------------------------------------------+
  ```
- **Topbar** (≤ 1 hàng, không tràn ở 1366):
  - **"Dự án ▾"** gom Mới / Mở / Mở gần đây / Mở thư mục / Mở zip / Lưu / Xuất zip / Mạng Wi-Fi;
  - **"Mẫu ▾"** (menu mẫu + bài tập hiện có);
  - Undo / Redo;
  - **Chạy / Dừng**, nhóm với lựa chọn engine "Nhanh | Thật";
  - **"Công cụ ▾"**;
  - nút đổi sáng/tối **◐**;
  - chấm kết nối **●** (tooltip "Đã nối máy chủ").
  - "Khả thi" và "Demo" vào "Công cụ ▾"; tên dự án / board ở thanh trạng thái.
  - Menu xổ xuống phải nhìn thấy được (bài học U0: không `overflow:hidden` trên thanh chứa menu).
- **Bảng linh kiện trái:**
  - rộng 240 px; nút « thu gọn thành dải icon 44 px;
  - nhớ trạng thái (`localStorage`).
  - (Nội dung bên trong làm ở U1b.)
- **Ngăn phải:**
  - rộng 360 px, kéo được 300 px – 55 % màn hình; nút ⤢ phóng to toàn vùng bàn;
  - có các tab **Thuộc tính · Code · Serial**:
    - chọn vật trên bàn → tab Thuộc tính;
    - bấm `</> Code`, double-click board, hoặc Run khi đang có lỗi biên dịch → tab Code;
    - Run thành công lần đầu của phiên → tab Serial;
  - Code có cây file thu gọn được ở đầu ngăn (dropdown file + nút ⋯), log biên dịch nằm dưới editor (gập được);
  - Serial: ô nhập + baud + chọn node như cũ;
  - đóng ngăn → bàn rộng hết; nhớ độ rộng và trạng thái.
- **"Công cụ ▾":**
  - các mục: Bus · Nguồn · Mạng · Đấu dây (bảng) · Bảng mạch · Khả thi · Bài tập · Demo · (H2: Cấu hình chân).
  - Mỗi công cụ mở thành **panel nổi/neo dưới bàn**, cao 40 % màn, có ✕ và nút **📌 Ghim**. Công cụ đã ghim hiện thành tab nhỏ ở mép dưới bàn.
  - **Tự gợi ý:**
    - mục có cảnh báo (điện H1, bus G3, mạng G4) có chấm màu trên "Công cụ ▾" và trong menu;
    - dự án có Wi-Fi/ESP-NOW thì "Mạng" có huy hiệu; dự án có link bus thì "Bus" có huy hiệu.
    - Không tự mở panel, chỉ báo.
- **Bàn:**
  - **2D mặc định** lần đầu; nhớ lựa chọn 2D/3D;
  - các nút Hiện điểm gắn / Vỏ trong suốt / Nhìn từ trên vào menu **"Thao tác ⋯"**, kèm danh sách phím tắt.
  - Dòng phím tắt dài cũ bỏ đi; thay bằng tooltip ngắn của thao tác đang làm (VD đang nối dây: "Click chân thứ hai · Esc để hủy").
- **Chủ đề màu:**
  - biến CSS cho hai bộ `light` / `dark`; mặc định theo `prefers-color-scheme`; nút ◐ đổi và nhớ;
  - phong cách phẳng tối giản: một màu nhấn, viền 1 px trung tính, bo 6 px, chữ 13 px (bảng) / 14 px (nội dung), khoảng cách 4/8/12/16;
  - dây, chân, nhãn trên bàn 2D/3D phải đủ tương phản ở cả hai nền (kiểm WCAG AA cho chữ).
- **Thanh trạng thái dưới:**
  - kết nối máy chủ;
  - board / node đang chọn;
  - trạng thái firmware tiếng Việt (Đang biên dịch · Đang chạy · Đã dừng · Lỗi), có `data-state`;
  - số cảnh báo (click → mở công cụ tương ứng);
  - thời gian build.
- **Ngôn ngữ:**
  - nhãn tiếng Việt ngắn; thuật ngữ chuẩn giữ nguyên (GPIO, UART, PWM, I2C, CAN, MQTT, ADC);
  - tooltip có tiếng Anh, VD "Chạy (Run) — Ctrl+Enter";
  - ẩn khóa nội bộ (`buttons.0`, `type/key`, `scene.json`/`vhal.json` trong cây file → nhóm "Tệp hệ thống" gập sẵn).
  - MAC / ESP-NOW trong thuộc tính ESP32 vào mục "Nâng cao" gập sẵn.

### 30.3 U1b — Linh kiện, người mới, Nối theo code
- **Runtime (Claude):**
  - `parts()` thêm cho mỗi part:
    - `group`: `board|sense|input|display|actuator|comm|material|visual`;
    - `tags`: từ đồng nghĩa tiếng Việt và tiếng Anh, không dấu cũng được (PIR: "chuyển động, có người, motion"; DHT: "nhiệt độ, độ ẩm, temperature, humidity"…);
    - `popular`: `true` cho ESP32, NUCLEO-F446RE, LED, nút, biến trở, PIR, DHT22, relay, servo, LCD 1602, OLED.
    - Không đổi `category` cũ.
  - Thêm `title`: tên hiển thị, chức năng trước, mã sau (VD "Cảm biến nhiệt độ & độ ẩm — DHT11/DHT22"). UI hiện `title`; `name`, `type`, `category` giữ nguyên (test cũ dò theo `name`). Ở gốc thêm `groups` (nhãn nhóm) và `popular_boards` (`esp32_arduino`, `nucleo_f446re`).
  - `project.code_pins(files, node)` → `{"constants":[{"name":"PIR_PIN","pin":"GPIO4","file","line","guess":{"type":"pir","role":"out"}|null}],"unresolved":[…]}`:
    - đọc `#define X n`, `const int/uint8_t X = n;`, `#define X_Pin GPIO_PIN_n` + `X_GPIO_Port GPIOx`, `gpio_num_t X = GPIO_NUM_n`;
    - đổi số chân Arduino/ESP32 sang tên chân board;
    - đoán linh kiện theo tên hằng (PIR, LED, BTN/BUTTON/NUT, DHT, SERVO, RELAY, BUZ, TRIG/ECHO, POT, LDR…).
  - `project.pin_defines(files, node, style=None)` → các dòng `#define <TÊN>_PIN <chân>` (Arduino/IDF) hoặc `#define <Tên>_Pin GPIO_PIN_n` / `_GPIO_Port` (HAL) cho các linh kiện đã nối. Dùng chung bộ đọc với H2 29.3.
  - Test `t_u1` trong `check_project`.
- **Bridge (Codex):**
  - `/api/parts` chuyển các khóa mới;
  - `POST /api/project/code_pins` `{files, node}`;
  - `POST /api/project/pin_defines` `{files, node, style?}`;
  - test `test_phase_u1.py`.
- **UI (Gemini):**
  - **Bảng linh kiện:**
    - ô tìm trên cùng; tab **Hay dùng · Tất cả · Vật liệu**;
    - trong "Tất cả" nhóm theo `group` (Board · Cảm nhận · Nhập liệu · Hiển thị · Điều khiển · Giao tiếp & thời gian), "Chỉ hình" gập cuối;
    - bỏ nhãn "mô phỏng" lặp lại ở mọi mục (chỉ đánh dấu mục *chưa* mô phỏng);
    - "0/8" → tooltip "Đã dùng 0 / tối đa 8", chỉ hiện khi ≥ 1;
    - thẻ board có một dòng mô tả ("Có Wi-Fi · viết kiểu Arduino / ESP-IDF", "C/HAL · 180 MHz").
  - **Ctrl+K** (hoặc nút 🔍 trên thanh bàn): hộp tìm kiểu command palette.
    - Tìm không dấu, theo `name`, `tags`, mã.
    - Kết quả gồm linh kiện (Enter = thêm vào bàn) **và lệnh** (Chạy, Dừng, Mở mẫu…, mở công cụ, đổi 2D/3D, đổi sáng/tối).
    - Điều khiển hoàn toàn bằng phím.
  - **Nối dây click chân → chân:**
    - khi bắt đầu từ một chân, chân hợp lệ sáng lên, chân không hợp lệ mờ;
    - rê chuột lên chân → nhãn tên chân + chức năng (VD "GPIO4 · PWM · ADC2");
    - Esc hủy.
    - Dropdown trong Thuộc tính và "Tự nối tín hiệu" (U0) giữ làm cách phụ.
  - **Ô "Nối theo code"** (thanh bàn hoặc Thuộc tính board), bật/tắt, nhớ theo dự án:
    - bật → sau mỗi lần sửa code (debounce), gọi `code_pins`;
    - với hằng có `guess` khớp **đúng một** linh kiện cùng loại chưa nối → đề xuất "PIR_PIN = GPIO4 → nối OUT của PIR?" với nút **Áp dụng tất cả** / từng mục, có Undo;
    - không tự sửa dây đã nối khác chân mà chỉ báo lệch ("Code dùng GPIO4, dây đang ở GPIO5").
    - **Chiều ngược:** nút "Chèn #define chân vào code" gọi `pin_defines`, xem trước rồi chèn ở đầu file chính; có Undo.
  - **Lần đầu:**
    - bàn trống có hai nút lớn:
      - **"Thử dự án mẫu"**: mở hộp thẻ theo ý tưởng, mỗi thẻ có ảnh chụp cảnh, mô tả 1 dòng, board, độ khó; dùng ví dụ sẵn có (05_lcd_dht_servo, 07_barrier, 08_smart_home, 05_espnow, 06_wifi_mqtt, 10_h1_power_demo…);
      - **"Tự lắp mạch"**: mở bảng linh kiện ở tab Board.
    - **Tour 3–4 bước:**
      - lần đầu mở trang; tô sáng Bảng linh kiện → Bàn → Chạy → Công cụ ▾;
      - có Bỏ qua / Tiếp; xem lại từ menu ☰ "Hướng dẫn nhanh"; nhớ đã xem.
    - **Sau Run thành công lần đầu của dự án:**
      - Serial tự mở;
      - thẻ nhỏ trên bàn: "Đang chạy — thử: bấm PIR · kéo nhiệt độ DHT · …", sinh từ linh kiện có điều khiển trực tiếp;
      - Serial trống 3 s thì hiện dòng mờ "Chưa nhận dữ liệu — chương trình cần `Serial.println(...)` / `printf(...)`".
  - **Thẻ thông tin linh kiện:** code mẫu dùng **chân đang nối** thay cho số cố định, và có nút "Chèn vào code" (dùng `pin_defines` + đoạn mẫu).

### 30.4 Tiêu chí đóng
**U1a** (nghiệm thu chuột thật ở 1366×768, cả nền sáng lẫn tối):
1. Màn đầu:
   - topbar một hàng, không tràn ngang;
   - menu Dự án / Mẫu / Công cụ mở bằng chuột và nhìn thấy;
   - bàn mặc định 2D.
2. Đặt ESP32 + LED:
   - ngăn phải hiện Thuộc tính;
   - `</> Code` mở tab Code, bàn vẫn thấy ≥ 50 % chiều rộng;
   - kéo rộng ngăn; ⤢ phóng to; đóng ngăn.
3. Run:
   - lần đầu tự mở Serial;
   - thanh trạng thái "Đang chạy" (`data-state=running`);
   - lỗi biên dịch mở tab Code + log.
4. Công cụ ▾:
   - mở Nguồn (ví dụ 10_h1_power_demo) và Mạng (ví dụ 06_wifi_mqtt) dạng panel;
   - Ghim → tab nhỏ dưới bàn; huy hiệu gợi ý hiện khi có cảnh báo.
5. ◐ đổi sáng/tối:
   - tải lại vẫn giữ;
   - dây / chân / nhãn đọc rõ (ảnh chụp hai nền trong báo cáo).
6. Không mất chức năng:
   - toàn bộ test UI cũ (F1–F7, G1–G4, H1, `ui_check`) xanh sau khi chỉ sửa phần `data-state`;
   - các script nghiệm thu `*_accept_final.py` xanh (Claude chạy).

**U1b:**
1. Tìm "cam bien chuyen dong" / "nhiệt độ" ra đúng PIR / DHT; Ctrl+K thêm LED bằng bàn phím; Ctrl+K "chạy" chạy được.
2. Tab Hay dùng có đủ mục `popular`; "Chỉ hình" gập.
3. Nối dây click chân: chân hợp lệ sáng; nhãn khi rê chuột; Esc hủy.
4. **Nối theo code:**
   - code có `#define PIR_PIN 4`, `#define LED_PIN 2` → đề xuất đúng → Áp dụng → dây đúng → Undo được;
   - đổi `LED_PIN 2 → 13` → báo lệch, không tự sửa;
   - "Chèn #define" sinh đúng dòng cho cả Arduino lẫn HAL.
5. Bàn trống: "Thử dự án mẫu" mở thẻ → chọn → chạy được; tour 4 bước, Bỏ qua, xem lại được.
6. Sau Run đầu: Serial mở, thẻ gợi ý có "bấm PIR"; Serial trống hiện nhắc.
7. Thẻ thông tin PIR dùng chân đang nối; "Chèn vào code" chạy đúng.
8. Hồi quy toàn bộ xanh; `check_project` có `t_u1`; `pytest bridge/tests` xanh.

### 30.5 Sau U1
H2 (mục 29) làm tiếp. Tab "Cấu hình" của H2 là một mục trong "Công cụ ▾" (ghim được), không phải tab ngang hàng.


## 31. Giai đoạn P1 — Linh kiện GPIO/ADC: công tắc hành trình, joystick, Hall, rung, nghiêng (MỞ 2026-11-29, hợp đồng chốt từ dự thảo v2; lộ trình: `coordination/EXPANSION_PHASES.md`; nền: mục 13, 16.6, 20, 21, 26, 30)

> **Trạng thái:** dự thảo v2 của Claude, 29/11/2026. Bản này đã gộp góp ý trong `bridge/REVIEW_P1_CONTRACT.md` (Codex) và `web-ui/REVIEW_P1_CONTRACT.md` (Gemini).
> **Mở ngày 2026-11-29**, sau khi U1 và H2 đóng. Ba phần làm song song: runtime (Claude), bridge (Codex), UI (Gemini). Brief: `coordination/BRIEF_P1_CODEX.md`, `coordination/BRIEF_P1_GEMINI.md`.

### 31.1 Tổng quan
- **Thêm 5 part:** `limit_switch`, `joystick`, `hall_a3144`, `vibration_sw420`, `tilt`.
- **Nguyên tắc tiết kiệm (như 20.1):**
  - 4 part là một chân vào số, nên dùng lại khóa `buttons` và tin `btn`. Firmware, bridge và luật chấm không đổi cho 4 part này.
  - Chỉ `joystick` có khóa mới `joysticks` và tin mới `joystick`.
- `PARTS_VERSION = 4`. 31 part cũ giữ nguyên từng trường. Dự án cũ (v3) mở ra giống hệt.

### 31.2 Danh mục `version` 4

| type | `title` (U1b) | key | Chân (`role` / `field`, nhãn) | Mặc định | `detect` | `detect_mode` |
| --- | --- | --- | --- | --- | --- | --- |
| `limit_switch` | Công tắc hành trình | `buttons` | `pin`/`pin` "C" (`in`), `gnd` | `active_low: true` | "Đang bị chạm" | `hold` |
| `hall_a3144` | Cảm biến Hall — A3144 | `buttons` | `pin`/`pin` "OUT" (`in`), `vcc`, `gnd` | `active_low: true` | "Có nam châm" | `toggle` |
| `vibration_sw420` | Cảm biến rung — SW-420 | `buttons` | `pin`/`pin` "DO" (`in`), `vcc`, `gnd` | `active_low: false` | "Đang rung" | `hold` |
| `tilt` | Cảm biến nghiêng — SW-520D | `buttons` | `pin`/`pin` "Chân" (`in`), `gnd` | `active_low: false` | "Đang nghiêng" | `toggle` |
| `joystick` | Joystick 2 trục — KY-023 | `joysticks` | `x`/`x` "VRx" (`adc`), `y`/`y` "VRy" (`adc`), `sw`/`sw` "SW" (`in`, `optional`), `vcc`, `gnd` | — | — | — |

- **`detect_mode` (trường mới):**
  - `hold`: nhấn giữ thì phát hiện, nhả thì thôi.
  - `toggle`: mỗi lần bấm đổi trạng thái.
  - Vắng trường này thì là `toggle`, đúng như các part F5 cũ. UI đọc trường này, không hard-code theo `type`.
- **Ghi chú điện và nối chân:**
  - Công tắc hành trình nối kiểu NO–COM; firmware bật pull-up.
  - Module KY-003 (Hall) có sẵn điện trở kéo lên 10 kΩ.
  - SW-420: chân DO lên mức 1 khi rung.
  - SW-520D (nghiêng): khi đứng thẳng, tiếp điểm đóng, nên chân ở mức 0 nếu có pull-up.
- **`category`:**
  - `limit_switch`, `joystick`: `input`;
  - `hall_a3144`, `vibration_sw420`, `tilt`: `sensor`.
- **`popular`:** `false` cho cả 5 part.
- **`tags`:** có dạng có dấu, không dấu, tiếng Anh và mã module. Ví dụ: "hanh trinh", "can gat", "nam cham", "rung", "nghieng", "ky023", "a3144", "sw420", "sw520".
- **`elec` (mục 26):**
  - `hall_a3144`: VCC 3,3–5,5 V, khoảng 4 mA.
  - `vibration_sw420`: VCC 3,3–5,5 V, khoảng 5 mA.
  - `joystick`: hai biến trở 10 kΩ, dòng = 2 × VCC / 10 kΩ. Điện áp ra của **cả VRx lẫn VRy** theo VCC, nên runtime kiểm quá áp trên **từng** chân. Nối 5 V vào board 3,3 V là lỗi, như biến trở.
  - `limit_switch`, `tilt`: không tiêu thụ dòng. Thiếu pull-up thì H1 cảnh báo, như `reed`.
- **Giới hạn** (runtime công bố trong `LIMITS`; bridge đọc qua `slot_limit`, không ghi số cứng):

  | key | Giới hạn |
  | :--- | :--- |
  | `buttons` | 8 (không đổi, dùng chung với nút, PIR, reed…) |
  | `joysticks` | **2** |
  | `adc` | 4 (không đổi). Trục joystick **không** chiếm slot `adc` hay `buttons` |

  Giới hạn tính theo từng node. Runtime vẫn kiểm khả năng chân và xung đột chân thật của cả hai trục và SW (luật 13.5).

### 31.3 Joystick: dữ liệu và tin
- **`vhal.json`:** `"joysticks": [{"x": "PA0", "y": "PA1", "sw": "PB0"}]`. Có thể bỏ `sw`.
- **`id`:** chỉ số 0-based trong `wiring.joysticks` của node, không phải id instance trong scene.
- **Tin vào:**
  - Dạng: `{"type": "joystick", "id": i, "x"?: 0..4095, "y"?: 0..4095, "sw"?: 0|1}`.
  - Phải có ít nhất một trong ba trường, được gửi nhiều trường cùng lúc.
  - Trường vắng thì giữ giá trị cũ. Lúc đầu là `{x: 2048, y: 2048, sw: 0}`.
  - Giá trị là số nguyên, không nhận bool.
  - Chỉ cần một trường sai là bỏ **cả** tin: cache không đổi, không gửi gì xuống firmware.
- **`sw`:** là trạng thái nhấn giữ. Nhấn gửi `sw: 1`, nhả gửi `sw: 0`; bridge không tự nhả. Khi `sw` = 1, chân `sw` ở mức 0 (KY-023 kéo xuống GND; firmware bật pull-up). Slot không nối `sw` thì runtime bỏ qua trường này.
- **Chiều trục (chung cho UI, ví dụ và bài sai):** kéo sang phải thì `x` tăng, kéo lên trên (ra xa người nhìn) thì `y` tăng. Hai trục kẹp độc lập trong 0–4095 (miền vuông), nên kéo chéo vẫn chạm được biên. Chiều lắp module KY-023 ngoài đời có thể khác; thẻ thông tin ghi rõ điều này.
- **Runtime:**
  - Hai trục là hai kênh ADC thật trên chân `x`/`y`. `HAL_ADC_GetValue`, `analogRead` và `adc1_get_raw` / `adc_oneshot_read` đọc đúng giá trị của chân đó, như biến trở.
  - `sw` là chân vào có EXTI, như nút.
- **Engine:** Mô phỏng nhanh, Renode và QEMU (agent). `feature` là `"joystick"`.

### 31.4 Bốn part dùng `buttons`
- **`vhal.json`:** ghi như một nút, ví dụ `{"pin": "PB5", "active_low": true}`. Loại part chỉ nằm trong `scene.json` (16.4).
- **Tin `btn`:** `state: 1` nghĩa là "đang phát hiện" (như 20.2). Runtime đổi ra mức chân theo `active_low`.
- **Giới hạn đã biết (được công bố):**
  - Không mô phỏng dội tiếp điểm. P1 chỉ có mức ổn định: SW-420 cho mức ổn định trong lúc giữ "Rung"; công tắc hành trình không có dội cơ khí.
  - Dội cho mọi part kiểu nút là một việc riêng, làm sau.
- **`feature`:** `"btn"`.

### 31.5 Ví dụ và lab (Claude)
- **Ví dụ `13_p1_inputs_mix`:** cho `nucleo_f446re` (.c, HAL), `esp32_arduino` (.ino) và `esp32_idf` (.c). Mỗi ví dụ **kèm `scene.json`** khai đúng `type` của 4 part dùng chung `buttons`; thiếu file này thì 4 part sẽ thành nút thường.
  - Joystick điều khiển 2 servo pan/tilt; nhấn SW thì cả hai về giữa.
  - Công tắc hành trình dừng motor (L298N của F6) khi chạm.
  - Hall đếm vòng bằng ngắt cạnh và in vòng/phút ra Serial.
  - SW-420 hoặc cảm biến nghiêng bật còi.
- **Bài sai (chưa cần lab):** `check_project` sinh từ ví dụ bằng cách thay chuỗi, không để thư mục `wrong/` trong ví dụ (sẽ có hai `main()` cùng biên dịch, và H2 đọc nhầm code):
  - đọc ngược `active_low`: công tắc hành trình hở mà motor vẫn dừng;
  - quên pull-up cho công tắc hành trình: H1 cảnh báo `no_pullup`, có `file:line`;
  - nhầm trục X với Y: kéo X thì servo tilt quay.
- **Kiểm điện `no_pullup` (H1, warning):** áp cho `limit_switch`, `tilt`, `reed`, khi code (đọc tĩnh H2) đặt chân vào mà không có pull. Hall (KY-003 có điện trở kéo lên) và SW-420 (module tự lái DO) không bị kiểm.
- **`code_pins` (U1b):** thêm từ khóa nhận dạng hằng chân của 5 part, ví dụ `JOY_X`, `VRX`, `HALL`, `LIMIT`, `TILT`, `VIB`.
- **`check_project.py`:** thêm `t_p1`, kiểm:
  - danh mục v4 và `detect_mode`;
  - `check_wiring` với `joysticks` (khả năng chân, xung đột, giới hạn, quá áp VRx/VRy);
  - chạy native `13_p1_inputs_mix` theo kịch bản tin vào.
- **`check_emu`:** chạy trên Renode (F446) và QEMU (ESP32).

### 31.6 Bridge (Codex)
- **Chuyển tiếp:**
  - Tin `joystick` đi tới runner của `node` (vắng thì `main`); node không tồn tại thì bỏ qua, như các input cũ.
  - `validate_input` kiểm `id` bằng `slot_limit("joysticks")` và kiểm đủ các trường **trước** khi đổi cache.
  - Payload gửi firmware chỉ chứa `type`, `id` và các trường hợp lệ đã gửi.
- **Cache và phát lại:**
  - Cache **chỉ `x`/`y`** của từng slot, trong từng runner, **như `adc` của biến trở**. Encoder hiện không có cache, nên không lấy encoder làm mẫu.
  - `sw` không được phát lại; mỗi lần Run, `sw` bắt đầu ở 0.
  - Sau `ready` lần đầu của mỗi lần Run, bridge phát lại `{x, y}` của các slot đã đặt, theo thứ tự `id`, trước `sync`.
  - Giá trị 0 vẫn là giá trị hợp lệ, phải được giữ.
- **Gói `input_state`:**
  - Thêm `"joysticks": {"0": {"x": …, "y": …}}`, khóa là `id` dạng chuỗi, chỉ có các slot đã đặt. Slot vắng mặt thì là 2048/2048.
  - Mỗi tin joystick hợp lệ, kể cả gửi lúc đang dừng, làm broadcast `input_state` của đúng node.
  - Khi xóa cache cũng broadcast, như 16.6.
- **Xóa cache khi đấu dây đổi (lúc Run):**
  - So từng `wiring.joysticks[i]` theo bộ chân `(x, y, sw)`, trong đó `sw` vắng được coi là không nối.
  - Slot đổi bất kỳ chân nào hoặc biến mất thì xóa cache của **slot đó**; các slot khác giữ nguyên.
  - Đổi board thì xóa hết joystick của node.
  - Sau khi xóa, giữ lại riêng từng trục đã được đặt lúc không có firmware chạy (ngoại lệ 16.6); trục không được đặt thì về 2048.
  - Không chuyển cache theo instance khi slot bị lùi chỉ số.
- **Bước chấm:**
  - Dạng: `{"joystick": {"id": 0, "x"?: …, "y"?: …, "sw"?: …}, "desc"?: "…"}`.
  - Kiểm tra và gộp trường giống như tin WS. Đây là cú pháp riêng: dạng `{"joystick": 0, "x": …}` không hợp lệ.
  - Bước gửi tin ngay tại thời điểm ảo hiện tại, không tự chờ và không tự nhả.
  - Mỗi test bắt đầu ở 2048/2048/0, không phụ thuộc cache. P1 chưa có `initial.joystick`.
- **Test** (`bridge/tests/test_phase_p1.py`):
  - kiểm tra trường và gộp trường;
  - Run → Stop → Run giữ trục, `sw` về 0;
  - đổi chân một slot thì chỉ xóa slot đó;
  - nhiều node (G1);
  - bước chấm;
  - dự án v3 cũ chạy như trước;
  - test F6 hiện có (không phát lại encoder, keypad chỉ phát lại phím đang giữ) không đổi.

### 31.7 UI (Gemini, sau H2)
- **Hình 2D/3D:**
  - Vẽ cả 5 part, đúng chân theo danh mục.
  - Ở 2D, điều khiển qua bảng Thuộc tính; click thẻ 2D thì mở bảng này.
  - Tên trên thẻ 2D không bị cắt cụt (`title` ngắn, tên đầy đủ ở tooltip).
- **Joystick:**
  - **Trên 3D:**
    - Kéo **mũ cần** quá 5 px thì điều khiển 2 trục, không gửi `sw`.
    - Click ngắn (không quá 5 px) vào mũ cần thì gửi `sw: 1`, sau khoảng 100 ms gửi `sw: 0`. Giữ yên mũ cần quá 150 ms thì `sw: 1` cho tới khi nhả.
    - Nhả chuột thì cần về (2048, 2048). Nếu đang giữ Shift **lúc nhả**, cần đứng yên ở vị trí đó. `pointercancel` hoặc `blur` luôn đưa cần về giữa.
    - Kéo **đế PCB** thì di chuyển module.
    - Độ lệch tính theo pixel màn hình từ điểm nhấn, bán kính chuẩn khoảng 55 px. Hình cần nghiêng tối đa 28°.
  - **Bảng Thuộc tính:** 2 thanh X/Y (giữ nguyên vị trí, không tự về giữa), nút "Về giữa", nút "SW" (nhấn giữ).
  - **Gửi tin:** gộp 2 trục trong một tin, không quá 1 tin mỗi 30 ms khi đang kéo; giá trị không đổi thì không gửi. Gửi ngay khi nhả chuột, khi thanh trượt `change`, và khi `sw` đổi.
- **Công tắc hành trình:** nhấn giữ **cần gạt** (vùng bấm riêng, tách khỏi thân). Nút "Chạm" trong bảng Thuộc tính cũng là nhấn giữ.
- **Hall:** nút "Nam châm" (bật/tắt), đồng bộ với click vào thân 3D.
- **SW-420:** nút "Rung" (nhấn giữ), đồng bộ với nhấn giữ ống cảm biến trên 3D.
- **Nghiêng:**
  - Nút "Nghiêng" (bật/tắt), đồng bộ với click vào thân 3D.
  - Khi nghiêng, chỉ ống cảm biến nghiêng 45° quanh một bản lề bên trong; đế và chân đứng yên để dây không lệch.
- **Hook nghiệm thu:**
  - `screenPos({inst, part: "stick" | "lever" | "sensor" | "base"})`;
  - `joystickPose(instId)` trả `{x, y, sw, tiltXDeg, tiltZDeg}`;
  - `tiltDeg(instId)`;
  - `partVisualState(instId)` trả `{active}`;
  - DOM:
    - `.joystick-unit[data-joystick-id]`;
    - `input[data-joy-axis="x|y"]`;
    - `button[data-joy-action="sw|center"]`;
    - `.tactile-btn[data-detect-mode]` có `aria-pressed`.
- **Thẻ thông tin (F7/U1b):**
  - giải thích `active_low`, pull-up và chiều trục;
  - "Chèn vào code" thay đủ 3 chân của joystick;
  - thêm gợi ý sau Run cho 5 part mới.
- **Bố cục U1a ở 1366×768:**
  - Widget joystick rộng không quá 260 px và dùng biến màu `--u-*` (sáng/tối).
  - Tooltip bộ đếm chung `buttons` ghi "Đã dùng n / tối đa 8 (ngõ vào số)".

### 31.8 Tiêu chí đóng P1
1. Mỗi part chạy đúng ở Mô phỏng nhanh, Renode (F446) và QEMU (ESP32 Arduino + IDF): firmware đọc đúng mức chân và giá trị ADC, ngắt cạnh kích đúng.
2. `13_p1_inputs_mix` chạy trên UI thật bằng chuột thật. Bài sai cho kết quả sai rõ ràng.
3. **Giữ trạng thái:**
   - Stop/Run cùng cấu hình giữ trục joystick, đây là cache của bridge; `sw` về 0.
   - Lưu/mở và Undo/Redo giữ đấu dây và `type` (dữ liệu UI).
   - Giá trị đầu vào không được lưu vào file dự án.
   - Dự án v3 mở ra giống hệt.
4. **Kiểm điện H1 đúng:** joystick cấp 5 V trên board 3,3 V bị cảnh báo ở cả VRx và VRy; công tắc thiếu pull-up bị cảnh báo.
5. **Hồi quy toàn bộ xanh:** `check_*`, `pytest bridge/tests`, test UI và nghiệm thu F1–U1. Có `p1_accept_final.py` dùng chuột thật qua các hook ở 31.7; script chuyển sang 3D trước khi thao tác trên mô hình 3D, và kiểm thêm một lượt bằng bảng Thuộc tính ở 2D.

## 32. Giai đoạn P2a — Cảm biến I2C: BME280, BH1750 (MỞ 2026-11-30; lộ trình: `coordination/EXPANSION_PHASES.md` P2; nền: mục 13, 15, 16.6, 20.3, 25, 26, 31)

> **Trạng thái:** hợp đồng của Claude, 30/11/2026. Mở ngay sau khi P1 đóng; người dùng dặn: xong phần nào thì tự làm phần tiếp.
> - Ba phần làm song song: runtime (Claude), bridge (Codex), UI (Gemini).
> - Brief: `coordination/BRIEF_P2A_CODEX.md`, `coordination/BRIEF_P2A_GEMINI.md`.
> - P2 chia 3 nhóm, đóng riêng từng nhóm:
>   - **P2a**: mục này;
>   - P2b: ADS1115, INA219;
>   - P2c: MCP23017, PCA9685.
>
>   Hợp đồng P2b/P2c viết khi P2a đóng.

### 32.1 Tổng quan
- **Thêm 2 part I2C:**
  - `bme280`: nhiệt độ, độ ẩm, áp suất;
  - `bh1750`: cường độ sáng.
- `PARTS_VERSION = 5`. Part cũ giữ nguyên từng trường. Dự án v4 mở ra giống hệt.
- **Mô hình thanh ghi thật:** code đọc thẳng thanh ghi (HAL `HAL_I2C_Mem_Read`, Arduino `Wire`, IDF `i2c_master_*`) chạy đúng như trên chip.
  - Mô phỏng nhanh và QEMU dùng chung mô hình trong `vhal_devices.c`.
  - Renode có mô hình riêng, như LM75.
- **Thư viện Arduino:** người dùng duyệt tải ngày 30/11/2026. Adafruit_BME280 2.3.0, BH1750 (claws) 1.3.0, Adafruit_ADS1X15 2.6.2 và Adafruit_INA219 1.2.3 đã có trong `C:\vhal-tools\arduino-libs`.
  - Các ví dụ 14 và 15 vẫn đọc thẳng thanh ghi qua `Wire`, để sinh viên thấy giao thức.
  - Ví dụ `esp32_arduino/16_p2_thu_vien_i2c` dùng cả 4 thư viện, chạy đúng ở Mô phỏng nhanh và QEMU. Kiểm bằng `check_project t_p2_libs_native` và `check_emu --only p2b`.

### 32.2 Danh mục `version` 5

| type | `title` | key | Chân | Thuộc tính | `feature` |
| --- | --- | --- | --- | --- | --- |
| `bme280` | Cảm biến nhiệt độ, độ ẩm, áp suất — BME280 | `i2c` (`i2c.bme280`) | `sda`, `scl`, `vcc`, `gnd` | `address`: 0x76 (mặc định) hoặc 0x77 (chân SDO) | `"bme280"` |
| `bh1750` | Cảm biến ánh sáng I2C — BH1750 | `i2c` (`i2c.bh1750`) | `sda`, `scl`, `vcc`, `gnd` | `address`: 0x23 (mặc định, ADDR thấp) hoặc 0x5C (ADDR cao) | `"bh1750"` |

- **Trường chung:** `category: "sensor"`, `group: "sense"`, `popular: false`. `tags` có dạng có dấu, không dấu, tiếng Anh và mã module (`gy-bme280`, `gy-302`).
- **`vhal.json`:** `"i2c": {"bus": "I2C1", "bme280": 118, "bh1750": 35}`. Thuộc tính `address` chỉ nhận đúng hai giá trị ở bảng; giá trị khác là lỗi đấu dây.
- **Số lượng:** mỗi node có tối đa một BME280 và một BH1750 (slot `i2c.<type>`, như các thiết bị I2C cũ).
- **Trùng địa chỉ** với thiết bị khác trên cùng bus là lỗi đấu dây, báo ở cả hai slot (luật G3).
- **`elec` (mục 26):**
  - `bme280` (module GY-BME280 có ổn áp):
    - VCC 3,3–5,5 V, khoảng 1 mA;
    - điện trở kéo lên I2C nối **3,3 V** của module (mức `3v3`), nên không gây quá áp chân ESP32.
  - `bh1750` (module GY-302):
    - VCC 3,0–5,5 V, khoảng 0,2 mA;
    - điện trở kéo lên I2C nối **VCC** của module. Cấp 5 V trên board 3,3 V thì H1 cảnh báo kéo lên 5 V, như LCD.

### 32.3 Mô hình thiết bị (Claude)
- **BME280** (datasheet Bosch, mục 4–5):
  - **Thanh ghi điều khiển:**
    - `0xD0` chip id = `0x60`;
    - `0xE0` reset: ghi `0xB6` thì về mặc định;
    - `0xF2 ctrl_hum`, `0xF3 status` (bit 3 `measuring`, bit 0 `im_update`), `0xF4 ctrl_meas`, `0xF5 config`.
  - **Hiệu chỉnh** `0x88–0xA1` và `0xE1–0xE7`: bộ số cố định lấy từ một con chip thật, công bố trong `vhal_devices.c`.
  - **Dữ liệu** `0xF7–0xFE` (press, temp, hum dạng thô):
    - mô hình tính ngược từ giá trị người dùng đặt, qua công thức bù của datasheet;
    - code dùng công thức bù chuẩn phải đọc lại đúng giá trị đã đặt, sai số ≤ 0,01 °C, 0,1 %RH, 1 Pa.
  - **Chế độ:**
    - sleep: dữ liệu giữ nguyên;
    - forced: đo một lần rồi về sleep;
    - normal: đo liên tục.
  - Oversampling = 0 (`skip`) trả `0x80000` (nhiệt, áp) hoặc `0x8000` (ẩm), như chip thật.
  - **Thời gian đo** theo datasheet (phụ lục B, giá trị điển hình), dùng đồng hồ ảo: đọc `status` trong lúc đo thấy `measuring = 1`.
- **BH1750** (datasheet ROHM):
  - **Lệnh:**
    - `0x00` power down, `0x01` power on, `0x07` reset (chỉ khi đang bật);
    - `0x10`/`0x11`/`0x13`: đo liên tục ở độ phân giải H/H2/L;
    - `0x20`/`0x21`/`0x23`: đo một lần, xong thì tự power down;
    - `0x40–0x47` và `0x60–0x7F`: đổi MTreg (31–254, mặc định 69).
  - **Đọc** 2 byte (MSB trước) = `lux × 1,2 × MTreg / 69` (H2: nhân thêm 2), kẹp trong 0–65535.
  - **Thời gian đo:** H/H2 120 ms, L 16 ms, thay đổi theo MTreg.
    - Trước khi có kết quả đầu tiên thì đọc ra 0.
    - Power down thì đọc ra giá trị cuối.
- **Địa chỉ sai:** gửi tới địa chỉ không có thiết bị thì NACK (cơ chế G3). Firmware nhận `HAL_ERROR`, `Wire.endTransmission() == 2` hoặc `ESP_FAIL`.

### 32.4 Tin vào và giữ trạng thái
- **Tin:**
  - `{"type": "bme280", "temp"?: mC (−40000..85000), "hum"?: m%RH (0..100000), "press"?: Pa (30000..110000)}`;
  - `{"type": "bh1750", "lux"?: 0..100000}` (lux nguyên).
- **Luật kiểm, như joystick (31.3):**
  - phải có ít nhất một trường;
  - giá trị là số nguyên, không nhận bool;
  - một trường sai là bỏ **cả** tin;
  - trường vắng thì giữ giá trị cũ.
- **Giá trị lúc đầu:** 25 °C (25000), 50 %RH (50000), 101325 Pa; 100 lux.
- Tin có `node`, như các input khác (G1).
- **Bridge:**
  - Cache từng trường trong từng runner, như `adc`.
  - Phát lại sau `ready` lần đầu, trước `sync`.
  - `input_state` thêm `"bme280": {temp, hum, press}` và `"bh1750": {lux}`, chỉ gồm trường đã đặt.
  - Đấu dây đổi (thiết bị biến mất, đổi địa chỉ) thì xóa cache của thiết bị đó, theo ngoại lệ 16.6.
- **Bước chấm:** `{"bme280": {"temp"?, "hum"?, "press"?}}` và `{"bh1750": {"lux"}}`, kiểm tra như tin WS. Mỗi test bắt đầu ở giá trị mặc định.
- **Engine:** Mô phỏng nhanh, Renode (mọi STM32) và QEMU (ESP32). `features` thêm `"bme280"`, `"bh1750"`.

### 32.5 Ví dụ (Claude)
- **Ví dụ `14_p2a_env_light`**, kèm `scene.json`, cho:
  - `nucleo_f446re`: HAL `HAL_I2C_Mem_Read`;
  - `esp32_arduino`: `Wire`, công thức bù viết ngay trong sketch;
  - `esp32_idf`: `i2c_master_write_read_device`.
- **Ví dụ làm gì:**
  - đọc chip id và hiệu chỉnh; mỗi giây đo một lần ở forced mode;
  - in `T=25.00C H=50.0% P=1013.25hPa L=100lx`;
  - bật LED (hoặc relay) khi trời tối (`lux < 50`), bật còi khi nhiệt độ > 35 °C.
- **Bài sai:** `check_project` sinh bằng cách thay chuỗi trong ví dụ:
  - sai địa chỉ (0x77 trong khi module ở 0x76): in lỗi NACK;
  - quên ghi `ctrl_meas` (vẫn ở sleep): dữ liệu cố định `0x80000`;
  - đọc BH1750 ngay mà không chờ 120 ms: ra 0.
- **`code_pins`:** không áp dụng, vì I2C đi theo bus.
- **Kiểm tra:**
  - `check_project` thêm `t_p2a` và `t_p2a_native`;
  - `check_emu --only p2a`: Renode (F446), QEMU (ESP32 Arduino + IDF).

### 32.6 Bridge (Codex)
- **Chuyển tiếp:** allowlist và `validate_input` cho `bme280`, `bh1750` (dạng ở 32.4); chuyển theo `node`.
- **Cache:** phát lại, `input_state` và xóa cache theo 32.4. Payload gửi firmware chỉ có `type` và các trường hợp lệ.
- **Bước chấm:** theo 32.4.
- **Test** `bridge/tests/test_phase_p2a.py`:
  - kiểm trường, gộp trường;
  - Run → Stop → Run giữ giá trị;
  - đổi địa chỉ thì xóa cache;
  - nhiều node;
  - bước chấm;
  - dự án v4 cũ không đổi;
  - ca native (`skipif` khi runtime chưa có): chạy `c-runtime/examples/nucleo_f446re/14_p2a_env_light`, gửi `bme280 temp=30000` thì Serial có `T=30.00C`.

### 32.7 UI (Gemini)
- **Hình 2D/3D** cho 2 module, đúng chân theo danh mục:
  - GY-BME280: tím, 4 chân;
  - GY-302: xanh, 5 chân, có ADDR.
- **Bảng Thuộc tính:**
  - chọn địa chỉ (2 giá trị);
  - BME280: thanh trượt nhiệt độ (−40..85 °C, bước 0,1), độ ẩm (0..100 %, bước 0,5), áp suất (300..1100 hPa, bước 0,1);
  - BH1750: thanh trượt lux thang log 0..100000, kèm nút nhanh "Tối 5", "Trong nhà 300", "Nắng 30000".
- **Gửi tin:** khi `change`, và trong lúc kéo (không quá 1 tin mỗi 100 ms). Giá trị không đổi thì không gửi.
- Giá trị đặt **không** lưu vào file dự án (như 31.8).
- **Thẻ thông tin:** giải thích địa chỉ SDO/ADDR, oversampling/forced mode, thời gian đo 120 ms.
- **Hook:** `sensorValues(instId)` trả giá trị đang đặt; DOM `input[data-env-field="temp|hum|press|lux"]` và `select[data-i2c-addr]`.
- **Bố cục:** U1a ở 1366×768, dùng biến màu `--u-*`.
- **Test** `web-ui/tests/test_p2a_sensors.py`:
  - CDP, chuột thật;
  - tự lấy TEST_LOCK; luôn in `SUMMARY`;
  - xóa profile Chrome tạm sau khi trình duyệt thoát.

### 32.8 Tiêu chí đóng P2a
1. **Đọc đúng giá trị:** code đọc thẳng thanh ghi (HAL, Arduino Wire, IDF) ra đúng T/H/P và lux ở Mô phỏng nhanh, Renode (F446) và QEMU (ESP32 Arduino + IDF). Forced/normal/sleep và thời gian đo đúng.
2. **Lỗi địa chỉ báo rõ:** sai địa chỉ thì NACK; trùng địa chỉ thì lỗi đấu dây ở cả hai slot.
3. **Giữ trạng thái:**
   - Stop/Run giữ giá trị (cache của bridge);
   - lưu/mở và Undo/Redo giữ đấu dây và địa chỉ;
   - dự án v4 mở ra giống hệt.
4. **Kiểm điện H1:** BH1750 cấp 5 V trên ESP32 bị cảnh báo kéo lên I2C 5 V; BME280 thì không.
5. **Nghiệm thu và hồi quy:** `14_p2a_env_light` chạy trên UI thật bằng chuột thật; hồi quy toàn bộ xanh; có `p2a_accept_final.py`.

## 33. Giai đoạn P2b — Đo lường I2C: ADS1115, INA219 (MỞ 2026-11-30 sau khi P1 + P2a đóng; nền: mục 26, 32)

> **Trạng thái:** mở 30/11/2026. Brief: `coordination/BRIEF_P2B_CODEX.md`, `coordination/BRIEF_P2B_GEMINI.md`. Khung giống P2a (mục 32): mô hình thanh ghi thật, tin vào có kiểm trường, bridge cache và phát lại.

### 33.1 Tổng quan
- **Thêm 2 part I2C:**
  - `ads1115`: ADC 16 bit, 4 kênh, PGA;
  - `ina219`: đo điện áp bus, dòng và công suất qua điện trở shunt.
- `PARTS_VERSION = 6`. Dự án v5 mở ra giống hệt.
- Như P2a, code đọc thẳng thanh ghi; thư viện Arduino (Adafruit_ADS1X15, Adafruit_INA219) chờ người dùng duyệt tải.

### 33.2 Danh mục `version` 6

| type | `title` | key | Chân | Thuộc tính |
| --- | --- | --- | --- | --- |
| `ads1115` | Bộ chuyển đổi ADC 16 bit — ADS1115 | `i2c` (`i2c.ads1115`) | `sda`, `scl`, `vcc`, `gnd`, `a0`–`a3` (ngõ vào analog, nối tới "nguồn đo" ảo trên bảng Thuộc tính, không nối chân MCU) | `address`: 0x48 (ADDR→GND, mặc định), 0x49, 0x4A, 0x4B |
| `ina219` | Cảm biến dòng/áp I2C — INA219 | `i2c` (`i2c.ina219`) | `sda`, `scl`, `vcc`, `gnd`, `vin+`, `vin-` (đầu đo, không nối chân MCU) | `address`: 0x40 (mặc định), 0x41, 0x44, 0x45; `shunt_mohm`: 100 |

- **Trùng địa chỉ:** ADS1115 ở 0x48 trùng LM75 mặc định (0x48). Đây là lỗi đấu dây ở cả hai slot (luật G3), có gợi ý "đổi ADDR của ADS1115 sang 0x49".
- **`elec`:**
  - ADS1115: VCC 2,0–5,5 V, khoảng 0,2 mA.
  - INA219: VCC 3,0–5,5 V, khoảng 1 mA.
  - Cả hai có điện trở kéo lên I2C về VCC (như BH1750).

### 33.3 Mô hình thiết bị (Claude)
- **ADS1115** (datasheet TI):
  - **Con trỏ thanh ghi:** 0 = conversion, 1 = config, 2 = Lo_thresh, 3 = Hi_thresh.
  - **Config:**
    - OS (bit 15): ghi 1 thì bắt đầu đo single-shot; đọc 0 khi đang đo;
    - MUX: 4 kênh đơn và 4 cặp vi sai;
    - PGA: ±6,144 / 4,096 / 2,048 / 1,024 / 0,512 / 0,256 V;
    - MODE: liên tục / single-shot;
    - DR: 8–860 SPS, quyết định thời gian đo (đồng hồ ảo).
  - **Kết quả:** `round(V / FS × 32768)`, kẹp −32768..32767. Điện áp vượt VDD + 0,3 V thì H1 cảnh báo.
  - Comparator và chân ALERT/RDY: P2b chưa làm, để sau.
- **INA219** (datasheet TI):
  - **Thanh ghi:** 0x00 config, 0x01 shunt voltage (LSB 10 µV), 0x02 bus voltage (LSB 4 mV; bit 1 CNVR, bit 0 OVF), 0x03 power, 0x04 current, 0x05 calibration.
  - **Công thức của datasheet:**
    - `current = shunt_v × cal / 4096`;
    - `power = current × bus_v / 5000`.
  - Calibration = 0 thì current và power đọc ra 0, như chip thật.

### 33.4 Tin vào và giữ trạng thái
- **Tin:**
  - `{"type": "ads1115", "a0"?..."a3"?: mV (−300..6000)}`;
  - `{"type": "ina219", "bus_mv"?: 0..26000, "current_ma"?: −3200..3200}`.
- Luật kiểm như 32.4: số nguyên; một trường sai là bỏ cả tin.
- **Giá trị lúc đầu:** ADS1115 các kênh 0 mV; INA219 5000 mV và 0 mA.
- **Bridge:** cache, phát lại, `input_state`, xóa cache khi đổi địa chỉ, bước chấm: như 32.4.
- **Tùy chọn sau (P2b+):** INA219 lấy dòng đo được của H1 trên đường nguồn nó nằm trên.

### 33.5 Ví dụ và tiêu chí
- **Ví dụ `15_p2b_measure`** (F446 HAL, ESP32 Arduino, ESP-IDF):
  - ADS1115 đọc A0 ở single-shot, PGA ±4,096 V, in ra mV;
  - INA219 cấu hình calibration, in V/mA/mW;
  - bật đèn khi dòng > 500 mA.
- **Bài sai:**
  - ADS1115 ở 0x48 trùng LM75 → lỗi đấu dây;
  - quên ghi calibration INA219 → current = 0;
  - đọc ADS1115 không chờ OS → giá trị cũ.
- **Đóng khi:** tương tự 32.8. Bộ kiểm cuối cùng là `p2b_accept_final.py`.

## 34. Giai đoạn P2c — Mở rộng chân I2C: MCP23017, PCA9685 (ĐÃ CHỐT 30/11/2026; nền: mục 16, 20, 31–33)

> **Trạng thái:** chốt ngày 30/11/2026 sau góp ý của Codex (`bridge/REVIEW_P2C_CONTRACT.md`) và Gemini (`web-ui/REVIEW_P2C_CONTRACT.md`). Hai thiết bị này **không phải cảm biến**: chúng thêm **chân mới** cho linh kiện khác. Linh kiện nối vào chân của module, không nối vào chân MCU.

### 34.1 Phạm vi và số module
- **2 part I2C mới:**
  - `mcp23017`: 16 GPIO (GPA0–7, GPB0–7), ngắt INTA/INTB;
  - `pca9685`: 16 kênh PWM 12 bit (CH0–15).
- **Tối đa 1 module mỗi loại trên mỗi node** (`max: 1`, giống các part I2C khác). Tiền tố vẫn ghi số (`MCP0`, `PCA0`) để sau này mở nhiều module không phải đổi schema. Mọi thứ thuộc một node; hai node đều có thể có `MCP0` riêng.
- `PARTS_VERSION = 7`. Dự án v6 mở ra giống hệt (không có module thì không có gì đổi).

### 34.2 `vhal.json`
- **Module** nằm dưới `i2c` như P2a/P2b:
  - `"pca9685": 64` — chỉ địa chỉ (số nguyên 7 bit);
  - `"mcp23017": 32` khi không nối ngắt; `{"addr": 32, "inta": "PA0", "intb": "PA1"}` khi nối INTA/INTB (mỗi chân tùy chọn). Runtime nhận cả hai dạng, ghi ra dạng số khi không có chân ngắt.
- **Chân mở rộng** ghi `"MCP0:GPA3"` (GPA0–7, GPB0–7) hoặc `"PCA0:5"` (0–15). Runtime chuẩn hóa chữ hoa, bỏ số 0 thừa. Module chưa có trên node → lỗi `check_wiring` (không tự đổi sang chân MCU, không bỏ qua).
- **Dùng chung khóa cũ**, không thêm khóa mới:
  - `"leds": ["PA5", "MCP0:GPB0", "PCA0:5"]`;
  - `"buttons": [{"pin": "MCP0:GPA0", "active_low": true}]`;
  - `"servo": ["PA8", "PCA0:0", "PCA0:1"]`.
- **Giới hạn:**
  - `leds ≤ 8`, `buttons ≤ 8`, tính tổng chân MCU và chân mở rộng;
  - `servo`: tối đa 2 trên chân MCU và tối đa 16 trên `PCA0:*`. `LIMITS["servo"] = 18`, kèm `LIMITS["servo_mcu"] = 2`.
- **Loại linh kiện được nối** (runtime công bố, UI lọc theo, không tự suy):
  - **MCP:** mọi part dùng khóa `leds` hoặc `buttons` (led, button, 4 part số P1, relay, pir, line, obstacle, reed…);
  - **PCA:** `led` và `servo`.
- **Mỗi chân mở rộng chỉ một linh kiện.** Trùng → lỗi (cùng quy tắc trùng chân MCU).
- `inta`/`intb` là chân MCU, tham gia kiểm trùng chân và EXTI như chân MCU khác. Không đưa vào `buttons`.
- **Địa chỉ:**
  - MCP23017: 0x20–0x27;
  - PCA9685: runtime nhận 0x40–0x77 trừ 0x70 (All Call). Danh mục `I2C_ADDR_CHOICES` cho UI chỉ mở 0x40–0x47.
  - Trùng địa chỉ trên cùng bus (kể cả khác loại, ví dụ PCA 0x40 với INA219 0x40) là lỗi đấu dây G3. Khác node thì không lỗi.

### 34.3 Danh mục `/api/parts` v7
- **`mcp23017`:**
  - các vai trò: `vcc`, `gnd`, `sda`/`scl` (`bus: true`), `inta`/`intb` (`optional: true`, cùng kiểu với chân ra số của cảm biến số), `gpa0`…`gpb7` (`ext_pin: true`, `ext_name: "GPA0"`, `ext_caps: ["in","out"]`);
  - cấp part: `ext_prefix: "MCP"`.
- **`pca9685`:**
  - các vai trò: `vcc`, `gnd`, `vplus` (`power: true`, nhãn `V+`), `sda`/`scl`, `ch0`…`ch15` (`ext_pin: true`, `ext_name: "0"`…`"15"`, `ext_caps: ["pwm"]`);
  - cấp part: `ext_prefix: "PCA"`.
- **Part được phép nối chân mở rộng** có `ext: ["MCP"]` hoặc `ext: ["MCP","PCA"]`. Chân `ext_pin` không bắt buộc nối về MCU khi promote slot `i2c.mcp23017` / `i2c.pca9685`.

### 34.4 Tin WebSocket — giữ chỉ số slot, thêm `endpoint`
- **Tin đầu ra:**
  - `{"type":"gpio","pin":1,"endpoint":"MCP0:GPB0","val":1,"ts":120}` — `pin` vẫn là **chỉ số slot `leds`**, không phải tên chân;
  - `{"type":"pwm","pin":2,"endpoint":"PCA0:5","duty":50,"ts":130}` — `duty` cùng đơn vị với tin PWM hiện có;
  - `{"type":"servo","id":2,"endpoint":"PCA0:0","us":1500,"ts":140}` — `id` là chỉ số trong mảng `servo`.
- `endpoint` bắt buộc với chân mở rộng, không có với chân MCU. UI và bộ chấm dùng chỉ số slot; `endpoint` chỉ để hiển thị và gỡ lỗi.
- **Nút trên MCP gửi y như cũ:** `{"type":"btn","id":i,"state":0|1}`. 4 part P1 cũng vậy. Không thêm loại tin mới.
- **Servo mất xung** (PCA SLEEP, full-OFF, chưa cấu hình): phát `us: 0`.
  - UI giữ cần servo ở góc cũ (servo thật mất xung thì đứng yên).
  - Bộ chấm coi `us ≤ 0` là **chưa biết góc**, nên điều kiện `servo` không đạt.
- **Thời điểm phát:**
  - MCP chỉ phát khi mức ra **hiệu lực** đổi. Ghi OLAT lúc chân còn là input thì không phát; đổi IODIR sang output thì phát mức latch.
  - PCA chỉ phát khi giá trị suy ra đổi (duty, us, full-ON/OFF). Không phát theo từng cạnh xung.

### 34.5 Mô hình thiết bị (Claude, `vhal_devices.c`, dùng chung 3 engine)
- **MCP23017:**
  - **Thanh ghi:** IOCON.BANK cố định 0; ghi bit BANK=1 bị bỏ qua và ghi chú trong mô hình. Có IODIR (reset 0xFF), IPOL, GPINTEN, DEFVAL, INTCON, IOCON, GPPU, INTF, INTCAP, GPIO, OLAT cho cả A và B.
  - **Con trỏ thanh ghi:** tự tăng trong toàn bảng 0x00–0x15, quay về 0. SEQOP=1 thì không tăng.
  - **Mức chân:**
    - output thì mức = OLAT;
    - input thì mức do linh kiện ngoài lái: nút nhấn kéo về mức hoạt động; nhả thì kéo lên 1 nếu GPPU bật hoặc `active_low=false` có pull-down ngoài;
    - chân thả nổi đọc 0. Lần đầu firmware đọc MCP mà nút kích mức thấp nằm trên chân vào chưa bật GPPU, runtime cảnh báo một lần (`mcp_no_pullup`). Không đọc tĩnh được GPPU từ code nên đây là cảnh báo lúc chạy, không phải mục H1.
  - **Đọc:** GPIO trả mức chân XOR IPOL. Đọc OLAT trả latch.
  - **Ngắt:**
    - GPINTEN + INTCON (so DEFVAL hoặc so giá trị trước) đặt INTF và chụp INTCAP;
    - đọc GPIO hoặc INTCAP của port đó thì xóa cờ;
    - INTA/INTB tích cực theo INTPOL, ODR = open-drain; MIRROR gộp A/B;
    - chân INT đi vào EXTI của MCU như một chân vào số.
  - **Kiểm điện:** dòng LED nối chân MCP tính vào MCP: 25 mA mỗi chân, 125 mA tổng. Không tính vào MCU.
- **PCA9685:**
  - **Thanh ghi:** MODE1 (reset 0x11, SLEEP=1, AI), MODE2 (INVRT, OUTDRV), PRE_SCALE (reset 0x1E), LEDn_ON/OFF L/H, ALL_LED_ON/OFF.
  - **Auto-increment:** khi bật AI, con trỏ tự tăng. Ghi ALL_LED thì áp cho cả 16 kênh.
  - **PRE_SCALE:** chỉ ghi được khi SLEEP=1, ngoài lúc đó bị bỏ qua. Nhỏ nhất là 3.
  - **Tần số:** `25 MHz / (4096 × (PRE_SCALE + 1))`.
  - **Độ rộng xung:**
    - `((OFF − ON) mod 4096) / 4096 × chu kỳ`;
    - full-OFF (bit 4 của OFF_H) thắng full-ON (bit 4 của ON_H);
    - SLEEP=1 thì mọi kênh mất xung;
    - `us` làm tròn tới µs gần nhất; `duty` của LED là 0..255 (cùng đơn vị tin `pwm` của chân MCU).
  - **Kênh nối servo:** phát `servo` theo `us`; mất xung thì phát `us: 0`.
  - **Kênh nối LED:** phát `pwm` với `duty`. full-ON/OFF phát thêm `gpio` 1/0 để LED bật/tắt rõ ràng.
  - **Kiểm điện:** servo nối kênh PCA lấy nguồn từ rail nối `V+`. Dòng servo tính vào rail đó, không tính vào chân MCU. Servo trên PCA không cần dây `vcc` riêng.
- **Engine:**
  - Mô phỏng nhanh;
  - QEMU: agent ESP32, mailbox thêm trạng thái module;
  - Renode: C# `VhalMCP23017` và `VhalPCA9685` trong `vhal_i2c.cs`.
  - Cùng một kịch bản cho cùng kết quả trên cả 3 engine.

### 34.6 Bridge (Codex)
- `validate_input` không đổi với `btn`.
- **Bộ chấm:**
  - `slot_limit("servo")` lấy 18 từ LIMITS;
  - nhận `servo` với `us ≤ 0` thành góc chưa biết (`None`);
  - `gpio`/`pwm` vẫn so `pin` theo slot và bỏ qua `endpoint`.
- **Cache nút:** danh tính slot gồm `(pin đã chuẩn hóa, active_low)`, và địa chỉ module nếu pin là chân mở rộng. Đổi địa chỉ MCP thì reset slot nối vào MCP đó; slot khác giữ nguyên.
- **Đường cấu hình xuống runtime:** endpoint có kiểu đi qua `wiring_env`, không qua hàm đổi tên chân MCU sang số.
- Không mở endpoint mở rộng làm đầu nối `system.links` ở P2c.

### 34.7 UI (Gemini)
- **Danh sách chân trong Inspector:** thêm nhóm "MCP23017 (MCP0)" / "PCA9685 (PCA0)". Nhóm chỉ hiện khi module đã có trên cùng node, và chỉ với part có `ext` chứa tiền tố tương ứng.
- **Nối dây và vẽ dây:**
  - Dây 2D/3D vẽ tới đúng chốt `gpaN`/`chN` của module và tự cập nhật khi kéo.
  - Click được cả hai chiều: chân linh kiện → chốt module và ngược lại.
  - DOM: `.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPA0"]`.
- **Thẻ 2D của module:** 2 cột chân, cao khoảng 110–130 px, vừa màn 1366×768.
- **Mô hình 3D:** breakout MCP23017 và board PCA9685 16 kênh. Nhãn sống: 16 bit A/B (MCP), tần số + số kênh đang chạy (PCA).
- **Xóa module:** không xóa linh kiện con. `check_wiring` báo thiếu `MCP0`/`PCA0`; Undo phục hồi đủ.
- **Bộ đếm servo:** "a/2 chân MCU · b/16 kênh PCA9685".
- **Bảng mạch ảo và 3D:** hỗ trợ tới 18 servo động thay mảng cố định 2.
- **H2:** bỏ qua chuỗi `MCP0:*`/`PCA0:*` khi đối chiếu chân board.
- **Hook nghiệm thu:** `screenPos({inst, role})`, `partVisualState`, `hornDeg` cho linh kiện nối chân mở rộng; `select[data-i2c-addr]` cho cả 2 module.

### 34.8 Ví dụ và tiêu chí đóng
- **Ví dụ `17_p2c_expanders`** cho `nucleo_f446re`, `esp32_arduino`, `esp32_idf`, đọc/ghi thanh ghi trực tiếp:
  - 8 nút trên GPA, ngắt INTA về MCU;
  - 8 LED trên GPB;
  - PCA9685 quét 2 servo ở CH0/CH1, 50 Hz.
- **Bài sai (sinh trong test):**
  - quên bật GPPU → nút thả nổi, nhấn không đổi gì, runtime cảnh báo `mcp_no_pullup`;
  - ghi PRE_SCALE khi không SLEEP → tần số giữ mặc định (~200 Hz), servo sai xung;
  - PCA và INA219 cùng 0x40 → lỗi trùng địa chỉ.
- **Thư viện Arduino** (Adafruit_MCP23X17, Adafruit_PWMServoDriver) chưa tải. Cần người dùng đồng ý riêng rồi mới tải.
- **Đóng khi:**
  - runtime `check_project` và `check_emu` (3 engine) xanh;
  - bridge pytest xanh;
  - UI `test_p2c_expanders.py` xanh;
  - `coordination/p2c_accept_final.py` đạt;
  - hồi quy toàn bộ không lỗi mới.

## 35. Giai đoạn P3 — DS18B20 (1-Wire) và dải LED WS2812 (CHỐT 01/12/2026; nền: mục 13.6, 16, 20, 31–34)

> **Trạng thái:** đã chốt sau góp ý của Codex (`bridge/REVIEW_P3_CONTRACT.md`) và Gemini (`web-ui/REVIEW_P3_CONTRACT.md`). Hai linh kiện này cần thời gian chính xác mức µs trên dây tín hiệu: DS18B20 dùng giao thức 1-Wire hai chiều trên một chân; WS2812 nhận chuỗi bit 800 kHz một chiều.

### 35.1 Phạm vi và mô hình instance
- **2 part mới, mỗi part là một instance duy nhất mỗi node** (`shape: "single"`, `max: 1`):
  - `ds18b20`: khóa wiring `onewire`, prop `sensors` (int 1..4, mặc định 1) là **số cảm biến trên cùng một dây**; prop `pullup` (bool, mặc định `true` = module có sẵn điện trở 4,7 kΩ);
  - `ws2812`: khóa wiring `ws2812`, prop `count` (int 1..64, mặc định **8**).
- Không kéo nhiều instance `ds18b20` nối chung chân: 4 cảm biến là một instance có `sensors: 4`. Hai part **không** nhận chân mở rộng `MCP0:*` / `PCA0:*` (`ext` rỗng) vì cần thời gian µs.
- Chân của hai part tham gia kiểm xung đột wiring như mọi chân khác.
- `PARTS_VERSION = 8`. Dự án không có hai part này **không ghi** khóa `onewire` / `ws2812` (như `F6_OMIT_WHEN_EMPTY_KEYS`), nên dự án v7 mở/lưu lại giống hệt từng byte.
- **Mức hỗ trợ theo engine** (`features` có `"ds18b20"`, `"ws2812"`):

| | Mô phỏng nhanh | Renode (STM32) | QEMU (ESP32) |
|---|---|---|---|
| `ds18b20` | có (mô hình mức chân, đồng hồ ảo) | có (mô hình mức chân theo µs ảo, như DHT ở E2) | có (agent, như DHT) |
| `ws2812` | có (API `vhal_ws2812_show` + shim NeoPixel) | **chưa**: Run vẫn chạy, cảnh báo một lần `feature_unsupported`, dải tối; UI làm mờ | có (bọc driver RMT trong agent) |

### 35.2 `vhal.json` và danh tính cảm biến
- **DS18B20:** `"onewire": {"pin": "PA1", "sensors": 2, "pullup": true}`.
- **ROM cố định theo `id`** (0-based trong node, **không** phụ thuộc thứ tự firmware duyệt bus):
  - byte 0 = họ `0x28`; byte 1..6 = số sê-ri 48 bit `= id + 1`, **little-endian** (byte 1 = `id+1`, byte 2..6 = 0); byte 7 = CRC8 Maxim (đa thức `x^8+x^5+x^4+1`, dạng phản `0x8C`, giá trị đầu 0) của byte 0..6;
  - trên dây gửi byte 0 trước, mỗi byte LSB trước;
  - nhãn hiển thị `28-` + sê-ri 12 hex chữ thường big-endian: `id 0 → 28-000000000001` … `id 3 → 28-000000000004` (như Linux w1, không gồm CRC);
  - runtime công bố bảng `onewire_roms: [{"id":0,"rom":"2801000000000029","label":"28-000000000001"}, ...]` (`rom` = 8 byte hex theo thứ tự trên dây) trong wiring đã resolve, cho UI, bridge và bộ chấm dùng chung. ROM đầy đủ: id0 `2801000000000029`, id1 `2802000000000070`, id2 `2803000000000047`, id3 `28040000000000c2`.
- Thứ tự Search ROM trả về là thứ tự của thuật toán chuẩn (nhánh 0 trước ở điểm khác biệt mới), không phải thứ tự `id`.
- **WS2812:** `"ws2812": {"pin": "PA7", "count": 8}`.
- **Pull-up và H1:**
  - `pullup: true` → dây có kéo lên, chạy bình thường;
  - `pullup: false` và code không bật pull-up trong (`INPUT_PULLUP` / `GPIO_PULLUP_ONLY` / `GPIO_PULLUP`) → H1 `no_pullup` như P1. Runtime coi dây lơ lửng: đọc 1, chip không phản hồi, **không có presence**;
  - `pullup: false` mà code bật pull-up trong → chạy được, H1 thông tin (pull-up trong ~40 kΩ yếu so với 4,7 kΩ).
- **Điện WS2812:** dòng tính vào rail 5V theo **60 mA/LED** (trắng sáng tối đa) × `count`; vượt thì H1 `rail_over` như cũ.

### 35.3 Tin
- **Vào (browser → firmware):** `{"type":"ds18b20","node":"main","id":1,"temp":-10000}`.
  - `id`, `temp` là số nguyên thật (không bool, số thực hay chuỗi); `id` 0..3 và `< sensors` của wiring đã resolve; `temp` −55000..125000 m°C. Không lắp part → bỏ tin. Tin sai không đổi cache, pending hay stdin. Server chọn runner theo `node` rồi bỏ `node`.
  - Bridge không lượng tử hóa; runtime làm tròn theo độ phân giải chip.
  - **Cache:** theo từng `id`. `input_state.ds18b20` là **mảng đúng `sensors` số nguyên m°C**, mặc định 25000 (nhiệt độ môi trường, không phải scratchpad 85 °C); không lắp part thì `[]`.
  - Stop/Run cùng `(board, onewire.pin, sensors)` giữ cache. Đổi pin, số cảm biến, board hoặc bỏ part → **reset toàn bus** về 25000, bỏ pending ds18b20 của bus cũ, broadcast `input_state` mới.
  - Sau `ready`, phát lại **mọi** cảm biến đang lắp trước `sync`, dưới khóa input. Input được chấp nhận thì broadcast `input_state`, kể cả khi firmware chưa chạy. Tính hợp lệ không phụ thuộc kết quả ghi stdin.
- **Ra (firmware → browser):** `{"type":"ws2812","pixels":"ff0000 00ff00 000000","ts":120}`.
  - `pixels`: hex ASCII **chữ thường**, mỗi LED 6 ký tự `rrggbb`, đúng một dấu cách giữa LED, không khoảng trắng đầu/cuối, đúng `count` LED (tối đa 447 ký tự), thứ tự LED 0 → n−1, **đã đổi từ GRB trên dây sang RGB**.
  - `ts`: ms đồng hồ mô phỏng tại lúc chốt khung; đồng hồ bắt đầu lại mỗi Run.
  - **Runtime:** chỉ phát khi khung khác khung trước (như OLED), mỗi lần `show` tốn thời gian ảo như chip thật (30 µs/LED + 50 µs chốt). Runtime **không** giới hạn 30 khung/giây, để bộ chấm thấy mọi khung đã chốt.
  - **Bridge:** khung sai thì bỏ nguyên khung, giữ khung hợp lệ trước, cảnh báo có giới hạn tần suất; không cắt/đệm; không đảo kênh.
    - Giới hạn **30 khung/giây theo thời gian thực monotonic** ở đường ra browser: một khung chờ mỗi node, thay bằng khung mới nhất; timer phát khung cuối khi firmware ngừng phát (kể cả khung tắt). So trùng theo `pixels`.
    - Không sleep trong vòng đọc stdout, không giữ khóa input khi chờ timer/socket. Timer và khung chờ gắn với thế hệ Run, hủy khi restart/xóa node.
- **Vòng đời dải:**
  - Run mới → bridge đặt khung đen đúng `count` và phát cho browser;
  - Stop giữ khung cuối để xem kết quả, hủy khung chờ;
  - đổi pin/count/board hoặc bỏ part → xóa khung cũ.
  - UI: khi `compiling` đặt dải về đen; khi `stopped` giữ nguyên.
- **Snapshot cho tab mới/kết nối lại:** ngay sau frame `status`, bridge gửi lại **một tin `ws2812` có `node`** chứa khung hợp lệ mới nhất (kể cả đang chờ timer). Schema `status` không đổi.

### 35.4 Mô hình (Claude, `vhal_devices.c`, dùng chung native và agent QEMU)
- **DS18B20 (Maxim):**
  - **Reset/presence:** MCU kéo thấp ≥ 480 µs rồi nhả → chip chờ 30 µs rồi kéo thấp 120 µs. Mô hình nhận reset từ 200 µs (khe ghi dài nhất 120 µs; trên QEMU đồng hồ chương trình có lúc chạy x2 khi đuổi kịp giờ thật).
  - **Đang Convert:** khe đọc bị chip giữ thấp cả khe (70 µs), nên code lấy mẫu muộn vẫn thấy "bận".
  - **Khe thời gian:**
    - khe ghi 1 = MCU kéo thấp < 15 µs; khe ghi 0 = kéo thấp ≥ 60 µs;
    - khe đọc: MCU kéo thấp ≥ 1 µs rồi nhả; bit 0 thì chip giữ thấp 45 µs kể từ cạnh xuống (chip thật 15–60 µs; đủ rộng cho code lấy mẫu ở 10–15 µs dù hàm GPIO chậm).
  - **Lệnh ROM:**
    - Read ROM `0x33` (khi nhiều cảm biến thì dây = AND, như chip thật);
    - Match ROM `0x55`, Skip ROM `0xCC`;
    - Search ROM `0xF0` (thuật toán bit/complement đầy đủ);
    - Alarm Search `0xEC`: cảm biến có nhiệt độ ngoài [TL, TH] mới tham gia.
  - **Lệnh chức năng:**
    - Convert T `0x44`: 94/188/375/750 ms theo 9–12 bit; khe đọc trả 0 khi đang chuyển đổi, 1 khi xong;
    - Read Scratchpad `0xBE`: 9 byte, byte cuối CRC8;
    - Write Scratchpad `0x4E`: TH, TL, config;
    - Copy `0x48`, Recall `0xB8`;
    - Read Power Supply `0xB4`: trả 1 = nguồn ngoài.
  - **Giá trị:**
    - Chụp nhiệt môi trường **khi bắt đầu Convert**, ghi scratchpad **khi Convert xong**; input đến giữa lúc Convert áp cho lần sau.
    - Làm tròn xuống theo độ phân giải (12 bit = 0,0625 °C).
    - Sau reset nguồn, scratchpad = 85,000 °C (`0x0550`) tới lần Convert đầu.
  - **Nhiều cảm biến:** mức dây = AND (open-drain) của MCU và mọi cảm biến.
- **WS2812 (Worldsemi):**
  - **Giải mã theo độ rộng xung** (QEMU):
    - mức cao 0,2–0,55 µs = bit 0; 0,65–1,0 µs = bit 1;
    - mức thấp ≥ 50 µs = chốt khung;
    - GRB, MSB trước;
    - bit thiếu/thừa → bỏ khung, cảnh báo một lần `ws2812_timing`.
  - **Native:** đồng hồ ảo không đủ phân giải 0,1 µs cho bit-bang bằng `digitalWrite`. Vì vậy native có API `vhal_ws2812_show(const uint8_t *grb, int n)` và shim `Adafruit_NeoPixel` (begin/setPixelColor/getPixelColor/Color/show/clear/setBrightness/numPixels/fill) dựng trên API đó. Bit-bang tay trên native: cảnh báo một lần `ws2812_bitbang`, hướng dẫn dùng thư viện.
  - **QEMU (ESP32):** agent cung cấp `vhal_ws2812_show` (khung vào mailbox v9, runner phát khi `ws_seq` đổi, như OLED); shim `Adafruit_NeoPixel.h` (`targets/esp32/shims/`, chép vào thư mục build, đứng SAU include của thư viện thật) dựng trên API đó.
  - Bọc `rmtWrite` / `rmt_transmit` để giải mã item RMT của thư viện gốc (bộ giải mã `vd_ws2812_pulse` đã có) **làm khi người dùng đồng ý tải** Adafruit_NeoPixel / FastLED.
  - 1-Wire trên QEMU: mỗi cạnh dây kéo dài "giờ ảo giao dịch" (như DHT); agent bọc `esp_rom_delay_us` trong giao dịch. Lúc chờ Convert thì chạy giờ thật, chip đang bận giữ dây thấp cả khe (70 µs), nên lấy mẫu muộn vẫn đọc đúng.
- **Ví dụ `18_p3_onewire_neopixel`** cho 3 board (F446: WS2812 chỉ ở Mô phỏng nhanh): 2 DS18B20 trên một dây (Search ROM, Convert 12 bit), dải 8 LED hiện nhiệt độ thành thanh màu.
  - **Bài sai:**
    - đọc scratchpad không chờ Convert xong → 85.00 °C;
    - `pullup:false` + INPUT → không có presence;
    - WS2812 gửi RGB thay GRB → đỏ/xanh lá đổi chỗ.
- **Thư viện Arduino** (OneWire, DallasTemperature, Adafruit_NeoPixel, FastLED) **chưa tải**, cần người dùng đồng ý. Ví dụ Arduino dùng 1-Wire bit-bang tay và shim NeoPixel.

### 35.5 Bridge (Codex)
- Allowlist + `validate_input` tin `ds18b20` (mục 35.3); cache/replay/reset như 35.3; `input_state.ds18b20`.
- Tin `ws2812`: kiểm theo 35.3; giới hạn 30 khung/giây và timer khung cuối; snapshot sau `status`; vòng đời theo Run. Tích hợp vào `Runner.output_events()` / `Client` cùng chỗ gộp OLED/GPIO/PWM.
- **Bộ chấm:**
  - **`initial.ds18b20`:** map id chuỗi → m°C, ví dụ `{"0":25000,"1":30000}`, gửi trước `sync`.
  - **Bước:** `{"ds18b20":{"id":0,"temp":30000}}`. Bước và initial dùng chung một validator, kiểm id theo wiring của bài.
  - **Điều kiện:** `{"expect":{"ws2812":3,"rgb":"ff0000","tol":8}}`.
    - `ws2812` là chỉ số LED 0-based; `rgb` đúng 6 hex; `tol` nguyên 0..255, mặc định 0.
    - Đạt khi sai số tuyệt đối **cả ba kênh** ≤ `tol`. Chưa có khung thì **không** coi là đen.
  - Mỗi test chạy trong process riêng: 25 °C, dải tối, không lấy cache UI.
  - Bộ chấm đọc **mọi** khung runtime phát, không qua giới hạn 30 khung/giây.
  - Engine không hỗ trợ `ws2812` mà bài cần `ws2812` → test báo "không hỗ trợ", không chấm sai.
- Đo trong test: khung WS2812 không làm trễ tin vào. Với nguồn phát 64 LED liên tục, mọi input hợp lệ tới stdin ≤ 100 ms thực.

### 35.6 UI (Gemini)
- **Metadata `/api/parts` v8:**
  - `ds18b20`: `key:"onewire"`, `shape:"single"`, `max:1`, `feature:"ds18b20"`, `category:"sensor"`. Chân `pin` (label `DQ`, `need:"out"`), `vcc`, `gnd`. Props `sensors` (`type:"int"`, 1..4, default 1) và `pullup` (`type:"bool"`, default true).
  - `ws2812`: `key:"ws2812"`, `shape:"single"`, `max:1`, `feature:"ws2812"`, `category:"display"`. Chân `pin` (label `DIN`, `need:"out"`), `vcc` (5V), `gnd`. Prop `count` (`type:"int"`, 1..64, default 8).
  - `app.js` thêm parse số nguyên cho `type:"int"`, checkbox cho `type:"bool"`.
- **DS18B20:**
  - 3D: cụm 1..4 đầu dò (TO-92 / ống thép) chung bus 3 dây, nhãn `#1..#4`, highlight đầu dò đang chọn.
  - Widget **luôn render đủ `sensors` hàng**. Mỗi hàng có:
    - nhãn ROM (`[data-rom="28-000000000001"]`);
    - số °C;
    - thanh trượt `input[data-env-field="temp"][data-sensor-id="i"]` (−55..125, bước 0,1). Khi kéo: tối đa 1 tin/100 ms; khi `change`: gửi ngay.
  - Bộ chọn `select[data-ds18b20-rom]` chỉ để highlight/focus.
  - Thanh trượt khởi đầu 25,0 °C. Thẻ thông tin F7 giải thích 85 °C là giá trị trước Convert đầu tiên, cùng Reset/Presence, Search ROM, Convert 94–750 ms và pull-up 4,7 kΩ.
  - Từ khóa `code_pins`: `ONEWIRE`, `DS18B20`, `NEOPIXEL`, `WS2812`, `LED_STRIP`.
- **WS2812:**
  - 2D và Bảng mạch ảo: tối đa 8 LED/hàng; ô `.ws2812-pixel[data-led-index="i"][data-rgb="rrggbb"]`; cập nhật theo diff.
  - 3D: 1..16 LED một dải thẳng; 17..64 LED gập thành hàng ≤ 16 trên cùng đế. **Một `THREE.InstancedMesh`** (`setColorAt`), không đèn/material riêng từng LED.
  - Gộp theo `requestAnimationFrame` ≤ 30 khung/giây, không làm khựng camera hay trễ thao tác.
  - Khung dài khác `count` đang hiển thị → UI cắt/đệm `000000` an toàn.
- **Renode:** `features` không có `ws2812` → làm mờ:
  - thư viện `[data-part-type="ws2812"].is-unsupported`;
  - Bảng mạch ảo `#ws2812-module.is-unsupported`;
  - nhãn 2D/3D.
- **Hook nghiệm thu:**
  - `__vhalScene3d.ws2812Pixels(instId)` → `string[]` dài đúng `count`, `"rrggbb"` chữ thường; chưa có khung hoặc sau reset → toàn `"000000"`; sai `instId` → `null`.
  - `__vhalScene3d.sensorValues(instId)` (ds18b20) → `{temps:[m°C...], tempsC:[...], roms:[label...], sensors, selectedId}`.
  - `__vhalScene3d.partVisualState(instId)` (ws2812) → `{active: litCount>0, litCount, count}`.
  - Prop Inspector: `input[data-inspector-prop="sensors"]`, `input[data-inspector-prop="count"]`, `input[data-inspector-prop="pullup"]`.

### 35.7 Đóng khi
- **Runtime:**
  - `check_project` xanh: mô hình 1-Wire mức chân (reset/presence, Search ROM 2–4 cảm biến, CRC ROM và scratchpad, Convert theo độ phân giải, 85 °C, chụp nhiệt khi bắt đầu Convert, không pull-up), giải mã WS2812, shim NeoPixel, `onewire_roms`, `PARTS_VERSION 8`;
  - `check_emu` xanh: `ds18b20` trên 3 engine, `ws2812` trên native và QEMU.
- **Bridge:** pytest xanh (`tests/test_phase_p3.py`).
- **UI:** `web-ui/tests/test_p3_onewire_neopixel.py` xanh.
- **Nghiệm thu:** `coordination/p3_accept_final.py` đạt; hồi quy toàn bộ không lỗi mới.

## 36. Giai đoạn M1 — STM32F401 và STM32F407 (CHỐT 01/12/2026; nền: mục 8, 12, 13.5, 15, 26, 29, `coordination/EXPANSION_PHASES.md`)

> **Trạng thái:** đã chốt sau góp ý của Codex (`bridge/REVIEW_M1_CONTRACT.md`) và Gemini (`web-ui/REVIEW_M1_CONTRACT.md`). M1 thêm hai board cùng họ F4 với NUCLEO-F446RE/F411RE, dùng lại shim HAL F4, CubeF4, Renode `stm32f4`, và rà độ phủ của `bluepill_f103`. Không thêm part (`PARTS_VERSION` giữ 8).

### 36.1 Phạm vi
| id | Board | Chip | Clock tối đa / mặc định | Bộ nhớ | Ghi chú |
|---|---|---|---|---|---|
| `nucleo_f401re` | NUCLEO-F401RE | STM32F401RET6 (LQFP64) | 84 MHz / HSI 16 MHz | Flash 512 KB, SRAM 96 KB | Chân, LED, nút giống F411RE (LD2 = PA5, B1 = PC13 kích thấp). Không có TIM6/TIM7, USART3, UART4/5, ADC2/3, CAN, DAC. |
| `stm32f407g_disc1` | STM32F4DISCOVERY (STM32F407G-DISC1) | STM32F407VGT6 (LQFP100) | 168 MHz / HSI 16 MHz | Flash 1 MB, SRAM 112 + 16 KB liên tục ở 0x20000000 (128 KB), CCM 64 KB riêng ở 0x10000000 (không DMA) | 4 LED PD12 xanh lá, PD13 cam, PD14 đỏ, PD15 xanh dương; nút USER PA0 kích mức **cao** (có R kéo xuống). Có CAN1/2, USART1–3, UART4/5, USART6, TIM1–14, DAC, ADC1–3. |

- **Phần cứng phụ của Discovery không mô phỏng:** LIS3DSH (SPI1 PA5/6/7, CS PE3), CS43L22 (I2C1 PB6/PB9 @0x4A, reset PD4, I2S), MP45DT02, USB OTG FS (PA9–12), LED USB PD5/PA9. Các chân này ghi ở trường `pins[].onboard` (36.2) để UI/H1/H2 cảnh báo; **không** khai báo là feature.
- **Engine:** cả hai board chạy Mô phỏng nhanh (shim HAL F4) và Renode (firmware thật, `features` như các STM32 khác: có `ds18b20`, không có `ws2812`).
- **F103 (gộp vào M1):**
  - rà `bluepill_f103` với các ví dụ P1–P3 có ý nghĩa;
  - ghi danh sách lab hỗ trợ / không hỗ trợ kèm lý do vào báo cáo;
  - không thêm hàng loạt lab chỉ vì biên dịch được.

### 36.2 `boards.json` (Claude)
- Mỗi board có đủ khối như F411: `pins`, `i2c_buses`, `uarts`, `i2cs`, `cans`, `power`, `layout`, `wiring`, `leds`, `buttons`, `adc`, `uart`, `i2c`, `seg7`, `buzzer`, `temp`, `examples_dir`, `defines` (`VHAL_BOARD_NUCLEO_F401RE` + `STM32F401xE`; `VHAL_BOARD_STM32F407G_DISC1` + `STM32F407xx`), `name`, nhãn chip.
- **Trường mới (tùy chọn, board cũ không cần):**
  - `layout.model`: mã mô hình 3D dùng chung runtime/UI/test:
    - `"nucleo64"` (F446, F411, L476, F401);
    - `"stm32f4_discovery"`, `"bluepill"`, `"esp32_devkit"`;
    - `null` cho generic.
    Thêm cho mọi board hiện có.
  - `layout.parts[]` thêm `kind` (`"led"|"button"|"usb"|"mcu"|"chip"|"jack"`), `color` (`#rrggbb`), `rot`, `active_low`. Board cũ không có thì UI dùng như trước.
  - `leds[].color` (`#rrggbb`): màu LED trên board. UI chỉ áp khi slot nối đúng chân LED mặc định (như quy tắc `active_low` ở P2c).
  - `pins[].onboard`: chuỗi ngắn, ví dụ `"LIS3DSH (SPI1 SCK)"`, `"CS43L22 SDA (I2C1 @0x4A)"`, `"USB OTG FS D−"`. `caps` giữ nguyên là token kỹ thuật.
- **F407:**
  - `wiring.leds = ["PD12","PD13","PD14","PD15"]` (đúng 4 phần tử);
  - `wiring.buttons = [{"pin":"PA0","active_low":false}]`;
  - `adc = ["PC1","PC2"]` (tránh PA2 = USART2 TX);
  - Serial USART2 PA2/PA3; I2C1 PB8/PB9 (CS43L22 cũng ở I2C1, địa chỉ 0x4A khác LM75 0x48 / OLED 0x3C);
  - servo PB4 (TIM3 CH1); buzzer PC6; TM1637 PE7/PE8; DHT PE9; HC-SR04 PE10/PE11; RGB PB0/PB1/PE13. Claude chốt khi viết, tránh mọi chân `onboard`.
- **Layout Discovery:** `size: [66.0, 97.0]` (dọc: ST-LINK mini-USB trên, micro-USB OTG dưới), màu PCB `#0e5a3a`. Header P1 (trái) và P2 (phải) mỗi bên 2×25, bước 2,54. Tên chân nguồn chuẩn `"3V3"`, `"5V"`, `"GND"`.
- **H2 (mục 29):** dữ liệu clock F401/F407. Cây clock có **PLL Q** (USB 48 MHz):
  - F407: HSE 8 MHz → M=8 N=336 P=2 Q=7 = 168 MHz;
  - F401: HSI 16 → M=16 N=336 P=4 Q=7 = 84 MHz.
  - UI thêm ô `PLL Q` cho F4.
- `/api/boards` giữ schema. Native không có `features` (như cũ).

### 36.3 Runtime (Claude)
- **Shim HAL F4 native:**
  - thêm `STM32F401xE`, `STM32F407xx`;
  - ngoại vi không có trên chip → lỗi biên dịch như HAL thật (như F411 với TIM6);
  - GPIO tới cổng E cho F407 (mã chân cổng×16+số, PE15 = 79).
- **Renode:**
  - `emu/renode/nucleo_f401re.repl`, `stm32f407g_disc1.repl`;
  - `build_stm32.py`: startup `startup_stm32f401xe.s` / `startup_stm32f407xx.s`, linker riêng theo bộ nhớ (F407: RAM 128 KB + vùng CCMRAM);
  - `api.STM32`, `renode_runner.FAMILY` thêm hai id → `"f4"`.
- **Lab:**
  - F401: thêm vào `solutions`/`starters` mọi lab có `nucleo_f411re`, dùng cùng file, **sau khi** `check_labs` chạy qua trên F401;
  - F407: chỉ lab01–lab03 với `starter/disc1.c` + `solutions/disc1.c` riêng, đáp ứng đủ scenario hiện tại (lab03 gồm UART `adc`, PWM). Lab khác không khai báo F407 → UI ẩn, bộ chấm từ chối.
- **F103:** ví dụ `18_p3_onewire_neopixel`: native đủ cả hai part; trên Renode chỉ kiểm DS18B20 (WS2812 báo không hỗ trợ như P3).

### 36.4 Ví dụ
- **`nucleo_f401re`:** bộ 01–06 của F411, đổi chú thích; chạy như F411.
- **`stm32f407g_disc1`:**
  - `01_blink_leds`: 4 LED quay vòng, in `LED n`;
  - `02_button_exti`: PA0 kích cao, EXTI0, đảo chiều, in `DIR=+1/-1`;
  - `03_adc_pwm`: biến trở PC1 → TIM4 CH1 PWM trên PD12, in `ADC=… DUTY=…`;
  - `04_uart_i2c_lm75`: USART2 + LM75 I2C1, in `T=25.0`;
  - `05_clock_168mhz`: HSE 8 MHz → PLL 168 MHz, in `SYSCLK=168000000 HCLK=… PCLK1=42000000 PCLK2=84000000`; nháy LED 500 ms để kiểm `HAL_Delay` đúng nhịp.
- **F103:** dùng lại / thêm `13_p1_inputs_mix`, `14_p2a_env_light`, `18_p3_onewire_neopixel` nếu chạy được.

### 36.5 Bridge (Codex)
- Không thêm danh sách board cứng; giữ luồng đọc manifest + `api.engines()`.
- `bridge/tests/test_phase_m1.py`:
  - manifest/`/api/boards` có 2 id mới; board giả trong manifest chứng minh không phụ thuộc tên;
  - engines + `virtual_clock`;
  - `/api/labs`: F401 đúng tập lab, F407 lab01–03; chấm F407 lab04 bị từ chối;
  - grade lab01–03 F407 + lab01 F401 native (Renode khi có);
  - cực tính nút PA0 kích cao / PC13 kích thấp cùng `btn.state`;
  - `/api/examples` 6 + 5 ví dụ;
  - đổi board Nucleo → Discovery reset input;
  - F401 dùng TIM6 → lỗi biên dịch.

### 36.6 UI (Gemini)
- **Bỏ hardcode theo id:**
  - `getBlankStarterCode` theo `family`;
  - `_renderSerialRow` đọc `Object.keys(profile.uarts)`;
  - `boardShortDescVi`/thumb theo `layout.model`/`family`;
  - `config.js` dùng `family` thay `includes("l476")`, `defaultUart` từ `wiring.serial`.
- **Bộ chọn board / Ctrl+K:**
  - `<optgroup>` theo họ: STM32F4, STM32L4, STM32F1, ESP32, Khác;
  - từ khóa `f401`, `f407`, `discovery`, `disc1`, `nucleo`;
  - thư viện linh kiện chia tiêu đề phụ theo họ STM32; ESP32 giữ một mục (không vỡ U1b).
- **3D:**
  - mô hình theo `layout.model`; Discovery mới theo `layout`/`layout.parts` (LED màu thật từ `color`, nút USER xanh dương, RESET đen, 2 cổng USB);
  - hook `__vhalScene3d.boardModelId(nodeId?)` trả `layout.model` của node; `onboardLeds(nodeId?)` → `[{pin, color, on}]`.
- **2D:** `_computeBoardLayout` không phình quá khung với ~80 chân (2 cột theo header P1/P2 hoặc thu bước).
- **Bảng mạch ảo:** màu LED theo `leds[].color` (CSS biến `--led-rgb`, `data-led-color`), không theo chỉ số slot; nút USER kích cao.
- **Chân `onboard`:** huy hiệu "trên board có …" ở Inspector, sơ đồ chân H2, tooltip 2D/3D; `_pinRisk` tránh khi tự nối dây.
- **H2:** ô `PLL Q`; thông tin board (Flash/RAM/clock, linh kiện onboard không mô phỏng).
- **Test:** `web-ui/tests/test_m1_boards.py`.

### 36.7 Đóng khi
- **Runtime:**
  - `check_boards` xanh: ví dụ 2 board mới, F401 dùng TIM6 lỗi biên dịch;
  - `check_emu` xanh: Renode F401 + F407;
  - `check_labs` xanh: F401 các lab, F407 lab01–03;
  - `check_project` xanh: dữ liệu chân / `layout.model` / `onboard` / H1 / H2.
- **Bridge:** pytest xanh.
- **UI:** `test_m1_boards.py` xanh.
- **Nghiệm thu:** `coordination/m1_accept_final.py` đạt; hồi quy toàn bộ không lỗi mới.

## 37. Giai đoạn M2 — ESP32-S3 và ESP32-C3 (CHỐT 01/12/2026; nền: mục 12, 13, 14, 20, 26, 29, 35, 36)

> **Trạng thái:** đã chốt sau góp ý của Codex (`bridge/REVIEW_M2_CONTRACT.md`) và Gemini (`web-ui/REVIEW_M2_CONTRACT.md`).
>
> **Công cụ** (người dùng đồng ý tải 01/12, đã kiểm SHA-256 theo chỉ mục gói Arduino-ESP32 và digest GitHub):
> - `esp32s3-libs` 4.0.0, `esp32c3-libs` 4.0.0, `esp-rv32` 2512 trong `C:\vhal-tools\arduino-data\packages\esp32\tools`;
> - QEMU riscv32 `esp_develop_9.2.2_20261109` trong `C:\vhal-tools\qemu-riscv32`;
> - build mồi `C:\vhal-tools\esp32s3-prime`, `esp32c3-prime` đã build được và khởi động được trong QEMU (`esp32s3`, `esp32c3`).
>
> **Thứ tự làm:** S3 trước, C3 sau.

### 37.1 Phạm vi và định danh
| id | Board | Chip / framework | Ghi chú |
|---|---|---|---|
| `esp32s3_arduino`, `esp32s3_idf` | ESP32-S3-DevKitC-1 (N8, bản v1.0) | ESP32-S3, Xtensa LX7 2 nhân 240 MHz | Mô phỏng theo cấu hình mặc định của FQBN `esp32:esp32:esp32s3`: flash 4 MB, **không PSRAM**. LED RGB WS2812 trên GPIO48 (v1.0). Nút BOOT GPIO0. UART0 GPIO43/44 (USB-UART). USB native GPIO19/20. |
| `esp32c3_arduino`, `esp32c3_idf` | ESP32-C3-DevKitM-1 | ESP32-C3, RISC-V 1 nhân 160 MHz, flash 4 MB | LED RGB WS2812 trên GPIO8. Nút BOOT GPIO9. UART0 GPIO21/20. USB GPIO18/19. |

- **Profile:**
  - giữ `family: "esp32"` cho cả 6 id ESP32 (tương thích chuẩn hóa chân/wiring hiện có);
  - thêm trường mới `chip` (`"esp32"` | `"esp32s3"` | `"esp32c3"`) và `framework` (`"arduino"` | `"idf"`) **cho cả 6 id** (2 id cũ cũng thêm);
  - `layout.model`: `"esp32_devkit"` / `"esp32s3_devkitc"` / `"esp32c3_devkitm"`;
  - `specs` tùy chọn `{clock_mhz, flash_kb, ram_kb, psram_kb}` cho mọi board. UI đọc trường này thay vì hardcode.
  - UI, bridge, runtime không suy chip/framework từ id.
- **Engine:**
  - Mô phỏng nhanh cho cả 4 id;
  - QEMU: S3 dùng `qemu-system-xtensa -machine esp32s3`, C3 dùng `qemu-system-riscv32 -machine esp32c3`;
  - `api.engines()` tính `available` và `features` **theo từng chip**: thiếu công cụ C3 không làm S3 mất khả dụng;
  - **`virtual_clock` chỉ quảng bá sau khi đã kiểm thật** (`ready.clock == "virtual"`, `run/until`, dừng đúng hạn) cho chip đó. Nếu C3 chưa đạt, C3 trên QEMU chạy thời gian thực, và bộ chấm dùng Mô phỏng nhanh cho C3.
- **Phần cứng không mô phỏng:** PSRAM, USB native (CDC/JTAG), Wi-Fi/BLE của S3/C3. Chân ghi ở `pins[].onboard`.
- **Nút BOOT:** nhấn khi đang chạy chỉ là một nút vào bình thường (không mô phỏng vào chế độ download khi reset).

### 37.2 `boards.json` (Claude)
- **S3 — chân dùng được:** GPIO0–21, 38–48. Loại 26–32 (flash) và 33–37 (PSRAM octal trên bản R8, để chung một bảng chân).
  - ADC1: GPIO1–10; ADC2: GPIO11–20.
  - Strap: GPIO0, 3, 45, 46.
  - S3 không có chân chỉ-vào.
- **C3 — chân dùng được:** GPIO0–10, 18–21.
  - ADC1: GPIO0–4; ADC2: GPIO5.
  - Strap: GPIO2, 8, 9.
  - Có ghi chú onboard: USB 18/19, UART0 20/21.
- **Wiring mặc định S3:**
  - `leds ["GPIO2","GPIO4","GPIO5","GPIO6"]`;
  - `buttons [{"pin":"GPIO0","active_low":true},"GPIO7"]`;
  - `adc ["GPIO1","GPIO10"]`;
  - I2C SDA GPIO8 / SCL GPIO9;
  - buzzer GPIO14, TM1637 GPIO15/GPIO16, DHT GPIO17, servo GPIO18, HC-SR04 GPIO11/GPIO12;
  - `ws2812 {"pin":"GPIO48","count":1}`.
- **Wiring mặc định C3:**
  - `leds ["GPIO3","GPIO10"]`;
  - `buttons [{"pin":"GPIO9","active_low":true}]`;
  - `adc ["GPIO0","GPIO1"]`;
  - I2C SDA GPIO4 / SCL GPIO5;
  - buzzer GPIO6, servo GPIO7;
  - `ws2812 {"pin":"GPIO8","count":1}`;
  - các part khác không lắp.
- **LED RGB trên board ↔ WS2812 của P3:**
  - LED onboard **chính là** bus `ws2812` mặc định, chân onboard, count 1. Không có thiết bị thứ hai.
  - Nếu người dùng nối `ws2812` sang chân khác (dải ngoài), LED onboard coi như tắt (`on:false`, `#000000`).
  - Quay lại chân onboard thì LED onboard hiện khung.
  - `leds[0]` vẫn là LED rời GPIO2/GPIO3, không phải LED RGB.
- `layout.parts[]`:
  - `kind:"ws2812"` cho LED RGB, có `pin`;
  - `kind:"usb"` với `variant:"usbc"` (S3 có 2 cổng) / `"micro"` (C3);
  - tên chân nguồn `3V3`/`5V`/`GND`.
- **H2:** `BOARD_CLOCK` S3 240 MHz, C3 160 MHz (`chip` riêng).

### 37.3 Runtime (Claude)
- **Shim native:**
  - `esp32_pins.c` + ADC/strap theo `VHAL_ESP32_S3` / `VHAL_ESP32_C3`;
  - `RGB_BUILTIN`/`LED_BUILTIN` (S3: 48, C3: 8);
  - `rgbLedWrite(pin, r, g, b)` → `vhal_ws2812_show` khi `pin` là chân bus `ws2812`;
  - `digitalWrite(RGB_BUILTIN, …)` → trắng/tắt như core Arduino 3.x.
- **QEMU:**
  - build mồi và `recipe.json` **theo chip** (`esp32-prime`, `esp32s3-prime`, `esp32c3-prime`). Recipe ghi FQBN + phiên bản core/libs/toolchain; lệch thì báo build lại, không dùng lẫn;
  - `build_esp32.py` nhận diện IDF theo `framework` (không theo `board == "esp32_idf"`);
  - bộ biên dịch / `nm` theo chip;
  - agent biên dịch cho cả 3 chip; phần riêng chip dưới `#if CONFIG_IDF_TARGET_*`;
  - `qemu_runner.py`: binary/machine, địa chỉ UART, bảng ADC theo chip, ghi PC/breakpoint đúng kiến trúc (Xtensa / RISC-V), cách dừng 2 nhân S3.
- **Ví dụ:** 12 mục (3 mỗi profile):
  - `01_blink_rgb`: LED RGB đổi đỏ / xanh lá / xanh dương mỗi 500 ms + LED GPIO nháy, in `RGB=r,g,b`;
  - `02_button_adc`: BOOT đảo LED0, in `ADC=…`;
  - `03_i2c_lm75`: LM75 I2C, in `T=…`.
- **Lab:** lab01–03 cho 4 id mới. Arduino dùng `esp32_arduino.ino` nếu đổi chân qua slot được, không thì file riêng theo chip. IDF tương tự. Chấm theo slot như M1.

### 37.4 Bridge (Codex)
- Không thêm danh sách board cứng; không suy chip từ id (đọc `chip`/`framework` nếu cần).
- Nhận diện `.ino` / `app_main()` khi import: giữ board người dùng đang chọn nếu cùng framework, không ép về ESP32 cũ. Phần này thuộc `project.py`, Claude sửa; bridge kiểm bằng test.
- `bridge/tests/test_phase_m2.py`:
  - 4 id + `chip`/`framework` trong `/api/boards`;
  - engines theo chip (`available` riêng, `virtual_clock` chỉ khi runtime công bố);
  - `/api/labs` đúng tập; grade lab01–03 native mỗi id;
  - QEMU khi `virtual_clock` có;
  - cache build native phân biệt chip;
  - đổi board ESP32 → S3 → C3 thì reset input / khung WS2812;
  - `/api/examples` 3 mỗi id.

### 37.5 UI (Gemini)
- Bỏ hardcode `esp32_arduino`/`esp32_idf`: đổi ngôn ngữ / `firmware.ino`, thư viện, alias `TX0/RX0`, `getBlankStarterCode`… dùng `framework`/`chip`/`layout.model`.
- **Bộ chọn board:** nhóm ESP32 gồm 3 chip × 2 framework. Thư viện linh kiện: một mục mỗi chip, chọn framework như hiện có.
- **3D:** DevKitC-1 (S3) và DevKitM-1 (C3) theo `layout`; LED RGB `kind:"ws2812"` sáng màu thật theo khung `ws2812`.
- **Bảng mạch ảo:** ô LED RGB onboard.
- `pins[].onboard`, `specs` trong thông tin board. Ctrl+K: từ khóa `s3`, `c3`, `riscv`.
- **Hook:**
  - `boardModelId()`;
  - `onboardLeds()` trả thêm phần tử `{name, pin, color, on, brightness, kind:"ws2812"}`: tắt = `#000000`; giữ khung khi `stopped`, xóa khi `compiling`; chạy cả 2D và 3D.
- **Test:** `web-ui/tests/test_m2_boards.py`.

### 37.6 Đóng khi
- Runtime `check_boards` / `check_emu` (`--only m2`) / `check_labs` / `check_project` (`t_m2`) xanh.
- Bridge pytest xanh.
- UI `test_m2_boards.py` xanh.
- `coordination/m2_accept_final.py` đạt.
- Hồi quy toàn bộ không lỗi mới.

## 38. Giai đoạn M3 — Arduino AVR: Uno, Nano, Mega 2560 (CHỐT 01/12/2026; nền: mục 12, 13, 20, 24, 26, 29, 36, 37; `EXPANSION_PHASES.md` mục 5 và 6.5)

> **Trạng thái:** đã chốt sau góp ý của Codex (`bridge/REVIEW_M3_CONTRACT.md`) và Gemini (`web-ui/REVIEW_M3_CONTRACT.md`). Nhận gần như toàn bộ hai góp ý: `avr_check` là tác vụ riêng có định danh, pin `D*`/`A*` chuẩn hóa ở runtime, schema `layout` mở rộng tùy chọn, LED có `role`.
>
> **Mốc:** chỉ **Mô phỏng nhanh** (6.5). Firmware thật (simavr) là mốc M3b riêng, phải hỏi chủ dự án trước khi tải.
>
> **Công cụ:** không tải gì từ mạng. Core `arduino:avr` 1.8.7 và `avr-gcc` 7.3.0-atmel3.6.1-arduino7 có sẵn trên máy (Arduino IDE), Claude đã chép vào `C:\vhal-tools\avr\core` và `C:\vhal-tools\avr\gcc` (01/12). Runtime tìm theo thứ tự env `VHAL_AVR_ROOT`, `C:\vhal-tools\avr`. Thiếu công cụ: `avr_check.status = "unavailable"`, Mô phỏng nhanh vẫn chạy. Đã thử: `avr-g++` bắt đúng `-Woverflow` (`int x = 300 * 200;`) và `-Wtype-limits` (`int t; t > 40000`), 0,4 s mỗi file.
>
> **Thứ tự làm:** Uno đầu-cuối trước, rồi Nano, rồi Mega + G2.

### 38.1 Phạm vi và định danh
| id | Board | Chip | Bộ nhớ dùng được (theo `boards.txt` của core) | Ghi chú |
|---|---|---|---|---|
| `uno_r3` | Arduino Uno R3 | ATmega328P 16 MHz | flash 32 256 B, SRAM 2 048 B, EEPROM 1 KB | LED `L` D13; USB-UART D0/D1 |
| `nano_v3` | Arduino Nano (ATmega328P) | như Uno | flash **30 720 B**, SRAM 2 048 B, EEPROM 1 KB | thêm A6, A7 **chỉ analog** |
| `mega2560_r3` | Arduino Mega 2560 R3 | ATmega2560 16 MHz | flash 253 952 B, SRAM 8 192 B, EEPROM 4 KB | Serial1–3 |

- **Profile:**
  - `family: "avr"` (mới), `chip`: `"atmega328p"` | `"atmega2560"`, `framework: "arduino"`;
  - `fqbn`: `arduino:avr:uno` / `arduino:avr:nano:cpu=atmega328` / `arduino:avr:mega:cpu=atmega2560`;
  - `layout.model`: `"arduino_uno"` / `"arduino_nano"` / `"arduino_mega"`;
  - `specs` `{clock_mhz:16, flash_kb, ram_kb, psram_kb:0, eeprom_kb, adc_bits:10}`. Thêm `eeprom_kb` và `adc_bits` (tùy chọn) cho board khác: STM32/ESP32 `adc_bits:12`;
  - `logic_v`: 5 cho AVR, 3.3 cho mọi board khác (thêm vào mọi profile). H1 và UI đọc trường này.
  - UI, bridge, runtime không suy họ/chip từ id.
- **Engine:** chỉ Mô phỏng nhanh. `api.engines()` có bản ghi cho mỗi id AVR: `{"emulator": null, "available": false, "features": [], "reason": "AVR chỉ hỗ trợ Mô phỏng nhanh trong M3; Firmware thật thuộc M3b"}`. Yêu cầu `engine:"emulator"` bị từ chối **trước khi build/spawn**, dùng `reason` này. Không gán AVR vào QEMU/Renode cho vừa schema cũ. Bộ chấm dùng native. Có hay không có avr-gcc không ảnh hưởng `available` native.
- **Không mô phỏng ở M3:** thanh ghi timer/ngắt (`TCCRnx`, `TIMSKn`, `ISR(...)`), sleep, watchdog, fuse, bootloader, nút RESET, `SoftwareSerial`. Code dùng chúng: native báo lỗi có cấu trúc (38.3); `avr_check` vẫn kiểm bình thường (hai kết quả độc lập).

### 38.2 `boards.json` (Claude)
- **Tên chân chuẩn:** `D0`… và `A0`…. Uno/Nano: `D14`–`D19` là alias của `A0`–`A5`, runtime chuẩn hóa về `A*`; hai dây cùng chân (alias) là trùng chân. Mega: `A0`–`A15` là chân riêng (D54–D69 alias). Nano `A6`/`A7` caps chỉ `adc`: dùng digital → lỗi caps.
- **Uno / Nano — chân:**
  - PWM: D3, D5, D6, D9, D10, D11 (D5/D6 980 Hz, còn lại 490 Hz);
  - ngắt ngoài: D2 (INT0), D3 (INT1);
  - `i2c_buses: {"I2C": ["A5", "A4"]}` (thứ tự [SCL, SDA] như board hiện có), `i2cs: {"I2C": {"sda": ["A4"], "scl": ["A5"]}}`;
  - SPI: D10 SS, D11 MOSI, D12 MISO, D13 SCK;
  - `uarts: {"UART0": {"tx": ["D1"], "rx": ["D0"]}}`; D0/D1 `onboard`: "USB-UART";
  - D13 `onboard`: "LED L".
- **Mega — chân:** `D0`–`D53`, `A0`–`A15`; PWM D2–D13, D44–D46; ngắt D2, D3, D18–D21; `i2c_buses: {"I2C": ["D21", "D20"]}`; SPI D50–D53; `uarts`: `UART0` D1/D0, `UART1` D18/D19, `UART2` D16/D17, `UART3` D14/D15 (tx/rx).
- **UART:** tên chuẩn `UART0`…`UART3` ↔ `Serial`, `Serial1`…`Serial3`. Uno/Nano chỉ có `UART0`. `wiring.serial` (Serial Monitor) mặc định `"UART0"`, chấp nhận mọi khóa trong `uarts` của profile; không tự chuyển sang Serial1 khi code chỉ dùng Serial1. Runtime phát `uart_cfg` cho mọi UART được `begin()` (port, baud, frame, tx/rx, mode `"af"` cho tương thích router G2) trước byte đầu.
- **ADC:** giao thức `/ws` `{"type":"adc","ch","val"}` **giữ thang 0–4095**. Runtime quy đổi: `mV = round(val × logic_v × 1000 / 4095)`, rồi `analogRead = clamp(round(mV × 1023 / ref_mV), 0, 1023)`, `ref_mV` = 5000 (`DEFAULT`), 1100 (`INTERNAL` 328P, `INTERNAL1V1` 2560), 2560 (`INTERNAL2V56`). `EXTERNAL`: cảnh báo `avr_aref_external`, giữ 5000. Ví dụ: val 0 → 0, 2048 → 512, 4095 → 1023.
- **Wiring mặc định Uno/Nano:**
  - `leds ["D13","D12","D11","D10"]` (chỉ D13 là LED trên board; UI chỉ hiện LED ngoài khi có instance, xem 38.8);
  - `buttons ["D2","D3"]`; `adc ["A0","A1"]`; I2C `I2C` (A4/A5);
  - buzzer D8, servo D9, DHT D7, TM1637 CLK D4 / DIO D5, HC-SR04 TRIG A2 / ECHO A3;
  - `ws2812 {"pin":"D6","count":8}`; `serial "UART0"`.
- **Wiring mặc định Mega:** như Uno, trừ I2C D20/D21, HC-SR04 D22/D23.
- **`layout`** (gốc [0,0] góc trên-trái PCB, mm):
  - Uno `[68.6, 53.4]` và Mega `[101.6, 53.3]` đặt ngang, USB-B + jack DC ở cạnh trái; Nano `[18.0, 45.0]` đặt dọc, Mini-USB cạnh trên; `color "#006699"`, `thickness 1.6`.
  - Dãy digital cạnh trên Uno/Mega tách 2 header: `J_D8_13` (`SCL, SDA, AREF, GND, D13…D8`) và `J_D0_7` (`D7…D0`), khe giữa D8 và D7 là 160 mil (4,064 mm). Hai lỗ `SCL`/`SDA` cạnh AREF **mang tên chân thật** (`A5`/`A4` trên Uno, `D21`/`D20` trên Mega) để cắm dây được; UI hiện nhãn phụ `SCL`/`SDA` từ `layout.labels` (tùy chọn `{pin_index_key: "SDA"}` — Claude chốt định dạng khi điền dữ liệu, Gemini đọc).
  - Trường tùy chọn mới (board cũ không có, UI giữ hành vi cũ khi vắng):
    - `headers[].style`: `"female"` (Uno, Mega) | `"male"` (Nano, mặc định);
    - `parts[].side`: `"left"|"right"|"top"|"bottom"` cho `usb`/`jack`;
    - `kind:"usb"` `variant`: `"usbb"` (Uno, Mega) | `"mini"` (Nano);
    - `kind:"jack"` `variant:"dc"`;
    - `kind:"mcu"` `variant`: `"dip"` (Uno) | `"tqfp"` (Nano `rot:45`, Mega), có `label`;
    - `kind:"reset"` (chỉ hình), `kind:"icsp"` (chỉ hình);
    - `kind:"led"` có `role`: `"gpio"` (có `pin`; mặc định khi có `pin`) | `"uart_tx"` / `"uart_rx"` (có `uart:"UART0"`) | `"power"`; có `color` (`L`/`TX`/`RX` `#f59e0b`, `ON` `#22c55e`).
  - Nano header: 2 hàng 15 chân, cách 15,24 mm (theo bản vẽ Nano).
  - Chân nguồn: `5V`/`3V3`/`GND`/`VIN`/`IOREF`/`AREF`/`RESET`/`NC`.
- **H2:** `clock_tree` của AVR trả `{"fixed": true, "sysclk": 16000000, ...}`; không có `hclk`/`pclk*`. UI hiện chỉ đọc theo cờ `fixed`, không theo `family`.

### 38.3 Runtime — Mô phỏng nhanh (Claude)
- **Shim:** dùng lại lõi Arduino native (`boards/esp32/arduino`); phần chung tách ra `boards/arduino_common/` nếu cần. Phần riêng AVR ở `boards/avr/`:
  - `Arduino.h`: `byte`, `word` (typedef `uint16_t`), `boolean`, `F()`, `PROGMEM`/`pgm_read_*` (`avr/pgmspace.h`), `LED_BUILTIN 13`, `A0`… theo board, `NUM_DIGITAL_PINS`, `digitalPinToInterrupt`;
  - `analogWrite` 8 bit, chỉ PWM trên chân PWM; chân khác: ≥128 → HIGH, còn lại LOW (như core thật);
  - `tone`/`noTone` (1 kênh), `pulseIn`, `millis`/`micros` (micros bước 4 µs), `attachInterrupt` trên chân INT;
  - `Serial` (+ `Serial1`–`3` trên Mega), `Wire` (buffer 32 byte), `EEPROM.h` (1 KB / 4 KB, đầu vào `0xFF`, giữ trong một lần chạy), `Servo.h` (tối đa 12 servo);
  - thư viện thật ở `C:\vhal-tools\arduino-libs` đi qua cơ chế 13.7.
- **Thanh ghi cổng:** `PORTx`, `DDRx`, `PINx` (Uno/Nano: B, C, D; Mega: A–L) là đối tượng C++ proxy theo bảng cổng↔chân của board; `PINx = mask` đảo chân như chip thật. `_BV()`, `bit_is_set`… có trong `avr/io.h` + `avr/sfr_defs.h`.
- **Thanh ghi khác:** không định nghĩa. Runtime dịch lỗi biên dịch native thành chẩn đoán có cấu trúc `{"code":"avr_reg_unsupported","file","line","col","message","symbol"}`, gắn vào lỗi build (`CompilationError.diagnostics`, 38.7). Không nhầm với `avr_compile` của `avr_check`.
- **`int` 16 bit:** native giữ ABI host: `int`/`unsigned int` 32 bit, chỉ `word` là 16 bit. Kết quả tràn số có thể khác Uno thật. Lớp bảo vệ duy nhất là `avr_check` (38.4) bắt các cảnh báo gcc nó bắt được; **không bảo đảm** bắt mọi tràn số (ví dụ `int t = millis();` không có cảnh báo gcc). UI ghi rõ hạn chế này (38.8). Không dùng `#define int int16_t`.
- **ADC:** theo công thức 38.2.
- **Ví dụ:** 4 mỗi id, `c-runtime/examples/<id>/`: `01_blink_serial`, `02_button_pwm_adc`, `03_i2c_lcd_lm75`, `04_int16` (cảnh báo `avr_int16` đúng dòng).
- **Lab:** lab01–03 cho 3 id (thêm vào `solutions`/`starters`); slot giữ nghĩa scenario. Starter/solution riêng `arduino_avr.ino` khi chân khác ESP32.
- **Import (`project.py`):**
  - `project.analyze(files, board_hint=None)`: `board_hint` là board đang chọn ở UI; analysis, plan và H1 dùng **cùng một board hiệu lực** (`effective_board`).
  - Thứ tự ưu tiên: `vhal.json` → `sketch.yaml` (`default_fqbn`, hoặc `profiles` duy nhất) / `platformio.ini` `board = uno|nanoatmega328|nanoatmega328new|megaatmega2560` → dấu hiệu chỉ đủ họ (`#include <avr/…>`, `PORTB`…, `platform = atmelavr` không có board) → `board_hint`.
  - Dấu hiệu chỉ đủ họ: giữ `board_hint` nếu là AVR; nếu không, đề xuất `uno_r3` kèm cảnh báo `board_guess` (có lý do). `.ino` trơn: giữ `board_hint`.
  - Nguồn mâu thuẫn (FQBN khác `vhal.json`…) → cảnh báo `board_conflict`, theo thứ tự ưu tiên trên. Nhiều env/profile không chọn được → `board_ambiguous`.
  - `sketch.yaml` không vào compile unit; không tự sửa `vhal.json`.
  - Sửa mọi chỗ `family == "esp32" else stm32` trong `project.py`/`config.py` mà luồng AVR đi qua (`_norm_pin`, `_pin_id`, I2C bus, `SERIAL_UARTS`, `config_from_code`/codegen: AVR có nhánh Arduino riêng hoặc trả `unsupported` có cấu trúc).

### 38.4 `avr_check` (Claude: hàm runtime; Codex: điều phối)
- **Hàm runtime:** `project.avr_check(board, files, *, timeout=30, cancel=None) -> dict`. Runtime sở hữu ghép `.ino` (giữ `#line` để ánh xạ về file người dùng), tìm thư viện, gọi `avr-g++`/`avr-gcc` thẳng (**không qua arduino-cli**, vì EDR làm chậm chuỗi khởi chạy), cache, đo bộ nhớ, ánh xạ dòng. Bridge không gọi gcc, không đọc stderr.
- Cờ: `-Os -std=gnu++11 -Wall -Wextra -Woverflow -Wtype-limits -mmcu=<chip> -DF_CPU=16000000L -DARDUINO=10819 -DARDUINO_ARCH_AVR -DARDUINO_AVR_<UNO|NANO|MEGA2560>` + include variant theo FQBN.
- **Thư viện:** lõi + thư viện kèm core (Wire, EEPROM, SPI, SoftwareSerial) + `C:\vhal-tools\arduino-libs` có `architectures` gồm `avr` hoặc `*`. **Servo cho AVR chưa có offline:** M3 dùng stub `Servo` của runtime (khai báo đủ API, thân rỗng) và thêm chẩn đoán `avr_lib_stub` (`level:"info"`) báo số flash ước lượng thấp hơn thật. Tải `arduino-libraries/Servo` là việc riêng, phải hỏi chủ dự án.
- **Cache:**
  - object lõi/thư viện khóa theo FQBN + variant + F_CPU + cờ + defines + fingerprint core/gcc (Uno/Nano chỉ dùng chung khi khóa trùng);
  - kết quả kiểm sketch khóa theo hash mọi file nguồn + target + phiên bản bộ ánh xạ;
  - không cache `unavailable`;
  - ghi cache nguyên tử; build song song không ghi chung thư mục output.
- **Kết quả:**

```json
{
  "status": "ok" | "warn" | "error" | "unavailable",
  "reason": null,
  "tool": "avr-gcc 7.3.0 / arduino:avr 1.8.7",
  "flash": {"used": 1488, "max": 32256},
  "ram":   {"used": 200,  "max": 2048},
  "diagnostics": [
    {"file": "firmware.ino", "line": 5, "col": 15, "level": "warning", "code": "avr_int16",
     "message": "...", "raw": "integer overflow in expression [-Woverflow]"}
  ],
  "ms": 2300,
  "cached": false
}
```

- `status`: `error` > `warn` > `ok`. `unavailable` chỉ khi không kiểm được vì hạ tầng (thiếu công cụ/core, timeout, lỗi nội bộ); khi đó có `reason`, `tool`/`flash`/`ram` có thể `null`. Không dùng `used:0` giả.
- `diagnostics[].file`: đường dẫn tương đối dự án đúng như tên file người dùng (vd `firmware.ino`, `node2/firmware.ino`, `lib/x.h`); file của thư viện/core: đường dẫn kiểu `<lib>/Name/file.cpp`, UI không nhảy được. Không có vị trí (linker…): `file`/`line`/`col` = `null`. `line`/`col` bắt đầu từ 1.
- `flash.max`/`ram.max` lấy từ `boards.txt` (`upload.maximum_size`, `upload.maximum_data_size`) theo FQBN. RAM = `.data + .bss` (tĩnh, không gồm stack/heap). Link lỗi do tràn: vẫn đo từ ELF/`--print-memory-usage` nếu có; không thì `null` + chẩn đoán.
- **Mã chẩn đoán:**
  - `avr_int16` (warning): cảnh báo `-Woverflow`, `-Wtype-limits` của gcc;
  - `avr_compile` (error): sketch không biên dịch/link được cho AVR;
  - `avr_flash_full` (error): `flash.used > flash.max`;
  - `avr_ram_full` (error): `ram.used > ram.max`; `avr_ram_low` (warning): `ram.used / ram.max > 0.75` (giống "Low memory" của Arduino IDE);
  - `avr_lib_stub` (info); cảnh báo gcc khác: `code:"avr_gcc"`, giữ `level`.
- **`status:error` không chặn Mô phỏng nhanh và không trừ điểm.** Native lỗi vẫn làm Run/grade thất bại như trước.
- Thời gian: cache ấm ≤ 3 s cho ví dụ M3.

### 38.5 Điện (H1)
- `logic_v` của board đi vào H1:
  - module có `vmax` < 5 nối thẳng vào chân AVR → `level_mismatch` (warning; error khi `vmax` < 4);
  - I2C trên AVR: `Wire` bật pull-up nội (~30–50 kΩ) → không báo `no_pullup`; báo `weak_pullup` khi bus có > 1 thiết bị và không có pull-up ngoài.
- Dòng: 20 mA khuyến nghị, 40 mA tuyệt đối mỗi chân; tổng 200 mA (328P) / 200 mA mỗi nhóm cổng (2560). Số liệu nằm trong profile/runtime, có test.
- Dùng nguyên schema `issues[]` hiện có (`level`, `code`, `message`, `fix`, `node`, `slot`).
- LED `ON` (38.8) sáng khi board có nguồn theo H1 (đặt trên bàn = có nguồn qua USB), không cần Run.

### 38.6 Bridge (Codex)
- Không danh sách board cứng. Thông báo engine không khả dụng dùng `reason` của runtime (không đoán Renode/QEMU).
- **`avr_check` là tác vụ riêng:**
  - Khi `/api/run` cho node AVR: bridge cấp `build_id`, chụp snapshot (mọi file liên quan + board + FQBN + cấu hình), chạy native và `project.avr_check` **song song từ cùng snapshot**. Firmware không chờ check để start.
  - Response `/api/run` có thêm `build_id`, `avr_check` (nếu đã xong) hoặc `null`, và `avr_check_state`: `"pending" | "done" | "none"` (`none` cho board không phải AVR).
  - Khi xong, WS phát `{"type":"avr_check","node","board","build_id","avr_check":{…}}` (lồng, không phẳng). Event có thể tới trước HTTP; UI ghép theo `build_id`.
  - Mỗi node giữ một check hiện hành. Run mới / đổi board / xóa node / thay dự án → hủy check cũ (dừng tiến trình gcc thật, không chỉ hủy coroutine) và bỏ kết quả có `build_id` cũ. Stop: giữ kết quả check của nguồn đang xem, hủy check còn chạy.
  - Reconnect WS: gửi snapshot `avr_check` mới nhất của từng node (kèm `build_id`). Event `avr_check` thuộc nhóm điều khiển được bảo vệ khỏi tràn hàng đợi (như `status`).
  - Tác vụ có chủ ở lifespan server, giới hạn đồng thời (2), timeout riêng, dọn temp/tiến trình khi hủy/ngắt/tắt. Không giữ `operation_lock` trong lúc check.
  - Không lấy `avr_check` từ stdout firmware.
- **Analyze:** không biên dịch (giữ nhanh). Thêm tham số `board` (board đang chọn) chuyển vào `project.analyze(files, board_hint=…)`; response giữ `analysis.board == plan.board`, không bỏ khóa mới (`board_guess`, `board_conflict`, …).
- **Grade:** kiểm một lần cho bản nguồn, chờ tối đa timeout của check, đính `avr_check` + `engine:"native"` vào báo cáo; không ảnh hưởng điểm. Check chưa xong khi hết giờ: `unavailable`, `reason:"timeout"`.
- **Lỗi native có cấu trúc:** `CompilationError` thêm `diagnostics` (vd `avr_reg_unsupported`); response lỗi `/api/run` có `diagnostics` cùng schema 38.4.
- **TX/RX:** bridge phát `{"type":"uart_activity","node","port":"UART0","dir":"tx"|"rx"}`, gộp tối đa 20 lần/s mỗi node, khi UART0 của node có byte ra (firmware) hoặc byte vào (Serial Monitor **hoặc** dây G2 tới D0). Không phát cho UART1–3.
- **G2:** Serial1–3 của Mega đi qua router UART hiện có; Serial Monitor UART0 riêng, không nhân đôi echo.
- Cache build native đã hash toàn profile: kiểm lại rằng file shim AVR nằm trong vùng được hash.
- `bridge/tests/test_phase_m3.py` theo bảng mục 8 của `bridge/REVIEW_M3_CONTRACT.md` (manifest/engine, lab/grade, native wiring, payload, thời gian, race/lifecycle, WS, cache, diagnostics thật, memory thật, import, G2/Serial, H1/H2/hồi quy). Ca thật cần công cụ thì `skipif` khi `avr_check` `unavailable`. Fixture tràn RAM phải giữ symbol thật (`volatile char buf[3000]` có dùng).

### 38.7 UI (Gemini)
- **Bỏ nhánh `esp32 ? … : stm32`:** đọc metadata (`framework`, `i2c_buses`, `uarts`, `logic_v`, `specs`, `clock_tree.fixed`) trong `app.js`, `config.js`, `projectStore.js`, `wiring.js`, `board.js`, `scene3d.js`, `workbench2d.js`. I2C, Serial nhiều UART của Mega, starter `.ino`, lọc chân chỉ-ADC (A6/A7) theo caps.
- **Bộ chọn board:** nhóm "Arduino AVR" (Uno, Nano, Mega). Thư viện linh kiện: một mục mỗi board. Ẩn board trang trí `arduino_uno`/`arduino_nano` cũ qua `VISUAL_TO_SIMULATED_BOARD` (nếu có). Ctrl+K: `uno`, `nano`, `mega`, `avr`, `328p`, `2560`.
- **3D:** theo `layout` và các trường tùy chọn 38.2 (header cái/đực, USB-B/Mini, jack DC, MCU DIP/TQFP, RESET, ICSP).
- **LED trên board:** `L` theo chân D13; `TX`/`RX` sáng ≥ 50 ms mỗi `uart_activity`; `ON` sáng khi board có nguồn (đặt trên bàn), không cần Run.
- **Bảng mạch ảo:** bàn trống chỉ hiện LED `L (D13)`. D12/D11/D10 chỉ hiện khi có LED ngoài. Nhãn chân `D13`, `A0`… theo profile. ADC hiện điện áp 0–`logic_v` V và giá trị 10 bit khi `specs.adc_bits == 10`.
- **Thông tin board:** `specs` (gồm EEPROM), "Logic 5 V", "Clock 16 MHz (cố định)", thanh Flash/RAM từ `avr_check` (ở Inspector, modal Thông tin board, và một dòng tóm tắt trong banner). Màu: vàng khi `used/max > 0.75`, đỏ khi `used > max`.
- **Chẩn đoán** (ngăn phải, tab Code, trên `#compiler-log`):
  - `#avr-check-banner`: `error` → dải đỏ "Không nạp được vào <board> thật"; `warn` → vàng; `ok` → xanh nhạt; `unavailable` → xám "Chưa kiểm được với avr-gcc (<reason>)"; `pending` → "Đang kiểm với avr-gcc…";
  - `#avr-check-diagnostics`: danh sách, click nhảy dòng khi `file` là file người dùng;
  - ngăn phải đóng mà có `error`/`warn` mới: chấm báo trên nút mở ngăn.
- **Hạn chế Mô phỏng nhanh** (tooltip / thông tin board AVR): `int` 32 bit trên mô phỏng, chỉ một phần tràn số được avr-gcc cảnh báo; không có timer/ngắt thanh ghi, SoftwareSerial.
- **Hook test:** `boardModelId(nodeId?)` → `arduino_uno|arduino_nano|arduino_mega`; `onboardLeds(nodeId?)` trả đủ 4 phần tử `{name, pin, role, color, on, brightness}`; `window.__vhalStudio.avrCheck(nodeId?)` → bản sao sâu `avr_check` mới nhất kèm `build_id`, `null` khi chưa có hoặc không phải AVR; selector DOM theo mục 5 của `web-ui/REVIEW_M3_CONTRACT.md`.
- **Test:** `web-ui/tests/test_m3_boards.py`.

### 38.8 Đóng khi
- Runtime: `check_boards` / `check_labs` / `check_project` (`t_m3`, `t_m3_avrcheck`, `t_m3_import`) xanh; `check_emu` không đổi.
- Bridge pytest xanh (gồm `test_phase_m3.py`, không skip ca công cụ thật trên máy dev).
- UI `test_m3_boards.py` xanh.
- `coordination/m3_accept_final.py` đạt: chọn Uno trên UI thật, Run `02_button_pwm_adc` (nhấn nút, kéo biến trở → LED PWM), `04_int16` hiện cảnh báo đúng dòng, sketch quá RAM hiện dải đỏ nhưng vẫn chạy, Mega Serial1 qua G2 sang Uno (LED RX của Uno nháy).
- Hồi quy toàn bộ không lỗi mới.

## 39. Giai đoạn M4 — Raspberry Pi Pico (RP2040) và Pico 2 (RP2350) (CHỐT 02/12/2026; nền: mục 12, 13, 20, 24, 26, 29, 37, 38; `EXPANSION_PHASES.md` mục 5, 6.5)

> **Trạng thái:** CHỐT sau góp ý `bridge/REVIEW_M4_CONTRACT.md` (Codex) và `web-ui/REVIEW_M4_CONTRACT.md` (Gemini).
>
> **Mốc:** chỉ **Mô phỏng nhanh**. Firmware thật (Renode 1.17 chưa có RP2040/RP2350) là mốc M4b riêng.
>
> **Công cụ:** không tải gì. Shim Pico SDK và Arduino (kiểu arduino-pico) do Claude tự viết theo API công khai. Không có kiểm biên dịch thật kiểu `avr_check` ở M4; nếu cần (pico-sdk + arduino-pico), hỏi chủ dự án ở M4b.
>
> **Thứ tự làm:** runtime Pico SDK → Arduino → Pico 2 (dùng chung shim, khác chip) → bridge/UI theo brief.

### 39.1 Phạm vi và định danh
| id | Board | Chip / framework | Ghi chú |
|---|---|---|---|
| `pico_sdk`, `pico_arduino` | Raspberry Pi Pico (không W) | RP2040, 2 × Cortex-M0+, mặc định 125 MHz (tối đa 133), SRAM 264 KB, flash 2 MB | LED GP25. Không có nút người dùng. |
| `pico2_sdk`, `pico2_arduino` | Raspberry Pi Pico 2 | RP2350A, 2 × Cortex-M33, 150 MHz, SRAM 520 KB, flash 4 MB | Cùng sơ đồ 40 chân với Pico. LED GP25. |

- **Profile:** `family:"rp2"`, `chip:"rp2040"|"rp2350"`, `framework:"pico_sdk"|"arduino"`, `lang` `c` (SDK) / `cpp` (Arduino), `logic_v:3.3`, `specs` (`flash_kb`, `ram_kb`, `clock_mhz` = **tối đa** 133/150, `adc_bits:12`, `unsimulated:[...]`).
- **Engine:** chỉ native. `api.engines()` cho từng id: `{"emulator":null,"available":false,"features":[],"reason":"Pico chỉ hỗ trợ Mô phỏng nhanh trong M4; Firmware thật thuộc M4b"}`. Bridge trả lý do này qua đường chung (không nhánh id riêng), từ chối emulator **trước** khi build. Native không chạy `avr_check`.
- **Board mặc định khi đặt từ thư viện:** `pico_arduino` / `pico2_arduino` (như ESP32 mặc định Arduino). Đổi framework cùng chip trong Inspector / chuột phải: nhãn `"Pico SDK (C — main)"` ↔ `"Arduino (C++ — setup/loop)"`.
- **Không mô phỏng ở M4** (ghi trong `specs.unsimulated`, hiện ở thông tin board): PIO, DMA, USB device thật, flash/XIP, Wi-Fi (Pico W), RTC RP2040, **core1**.
- **Đa nhân (chốt):** M4 **không chạy core1**. `multicore_launch_core1(...)` và Arduino `setup1()`/`loop1()` → runtime trả cảnh báo `rp2_core1_unsupported` (có file/dòng) trong `analysis.issues` và log build; shim nhận lời gọi nhưng không chạy hàm core1; `multicore_fifo_pop_blocking` trả 0 ngay (không treo). Không dùng luồng host.

### 39.2 `boards.json` (Claude)
- **Chân:** `pins` có `GP0`–`GP22`, `GP26`–`GP28` (header) và `GP25` (`onboard:"LED"`, không nằm trên header). `GP23`/`GP24`/`GP29` nội bộ → `LAYOUT_RESERVED`.
- **ADC:** `GP26`–`GP28` = ADC0–2 (12 bit, tham chiếu 3,3 V). ADC4 = cảm biến nhiệt trong chip: shim trả giá trị thô ứng với 27 °C (0,706 V → 876). Không có `adc_read_temp` trong SDK thật; ví dụ đọc bằng `adc_select_input(4)` + `adc_read()`. Input `temp` cho ADC4 để sau.
- **PWM:** mọi GPIO. RP2040: slice `(n >> 1) & 7`, kênh `n & 1`. RP2350: 12 slice, ánh xạ theo bảng chức năng GPIO trong datasheet RP2350 (Claude kiểm khi sinh). Runtime cảnh báo `pwm_shared` (level `warning`) khi hai chân dùng chung một slice: cùng kênh → chung duty; khác kênh → chung tần số/wrap. UI hiện như mọi `warning` (không thêm toast).
- **UART:** `uarts` = `UART0` (TX GP0/12/16, RX GP1/13/17), `UART1` (TX GP4/8, RX GP5/9).
- **I2C:** `i2cs` = `I2C0` (SDA GP0/4/8/12/16/20, SCL GP1/5/9/13/17/21), `I2C1` (SDA GP2/6/10/14/18/26, SCL GP3/7/11/15/19/27). **Không** khai báo `i2c_buses`; `wiring.i2c = {"bus":"I2C0","sda":"GP4","scl":"GP5"}`.
- **Wiring mặc định:** `leds ["GP25","GP15","GP14","GP13"]`, `buttons [{"pin":"GP16","active_low":true}]`, `adc ["GP26","GP27"]`, I2C0 GP4/GP5, buzzer GP18, servo GP19, DHT GP20, TM1637 GP10/GP11, HC-SR04 GP6/GP7, `ws2812 {"pin":"GP22","count":8}`.
- **Chân nguồn trên header** giữ đúng silkscreen: `VBUS`, `VSYS`, `GND`, `3V3_EN`, `3V3`, `ADC_VREF`, `AGND`, `RUN`. Trường mới tùy chọn của profile **`power_rails`** `{"VBUS":"5V","VSYS":"5V","3V3":"3V3","GND":"GND","AGND":"GND"}` cho UI (3D/2D) và H1 biết chân nào là rail nào; `3V3_EN`, `ADC_VREF`, `RUN` chỉ hiển thị, không nối nguồn.
- **`layout`:** `model` `"pico"` / `"pico2"`, `size [21.0, 51.0]`, `thickness 1.0`, `castellated:true` (trường mới tùy chọn). `J_LEFT` / `J_RIGHT` (20 × 1, bước 2,54, cách nhau 17,78 mm, `origin [1.61,1.37]` / `[19.39,1.37]`) theo thứ tự chân thật (Gemini 2.2).
- **`layout.parts[]`:** USB `variant:"micro"`, `side:"top"` (**cả Pico và Pico 2 đều micro-USB**); LED GP25 `role:"gpio"`; BOOTSEL `kind:"button"` **không `pin`**, `color:"#f8fafc"`; MCU `variant:"qfn"`, `label:"RP2040"|"RP2350"`; SWD `kind:"swd"` (mới: 1 hàng 3 chân chỉ hình, không nối dây).
- **H2 `clock_tree`:** `{"mode":"range","fixed":false,"sysclk":125e6|150e6,"reset_mhz":125|150,"min":{"sysclk":12e6},"max":{"sysclk":133e6|150e6}}`. `pinout.json → clock = {"sysclk_mhz": N}`. Vượt max → `errors[]` mã `clock_over` (không chặn chạy). `set_sys_clock_khz()` trong code được đo khi chạy và so với cấu hình như H2.
- **H2 codegen:** thêm style `pico_sdk` cho `pin_defines`/codegen (`#define LED_PIN 25`, `gpio_init`/`gpio_set_dir`, `uart_init`+`gpio_set_function`, `i2c_init`). Board Arduino dùng style `arduino` với số chân = GP n.

### 39.3 Runtime — Mô phỏng nhanh (Claude)
- **Pico SDK shim (`boards/rp2/`):** `pico/stdlib.h` (`stdio_init_all`, `sleep_ms/us`, `time_us_32/64`, `to_ms_since_boot`, `get_absolute_time`, `tight_loop_contents`), `hardware/gpio.h` (init, set_dir, put/get, pull_up/down, `gpio_set_irq_enabled_with_callback`, `gpio_set_function`), `hardware/pwm.h`, `hardware/adc.h`, `hardware/uart.h`, `hardware/i2c.h` (blocking read/write, `_timeout_us`, trả `PICO_ERROR_GENERIC` khi NACK), `hardware/spi.h` (tối thiểu: init/write/read trả số byte, không thiết bị), `pico/time.h` (`add_repeating_timer_ms/us`, `cancel_repeating_timer`, `add_alarm_in_ms`, `cancel_alarm`), `hardware/clocks.h` (`set_sys_clock_khz` trả bool, `clock_get_hz`), `pico/multicore.h` (39.1). API PIO/DMA không có header → lỗi biên dịch rõ "chưa hỗ trợ ở M4".
- **Console (chốt):**
  - **SDK:** `printf`/`puts`/`getchar_timeout_us` = console. Mặc định UART0 GP0/GP1 (như `stdio_uart`). Nếu `CMakeLists.txt` có `pico_enable_stdio_usb(<t> 1)` và `pico_enable_stdio_uart(<t> 0)` → console = USB. Console phát `uart_tx` có cấu trúc (không `raw`) để chấm được.
  - **Arduino:** `Serial` = USB console (luôn hiện trên Serial Monitor). `Serial1` = UART0 (GP0/GP1), `Serial2` = UART1 (**GP8/GP9**, như arduino-pico, tránh trùng Wire GP4/GP5). `Wire` = I2C0 GP4/GP5, `Wire1` = I2C1 GP26/GP27.
  - USB console: `uart_tx`/`uart_rx` mang `port:"USB"`, **không** chiếm chân, **không** phát `uart_cfg`/`link_tx`, **không** phát `uart_activity` (Pico không có đèn TX/RX). UART vật lý (`Serial1/2`, `uart_*` của SDK) đi đường link mục 24 và không lẫn vào console.
  - `wiring.serial`: SDK chọn `UART0`|`UART1`|`USB`; Arduino chỉ `USB` ở M4 (giá trị khác → cảnh báo, giữ USB). Không thêm trường port bắt buộc vào WS.
- **Arduino (kiểu arduino-pico):** dùng lại lõi Arduino native (M3) với `VHAL_RP2`: chân số = GP n, `LED_BUILTIN 25`, `A0..A2 = 26..28`, `analogReadResolution` (mặc định 10 bit), `analogWriteResolution`/`analogWriteFreq`, `analogWrite` 8 bit, `tone`, `attachInterrupt(digitalPinToInterrupt(n))`.
- **Import (chốt):** runtime đọc văn bản, **không chạy CMake**.
  - Thứ tự: `vhal.json` → metadata board cụ thể (`set(PICO_BOARD pico2)` kể cả có nháy/`CACHE`, `PICO_PLATFORM rp2350*`, PlatformIO `board = rpipico|rpipico2`, FQBN `rp2040:rp2040:rpipico|rpipico2`) → dấu hiệu họ (`pico_sdk_init()`, `pico_add_extra_outputs`, `#include "pico/..."`, `ARDUINO_ARCH_RP2040`) → `board_hint` cùng họ → đoán `pico_sdk`/`pico_arduino` + `board_guess`.
  - Bỏ comment CMake (`#`) trước khi tìm. `.ino` trơn với hint RP2 Arduino → giữ hint. `.ino` với hint RP2 SDK → dùng bản Arduino cùng chip + ghi chú. Mâu thuẫn với `vhal.json` → `board_conflict`.
  - Nguồn biên dịch theo luật mục 13 (không đọc `add_executable`/`target_sources`); nhiều `main()` → lỗi rõ. `target_compile_definitions`/`target_include_directories` bỏ qua với ghi chú `info`; không đọc đường dẫn ngoài dự án. `.cmake` không vào dự án.
- **Ví dụ:** 3 mỗi id: `01_blink` (GP25 + in `tick`), `02_button_pwm_adc` (nút GP16 kích thấp, biến trở GP26 → PWM GP15), `03_i2c_lm75`.
- **Lab:** lab01–03 cho 4 id.
- **Tests:** `check_project.py` thêm `t_m4`, `t_m4_import`, `t_m4_native`; `check_boards`, `check_labs` theo id mới.

### 39.4 Bridge (Codex)
- Không danh sách board cứng; không nhánh `family == "rp2"`. Engine từ chối qua `reason` runtime trước build/spawn.
- `projects.config_codegen` và endpoint cấu hình nhận thêm style `pico_sdk`.
- Console USB: `uart_activity` chỉ phát cho TX/RX có `port` vắng hoặc `UART0`; sự kiện `port:"USB"` không tạo activity. `uart_rx` từ Serial Monitor không có port → runtime tự chuyển tới console của profile.
- `bridge/tests/test_phase_m4.py` theo bảng mục 7 của `bridge/REVIEW_M4_CONTRACT.md` (manifest không whitelist; engine; import CMake/`.ino` và mâu thuẫn; ví dụ 12/12 chạy native; lab01–03 × 4; console SDK/Arduino; cache phân biệt chip/framework; H1/H2 codegen `pico_sdk`; core1 cảnh báo). Tách test giao thức (fake) khỏi test native thật.

### 39.5 UI (Gemini)
- Nhóm `"Raspberry Pi Pico"` (`data-board-family="rp2"`) trong `#board-select`; thư viện linh kiện 2 mục `data-board-item="rp2040"|"rp2350"`; `visualparts` `rpi_pico` → `pico_arduino` (ẩn mục trang trí trùng).
- Tổng quát hóa đổi framework cùng chip (thay khóa cứng `family === "esp32"`): theo `(family, chip)` có ≥ 2 profile khác `framework`; giữ id/alias M2 cũ, thêm `[data-board-lang-select]`.
- Starter code SDK (`#include "pico/stdlib.h"`, `stdio_init_all()`); `parseArduinoPinToken` nhận `GPn`; code mẫu linh kiện trên board SDK: không chèn snippet STM32 (hiện ghi chú tham khảo).
- 3D: `castellated`, `kind:"swd"`, MCU `variant:"qfn"`, BOOTSEL chỉ hình, nhãn silkscreen không đè SWD. Rail nguồn đọc `profile.power_rails` (không hardcode `VBUS`/`VSYS`).
- H2: sửa `isFixedClock` (chỉ cố định khi `fixed === true`); form **dải** khi `clock_tree.mode === "range"` (`#cfg-clock-sysclk-mhz`, `#btn-cfg-clock-apply-mhz`, preset 48/125/133 hoặc 48/125/150, lỗi `clock_over`); mặc định clock lấy từ `clock_tree`, không gán 16 MHz; nhóm "Onboard" cho `GP25`; nhận tín hiệu `PWMn_A/B`.
- Thông tin board: `specs` + `specs.unsimulated` + lý do M4b; Ctrl+K: `pico`, `pico2`, `rp2040`, `rp2350`, `raspberry`; node id `pico_1` / `pico2_1`.
- Hook: `boardModelId()` (`pico`/`pico2`), `onboardLeds()` (1 phần tử GP25). Selector nghiệm thu theo mục 6 của `web-ui/REVIEW_M4_CONTRACT.md`.
- `web-ui/tests/test_m4_boards.py`.

### 39.6 Đóng khi
- Runtime `check_boards` / `check_labs` / `check_project` (`t_m4*`) xanh; bridge pytest xanh; UI `test_m4_boards.py` xanh; `coordination/m4_accept_final.py` đạt; hồi quy toàn bộ không lỗi mới.

### 39.7 Ghi chú khi làm runtime (02/12/2026; làm rõ, không phá tương thích)
- **I2C:** `wiring.i2c` của RP2 dùng `{"sda","scl", <thiết bị>}` như ESP32 (không có trường `bus`); runtime suy bus từ cặp chân và báo lỗi nếu SDA/SCL khác bus. Kết quả `check_wiring` → `wiring.i2c.bus` = `"I2C0"|"I2C1"`.
- **PWM:** GP0–GP29 dùng cùng công thức slice `(n>>1)&7` trên cả RP2040 và RP2350A (slice 8–11 của RP2350 chỉ có ở GP32–47, không có trên Pico 2). Tín hiệu H2: `PWMn_A|B`.
- **Console:** `uart_tx`/`uart_rx` không có trường `port` (như mọi board). USB console không phát `uart_cfg`/`link_*`; Pico không có đèn TX/RX nên `uart_activity` (nếu bridge phát) không ảnh hưởng UI. Pico SDK đổi console bằng `wiring.serial` (`UART0`|`UART1`|`USB`) hoặc `pico_enable_stdio_usb(t 1)` + không bật stdio UART → env `VHAL_RP2_CONSOLE`.
- **core1:** cảnh báo nằm trong `plan.warnings` (log build) dạng `<file>:<dòng>: … [rp2_core1_unsupported]`; firmware cũng in cảnh báo một lần khi gọi `multicore_launch_core1`.
- **H2:** `clock_tree` RP2 = `{"mode":"range","fixed":false,"sysclk","reset_mhz","min":{"sysclk"},"max":{"sysclk"},"errors"}` (Hz); `pinout.json → clock = {"sysclk_mhz"}`; Arduino trên Pico mặc định 133 MHz (Pico) / 150 MHz (Pico 2), Pico SDK 125 / 150 MHz. Codegen style `pico_sdk` chèn `vhal_board_init()` đầu `main()`.
- **Đọc ADC 10 bit (Arduino):** `analogRead` = giá trị 12 bit `>> 2` như arduino-pico (4000 → 1000; AVR ra 999 vì quy đổi qua mV). Kịch bản lab03 nhận cả hai.
- **Không có trong M4:** `i2c_set_slave_mode` (cảnh báo), thiết bị SPI ảo (ghi bỏ qua, đọc 0), ngắt PWM/UART RX (cảnh báo).

## 40. Giai đoạn M5 — STM32 G0 và G4: NUCLEO-G071RB, NUCLEO-G431RB, NUCLEO-G474RE (CHỐT 02/12/2026; nền: mục 8, 12, 13.5, 15, 25, 26, 29, 36; `EXPANSION_PHASES.md` mục 5)

> **Trạng thái:** CHỐT sau góp ý `bridge/REVIEW_M5_CONTRACT.md` (Codex) và `web-ui/REVIEW_M5_CONTRACT.md` (Gemini); quyết định ở 40.8 thắng chỗ mâu thuẫn trong 40.1–40.7.
>
> **Công cụ:** chủ dự án đã đồng ý (02/12/2026) tải `cmsis-device-g0`, `cmsis-device-g4`, `stm32g0xx-hal-driver`, `stm32g4xx-hal-driver` (repo ST, `--depth 1`) vào `C:\vhal-tools\stm32` (đã tải, ~49 MB). Không tải gì thêm.
>
> **Thứ tự làm (runtime):** G071 native → G071 Renode → G431/G474 native (cùng shim G4) → Renode G4 (tự ghép `.repl`) → FDCAN native.

### 40.1 Phạm vi và định danh
| id | Board | Chip | Clock tối đa / lúc reset | Bộ nhớ | Ghi chú |
|---|---|---|---|---|---|
| `nucleo_g071rb` | NUCLEO-G071RB (MB1360) | STM32G071RBT6, Cortex-M0+ (không FPU) | 64 MHz / HSI16 16 MHz | Flash 128 KB, SRAM 36 KB | LD4 = PA5, B1 = PC13. USART2 PA2/PA3 = ST-LINK VCP. Không CAN. Có LPUART1, UCPD (không mô phỏng), DAC. |
| `nucleo_g431rb` | NUCLEO-G431RB (MB1367) | STM32G431RBT6, Cortex-M4F | 170 MHz / HSI16 16 MHz | Flash 128 KB, SRAM 32 KB (SRAM1 16 + SRAM2 6 + CCM 10) | LD2 = PA5, B1 = PC13. **LPUART1** PA2/PA3 = VCP. FDCAN1. |
| `nucleo_g474re` | NUCLEO-G474RE (MB1367) | STM32G474RET6, Cortex-M4F | 170 MHz / HSI16 16 MHz | Flash 512 KB, SRAM 128 KB (SRAM1 80 + SRAM2 16 + CCM 32) | Như G431 + FDCAN1–3, HRTIM (không mô phỏng), ADC1–5. |

- **Profile:** `family:"stm32g0"|"stm32g4"`, `lang:"c"`, `logic_v:3.3`, `specs` (`flash_kb`, `ram_kb`, `clock_mhz` = tối đa, `adc_bits:12`, `unsimulated:[...]`). `defines`: `VHAL_BOARD_NUCLEO_G071RB` + `STM32G071xx`; `VHAL_BOARD_NUCLEO_G431RB` + `STM32G431xx`; `VHAL_BOARD_NUCLEO_G474RE` + `STM32G474xx`; cùng `USE_HAL_DRIVER`.
- **Cực tính nút B1:** MB1360 (G0) kích **thấp**; MB1367 (G4) — Claude kiểm lại theo user manual khi sinh `boards.json`, ghi đúng `active_low` vào `wiring.buttons`/`buttons[].default_active_low`. Bridge/UI đọc từ profile, không đoán theo id.
- **Engine:** cả ba có Mô phỏng nhanh (shim HAL) và Renode (firmware thật, HAL ST thật). `features` Renode như STM32 khác (có `ds18b20`, không `ws2812`, không `can`). G0 Renode: EXTI của platform `stm32g0.repl` không khớp thanh ghi G0 — Claude tự làm EXTI cho G0; nếu chưa được thì bỏ `exti`/`btn` khỏi `features` của G071 và ghi lý do (bridge/UI đọc như mọi feature thiếu).
- **Không mô phỏng ở M5** (`specs.unsimulated`): UCPD/USB-C PD (G0), HRTIM, CORDIC/FMAC, OPAMP/COMP, DAC (G0/G4), CAN-FD dữ liệu > 8 byte và bit rate switching, RNG, USB device.

### 40.2 `boards.json` (Claude)
- Đủ các khối như `nucleo_l476rg`: `pins`, `i2c_buses`, `uarts`, `i2cs`, `cans` (G4: `FDCAN1` PA11/PA12, PB8/PB9; G474 thêm `FDCAN2` PB12/PB13, `FDCAN3` PA15/PB4 nếu đúng datasheet), `power`, `layout` (`model:"nucleo64"`), `wiring`, `leds`, `buttons`, `adc`, `uart`, `i2c`, `seg7`, `buzzer`, `temp`, `examples_dir`.
- **Tên khối CAN:** trên G4 là `FDCAN1..3` (không phải `CAN1`). Mục 25 (G3, CAN giữa board) dùng tên trong `cans` như cũ; bridge/UI không giả định tiền tố `CAN`.
- **Serial mặc định:** G071 `wiring.serial = "USART2"`; G4 `wiring.serial = "LPUART1"`. `uarts` liệt kê `LPUART1` như UART thường.
- **Wiring mặc định:** theo chân header Arduino của từng board (D13 = PA5 = LED, A0/A1 = PA0/PA1, I2C1 PB8/PB9 = D15/D14, ...), cùng bố cục như `nucleo_l476rg`. Claude chốt theo UM2324 (G0) / UM2505 (G4) khi sinh, tránh chân VCP và chân `onboard`.
- **H2 `clock_tree`:** cùng schema STM32 như L476 (mục 29), `chip:"g0"|"g4"`, nguồn `hsi`(16)/`hse`(G071: 8 qua ST-LINK MCO, mặc định tắt; G4: thạch anh 24)/`pll`; trường `clock.p` mang **PLLR** (như L4).
  - G0: reset HSI16 / HSIDIV 1 = 16 MHz; mẫu tối đa HSI16 /M1 ×N8 /R2 = 64 MHz; FLASH latency 2.
  - G4: reset 16 MHz; mẫu tối đa HSI16 /M4 ×N85 /R2 = 170 MHz; > 150 MHz cần **boost** (`HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST)`), latency 4. Thiếu boost khi > 150 MHz → `errors[]` mã `clock_boost` (không chặn chạy).
  - Vượt max → `clock_over` như cũ.

### 40.3 Runtime — Mô phỏng nhanh (Claude)
- Shim HAL dùng chung `boards/stm32f4` (như L4/F1): thêm `VHAL_STM32G0`, `VHAL_STM32G4` cho các API khác F4: RCC/PWR (HSIDIV, PLLR, boost), I2C `Init.Timing`, UART `ClockPrescaler`/FIFO/`AdvancedInit`, LPUART1, ADC kiểu G (`SamplingTimeCommon1` ở G0, `ADC_SINGLE_ENDED`/`HAL_ADCEx_Calibration_Start(h, ADC_SINGLE_ENDED)` ở G4), EXTI G0 (`HAL_GPIO_EXTI_Rising_Callback`/`Falling_Callback` thay `HAL_GPIO_EXTI_Callback`), TIM cùng API.
- Header mỏng `boards/stm32g0/include/` và `boards/stm32g4/include/` (`stm32g0xx_hal.h`, `stm32g0xx.h`, `main.h`, ...) như `boards/stm32l4`. Ngoại vi không có trên chip → lỗi biên dịch như HAL thật (G071 dùng CAN/FDCAN, G431 dùng FDCAN2 → lỗi).
- **FDCAN (G4, native):** `HAL_FDCAN_Init/Start/ConfigFilter/AddMessageToTxFifoQ/GetRxMessage/ActivateNotification` + callback `HAL_FDCAN_RxFifo0Callback` → bus CAN của VHAL (mục 25), chỉ khung classic (DLC ≤ 8). Khung FD (> 8 byte, BRS) → cảnh báo `fdcan_fd_unsupported`, gửi bỏ qua.
- **Ví dụ** (`examples/<id>/`):
  - G071: `01_blink`, `02_button_exti` (B1 + callback G0), `03_adc_pwm` (biến trở PA0 → TIM2 CH1 PWM trên PA5 = LED, in `ADC=… DUTY=…`), `04_uart_i2c_lm75`, `05_clock_64mhz` (in `SYSCLK=64000000`).
  - G431/G474: `01_blink`, `02_button_exti`, `03_adc_pwm`, `04_uart_i2c_lm75` (LPUART1), `05_clock_170mhz` (boost, in `SYSCLK=170000000`); G474 thêm `06_fdcan_loopback` (native: chế độ `FDCAN_MODE_INTERNAL_LOOPBACK`, in `RX id=0x123 len=8`).
- **Lab:** lab01–lab03 cho 3 id, `starter/g0.c`, `starter/g4.c`, `solutions/g0.c`, `solutions/g4.c` (G431 và G474 dùng chung file G4). Lab khác không khai báo → UI ẩn, bộ chấm từ chối.
- **Import:** `.ioc` CubeMX (`Mcu.Name=STM32G071R(6-8-B)Tx`, `STM32G431RBTx`, `STM32G474RETx`) và `#include "stm32g0xx_hal.h"`/`"stm32g4xx_hal.h"` → board tương ứng (G4 chỉ có header họ → đoán `nucleo_g431rb` + `board_guess`, `.ioc` phân biệt G474). Mâu thuẫn `vhal.json` → `board_conflict`.

### 40.4 Runtime — Renode (Claude)
- `build_stm32.BOARDS`: G071 `cpu` Cortex-M0+ (`-mcpu=cortex-m0plus -mfloat-abi=soft`), startup `startup_stm32g071xx.s`; G431/G474 Cortex-M4F, `startup_stm32g431xx.s`/`startup_stm32g474xx.s`; linker riêng theo bộ nhớ. `targets/stm32g0`, `targets/stm32g4` (`stm32g0xx_hal_conf.h`, ...).
- `emu/renode/nucleo_g071rb.repl` dựa trên `platforms/cpus/stm32g0.repl` có sẵn; `nucleo_g431rb.repl`, `nucleo_g474re.repl` tự ghép (GPIO AHB2 0x48000000, USART/LPUART + I2C kiểu F7/L4, RCC tự viết như L476, PWR/FLASH bằng `ArrayMemory`). `renode_runner.FAMILY` thêm `"g0"`, `"g4"`; `vhal_renode.py` `_clock_sync` đọc RCC G0/G4.
- FDCAN không có trên Renode ở M5 (không có `can` trong `features`, như các STM32 khác).

### 40.5 Bridge (Codex)
- Không danh sách board cứng; không nhánh theo `family`. Board mới đi qua manifest + `api.engines()` như M1.
- Tên khối CAN đọc từ `cans` (`FDCAN1` …) — kiểm lại mọi chỗ ghép/kiểm tra dây CAN (mục 25) không giả định `CAN\d`.
- `bridge/tests/test_phase_m5.py`: manifest/`/api/boards` 3 id mới; engines (native + renode, `virtual_clock`); `/api/examples` (5/5/6); `/api/labs` lab01–03 × 3 và lab04 bị từ chối; grade lab01–03 native (Renode khi có); cực tính B1 theo profile; serial mặc định `LPUART1` trên G4 (Serial Monitor nhận/gửi); H2 `clock_boost`/`clock_over`; hai board G474 nối CAN qua transceiver (mục 25) native, có `FDCAN1`; G071 dùng FDCAN → lỗi biên dịch.

### 40.6 UI (Gemini)
- `<optgroup>` thêm `STM32G0`, `STM32G4` (theo `family`, không hardcode id); Ctrl+K từ khóa `g0`, `g071`, `g4`, `g431`, `g474`, `nucleo`. Thư viện linh kiện: tiêu đề phụ theo họ STM32 (như M1).
- 3D/2D: `layout.model:"nucleo64"` (dùng lại); nhãn chip từ profile.
- H2: dữ liệu clock G0/G4 (ô PLLR đi qua trường `p` như L4); hiện `clock_boost` như các lỗi clock khác; thông tin board: Flash/SRAM/clock tối đa/`specs.unsimulated`.
- CAN (mục 25): nhãn/tên khối lấy từ `cans` (`FDCAN1`), transceiver nối được với `FDCANx_TX/RX`.
- Starter code theo `family` (`#include "stm32g0xx_hal.h"` / `"stm32g4xx_hal.h"`, `SystemClock_Config` hợp lệ cho chip).
- `web-ui/tests/test_m5_boards.py`.

### 40.7 Đóng khi
- Runtime: `check_boards` (ví dụ 3 board, lỗi biên dịch ngoại vi thiếu), `check_emu` (Renode G071 + G431 + G474), `check_labs` (lab01–03 × 3), `check_project` (`t_m5*`: chân, H2 `clock_boost`, import `.ioc`, FDCAN native) xanh.
- Bridge pytest xanh; UI `test_m5_boards.py` xanh; `coordination/m5_accept_final.py` đạt; hồi quy toàn bộ không lỗi mới.

### 40.8 Chốt sau góp ý (02/12/2026; `bridge/REVIEW_M5_CONTRACT.md`, `web-ui/REVIEW_M5_CONTRACT.md`)

**Phần cứng (Claude chốt khi sinh `boards.json`):**
- B1: G071 (MB1360) kích **thấp**; G431/G474 (MB1367, B1 có điện trở kéo xuống, nhấn nối VDD) kích **cao**. Cực tính ghi đồng bộ ở `wiring.buttons[0].active_low`, `buttons[0].default_active_low` và `layout.parts[B1].active_low`.
- HSE: G071 không gắn thạch anh (HSE = MCO 8 MHz của ST-LINK, mặc định tắt); G431/G474 có thạch anh **24 MHz** (X3). `HSE_VALUE` firmware thật G4 = 24 MHz.
- `layout.model:"nucleo64"`, `size [70.0, 82.5]`, `MCU.label` `"STM32G071RB"|"STM32G431RB"|"STM32G474RE"`. Mọi `layout.parts[]` có `kind` (`chip` ST-LINK, `usb`, `mcu`, `led`, `button`). LED người dùng: G071 tên **`LD4`**, G4 tên `LD2`, cả hai `kind:"led"`, `pin:"PA5"`, `role:"gpio"`, `color:"#22c55e"`.
- `cans`: G071 `{}`; G431 `{"FDCAN1":{"tx":["PA12","PB9"],"rx":["PA11","PB8"]}}`; G474 thêm `FDCAN2` (TX PB13 / RX PB12), `FDCAN3` (TX PA15, PB4 / RX PA8, PB3). Schema như `CAN1` của F446/L476.
- `uart`: G071 `"USART2 · ST-LINK VCP (PA2/PA3)"`; G4 `"LPUART1 · ST-LINK VCP (PA2/PA3)"`. `uarts` có khóa `LPUART1` cùng cấu trúc `{tx, rx}`.
- `specs.unsimulated` là mảng chuỗi ngắn.

**Serial Monitor:** thứ tự ưu tiên giữ như Blue Pill (mục 20.4): `vhal.json.wiring.serial` người dùng đặt → mặc định của profile (`wiring.serial` trong `boards.json`: G071 `USART2`, G4 `LPUART1`) → quy tắc "code dùng đúng một UART" (mục 15.3) chỉ áp cho board không có mặc định profile. Shim: `LPUART1` dùng ô UART 6 (`VHAL_WIRING ser=6`, giống L476), không nhầm với USART6. Renode G4: Serial nối `sysbus.lpuart1`. WS `uart_rx` giữ `{type,text}`, không thêm `port`.

**Engine / feature:** G071 Renode có EXTI riêng (`Sensors.VhalG0EXTI`), nên `features` của ba board giống các STM32 khác (`btn`, `exti`, … , `ds18b20`; không `ws2812`, không `can`). Ma trận chấm: lab01–03 × 3 board × {native, Renode}. Lab khác không khai báo → từ chối trước compile.

**FDCAN (native, G4):**
- Tên port `FDCAN1..3` xuyên suốt env `VHAL_LINK_CAN`, `can_cfg/can_tx/can_rx`, log. Không đổi thành `CAN1`.
- Số transceiver giữ **tối đa 2** (`LIMITS["can"]`, mục 25.2); slot `can.i` gắn với bất kỳ controller hợp lệ theo cặp chân TX/RX cùng controller.
- Bitrate danh định = clock nhân FDCAN / (ClockDivider × NominalPrescaler × (1 + NominalTimeSeg1 + NominalTimeSeg2)). Clock nhân lấy theo `RCC_PeriphCLKInitTypeDef.FdcanClockSelection` / `__HAL_RCC_FDCAN_CONFIG` (PCLK1 | HSE 24 MHz | PLLQ); không cấu hình thì dùng PCLK1 (như CubeMX). `can_cfg` phát khi `HAL_FDCAN_Start`.
- Mode: `NORMAL` → `normal`; `BUS_MONITORING` → `silent`; `INTERNAL_LOOPBACK` → tự nhận, không lên bus; `EXTERNAL_LOOPBACK` → tự nhận và vẫn gửi lên bus.
- Khung: `FDCAN_DLC_BYTES_0..8` → `dlc 0..8`; chuẩn/mở rộng, data/remote. **Mọi** khung `FDFormat = FDCAN_FD_CAN` hoặc `BitRateSwitch = FDCAN_BRS_ON` (kể cả DLC ≤ 8) và DLC > 8: không gửi, cảnh báo `[fdcan_fd_unsupported]` qua kênh cảnh báo runtime (`[vhal] WARN` trên stderr → log Run), không cắt dữ liệu.
- Bộ lọc chuẩn/mở rộng + `HAL_FDCAN_ConfigGlobalFilter` chạy ở runtime; bridge chỉ phân phối khung theo mục 25. M5 **không** mô phỏng TEC/bus-off/`no_ack` cho FDCAN (bxCAN giữ nguyên); không có dây thì cảnh báo một lần.
- Firmware thật với dây CAN liên node vẫn HTTP 409 (mục 25).

**H2 clock G0/G4:**
- Schema giữ mục 29: `clock = {source, pll_src, m, n, p, ahb, apb1, apb2}`; ở L4/G0/G4 trường `p` mang **PLLR**. Thêm trường tùy chọn **`clock.boost`** (bool, mặc định `false`, chỉ G4). Dạng rút gọn `{"sysclk_mhz": N}` trên G4: runtime tự giải PLL và đặt `boost = N > 150`.
- `clock_tree` trả `chip:"g0"|"g4"`, `reset_mhz:16`; G0 `pclk2 = null`, `timclk2 = null` (một bus APB; UI ẩn ô APB2). HSIDIV cố định 1 trên form H2 (code có `HSIDiv` thì phân tích tĩnh đọc).
- `clock_boost`: phần tử `errors[]` mức `error`, `from:"config"` (cấu hình > 150 MHz, `boost:false`) hoặc `from:"code"` (code đặt > 150 MHz mà không gọi `HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST)`). Đúng 150 MHz không lỗi. Vượt max báo `clock_over` riêng, có thể kèm `clock_boost`. Không chặn Run (lỗi H2 không thành HTTP 400 cho Run). Native còn cảnh báo khi chạy `[clock_boost]` nếu thiếu boost.
- Codegen HAL G4 > 150 MHz tự sinh lời gọi boost và FLASH latency 4 (không từ chối); G0 sinh `HSIDiv`, PLLR, latency 2 ở 64 MHz.
- Timer APB2 của G4: TIM1, TIM8, TIM15, TIM16, TIM17, TIM20; G0 mọi timer dùng TIMCLK chung.

**UI:** nhóm `STM32G0`, `STM32G4` thêm **sau** `STM32F1` (không đổi vị trí nhóm cũ). Starter code G0/G4: `SystemClock_Config()` dùng **HSI16 16 MHz** (không PLL, không boost), `#include "stm32g0xx_hal.h"` / `"stm32g4xx_hal.h"`. Regex tín hiệu nhận `LPUART\d+` và `(FD)?CAN\d+`. `can_xcvr` lọc chân `link:true`; nhãn chân TXD/RXD lấy từ `prof.cans`.

## 41. Giai đoạn M6 — STM32 H7 và H5: NUCLEO-H743ZI2, NUCLEO-H563ZI (CHỐT 03/12/2026; nền: mục 8, 12, 13.5, 15, 25, 26, 29, 36, 40; `EXPANSION_PHASES.md` mục 5)

> **Trạng thái:** CHỐT sau góp ý `bridge/REVIEW_M6_CONTRACT.md` (Codex) và `web-ui/REVIEW_M6_CONTRACT.md` (Gemini); quyết định ở **41.9** thắng chỗ mâu thuẫn trong 41.1–41.8.
>
> **Phạm vi so với `EXPANSION_PHASES.md` ("H743/H750 → H563"):** H750 không có board Nucleo (chỉ STM32H750B-DK, kèm màn hình LCD), nên dự thảo **hoãn H750**. Lõi H750 giống H743, chỉ khác bộ nhớ. Việc bỏ/hoãn H750 là đổi phạm vi phase → **chờ chủ dự án quyết** (AGENTS 7); trong lúc chờ làm H743 + H563.
>
> **Công cụ:** Mô phỏng nhanh (shim) **không cần tải gì**. Renode H743 cần HAL ST thật: `cmsis-device-h7`, `stm32h7xx-hal-driver` (repo ST, `--depth 1`, vào `C:\vhal-tools\stm32`) → **chờ chủ dự án đồng ý tải**. Renode 1.17 **không có** platform H5 → H563 chỉ Mô phỏng nhanh ở M6 (như Pico ở M4); không cần tải CubeH5.
>
> **Thứ tự làm (runtime):** H743 native → H563 native → FDCAN H7/H5 native → Renode H743 (sau khi được tải).

### 41.1 Phạm vi và định danh
| id | Board | Chip | Clock tối đa / lúc reset | Bộ nhớ | Ghi chú |
|---|---|---|---|---|---|
| `nucleo_h743zi2` | NUCLEO-H743ZI2 (MB1364, Nucleo-144) | STM32H743ZIT6 (rev V), Cortex-M7 + FPU kép, L1 cache 16+16 KB | 480 MHz (VOS0) / HSI 64 MHz | Flash 2 MB, RAM 1 MB (DTCM 128 + AXI 512 + SRAM1–3 288 + SRAM4 64 + ITCM 64) | LD1 xanh lá PB0, LD2 vàng PE1, LD3 đỏ PB14; B1 PC13; USART3 PD8/PD9 = ST-LINK VCP; HSE = MCO 8 MHz của ST-LINK. ADC 16 bit. FDCAN1–2. |
| `nucleo_h563zi` | NUCLEO-H563ZI (MB1404, Nucleo-144) | STM32H563ZIT6, Cortex-M33 (TrustZone tắt), ICACHE | 250 MHz (VOS0) / HSI 64 /2 = 32 MHz | Flash 2 MB, SRAM 640 KB | LD1 PB0, LD2 PF4, LD3 PG4; B1 PC13; USART3 PD8/PD9 = VCP; HSE 8 MHz. ADC 12 bit. FDCAN1–2. |

- **Profile:** `family:"stm32h7"|"stm32h5"`, `lang:"c"`, `logic_v:3.3`, `specs` (`flash_kb`, `ram_kb`, `clock_mhz`, `adc_bits:16|12`, `unsimulated`). `defines`: `VHAL_BOARD_NUCLEO_H743ZI2` + `STM32H743xx`; `VHAL_BOARD_NUCLEO_H563ZI` + `STM32H563xx`; cùng `USE_HAL_DRIVER`.
- **B1:** Nucleo-144 B1 có điện trở kéo xuống, nhấn nối VDD → kích **cao** cả hai board (Claude kiểm lại theo UM2407/UM3115 khi sinh; ghi đồng bộ 3 chỗ như 40.8).
- **Engine:** H743: Mô phỏng nhanh + Renode (khi có HAL thật). H563: chỉ Mô phỏng nhanh; `engines()` không liệt kê Renode → UI/bridge xử lý như Pico (mục 39).
- **Không mô phỏng ở M6** (`specs.unsimulated`): Ethernet, USB OTG, SDMMC, FMC/QSPI/OCTOSPI, LTDC/DMA2D/JPEG, DCMI, HRTIM, DFSDM, SAI, TrustZone/OTFDEC (H5), CORDIC/FMAC, DAC, RNG/HASH/CRYP, mọi khung CAN-FD (`FDFormat = FDCAN_FD_CAN` kể cả DLC ≤ 8, BRS) — chỉ khung classic như 40.8. **Cache/MPU: chỉ API** (gọi được, không mô phỏng thời gian/độ trễ, không cảnh báo).

### 41.2 `boards.json` (Claude)
- Mô hình bố cục mới **`layout.model:"nucleo144"`** (kích thước ~70 × 133,3 mm; đầu nối Zio CN7–CN10 + morpho CN11/CN12; ST-LINK tách được ở trên). Cả hai board dùng chung mô hình; nhãn chip, LED theo profile. Mọi `layout.parts[]` có `kind`. LED: 3 phần tử `kind:"led"` (`LD1` `#22c55e`, `LD2` `#eab308`, `LD3` `#ef4444`).
- Đủ các khối như `nucleo_g474re`: `pins`, `i2c_buses`, `uarts`, `i2cs`, `cans`, `power`, `layout`, `wiring`, `leds`, `buttons`, `adc`, `uart`, `i2c`, `seg7`, `buzzer`, `temp`, `examples_dir`.
- **Chân header Arduino (Zio):** D13 = PA5, D14/D15 = PB9/PB8 (I2C1), A0 = PA3 (H743) — Claude chốt toàn bộ bảng theo UM khi sinh, tránh chân VCP/Ethernet RMII/USB và chân `onboard`.
- **Serial mặc định:** `wiring.serial = "USART3"` cả hai board; `uart` = `"USART3 · ST-LINK VCP (PD8/PD9)"`. Shim: USART3 dùng ô UART 3 (`ser=3`) — runtime ghi `ser=3` vì khác mặc định USART2 của shim.
- **`cans`:** H743 `FDCAN1` (TX PD1 / RX PD0; thêm PB9/PB8, PA12/PA11 nếu đúng datasheet), `FDCAN2` (TX PB13 / RX PB12, PB6/PB5); H563 tương tự theo datasheet. Schema như G4.
- **ADC:** H743 `specs.adc_bits:16` (giá trị đọc tối đa 65535 ở `ADC_RESOLUTION_16B`); H563 `specs.adc_bits:12`. `adc` vẫn là mảng kênh như mọi board (xem 41.9).

### 41.3 H2 `clock_tree` H7/H5 (Claude)
Schema mục 29 mở rộng, trường mới **tùy chọn, có mặc định**:
- `clock = {source, pll_src, m, n, p, q?, ahb, apb1, apb2, apb3?, apb4?, vos?}`.
  - `source`: `hsi` | `hse` | `csi` (H7/H5 4 MHz) | `pll`. `pll_src`: `hsi` | `hse` | `csi`.
  - PLL1: `m` = DIVM1, `n` = DIVN1, `p` = DIVP1 (H7: số chẵn hoặc 1), `q` = DIVQ1 (nguồn FDCAN tùy chọn).
  - `ahb` = HPRE (H7: HCLK = SYSCLK/D1CPRE/HPRE, D1CPRE cố định 1 trên form); `apb1`/`apb2` = D2PPRE1/D2PPRE2 (H5: PPRE1/PPRE2); `apb3` = D1PPRE (H5: PPRE3); `apb4` = D3PPRE (chỉ H7). Mặc định 1, form H2 hiện ô theo `clock_tree.buses`.
  - `vos`: 0..3 (H7 mặc định 1 khi > 64 MHz ở dạng rút gọn; H5 tương tự).
- **Giới hạn:** H743 SYSCLK ≤ 480 MHz (VOS0) / ≤ 400 (VOS1), HCLK ≤ 240, mỗi PCLK ≤ 120. H563 SYSCLK ≤ 250 (VOS0) / ≤ 200 (VOS1), HCLK ≤ 250, PCLK ≤ 250.
- **Lỗi mới `clock_vos`** (giống `clock_boost` ở 40.8): SYSCLK vượt ngưỡng của VOS đang chọn → `errors[]` mức `error`, `from:"config"|"code"`; code đặt > ngưỡng mà không gọi `__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0)` → `from:"code"`. Không chặn Run. Vượt max tuyệt đối → `clock_over`.
- `clock_tree` trả `chip:"h7"|"h5"`, `reset_mhz:64|32`, `buses:["apb1","apb2","apb3","apb4"]` (H5 không có `apb4`); các khóa `pclk3`, `pclk4`, `timclk1`, `timclk2` như cũ.
- Dạng rút gọn `{"sysclk_mhz": N}`: runtime tự giải PLL (nguồn HSI), đặt `vos` tối thiểu hợp lệ, chia AHB/APB để không vượt giới hạn.
- Codegen HAL: H7 sinh `HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)`, VOS, `RCC_OscInitStruct.PLL.PLLRGE/PLLVCOSEL`, latency theo bảng; H5 sinh VOS, `PLL1_VCIRANGE`, latency.

### 41.4 Runtime — Mô phỏng nhanh (Claude)
- Shim HAL dùng chung `boards/stm32f4` (như G0/G4): `VHAL_STM32H7`, `VHAL_STM32H5`. API khác: RCC (PLL1 DIVM/N/P/Q/R, PLLRGE, VCOSEL, D1CPRE/HPRE/D1PPRE/D2PPRE1/2/D3PPRE ở H7; `ClockType` mở rộng PCLK3/PCLK4), PWR (`HAL_PWREx_ConfigSupply`, `__HAL_PWR_VOLTAGESCALING_CONFIG`, `__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)`), GPIO (cổng A–K), I2C `Init.Timing`, UART FIFO/`ClockPrescaler`, ADC H7 (`ADC_RESOLUTION_16B`, `HAL_ADCEx_Calibration_Start(h, ADC_CALIB_OFFSET, ADC_SINGLE_ENDED)`, `ConversionDataManagement`), TIM như cũ.
- **Cache/MPU (chỉ API):** `SCB_EnableICache/DCache`, `SCB_Disable*`, `SCB_Clean/InvalidateDCache(_by_Addr)`, `HAL_MPU_Enable/Disable/ConfigRegion` (H7), `HAL_ICACHE_Enable/Disable` (H5): no-op, trả `HAL_OK`.
- Header mỏng `boards/stm32h7/include/`, `boards/stm32h5/include/` (`stm32h7xx_hal.h`, `stm32h7xx.h`, `main.h`, …).
- **FDCAN:** dùng lại `stm32_fdcan.c` (mục 40.8) cho H7/H5: cùng API, cùng quy tắc khung classic, `[fdcan_fd_unsupported]`. Clock nhân FDCAN: H7 `FdcanClockSelection` HSE | PLL1Q | PLL2P (mặc định lúc reset HSE); H5 PCLK1 | PLL1Q | PLL2Q (mặc định lúc reset PCLK1) — xem 41.9. Tối đa 2 transceiver (mục 25.2).
- **Ví dụ** (`examples/<id>/`): `01_blink` (LD1 PB0), `02_button_exti` (B1 → LD2), `03_adc_pwm` (biến trở A0 → PWM LD1; H743 in `ADC=65535 DUTY=999` ở mức tối đa, H563 `ADC=4095`), `04_uart_i2c_lm75` (USART3), `05_clock_max` (H743 480 MHz VOS0 → `SYSCLK=480000000`; H563 250 MHz → `SYSCLK=250000000`), `06_fdcan_loopback` (INTERNAL_LOOPBACK, `RX id=0x123 len=8`), H743 thêm `07_cache_mpu` (bật cache + MPU vùng AXI SRAM, in `CACHE OK`).
- **Lab:** lab01–lab03 cho 2 id: `starter/h7.c`, `starter/h5.c`, `solutions/h7.c`, `solutions/h5.c`.
- **Import:** `.ioc` (`Mcu.Name=STM32H743ZITx`, `STM32H563ZITx`) và `#include "stm32h7xx_hal.h"` / `"stm32h5xx_hal.h"` → board tương ứng (mỗi họ chỉ một board → không `board_guess`); mâu thuẫn `vhal.json` → `board_conflict`.

### 41.5 Runtime — Renode H743 (Claude, sau khi được tải HAL H7)
- `build_stm32.BOARDS`: `-mcpu=cortex-m7 -mfpu=fpv5-d16 -mfloat-abi=hard`, startup `startup_stm32h743xx.s`, linker riêng (Flash 0x08000000 2 MB, RAM chạy ở AXI SRAM 0x24000000 512 KB, stack DTCM).
- `emu/renode/nucleo_h743zi2.repl` dựa trên `platforms/cpus/stm32h743.repl` có sẵn (+ LED/nút như `boards/nucleo_h753zi.repl`). Claude kiểm từng mô hình USART3/I2C/ADC/EXTI/TIM; mô hình thiếu/lệch thì tự viết (như `VhalG0EXTI`) hoặc bỏ feature tương ứng khỏi `features` và ghi lý do.
- `renode_runner.FAMILY` thêm `"h7"`; `vhal_renode.py` `_clock_sync_h7`.

### 41.6 Bridge (Codex)
- Không danh sách board cứng, không nhánh theo `family`. H563 không có Renode → mọi đường chọn engine/chấm đi qua `api.engines()` như Pico.
- `bridge/tests/test_phase_m6.py`: manifest/`/api/boards` 2 id; engines (H743 native + renode khi có, H563 chỉ native); `/api/examples` (7/6); `/api/labs` lab01–03 × 2, lab04 bị từ chối; grade lab01–03 native (Renode H743 khi có); B1 kích cao theo profile; Serial mặc định `USART3`; H2 `clock_vos`/`clock_over` và trường tùy chọn `apb3`/`apb4`/`vos` đi qua nguyên vẹn; hai node H743 + G474 nối CAN qua transceiver (FDCAN1 ↔ FDCAN1) native.

### 41.7 UI (Gemini)
- `<optgroup>` `STM32H7`, `STM32H5` thêm **sau** `STM32G4`; Ctrl+K `h7`, `h743`, `h5`, `h563`, `nucleo144`.
- **Mô hình 3D/2D mới `nucleo144`** (bo dài hơn Nucleo-64, Zio + morpho, 3 LED). Dựng theo `layout.headers` trong profile, không hardcode chân.
- H2 Clock: ô `apb3`/`apb4`/`vos` hiện theo `clock_tree.buses` / `chip`; nguồn `csi`; hiện `clock_vos` như lỗi clock khác. Thông tin board: Flash/RAM/clock/`adc_bits`/`specs.unsimulated`.
- Starter code theo `family` (`#include "stm32h7xx_hal.h"` / `"stm32h5xx_hal.h"`, `SystemClock_Config()` dùng HSI không PLL; H7 có `HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)`).
- Thanh biến trở/ADC hiển thị theo `specs.adc_bits` (0–65535 ở H743), WS vẫn 0–4095 (41.9).
- `web-ui/tests/test_m6_boards.py`.

### 41.8 Đóng khi
- Runtime: `check_boards` (ví dụ 2 board, lỗi biên dịch ngoại vi thiếu), `check_emu` (Renode H743 nếu đã có HAL thật), `check_labs` (lab01–03 × 2), `check_project` (`t_m6*`: chân, H2 `clock_vos`, import `.ioc`, FDCAN native, cache/MPU API) xanh.
- Bridge pytest xanh; UI `test_m6_boards.py` xanh; `coordination/m6_accept_final.py` đạt; hồi quy toàn bộ không lỗi mới.

**Câu hỏi mở cho góp ý:** (1) mô hình `nucleo144` có cần đủ morpho CN11/CN12 ở 2D hay chỉ Zio; (2) H563 không Renode — UI hiển thị giống Pico là đủ?; (3) `clock.vos` để người dùng chọn hay chỉ báo lỗi và để codegen tự chọn.

### 41.9 Chốt sau góp ý (03/12/2026; `bridge/REVIEW_M6_CONTRACT.md`, `web-ui/REVIEW_M6_CONTRACT.md`)

**Chờ chủ dự án (AGENTS 7), không coi là đã duyệt:** (a) hoãn H750; (b) tải `cmsis-device-h7` + `stm32h7xx-hal-driver`. Đến khi có quyết định: làm H743 + H563 Mô phỏng nhanh; Renode H743 ở trạng thái "chưa đủ công cụ" (bảng engine dưới). Nghiệm thu M6 ghi rõ đang ở trạng thái nào; phần Renode chưa làm được ghi vào STATUS, không coi là đã đạt.

**ADC 16 bit — giữ giao thức:**
- Độ phân giải ở **`specs.adc_bits`** (16 / 12). `adc` giữ là mảng kênh.
- WS giữ `{type:"adc", ch, val}` với `val` **0–4095** (mục 3, 4); bridge/validator/grade không đổi. Slider UI giữ `max="4095"` (như AVR 10 bit).
- Runtime quy đổi theo độ phân giải code đang chọn (`Init.Resolution`; H7 bỏ trống = 16 bit vì `ADC_RESOLUTION_16B` = 0):
  16 bit `raw = (val << 4) | (val >> 8)`; 14 bit `(val << 2) | (val >> 10)`; 12 bit `val`; 10 bit `val >> 2`; 8 bit `val >> 4`. Biên: 0 → 0, 4095 → 65535 ở 16 bit. Chỉ có 4096 mức đầu vào; không quảng bá 65536 mức.
- UI hiển thị số đọc **cùng công thức 16 bit ở trên** (`.adc-readout[data-adc-bits="16"]`, `65535 (3.30V)`), dropdown độ phân giải H2 thêm 16/14 khi `adc_bits = 16`. Cảm biến analog/joystick/lab giữ thang 0–4095.

**Engine (`api.engines()` → `/api/boards.emulator`):**
| Trạng thái | Metadata | Bridge |
|---|---|---|
| H563 (không có platform Renode) | `{emulator:null, available:false, features:[], reason:"Renode 1.17 chưa hỗ trợ STM32H5 — chỉ Mô phỏng nhanh ở M6."}` | Native chạy; `engine:"emulator"` bị từ chối trước build, chuyển nguyên `reason`. |
| H743 chưa đủ HAL H7 | `{emulator:"renode", available:false, features:[...], reason:"Chưa có HAL STM32H7 (cần chủ dự án đồng ý tải) — tạm chỉ Mô phỏng nhanh."}` | Như trên; không fallback ngầm. |
| H743 đủ điều kiện | `{emulator:"renode", available:true, features:[...], virtual_clock:true}` | Chấm lab01–03 Renode; lab cần feature thiếu → báo thiếu feature như cơ chế hiện có. |
UI không rẽ nhánh theo `family`: đọc `emulator.available` / `reason`.

**H2 clock H7/H5 (bổ sung 41.3):**
- `clock_tree` giữ khóa cũ; thêm `pclk3` (H7/H5), `pclk4` (H7; H5 trả `null`), `pll1q` (Hz hoặc `null`), `buses` (H7 `["apb1","apb2","apb3","apb4"]`, H5 `["apb1","apb2","apb3"]`), `sources` (`["hsi","csi","hse","pll"]`), `pll_sources` (`["hsi","csi","hse"]`), `vos_limits` (`{"0":{sysclk,hclk,pclk},...}` Hz), `max` có `pclk3`/`pclk4`. `config` trả clock **đã chuẩn hóa đủ** (`apb3`, `apb4` nếu có, `vos`, `q`).
- HSI: H7 HSI = 64 MHz (HSIDIV cố định 1 trên form). H5 nguồn `hsi` trên form = **32 MHz** (HSIDIV /2 như reset) và PLL từ HSI cũng nhận 32 MHz. Code có `HSIDiv` khác thì phân tích tĩnh đọc đúng. `clock:null`/`{}`/`{source:"hsi"}` = trạng thái reset (H7 64 MHz, H5 32 MHz).
- H7 D1CPRE cố định 1 trên form; code có `SYSCLKDivider` khác 1 → phân tích tĩnh tính đúng `hclk`.
- **VOS:** trường `vos` 0..3. Ngưỡng SYSCLK: H743 VOS0 480 / VOS1 400 / VOS2 300 / VOS3 200 MHz; H563 VOS0 250 / VOS1 200 / VOS2 150 / VOS3 100 MHz (HCLK/PCLK theo `vos_limits`, Claude lấy từ RM0433/RM0481 khi làm, test khóa giá trị). Cấu hình đầy đủ **thiếu** `vos` hoặc dạng rút gọn → runtime chọn **mức điện áp thấp nhất đủ chạy** (số VOS lớn nhất thỏa ngưỡng) và ghi vào `config.vos`. `vos` **có ghi rõ** được tôn trọng: sai → `clock_vos`; codegen vẫn sinh đúng `vos` đã ghi (không tự nâng), kèm note — config và code không lệch.
- `clock_vos`: issue mức `error`, `from:"config"|"code"`, có ở `clock_tree.errors`, `config_report` và WS report như `clock_boost`. Biên đúng ngưỡng không lỗi. Có thể kèm `clock_over`. Không chặn Run. Native in `[clock_vos]` khi chạy nếu VOS không đủ. Parser code nhận `__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALEn)` (H7) và `HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALEn)` (H5).
- Miền: `m` 1..63, `n` 4..512 (H7) / 4..512 (H5), `p` H7 1 hoặc chẵn 2..128, H5 1..128, `q` 1..128 (mặc định 2 khi không dùng), `ahb` {1,2,4,…,512}, `apbN` {1,2,4,8,16}. PLLRGE/VCOSEL tự chọn theo đầu vào/VCO. Dạng rút gọn không giải được → lỗi rõ, không làm tròn ngầm. Preset hợp lệ có test: H743 480 MHz = HSI64 /M4 ×N60 /P2, VOS0, AHB /2, APB /2; H563 250 MHz = HSI32 /M8 ×N125 /P2 (VCO 500 MHz), VOS0. Claude kiểm dải VCO/đầu vào theo RM khi làm; lệch thì sửa preset và ghi lại ở đây.
- Timer APB2 (H7/H5): TIM1, TIM8, TIM15, TIM16, TIM17; còn lại APB1.
- Lưu `apb4` trên H5 hoặc trường H7/H5 trên board cũ → `config_report` cảnh báo "bỏ qua trường không áp dụng", không đổi clock board cũ.

**FDCAN H7/H5 (bổ sung 41.4):** kế thừa **toàn bộ** 40.8 (tên `FDCANn`, mode, bộ lọc, DLC 0–8, classic-only, `[fdcan_fd_unsupported]`, không TEC/bus-off, tối đa 2 transceiver, firmware thật + dây CAN liên node → HTTP 409). Clock nhân lấy từ trạng thái RCC **thực tế lúc chạy** trong shim (code gọi `HAL_RCCEx_PeriphCLKConfig` với PLL2 thì shim biết hệ số PLL2). Nguồn chọn chưa bật (PLL chưa chạy) → không gửi khung, cảnh báo `[fdcan_clock_off]`. `can_cfg` phát ở `HAL_FDCAN_Start`; đổi RCC sau Start không cập nhật bitrate (giới hạn M6). Phân tích tĩnh H2 không báo bitrate FDCAN.

**Profile / phần cứng:**
- `specs.ram_kb`: H743 **1024** (số datasheet), H563 640; vùng linker là chuyện riêng của `build_stm32`.
- `layout.model:"nucleo144"`, `size [70.0, 133.3]`, `color "#f2f5f8"`. `layout.headers`: Zio CN7–CN10 `style:"female"` + morpho CN11/CN12 `style:"male"` (3D vẽ đủ). `profile.pins[]` chỉ gồm chân Zio + chân onboard/CAN/UART dùng được (~64–74 chân); chân chỉ có ở morpho/Ethernet/USB/SWD hiển thị "dự trữ", không nối được (validator đọc `pins[]`). Cổng RJ45 trang trí: `kind:"jack"`, `variant:"rj45"`.
- 3 LED đứng đầu `wiring.leds`, màu đồng bộ ở `leds[]` và `layout.parts`. B1 `active_low:false` đồng bộ 3 chỗ.
- Cache/MPU no-op giữ đúng chữ ký: hàm CMSIS `void` vẫn `void`; hàm HAL trả `HAL_OK`.
- Starter code UI H7/H5 = **đúng phần `SystemClock_Config()` của `examples/<id>/01_blink.c`** do Claude viết (HSI không PLL, H7 có `HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)`); Gemini chép nguyên, không tự soạn.
- Import: `STM32_FAMILIES`, `SERIAL_UARTS`, nhận diện `.ioc`/header H7/H5 thêm ở runtime. Header họ H7/H5 → board duy nhất của họ, **kèm note** "suy theo họ; chip khác H743/H563 chưa hỗ trợ". `.ioc` chip H7/H5 khác (VD H723) → không nhận nhầm, báo chưa hỗ trợ.

**Kiểm thử bổ sung:**
- Bridge (`test_phase_m6.py`): ADC xuyên WS → cache/replay → runtime → UART ở 0 / 2048 / 4095 (ra 0 / 32776 / 65535 ở H743, 0 / 2048 / 4095 ở H563); board cũ giữ thang; Serial USART3 TX/RX echo + override + restart; B1 kích cao thả→nhấn→thả + EXTI + replay; H2 lưu/đọc lại, `clock_vos` config + code, trường tùy chọn qua HTTP/WS; FDCAN H743 ↔ G474 với **hai nguồn clock nhân khác nhau cùng bitrate**, H563 loopback + H563 qua transceiver, FDCAN2/slot đảo thứ tự, cặp chân sai/trùng controller bị từ chối; engine từ chối trước build cho H563 và H743 chưa đủ HAL.
- UI (`test_m6_boards.py`): selector như `web-ui/REVIEW_M6_CONTRACT.md` mục 7, cộng: Ctrl+K `nucleo64` **không** ra 2 board M6 (sửa lỗi gắn nhầm từ khóa); `#cfg-clock-vos` đổi VOS xóa `clock_vos`; nhãn VOS lấy từ `vos_limits`.

**Thứ tự làm:** Claude runtime (boards.json + shim + ví dụ + lab) trước, trên nhánh riêng, gộp sau khi hồi quy M5 xong; Codex/Gemini bắt đầu khi `boards.json` đã có 2 profile M6.

### 41.10 Ghi chú triển khai runtime (03/12/2026)
- **Đã làm (Mô phỏng nhanh):** `nucleo_h743zi2`. Gồm:
  - shim H7 trong `boards/stm32f4` (`VHAL_STM32H7`, đi nhánh L4) và header `boards/stm32h7/include`;
  - profile sinh một lần, Zio theo UM2407 Rev 6 bảng 18–21; morpho chỉ để vẽ, chân morpho-only nằm trong `LAYOUT_RESERVED["stm32h7"]`;
  - 7 ví dụ; lab01–03 `h7.c` (lab03 đặt ADC 12 bit để giữ kịch bản 0..4095);
  - H2 `clock_tree` H7 + `clock_vos`, codegen `stm32h7xx_hal_msp.c`; import `.ioc`/header.
- **Chỉnh so với 41.9:**
  - Nguồn FDCAN thứ ba của H7 là **PLL2Q** (`RCC_FDCANCLKSOURCE_PLL2`), không phải PLL2P.
  - Tín hiệu ADC trong profile H7 viết `ADC1_INPn` (chân ADC12 dùng ADC1); runtime nhận cả `_INPn` và `_INn`.
  - Ngưỡng `clock_vos` xét SYSCLK và HCLK theo VOS; PCLK chỉ so trần tuyệt đối 120 MHz (`clock_over`). Lý do: lúc reset (HSI 64 MHz, VOS3, APB /1) chip vẫn hợp lệ.
- **Renode H743 (firmware thật, 03/12/2026, chủ dự án đồng ý tải HAL H7):**
  - HAL/CMSIS: `C:\vhal-tools\stm32\cmsis-device-h7`, `stm32h7xx-hal-driver`. `api.engines()["nucleo_h743zi2"]` = `{"emulator":"renode","available":true,…}` khi có HAL; thiếu HAL → `available:false` + `reason`.
  - Build: Cortex-M7 `-mfpu=fpv5-d16 -mfloat-abi=hard`; `targets/stm32h7` (HSE 8 MHz, RAM = AXI SRAM 512 KB, console USART3 PD8/PD9).
  - Platform `emu/renode/nucleo_h743zi2.repl` dùng `platforms/cpus/stm32h743.repl` của Renode 1.17; ADC1/ADC2 thay bằng `VhalH7ADC` (model Renode chỉ nhận mẫu RESD). Mã ADC theo `CFGR.RES`: 16 bit `(v<<4)|(v>>8)` (khớp 41.9), 14/12/10/8 bit như shim.
  - Clock: `_clock_sync_h7` đọc RCC (HSI/HSIDIV, CSI, HSE, PLL1, D1CPRE, HPRE, D2PPRE1/2) → SysTick, timer APB, UART.
  - Kiểm: `check_emu --only m6` 7/7 (gồm 05 480 MHz, 06 FDCAN nối vòng trong qua MCAN của Renode, 07 cache/MPU); lab01–03 `h7.c` chấm trên Renode đạt tối đa.
  - Giới hạn: FDCAN chỉ nối vòng trong một node (dây CAN liên node + firmware thật vẫn HTTP 409 như 40.8); ADC3 chưa có; DMA ADC chưa bù.
- **Sửa so với shim ban đầu:** FDCAN H7 dùng `DataLength = DLC` **không dịch bit** (STM32CubeH7 ≥ 1.11 đổi `FDCAN_DLC_BYTES_x` từ `n << 16` về `n`, giống G4).
- **`nucleo_h563zi` (Mô phỏng nhanh, 03/12/2026):** chủ dự án đồng ý tải UM3115; sơ đồ chân theo UM3115 Rev 3 (04/2025) bảng 21–25. Gồm:
  - profile: LD1 PB0, LD2 PF4, LD3 PG4; B1 PC13 kích cao; USART3 PD8/PD9 = VCP; A0..A5 = PA6, PC0, PC3, PB1, PC2, PF11; chân morpho-only trong `LAYOUT_RESERVED["stm32h5"]`; nhãn nguồn thêm `NRST`, `5V_EXT`, `5V_STLK`;
  - shim: `STM32H563xx` → `VHAL_STM32H5` (đi nhánh L4, dùng chung phần lớn với H7 qua `VHAL_STM32HX`); EXTI mỗi đường một IRQ (`EXTI13_IRQn`), callback tách cạnh `HAL_GPIO_EXTI_Rising_Callback`/`Falling_Callback` như G0; RCC HSI 64/HSIDIV (reset /2 = 32 MHz), CSI, HSE, PLL1 (PLL1M/N/P/Q), PPRE1/2/3, VOS0..3 (250/200/150/100 MHz); `HAL_ICACHE_*` no-op; ADC1 12 bit (`ADC1_INPn`: PA0 0, PA1 1, PF11 2, PA6 3, PC4 4, PB1 5, PF12 6, PA7 7, PC5 8, PB0 9, PC0..PC3 10..13, PA2/PA3 14/15, PA4/PA5 18/19);
  - 6 ví dụ (`05_clock_250mhz`: HSI 32 / M8 × N125 / P2, VOS0); lab01–03 `h5.c`; H2 `clock_tree` H5 + codegen `stm32h5xx_hal_msp.c` (`__HAL_RCC_SBS_CLK_ENABLE`, `__HAL_RCC_ADC_CLK_ENABLE`, không có `PWR_CLK`/`SYSCFG`); import `.ioc STM32H563ZITx` / header `stm32h5xx_hal.h`.
  - **Chỉnh so với 41.3/41.9 — clock nhân FDCAN H5:** theo RM0481 `FDCANSEL` lúc reset = **HSE** (không phải PCLK1); nguồn chọn được HSE | PLL1Q | PLL2Q. Board không bật HSE thì chip thật không có clock FDCAN → shim không gửi/nhận và cảnh báo `[fdcan_clock_off]`. Ví dụ 06 bật `RCC_HSE_BYPASS_DIGITAL` (8 MHz MCO của ST-LINK). FDCAN H5 dùng Init kiểu G4 (không cấu hình message RAM), DLC không dịch bit.
  - Bảng AF H5 lấy như H7 (cùng họ AF của ST, chưa đối chiếu DS14258 từng chân); khác biệt nếu có ghi ở REVIEW.
  - Không Renode (Renode 1.17 không có platform H5): `api.engines()["nucleo_h563zi"]` chỉ native + `reason`.
  - Giới hạn: ADC2 (PF13, PF14) chưa mô phỏng; GPDMA, I3C, TrustZone chưa có; cổng GPIO A..H.
  - Kiểm: `check_boards --only nucleo_h563zi` 15/15; `check_project` (`t_m6_h5*`) 14/14; `check_labs --board nucleo_h563zi` 19/19.
- **Sửa sau góp ý Codex (03/12/2026):** FDCAN H7 nguồn HSE (mặc định reset) nay cũng kiểm HSE đã bật như H5; chưa bật → `[fdcan_clock_off]`, không gửi. Ví dụ `nucleo_h743zi2/06_fdcan_loopback.c` bật `RCC_HSE_BYPASS`. Config reset H5 có `hsidiv: 2`.
- **`files_from_code(board, code)` luôn thêm `vhal.json` `{"board": …}`** (kèm `wiring` nếu có). Lý do: `/api/run` chỉ có `code`, `main.c` chỉ `#include "main.h"` → `config_status` đoán sai họ chip (H563 thành F446). Không đổi trường đã chốt; `vhal.json` vốn là tùy chọn.
- **H750:** hoãn (chủ dự án đồng ý 03/12/2026).
- **Giới hạn shim H7:** cổng GPIO A..H (không I..K); chưa DMA stream/DMAMUX; ADC3 (PF10, PF4..6) chưa mô phỏng; chưa USART6/UART7/8, I2C4.

## 42. Giai đoạn P4.0 — Nền SPI thiết bị: MAX7219 (ma trận LED) và MCP3008 (ADC 10 bit) (CHỐT 04/12/2026, v2 sau góp ý; lộ trình: `coordination/EXPANSION_PHASES.md` P4; nền: mục 13, 16.6, 20, 25, 26, 29, 32, 33, 35)

> **Trạng thái:** CHỐT 04/12/2026. Dự thảo v1 cùng ngày; góp ý `bridge/REVIEW_P4_0_CONTRACT.md` (Codex), `web-ui/REVIEW_P4_0_CONTRACT.md` (Gemini). Brief: `coordination/BRIEF_P4_0_CODEX.md`, `coordination/BRIEF_P4_0_GEMINI.md`.
> - P4 chia gói, đóng riêng từng gói: **P4.0** (mục này: nền SPI + 2 part chứng minh nền), sau đó P4a TFT (ST7735/ST7789/ILI9341 + XPT2046), P4b RFID (MFRC522, PN532), P4c microSD, P4d RS-485/Modbus, P4e driver động cơ. Hợp đồng gói sau viết khi gói trước đóng.
> - Vì sao chọn MAX7219 + MCP3008: một thiết bị chỉ ghi (MOSI, nối chuỗi DOUT→DIN) và một thiết bị đọc (MISO, khung bit lệch byte) phủ đủ đường đi của nền SPI; cả hai rẻ, phổ biến trong bài thực hành, giao thức ngắn.
> - **Đổi so với v1:** mode 0 **và** 3 đều hợp lệ (cả hai chip lấy mẫu ở cạnh lên SCK); bỏ lỗi `mcp3008_vref` (Vref chưa nối thì theo VDD); kiểm AF/clock SPI chuyển sang H2 (để sau); runtime **không** giới hạn tin `max7219` (như `ws2812` 35.3), bridge giới hạn đường ra browser; vòng đời Stop giữ ảnh cuối như WS2812; mục log = một lần gọi API; bus id SPI không gắn `link_status`; `bar` trong bước chấm để sau.

### 42.1 Tổng quan
- **Nền SPI ở cả 3 engine:** firmware gọi API SPI thật (HAL `HAL_SPI_Transmit/Receive/TransmitReceive` + `_IT`/`_DMA`, Arduino `SPI.transfer/transfer16/transferBytes`, IDF `spi_device_transmit/polling_transmit`, Pico SDK `spi_write_blocking/read_blocking/write_read_blocking`); byte đi tới thiết bị ảo đang được chọn bằng chân **CS do firmware điều khiển bằng GPIO**.
  - Mô phỏng nhanh và QEMU dùng chung mô hình trong `vhal_devices.c` (như P2a).
  - Renode: mô hình C# `emu/renode/vhal_spi.cs` gắn vào SPI của platform (như `vhal_i2c.cs`).
  - Mục tiêu engine: Mô phỏng nhanh (mọi họ board), Renode (STM32 có platform), QEMU (ESP32 Arduino + IDF). Engine chưa có mô hình thì `features` của engine đó không có part và có `reason` (quy ước P: công bố mức hỗ trợ theo engine, không giấu).
- **Thêm 2 part:** `max7219` (module ma trận LED 8×8 kiểu FC-16, nối chuỗi 1–4 module) và `mcp3008` (ADC 10 bit 8 kênh).
- `PARTS_VERSION = 9`. Dự án không có hai part này **không ghi** khóa `spi` (như `F6_OMIT_WHEN_EMPTY_KEYS`, không ghi `"spi": false`), nên dự án v8 mở/lưu lại giống hệt từng byte. Runtime chuẩn hóa dự án cũng bỏ khóa `spi` rỗng.
- **Tab Bus** hiện giao dịch SPI trong một node (42.5).
- **Không làm ở P4.0:** NSS phần cứng (`SPI_NSS_HARD_OUTPUT`) — cảnh báo `[spi_nss_hard]`, thiết bị không được chọn; MCU làm SPI slave (`[spi_slave]`); SPI giữa hai board (G3 hoãn, giữ hoãn); QSPI/OCTOSPI; hai bus SPI có thiết bị trong một node; kiểm AF/clock SPI trong H2 config_report (P4.0 chỉ thêm token `spi` vào `caps`); thư viện Arduino LedControl/MD_MAX72XX/Adafruit_MCP3008 (chưa có offline, tải cần chủ dự án duyệt).
- `_IT`/`_DMA` của HAL hoàn tất ngay rồi gọi callback sau thời gian truyền. `DataSize` 8 và 16 bit; 16 bit gửi byte cao trước khi `FirstBit = MSB` (như chip thật).

### 42.2 Dữ liệu board (runtime sinh, bridge/UI đọc `/api/boards`)
- Trường mới **tùy chọn** `spis`, cùng kiểu `i2cs` (25.3), mỗi vai trò là **danh sách** chân:
  - STM32 (vai trò cố định theo AF): F446 `{"SPI1": {"sck": ["PA5", "PB3"], "miso": ["PA6", "PB4"], "mosi": ["PA7", "PB5"]}, "SPI2": {...}, "SPI3": {...}}` — chỉ chân ra header của board.
  - ESP32: `{"VSPI": {"sck": ["GPIO18"], "miso": ["GPIO19"], "mosi": ["GPIO23"]}, "HSPI": {"sck": ["GPIO14"], "miso": ["GPIO12"], "mosi": ["GPIO13"]}}` (chân mặc định của core). S3: `FSPI` (GPIO12/13/11) + `HSPI` với danh sách rỗng (chỉ qua ma trận GPIO, như `I2C1` của ESP32 trong `i2cs`). C3: `FSPI` (GPIO4/5/6).
  - Số bus trong `VHAL_WIRING`/shim: STM32 `SPIn` → n; ESP32 `FSPI` 1, `HSPI` 2, `VSPI` 3 (Arduino: đối tượng `SPI` mặc định là VSPI trên ESP32, FSPI trên S3/C3; IDF: ESP32 `SPI2_HOST` = HSPI, `SPI3_HOST` = VSPI; S3/C3 `SPI2_HOST` = FSPI, `SPI3_HOST` = HSPI); AVR `SPI` 0; Pico `SPI0`/`SPI1` → 0/1.
  - AVR: `{"SPI": {"sck": ["D13"], "miso": ["D12"], "mosi": ["D11"]}}` (Mega: D52/D50/D51). Pico: `SPI0`/`SPI1` theo bảng chức năng RP2040/RP2350.
- `pins[].caps` thêm token `spi` ở mọi chân có trong `spis` (thêm vào cuối mảng, không đổi token cũ).
- H2 (29.3): danh sách chức năng thêm `spi` (sau `can`); `pin_choices` có mục `{"func": "spi", "signal": "SPI1_SCK" | "SPI1_MISO" | "SPI1_MOSI", "ok": true}` theo `spis`, chân khác `ok: false` kèm `why` gợi ý chân gần nhất. ESP32 giống UART/I2C: `pin_choices` chỉ đánh dấu chân mặc định, còn kiểm cấu hình (`_func_ok`) chấp nhận mọi GPIO xuất được (ma trận GPIO). Không đổi cách tính chức năng cũ.
- Bridge chuyển nguyên `spis` (như `i2cs`, `cans`); thiếu thì giữ nguyên trạng, không tự thêm `{}`. UI **không** hard-code chân SPI.

### 42.3 Danh mục `version` 9 và đấu dây

| type | `title` | `shape` / key | Chân | Thuộc tính | `feature` |
| --- | --- | --- | --- | --- | --- |
| `max7219` | Ma trận LED 8×8 — MAX7219 | `"spi"`, `spi.max7219`, `max: 1` | `vcc`, `gnd`, `din`, `cs`, `clk`; `dout` **chỉ vẽ** (`visual_only: true`, không có trong dropdown chân MCU) | `count`: `type: "enum"`, `values: [1, 2, 3, 4]`, mặc định 1 (module nối chuỗi kiểu FC-16) | `"max7219"` |
| `mcp3008` | Bộ chuyển đổi ADC 10 bit SPI — MCP3008 | `"spi"`, `spi.mcp3008`, `max: 1` | `vdd` (`role: "vcc"`, nhãn `VDD`, `power: true`), `vref` (`power: true`, `rails: ["3V3", "5V"]`), `gnd`, `clk`, `dout`, `din`, `cs`; `ch0`–`ch7` (ngõ vào analog, nối tới "nguồn đo" ảo trên bảng Thuộc tính như ADS1115, không nối chân MCU) | — | `"mcp3008"` |

- **Trường chung:** `category` `"display"` (MAX7219) / `"sensor"` (MCP3008), `group` theo F7, `popular: false`; `tags` có dấu, không dấu, tiếng Anh, mã module (`fc-16`, `max7219`, `mcp3008`). Chân `cs` chỉ nhận chân MCU (không qua `MCP0:*`/`PCA0:*`, `ext` rỗng như `ws2812`).
- **`vhal.json`:**
  ```json
  "spi": {"sck": "PA5", "miso": "PA6", "mosi": "PA7",
          "max7219": {"cs": "PB6", "count": 1},
          "mcp3008": {"cs": "PB5", "vref_mv": 3300}}
  ```
  - **Mọi họ board ghi chân** `sck`, `mosi` (bắt buộc khi có thiết bị) và `miso` (bắt buộc khi có MCP3008; **tùy chọn** khi node chỉ có MAX7219). `bus` **tùy chọn**:
    - STM32/AVR/Pico: bus suy từ chân theo `spis` (vai trò cố định); có ghi `bus` thì phải khớp, khác → `spi_bus_mismatch`.
    - ESP32 (ma trận GPIO): có `bus` (phải là khóa của `spis`) thì bus đó thắng, chân nào cũng được; không có thì lấy bus mà mọi chân đã nối đều là chân mặc định của nó, không khớp bus nào thì lấy bus đầu của `spis` (ESP32: VSPI; S3/C3: FSPI). UI nên ghi `bus` khi người dùng chọn bus khác bộ chân mặc định.
  - `mcp3008.vref_mv` tùy chọn, nguyên 1000..5500: **UI ghi** theo lưới mà chân `vref` nối tới (rồi `vdd`, rồi mức logic board); vắng thì runtime dùng mức logic board (AVR 5000, còn lại 3300). Đổi Vref = đổi `vref_mv` trong `vhal.json` (runtime đọc ở lần Run sau).
  - `cs`: một chân GPIO bất kỳ (không thuộc SCK/MISO/MOSI của bus, không trùng linh kiện khác).
  - Mỗi node tối đa **một bus SPI có thiết bị** và mỗi loại một thiết bị.
- **Wiring đã resolve** (runtime → bridge, `project.wiring`): `"spi": {"bus": "SPI1", "sck": "PA5", "miso": "PA6" | null, "mosi": "PA7", "max7219": {"cs": "PB6", "count": 1} | null, "mcp3008": {"cs": "PB5", "vref_mv": 3300} | null}`; không có thiết bị thì `"spi": null` (như `onewire`/`ws2812` 35.2).
- **Vref:** xem `vref_mv` ở trên. Không có lỗi `mcp3008_vref`. Lưới `vref` cao hơn lưới `vcc` (VDD) trong `scene.json` → cảnh báo H1 `mcp3008_vref_gt_vdd`.
- **Lỗi đấu dây** (`issues[]`, `level: "error"`). Mục `issues[]` thêm trường **tùy chọn** `code` (chỉ có ở các lỗi dưới; lỗi cũ không có `code`):
  - `spi_pin_role` — `slot: "spi.max7219"|"spi.mcp3008"`, `role` = tên chân trong danh mục (`din`, `clk`, `dout`): DIN/CLK không vào MOSI/SCK của cùng bus, DOUT MCP3008 không vào MISO; kèm gợi ý chân đúng theo `spis`.
  - `spi_bus_mismatch` — chân của hai thiết bị thuộc hai bus khác nhau (một node một bus).
  - `spi_cs_shared` — hai thiết bị cùng `cs`: báo ở **cả hai** slot, `role: "cs"`.
- **`elec` (mục 26):**
  - `max7219` (module có ISET 10 kΩ): VCC 4,0–5,5 V; dòng ≈ 8 mA + 40 mA × (số hàng sáng / 8) × (intensity+1)/16 mỗi module, trường hợp xấu nhất 330 mA/module khi chưa có trạng thái chạy. Mức logic vào `VIH ≥ 3,5 V` khi VCC 5 V → MCU 3,3 V lái DIN/CLK/CS thì H1 **cảnh báo** theo luật có sẵn `weak_high` (mục 26: "cần mức cao ≥ 3,5 V; chân 3,3 V … ở sát ngưỡng"), không chặn. Board AVR (chân ra 5 V) không bị cảnh báo này.
  - `mcp3008`: VDD 2,7–5,5 V, ≈ 0,5 mA; DOUT ra mức VDD → VDD 5 V vào chân MISO theo luật có sẵn `overvolt_pin` (mục 26): `danger` khi chân không chịu 5 V (ESP32, Pico, H7 chân thường), `info` khi chân STM32 FT; AVR không báo.

### 42.4 Mô hình thiết bị (Claude)
- **Nền chung (`vhal_spi_xfer` trong runtime):**
  - Shim gọi `vhal_spi_xfer(bus, tx, rx, n, mode, lsb_first, hz)`; runtime đưa byte tới mọi thiết bị trên bus có chân `cs` **đang mức thấp** (mức GPIO do firmware lái, báo qua đường chân thường). Không thiết bị nào được chọn → MISO đọc `0xFF` (kéo lên), giao dịch vẫn vào log với `dev: null`.
  - **Khung thiết bị** = các byte từ lúc CS xuống đến lúc CS lên (có thể qua nhiều lần gọi API). MAX7219 chốt ở cạnh lên CS; MCP3008 bắt đầu khung mới ở cạnh xuống CS.
  - Code truyền trên bus khác bus có thiết bị → thiết bị không nhận, cảnh báo một lần `[spi_bus]`.
  - Hai thiết bị cùng được chọn → cảnh báo một lần `[spi_cs_conflict]`, cả hai nhận MOSI, MISO = AND hai đầu ra.
  - **Mode và tốc độ:** shim báo CPOL/CPHA, thứ tự bit, tần số SCK thật (STM32: PCLK theo bus / prescaler; Arduino `SPISettings`; IDF `clock_speed_hz`; Pico `spi_set_baudrate` trả tần số thật). Mode 1/2 → thiết bị **bỏ qua** khung, cảnh báo một lần `[spi_mode]`. LSB-first → bỏ qua + `[spi_bit_order]`. Vượt tần số tối đa → cảnh báo một lần `[spi_speed]`, dữ liệu vẫn đi.
  - Thời gian truyền theo đồng hồ ảo: `n × 8 / hz` µs mỗi lần gọi.
  - HAL STM32: chưa `HAL_SPI_Init` → `HAL_ERROR`.
- **MAX7219** (datasheet Maxim 19-4452):
  - Từ 16 bit, MSB trước: D11–D8 địa chỉ, D7–D0 dữ liệu. `0x0` no-op, `0x1–0x8` digit 0–7, `0x9` decode mode, `0xA` intensity (0–15), `0xB` scan limit (0–7), `0xC` shutdown (0 = tắt, 1 = chạy), `0xF` display test (1 = sáng hết).
  - Bật nguồn: shutdown, display test tắt, decode 0, intensity 0, scan limit 0, digit = 0.
  - **Nối chuỗi:** chuỗi `count` module là thanh ghi dịch `16 × count` bit, giữ qua các khung. Cạnh lên CS → mỗi module chốt 16 bit đang nằm trong nó. Module 0 = module nối DIN của MCU, nhận **từ cuối cùng** được gửi. Khung ngắn hơn `16 × count` bit thì module xa chốt dữ liệu cũ còn trong thanh ghi dịch (đúng hành vi chip).
  - **Ảnh hiển thị:** runtime tính sẵn 8 byte mỗi module sau khi áp shutdown (tắt hết), display test (sáng hết), scan limit (hàng > limit tắt), decode mode (Code B → đoạn A..G ở D6..D0, DP ở D7). Hàng `r` = digit `r`, từ trên xuống; bit D7 = cột trái. Ví dụ "4 cột trái sáng" = `f0f0f0f0f0f0f0f0`.
  - **Tin ra (firmware → browser):** `{"type": "max7219", "mods": [{"rows": "3c42a59981a5423c", "intensity": 8}], "ts": 120}`.
    - `mods` dài đúng `count`; `rows` đúng 16 hex chữ thường; `intensity` 0..15; `ts` ms đồng hồ mô phỏng.
    - **Runtime:** phát mỗi lần ảnh hoặc intensity của chuỗi đổi (sau mỗi lần chốt), **không** giới hạn tần suất (như `ws2812` 35.3, để bộ chấm thấy mọi ảnh).
- **MCP3008** (datasheet Microchip DS21295):
  - Khung bit: bỏ qua bit 0 trước **start bit**; sau start: `SGL/DIFF`, `D2 D1 D0`; một chu kỳ lấy mẫu (DOUT Hi-Z, đọc 1); null bit `0`; 10 bit MSB trước; clock tiếp thì ra lại B1..B9 LSB trước, rồi 0 (hình 5-1). Làm theo bit nên mọi cách căn byte đều đọc đúng: kiểu 3 byte `0x01, 0x80|ch<<4, 0x00` → `((r[1]&3)<<8)|r[2]`.
  - Giá trị: `round(1024 × Vin / Vref)`, kẹp 0..1023; vi sai `Vin = IN+ − IN−` (bảng 5-2), âm → 0.
  - Tần số tối đa theo VDD: 3,6 MHz ở 5 V, 1,35 MHz ở 2,7 V, nội suy tuyến tính (3,3 V ≈ 1,94 MHz) → vượt thì `[spi_speed]`.

### 42.5 Tin vào, bus log và giữ trạng thái
- **Tin vào:** `{"type": "mcp3008", "node"?: "...", "ch0"?..."ch7"?: mV (0..5500)}`.
  - Luật kiểm như 32.4: có ít nhất một kênh; số nguyên thật (không bool/float/chuỗi); một kênh sai bỏ cả tin; kênh vắng giữ; trường lạ bị bỏ qua (không làm tin sai). Giá trị đầu: mọi kênh 0 mV.
  - Không lắp MCP3008 (theo wiring đã resolve) → bỏ tin, không cache/pending (như DS18B20 35.3).
- **Bus log SPI (runtime → bridge, stdout sự kiện):**
  ```json
  {"type": "spi_log", "bus": "SPI1",
   "items": [{"t": 1234, "dev": "max7219", "cs": "PB6", "tx": "0c01", "rx": "ffff", "mode": 0, "hz": 1000000}],
   "dropped": 0, "ts": 1300}
  ```
  - **Một mục = một lần gọi API SPI** (không phải một khung CS). `t` = ms đồng hồ mô phỏng.
  - `dev`/`cs` = `null` khi không thiết bị nào được chọn. Hai thiết bị cùng chọn: `dev`/`cs` của thiết bị đầu và thêm `"selected": [{"dev": "max7219", "cs": "PB6"}, {"dev": "mcp3008", "cs": "PB5"}]`.
  - `tx`/`rx` cắt ở 64 byte (128 ký tự hex); khi cắt thêm `"len"` = tổng byte. `"lsb": true` chỉ có khi code đặt LSB-first.
  - `bus` = tên port thật (`SPI1`, `VSPI`, `HSPI`, `FSPI`, `SPI`, `SPI0`…), runtime lấy từ wiring đã resolve hoặc từ số ngoại vi code dùng.
  - **Runtime gom theo thời gian thực monotonic:** ≤ 10 tin/giây, ≤ 200 mục/giây/bus; thừa thì bỏ và đếm `dropped` = số **mục** bỏ kể từ tin trước. Tin chỉ có `dropped > 0` (items rỗng) vẫn phát. Phát đợt cuối ở lần `delay`/ngủ kế tiếp của firmware.
- **Bridge:**
  - Đổi `spi_log` thành `bus_log` (25.4) với ánh xạ: `bus` → `"spi-<node>-<port>"` (node lấy từ runner sở hữu stdout, không tin trường runtime); thêm `from: <node>`; `dev` → `to` (giữ `null`); `tx` → `hex`; giữ `rx`, `cs`, `mode`, `hz`, `len`, `lsb`, `selected`, `dropped`; `t` giữ ms mô phỏng (khác I2C/CAN dùng thời gian thực — ghi rõ cho UI).
  - Bus SPI **không** gắn `link_status.bus.id` (không có dây liên board); id ổn định trong một Run; hủy buffer cũ khi Run mới/xóa node.
  - Kiểm schema: mục sai bị bỏ (giữ thứ tự mục hợp lệ, cảnh báo có giới hạn); trần bảo vệ theo `(node, port, thế hệ Run)` cùng mức 200 mục/giây; mục bridge bỏ cộng vào `dropped` đúng một lần. Sự kiện log là lịch sử, không gộp kiểu "giữ mới nhất".
  - **MCP3008:** cache thưa từng kênh (gồm cả 0 đặt rõ), phát lại sau `ready` lần đầu trước `sync` dưới khóa input; `input_state.mcp3008 = {ch0..}` chỉ kênh đã đặt (`{}` = chưa đặt). Danh tính cache = `(board, bus, sck, miso, mosi, mcp3008.cs)`; đổi bất kỳ hoặc bỏ part → xóa cả 8 kênh + pending, broadcast `input_state`. Đổi `count` MAX7219 hoặc đổi Vref không xóa (mV là nguồn đo vật lý).
  - **MAX7219:** theo đường ảnh WS2812 (35.3): kiểm khung (`mods` dài đúng `count` của wiring, `rows` 16 hex chữ thường, `intensity` nguyên 0..15, `ts` nguyên ≥ 0; khung sai bỏ nguyên, giữ khung hợp lệ trước); giới hạn **30 khung/giây theo thời gian thực** ở đường ra browser với timer khung cuối; snapshot khung hợp lệ mới nhất (có `node`) sau `status` khi kết nối lại.
  - **Vòng đời MAX7219** (như dải WS2812): Run mới → bridge đặt ảnh đen đúng `count` và phát; Stop giữ ảnh cuối, hủy khung chờ; đổi board/bus/CS/count hoặc bỏ part → xóa ảnh cũ, hủy timer. UI: `compiling` → đen; `stopped` → giữ.
- **Bước chấm:** `{"initial": {"mcp3008": {"ch0": 1650}}, "steps": [{"mcp3008": {"ch1": 825}}, {"expect": {"max7219": {"mod": 0, "rows": "f0f0f0f0f0f0f0f0"}}}]}`.
  - Input dùng chung validator với WS; mỗi test là process riêng, các kênh bắt đầu 0, không lấy cache UI.
  - `expect.max7219`: `mod` nguyên 0-based `< count`; `rows` 16 hex, so chính xác 8 byte của ảnh **mới nhất** từ đường runtime (trước giới hạn browser). Chưa có ảnh nào → chưa đạt (kể cả mong ảnh đen). `intensity` chưa chấm ở P4.0. Dạng `bar` để sau.
  - Bài cần `max7219`/`mcp3008` mà engine thiếu feature → báo không hỗ trợ, không chấm sai.
- `features` thêm `"max7219"`, `"mcp3008"`, `"spi_log"`.

### 42.6 Ví dụ, bài sai và kiểm (Claude)
- **Ví dụ `17_p4_spi_matrix_adc`** + `scene.json` cho `nucleo_f446re` (HAL), `esp32_arduino` (`SPI.h`), `esp32_idf` (`spi_master`), `uno_r3` (`SPI.h`), `pico_sdk`:
  - đọc MCP3008 kênh 0 mỗi 100 ms, in `CH0=512 (1.65V)`;
  - vẽ thanh mức trên MAX7219: `k = (code × 9) / 1024` cột (0..8) sáng từ **trái**, mọi hàng, intensity theo kênh 1 (`code1 >> 6`). Vref = 3300 mV, `ch0 = 1650` → 512 → 4 cột → ảnh `f0f0f0f0f0f0f0f0`.
- **Bài sai** (sinh bằng thay chuỗi trong `check_project`): quên kéo CS MAX7219 xuống (ma trận không đổi, log `dev: null`); mode 1 (`[spi_mode]`); quên gửi `0x0C01` thoát shutdown (ảnh tối); gửi MCP3008 thiếu start bit (đọc 1023 do DOUT Hi-Z = 1, in `CH0=1023`).
- **Kiểm:** unit test `test_vhal.c` (`max7219_mcp3008`); `check_project` thêm `t_p4_0` (danh mục/đấu dây/lỗi), `t_p4_0_native` (ví dụ + bài sai mọi họ); `check_emu --only p4_0`: Renode F446, QEMU ESP32 Arduino + IDF.

### 42.7 Bridge (Codex)
- Allowlist + `validate_input` cho `mcp3008`; chuyển theo `node`; `spi_log → bus_log`; cache/phát lại/`input_state`/xóa cache; MAX7219 kiểm khung/giới hạn/snapshot/vòng đời; bước chấm 42.5; chuyển nguyên `spis` trong `/api/boards`.
- **Test** `bridge/tests/test_phase_p4_0.py`: kiểm trường MCP3008 (biên 0/5500, bool/float/âm/quá trần, tin rỗng, cập nhật từng phần, 0 đặt rõ được phát lại trước `sync`, input lúc Stop, nhiều node, đổi danh tính xóa cache, đổi `count` MAX7219 không xóa); log (hai node cùng port khác id, không chọn thiết bị, `selected`, giữ `len/rx/dropped`, tin chỉ có `dropped`, hex sai, trần, Run mới không phát log cũ, I2C/CAN không đổi); MAX7219 (count 1/4, khung sai, ảnh cuối sau burst, snapshot khi kết nối lại, Run/Stop); chấm (`initial`, `mod` ngoài `count`, chưa có ảnh ≠ ảnh đen, engine thiếu feature); dự án v8 không đổi byte; ca native (`skipif` khi runtime chưa có): ví dụ `17_p4_spi_matrix_adc` F446, gửi `ch0=1650` thì Serial có `CH0=512` và nhận `max7219` với `rows` `f0f0f0f0f0f0f0f0`.

### 42.8 UI (Gemini)
- **Hình 2D/3D:**
  - MAX7219 FC-16: PCB xanh, ma trận 8×8 LED đỏ, header 5 chân trái (`VCC GND DIN CS CLK`), `DOUT` vẽ trang trí bên phải; `count` 1–4 module ghép **ngang một hàng**, module 0 bên trái. 2D thu nhỏ ô LED khi `count > 2` (4 module ≈ 132–138 đơn vị SVG); `fitToContent()` dùng bề rộng thẻ thật. 3D đúng tỷ lệ (~32 × 32 mm/module), LED dựng bằng một `InstancedMesh`.
  - MCP3008: breakout có IC DIP-16, hàng chân nguồn/SPI và hàng `CH0..CH7`.
- **Hiển thị ma trận:** vẽ `rows` (bit D7 = cột trái, module 0 bên trái). Bit = 1: `opacity = 0.22 + 0.78 × intensity/15` (intensity 0 vẫn thấy mờ); bit = 0 màu tắt. Vòng đời theo 42.5 (compiling → đen, stopped → giữ).
- **Bảng Thuộc tính:** MAX7219 chọn `count` bằng `<select data-max7219-count>`; MCP3008 8 thanh trượt mV `0..Vref` bước 10 mV, mỗi kênh có nút nhanh 0 / ½ / Max (`button[data-adc-quick="0|half|max"][data-adc-ch]`); gửi khi `change` và trong lúc kéo ≤ 1 tin/100 ms; không lưu vào dự án (như 31.8). Vref đổi nhỏ hơn giá trị đang đặt → kẹp thanh trượt về Vref và gửi lại. Nhận `input_state.mcp3008 = {}` → về 0.
- **Đấu dây:** `formatPinFunction()` đọc `spis` (`PA7 · SPI1 MOSI`); chân CS ghi `PB6 · CS · max7219`; tô đỏ theo `issues[].slot/role` (`spi_pin_role`, `spi_bus_mismatch`, `spi_cs_shared`).
- **Tab Bus:** bus `spi-*` dùng chế độ 7 cột (`Thời gian | Thiết bị | CS | TX hex | RX hex | Mode | Tần số`), 6 cột cũ của I2C/CAN/ESP-NOW giữ nguyên; `to: null` hiện "(không CS)"; `len` hiện `… (N B)`; `dropped` vào badge; thêm `#bus-filter-device` (chỉ hiện khi xem `spi-*`). Bus SPI xuất hiện trong bộ chọn khi có `bus_log` đầu tiên (không liệt kê trước).
- **H2 (`config.js`):** thêm `spi` vào nhãn/chú giải chức năng chân và màu `.fn-spi`.
- **Thẻ thông tin:** CS (active-low), mode 0–3 (hai chip nhận mode 0 hoặc 3, MSB trước), nối chuỗi DOUT→DIN (module 0 nhận từ cuối cùng), Vref và công thức `round(1024 × Vin / Vref)`.
- **Hook:** `window.__vhalScene3d.matrixRows(instId)` → mảng `count` chuỗi 16 hex (mặc định `"0000000000000000"`, sai id → `null`, đồng nhất 2D/3D); `window.__vhalBus.buses()`/`items(id)` có bus `spi-*`; DOM `input[type="range"][data-adc-ch="0..7"]`, `.max7219-pixel[data-mod][data-row][data-col][data-on]`.
- **Bố cục:** U1a 1366×768, biến màu `--u-*`, song ngữ VN + EN tooltip. **Test** `web-ui/tests/test_p4_0_spi.py` (CDP, chuột thật, TEST_LOCK, luôn in `SUMMARY`, xóa profile tạm).

### 42.9 Tiêu chí đóng P4.0
1. HAL, Arduino `SPI.h`, IDF `spi_master`, Pico SDK đọc MCP3008 đúng và vẽ MAX7219 đúng ở Mô phỏng nhanh; Renode (F446) và QEMU (ESP32 Arduino + IDF) chạy được ví dụ 17 (engine nào không đạt thì công bố `reason`).
2. CS, mode, thứ tự bit, nối chuỗi 4 module, khung lệch byte của MCP3008 đúng như 42.4; bài sai báo đúng cảnh báo.
3. Lỗi đấu dây `spi_pin_role`, `spi_bus_mismatch`, `spi_cs_shared` báo ở UI; H1 cảnh báo mức logic MAX7219 và MISO 5 V.
4. Stop/Run giữ kênh ADC; lưu/mở và Undo/Redo giữ đấu dây và `count`; dự án v8 mở/lưu giống hệt từng byte.
5. Tab Bus hiện giao dịch SPI; `p4_0_accept_final.py` chạy bằng chuột thật; hồi quy toàn bộ xanh.

### 42.10 Ghi chú hiện thực runtime (Claude, 04/12/2026)
- **Uno R3:** Vref = 5 V (logic board), nên ví dụ 17 in `CH0=338 (1.65V)` khi `ch0 = 1650`.
- **Native:** `vhal_spi_xfer()` (`vhal_periph.c`) và mô hình `vd_max7219_*` / `vd_mcp3008_*` (`vhal_devices.c`).
  - Cảnh báo `[spi_mode]`, `[spi_bit_order]`, `[spi_speed]`, `[spi_bus]`, `[spi_cs_conflict]` in một lần ra stderr.
- **QEMU (ESP32/S3/C3):** mailbox v10 (`m38_mv`, ảnh MAX7219, vòng `spl[32]`); agent bọc `esp32-hal-spi` và IDF `spi_master`.
  - `qemu_runner.poll_spi()` phát `max7219` và `spi_log`, và in cảnh báo theo bit `spi_warn`.
  - **Không** bọc `spiTransferBits` / `spiTransferBitsNL`: hai `-Wl,--wrap` này làm `ld` của esp-x32 2512 treo. Nghĩa là `SPI.transferBits()` không có trong log.
  - Đã kiểm ESP32 Arduino + IDF; S3/C3 dùng chung agent nhưng chưa chạy ví dụ riêng.
- **Renode (STM32 F1/F4/L4/G0/G4):** `Sensors.VhalSPI` (`emu/renode/vhal_spi.cs`) gắn vào `spiN` của platform.
  - CS lấy từ hook GPIO, vì STM32SPI của Renode không có NSS.
  - Mode / LSB / BR đọc từ CR1; PCLK lấy theo RCC.
  - STM32SPI của Renode giữ hàng đợi RX không giới hạn (chip thật tràn thì mất byte), nên `VhalSPI` xóa hàng đợi này ở mỗi cạnh CS. Nếu không, `HAL_SPI_TransmitReceive` sau `HAL_SPI_Transmit` nhận lệch 1 byte.
  - Code dùng bus SPI khác bus đã nối: thiết bị không nhận, không có cảnh báo `[spi_bus]`.
  - **H743** (SPI v2: CFG1/CFG2) chưa hỗ trợ: `features` Renode của H7 không có `max7219` / `mcp3008` / `spi_log`.
- **Kiểm:** `check_emu --only p4_0` 3/3 (Renode F446, QEMU ESP32 Arduino + IDF): `CH0=0` → `CH0=512`, ảnh `0000…` → `f0f0…`, có `spi_log`.

## 43. Giai đoạn P4a — Màn TFT SPI (ST7735, ST7789, ILI9341) và cảm ứng XPT2046 (CHỐT 05/12/2026, v2; nền: mục 42 P4.0, 13.7 thư viện, 25 Tab Bus, 26 điện, 35 WS2812)

> **Trạng thái:** CHỐT 05/12/2026 (v2; góp ý gộp ở 43.11; chủ dự án duyệt tải 3 thư viện và QEMU làm cả ba màn). Bản v1, chờ góp ý `bridge/REVIEW_P4A_CONTRACT.md` (Codex) và `web-ui/REVIEW_P4A_CONTRACT.md` (Gemini). Các mục đánh dấu **[hỏi]** cần chủ dự án hoặc agent trả lời trước khi chốt.

### 43.1 Tổng quan
- Dựng trên nền SPI P4.0 (`vhal_spi_xfer`, CS do firmware lái, `spi_log`, Renode `VhalSPI`, QEMU mailbox).
- **Thêm 4 part:**
  - `st7735`: 1,8 inch, 128 × 160;
  - `st7789`: thuộc tính `variant` là `240x240` (1,3 inch, mặc định), `135x240` (1,14 inch) hoặc `240x320` (2,0 inch);
  - `ili9341`: 2,4–2,8 inch, 240 × 320;
  - `xpt2046`: bộ cảm ứng điện trở. Thường nằm cùng module ILI9341, nhưng là part riêng vì có CS/IRQ riêng.
- **Mở rộng nền P4.0:**
  - một bus SPI được có **nhiều thiết bị** (mỗi thiết bị một CS riêng);
  - mỗi node tối đa **một màn TFT** (gộp cả 3 loại) và một XPT2046;
  - MAX7219 và MCP3008 giữ `max: 1` như cũ.
- **Không làm ở P4a:**
  - đọc GRAM (`RAMRD` 0x2E): trả `0x00`, cảnh báo một lần `[tft_read]`;
  - chế độ song song 8/16 bit (module shield UNO kiểu MCUFRIEND);
  - DMA2D/LTDC;
  - thư viện TFT_eSPI và LVGL (cấu hình nặng, để sau);
  - bus 3 dây (9 bit, không có chân DC);
  - cuộn dọc phần cứng (`VSCRDEF`/`VSCRSADD`): bỏ qua, cảnh báo `[tft_scroll]`.

### 43.2 Danh mục `version` 10 và đấu dây

| type | Chân (vai trò) | Thuộc tính | `feature` |
| --- | --- | --- | --- |
| `st7735` / `st7789` / `ili9341` | `vcc`, `gnd` (nguồn); `sck`, `mosi` (bus); `miso` (tùy chọn, chỉ ILI9341, dùng đọc ID); `cs`, `dc` (GPIO, bắt buộc); `rst` (GPIO, tùy chọn; không nối thì coi như kéo lên); `bl` (đèn nền: nối GPIO thì đọc mức/PWM, nối lưới `3V3`/`5V` thì luôn sáng) | `st7789.variant` (enum) | `"tft"` |
| `xpt2046` | `vcc`, `gnd`; `sck`, `mosi`, `miso` (bus, nhãn `T_CLK`/`T_DIN`/`T_DO`); `cs` (GPIO); `irq` (GPIO vào, tùy chọn, mức thấp khi đang chạm) | `swap_xy`, `invert_x`, `invert_y` (bool, mặc định theo module ILI9341 2,8 inch phổ biến) **[hỏi Gemini: cần không, hay để code tự hiệu chỉnh?]** | `"xpt2046"` |

- **Trường chung:** `category` `"display"` cho TFT, `"input"` cho XPT2046; `shape: "spi"`; key `spi.tft` / `spi.xpt2046`; `max: 1`.
- **`vhal.json`:** mở rộng khối `spi` của 42.3, không đổi khóa cũ:
  ```json
  "spi": {"sck": "PA5", "miso": "PA6", "mosi": "PA7",
          "tft": {"type": "ili9341", "cs": "PB6", "dc": "PA8", "rst": "PA9", "bl": "PC7"},
          "xpt2046": {"cs": "PB5", "irq": "PB4"}}
  ```
  - `tft.type` bắt buộc.
  - `tft.variant` chỉ có với `st7789`.
  - `rst`, `bl`, `irq`: vắng thì không nối (`bl` vắng = nối lưới nguồn, luôn sáng).
  - Dự án không có các part này **không ghi** `tft`/`xpt2046`. Dự án v9 mở/lưu lại giống hệt từng byte.
- **Wiring đã resolve:** thêm `"tft": {...} | null`, `"xpt2046": {...} | null` vào `spi`. `bl_mode` là `"gpio"`, `"rail"` hoặc `"none"`.
- **Lỗi đấu dây** (có `code`, như 42.3):
  - `spi_pin_role`, `spi_bus_mismatch`, `spi_cs_shared` dùng như cũ, áp cho mọi thiết bị trên bus;
  - mới `tft_dc_missing`: chưa nối DC;
  - mới `tft_pin_shared`: DC/RST/BL trùng chân bus hoặc CS.
- **`elec`:**
  - **TFT:** VCC 3,3–5 V (module có LDO), mức logic 3,3 V.
    - Board AVR (chân ra 5 V) lái thẳng SCK/MOSI/CS/DC → cảnh báo H1 `tft_5v_logic` (module thật thường chạy được nhưng vượt định mức; khuyên dùng điện trở chia áp hoặc module có bộ chuyển mức) **[hỏi: chặn hay chỉ cảnh báo]**.
    - Dòng ≈ 5 mA logic + đèn nền 20–60 mA. Đèn nền lái thẳng từ GPIO → luật có sẵn `pin_ma`.
  - **XPT2046:** 2,7–5,25 V, ≈ 0,3 mA. DOUT ra mức VCC → luật `overvolt_pin` như MCP3008.

### 43.3 Mô hình bộ điều khiển (Claude)
- **Chung cho 3 chip** (datasheet Sitronix ST7735S, ST7789VW, Ilitek ILI9341):
  - **DC:** DC thấp = byte lệnh, DC cao = tham số/dữ liệu. Mức DC đọc tại thời điểm từng byte đi qua (lấy từ mức GPIO, như CS).
  - **Lệnh hỗ trợ:**

    | Lệnh | Tên | Ghi chú |
    | --- | --- | --- |
    | `0x01` | SWRESET | |
    | `0x11` / `0x10` | SLPOUT / SLPIN | |
    | `0x29` / `0x28` | DISPON / DISPOFF | |
    | `0x21` / `0x20` | INVON / INVOFF | |
    | `0x2A` | CASET | |
    | `0x2B` | RASET | |
    | `0x2C` | RAMWR | ghi tiếp, tự xuống dòng trong cửa sổ |
    | `0x3C` | RAMWRC | |
    | `0x36` | MADCTL | MY, MX, MV, ML, BGR, MH |
    | `0x3A` | COLMOD | 16 bit 565; 18 bit 666 (3 byte/điểm) |
    | `0x04` / `0x09` / `0xD3` | đọc ID / trạng thái | `0xD3` chỉ ILI9341; trả ID thật của chip qua MISO |
    | `0x13` / `0x12` | NORON / PTLON | |
    | `0x26` | GAMSET | |

  - Lệnh khác (gamma `0xE0`/`0xE1`, nguồn `0xC0`–`0xC5`, khung `0xB1`–`0xB4`, ...): nhận tham số rồi bỏ qua, không cảnh báo (thư viện gửi rất nhiều).
- **Trạng thái bật nguồn / RST:** sleep in, display off, MADCTL 0, COLMOD theo chip, GRAM ngẫu nhiên → mô hình dùng **đen**.
  - Cạnh xuống RST (≥ 10 µs) = reset phần cứng.
  - Gửi RAMWR khi đang sleep → dữ liệu vẫn vào GRAM, ảnh hiện ra khi SLPOUT + DISPON (đúng chip).
- **Ảnh hiển thị:**
  - khung ảnh RGB565 kích thước tấm nền (`w × h` theo chiều dọc gốc của panel), suy từ GRAM qua MADCTL;
  - DISPOFF/sleep → hiện đen;
  - INVON → đảo bit;
  - BGR → đổi R/B;
  - đèn nền tắt → UI làm tối (runtime báo `bl` 0..255).
- **Offset cửa sổ theo `variant`:** GRAM ST7789 là 240 × 320. Nếu thư viện quên offset thì ảnh lệch, đúng như phần cứng thật.
  - `240x240`: hàng 0..239, cột 0..239.
  - `135x240`: cột 52..186, hàng 40..279.
  - ST7735 1,8 inch "tab đen/đỏ": offset 0 (khớp `INITR_BLACKTAB` của Adafruit) **[hỏi: hỗ trợ tab xanh offset 2/1/3?]**.
- **Tốc độ:**
  - Không cảnh báo `[spi_speed]` cho TFT dưới 80 MHz. Datasheet ghi chu kỳ ghi 66 ns (ST7789) / 100 ns (ILI9341), nhưng module chạy 40 MHz là phổ biến.
  - Thời gian truyền vẫn tính theo `hz` (42.4). Vì thế `fillScreen` 320 × 240 ở 8 MHz mất ≈ 154 ms giờ ảo, giống máy thật.
- **XPT2046** (datasheet TI SBAS125):
  - Khung điều khiển 8 bit: S (start, bit 7), A2–A0, MODE (12/8 bit), SER/DFR, PD1–PD0. Đọc 12 bit MSB trước, bắt đầu ở cạnh SCK thứ 9 (lệch 1 bit như MCP3008). Mô hình làm theo bit như 42.4.
  - Kênh: X+ (`0xD0`), Y+ (`0x90`), Z1 (`0xB0`), Z2 (`0xC0`), nhiệt độ/pin trả giá trị cố định hợp lý.
  - **Ánh xạ chạm → số thô:**
    - `raw_x = 200 + x × 3700 / (w − 1)`, `raw_y = 200 + y × 3700 / (h − 1)` theo **tọa độ panel gốc** (chưa xoay);
    - không chạm → X/Y trả 0, Z1 = 0;
    - chạm → Z1 ≈ 400, Z2 ≈ 3500 (áp lực ≈ ngưỡng mặc định của `XPT2046_Touchscreen`).
    - Ghi rõ hằng số trong thẻ thông tin để học viên tự hiệu chỉnh `map()`.
  - IRQ = 0 khi đang chạm và PD bật ngắt (PD1:PD0 = 00), theo datasheet.

### 43.4 Tin ra / tin vào và giới hạn băng thông
- **Tin ra (runtime → bridge → UI):**
  ```json
  {"type": "tft", "w": 240, "h": 320, "fmt": "rgb565",
   "rects": [{"x": 0, "y": 0, "w": 240, "h": 40, "data": "<base64, little-endian u16>"}],
   "on": true, "bl": 255, "ts": 1200}
  ```
  - Runtime giữ khung ảnh (sau MADCTL), đánh dấu vùng bẩn và phát **gộp**: tối đa 30 tin/giây theo **giờ thật** (khác `max7219` không giới hạn).
    - Vùng bẩn > 50 % khung → gửi cả khung (`rects` một phần tử phủ toàn màn).
    - Đổi `on`/`bl`/INV/MADCTL mà không đổi pixel → tin có `rects: []`.
  - Kích thước tối đa: 240 × 320 × 2 = 150 KB thô ≈ 200 KB base64 mỗi khung đầy. Giới hạn bảo vệ ở bridge (43.5).
  - **Bước chấm:** runtime giữ khung mới nhất để `expect.tft` đọc, không qua giới hạn.
- **Tin vào (UI → bridge → runtime):** `{"type": "touch", "node"?, "x": 0..w−1, "y": 0..h−1, "pressed": true|false}` theo tọa độ panel gốc.
  - UI tự đổi từ chỗ click trên ảnh đã xoay.
  - Kiểm như 32.4: số nguyên thật, ngoài miền → bỏ cả tin.
  - Không có XPT2046 → bỏ tin (như DS18B20 35.3).
  - Không cache khi Stop: chạm là sự kiện tức thời. Run mới → thả chạm.
- **Bus log:** dùng nguyên `spi_log` P4.0. Một lần ghi pixel lớn = một mục, `tx` cắt 64 byte + `len`.
  - Thêm trường tùy chọn `"dc": "cmd" | "data" | "mixed"` cho mục của TFT. UI hiện thêm vào cột Thiết bị (ví dụ `ili9341 · cmd 2A`) **[hỏi Gemini: cột riêng hay ghép]**.

### 43.5 Bridge (Codex)
- Allowlist `touch` + validator, chuyển theo `node`. Run mới → gửi `pressed: false`.
- **Đường `tft`:**
  - kiểm schema (`w`/`h` khớp wiring, rect nằm trong khung, độ dài base64 đúng `w × h × 2`);
  - giữ **bản sao khung ảnh** phía bridge, áp từng rect;
  - giới hạn ra browser **20 khung/giây**: gộp các rect trong khoảng chờ thành hình chữ nhật bao (lấy từ bản sao);
  - snapshot cả khung khi kết nối lại;
  - Stop giữ ảnh cuối, Run mới → đen (như MAX7219 42.5).
- **Bước chấm:**
  - `expect.tft`: `{"px": [[x, y, "f800"], ...]}` so pixel RGB565 chính xác, hoặc `{"region": [x, y, w, h], "color": "001f"}` mọi pixel vùng đó đúng một màu;
  - `steps` có `{"touch": {"x": 100, "y": 150, "pressed": true}}`;
  - chưa có khung → chưa đạt.

### 43.6 Engine
- **Mô phỏng nhanh:** mọi họ board.
  - Khung ảnh giữ trong runtime (≤ 150 KB/node).
  - Hiệu năng: `vhal_spi_xfer` nhận cả bộ đệm, đi một lần qua mô hình. Mục tiêu `fillScreen` 240 × 320 ≤ 5 ms giờ thật trên máy dev.
- **Renode (STM32 có platform):** mô hình C# giữ GRAM; host lấy vùng bẩn qua hàm `TakeRects()` mỗi lần drain (như `TakeFrame()` của 42.10).
  - H7 vẫn loại (SPI v2).
- **QEMU (ESP32) [hỏi chủ dự án]:**
  - Giữ GRAM 150 KB trong RAM ESP32 của agent thì chiếm chỗ heap của sketch. ESP32-C3/S3 không có PSRAM trên QEMU.
  - **Đề xuất P4a:** QEMU chỉ hỗ trợ ST7735 (40 KB) và XPT2046; ILI9341/ST7789 trên QEMU công bố `reason` "để P4a.1". Phương án khác: chuyển luồng byte SPI về host qua vòng `spl` và dựng ảnh ở host, nhưng tốn băng thông gdbstub.
- **features:** thêm `"tft"`, `"xpt2046"` (danh sách loại TFT hỗ trợ theo engine nằm trong `reason` nếu thiếu).

### 43.7 Thư viện Arduino **[hỏi chủ dự án: cần tải]**
- **Đã có offline:**
  - Adafruit GFX (gồm `Adafruit_SPITFT`) + BusIO trong `C:\vhal-tools\arduino-libs`.
- **Cần tải** (nhỏ, giấy phép BSD/MIT, cài vào `C:\vhal-tools\arduino-libs`):
  - `Adafruit_ST7735_and_ST7789_Library`;
  - `Adafruit_ILI9341`;
  - `XPT2046_Touchscreen` (Paul Stoffregen).
- **Chưa duyệt tải thì:**
  - P4a chỉ có ví dụ HAL / IDF / Pico SDK / Arduino `SPI.h` gửi lệnh thô;
  - thẻ thông tin ghi "thư viện Adafruit chưa có trong bản offline".
- **Rủi ro:** `Adafruit_SPITFT` có đường ghi nhanh chạm thẳng thanh ghi (AVR `SPDR`, ESP32 `spiWriteBytes`...). Shim phải đi đúng đường `SPI.transfer`/`transferBytes`, hoặc định nghĩa macro chọn đường chung. Claude kiểm khi có thư viện.

### 43.8 Ví dụ, bài sai và kiểm (Claude)
- **Ví dụ `18_p4a_tft_touch`** (ILI9341 + XPT2046; F446 HAL, ESP32 Arduino, Pico SDK, Uno R3 dùng ST7735 vì RAM 2 KB):
  - xóa nền xanh dương;
  - vẽ 4 ô màu;
  - chạm vào ô nào thì ô đó đổi trắng và Serial in `TOUCH x=… y=… box=2`.
- **Bài sai:**
  - quên SLPOUT/DISPON (màn đen);
  - đảo DC (ảnh rác, log cho thấy byte lệnh có `dc: data`);
  - quên offset ST7789 `135x240` (ảnh lệch);
  - đọc XPT2046 thiếu start bit (đọc 0).
- **Kiểm:**
  - `test_vhal.c` (`tft_xpt2046`): MADCTL 8 hướng, COLMOD 16/18 bit, cửa sổ + tự xuống dòng, offset variant, INV/BGR, sleep/display;
  - `check_project`: `t_p4a`, `t_p4a_native`;
  - `check_emu --only p4a`.

### 43.9 UI (Gemini)
- **2D:** thẻ module đúng tỷ lệ, màn vẽ bằng `<canvas>` (`ImageData` từ RGB565). Áp rect từng phần, không vẽ lại cả khung. Đèn nền tắt → lớp tối 85 %.
- **3D:** `CanvasTexture` dùng chung canvas, `needsUpdate` khi có rect.
- **Chạm:** nhấn/kéo/nhả chuột trên màn 2D hoặc 3D (raycast lên mặt màn) → tin `touch`, kéo ≤ 1 tin/30 ms; nhả hoặc rời màn → `pressed: false`. Hiện chấm vị trí chạm.
- **Inspector:**
  - `variant` của ST7789;
  - chân DC/RST/BL;
  - nhãn `PA8 · DC · ili9341`.
- **Hook:**
  - `window.__vhalScene3d.tftPixel(instId, x, y)` → `"rrggbb"` (từ RGB565);
  - `tftInfo(instId)` → `{w, h, on, bl, frames}`;
  - DOM `canvas[data-tft-inst]`.
- **Thẻ thông tin:**
  - DC, MADCTL/xoay, RGB565, offset variant;
  - XPT2046: lệnh `0xD0`/`0x90`, hằng số hiệu chỉnh 200..3900, IRQ.
- **Test** `web-ui/tests/test_p4a_tft.py`.

### 43.10 Tiêu chí đóng P4a
1. Ví dụ 18 chạy đúng ở Mô phỏng nhanh mọi họ board có ví dụ, Renode F446, QEMU (theo phương án 43.6 được duyệt).
2. Mô hình đúng MADCTL/COLMOD/cửa sổ/offset/sleep/INV; XPT2046 đọc đúng tọa độ và IRQ; bài sai báo đúng.
3. Chạm bằng chuột thật trên 2D và 3D ra đúng ô.
4. Tab Bus hiện lệnh TFT. Lưu/mở giữ đấu dây. Dự án v9 giống hệt từng byte.
5. `p4a_accept_final.py` đạt; hồi quy toàn bộ xanh.
6. Băng thông: Run ví dụ vẽ liên tục 60 s không làm UI trễ quá 100 ms khi click. Bridge không giữ quá 2 khung trong hàng đợi mỗi client.

### 43.11 Bản v2 sau góp ý (05/12/2026) — mục này **thắng** các mục 43.1–43.10 khi khác nhau
Góp ý: `bridge/REVIEW_P4A_CONTRACT.md` (Codex), `web-ui/REVIEW_P4A_CONTRACT.md` (Gemini).

**Chủ dự án duyệt (05/12/2026):**
- **Thư viện (43.7):** đã tải vào `C:hal-toolsrduino-libs` (git clone đúng tag): `Adafruit-ST7735-Library` 1.12.0 (ST7735 + ST7789), `Adafruit_ILI9341` 1.7.1, `XPT2046_Touchscreen` v1.4. Ví dụ Arduino dùng các thư viện này; HAL/IDF/Pico SDK dùng lệnh thô.
- **QEMU (43.6): làm cả ba màn** (ST7735, ST7789, ILI9341) + XPT2046 trên ESP32 Arduino + IDF; bỏ phương án "P4a.1".
  - Claude chọn cách hiện thực (giữ GRAM trong agent, hoặc chuyển luồng byte SPI về host và dựng ảnh ở host) và ghi vào ghi chú hiện thực.
  - Board nào thật sự không đủ RAM (S3/C3) thì `features` của board đó thiếu chip tương ứng và có `reason`.

**Danh mục:**
- `feature` **riêng từng chip**: `"st7735"`, `"st7789"`, `"ili9341"`, `"xpt2046"`, thay cho `"tft"` chung. Lý do: engine hỗ trợ một phần (ví dụ QEMU chỉ ST7735) thì UI/bộ chấm đọc thẳng `features`, không cần `reason` dạng chữ.
- Ba part TFT dùng chung slot `spi.tft` và giới hạn `max: 1` theo nhóm. Danh mục thêm trường `"slot_key": "tft"` (UI đếm theo `slot_key` nếu có, nếu không theo `type`). MAX7219/MCP3008/XPT2046 không có trường này.
- **`bl`:** một ô chọn duy nhất. `vhal.json` `tft.bl` nhận tên chân GPIO **hoặc** `"3V3"`/`"5V"`.
  - Vắng → coi như nối nguồn, luôn sáng (`bl` 255), để người mới không gặp màn đen khó hiểu.
  - Wiring đã resolve: `bl_mode` chỉ còn `"gpio"` hoặc `"rail"`.
- **XPT2046:** không có thuộc tính `swap_xy`/`invert_*`; code tự hiệu chỉnh bằng `map()`. Chỉ nhận tin `touch` khi cùng node có một TFT (kích thước lấy từ TFT). XPT2046 đứng riêng → cảnh báo đấu dây `xpt2046_no_tft`.
- **ST7735:** chỉ "tab đen/đỏ" offset 0 ở P4a; ghi rõ trong thẻ thông tin.
- **Lỗi đấu dây mới:** `tft_dc_missing` (`slot: "spi.tft"`, `role: "dc"`), `tft_pin_shared` (`slot: "spi.tft"`, `role` = chân bị trùng).
- **AVR 5 V lái TFT** (`tft_5v_logic`): **chỉ cảnh báo H1** (Codex + Gemini cùng đề xuất; ví dụ 18 chạy trên Uno). Chủ dự án có thể đổi.

**Tin `tft`:**
- Pixel là **ảnh panel sau biến đổi** (MADCTL/BGR/INV/sleep/DISPOFF đã áp); bridge/UI chỉ chép rect.
  - Đổi INV/BGR/MADCTL/SLPIN/SLPOUT/DISPON/DISPOFF → runtime gửi **rect toàn màn**.
  - `rects: []` chỉ hợp lệ khi riêng `bl` đổi.
  - `bl` không nhân vào pixel và không ảnh hưởng `expect.tft`.
- **Schema chặt:**
  - `w`/`h` khớp wiring; `fmt: "rgb565"`; `on` bool; `bl` 0..255; `ts` ms mô phỏng (không dùng để giới hạn hay phân biệt Run);
  - rect nằm trong khung, `w`/`h` > 0;
  - `data` base64 chuẩn có padding, giải mã đúng `rect.w × rect.h × 2` byte, little-endian (`0xf800` → `00 f8`), theo hàng từ trên xuống;
  - tối đa 64 rect/tin, tổng byte pixel ≤ `w × h × 2`, dòng JSON ≤ 256 KiB;
  - rect chồng nhau thì rect sau thắng;
  - kiểm cả tin trước khi áp: sai → bỏ cả tin.
- Bridge thêm `node` (như mọi tin theo node).
- **Đầu mỗi Run** runtime gửi một khung đầy đủ.
- **Mất đồng bộ:** bridge bỏ một tin sai → đánh dấu node mất đồng bộ, bỏ mọi delta, gửi runtime tin vào nội bộ `{"type": "tft_resync"}`. Runtime trả khung đầy đủ ngay ở lần drain kế. UI không thấy tin này.
- **Hàng đợi client:** **không** gộp `tft` theo kiểu "giữ tin mới nhất". Mỗi `(client, node)` tối đa một tin đang gửi + một tin chờ; khi phải thay tin chờ thì thay bằng **snapshot đầy đủ bất biến** chụp từ bản sao. Batch gửi không được giữ tin TFT cũ quá một vòng.
- **Kết nối lại:** `status` của node → một tin `tft` toàn màn → delta tiếp theo. Chụp snapshot và đăng ký client không có `await` xen giữa.
- **Stop:** áp xong mọi tin đã nhận, phát đợt cuối còn chờ trước `status: stopped`, rồi giữ ảnh.
- **UI:** RGB565 → RGB888 bằng lặp bit (`r8 = (r5 << 3) | (r5 >> 2)`, tương tự G6/B5); độ sáng hiển thị `0.15 + 0.85 × bl/255`.

**Chấm `expect.tft`:**
- Ở mỗi điểm đồng bộ của bước chấm, runtime/host emulator **phát khung toàn màn mới nhất trước phản hồi đồng bộ** (không qua giới hạn 30 tin/giây). Bộ chấm áp khung đó rồi mới so.
- Cùng ngữ nghĩa cho native, Renode, QEMU. Khung đen do bridge tự dựng không tính là bằng chứng.
- Chưa hỗ trợ `initial.touch`.
- Mỗi test bắt đầu ở trạng thái thả.

**Tin `touch`:**
- `pressed: true` (lúc nhấn) và mọi `pressed: false` gửi **ngay**, không qua giới hạn 30 ms. Chỉ tin di chuyển khi kéo bị giới hạn.
- **Một người chạm/node.** Bridge nhớ client đang giữ chạm; client đó mất kết nối thì bridge tự gửi `pressed: false`.
- UI quy đổi tọa độ chạm theo góc xoay của thẻ (`inst.rot`) hoặc UV 3D về tọa độ panel gốc. **Không** đảo theo MADCTL: tấm cảm ứng gắn cố định với kính, không đổi theo hướng vẽ.
- Chạm chỉ khi node có XPT2046 và đang chạy. Kéo viền PCB vẫn là kéo thẻ / xoay camera như cũ.

**Tab Bus:** trường `dc` ghép vào cột Thiết bị (ví dụ `ili9341 · CMD 2A` / `DATA` / `MIX`), giữ nguyên 7 cột của P4.0. `to` là tên chip cụ thể.

**Hook:**
- thêm `window.__vhalScene3d.tftScreenPos(instId, x, y)` → `{x, y, visible}` tọa độ viewport của pixel `(x, y)`, chạy cả 2D và 3D, dùng cho test chuột thật;
- `tftPixel` trả màu chưa áp `bl`;
- `canvas[data-tft-inst]` (kèm `data-tft-w`/`-h`/`-type`) luôn có trong DOM.

**Tiêu chí 43.10.6 (đo được):** 1 client, 1 node, ILI9341 240×320, Mô phỏng nhanh, firmware vẽ toàn màn liên tục 60 s.
- Từ click chuột đến tin `touch` tới runtime ≤ 100 ms (đo bằng `ts` của dòng Serial).
- Hàng đợi client không tăng theo thời gian.
- Stop trong lúc tải: ảnh cuối của client đang mở khớp snapshot khi mở lại.
