# Báo cáo P2a — Bridge

Ngày: 30/11/2026.

Đã triển khai phần bridge theo `coordination/BRIEF_P2A_CODEX.md` và PROJECT_SPEC mục 32, đặc biệt 32.4, 32.6. Chỉ sửa/thêm file trong `bridge/`; không sửa runtime, UI, coordination hoặc PROJECT_SPEC.

## Nội dung triển khai

### Tin vào và chuyển tiếp

- `runner.py`: thêm allowlist cho `bme280` và `bh1750`, dùng bảng `I2C_SENSOR_FIELDS` chung với phần kiểm bước chấm.
- BME280: `temp` −40000..85000 m°C, `hum` 0..100000 m%RH, `press` 30000..110000 Pa. BH1750: `lux` 0..100000.
- Chỉ nhận số nguyên thực sự (`type(value) is int`), không nhận bool, float, chuỗi hoặc null. Phải có ít nhất một trường cảm biến hợp lệ; nếu bất kỳ trường cảm biến được gửi nào sai thì bỏ cả tin trước khi sửa cache hoặc gửi stdin.
- Payload firmware chỉ còn `type` và các trường cảm biến được phép, loại bỏ `node` và metadata. Việc chọn runner theo `node` dùng luồng G1 sẵn có; node không tồn tại bị bỏ qua.

### Cache, phát lại và input_state

- Mỗi runner có cache riêng cho từng thiết bị, từng trường. Tin một phần chỉ ghi đè trường được gửi; không điền giá trị mặc định vào cache.
- `input_state` luôn có `bme280: {}` và `bh1750: {}` khi chưa đặt giá trị; chỉ chứa những trường đã đặt sau đó. Snapshot là bản sao sâu, không làm thay đổi cache.
- Sau `ready` đầu tiên, phát lại các trường đã cache trước `sync`. Không phát lại lần hai khi firmware phát thêm `ready`. Giá trị 0 vẫn được phát lại.
- `server.py`: mọi tin P2a hợp lệ đều broadcast `input_state` của đúng node, kể cả khi firmware đang dừng. Client mới nhận hai cache này trong snapshot ban đầu như các input cũ.
- `configure_inputs`: xóa cache thiết bị khi đổi địa chỉ, tháo thiết bị hoặc đổi bus/chân SDA/SCL. Thiết bị khác giữ nguyên nếu danh tính không đổi. Đổi board xóa cache cũ của cả hai thiết bị.
- Giữ đúng ngoại lệ mục 16.6 như P1: trường được đặt khi không có firmware chạy là giá trị cho cấu hình sắp chạy, được bảo vệ riêng từng trường kể cả khi đổi board. Không bảo vệ nhầm các trường cũ của cùng thiết bị. Chỉ tiêu thụ bảo vệ sau khi khởi chạy thành công; lỗi spawn không làm mất giá trị cho lần chạy tiếp.

### Bước chấm

- `grade.py`: thêm `{"bme280": {"temp"?, "hum"?, "press"?}}` và `{"bh1750": {"lux": ...}}`.
- Kiểm kiểu/range bằng cùng validator với WS; kiểm thêm khóa lạ và hình dạng bước bằng cơ chế scenario hiện có. Thông báo lỗi có ngữ cảnh bước và câu tiếng Việt.
- Bước hợp lệ gửi đúng một tin, không tự chờ hoặc đổi thời gian ảo; có mô tả tiếng Việt và hỗ trợ `desc`.
- Mỗi test chấm vẫn tạo tiến trình firmware mới, vì vậy bắt đầu ở mặc định runtime: 25000 / 50000 / 101325 / 100. Không đưa cache của phiên tương tác vào tiến trình chấm. Không mở rộng `initial` ngoài hợp đồng 32.4.

## Test đã viết

File mới: `bridge/tests/test_phase_p2a.py`, gồm 15 hàm test với nhiều bộ tham số:

1. Giá trị biên của cả bốn trường, lọc metadata khỏi payload.
2. Một trường sai làm bỏ cả tin, không đổi cache và không gửi stdin; bao gồm bool, float, chuỗi, null, list, object và giá trị ngoài biên.
3. Tin thiếu trường hoặc chỉ chứa khóa lạ bị bỏ.
4. Gộp trường, cache thưa, giữ giá trị 0, snapshot độc lập.
5. Firmware giả qua pipe thật: Run → Stop → Run, phát lại trước sync, không lặp khi ready lần hai, lọc payload lúc chạy.
6. Đổi địa chỉ từng cảm biến, tháo BME280, đổi bus/SDA, đổi board; xóa đúng cache và thao tác không đổi cấu hình không làm mất cache.
7. Ngoại lệ 16.6 riêng từng trường khi dừng và khi đổi board.
8. Spawn lỗi vẫn giữ giá trị cho cấu hình tiếp theo.
9. WS nhiều node, hai client cùng nhận state, input lúc dừng/lúc chạy, reconnect, bỏ tin sai và node lạ bằng UART barrier.
10. Run sau đổi địa chỉ broadcast cache đã xóa và không phát lại dữ liệu cũ.
11. Bước chấm sai báo lỗi tiếng Việt; bước đúng gửi một tin, không đổi thời gian.
12. Hai test chấm liên tiếp: test đầu gộp trường, test sau trở lại đủ bốn mặc định qua firmware giả.
13. Dự án dạng cũ tương thích v4 chạy nguyên trạng, ADC cũ hoạt động và hai cache mới rỗng.
14. Ca native ví dụ `14_p2a_env_light`: đọc mặc định `T=25.00C`, gửi `bme280 temp=30000`, chờ `T=30.00C`; ghép các mảnh UART. Có `skipif` khi danh mục runtime chưa có `bme280`.

Hai file test cũ được cập nhật duy nhất dữ liệu kỳ vọng snapshot để thêm `bme280: {}`, `bh1750: {}`:

- `bridge/tests/test_input_sync.py`.
- `bridge/tests/test_stopped_inputs_c1.py`.

Không sửa `bridge/tests/test_phase_p1.py` hoặc làm yếu các assertion cũ.

## Kiểm chứng trong sandbox

- Đã dùng Python hệ thống với `-B` và `ast.parse` để kiểm tra cú pháp sáu file Python đã sửa/thêm: `runner.py`, `server.py`, `grade.py`, `test_phase_p2a.py`, `test_input_sync.py`, `test_stopped_inputs_c1.py`: tất cả hợp lệ.
- Đã kiểm tra cú pháp script firmware giả nhúng trong test bằng AST: hợp lệ.
- Đã rà các assertion so sánh toàn bộ `input_state` trong bộ test để cập nhật đúng schema mới.
- Chưa chạy pytest hoặc native trong sandbox, theo phân công brief: Python của `bridge/.venv` không chạy được tại đây, Claude sẽ chạy test. Chưa có số pass/fail thực tế; không khẳng định hồi quy P1 đã xanh.
- Không tạo file tạm trong quá trình kiểm cú pháp; không ghi bytecode. Không dùng Git diff vì workspace hiện tại không phải Git repository.

## Lệnh bàn giao cho Claude

Chạy từ gốc workspace. Đặt các đường dẫn tạm trong `.agent_tmp` theo yêu cầu tác vụ:

```powershell
$env:TEMP = Join-Path $PWD '.agent_tmp'
$env:TMP = $env:TEMP
$env:BRIDGE_PYTEST_CACHE = Join-Path $PWD '.agent_tmp/pytest-cache-p2a'
& bridge/.venv/Scripts/python.exe -B -m pytest bridge/tests/test_phase_p2a.py --basetemp=.agent_tmp/pytest-p2a -o cache_dir=.agent_tmp/pytest-cache-p2a
& bridge/.venv/Scripts/python.exe -B -m pytest bridge/tests --basetemp=.agent_tmp/pytest-p2a-regression -o cache_dir=.agent_tmp/pytest-cache-p2a
```

Cần kiểm riêng kết quả `test_server`, `test_input_sync`, `test_phase_g1`, `test_phase_p1` (mốc P1 trước thay đổi: 63/63). Ca native sẽ được thu thập và chạy khi runtime có `bme280`; khi đó ví dụ, danh mục và mô hình thiết bị cần hoàn tất ở nhánh runtime của Claude.
