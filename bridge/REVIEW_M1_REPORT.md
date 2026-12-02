# Báo cáo M1 — bridge

Ngày: 01/12/2026. Căn cứ: `coordination/BRIEF_M1_CODEX.md` và `PROJECT_SPEC.md`, mục 36 đã chốt.

## Kết quả

Đã rà phần bridge và thêm `bridge/tests/test_phase_m1.py`: 10 hàm test, 20 trường hợp sau khi tham số hóa. Chỉ tạo hai file trong `bridge/` (bộ test và báo cáo này); không sửa runtime, UI hay hợp đồng. Không tạo file tạm.

Không cần sửa mã chạy bridge: các luồng được rà hiện đã độc lập với tên Nucleo. Không thêm allowlist board, schema API hay quy tắc ánh xạ chân mới.

| Luồng đã rà | Kết luận từ mã nguồn |
|---|---|
| `boards.py`, `/api/boards` trong `server.py` | Đọc toàn bộ profile từ manifest, ghép `emulator` theo id từ backend; giữ nguyên schema. Không tự công bố `features` native. |
| `emulator.py` | `validate()` kiểm board trong manifest và metadata từ `api.engines()`. Chấm emulator bắt buộc `virtual_clock`; thiếu engine/công cụ thì báo lỗi. |
| `compiler.py` | Lấy include, source, define và ngôn ngữ từ profile. Ngoại lệ `generic` trong kiểm phiên bản GCC không giới hạn danh sách STM32. |
| `grade.py`, `/api/labs`, `/api/grade` | Danh sách hỗ trợ lấy từ khóa `solutions`; starter đọc theo metadata. Bộ chấm từ chối board ngoài lab trước khi biên dịch. Scenario dùng slot LED/nút/ADC/PWM, không dùng mã chân PA/PD. |
| `/api/examples`, `boards.list_examples()` | Duyệt `examples_dir` từng profile; không giả định thư mục Nucleo. Giữ cách trả ví dụ một file, nhiều file và multi-board. |
| `runner.py` | Giữ `btn.state` là nhấn/nhả; không tự đảo mức điện. Reset input theo board/wiring đã resolve, giữ quy tắc input người dùng đặt riêng cho lần chạy kế tiếp. |
| `build_cache.py` | Khóa cache hash toàn profile, define/flags, nội dung runtime và nhận dạng compiler; không dùng khóa chung cho họ F4. |
| Test cũ | `test_boards.py` lấy `PROFILES` và `EXAMPLES` từ dữ liệu. Các phép so danh sách/số lượng đã thấy đều dựa manifest/metadata, không khóa số board hiện hữu. Giữ nguyên test cũ. |

## Bộ test mới

| Test | Điều kiện kiểm |
|---|---|
| Manifest và API boards | Hai id mới, id không trùng, board cũ còn tồn tại; model/layout, LED Discovery, cực nút, ADC và chú thích onboard. API chuyển tiếp nguyên profile cùng engine. |
| Board giả `custom_m1_board` | Thêm vào manifest riêng của fixture; API boards/examples, native/emulator validation và lệnh compiler chấp nhận id chưa biết trước. Compiler dùng plan đã resolve để không sửa manifest thuộc runtime. |
| Engine | Metadata Renode của hai board có `virtual_clock` và `ds18b20`, không có `ws2812`; native không bị phụ thuộc availability emulator. Kiểm lỗi thiếu clock ảo, công cụ, engine, tên engine sai và board không tồn tại. |
| Lab | Tập F401 bằng F411 và có lab01; F407 đúng lab01–03, đủ starter/solution. Không lọc `/api/labs` ở server theo board vì schema hiện trả toàn bộ lab cùng trường `boards`. |
| Từ chối lab04 F407 | Kiểm cả gọi bộ chấm trực tiếp và HTTP; compiler được thay bằng hàm làm test thất bại nếu bị gọi. |
| Lời giải thật | Lab01 F401 và lab01–03 F407 trên native, cùng các ca Renode khi khả dụng. Dùng nguyên scenario lab, bao gồm PWM/ADC/UART của lab03. |
| Cực tính nút | Cùng `btn.state=0/1/0` nhưng đọc HAL PC13 kích thấp và PA0 kích cao phải ra mức điện tương ứng, quan sát qua LED slot 0. Kiểm native và Renode khi có. |
| Ví dụ | `/api/examples` có đúng 6 F401 và 5 F407, tên không trùng, đủ thứ tự 01–06/01–05 và có nội dung. |
| Chuyển board | Sau khi đã chạy Nucleo và nhận input nút/ADC/nhiệt độ/cân/RTC, giữ cùng board không reset; đổi sang Discovery đưa input về mặc định. |
| Cache | F411/F401/F407 có khóa khác nhau; đổi define F401 làm đổi khóa. |
| Ngoại vi không có | Biên dịch native F401 tham chiếu TIM6 phải ném `CompilationError`, stderr chứa TIM6. Tắt cache trong ca này. |

Các ca chấm lời giải có **`skipif` riêng từng board/lab** nếu runtime chưa khai báo `solutions`, theo brief. Test metadata lab vẫn kiểm hợp đồng nghiêm ngặt, không skip để che thiếu khai báo. Test tích hợp native skip khi không tìm thấy compiler; Renode skip khi công cụ/`virtual_clock` chưa sẵn sàng.

## Rà F103 trong phạm vi M1

Tại lần đọc dữ liệu để lập báo cáo, `bluepill_f103` chưa được khai báo trong `solutions` của lab01–09; vì vậy **không có lab được công bố hỗ trợ**. Không suy ra hỗ trợ chỉ từ khả năng compile F1. Các lý do dưới đây là đánh giá cấu hình/lời giải hiện tại, không phải kết quả chạy thử hay khẳng định chip không thể làm bài:

| Lab chưa hỗ trợ | Lý do cần bản chuyển riêng trước khi công bố |
|---|---|
| lab01 | Lời giải STM32 hiện dùng LED PA5 của Nucleo; F103 mặc định dùng PC13 kích thấp. Chưa có starter/solution F103. |
| lab02 | F103 không có nút trong wiring mặc định; cần chọn chân, cực tính và lời giải chống dội phù hợp. |
| lab03 | Cần ánh xạ ADC/PWM F1 và lời giải UART đáp ứng đủ scenario; không dùng nguyên ngoại vi/LED Nucleo. |
| lab04 | Cần lời giải UART/điều khiển LED theo wiring F103 và kiểm toàn bộ scenario. |
| lab05 | Cần lời giải timer HAL F1, ánh xạ LED/buzzer/TM1637/LM75 và kiểm scenario. |
| lab06 | DHT mặc định của F103 bị tắt; cần wiring, starter/solution HAL F1 và kiểm LCD/DHT. |
| lab07 | Wiring lab có PC0/PC1 và lời giải Nucleo; cần thiết kế lại chân cân/nút và kiểm servo/LCD/RTC cho Blue Pill. |
| lab08 | Wiring/solution cố định theo Nucleo (PA5/PB5, PA10, buzzer PB4); cần bản F103 đã kiểm LCD2004/DS1307 và toàn bộ hành vi. |
| lab09 | Wiring có PC0–PC4 cùng nút PC13 của Nucleo, không phù hợp để giữ nguyên trên Blue Pill; cần phân bổ lại chân và lời giải F1. |

Thư mục ví dụ F103 tại lúc rà mới có `01_blink_uart.c` và `02_pir_relay_ldr/`. Chưa thấy các ví dụ P1/P2a/P3 được nêu ở 36.4 (`13_p1_inputs_mix`, `14_p2a_env_light`, `18_p3_onewire_neopixel`). Đây là phần runtime cần hoàn tất/giải trình; bridge không tự tạo hay quảng bá thay. Hợp đồng P3 vẫn là native đủ DS18B20/WS2812 nếu có ví dụ hợp lệ, Renode chỉ hỗ trợ DS18B20 và không quảng bá WS2812.

## Kiểm chứng và việc bàn giao

Đã đọc mã nguồn, đối chiếu manifest bằng PowerShell và kiểm số mục ví dụ: F401 = 6, F407 = 5. Runtime đang được cập nhật song song: ở lần đọc metadata gần nhất F401 đã có lab01–09, F407 chưa có lab nào. Các ca lab F407 sẽ được bỏ qua có lý do khi chưa khai báo; test tập lab sẽ phát hiện phần còn thiếu nếu chạy ở trạng thái đó.

**Không chạy Python venv, pytest, compiler hay Renode**, đúng chỉ dẫn môi trường trong prompt/brief. Chưa có kết quả pass/fail thực thi hoặc kiểm cú pháp bằng Python; không kết luận M1 đã nghiệm thu. Workspace không có repository Git để lấy diff/status.

Claude chạy từ thư mục gốc sau khi hoàn tất runtime:

```powershell
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m1.py -q -rs
bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -rs
```

Cần xem từng lý do skip; máy nghiệm thu có Renode phải thực sự chạy các ca emulator. Việc đóng M1 còn phụ thuộc các check runtime/UI và `coordination/m1_accept_final.py` theo mục 36.7.
