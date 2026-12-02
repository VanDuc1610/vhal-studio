# Báo cáo F4 — bridge

**Đạt phần bridge F4:** nhóm mới 68/68 đạt; lượt toàn bộ sạch đạt
**514 passed, 1 skipped, 1 warning**, exit 0. Không có ca chập chờn được
ghi nhận trong lượt sạch, không chạy lại riêng ca nào.

Phạm vi: `PROJECT_SPEC.md` mục 19 và `coordination/BRIEF_F4_CODEX.md`.
Chỉ sửa `bridge/`; không thêm API hoặc luật hiểu scene vào production bridge.

## File đổi

- `tests/test_phase_f4.py`: 68 ca với runtime thật, đánh dấu `skipif` khi
  `SCENE_VERSION < 3`, lý do chính xác `runtime F4 chưa có`.
- `F4_TARGETED_TEST_LOG.txt`, `F4_FULL_TEST_LOG.txt`: log kiểm chứng thực tế.
- `F4_TEST_PROCESS_LOG.txt`: các snapshot khi danh sách process test thay
  đổi; monitor đọc mỗi 10 giây trong lượt toàn bộ.
- `F4_INTERRUPTED_TEST_LOG.txt`, `F4_INTERRUPTED_PROCESS_LOG.txt`: bằng chứng
  lượt toàn bộ bị dừng do agent khác bắt đầu test đồng thời.
- `REVIEW_F4_REPORT.md`: báo cáo này.

## Nội dung kiểm tra

34 scene, mỗi scene được dùng cho hai phép kiểm:

1. `/api/project/analyze` vẫn thành công, trả toàn bộ object `analysis.scene`
   bằng kết quả `projects.runtime().analyze(files)["scene"]`, bao gồm `ok`,
   cảnh báo và các trường do runtime cung cấp. Scene hợp lệ phải `ok: true`,
   scene hỏng phải `ok: false` và có cảnh báo.
2. Run biên dịch C thật, quan sát GPIO và UART qua WebSocket rồi Stop trong
   `finally`. Chấm bằng native thật, đối chiếu điểm, điểm tối đa và toàn bộ
   kết quả từng test với baseline cùng mã nguồn không có `scene.json`.

Scene hợp lệ kết hợp panel, block, bar, visual đã biết và ref chưa biết,
model F3, bốn material, tilt 90°, board/instance/vật thể gắn bề mặt, vật thể
gắn vật thể và bar gắn horn servo. Nhiều thứ cùng gắn một vị trí bề mặt.

Các bản hỏng: model cùng prim hoặc thiếu cả hai; prim.type; số chiều và
giới hạn size/thick; material/color; visual ref/size/label; tilt; at/normal/
spin; mount cùng at; cha bề mặt không tồn tại; horn trỏ instance thiếu hoặc
khác servo; board/instance gắn horn; vòng vật thể và vòng qua servo; JSON
hỏng. Kiểm cả biên hợp lệ 8 tầng/200 vật thể và lỗi 9 tầng/201 vật thể.

## Kiểm chứng

Runtime tại lúc chuẩn bị đã có `SCENE_VERSION = 3`.
Phát hiện lượt `pytest bridge/tests` khác, PID 27680/3616, bắt đầu lúc
17:20:32 ngày 2026-11-22 (Asia/Bangkok). Không dừng tiến trình đó; lệnh
kiểm chứng của Codex chờ nó kết thúc và kiểm lại gate trước lượt toàn bộ.

Các lệnh chạy tuần tự bằng `bridge/.venv/Scripts/python.exe`:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUNBUFFERED = '1' # lượt toàn bộ
$env:VHAL_CC = 'C:\msys64\ucrt64\bin\gcc.exe'
$env:PYTEST_ADDOPTS = ''
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_f4.py -q --tb=short -rs -p no:cacheprovider
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -v --tb=short -rs -p no:cacheprovider
```

Không dùng xdist, `--lf`, retry hay lọc bỏ ca trong lượt toàn bộ. Fixture
hiện có tạo basetemp mới mỗi invocation. Chạy ngoài sandbox vì đọc process
qua CIM bị từ chối trong sandbox và sandbox gặp lỗi tạo ACL helper/process;
không sửa compiler hoặc nới timeout để che lỗi môi trường.

Lượt bên ngoài kết thúc với `446 passed, 1 skipped, 1 warning in 1839.63s`.
Gate mở lúc 17:51:18; nhóm F4 đạt **68 passed, 1 warning in 185.44s**,
exit code 0. Cả 68 ca chạy thật, không skip. Warning duy nhất là
Starlette/httpx deprecation hiện có.

Trong lúc chạy nhóm F4, lượt bên ngoài khởi chạy tiếp `check_emu.py --only
esp32`, sau đó `--only project`. Gate trước lượt toàn bộ phát hiện và dừng
với exit 42, chưa chạy pytest toàn bộ. Lệnh toàn bộ được xếp chờ lại; chỉ
bắt đầu khi không còn tiến trình test khác.

Sau `check_emu`, gate tiếp tục chờ `coordination/ui_check.py` (PID
19880/19368). Lượt toàn bộ bắt đầu lúc **18:03:39 ngày 2026-11-22**
(Asia/Bangkok), sau khi gate không còn phát hiện test khác. Đã kiểm lại khi
đang chạy: chỉ có cặp process launcher/worker pytest của lượt này,
PID 6900/13892.
Monitor riêng đọc danh sách process test mỗi 10 giây trong lượt toàn bộ;
log lượt bị gián đoạn được giữ ở `F4_INTERRUPTED_PROCESS_LOG.txt`.

Lúc **18:09:30**, monitor phát hiện `coordination/ui_check.py` của agent
khác (PID 10260/14780, cây cha khác pytest). Codex dừng đúng worker pytest
của mình, PID 13892, lúc **18:11:09**. Không dừng process của agent khác.
Lượt này chưa hoàn tất, mới qua mốc 13%, chưa báo failure/error; exit -1
do chủ động dừng, **không tính là lượt toàn bộ sạch**. Giữ nguyên log với
tiền tố `F4_INTERRUPTED_`. Không đổi code test trước khi chạy lại toàn bộ.

Người dùng đã xác nhận **giữ riêng lượt test tiếp theo**. Sau khi UI kết
thúc và gate không thấy test khác trong 60 giây, lượt toàn bộ sạch bắt
đầu lúc **18:15:36 ngày 2026-11-22**, thu thập **515 ca**. Dùng `-v` để
log tên từng ca; không đổi phạm vi test. Process launcher/worker là
11132/29000, được monitor riêng mỗi 10 giây.

Lượt sạch kết thúc lúc **18:45:24**, kết quả thực tế:

```text
514 passed, 1 skipped, 1 warning in 1787.33s (0:29:47)
exit code 0
```

Log đầy đủ: `F4_FULL_TEST_LOG.txt`. Tất cả 68 ca F4 đều PASSED trong
chính lượt toàn bộ này. Các nhóm F1–F3 và 12 ca đối chiếu QEMU/native đều
đạt. Monitor không ghi nhận `ui_check`, `check_emu`, hoặc lượt pytest
khác trong lượt sạch; những process `check_labs.py --grade` và script
TEMP là các ca đối chiếu/subprocess do suite chủ động chạy.

Skip duy nhất: `tests/test_emulator_live.py::test_grade_qemu_rejected`,
lý do runtime đã có đồng hồ ảo, đường chấm được kiểm ở
`test_qemu_grading_live`. Không có test F4 bị skip. Warning duy nhất là
Starlette/httpx deprecation hiện có.

Không có failure/error hoặc ca chập chờn trong lượt sạch; số lượt chạy lại
riêng ca lỗi: **0**. Lượt bị ngắt trước đó do agent khác khởi chạy UI,
không phải lỗi/chập chờn của một ca test. Không dùng kết quả lượt đó hoặc
kết quả bên ngoài để thay thế lượt toàn bộ sạch nêu trên. Không thay đổi
production bridge, không nới assertion/timeout và không thêm retry.
