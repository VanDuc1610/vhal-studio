# Báo cáo M3 — module kiểm tra AVR

Ngày: 02/12/2026. Phạm vi: brief `coordination/BRIEF_M3_CODEX_AVRCHECK.md` và `PROJECT_SPEC.md` mục 38.4.

## Kết quả

Đã tạo đúng ba file được giao:

- `c-runtime/project/avr_check.py`: API `avr_check(profile, files, *, timeout=30, cancel=None, root=None)` độc lập.
- `c-runtime/tests/avr_check_selftest.py`: self-test Python thường, không cần pytest và không đọc `boards.json`.
- Báo cáo này.

Không sửa `project.py`; phần tích hợp do Claude thực hiện theo brief. Caller truyền profile và tập file đã lọc theo node.

Module gọi trực tiếp `avr-g++`, `avr-gcc`, `avr-ar`, `avr-size`; không dùng arduino-cli, không tải mạng. Các nguồn được chép vào thư mục tạm ASCII trước khi biên dịch. Ghép `.ino`, thêm Arduino.h, prototype đơn giản và `#line`; giữ đường dẫn tương đối của file người dùng trong diagnostics. File core/thư viện được ánh xạ thành `<core>/...`, `<lib>/Name/...`.

Thư viện được tìm theo include và kiến trúc AVR, gồm thư viện kèm core và kho offline `C:\vhal-tools\arduino-libs`. Phụ thuộc Wire của LiquidCrystal_I2C đã được kiểm chứng. Servo dùng stub đủ các API trong brief và phát `avr_lib_stub` mức info.

Core/thư viện được biên dịch thành object cache rồi gom vào archive để linker chỉ lấy phần được tham chiếu. Cờ cảnh báo theo đặc tả áp dụng cho sketch và thư viện. Riêng core thêm `-Wno-unused-parameter` vì core 1.8.7 có tham số placement-new cố ý không dùng; nhờ đó Blink không bị cảnh báo từ chính core. Các cảnh báo khác vẫn được giữ.

Flash/RAM đọc từ ELF bằng `avr-size -A`. Khi link lỗi, cố lấy số từ báo cáo vùng nhớ của ld, nếu thiếu thì giữ `used: null`. Chẩn đoán bao gồm tràn int16, compile/link, đầy flash/RAM, RAM tĩnh trên 75%, Servo stub và các cảnh báo gcc khác.

Cache ở `%TEMP%/vhal-avr-cache`, khóa gồm target/FQBN, variant, defines/cờ, metadata toàn cây core/toolchain/thư viện và phiên bản bộ ánh xạ; cache kết quả thêm nội dung mọi file đầu vào. Ghi qua file/thư mục tạm riêng rồi `os.replace`, tránh dùng chung output khi build đồng thời. Không cache `unavailable`.

Tiến trình được kiểm tra định kỳ bằng Popen/poll. Hủy hoặc timeout sẽ kill/reap tiến trình và thoát qua TemporaryDirectory để dọn thư mục sketch.

## Kiểm chứng thực tế

Đã chạy self-test với `avr-gcc 7.3.0`, core `arduino:avr 1.8.7` cài tại `C:\vhal-tools\avr`: **17 PASS, 0 FAIL**, exit code 0.

| Kiểm tra | Kết quả |
|---|---|
| Blink `ok`, flash/RAM có số | PASS |
| `300 * 200` → `avr_int16`, file/dòng chính xác | PASS |
| So sánh int với 40000 → `avr_int16`, file/dòng chính xác | PASS |
| Mảng volatile 3000 byte trên Uno → `avr_ram_full` | PASS |
| Cùng mảng trên Mega không tràn | PASS |
| `WiFi.begin()` → `avr_compile` đúng dòng | PASS |
| Servo stub đủ API, có `avr_lib_stub` | PASS |
| LiquidCrystal_I2C, kéo theo Wire | PASS |
| Cùng mã lần hai `cached:true`, nhanh hơn và dưới 3 giây | PASS |
| Nano dùng variant eightanaloginputs | PASS |
| Ghép nhiều ino, prototype gọi hàm định nghĩa sau, cpp/header thư mục con | PASS |
| RAM tĩnh trên 75% → `avr_ram_low` | PASS |
| Hai mảng PROGMEM vượt flash Uno → `avr_flash_full` | PASS |
| Env trỏ toolchain trống → unavailable, không cache | PASS |
| Hủy trước khi chạy | PASS |
| Timeout | PASS |
| Hủy ngay sau khi gcc khởi chạy, tiến trình kết thúc và thư mục sketch được dọn | PASS |

Đo bổ sung sau chỉnh sửa cuối: Blink **1058 byte flash, 9 byte RAM**; cache object đã ấm nhưng sketch mới mất **2088 ms**; lần hai cùng mã mất **228 ms**, `cached:true`. Không còn thư mục sketch `vhal-avr-*` sau khi trả về; chỉ còn `vhal-avr-cache` đúng thiết kế.

Lệnh chạy trong PowerShell:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:TEMP = 'C:/vhal-tools/avr'
$env:TMP = $env:TEMP
python -B c-runtime/tests/avr_check_selftest.py
```

Sandbox hiện đặt TEMP mặc định vào `.agent_tmp` bên dưới `vọc_code`, có ký tự ngoài ASCII. Chạy với thiết lập mặc định trả `unavailable` kèm lý do yêu cầu TEMP ASCII. Lệnh trên chỉ thay env của phiên kiểm thử và dùng vùng công cụ được phép ghi; không sửa cấu hình hệ thống. Runtime triển khai cũng cần TEMP ASCII.

## Hạn chế và điểm tích hợp

- Sinh prototype bằng regex cho các kiểu trả về phổ biến và hàm Arduino thông thường. Với template, kiểu tự định nghĩa, macro/điều kiện tiền xử lý hoặc tham số mặc định phức tạp, người dùng cần khai báo prototype rõ ràng. Đây không phải bộ tiền xử lý Arduino đầy đủ.
- Phát hiện thư viện dựa trên include dạng literal; chưa mô phỏng đầy đủ thứ tự ưu tiên và tiền xử lý của arduino-builder. Include trong nhánh tiền xử lý không hoạt động vẫn có thể làm chọn thêm thư viện.
- Tên file nguồn đầu vào phải ASCII; đường dẫn thư mục dự án có dấu được xử lý bằng cách chép nguồn vào TEMP. Không tự tách các node từ toàn bộ dự án.
- Fingerprint cache dùng đường dẫn/kích thước/mtime_ns; thay nội dung nhưng cố tình giữ nguyên cả kích thước và mtime sẽ không vô hiệu object cache.
- RAM chỉ là `.data + .bss`, chưa tính stack/heap. Servo stub làm số flash thấp hơn thư viện thật. Các cờ theo hợp đồng không bảo đảm số byte giống mọi cấu hình Arduino IDE khác.
- Đã kiểm tra hủy khi có tiến trình thật và cache tuần tự; chưa stress-test nhiều caller đồng thời. Ghi cache dùng publish nguyên tử để hỗ trợ trường hợp đó.
- Không chạy hồi quy toàn dự án vì thay đổi được giới hạn ở module độc lập và self-test; chưa kiểm chứng luồng bridge/UI hoặc tích hợp vào `project.py`.
