# Đồng bộ cache cân/RTC khi mở lại trang

Chọn **giữ cache và gửi trạng thái cho client mới**, đã ghi vào PROJECT_SPEC
mục 8.4 (bổ sung 2026-11-21). Không xóa cân/giờ khi client cuối ngắt kết nối:
giữ đúng mô hình DS3231 có pin nuôi và cache dùng chung giữa các tab.

## Hợp đồng và triển khai

- `runner.py`: `input_state()` trả bản sao weight hai kênh (mg, mặc định 0),
  RTC đã cộng thời gian monotonic hoặc null. Đọc không ghi stdin, không thêm
  kênh chưa đặt vào cache, không đổi mốc RTC. Snapshot và ready replay dùng
  chung hàm tính giờ `_rtc_time()`.
- `server.py`: frame status đầu tiên có `input_state`; lấy snapshot và đăng
  ký client liên tiếp không có await ở giữa. Sau weight/rtc hợp lệ, broadcast
  input_state cho mọi tab kể cả firmware đang dừng. Input sai không phát frame.
- `clients.py`: input_state là control event, được giữ khi có UART/GPIO flood.
- `README.md`: bổ sung giao thức và lệnh test.
- UI dùng `applyInputState` do phần UI đang bổ sung; đã gộp phần nhận status
  để không có handler trùng. Test Chrome kiểm UI áp dụng snapshot không gửi
  ngược các giá trị 0 mặc định. Không xóa/ghi đè các thay đổi khác của UI.

## Kiểm chứng

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
python -m pytest bridge/tests/test_input_sync.py bridge/tests/test_server.py bridge/tests/test_phase_e4.py bridge/tests/test_runner.py bridge/tests/test_review_r2.py bridge/tests/test_grading_e3.py bridge/tests/test_grade_api.py bridge/tests/test_emulator.py -q --tb=short
```

**149 passed, 1 warning in 53.54s**, exit code 0.
Log `%TEMP%/bridge-cache-sync-final.txt`.

Sau khi gộp handler UI để snapshot chỉ được áp dụng một lần, chạy xác nhận
`python -m pytest bridge/tests/test_input_sync.py -q --tb=short`:
**4 passed, 1 warning in 8.71s**, exit code 0;
log `%TEMP%/bridge-cache-sync-confirm.txt`.

Test mới kiểm:

- Snapshot mặc định và bản sao không làm thay đổi cache/kênh chưa từng đặt.
- RTC qua giao thừa và nhiều lần đọc snapshot không đặt lại mốc.
- Hai tab nhận cùng trạng thái; đóng hết tab rồi mở mới vẫn có cân/giờ đúng.
- Ready replay chính xác trạng thái snapshot; input sai không tạo cập nhật.
- Snapshot không bị loại bởi firmware flood.
- Chrome headless thật: giữ cân 1199 g, đóng client cũ, mở trang mới/reload
  thấy 1199 g và giờ đã chạy tiếp. Trang không gửi input mặc định trở lại.
- Người dùng đặt 0 trước Run: firmware mock nhận baseline=0; đặt 120 g sau
  đó cho delta=120000 mg, không bị lấy mốc cân cũ âm. Reload khi firmware đang
  chạy vẫn hiện 120 g và không tự gửi thêm input hay khởi động lại firmware.
- Tab khác đổi cân âm / vượt khoảng slider: ô số hiển thị đúng −125,5 g và
  50000 g, giữ nguyên giá trị thật thay vì kẹp theo khoảng thanh trượt.

Các process Chrome/firmware của test được quản lý bằng Windows Job và dọn
sau test. Log/profile/test temp nằm trong TEMP. Warning duy nhất là
Starlette/httpx deprecation đã có từ trước.

Đây là bộ kiểm tra liên quan đến thay đổi cache; không dùng kết quả này để
khẳng định đã chạy lại toàn bộ các bài native/QEMU của bridge trong lượt sửa này.
