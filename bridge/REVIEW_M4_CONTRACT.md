# Góp ý hợp đồng M4 từ phía bridge

Ngày: 02/12/2026. Căn cứ: `PROJECT_SPEC.md` mục 39 (dự thảo), mục 5, 8, 13, 24, 26, 38.3 và mã bridge/runtime hiện có. Đây là đề xuất để Claude chốt; chưa thay đổi hợp đồng hay triển khai.

## 1. Kết luận

Đồng ý hướng bốn profile dùng `family: "rp2"`, tách `chip` và `framework`, chỉ Mô phỏng nhanh, không tải công cụ và không có kiểm biên dịch firmware thật trong M4. Bridge tiếp tục đọc manifest và gọi chính sách runtime, không tạo danh sách board hay bộ nhận diện Pico riêng.

Cần chốt trước brief triển khai: ưu tiên nhận diện board/framework khi import; phạm vi đọc CMake; ánh xạ Serial Monitor USB/UART hai chiều; hành vi API multicore; và mức hỗ trợ H1/H2 trên họ mới. Không nên coi câu “dùng lại đường M3” là đủ để những nhánh mặc định STM32/ESP32 tự hỗ trợ RP2.

## 2. Family, profile, engine và cache

- `bridge/boards.py:load_manifest/get_board/list_examples` đã đọc dữ liệu runtime. Bốn id trong mục 39.1 là dữ liệu và kỳ vọng test, không phải bảng định tuyến production của bridge.
- `bridge/compiler.py:compile_code` chọn compiler theo `profile.lang`, `sources`, `units`, `include_dirs`, `defines`; không chọn theo tên chip. Đề nghị profile SDK khai báo đúng ngôn ngữ và file đầu vào cho `main()`, Arduino khai báo C++ và điểm vào Arduino. Không suy luận mọi profile C++ đều là `.ino`: kiểm tra `project.files_from_code` và `project.plan` cho SDK viết C++.
- `bridge/build_cache.py:runtime_key` đã băm toàn bộ profile, nguồn runtime được sao chép, quy tắc build, cờ và compiler. Do đó `chip`/`framework`/defines trong profile đủ phân biệt khóa; chưa thấy cần thêm cache riêng cho RP2. Cần test cả Pico ↔ Pico 2 lẫn SDK ↔ Arduino, và thay shim làm mất hit. Không chỉ kiểm tra id khác nhau.
- `bridge/emulator.py:EmulatorBackend.validate` đã trả `reason` khi bản ghi engine có `available:false`. Nhánh chặn cứng AVR là riêng M3; RP2 không cần sao chép bảng id hoặc nhánh AVR để đi đường trả reason chung.
- Đề nghị runtime trả bản ghi cho từng id: `emulator:null`, `available:false`, `features:[]`, `reason` nói rõ chỉ Mô phỏng nhanh và firmware thật thuộc M4b. `/api/boards` chuyển nguyên bản ghi vào trường `emulator` hiện có. Không suy ra engine từ `family` ở bridge.
- `/api/run` và luồng grade phải từ chối emulator trước khi build/khởi chạy, giữ kiểu phản hồi lỗi hiện có. Native không khởi động `avr_check`, không quảng bá flash/RAM đo được hay khẳng định tương thích firmware thật.

## 3. Serial Monitor: chốt một console logic, tách UART vật lý

### Hiện trạng liên quan

`bridge/runner.py:validate_input` nhận `uart_rx` rồi chỉ chuyển `type` và `text`; chưa có chọn port cho input Serial Monitor. `bridge/grade.py` tích lũy `uart_tx` không có `raw` và gửi `uart_rx` cho bước scenario UART. Dòng `printf` thô có thể hiện trên UI nhưng bị loại khỏi kỳ vọng chấm bài UART theo mục 8/9.

`bridge/server.py:get_runner` tạo `uart_activity` khi TX không raw có port vắng hoặc `UART0`; luồng RX cũng tạo activity sau khi gửi `uart_rx`. `bridge/avr.py:UartActivity.emit` hiện luôn ghi `port:"UART0"`. Vì vậy, đưa USB vào Serial Monitor không tự chứng minh USB đã được phân biệt đúng với UART0.

### Đề xuất cần chốt

1. Giữ giao thức console `uart_tx {text, ts}` / `uart_rx {text}` hiện có. Runtime ánh xạ input không có port tới console của profile: SDK mặc định UART0 GP0/GP1; Arduino mặc định USB CDC mô phỏng. USB CDC ở đây là luồng ký tự console, không mô phỏng USB device, enumeration hay truyền USB vật lý.
2. SDK `stdio_init_all`/`printf` và Arduino `Serial.print` phải phát `uart_tx` có cấu trúc, không `raw`, để ví dụ `tick` và grade dùng được. Chốt RX tương ứng (`getchar`/hàm stdio được hỗ trợ và `Serial.available/read`), xử lý không có dữ liệu, xuống dòng và Unicode theo hợp đồng hiện có.
3. Arduino `Serial1` = UART0, `Serial2` = UART1. USB `Serial` không phát `uart_cfg`/`link_tx` giả trên GP0/GP1, không chiếm chân và không nhận byte từ dây UART0. UART vật lý vẫn dùng sự kiện link theo mục 24 khi được cấu hình, độc lập console USB.
4. Không gộp output của `Serial`, `Serial1`, `Serial2` vào một nguồn chấm bài nếu không có chính sách rõ. Đề nghị chỉ console được chọn phát `uart_tx`; UART còn lại đi đường link. SDK UART0 vừa là console vừa nối dây vẫn giữ quy tắc phát console và link hiện có, không nhân đôi chữ trên Monitor.
5. Cần quyết định `uart_activity` cho USB: đề nghị không phát activity mang `port:"UART0"` cho console USB. Nếu muốn thể hiện hoạt động USB, phải mô tả trường/giá trị bổ sung tương thích và giao việc bridge/UI rõ ràng; không đổi nghĩa UART0 đã chốt. Pico không có đèn TX/RX riêng trong layout dự thảo.
6. Chốt quan hệ giữa `wiring.serial` và console mặc định RP2: có được đổi SDK sang UART1 không; Arduino có được chọn `Serial1` làm console không; nếu chưa hỗ trợ thì runtime báo rõ thay vì lặng lẽ bỏ qua. Không thêm chọn port bắt buộc vào WS hiện có.
7. `pico_enable_stdio_uart(target, 0/1)` và `pico_enable_stdio_usb(target, 0/1)` trong CMake có ảnh hưởng console mô phỏng không? Đề nghị M4 dùng mặc định theo profile, cảnh báo khi cấu hình CMake khác mặc định mà chưa hỗ trợ. Không âm thầm bỏ cấu hình rồi báo import đầy đủ.

Các điểm 5–7 là quyết định hợp đồng cần bổ sung, chưa phải kết luận phải đổi protocol hay UX.

## 4. Import CMakeLists.txt và chọn board

### Ranh giới trách nhiệm

Bridge hiện chuyển danh sách `path/content` qua `bridge/projects.py:project_files/analyze`; runtime chuẩn hóa, nhận diện và lập plan. `CMakeLists.txt` có đuôi `.txt` đã nằm trong `TEXT_EXT` của `c-runtime/project/project.py`; vấn đề chính là nhận diện và ý nghĩa build, không chỉ mở rộng bộ lọc bridge. File `.cmake` hiện không thuộc `TEXT_EXT`.

Đề nghị ghi rõ “import CMake” trong M4 là đọc văn bản để nhận diện và dựng plan native theo tập con đã công bố; không chạy CMake, không thực thi `execute_process`, custom command, script hoặc tải SDK qua `FetchContent`. Không suy ra biên dịch thành công dự án CMake thật chỉ từ việc nhận diện được board.

### Bảng ưu tiên đề nghị

| Tình huống | Kết quả đề nghị |
|---|---|
| `vhal.json` chỉ định board hợp lệ | Giữ board đó; nguồn nhận diện khác mâu thuẫn thì `board_conflict`, không sửa file người dùng |
| Metadata chỉ định board/framework cụ thể | Theo chính sách ưu tiên đã chốt của runtime; bổ sung vị trí CMake so với `sketch.yaml`/PlatformIO, không âm thầm đổi thứ tự M3 |
| SDK CMake có `set(PICO_BOARD pico2)` | `pico2_sdk`, nếu không có nguồn ưu tiên cao hơn |
| SDK CMake chỉ có dấu hiệu họ | Giữ hint SDK thuộc RP2; nếu không có thì đề xuất `pico_sdk` kèm `board_guess` |
| `.ino` có dấu hiệu RP2 nhưng chưa rõ chip | Giữ hint Arduino thuộc RP2; nếu thiếu thì đề xuất `pico_arduino` kèm `board_guess` |
| `.ino` trơn với hint Pico/Pico 2 Arduino | Giữ hint theo mục 38.3; không rơi về ESP32 |
| `.ino` với hint SDK | Không tự dùng SDK làm Arduino; yêu cầu chọn framework tương thích hoặc báo mâu thuẫn rõ |
| Nhiều target/metadata không thể chọn duy nhất | `board_ambiguous` với lý do; không chọn target đầu tùy thứ tự file |

Đây là bảng đề xuất, cần Claude chốt cách xử lý đầy đủ khi không có hint, hint sai họ hoặc metadata không hỗ trợ. `bridge/projects.py:analyze` đã truyền `board_hint` và dùng board runtime chọn cho plan; tiếp tục giữ analysis, plan và H1 cùng board hiệu lực.

### Cú pháp và tập con phải mô tả

- Chuỗi `PICO_BOARD pico2` trong dự thảo chưa đủ làm mẫu cú pháp. Cần ít nhất test `set(PICO_BOARD pico2)`, dấu nháy, khoảng trắng/xuống dòng, comment và dạng `CACHE` nếu hỗ trợ. Đừng nhận diện chỉ vì từ khóa xuất hiện trong comment.
- `pico_sdk_init()` hoặc `pico_add_extra_outputs(...)` cho biết SDK; không cho biết chắc chip. Header `<pico/...>` dùng chung cũng không đủ phân biệt RP2040/RP2350. Từ `rp2040` trong comment hoặc thư viện không được coi là board cụ thể chắc chắn.
- Cần chốt có nhận `PICO_PLATFORM`/macro RP2350, FQBN arduino-pico và board PlatformIO không. Nếu chưa hỗ trợ, nêu giới hạn và trả lý do; không hứa suy ra Pico 2 từ dấu hiệu chỉ đủ họ.
- CMake có thể khai báo nhiều executable, nguồn dùng biến hoặc `add_subdirectory`. Chốt M4 chỉ gom nguồn theo luật mục 13 hay đọc `add_executable`/`target_sources`. Nếu không xử lý target, phải phát hiện trường hợp nhiều `main()` và báo rõ, không biên dịch tất cả ví dụ trong cây.
- Chốt xử lý `target_include_directories`, `target_compile_definitions`, `target_link_libraries`, file header sinh tự động và `pico_sdk_import.cmake`: phần nào chuyển sang plan, phần nào bỏ qua có cảnh báo, phần nào lỗi không hỗ trợ. Không tự đọc đường dẫn ngoài project hay lấy SDK trên máy người dùng.
- Giữ normalize bỏ gốc thư mục, kiểm đường dẫn và giới hạn file hiện tại; CMake còn trong file dự án nhưng không vào compile unit. Import lại/export không làm mất metadata được hỗ trợ.

## 5. Multicore và tính xác định của mô phỏng nhanh

Mục 39.1 vừa ghi multicore không mô phỏng vừa đề xuất chạy core1 bằng luồng. Hai cách hiểu này có phạm vi khác nhau. Luồng host cần chốt đồng hồ ảo, thứ tự sự kiện JSON, khóa GPIO/ADC/UART, FIFO/lockout và vòng đời; chỉ thêm cảnh báo chưa đủ để bảo đảm lab có kết quả ổn định.

Đề nghị M4 chưa khởi chạy core1. API multicore được shim nhận diện và báo không hỗ trợ rõ (ưu tiên lỗi có vị trí nguồn nếu cơ chế hiện tại cho phép); tránh no-op rồi báo chương trình chạy đúng. Arduino `setup1`/`loop1` cũng phải có chính sách, không chỉ xử lý `multicore_launch_core1`. Đây là ý kiến cho phần đang dự thảo, không tự chốt loại bỏ tính năng.

Nếu Claude chọn luồng host, hợp đồng phải quy định tối thiểu: không gọi core1 đồng bộ làm treo core0; đóng gói sự kiện JSON nguyên vẹn; quy tắc thời gian/grade; xử lý launch lặp, reset, FIFO chặn; dừng và thu hồi mọi luồng cùng process; không để sự kiện lượt chạy cũ lọt sang lượt mới. Thêm test stop/restart và timeout trước khi nhận lab có multicore. Bridge không sở hữu scheduler core1 và không tạo một runner/node cho mỗi core.

## 6. Điểm mơ hồ khác và giao việc runtime/UI

- **Các nhánh mặc định theo family:** rà `project.py` và `config.py` cho chuẩn hóa `GPn`/số chân, I2C0/1, UART0/1, cấu hình từ code, H1 pin defines và H2 codegen. Hiện `_effective_board` chỉ giữ hint `.ino` trơn cho ESP32/AVR; cần mở chính sách cho RP2. Đây là khoảng trống tích hợp M4, không đề nghị bridge nhận diện thay runtime.
- **Style SDK:** bridge hiện chỉ chấp nhận `hal|arduino|idf` ở `projects.config_codegen` và endpoint cấu hình; runtime `pin_defines` cũng giới hạn tương tự. Cần chốt style mặc định cho Pico SDK, hoặc phản hồi không hỗ trợ rõ. Nếu thêm `pico_sdk` làm giá trị tùy chọn, phải ghi hợp đồng và giao sửa bridge/UI; không trả snippet Arduino cho SDK vì fallback.
- **PWM:** dự thảo dùng một công thức slice cho cả hai chip nhưng chưa nêu đó là giới hạn mô hình hay năng lực từng chip. Claude cần xác minh theo chip và chốt metadata; bridge chỉ chuyển cảnh báo `pwm_shared` của runtime. Với cùng slice cần phân biệt chung tần số/wrap và chung mức duty của cùng kênh; không chỉ kiểm alias cùng kênh.
- **ADC:** chốt `adc_read_temp` là helper shim hay API của ví dụ; đơn vị, giá trị ADC4 và cách chuyển sang nhiệt độ. Input scenario ADC vẫn theo miền giá trị 12 bit hiện có, Arduino mặc định 10 bit cần test đổi độ phân giải. Chưa đưa input `temp` vào cảm biến nội khi hợp đồng mới chỉ nói “sau này”.
- **Bus/chân mặc định:** `Serial2` và Wire I2C0 cùng GP4/GP5; GPIO alternate function đổi sau init phải được runtime kiểm xung đột. Cần test chọn chân UART khác và input nút GP16 khi dùng UART0 trên GP16/17.
- **Layout:** 39.1 ghi “micro-USB / USB-C... theo board thật” nhưng 39.2 cố định `variant:"micro"`. Claude/Gemini cần thống nhất profile của hai board theo tài liệu board, BOOTSEL chỉ hình không thành input button. Không sửa UI trong lượt này.
- **SPI tối thiểu/timer/clock:** cần danh sách API, return value, timeout/hủy timer và quy tắc thời gian native cụ thể để viết test. Đổi clock phải qua báo cáo runtime H2; không mặc nhiên làm đồng hồ host hoặc baud console USB thay đổi.
- **Giới hạn mô phỏng:** PIO/DMA/USB device/flash chưa hỗ trợ cần chẩn đoán rõ; cảnh báo phải đi được qua analysis/plan/build tới người dùng. Không tạo event WS mới nếu thông điệp hiện có đã đủ. Thư viện Arduino phụ thuộc tính năng chưa hỗ trợ không được coi là chạy đúng chỉ vì có stub.

## 7. Đề xuất test khi hợp đồng được chốt

Chưa viết test trong lượt góp ý này. Đề nghị `bridge/tests/test_phase_m4.py` tách test giao thức dùng fake runtime khỏi test native tích hợp thật; không dùng fake để kết luận shim hoạt động.

| Nhóm | Ca kiểm và kết quả cần chứng minh |
|---|---|
| Manifest | Bốn id có đúng family/chip/framework; metadata chân, ADC/specs/layout được giữ; thêm profile giả trong manifest vẫn được API trả, chứng minh không có whitelist |
| Engine | Cả bốn bản ghi unavailable + reason M4b; run/grade emulator trả lỗi cùng lý do và không gọi build/spawn; native không chạy `avr_check` |
| Import CMake | Pico/Pico 2, hint Pico 2 khi chỉ có dấu hiệu họ, có gốc thư mục, comment/dấu nháy/xuống dòng; không thực thi lệnh CMake hoặc tải gì |
| Import mâu thuẫn | `vhal.json` so với CMake, metadata Arduino so với SDK, nhiều target; kiểm reason/notes, board analysis = plan = H1 và không sửa file gốc |
| Import Arduino | `.ino` trơn với cả hai hint RP2; dấu hiệu họ không có hint; dấu hiệu không đủ chip; hồi quy hint AVR/ESP32 và dự án CMake ESP-IDF |
| Ví dụ/native | Đúng 3 ví dụ mỗi id; compile/run cả 12, blink có pin GP25 và `tick` không raw; nút/ADC/PWM và LM75 có kết quả chức năng |
| Lab | lab01–03 trên cả bốn id: solution đạt, starter hoặc mutant sai hành vi bị trượt; scenario slot nút/ADC không đổi nghĩa |
| Console SDK | TX/RX UART0 đúng, UTF-8/chia mảnh nối đúng, không raw; UART1 không nhập lẫn console; wiring.serial theo quyết định cuối |
| Console Arduino | USB `Serial` TX/RX và grade; `Serial1`/`Serial2` độc lập; USB không chiếm GP0/1 và không phát link UART0; không activity UART0 giả cho USB |
| Cache | Bốn profile không dùng nhầm object; cùng profile lượt sau hit; sửa shim/defines làm miss; thay source người dùng cho kết quả mới dù runtime cache hit |
| H1/H2/wiring | GP25, A0/GP26, pin reserved, ADC 10/12 bit, bus 0/1, codegen SDK hoặc unsupported rõ; PWM chung slice và đổi clock theo metadata |
| Multicore/unsupported | Chính sách đã chốt cho core1 và setup1/loop1; lỗi/cảnh báo rõ; nếu có luồng: stop/restart, timeout, JSON không trộn, không sót process/sự kiện |

Claude chạy test và acceptance theo mục 39.6; hồi quy toàn bộ khi đóng phase, không bỏ tiêu chí. Test tích hợp phải tự dọn tiến trình/tệp tạm; nếu dùng emulator hoặc Chrome phải giữ khóa theo AGENTS.md. M4 native không cần mở emulator chỉ để kiểm bị từ chối.

## 8. Báo cáo lượt góp ý

- Tệp tạo: `bridge/REVIEW_M4_CONTRACT.md`. Không sửa code hoặc hợp đồng.
- Test viết/chạy: không có; đây là lượt rà soát tài liệu và đọc mã. Các test đề xuất ở mục 7 cần triển khai sau khi Claude chốt brief và chạy theo quy trình.
- Lệch brief: không có. Không tải công cụ, không đổi Git, không sửa ngoài phạm vi bridge.
- Điểm ở phần agent khác: các khoảng trống runtime về nhận diện RP2, CMake, console, family/style và các điểm dự thảo PWM/layout/multicore nêu trên để Claude/Gemini xử lý; chưa kiểm thực thi nên không khẳng định là lỗi đã tái hiện.
