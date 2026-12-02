# Báo cáo P2b — Bridge

Ngày: 30/11/2026.

Đã triển khai theo `coordination/BRIEF_P2B_CODEX.md`, PROJECT_SPEC mục 33.2, 33.4 và mẫu P2a. Chỉ sửa/thêm mã, test và báo cáo trong `bridge/`. Script kiểm tra tạm nằm trong `.agent_tmp/`; không sửa `c-runtime/`, `web-ui/`, `coordination/` hoặc PROJECT_SPEC.

## Nội dung triển khai

- `runner.py`: mở rộng bảng dùng chung `I2C_SENSOR_FIELDS` với ADS1115 (`a0`..`a3`: −300..6000 mV) và INA219 (`bus_mv`: 0..26000 mV, `current_ma`: −3200..3200 mA).
- Dùng nguyên validator P2a: phải có ít nhất một trường đo; chỉ nhận `type(value) is int`, không nhận bool, float, chuỗi, null hoặc collection. Một trường đo sai làm bỏ cả tin trước khi sửa cache hoặc gửi stdin. Payload chuyển tiếp chỉ giữ `type` và trường đo thuộc allowlist, loại metadata như `node`, `id`, khóa lạ.
- Tái sử dụng cache thưa theo thiết bị/trường của P2a: gộp tin một phần, giữ giá trị 0, snapshot sao chép sâu. `input_state` có thêm `ads1115: {}` và `ina219: {}` khi chưa đặt giá trị. Không tự điền mặc định vào cache.
- Phát lại các trường đã đặt trước `sync` ở `ready` đầu tiên, không lặp khi firmware gửi thêm `ready`. Cache tồn tại qua Run → Stop → Run.
- Cơ chế danh tính sẵn có xóa đúng cache khi đổi địa chỉ hoặc tháo thiết bị; đổi bus/SDA/SCL hoặc board xóa các cache liên quan. Đổi địa chỉ P2b không làm mất dữ liệu P2a và ngược lại.
- Giữ ngoại lệ mục 16.6 như P2a: chỉ trường được đặt khi dừng được bảo vệ cho cấu hình sắp chạy; trường cũ không được bảo vệ theo. Spawn lỗi không tiêu thụ giá trị dành cho lần chạy tiếp.
- `server.py`: dùng cùng bảng thiết bị để broadcast `input_state` của đúng node khi nhận tin hợp lệ, cả khi dừng và đang chạy. Snapshot reconnect tự có hai cache mới qua `Runner.input_state()`; node không tồn tại vẫn bị bỏ qua.
- `grade.py`: thêm hành động `{"ads1115": {...}}`, `{"ina219": {...}}` qua bảng chung; kiểm kiểu/range, khóa lạ, đúng một hành động và thông báo lỗi tiếng Việt. Bước hợp lệ gửi đúng một tin, không đổi thời gian ảo; mô tả bước hỗ trợ `desc`.
- Mỗi test chấm vẫn khởi chạy firmware mới, nên dùng mặc định runtime: ADS1115 bốn kênh 0 mV; INA219 5000 mV, 0 mA. Không đưa cache tương tác vào tiến trình chấm hoặc mở rộng `initial` ngoài hợp đồng.

## Test

Thêm `bridge/tests/test_phase_p2b.py`, theo nhóm ca P2a, gồm:

1. Biên thấp/cao và 0 cho cả sáu trường; lọc metadata khỏi payload.
2. Một trường sai làm bỏ cả tin, giữ nguyên cache, pending fields và không gửi stdin; bao phủ bool, float, chuỗi, null, list, object và ngoài biên.
3. Thiếu trường hoặc chỉ có khóa lạ bị từ chối; gộp trường, ghi đè riêng trường, giá trị 0 và snapshot độc lập.
4. Firmware giả qua pipe: Run → Stop → Run, phát lại thưa trước sync, không lặp với ready lần hai, lọc payload lúc đang chạy.
5. Đổi địa chỉ từng thiết bị, tháo từng thiết bị, đổi bus/SDA/SCL, đổi board; chỉ xóa cache bị ảnh hưởng, cấu hình không đổi giữ nguyên state.
6. Ngoại lệ 16.6 cho từng trường, cả đổi địa chỉ và đổi board; spawn lỗi vẫn giữ giá trị cho cấu hình tiếp theo.
7. WS nhiều node, hai client nhận cùng state, tin lúc dừng/lúc chạy, reconnect, bỏ tin sai và node lạ bằng UART barrier.
8. Run sau đổi địa chỉ broadcast cache rỗng và không phát lại dữ liệu cũ.
9. Bước chấm sai hình dạng, trường sai, khóa lạ, nhiều hành động có lỗi tiếng Việt; bước đúng gửi một tin, giữ nguyên thời gian và có mô tả.
10. Hai test chấm liên tiếp qua firmware giả: test đầu gộp trường, test sau trở về đủ sáu mặc định.
11. Độc lập cache giữa BME280/BH1750 và ADS1115/INA219 khi đổi từng địa chỉ.
12. Dự án dạng cũ vẫn chạy, ADC cũ hoạt động, hai cache đo mới rỗng và source không bị sửa.
13. Native `c-runtime/examples/nucleo_f446re/15_p2b_measure`: chờ `A0=0mV`, gửi `ads1115 a0=1234`, ghép UART và chờ `A0=1234mV`. `skipif` khi danh mục runtime chưa có đủ ADS1115/INA219.

Hai test cũ chỉ cập nhật dữ liệu kỳ vọng toàn bộ snapshot để thêm `ads1115: {}`, `ina219: {}`:

- `bridge/tests/test_input_sync.py`.
- `bridge/tests/test_stopped_inputs_c1.py`.

Không sửa test P1/P2a. Đã rà assertion phiên bản danh mục: F7 đang dùng `>= 3`, F5/F6 và các test khác dùng ngưỡng tối thiểu phù hợp; không có khóa cứng phiên bản 4/5 cần đổi.

## Kiểm chứng và giới hạn

- Python hệ thống với `-B` và `ast.parse`: cú pháp hợp lệ cho sáu file Python sửa/thêm và script firmware giả nhúng trong test.
- Script `.agent_tmp/check_p2b.py` chạy bằng Python hệ thống: **87 ca smoke độc lập thành công**. Script lấy định nghĩa validator/Runner và các ca kiểm từ AST, thay `slot_limit` bằng stub; kiểm biên, từ chối nguyên tin, cache thưa, snapshot, đổi danh tính, bảo vệ trường lúc dừng và độc lập P2a/P2b.
- Smoke này không import ứng dụng thật, không thay thế pytest, không kiểm WS, pipe, compiler hoặc native. Chưa chạy pytest/venv hoặc ca native trong sandbox, theo phân công brief; Claude sẽ chạy. Chưa có số pass/fail của suite P2b hay hồi quy F1–P2a.
- Không tạo bytecode. File tạm chỉ trong `.agent_tmp/`. Workspace không phải Git repository nên không có Git diff/status để đối chiếu.

## Lệnh bàn giao cho Claude

Chạy từ gốc workspace, giữ mọi thư mục tạm trong `.agent_tmp/`:

```powershell
$env:TEMP = Join-Path $PWD '.agent_tmp'
$env:TMP = $env:TEMP
$env:BRIDGE_PYTEST_CACHE = Join-Path $PWD '.agent_tmp/pytest-cache-p2b'
& bridge/.venv/Scripts/python.exe -B -m pytest bridge/tests/test_phase_p2b.py --basetemp=.agent_tmp/pytest-p2b -o cache_dir=.agent_tmp/pytest-cache-p2b
& bridge/.venv/Scripts/python.exe -B -m pytest bridge/tests --basetemp=.agent_tmp/pytest-p2b-regression -o cache_dir=.agent_tmp/pytest-cache-p2b
```

Cần xác nhận riêng P1/P2a, `test_input_sync`, `test_stopped_inputs_c1`, `test_server`, G1 và ca native P2b sau khi runtime hoàn tất danh mục, mô hình thiết bị và ví dụ. Danh mục, kiểm địa chỉ/trùng địa chỉ, `features` và firmware thuộc phần runtime do Claude phụ trách, bridge không nhân bản chính sách đó.
