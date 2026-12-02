# Báo cáo F7 — bridge

Phạm vi: `coordination/BRIEF_F7_CODEX.md`, PROJECT_SPEC 22.2.
Trạng thái: hoàn tất phần bridge F7; 31 test F7 passed. Lượt hồi quy đầy
đủ có hai ca lỗi; cả hai passed khi kiểm tra lại tuần tự, không sửa mã.
Không coi lượt kiểm tra lại là một lượt hồi quy toàn bộ xanh.

## File đổi

- `bridge/server.py`: dùng chung kiểm tra board null/rỗng/chỉ có khoảng
  trắng; Run và Grade trả HTTP 422 với lời nhắc chọn board. Analyze và
  Wiring Check trả HTTP 400 với `ok: false`, `error` rõ ràng khi thiếu
  board. Analyze trả HTTP 400 cả khi runtime không nhận diện được board
  hoặc trả kết quả phân tích lỗi; giữ nguyên nội dung kết quả phân tích.
- `bridge/tests/test_phase_f7.py`: 31 ca kiểm danh mục runtime được chuyển
  nguyên qua HTTP, đủ 5 khóa nhóm, mọi part có nhóm hợp lệ, version 3;
  kiểm lỗi thiếu board trên bốn endpoint, cả code/files và bàn trống chỉ
  có scene; kiểm không prepare/build/stop/grade khi board null/rỗng.
- `bridge/REVIEW_F7_REPORT.md`: báo cáo này.
- `bridge/F7_FULL_TEST_LOG.txt`, `bridge/F7_FULL_TEST_EXIT.json`: bằng
  chứng của lượt hồi quy toàn bộ.
- `bridge/F7_FAILURE_RECHECK_LOG.txt`: kiểm tra lại riêng hai ca thất bại,
  sau khi lượt toàn bộ kết thúc; không ghi đè log hồi quy.

`bridge/projects.py` và endpoint GET `/api/parts` đã chuyển nguyên kết
quả runtime nên không cần sửa; test so sánh toàn bộ JSON với runtime.
Không thay đổi runtime, UI hay định dạng vhal.json/scene.json/zip.

## Tương thích API

- Run giữ quy ước cũ: bỏ hẳn trường `board` nghĩa là `generic`. Board
  null, chuỗi rỗng hoặc toàn khoảng trắng biểu thị bàn chưa có board và
  bị chặn trước mọi tác động lên runner/compiler.
- Analyze vẫn cho phép bỏ trường `board` khi mở dự án có thể nhận diện
  board từ nội dung. Không nhận diện được thì HTTP 400, không còn 200.
- Grade yêu cầu trường board; thiếu trường trả HTTP 422. Wiring Check
  thiếu trường trả HTTP 400. Không có endpoint lưu/xuất zip trong bridge;
  phần lưu/xuất thuộc UI.

## Kiểm chứng thực tế

Ngày 2026-11-23 (UTC+7). Không dùng agent phụ hoặc pytest song song.
Trước hồi quy đã kiểm danh sách tiến trình: chỉ có uvicorn và renode_pool
của server đang mở, không có pytest khác. Không dừng server của người dùng.

Test riêng F7:

```powershell
$env:PYTHONIOENCODING='utf-8'
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_f7.py -q --tb=short -p no:cacheprovider
```

Kết quả: **31 passed, 1 warning**, **0.98s**, exit code **0**.
Warning: Starlette/httpx deprecation hiện có.

Hồi quy toàn bộ (chạy tuần tự sau test riêng):

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONUNBUFFERED='1'
$env:VHAL_CC='C:\msys64\ucrt64\bin\gcc.exe'
$env:PYTEST_ADDOPTS=''
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -v --tb=short -rs -p no:cacheprovider
```

Kết quả: **626 passed, 2 failed, 1 skipped, 1 warning**, **2747.23s**
(45 phút 47 giây), exit code **1**. Bắt đầu **14:35:56**, kết thúc
**15:21:45**, UTC+7. Cả **31 ca F7 đều passed** trong lượt toàn bộ.

Hai lỗi thực tế:

1. `test_emulator_live.py::test_ten_consecutive_run_stop_no_orphan`:
   9 vòng đầu qua, không có QEMU orphan; build ESP32-IDF ở vòng thứ 10
   trả `Biên dịch firmware thật thất bại ... [WinError 5] Access is denied`.
   Không phải lỗi validation board: request dùng board hợp lệ và đã tới
   compiler firmware thật.
2. `test_grade.py::test_results_match_reference_per_test[lab05_thermo_alarm-wrong/threshold_ge.c]`:
   điểm thực tế và tham chiếu cùng 9; kết quả pass/fail từng test giống
   nhau nhưng bước buzzer kết thúc ở **401 ms** so với **402 ms** của
   tham chiếu. Test gọi trực tiếp bộ chấm, không qua HTTP/server.py.

Skip duy nhất: nhánh QEMU cũ không áp dụng vì runtime đã có virtual clock;
nhóm `test_qemu_grading_live.py` chạy và passed. Warning duy nhất vẫn là
Starlette/httpx deprecation.

Kiểm tra lại riêng hai ca lỗi, sau khi lượt toàn bộ kết thúc, cùng các
biến môi trường ở trên:

```powershell
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_emulator_live.py::test_ten_consecutive_run_stop_no_orphan 'bridge/tests/test_grade.py::test_results_match_reference_per_test[lab05_thermo_alarm-wrong/threshold_ge.c]' -v --tb=short -p no:cacheprovider
```

Kết quả: **2 passed**, **174.85s** (2 phút 54 giây), exit code **0**.
Không sửa mã hoặc nới assertion giữa lượt đầy đủ và lượt kiểm tra lại.
Hai lỗi không tái hiện ở lượt này; điều này chưa chứng minh nguyên nhân
gốc của lỗi quyền truy cập hoặc chênh lệch 1 ms đã được giải quyết.

Python bị sandbox chặn executable nên các lệnh pytest chạy qua escalation
được tự động phê duyệt.
