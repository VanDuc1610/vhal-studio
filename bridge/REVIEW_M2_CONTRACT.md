# Góp ý hợp đồng M2 — phía bridge

Ngày: 01/12/2026. Cơ sở: `PROJECT_SPEC.md` mục 37 (DỰ THẢO), đối chiếu tĩnh mã bridge, runtime/project, emulator và lab hiện tại. M1 đã đóng. Đây là góp ý trước triển khai; chỉ thêm tài liệu này, không sửa code, không tải công cụ, không chạy build/pytest. Các test dưới đây là đề xuất, chưa phải kết quả nghiệm thu. Thông tin công cụ/phần cứng trong dự thảo chưa được kiểm chứng bằng chạy emulator hoặc đối chiếu tài liệu hãng trong lượt review này.

## 1. Kết luận và các quyết định cần chốt

Bridge có thể nhận bốn id `esp32s3_arduino`, `esp32s3_idf`, `esp32c3_arduino`, `esp32c3_idf` qua manifest và `api.engines()`. Mã ứng dụng trực tiếp trong `bridge/*.py` hiện không có literal `esp32_arduino`/`esp32_idf`; những giả định nguy hiểm nằm chủ yếu ở runtime mà bridge gọi. Không cần tạo allowlist bốn id mới ở bridge.

Trước khi chốt mục 37, cần ghi cụ thể:

1. Cách profile biểu diễn **họ, chip và framework**; không dùng một giá trị `family` để thay cả ba.
2. Availability/features và đồng hồ ảo theo từng chip; C3 không được thừa hưởng `virtual_clock` chỉ vì dùng QEMU.
3. Danh tính build mồi, recipe và cache object theo chip/toolchain/cấu hình flash–PSRAM.
4. Một bus WS2812 hiện tại được dùng cho LED onboard hay dải ngoài; hành vi khi đổi wiring.
5. Bảng chân S3 N8R8, chân chỉ vào, ADC, wiring mặc định đầy đủ và tập lab/ví dụ cho từng framework.

## 2. Rà giả định ESP32 trong luồng bridge và runtime

| Vị trí | Hiện trạng và góp ý |
|---|---|
| `bridge/boards.py:10–19`, `bridge/server.py:528–534` | Board lấy từ manifest; `/api/boards` ghép `emulator=engines.get(id)`. Thêm profile đủ là board xuất hiện; không tự suy ra engine theo tên/chip. |
| `bridge/emulator.py:48–68, 71–107` | Adapter gọi `api.engines()` và `api.build(board, ...)`; kiểm availability và `virtual_clock` trước chấm. Không có nhánh chọn hai id ESP32 cũ. Thông báo thiếu công cụ đang chung cho ESP32, nên runtime cần log rõ chip/công cụ thiếu để chẩn đoán được C3. |
| `bridge/compiler.py:97` trở đi | Native đọc `lang`, `sources`, `include_dirs`, `defines`, plan; không chọn Arduino/IDF theo id ESP32. Profile và define theo chip phải đủ, kể cả khi các shim dùng chung source. |
| `bridge/grade.py:919–937, 973` trở đi | Board hỗ trợ lab lấy từ `solutions`; starter lấy từ `starters`; engine/features từ adapter. Chỉ thêm board vào manifest chưa mở lab. Đường CLI/API phải cùng membership và quy tắc chấm. |
| `bridge/boards.py:34–56` | Samples là `/api/examples`, đọc `examples_dir` của từng profile; không có danh sách ESP32 riêng. Dùng thư mục đúng framework, giữ dự án nhiều file và metadata. |
| `bridge/runner.py:292–389` | `configure_inputs()` so danh tính board và wiring đã resolve để reset input/WS2812. Không giải GPIO theo chip ở bridge; giữ trách nhiệm này tại runtime. |
| `c-runtime/emu/api.py:19, 49–55, 67–88` | Tuple `ESP32` chỉ có hai id cũ; availability dùng chung `st["esp32"]`, features dùng chung `FEATURES["qemu"]`. Cần đăng ký bốn id mới và tính khả dụng theo chip. |
| `c-runtime/emu/build_esp32.py:30, 125–190, 230–260` | FQBN cố định; `prime()` chung một thư mục; parser link tìm `xtensa-esp32-elf-g++`; kiểm IDF bằng `board == "esp32_idf"`. Chỉ thêm tuple API sẽ khiến IDF S3/C3 đi nhầm nhánh và build dùng recipe ESP32 cũ. |
| `c-runtime/emu/qemu_runner.py:65–99, 224–236, 308, 346–359` | Hằng địa chỉ UART ESP32, bảng `ESP32_ADC1`, tìm `xtensa-esp32-elf-nm`, ghi PC qua `P0`, breakpoint độ dài 2, binary Xtensa và machine `esp32`. Cần rà toàn bộ đường kiến trúc/thanh ghi, không chỉ đổi binary/machine. |
| `c-runtime/emu/wiring.py:22`, `c-runtime/project/config.py:40–53, 1075, 1396` trở đi | Bảng ADC/clock và cảnh báo ADC2–Wi-Fi mang giả định ESP32 cũ. Bảng chân GPIO đúng nhưng ánh xạ ADC sai vẫn làm Run/chấm nhận sai giá trị. |
| `c-runtime/project/project.py:217–256, 291–303, 3466` | Auto-detect PlatformIO/`.ino`/`app_main()` trả id ESP32 cũ; `_norm_pin()` dựa `family == "esp32"` và manifest, nhưng gợi ý lỗi còn GPIO0…39; có danh sách board phổ biến riêng. Cần giữ board người dùng chọn, đọc chip từ metadata dự án nếu có, không nhận dạng S3/C3 chỉ từ cú pháp Arduino/IDF. |

Đề xuất giữ `family: "esp32"` cho cả ba chip để tương thích các nhánh chuẩn hóa chân/wiring hiện tại. Runtime chốt nguồn dữ liệu riêng cho chip (`esp32`, `esp32s3`, `esp32c3`) và framework (`arduino`, `idf`), trong profile hoặc bộ resolve do runtime sở hữu. Nếu thêm trường profile mới, thống nhất tên/schema với UI trước. Bridge chỉ chuyển tiếp/đọc dữ liệu cần thiết, không tự tách tên id bằng suffix để suy ra chip.

## 3. Hợp đồng engine và chấm QEMU theo chip

- Request giữ `engine: "native" | "emulator"`; `qemu` là loại backend metadata. `/api/boards` giữ dạng profile + `emulator: null | {emulator, available, features}`. Board có hỗ trợ emulator nhưng thiếu công cụ trả bản ghi `available: false`; không biến mất hoặc tự chuyển native.
- S3 phải kiểm riêng Xtensa S3/core libs/machine; C3 phải kiểm riêng RISC-V/core libs/QEMU riscv32/machine. Thiếu C3 không làm ESP32/S3 mất khả dụng. Việc người dùng đã đồng ý tải không đồng nghĩa công cụ đã cài đủ hoặc build/chạy thành công.
- `virtual_clock` chỉ quảng bá sau khi xác nhận `ready.clock == "virtual"`, `run/until`, `sync`, `time` và dừng đúng hạn. Giữ đơn vị ms, không đổi theo CPU 160/240 MHz. Thiếu feature thì bridge từ chối chấm như hiện tại; không dùng thời gian thực thay thế âm thầm.
- C3 cần cơ chế ghi PC và đặt breakpoint đúng kiến trúc; S3 cũng cần kiểm cách dừng hai nhân. Rà địa chỉ MMIO UART, giải symbol bằng `nm`, trạng thái FreeRTOS/idle, mailbox address/layout, điểm dừng và bước qua lệnh. Mailbox v9 có thể giữ nguyên giao thức mà vẫn cần sửa các chi tiết này.
- `FEATURES["qemu"]` là tính năng mô phỏng như `ws2812`, `ds18b20`, `virtual_clock`, không phải danh sách mọi ngoại vi silicon. Câu “trừ DAC/touch” chưa đủ: runtime phải chốt tính năng/API nào đang được quảng bá và phép gọi không hỗ trợ sẽ lỗi compile, báo unsupported hay có giới hạn nào. Không xóa/thêm token suy đoán ở bridge. Native hiện không công bố một danh sách features riêng; nếu cần thì phải chốt schema và nguồn runtime.
- Lab01–03 cần đủ `solutions` và `starters` cho cả bốn id; lab04 trở đi chưa khai báo phải bị từ chối. Lab01 chấm GPIO slot 0, không đổi thành LED RGB onboard. Lab02 kiểm BOOT theo nút slot, `btn.state=1` vẫn là nhấn; runtime chịu trách nhiệm mức điện kích thấp. Lab03 phải đáp ứng cả ADC, PWM và lệnh UART theo scenario hiện tại.

## 4. Cache build: phân biệt hai tầng

**Native bridge:** `bridge/build_cache.py:18–26` hash toàn profile, build rules, danh tính compiler, flags và nội dung runtime đã chép. `library_key()` còn chứa runtime key, lệnh dịch và dependencies. Vì vậy đã phân biệt id/define/profile giữa ESP32/S3/C3; cần test hồi quy chứ không thêm khóa chip thủ công vào bridge. Profile phải chứa đúng define `VHAL_ESP32_S3`/`VHAL_ESP32_C3` và source/include tương ứng. Không coi cache hit object runtime là cache toàn firmware hay bỏ dịch code người dùng.

**Firmware QEMU runtime:** `build_esp32.py` hiện dùng `C:/vhal-tools/esp32-prime/recipe.json` chung và đọc recipe tồn tại mà chưa đối chiếu target/version. Cache thư viện `esp32-lib` hash lệnh compile và dấu vết thư viện; lệnh khác nhau giúp tách target, nhưng không cứu được recipe đã chọn sai chip hoặc compiler/core bị thay tại cùng đường dẫn.

Đề xuất hợp đồng:

- Build mồi/recipe có namespace và dấu vết cấu hình theo chip, FQBN + các option, core/libs/toolchain version, ABI/flags và cấu hình flash/PSRAM/partition. Có thể chia sẻ Arduino/IDF cùng chip khi chứng minh recipe nền giống nhau; phần wrapper/IDF flags phải vẫn phân biệt.
- S3 N8R8 phải chốt flash size, PSRAM mode và partition/bootloader/offset; C3 4 MB dùng cấu hình riêng. Không dùng image 4 MB mặc định ESP32 cũ cho S3 chỉ vì link được.
- Invalidate recipe khi danh tính tool/config đổi, rồi invalidate object phụ thuộc recipe. Object cache chứa đủ danh tính compiler/core, include/define và dependencies; agent/link/image không lấy lẫn giữa target.
- Build song song khác chip không ghi đè build mồi/recipe; cùng target không đọc recipe dở dang. Cache thiếu/hỏng có thể rebuild, không trả object của target khác. Rà publish hiện tại ở runtime thay vì sao chép cơ chế cache bridge một cách máy móc.

## 5. Wiring, WS2812 và các điểm mơ hồ

### LED onboard và bus P3

P3 hiện chỉ có một `wiring.ws2812`, một luồng khung và `max:1`. M2 cần chốt rõ khi người dùng nối dải ngoài thì LED onboard còn được mô phỏng đồng thời hay không.

Đề xuất trong M2 giữ schema P3: mặc định bus là onboard GPIO48/GPIO8, count 1; ô onboard và widget là hai cách hiển thị cùng khung, không tạo hai thiết bị. Khi wiring chuyển sang dải ngoài, UI không tô LED onboard bằng khung dải ngoài; chỉ phản ánh LED onboard khi resolved pin trùng chân onboard. Muốn cả hai bus độc lập thì phải có hợp đồng mở rộng giao thức/identity riêng, không ngầm thêm trong M2.

`leds[0]` tiếp tục là LED rời GPIO2/GPIO3 theo chip; không đưa GPIO48/GPIO8 vào slot LED thường. Ví dụ `01_blink_rgb` phải kiểm độc lập màu WS2812 và GPIO. `RGB_BUILTIN`, `LED_BUILTIN`, `rgbLedWrite()` và shim NeoPixel cần có hành vi nhất quán giữa native/firmware, không biến `digitalWrite()` thành WS2812 ngoài quy tắc đã chốt. Khung giữ RGB theo P3; firmware/shim xử lý GRB, không đổi bridge sang GRB.

### Chân và mặc định

- Dòng S3 “GPIO0–21, 35–48 trừ …33–37” cần thay bằng tập chân cuối cùng của đúng module N8R8 và header, thống nhất bảng `pins`, caps, layout, H1/H2 và validator. Không để chân PSRAM thành chân trống chỉ vì nằm trong khoảng số.
- Câu “S3/C3 không có [chân chỉ vào]” cần kiểm lại, đặc biệt GPIO46 S3 trước khi cho capability `out`. Đây là điểm cần runtime xác nhận theo tài liệu chip/module; review này chưa coi bảng dự thảo là bằng chứng phần cứng.
- S3 đang trùng ADC slot 1 GPIO8 với I2C SDA GPIO8; phải đổi một bên và ghi wiring cuối cùng, không để đến lúc viết ví dụ mới lựa chọn. Chốt mọi slot còn lại, UART0 TX/RX, buzzer, servo và part mặc định; dùng quy tắc không lắp hiện hành khi thiếu chân C3, không tự nhân đôi chân cho đủ slot.
- Chốt ánh xạ GPIO → ADC unit/channel theo chip cho cả ADC slot và joystick; C3 GPIO5 ADC2 không được đưa qua bảng ADC1 ESP32 cũ. Giữ miền input bridge/scenario 0..4095 nếu hợp đồng chưa đổi; runtime chịu trách nhiệm API resolution/scale.
- BOOT/strap/USB/UART/onboard là thông tin và giới hạn khác nhau. Chốt reset mô phỏng khi BOOT đang nhấn: input UI có làm thay boot mode hay vẫn chạy firmware để học lab? Không để bài lab02 ngẫu nhiên rơi vào download mode. S3 chọn GPIO48 cố định thì phải ghi revision v1.0 nhất quán.
- Mỗi profile có ba ví dụ như 37.3: tổng 12 mục board-specific, tên/thư mục/nội dung Arduino và IDF đúng framework. Import dự án S3/C3, code một file và ví dụ nhiều file không được đổi board thành ESP32 cũ. Clock H2 cần phân biệt tối đa với mặc định build/reset; RAM/flash/PSRAM ghi rõ khả năng emulator thực sự có.

## 6. Test đề xuất sau khi chốt

Tạo `bridge/tests/test_phase_m2.py` khi triển khai; tách test hợp đồng dùng fake API khỏi tích hợp cần tool. Bản review này không tạo test/code.

| Nhóm | Điều kiện đạt |
|---|---|
| Manifest/API | Đủ bốn id, không trùng, giữ board cũ; `/api/boards` ghép đúng engine theo id. Manifest + API có board giả chứng minh bridge không phụ thuộc tên. Schema request/response giữ tương thích. |
| Engine/availability | Native cho cả bốn; metadata QEMU theo chip. Fake trường hợp chỉ C3 thiếu tool, thiếu `virtual_clock`, engine/board sai; lỗi không tự fallback. Kiểm log chỉ đúng tool/target thiếu. |
| Grade | Lab01 native trên **cả bốn id**, không chỉ một framework mỗi chip; bổ sung lab02/03 để bắt sai BOOT/ADC/PWM/UART. Membership lab01–03 đủ starter/solution; lab04 bị từ chối. Lời giải đúng đủ điểm, mutant sai chu kỳ/cực nút/scale bị phát hiện. |
| QEMU thật | Cùng lab01–03 trên từng id khi công cụ đủ; kiểm cold/warm build, đúng binary/machine/ELF target, `ready` virtual, tiến giờ/dừng/sync và kết quả lặp lại. Thiếu tool skip có lý do ở máy dev; nghiệm thu phải chạy đủ bốn id, không tính toàn skip là đạt. |
| Cache native | Cùng source build ESP32 → S3 → C3, cả Arduino/IDF: lần đầu miss theo profile, lần lặp hit; đổi define/runtime/compiler gây miss. Hành vi GPIO/ADC vẫn đúng chip sau hit. |
| Cache QEMU | Recipe/image/object không lẫn ESP32/S3/C3; Arduino/IDF dùng wrapper đúng. Đổi version/toolchain/FQBN/flash–PSRAM option làm invalidation; recipe hỏng và build song song không tạo artifact sai. Kiểm kết quả target/hành vi, không chỉ so chuỗi key. |
| Wiring/input | ESP32 → S3 → C3 và Arduino ↔ IDF reset input theo danh tính board, WS2812 không replay khung cũ/timer cũ; input hợp lệ mới trong lúc build vẫn theo quy tắc pending hiện hành. Hai node độc lập. Nhấn/nhả BOOT đúng; ADC/joystick đúng unit/channel. |
| WS2812 | Onboard count 1: đỏ/xanh lá/xanh dương đúng RGB, GPIO LED0 độc lập; snapshot sau status, reset/stop/reconnect không giữ màu cũ. Chuyển pin sang dải ngoài theo quyết định phần 5, không nhuộm màu onboard sai. Grade đọc mọi khung; Run giữ giới hạn P3 và độ trễ input ≤100 ms theo điều kiện P3. |
| Chân/config/import | GPIO48 S3 được resolve; chân không có/reserved và chân không xuất được bị từ chối đúng tầng. H1/H2 theo chip, strap/ADC/clock đúng; import giữ board S3/C3 đã xác định, framework không chọn nhầm hai id cũ. |
| Ví dụ/hồi quy | `/api/examples` có 3 ví dụ × 4 profile, đúng nội dung và metadata nhiều file. Build/ready và hành vi GPIO/RGB/ADC/I2C/OLED trên engine công bố; giữ ESP32 cũ, STM32 M1, grading clock và P1–P3. |

Phân công: runtime sở hữu chip/framework, bảng chân/ADC/clock, shim, tool discovery, recipe/cache firmware và runner QEMU; bridge giữ adapter dữ liệu, validation, vòng đời input/output và đường chấm; UI đọc profile và phản ánh đúng bus WS2812/board. Chốt các lựa chọn trên vào mục 37 trước khi triển khai, rồi dùng `check_boards`, `check_emu --only m2`, `check_labs`, `check_project`, bridge pytest, test UI và `coordination/m2_accept_final.py` làm bằng chứng đóng M2.
