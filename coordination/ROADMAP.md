# Lộ trình: test code STM32 / ESP32 không cần mạch thật

Mục tiêu người dùng: viết code cho **NUCLEO-F446RE / NUCLEO-F411RE** và **ESP32 (Arduino + ESP-IDF)**, rồi test được trên PC mà không cần board.

Hai tầng mô phỏng bổ sung cho nhau:

| Tầng | Chạy cái gì | Ưu | Nhược | Giai đoạn |
| :--- | :--- | :--- | :--- | :--- |
| **API-level (host)** | Code người dùng được biên dịch native, gọi API giả (HAL/Arduino/IDF) nối vào `vhal` | Nhanh, debug dễ, chạy được ngay | Không có thanh ghi thật, không đo timing thật | B, A, C |
| **Firmware thật (emulator)** | File `.elf`/`.bin` build cho chip thật, chạy trong Renode (STM32) / QEMU-Espressif (ESP32) | Đúng tới mức lệnh và thanh ghi | Nặng, mức hỗ trợ ngoại vi tùy emulator | D |

Thứ tự đã chốt: **B → A → C → D**. Mỗi giai đoạn đóng bằng review của điều phối trước khi qua giai đoạn sau.

---

## Giai đoạn B — Board profile và API giống thật ✅ (đóng 2026-11-19)
- **Mục tiêu:** dán được code CubeMX `main.c` (bản HAL), sketch Arduino-ESP32, hoặc `app_main()` của ESP-IDF vào editor, bấm Run là chạy được trên board ảo.
- **Hợp đồng:** `PROJECT_SPEC.md` mục 9.

| Ai | Việc |
| :--- | :--- |
| Claude (`c-runtime/`) | `boards/boards.json` (nguồn sự thật về chân và cách build); shim STM32F4 HAL; shim ESP-IDF (GPIO / LEDC / ADC / UART / log / FreeRTOS task-queue-semaphore); shim Arduino-ESP32 (C++: `pinMode`, `Serial`, `String`, `ledc*`...); handshake `sync`; `vhal` an toàn đa luồng; ví dụ mẫu cho mỗi board; test |
| Codex (`bridge/`) | Build dựa trên `boards.json` (C/C++, `-include`, define); tham số `board` cho `/api/run`; `GET /api/boards`; liệt kê ví dụ theo board; gửi `sync` sau replay |
| Gemini (`web-ui/`) | Bộ chọn board; nhãn chân thật (VD `PA5 · LD2`, `GPIO2`); lọc ví dụ theo board; nhớ board đã chọn |

**Tiêu chí đóng:**
- Mỗi profile có ít nhất 2 ví dụ chạy đúng trên UI thật.
- Code CubeMX mẫu (gồm `SystemClock_Config`, `MX_GPIO_Init`, `MX_USART2_UART_Init`) biên dịch không cần sửa.
- Test của cả 3 module đều xanh.

## Giai đoạn A — Chấm bài / test tự động ✅ (đóng 2026-11-19)
- **Hợp đồng:** `PROJECT_SPEC.md` mục 10.

| Ai | Việc | Trạng thái |
| :--- | :--- | :--- |
| Claude (`c-runtime/`) | Đồng hồ ảo (`VHAL_CLOCK=virtual`, `run` / `time`); 4 lab × 5 board (đề, kịch bản, lời giải, code mẫu, bài sai); bộ chấm tham chiếu `check_labs.py`; dữ liệu mẫu `coordination/samples/` | ✅ |
| Codex (`bridge/`) | Cache build runtime; `bridge/grade.py` + CLI; `GET /api/labs`, `POST /api/grade` | `BRIEF_A_CODEX.md` |
| Gemini (`web-ui/`) | Panel "Bài tập" (đề Markdown, code mẫu), nút "Chấm bài", hiển thị báo cáo | `BRIEF_A_GEMINI.md` |

**Quyết định thiết kế:** chọn đồng hồ ảo kiểu mô phỏng sự kiện rời rạc thay vì thời gian thực có dung sai.
- Kết quả chấm **tất định** trên mọi máy.
- Chạy nhanh hơn thời gian thực: ~10 s ảo chỉ mất vài giây thật.
- Đo được chu kỳ, chống dội và độ trễ tới từng ms.

**Tiêu chí đóng:**
- Lời giải tham chiếu của mọi lab × board đạt điểm tối đa qua **bridge**, và bài sai bị bắt đúng test.
- UI chấm được bài thật và hiển thị báo cáo.
- Chấm bài không ảnh hưởng firmware đang chạy tương tác.
- Test của cả 3 module đều xanh.

## Giai đoạn C — Ngoại vi nâng cao ✅ (đóng 2026-11-19)
- **Hợp đồng:** `PROJECT_SPEC.md` mục 11.

| Ai | Việc | Trạng thái |
| :--- | :--- | :--- |
| Claude (`c-runtime/`) | Ngắt timer (TIM/SysTick, esp_timer/gptimer/xTimer, hw_timer core 2.x+3.x, `vhal_timer_*`); I2C + SSD1306 + LM75 (HAL, `Wire`, IDF driver cũ + mới); TM1637; buzzer; thanh ghi STM32 (bắt từng lệnh); ưu tiên ISR + bộ phá kẹt cho đồng hồ ảo; 7 ví dụ; `lab05_thermo_alarm` | ✅ |
| Codex (`bridge/`) | Input `temp` + replay; điều kiện chấm `tone` / `seg7`, bước `temp`; thử lại khi exe bị khóa; ngữ nghĩa "treo" mới | ✅ |
| Gemini (`web-ui/`) | LED 7 đoạn, buzzer (WebAudio, mặc định tắt tiếng), thanh nhiệt độ, nhãn I2C | ✅ |

- **Tiêu chí đóng:**
  - Ví dụ nhiệt kế của mọi board chạy đúng trên UI thật (kéo nhiệt độ → LED 7 đoạn + buzzer).
  - `lab05` chấm qua bridge khớp tham chiếu.
  - Test của cả 3 module đều xanh.
- **Để sau:** LED RGB, cảm biến IMU; thanh ghi TIM / USART / ADC / EXTI; thư viện dựng sẵn (Adafruit_SSD1306, TM1637Display).

## Giai đoạn D — Chạy firmware thật ✅ (đóng 2026-11-19; hợp đồng: PROJECT_SPEC mục 12)
- **D0 — Spike khả thi: XONG (2026-11-19).**
  - Renode 1.17 chạy ELF NUCLEO-F446RE/F411RE trên Windows: UART, GPIO, EXTI, ADC, PWM (đọc thanh ghi TIM), I2C đều lấy được.
  - QEMU-Espressif 9.2 chạy firmware ESP32 thật (Arduino + ESP-IDF): UART tốt. Model GPIO chỉ là vỏ, không có ADC → giải bằng agent link kèm firmware (12.5).
- **Toolchain đã cài** (người dùng duyệt): arm-none-eabi-gcc (MSYS2), Renode portable, CMSIS/HAL F4, QEMU-Espressif, arduino-cli + core ESP32 4.0. Đã dọn, tổng còn ~3,3 GB.
- **Claude — xong:** `c-runtime/emu/` (build, runner, pool, api), `c-runtime/targets/`, `check_emu.py`.
- **Codex — xong:** `engine` trong `/api/run` + `/api/grade`, pool Renode, `/api/boards.emulator`, Job Object dọn tiến trình.
- **Gemini — xong:** công tắc "Mô phỏng nhanh / Firmware thật", trạng thái chờ, nhãn Renode/QEMU, làm mờ linh kiện chưa hỗ trợ.
- **Tiêu chí đóng:**
  - Ví dụ của 4 board STM32/ESP32 chạy được ở chế độ firmware thật trên UI thật.
  - lab05 chấm bằng Renode qua bridge: 10/10, mutant trượt đúng test như native.
  - Stop/Run liên tục không bỏ lại `renode.exe` / `qemu-system-xtensa.exe`.
  - Test của cả 3 module đều xanh; native không hồi quy.
- **Đã biết / để sau:**
  - QEMU: chưa có I2C (OLED, LM75), TM1637, đồng hồ ảo → không chấm bài ESP32 bằng emulator. *(E1.3: đã có I2C, TM1637, DHT, HC-SR04; vẫn chưa có đồng hồ ảo.)*
  - Renode: CPU ảo 20 MIPS (delay bằng vòng lặp rỗng chậm hơn chip thật); USART không mô phỏng baud.
  - Code ESP32 ghi thẳng thanh ghi GPIO không được agent thấy.

## Giai đoạn E1 — Dự án thật: nhiều file, đấu dây, linh kiện và thư viện mới (hợp đồng: PROJECT_SPEC mục 13)
Người dùng chốt (2026-11-19): chân cấu hình được; thêm đủ LCD 1602, DHT11/22, servo, HC-SR04, LED RGB; thư viện Arduino chạy cả ở Firmware thật.

| Bước | Claude (`c-runtime/`) | Codex (`bridge/`) | Gemini (`web-ui/`) |
| :--- | :--- | :--- | :--- |
| **E1.1** dự án + đấu dây | ✅ `project/project.py`; `boards.json` có `pins` / `wiring`; shim native + Renode + QEMU đọc đấu dây; HAL thêm UART/ADC/I2C ngắt+DMA, SPI, IRQ handler; 2 dự án mẫu; `check_project.py` | `files`, `/api/project/analyze`, build theo plan, `plan.env` (`BRIEF_E1_CODEX.md` phần 1) | Cây file, mở thư mục/zip, bảng đấu dây, board ảo động (`BRIEF_E1_GEMINI.md` phần 1) |
| **E1.2** linh kiện mới | ✅ LCD 1602, DHT, servo, HC-SR04, RGB ở native (mô hình C dùng chung `vhal_devices.c`); Renode: LCD, servo, RGB; `lab06_lcd_dht` (4 board; Arduino ở E1.3). QEMU: làm cùng E1.3 | input `dht` / `distance`, bước/điều kiện chấm mới | Vẽ LCD, servo, RGB; thanh trượt DHT / HC-SR04 |
| **E1.3** thư viện Arduino | ✅ Adafruit SSD1306/GFX, LiquidCrystal_I2C, TM1637Display, DHT, ESP32Servo (native + QEMU); QEMU: I2C, TM1637, DHT, HC-SR04 (giờ ảo trong giao dịch), servo/RGB | unit thư viện `-w`, cache object | QEMU không còn làm mờ OLED/LCD/7 đoạn/DHT/HC-SR04 |

- **Tiêu chí đóng:**
  - Dự án CubeMX ví dụ và sketch nhiều file chạy đúng trên UI thật, ở cả Mô phỏng nhanh lẫn Firmware thật, theo đấu dây trong `vhal.json`.
  - Kéo-thả thư mục CubeMX thật (có `Drivers/`) → nhận đúng board, không đọc `Drivers/`.
  - Mỗi linh kiện mới có ít nhất một ví dụ chạy trên UI thật; `lab06_lcd_dht` chấm qua bridge khớp tham chiếu.
  - Sketch dùng các thư viện ở 13.7 chạy được ở Mô phỏng nhanh và QEMU.
  - Test của cả 3 module đều xanh; giai đoạn A–D không hồi quy.
- ✅ **Đóng 2026-11-20**: mọi tiêu chí kiểm bằng `ui_check.py` (8 ca E1 với bridge thật) + bridge pytest 269/269 + runtime xanh. Tiêu chí "kéo-thả thư mục" được kiểm qua đường mở `.zip` có `Drivers/` (cùng bộ lọc bỏ qua; CDP không giả lập được kéo-thả thư mục). Việc tồn đọng ghi ở STATUS.
- **Giới hạn còn lại:** Renode chưa có DHT / HC-SR04 (chưa chấm lab06 ở Firmware thật trên STM32); QEMU chưa có đồng hồ ảo (chưa chấm bài ESP32 trên emulator).

## Giai đoạn E2 — DHT + HC-SR04 trên Renode ✅ (đóng 2026-11-21)
Người dùng chọn làm phần nhẹ trước (so với đồng hồ ảo cho QEMU). Mục tiêu: `lab06_lcd_dht` chấm được ở Firmware thật trên 2 board Nucleo.

| Việc | Claude (`c-runtime/`) | Codex (`bridge/`) | Gemini (`web-ui/`) |
| :--- | :--- | :--- | :--- |
| Chính | Mô hình DHT11/22 + HC-SR04 mức chân trong Renode, theo µs ảo (tất định); `features` Renode thêm `dht`, `hcsr04`; ví dụ + lab06 trên Renode | — (tự động theo `features` / `requires`) | — (tự động theo `features`) |
| Phụ | — | `BRIEF_E2_CODEX.md`: lập plan một lần + không chặn event loop; test lab06 trên Renode (tự bật khi có `dht`) | `BRIEF_E2_GEMINI.md`: lab card cho biết chấm được ở chế độ nào |

- **Tiêu chí đóng:**
  - `nucleo_f446re/05_lcd_dht_sr04.c` và bản F411 trên Renode: LCD hiện đúng số đo DHT/HC-SR04 do UI gửi, kéo thanh trượt thì đổi theo.
  - Chấm `lab06_lcd_dht` lời giải Nucleo trên Renode: 10/10, từng test khớp native. Tất định: 3 lần liền cùng kết quả.
  - Test của cả 3 module xanh; E1 không hồi quy.
- ✅ **Đóng 2026-11-21**: `ui_check.py` 58/58 (3 ca E2 với bridge thật: ví dụ 05 trên Renode F446/F411 đổi theo thanh trượt; chấm lab06 trên Renode qua UI 10/10); chấm lab06 qua `grade_code` trên Renode 3 lần mỗi board, khớp native, tất định; `pytest bridge/tests` 283/283; `check_emu` 27/27; `check_boards` 56/56.
- **Giới hạn còn lại:** QEMU chưa có đồng hồ ảo, nên chưa chấm bài ESP32 trên emulator. Đây là ứng viên cho giai đoạn sau.

## Giai đoạn E3 — Chấm bài ESP32 trên QEMU + tiến độ chấm ✅ (đóng 2026-11-21; hợp đồng: PROJECT_SPEC mục 14)
Người dùng chọn đồng hồ ảo cho QEMU làm tiếp, và muốn Codex + Gemini làm trước, Claude làm runtime sau.

| Việc | Claude (`c-runtime/`) | Codex (`bridge/`) | Gemini (`web-ui/`) |
| :--- | :--- | :--- | :--- |
| Làm trước | — (chờ) | `BRIEF_E3_CODEX.md`: `grade_id`, `grade_progress` trên `/ws`, `/api/grade/cancel`; kiểm đường chấm QEMU bằng runner giả; test live 6 lab × 2 board ESP32 tự bật khi có `virtual_clock` | `BRIEF_E3_GEMINI.md`: tiến độ chấm, nút Hủy; test QEMU tự bật |
| Làm sau | Runner QEMU nói giao thức 10.2 (đồng hồ ảo tất định); `features` QEMU thêm `virtual_clock` | — (tự động) | — (tự động) |

- **Tiêu chí đóng:**
  - Lời giải 6 lab chấm trên QEMU ở `esp32_arduino` và `esp32_idf`: điểm tối đa, từng test khớp native. Tất định: 3 lần liền cùng kết quả.
  - Bài sai: `wrong/` hiện chỉ có bản `generic`. Claude port cùng lỗi sang lời giải ESP32 (như cách đã làm với lab05 Nucleo); chấm trên QEMU ra cùng điểm với native.
  - Chấm có tiến độ và hủy được ở native, Renode, QEMU; hủy xong không sót process.
  - Test của cả 3 module xanh; E1, E2 không hồi quy.
- ✅ **Đóng 2026-11-21**:
  - Lời giải 6 lab × 2 board ESP32 trên QEMU: điểm tối đa, từng test khớp native, chấm 2 lần cùng kết quả (9/12 trùng tới từng ms, còn lại lệch ≤ 1 ms: giới hạn của QEMU 2 core, PROJECT_SPEC 14.2). Mỗi lab 30–46 s.
  - Bài sai port sang ESP32 (lab05: `threshold_ge`, `unsigned_temp`; lab06: `threshold_ge`, `no_negative`; cả 2 board): điểm và từng test giống native (9/10, 7/10, 9/10, 8/10).
  - Hủy chấm trên QEMU thật qua bridge: "Đã hủy chấm bài", 0 QEMU sót, chấm lại ngay 10/10. Native/Renode: test của Codex và Gemini.
  - `pytest bridge/tests` 301 pass (12 test QEMU live của Codex tự bật và qua), `ui_check.py` 58/58, `check_emu --pool` 27/27; test E3 của Gemini 9/10 (1 tiêu chí test cần sửa, xem STATUS).

## Giai đoạn E4 — NUCLEO-L476RG + cân HX711 + đồng hồ DS3231 (bắt đầu 2026-11-21; hợp đồng: PROJECT_SPEC mục 15)
Người dùng muốn mở và test dự án STM32CubeIDE `Final.zip` (STM32L476RG, máy cho thú cưng ăn: 2 HX711, DS3231, LCD 1602, servo, bơm, nút trừ bì, USART1). Hiện tại không được: chip dòng L4, thiếu mô hình HX711/DS3231, Serial Monitor chỉ nối USART2.

| Việc | Claude (`c-runtime/`) | Codex (`bridge/`) | Gemini (`web-ui/`) |
| :--- | :--- | :--- | :--- |
| E4.1 Mô phỏng nhanh | Board `nucleo_l476rg` + shim HAL L4; nhận diện `.ioc`/`platformio`/include; `wiring.serial` (tự chọn UART); mô hình HX711, DS3231; ví dụ dự án `examples/nucleo_l476rg/`; `lab07_pet_feeder` (L476 + F446) | `BRIEF_E4_CODEX.md`: input `weight`, `rtc` (cache, replay, `rtc` cộng thời gian trôi); bước/initial mới trong bộ chấm | `BRIEF_E4_GEMINI.md`: linh kiện HX711, DS3231; bảng đấu dây `hx711`/`ds3231`/`serial`; Serial Monitor ghi UART đang nối |
| E4.2 Firmware thật (✅ runtime 2026-11-21) | `.repl` Renode cho STM32L476 tự viết + HAL/CMSIS L4 của ST (người dùng đồng ý tải); HX711/DS3231/`serial` trên Renode cho mọi STM32 (PROJECT_SPEC 15.9) | — (tự động theo `features`); 1 việc nhỏ trong STATUS | — ; sửa kỳ vọng 1 test (STATUS) |

- **Tiêu chí đóng E4.1 (✅ đã đóng 2026-11-21):**
  - `Final.zip` mở bằng UI thật (bridge thật): nhận `nucleo_l476rg`, không đọc `Debug/`, build Mô phỏng nhanh **không sửa code**. Sau khi đặt đấu dây trên UI (HX711 ×2 ở PC0–PC3, servo PA0, LED1 = bơm PA1, `I2C1_ALT` có LCD 0x27 + DS3231 0x68, Serial = USART1):
    - LCD hiện giờ DS3231 và khối lượng; kéo thanh trượt cân → LCD đổi theo;
    - đặt giờ 07:59:55, thức ăn 0 g → tới giây chia hết cho 10, servo 1500 µs; kéo lên 120 g → servo về 1000 µs; nước 0 g → bơm (LED1) bật;
    - nhấn B1 → LCD "Taring scale..."; Serial Monitor nhận chuỗi USART1 mỗi giây.
  - `lab07_pet_feeder` chấm lời giải 10/10 trên `nucleo_l476rg` và `nucleo_f446re` (native), bài sai bị bắt.
  - Ví dụ F4 / ESP32 cũ không hồi quy; test của cả 3 module xanh; E1–E3 không hồi quy.

## Giai đoạn F — Trình dựng dự án tự do (2D trước, 3D sau) (F1 ✅ đóng 2026-11-22; hợp đồng F1: PROJECT_SPEC mục 16)
Người dùng muốn một công cụ dựng dự án tự do: chọn board, thêm/bớt linh kiện, nối dây, sắp xếp, lưu/mở, rồi Run. Đích cuối là giao diện 3D; đề xuất gốc ở `web-ui/PROPOSAL_3D_SANDBOX.md`. Điều phối chốt cách làm:
- `vhal.json` vẫn là nguồn sự thật về điện; `scene.json` chỉ giữ ID, tên, bố cục và cách vẽ dây.
- Luật đấu dây nằm ở runtime, gồm danh mục linh kiện, giới hạn số lượng và danh sách dây.
- Làm mô hình dữ liệu trên 2D trước; renderer 3D làm sau.

| Việc | Claude (`c-runtime/`) | Codex (`bridge/`) | Gemini (`web-ui/`) |
| :--- | :--- | :--- | :--- |
| F1 Dữ liệu + trình dựng 2D | `project.parts()` (danh mục), `check_wiring` (gom mọi lỗi, `issues` + `connections`), `scene.json` qua bộ lọc + kiểm (16.2–16.4) | `BRIEF_F1_CODEX.md`: `/api/parts`, `/api/wiring/check`, `analyze` thêm trường, xóa cache input theo đấu dây (16.6) | `BRIEF_F1_GEMINI.md`: `projectStore` + Undo/Redo, thư viện linh kiện, bảng đấu dây theo danh mục, mặt bàn 2D, lưu/mở scene (16.7) |
| F2 Bàn làm việc 3D (✅ đóng 2026-11-22; hợp đồng PROJECT_SPEC 17) | `boards.json → layout`: kích thước + header thật của 3 Nucleo-64 và ESP32 DevKitC; kiểm trong `check_boards`; kịch bản nghiệm thu `f2_accept_*.py` click chuột thật (17.2, 17.9) | `BRIEF_F2_CODEX.md`: test `layout` qua `/api/boards`, MIME module JS; hồi quy | `BRIEF_F2_GEMINI.md`: three.js vendor, `scene3d.js` + `parts3d.js`, click chân nối dây, I2C theo chân, tháo dây, trạng thái chạy trên cảnh, dự phòng 2D, móc `__vhalScene3d` (17.3–17.8) |
| F3 Thiết bị hoàn chỉnh (✅ đóng 2026-11-22; hợp đồng PROJECT_SPEC 18) | `check_scene` schema 2: `objects`, `attach`, `anim` (18.3); đặt model mẫu `feeder.glb` + manifest v2 ở `coordination/assets/models/`; nghiệm thu `f3_accept_*.py` | `BRIEF_F3_CODEX.md`: test scene v2 không ảnh hưởng Run/chấm, MIME `.glb`; hồi quy | `BRIEF_F3_GEMINI.md`: thư viện vật thể, gắn/gỡ vào mount, cửa quay theo servo, 2D + 3D, móc `pivotDeg` |
| F4 Bàn làm việc tự do (✅ đóng 2026-11-22; hợp đồng PROJECT_SPEC 19) | `check_scene` schema 3 (prim, tilt, attach bề mặt, horn, cấm vòng); ví dụ `07_barrier_hcsr04_servo.ino`; nghiệm thu `f4_accept_*.py` với 3 kiểu dựng khác nhau | `BRIEF_F4_CODEX.md`: test scene v3 không ảnh hưởng Run/chấm; một lượt toàn bộ xanh | `BRIEF_F4_GEMINI.md`: thư viện Vật liệu (tấm fomex, khối, thanh, mica), kéo-gắn lên bề mặt bất kỳ, ghép tấm, gắn vào trục servo, schema 3, móc `worldPose`/`hornDeg` |
| F5 Linh kiện + board mô phỏng thật, đợt 1 (✅ đóng 2026-11-23; hợp đồng PROJECT_SPEC 20) | Danh mục `version` 2 (11 part: PIR, line, vật cản, reed, LDR, đất, MQ-2, mưa, relay, LCD 2004, DS1307; dùng lại cơ chế nút/ADC/LED); `LIMITS` buttons 8, adc 4; LCD 2004 + DS1307 ở cả 3 engine; board `bluepill_f103` (shim HAL F1; Renode cần tải CubeF1, hỏi trước); ví dụ `08_smart_home`, lab08 | `BRIEF_F5_CODEX.md`: bỏ số cứng giới hạn, lcd 4 hàng, test board/part mới | `BRIEF_F5_GEMINI.md`: thư viện + hình 3D 11 part, điều khiển, Blue Pill 3D, thẻ thông tin linh kiện |
| F6 Linh kiện mô phỏng thật, đợt 2 (mở 2026-11-23; hợp đồng PROJECT_SPEC 21) | Danh mục `version` 3: motor (L298N), stepper (28BYJ-48 + ULN2003), sr595, encoder (KY-040), keypad 4×4 — mô hình mức chân trong `vhal_devices.c` (native + QEMU) và `vhal_renode.py`; thư viện `Stepper`, `Keypad`; ví dụ `09_conveyor`, `10_stepper_keypad_lib`; lab09 khóa cửa | `BRIEF_F6_CODEX.md`: chuyển tiếp/cache tin mới, bước + điều kiện chấm mới | `BRIEF_F6_GEMINI.md`: hình 3D 5 part, trục quay theo tin, điều khiển encoder/keypad, thẻ thông tin |
| F7 Giao diện "bàn trống" (mở 2026-11-23; hợp đồng PROJECT_SPEC 22) | Danh mục có `categories` + `category` mỗi part | `BRIEF_F7_CODEX.md`: test `/api/parts` có nhóm, lỗi 4xx khi thiếu board | `BRIEF_F7_GEMINI.md`: bố cục một màn hình, bảng linh kiện theo nhóm, kéo thả vào bàn, click/chuột phải để cấu hình, lab vào menu |
| Sau F7 | IR remote; SPI (BME280, MPU6050, MAX7219, ILI9341, RC522); nối chuỗi 74HC595; liên kết cơ–điện, ESP32-CAM | | |

## Giai đoạn G, H, I — Thử khả thi một sản phẩm nhúng (định hướng người dùng chốt 2026-11-26)
Người dùng (phỏng vấn 2026-11-26): tool để **thử một ý tưởng sản phẩm nhúng trước khi mua linh kiện**, cho sinh viên/lớp học. Phải trả lời được: code chạy đúng, đủ chân đúng chức năng, nguồn và dòng đủ, mức 3,3 V/5 V hợp nhau, lắp vừa khung. Độ giống thật nhắm 95–100 % ở **hành vi, timing và điện (xấp xỉ)**; không làm vật lý, không mạch analog rời, không RF. Ưu tiên do Claude quyết.

Thứ tự Claude chốt (mỗi giai đoạn đóng bằng nghiệm thu chuột thật như F):

| Giai đoạn | Nội dung | Vì sao ở vị trí này |
| :--- | :--- | :--- |
| **F7 đóng** ✅ 2026-11-27 | Claude nghiệm thu `f7_accept_final.py` 22/22, sửa script cũ theo bố cục mới | G1 sửa cùng giao diện; đóng F7 trước để không chồng lỗi |
| **G1** ✅ 2026-11-27 Nhiều board trong một dự án (PROJECT_SPEC 23) | Tối đa 4 board, mỗi board có code + đấu dây + Serial riêng, chạy song song, chưa nối với nhau; `g1_accept_final.py` 19/19 | Nền dữ liệu cho mọi kiểu giao tiếp giữa board |
| **G2** ✅ 2026-11-27 Nối board bằng dây: UART + GPIO + GND (PROJECT_SPEC 24) | Người dùng chỉ nối chân ↔ chân; hệ thống tự nhận dây UART (TX→RX), GPIO, GND/nguồn; lệch baud/khung báo rõ và không giao byte; thiếu GND chung cảnh báo; chập nguồn là lỗi; Mô phỏng nhanh trước | UART là kiểu nối phổ biến nhất của sinh viên; `g2_accept_final.py` 24/24 |
| **G3** ✅ 2026-11-28 I2C + CAN giữa board (PROJECT_SPEC 25) | Board slave I2C có địa chỉ (NACK như thật); CAN qua transceiver SN65HVD230/TJA1050, lệch bitrate/thiếu dây báo rõ; tab Bus xem giao dịch/khung; SPI để sau (không có trong nhu cầu) | Người dùng chọn mở G3 ngay sau G2 (dùng lại cơ chế chuyển byte của G2); `g3_accept_final.py` 34/34; H1 làm tiếp sau |
| **H1** ✅ 2026-11-28 Kiểm điện + báo cáo khả thi (PROJECT_SPEC 26) | Mức 3,3 V/5 V, dòng tiêu thụ từng module, nguồn/pin dùng bao lâu, chân chịu 5 V; báo cáo "ngoài đời sẽ lỗi vì…" | Câu hỏi "có khả thi không" cốt lõi của người dùng; `h1_accept_final.py` 22/22 |
| **G4** ✅ 2026-11-28 (G4a ESP-NOW, PROJECT_SPEC 27; G4b Wi-Fi + TCP/UDP + MQTT, PROJECT_SPEC 28; `g4_accept_final.py` 20/20) Wi-Fi, ESP-NOW, mạng ngoài | ESP-NOW giữa các ESP32; Wi-Fi + MQTT/HTTP ra server thật qua proxy của bridge | Cần QEMU có mạng, nặng nhất |
| **U0** ✅ 2026-11-28 + **U1** ✅ 2026-11-29 (U1a ✅, U1b ✅; PROJECT_SPEC 30) Làm lại UI/UX | U0: menu bị cắt, tự nối né chân BOOT, ẩn khóa nội bộ. U1a khung: bàn trung tâm, ngăn phải Code/Serial, Công cụ ▾, sáng/tối, 2D mặc định. U1b: Hay dùng/Ctrl+K, Nối theo code, hai nút lớn + tour | Review người mới + phỏng vấn chủ dự án (`UX_REVIEW_NEWBIE.md`, `U1_INTERVIEW.md`); làm trước H2 |
| **H2** ✅ 2026-11-29 (PROJECT_SPEC 29) Cấu hình kiểu CubeMX | Bảng chân/clock/ngoại vi (`pinout.json` hoặc `.ioc`); so cấu hình ↔ code (đọc tĩnh, có dòng) ↔ đo khi chạy ↔ đấu dây; sinh code khởi tạo | Nghiệm thu `h2_accept_final.py` 14/14, hồi quy xanh; `BRIEF_H2_CODEX.md`, `BRIEF_H2_GEMINI.md` |
| **P1–P3, M1–M6, P4** (chốt thứ tự 2026-11-29; `coordination/EXPANSION_PHASES.md`) Mở rộng linh kiện và vi điều khiển | P1 GPIO/ADC (công tắc hành trình, joystick, Hall, rung, nghiêng). P2 I2C (BME280, BH1750, ADS1115, INA219, MCP23017, PCA9685). P3 DS18B20, WS2812. M1 F401/F407. M2 ESP32-S3/C3. M3 AVR. M4 Pico. M5 STM32 G. M6 STM32 H. P4 SPI/UART nâng cao | **P1 ✅ 2026-11-30** (PROJECT_SPEC 31), **P2a ✅ 2026-11-30** (PROJECT_SPEC 32), **P2b ✅ 2026-11-30** (PROJECT_SPEC 33); **P2c ✅ 2026-12-01** (PROJECT_SPEC 34); **P3 ✅ 2026-12-01** (PROJECT_SPEC 35), **M1 ✅ 2026-12-01** (PROJECT_SPEC 36), **M2 ✅ 2026-12-02** (PROJECT_SPEC 37); **M3 ✅ 2026-12-02** (PROJECT_SPEC 38); **M4 ✅ 2026-12-03** (PROJECT_SPEC 39); **M5 ✅ 2026-12-03** (PROJECT_SPEC 40); **M6 ✅ 2026-12-04** (PROJECT_SPEC 41); **P4.0 ✅ 2026-12-05** (PROJECT_SPEC 42); P4a đang làm (PROJECT_SPEC 43) |
| **H3** Linh kiện tự khai báo hành vi | Module chưa có mô hình: người dùng khai báo chân và hành vi (giá trị theo thanh trượt, phản hồi I2C theo bảng) | Mở rộng thư viện nhanh |
| **H4** Xuất kết quả | Sơ đồ đấu dây, code sẵn nạp, hướng dẫn lắp ráp, báo cáo khả thi (từ H1) | |
| **H5** PlatformIO đầy đủ | `platformio.ini` nhiều env, `lib_deps` | |
| **H6** Cơ khí | Cắt, khoét lỗ, đo kích thước trên tấm | |
| **I** Thư viện ~50 module, web + chia sẻ có chọn người, nối board thật (HIL) | Làm dần song song với các giai đoạn trên | |

---

- **Thứ tự:**
  1. Claude làm runtime trước (16.2–16.4), có test trong `check_project.py`.
  2. Codex và Gemini làm song song. Trong lúc chờ, cả hai đọc danh mục theo đúng định dạng 16.2.
- **Tiêu chí đóng F1:** PROJECT_SPEC 16.8. Tóm tắt:
  - dựng lại `Final` và 3 tổ hợp khác từ dự án trống, không sửa `vhal.json` bằng tay;
  - instance giữ ID, xóa cân không làm cân còn lại nhận nhầm cache, Undo/Redo đầy đủ;
  - giới hạn lấy từ runtime;
  - lưu/mở giữ nguyên scene, dự án cũ chạy như trước;
  - test không cần GPU xanh, toàn bộ hồi quy xanh.
