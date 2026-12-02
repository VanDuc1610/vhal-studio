# Góp ý hợp đồng M3 — phía bridge

Ngày: 01/12/2026. Cơ sở: `PROJECT_SPEC.md` mục 38 (DỰ THẢO), đối chiếu tĩnh mã bridge và các API runtime mà bridge gọi. M2 đang hồi quy để đóng. Đây là góp ý trước triển khai, chỉ thêm tài liệu này; không sửa code, không tải/copy công cụ, không chạy build hoặc pytest. Các test dưới đây là đề xuất, chưa phải kết quả nghiệm thu. Thông tin chip/toolchain trong dự thảo được dùng làm đầu vào hợp đồng, chưa kiểm chứng bằng công cụ thật trong lượt này.

## 1. Kết luận và các điểm cần chốt trước triển khai

Bridge có thể lấy ba id AVR từ manifest mà không thêm allowlist. Tuy nhiên, chỉ thêm profile chưa đủ để Run: runtime chuẩn hóa chân, mã hóa wiring, Serial và H2 còn giả định chỉ có ESP32 hoặc STM32. Bridge hiện cũng chưa có nơi nhận/truyền kết quả có cấu trúc `avr_check`.

Đề nghị chốt sáu điểm:

1. API Python do runtime sở hữu để kiểm AVR, kiểu kết quả và lỗi native có cấu trúc; không bắt bridge tự gọi gcc hoặc phân tích stderr.
2. Kiểm đồng bộ hay bất đồng bộ: giới hạn native + 1 s không bảo đảm nếu phải đợi kiểm AVR 3 s. Khuyến nghị tác vụ riêng, có identity và snapshot.
3. Cùng một bộ file/board/option phải được dùng cho native và AVR; kết quả cũ không được gắn vào lần Run/analyze mới.
4. Chuẩn chân `D*`/`A*`, mã chân nội bộ, UART0–3, Serial Monitor và ADC 10 bit so với giao thức đầu vào 0–4095 hiện tại.
5. Import phân biệt nhận diện được họ AVR với nhận diện được chính xác Uno/Nano/Mega; `PORTB` không đủ chọn một id.
6. Chấm AVR là chấm native; lỗi kiểm firmware thật không làm mất điểm hoặc chặn chạy khi native build thành công.

## 2. Rà giả định trong bridge và runtime

Số dòng là vị trí ở thời điểm review, có thể đổi khi M2/M3 được cập nhật.

| Vị trí | Hiện trạng, tác động và đề xuất |
|---|---|
| `bridge/boards.py:10–19`, `bridge/server.py:528–534` | Board đọc từ manifest; HTTP trả toàn profile kèm `emulator=engines.get(id)`. Các trường `chip`, `framework`, `fqbn`, `logic_v`, `specs.eeprom_kb` tự đi qua nếu runtime cung cấp. Không cần danh sách AVR riêng tại bridge. |
| `bridge/emulator.py:48–68` | Native được chấp nhận sau khi kiểm board tồn tại. Emulator tra theo **id**, không theo family. Nhưng nhánh unavailable chọn thông báo Renode nếu backend là renode, mọi giá trị còn lại thành QEMU/ESP32. Bản ghi AVR unavailable sẽ báo sai nguyên nhân; cần ưu tiên reason do runtime trả. |
| `c-runtime/emu/api.py:19–20, 49–58, 77–105` | API hiện đăng ký STM32/ESP32 bằng tuple, chưa có AVR. Cần bản ghi unavailable cho từng id AVR nếu muốn UI hiện lý do M3b. Không gán AVR thành QEMU hay Renode chỉ để vừa schema cũ. `api.build()` phải từ chối AVR emulator rõ ràng. |
| `bridge/compiler.py:97` trở đi | Native dùng profile `lang/sources/include_dirs/defines` và plan; không chọn STM32/ESP32 theo family. Đây là điểm mở rộng tốt, cần profile AVR đầy đủ. `CompiledProgram` ở dòng 24–31 chỉ có executable/log/env/cache_hit; chưa có `avr_check` hay handle tác vụ kiểm. `CompilationError` chỉ giữ stdout/stderr. |
| `bridge/build_cache.py:18–26`, `bridge/compiler.py:173` trở đi | `runtime_key()` hash **toàn profile**, rules, compiler, flags và nội dung runtime đã chép. Đã phân biệt chip khi chip nằm trong profile; không cần thêm khóa chip thủ công. Không coi object-cache hit là đã kiểm AVR hoặc đã cache toàn sketch. |
| `bridge/grade.py:920–937, 973–1034` | Lab membership lấy từ `solutions`, starter từ `starters`; engine mặc định native, validate qua backend; không có family allowlist. Cần thêm ba id vào metadata lab01–03. Build dùng `compile_code()` trực tiếp, không đi qua `/api/run`, nên bổ sung kiểm chỉ ở server sẽ bỏ sót CLI/grade. Báo cáo hiện chỉ lấy stdout/stderr vào `build_log`. |
| `bridge/projects.py:analyze`, `bridge/server.py:339–364` | Adapter gọi analyze rồi plan và dựng lại response với các khóa cố định. Dù runtime thêm `avr_check`, adapter hiện sẽ bỏ trường đó. Multi-node có `nodes[id]`; không thể dùng một kết quả AVR chung cho cả hệ thống. Analyze runtime hiện được mô tả là nhanh, **không biên dịch** (`project.py:2238–2240`). |
| `bridge/server.py:580–615` | Run đợi artifact native rồi start runner, chỉ trả `{ok,message}` hoặc `{ok:false,error}`; chưa có endpoint build độc lập ở luồng này. Cần nêu chính xác “phản hồi build” là response `/api/run` và/hoặc kết quả API compiler nào. Không chuyển `avr_check.status:error` thành `CompilationError`. |
| `bridge/server.py:632–657`, `bridge/clients.py:24–58` | WS reconnect replay status/output/config hiện có, chưa replay AVR check. `avr_check` chưa là sự kiện critical, có thể bị loại khi hàng đợi đầy. Chỉ thêm một lần broadcast không đủ bảo đảm UI nhận kết quả. |
| `bridge/links.py:90–107, 217–221` | Router UART dùng cấu hình port/tx/rx/baud/frame do runtime phát, không hardcode family. Điều kiện chân đã biết phải ở mode `af`; shim AVR phải phát metadata tương thích để Serial1 đi qua G2, dù silicon AVR không có khái niệm AF giống STM32. |
| `c-runtime/project/project.py:289–305, 1962–1987` | `_norm_pin()` hiểu GPIO với ESP32, mọi board khác thành `PA*`; `_pin_id()` tương tự. `D13`, `A0` sẽ không qua đúng. I2C lấy `bus[3]` cho mọi non-ESP32, cần nhánh AVR rõ ràng. Đây là lỗi luồng thực thi, không chỉ nhãn UI. |
| `c-runtime/project/project.py:50–53, 785–795, 1948–1959, 2040–2042` | `SERIAL_UARTS` chỉ có STM32; `wiring.serial` khác rỗng bị từ chối ở AVR. Serial mặc định/encode còn dựa USART2. Cần định nghĩa AVR UART0 và Serial1–3 theo profile/chip, không dùng bảng chung theo family để cho Uno có thêm UART. |
| `c-runtime/project/project.py:202–256, 2310–2316` | PlatformIO mới hiểu các board cũ; `.ino` hoặc setup/loop suy ra ESP32 Arduino. Thông báo chọn board `.ino` còn ghi `esp32_arduino`. Bridge không nên tự nhân đôi bộ nhận diện; runtime cần sửa detect/normalize/plan cùng nhau. |
| `c-runtime/project/config.py:68–69, 1090–1110, 2041–2050` | `_family()` biến mọi non-ESP32 thành STM32; config_from_code chọn HAL, codegen chọn HAL hoặc `_gen_esp()`. Chỉ đổi family để vào nhánh Arduino vẫn chưa đủ: parser/generator ESP32 có ánh xạ GPIO/ADC, API clock và `Serial.begin(...,rx,tx)` riêng. AVR cần nhánh đúng hoặc trả unsupported có cấu trúc cho phần chưa làm. |
| `c-runtime/project/project.py:2595, 2790–2811` | H1 dùng biến esp và giải thích điện áp theo ESP32/STM32. Cần đọc `logic_v`, caps và giới hạn profile; không được mặc nhiên coi AVR là STM32 có chân FT, cũng không dùng 3,3 V cho AVR. |

Bridge trực tiếp không có nhánh `family == esp32 ? ... : stm32` trong các đường chính đã rà. Các giả định gây hỏng nhiều nhất nằm ở runtime mà bridge gọi; trách nhiệm sửa quy tắc chân/điện/codegen thuộc runtime, bridge giữ kiểm envelope và truyền kết quả.

## 3. Hợp đồng engine, native build và grade

- Giữ request `engine:"native"|"emulator"`. AVR chỉ native trong M3; yêu cầu emulator phải bị từ chối **trước build/spawn**, có lý do M3b, không tự chuyển engine.
- Đề xuất mỗi id AVR có metadata `{emulator:null, available:false, features:[], reason:"AVR chỉ hỗ trợ Mô phỏng nhanh trong M3; firmware thật thuộc M3b"}`. Đây là mở rộng schema cần runtime/UI thống nhất; không trả hai bản ghi QEMU/Renode trong map đang key theo board id. Tính sẵn sàng của avr-gcc không phải tính sẵn sàng của emulator.
- Lab01–03 có đủ `solutions` và `starters` cho cả ba id. Slot LED/nút/ADC giữ nghĩa scenario, không chuyển sang pin số Arduino trong JSON của bộ chấm. Lab không khai báo AVR vẫn bị từ chối.
- `avr_check.status:error|unavailable` là thông tin kiểm khả năng build cho chip thật, không thay `ok`, score, tests hoặc trạng thái running native. Native lỗi vẫn làm Run/grade thất bại như trước.
- Đề xuất grade kiểm một lần cho một bản nguồn, đính kèm vào báo cáo, không kiểm lại cho từng scenario/test worker. Báo cáo cần ghi `engine:"native"` để tránh hiểu điểm mô phỏng là xác nhận đúng kiểu số AVR. Chốt rõ grade sẽ đợi kiểm đến timeout riêng hay trả handle; CLI cần kết quả cuối hoặc trạng thái kiểm chưa hoàn tất được ghi rõ.
- Lỗi native `avr_reg_unsupported` phải có field diagnostics đi qua `CompilationError`/response lỗi nếu UI cần code/file/line; hiện chỉ nối chuỗi log không đáp ứng hợp đồng có cấu trúc. Không nhầm lỗi này với `avr_compile`: code dùng thanh ghi thật có thể vượt kiểm AVR nhưng native không hỗ trợ.

## 4. `avr_check`: khuyến nghị truyền bằng tác vụ riêng

### 4.1 API runtime và dữ liệu

Đề xuất runtime cung cấp hàm riêng, ví dụ `check_avr(board, files, *, timeout) -> dict` (tên cuối do Claude chốt). Hàm nhận nguồn dự án đã chụp cùng board/FQBN/option; runtime sở hữu merge `.ino`, include/library discovery, gọi toolchain, cache, đo bộ nhớ và ánh xạ dòng. Bridge chỉ điều phối và chuyển nguyên vẹn dict kết quả. Không đưa đường dẫn TEMP hoặc object native vào API kiểm AVR.

Nếu chọn đồng bộ, có thể thêm field vào artifact và response lỗi. Nhưng bắt `compile_code()` chờ kết quả đầy đủ sẽ buộc Run đợi nhánh chậm hơn; không thể đồng thời cam kết luôn native + 1 s khi nhánh AVR còn cần 3 s. Chốt một mô hình trong spec trước khi ba phía triển khai.

Khuyến nghị bất đồng bộ: khởi chạy native và check từ cùng snapshot, không đợi check để start firmware. Kết quả có sớm thì gắn vào HTTP; chưa xong thì trả `avr_check:null` kèm envelope trạng thái riêng, ví dụ:

```json
{
  "ok": true,
  "node": "main",
  "board": "uno_r3",
  "build_id": "opaque-id",
  "source_hash": "opaque-hash",
  "avr_check": null,
  "avr_check_state": "pending"
}
```

Khi xong, WS do bridge phát, không phải stdout firmware:

```json
{
  "type": "avr_check",
  "node": "main",
  "board": "uno_r3",
  "build_id": "opaque-id",
  "source_hash": "opaque-hash",
  "avr_check": {"status":"unavailable","tool":null,"flash":null,"ram":null,"diagnostics":[],"ms":0}
}
```

Các khóa identity/state ở ngoài payload; không thêm `pending` vào enum bốn status đã dự thảo. Cần thêm `reason` vào kết quả unavailable để giải thích thiếu công cụ/core, timeout hay lỗi hạ tầng; ví dụ trên chỉ minh họa envelope tối thiểu. Đề nghị `flash/ram:null` khi chưa đo được và `tool:null` khi chưa nhận diện được công cụ. Không dùng `used:0` giả hoặc `status:ok` cho trường hợp chưa kiểm.

### 4.2 Identity, vòng đời và reconnect

- `build_id` do server cấp khi nhận thao tác; response HTTP và event WS mang cùng id. Nếu event tới trước response, UI vẫn ghép được, không bỏ kết quả chỉ vì chưa có HTTP.
- Mỗi node giữ check hiện hành riêng. Snapshot/identity bao gồm nguồn tất cả file liên quan, board, chip, FQBN/options, cấu hình và dependency cần kiểm. Một hash chỉ nội dung editor hiện tại là thiếu.
- Run/analyze mới, đổi board, xóa node hoặc thay dự án phải hủy hoặc đánh dấu tác vụ cũ không còn hiện hành. Callback cũ không được ghi đè snapshot mới dù native đã stop/thoát. Chốt Stop: khuyến nghị giữ kết quả kiểm nguồn đang xem, hủy công việc còn chạy và không phát kết quả cũ vào lần Run sau.
- Reconnect gửi snapshot check mới nhất và identity cho từng node, kể cả khi firmware chưa chạy hoặc native build lỗi. Xếp event/check-state vào nhóm điều khiển được bảo vệ khỏi flood như status; giới hạn dung lượng diagnostics/log ở runtime theo schema đã thống nhất.
- Tác vụ phải có owner ở server lifespan, giới hạn số check đồng thời, timeout riêng và cleanup subprocess/temp cả khi cancel/disconnect/shutdown. Hủy `asyncio.to_thread` không tự dừng gcc đang chạy. Không giữ `operation_lock` suốt thời gian check; Run hiện đã giữ khóa trong giai đoạn native build/start.
- Không lấy `avr_check` do firmware người dùng in ra stdout làm kết quả kiểm đáng tin. Broadcast kết quả qua đường điều khiển riêng.

### 4.3 Analyze và lỗi

`project.analyze()` hiện không biên dịch; adapter còn dựng lại response cố định. Đề xuất giữ phần phân tích nhanh, khởi check riêng tại adapter/server khi đã xác định board và nguồn hợp lệ; response analyze có cùng `avr_check/avr_check_state/check identity`. Với nhiều board, đặt kết quả tại `nodes[id]`, top-level chỉ là bản cho node được trả theo hợp đồng hiện tại, không trộn các check.

Phải chốt chính sách một request analyze kiểm node được chọn hay mọi node AVR; khuyến nghị node được chọn để tránh mỗi lần phân tích UI khởi nhiều compiler. Analyze và Run cùng snapshot có thể dùng chung check đang chạy. Không tự nhét một build tốn giây vào mọi hàm runtime analyze đang được system/electrical gọi lồng nhau.

Native thất bại vẫn có thể trả check đã hoàn tất hoặc pending cùng identity; `avr_check.status:error` tự nó không làm analyze trả HTTP 400. Lỗi file/wiring/board thật sự vẫn giữ đường lỗi hiện tại. Các field mới phải đi qua cả nhánh thành công và nhánh lỗi, tránh mất chẩn đoán khi cần nhất.

## 5. Cache: phân biệt native, object AVR và kết quả kiểm

- Native bridge đã hash cả profile; Uno/Nano dù cùng chip vẫn khác id/profile, Mega khác chip/defines. Kiểm lại define/include/source AVR được copy đầy đủ. Nếu shim đọc file nằm ngoài các thư mục được copy/hash, phải đưa chúng vào dependency thay vì sửa key theo tên family.
- Cache object AVR do runtime sở hữu. Khóa `chip + version core/gcc` trong dự thảo chưa đủ nếu object được dịch với `ARDUINO_AVR_UNO/NANO/MEGA2560` hoặc variant khác nhau. Cần FQBN/options, variant, F_CPU, architecture/ABI flags, defines/includes và fingerprint core/toolchain; chỉ chia sẻ object giữa Uno/Nano khi chứng minh recipe/object tương đương.
- Cache thư viện cần phân biệt kiến trúc AVR/native, compiler/core, source/header và options thực tế. Không đưa object host vào linker AVR khi dùng chung thư viện Arduino.
- Cache **kết quả kiểm sketch** là tầng khác: hash toàn dự án/dependencies, target và phiên bản bộ ánh xạ diagnostics. Thay source/header/library hoặc tool/core tại cùng đường dẫn phải invalidation. Không cache unavailable vô hạn; cài lại công cụ rồi cùng sketch phải kiểm được.
- Publish cache nguyên tử, không đọc object/metadata đang viết. Build song song Uno/Nano/Mega không ghi chung thư mục output; file hỏng thì rebuild. Cache hit vẫn trả diagnostics và memory đúng bản nguồn; `ms` cần ghi rõ thời gian lần lấy kết quả hay lần biên dịch gốc.

## 6. Chân, Serial, ADC và import cần làm rõ

### Serial/UART và G2

Chốt tên canonical trong `uarts`: khuyến nghị `UART0`…`UART3`, API sketch tương ứng `Serial`, `Serial1`…`Serial3`. Serial Monitor mặc định UART0; không tự chuyển sang Serial1 khi code chỉ dùng Serial1, vì bài nghiệm thu cần Serial1 là đường liên board còn USB-UART vẫn riêng. Uno/Nano không chấp nhận UART1–3. `wiring.serial` nếu cho phép đổi phải định nghĩa rõ tập giá trị và encode, còn nếu cố định thì cần bỏ yêu cầu serial explicit khỏi wiring mặc định để không bị validator hiện tại từ chối.

Giữ giao thức `uart_cfg/uart_wire/uart_rx` và chuẩn pin `D18/D19` thống nhất profile, event và system endpoint. Runtime cần công bố port number, baud/frame, direction và cấu hình chân trước byte đầu; router hiện đòi `af` cho chân UART đã biết mode. TX/RX LED chỉ theo byte UART0, không theo raw stderr, metadata `uart_cfg` hay Serial1–3. Serial Monitor và UART qua G2 không được nhân đôi echo hoặc trộn output.

### ADC, điện và hạn chế mô phỏng

Bridge input/replay hiện nhận `adc.val` 0–4095 (`runner.py:91–92`) và joystick cùng thang; đây khác `analogRead` AVR 0–1023. Đề xuất giữ wire protocol tương thích, runtime đổi từ mức đầu vào chuẩn hóa sang điện áp theo profile rồi sang ADC 10 bit/reference. Spec cần ghi công thức, rounding/clamp và các điểm 0/giữa/max, nhất là khi INTERNAL 1,1 V/2,56 V. Nếu đổi wire protocol sang mV thì phải có version và cập nhật grade/UI/replay đồng bộ, không âm thầm đổi ý nghĩa `val`.

`A0` và digital 14 cùng chân trên Uno/Nano; Mega A0 có ánh xạ riêng từ profile. Chuẩn hóa alias phải phát hiện trùng dây. Nano A6/A7 chỉ ADC, dùng digital phải báo lỗi caps. H1 đọc logic_v/caps, điện áp nguồn và pull-up thực tế; không chỉ đổi tên cảnh báo STM32 thành AVR. Dòng giới hạn cổng và điều kiện `vmax` nên là dữ liệu runtime/profile có test, bridge không tự thêm số điện học.

Câu “word/unsigned int … không bị đổi” ở 38.3 cần viết rõ: `word` là typedef 16 bit; `unsigned int` native vẫn theo ABI host, không bảo đảm 16 bit. Kiểm AVR chỉ phát hiện một số nguy cơ, không biến native thành mô phỏng ngữ nghĩa AVR và không bảo đảm phát hiện mọi overflow. Trường hợp gán `millis()` vào `int` cần fixture xác nhận warning/heuristic thực tế, không giả định các cờ đã liệt kê luôn bắt được.

### Import

`PORTB`/`DDRD` hoặc include `avr/*` chỉ nhận diện họ, không đủ phân biệt Uno/Nano/Mega. Khuyến nghị: metadata explicit trong dự án được báo kèm nguồn/lý do; FQBN/PlatformIO board cụ thể ánh xạ qua runtime; dấu hiệu chỉ đủ họ thì giữ board AVR hiện chọn hoặc đề nghị chọn, không tự suy ra Uno. `platform=atmelavr` thiếu board cũng chỉ đủ họ.

`.ino` trơn giữ board hiện chọn phải được truyền từ UI vào analyze/plan, không chỉ dùng override sau khi runtime đã analyze điện/wiring theo ESP32 mặc định. `bridge/projects.py:analyze()` hiện gọi `project.analyze(files)` trước rồi mới chọn board cho plan; cần runtime có effective-board thống nhất hoặc adapter dùng API mới, tránh `analysis.board` khác `plan.board` và electrical của board sai. Đổi board tạm khi import không được lặng lẽ sửa metadata vhal.json.

Chốt precedence khi FQBN, PlatformIO, vhal.json và board chọn xung đột; trả cảnh báo rõ thay vì hai nhánh nhận diện khác nhau. `sketch.yaml` phải sống qua normalize/ignore và không bị đưa vào compile units. Nhiều environment/profile trong file phải chọn rõ hoặc báo mơ hồ. Bridge chỉ validate envelope, không viết thêm detector AVR riêng.

## 7. Schema diagnostics và phép đo cần bổ sung

- Chốt đường dẫn file tương đối dự án, line/col bắt đầu từ 1, cách biểu diễn chẩn đoán linker/tool không có vị trí; không nhảy đến dòng TEMP. `.ino` ghép nhiều tab và generated wrapper cần `#line`/source map; header và thư viện vẫn giữ đúng file gốc.
- `status` ưu tiên error > warn > ok; unavailable dành cho không thể kiểm do hạ tầng, không dùng cho lỗi sketch. Xác định timeout/internal exception trả unavailable + reason; không biến thành lỗi native.
- Flash/RAM là byte dùng cho chip thật. Phải quy định cách đo sau link và khi link lỗi do tràn: vẫn cần số used/max hoặc null có lý do. RAM tĩnh không gồm stack/heap; ngưỡng cảnh báo “>75%” khác đúng 75%. Giới hạn flash nên lấy cấu hình build/FQBN, không chỉ `specs.flash_kb` gồm cả bootloader.
- Fixture `char buf[3000]` có thể bị tối ưu bỏ nếu không được dùng. Test tràn RAM cần giữ symbol thực sự và xác nhận bằng size/map; không kết luận chỉ từ kích thước trong source.
- Servo/SPI và thư viện: 38.4 liệt kê thư viện core + thư viện đã cài, nhưng 38.3 còn có Servo; chốt nguồn thư viện thực tế sẵn offline và cách chọn architectures. SoftwareSerial có thể kiểm AVR thành công nhưng native phải báo unsupported; không coi đó là inconsistency của check.

## 8. Đề xuất test và điều kiện nghiệm thu bridge

Đặt kiểm giao thức bằng backend giả trong `bridge/tests/test_phase_m3.py`; test toolchain thật tách rõ điều kiện có công cụ, không dùng mock để tuyên bố đạt kiểm AVR thực.

| Nhóm | Ca kiểm và kết quả cần đạt |
|---|---|
| Manifest/engine | `/api/boards` đủ ba id và field mới, 4 ví dụ/id; native hoạt động; emulator Run/grade bị từ chối với reason M3b trước build/spawn. Thiếu avr-gcc không đổi availability native. |
| Lab/grade | lab01–03 đủ starter/solution; chấm solution cả ba board bằng native; lab ngoài membership bị từ chối; check error/unavailable không làm giảm điểm, native lỗi vẫn fail. Check đúng một lần/build. |
| Native wiring | Run profile mặc định và wiring tùy chọn với D/A; alias trùng chân; Nano A6/A7 digital fail, analog pass; I2C đúng Uno/Mega; INPUT_PULLUP đúng nghĩa `btn.state=1`; ADC 0/giữa/4095 đúng reference. |
| Payload | Bốn status đi qua Run/analyze/grade nguyên vẹn, có memory/diagnostics/unknown optional field; kiểm không có vị trí; native failure kèm check; non-AVR không phát check giả. Multi-node tách đúng node/board. |
| Thời gian | Native nhanh hơn check; firmware running không chờ check quá ngân sách đã chốt; check có trước/sau HTTP đều ghép được; chỉ tính build latency, tách ready timeout. Đo cache ấm, cache lạnh và thiếu tool riêng. |
| Race/lifecycle | Run A rồi B, analyze khi Run đang kiểm, đổi Uno→Mega, xóa node, Stop/cancel/disconnect/shutdown; check A hoàn tất muộn không ghi đè B, không rò gcc/temp; giới hạn concurrency hoạt động. |
| WS | Kết quả sau ready; reconnect nhận snapshot; UART flood không làm mất check; event có build_id/source_hash; stdout firmware giả event không sửa kết quả kiểm; không trộn giữa hai node AVR. |
| Cache | Uno/Nano/Mega cùng source không lấy lẫn target; sửa sketch/header/library/define/core/compiler đổi key; warm/cold payload tương đương; cache hỏng và concurrent publish an toàn; unavailable rồi công cụ xuất hiện được kiểm lại. |
| Diagnostics thật | `04_int16` báo đúng file/dòng; sketch nhiều tab/header; unsupported register native có code/dòng, check AVR độc lập; millis→int có hành vi được chốt; warning gcc khác giữ level/raw. |
| Memory thật | Buffer sống 3000 byte: Uno/Nano báo avr_ram_full nhưng native chạy, Mega không tràn; RAM đúng/bên trên 75%, đúng/vượt max; flash tràn; link lỗi vẫn có kết quả hợp lệ và không bịa used=0. |
| Import | FQBN ba board, PlatformIO board cụ thể, platform-only, PORTB/include-only, `.ino` trơn với board AVR/ESP32 đang chọn; metadata xung đột, nhiều env, sketch.yaml qua normalize; analysis/plan/electrical cùng effective board. |
| G2/Serial | Mega Serial1 D18→Uno D0, chiều ngược D1→D19, chung GND, baud/frame giống/khác; Serial Monitor UART0 riêng; restart xóa config UART cũ; TX/RX LED không bị Serial1/raw kích nhầm. |
| H1/H2/hồi quy | logic_v 5 V, module 3,3 V, weak_pullup theo spec; clock 16 MHz read-only; config report/codegen Arduino không sinh HAL/ESP32; STM32/ESP32 M1/M2, generic, multi-node, stop/replay và grade cũ không lỗi mới. |

Thứ tự đề nghị: chốt envelope và API kiểm → sửa runtime family/pin/serial/config → Uno end-to-end → Nano → Mega/G2 → test tích hợp công cụ thật và hồi quy. Chưa nên khóa hợp đồng chỉ bằng việc ba profile xuất hiện trong `/api/boards`.
