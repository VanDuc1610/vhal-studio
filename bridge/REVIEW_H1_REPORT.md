# Báo cáo bridge H1 — 2026-11-28

## Trạng thái

Đã triển khai bridge H1 và viết bộ test. **Chưa nghiệm thu: chưa chạy được pytest, không có kết quả xanh.** Trình khởi chạy Python của venv báo `Access is denied` ngay cả khi chỉ chạy `--version`. Cả lượt H1 và lượt toàn bộ bridge thoát mã 101 trước khi pytest khởi động; không có ca nào được thu thập/chạy trong hai lượt này.

## File thay đổi

- `bridge/power.py` (mới): bản đồ slot → rail từ runtime thật; cộng tải 3V3 lên rail cấp nó; truyền tải qua dây power cho node `source: link`; trung bình theo thời gian, đỉnh trong lần chạy, trạng thái `ok`/`over`/`peak_over`; tích phân pin và phát `power_status` theo chu kỳ tối thiểu 200 ms cho mỗi node.
- `bridge/projects.py`: thêm các hàm chuyển tiếp `electrical`, `feasibility`, `feasibility_markdown`; chính sách điện vẫn thuộc runtime.
- `bridge/server.py`: nạp mô hình nguồn khi Run, xử lý telemetry native, giữ measured sau Stop, reset node khi Run lại, dọn tác vụ theo dõi khi shutdown; API JSON/Markdown; snapshot nguồn khi WebSocket mới kết nối. Chặn sự kiện `power_status` do firmware tự gửi. Browser vẫn qua allowlist `validate_input`, không gửi được `power`/`power_status` xuống firmware.
- `bridge/tests/test_phase_h1.py` (mới): phép cộng rail, đỉnh và giới hạn tần suất, trung bình có trọng số thời gian, dữ liệu không hợp lệ, Stop/Run lại, pin với đồng hồ điều khiển, nguồn liên board từ mô hình runtime thật, API và subprocess phát telemetry, metadata, Markdown và hai ví dụ native H1 thật. Không có skip vì runtime H1 thiếu.
- `bridge/REVIEW_H1_REPORT.md` (mới): báo cáo này.

Không sửa runtime, web-ui, spec hay coordination. Chỉ có log/chẩn đoán tạm trong `.agent_tmp/codex/` ngoài `bridge/`.

## Lệnh và kết quả thực tế

Biến môi trường trước các lệnh test:

```powershell
$env:TMP = Join-Path $PWD '.agent_tmp/codex'
$env:TEMP = $env:TMP
$env:VHAL_CC = 'C:\msys64\ucrt64\bin\gcc.exe'
$env:PYTHONDONTWRITEBYTECODE = '1'
```

Lượt unit không mở firmware:

```powershell
& bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_h1.py -k 'not api_real and not native' --basetemp .agent_tmp/codex/pytest -p no:cacheprovider -q
```

Kết quả: mã 101, `Unable to create process ... Access is denied`. Log: `.agent_tmp/codex/h1_unit_attempt.log`. Sau rà soát cuối và bổ sung guard/test cho board generic không có mô hình điện, chạy lại cùng lệnh unit: vẫn mã 101, log `.agent_tmp/codex/h1_final_unit_attempt.log`.

Sau khi khóa của Claude được giải phóng, đã tạo khóa riêng bằng `FileMode.CreateNew`, chạy lần lượt:

```powershell
& bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_h1.py --basetemp .agent_tmp/codex/pytest -p no:cacheprovider -q
& bridge/.venv/Scripts/python.exe -m pytest bridge/tests --basetemp .agent_tmp/codex/pytest -p no:cacheprovider -q
```

Cả hai: mã 101, cùng lỗi launcher. Kết thúc lúc `2026-11-28T01:56:43.7956937+07:00`. Log và kết quả:

- `.agent_tmp/codex/h1_targeted.log`
- `.agent_tmp/codex/h1_full.log`
- `.agent_tmp/codex/h1_result.json`
- `.agent_tmp/codex/h1_preflight.json`

Đã thử lại launcher với `--version`, qua PowerShell, cmd, đường dẫn ngắn, đường dẫn mở rộng và Start-Process; đều không khởi động được interpreter. Không thay interpreter, không sửa venv hay quyền truy cập bên ngoài workspace. Đây là lỗi khởi động Python, **không phải** ca build firmware gặp WinError 5; compiler chưa được gọi.

Preflight: `Get-CimInstance Win32_Process` bị hệ thống từ chối quyền đọc; dùng `Get-Process` thay thế, không thấy python/uvicorn/firmware/renode/qemu ở thời điểm lấy khóa. Có Chrome thông thường; không xác minh được command line của Chrome qua CIM. Do interpreter không chạy nên không mở emulator/firmware/uvicorn hay Chrome test, không có cây uvicorn do lượt này tạo cần taskkill. Khóa do Codex tạo đã được xóa trong finally; không xóa khóa của agent khác.

## Firmware thật

Chọn phương án **không gửi `power_status` cho node Renode/QEMU**. Không tạo measured và không tích phân pin cho node đó; báo cáo và UI dùng electrical tĩnh do runtime cung cấp. Telemetry power nếu có từ runner ở chế độ emulator cũng bị bỏ qua.

## Quy ước và khác biệt

- `peak_ma` là đỉnh quan sát được từ Run của node; sau khi dòng hạ xuống, state là `peak_over` nếu đỉnh vẫn vượt giới hạn. Không dùng đỉnh ước lượng làm đỉnh đo được.
- Tích phân theo `time.monotonic`, giữ dòng cuối giữa hai bản tin; không dùng timestamp firmware. Thời gian bắt đầu ngay trước khi khởi chạy firmware sau build. Trước mẫu đầu tiên chưa có dòng đo, diện tích bằng 0; không điền dữ liệu giả.
- `hours_left` là null khi dòng trung bình bằng 0; chặn kết quả âm khi đã hết 80% dung lượng. Phép tính còn lại đúng công thức brief.
- Chỉ cộng dòng slot được firmware phát, qua bản đồ runtime; không tự cộng thêm ước lượng USB hay dòng tĩnh ổn áp không xuất hiện trong telemetry. Cộng toàn bộ tải rail con vào rail cấp nó, bao gồm MCU.
- Stop giữ diện tích, đỉnh và số giây của node để báo cáo; bỏ tải node đã dừng khỏi board cấp đang chạy. Run lại reset riêng node được Run, giữ lần chạy của node khác.
- Hai API analyze/system và boards/parts đã có cơ chế chuyển nguyên dữ liệu; giữ nguyên cơ chế đó, thêm test bảo vệ các trường H1.
- Board generic/board cũ không có rail H1 được bỏ qua ở bộ theo dõi; không yêu cầu mô hình điện để Run.
- Chưa xác nhận được lỗi runtime nào bằng thực thi; không sửa runtime.
- **Phần còn thiếu để đóng H1:** chạy thành công test H1 và một lượt sạch toàn bộ `bridge/tests`, sửa mọi lỗi phát hiện, xác nhận hồi quy G2/G3. Các test hiện mới được rà soát mã nguồn, chưa có xác nhận thực thi hoặc kiểm tra cú pháp bằng Python. Không tuyên bố đạt tiêu chí nghiệm thu.
