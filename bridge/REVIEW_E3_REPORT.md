# Báo cáo E3 — bridge

Theo `coordination/BRIEF_E3_CODEX.md` và PROJECT_SPEC mục 14. Chỉ sửa bridge.

## Triển khai

- `server.py`: grade_id tùy chọn, kiểm 1–64 ký tự ASCII `[A-Za-z0-9_-]`, chặn
  trùng cả khi chờ chỗ. Tối đa hai lượt chấm; queued chỉ khi thực sự phải chờ.
  Registry từng ticket tách biệt; id được trả lại khi worker đã dọn xong.
- `grading_control.py`: cancellation event, lock bảo vệ spawn/register/kill,
  danh sách process/tree thuộc riêng lượt chấm và callback progress.
- `grade.py`: build → tests done 0 → mỗi test hoàn tất một event có index/test/
  passed và done/total. Worker phát tiến độ theo thứ tự hoàn thành; báo cáo cuối
  vẫn theo kịch bản. Không grade_id thì không gửi tiến độ. Firmware events vẫn
  nằm trong queue riêng của grader, không gửi lên WebSocket.
- `POST /api/grade/cancel`: idempotent, kiểm grade_id, hủy chỗ chờ hoặc dừng các
  cây process đang chạy, chặn các test chưa bắt đầu, chờ worker/cleanup rồi mới
  trả ok:true. Grade trả đúng `{ok:false,cancelled:true,error:"Đã hủy chấm bài"}`.
  Compiler đang chạy có thể chạy nốt theo spec; không bắt đầu test sau đó.
- Hủy ở startup được tuần tự với thao tác đăng ký process. `_next` kiểm hủy mỗi
  tối đa 50 ms. Native controlled trên POSIX có process group riêng; Windows
  tiếp tục dùng Job; emulator dùng Job/group và handle cho instance mượn từ pool.
  Firmware tương tác có Runner/Job riêng, không nằm trong registry của lượt chấm.
- Shutdown hủy và đợi cả ticket chờ chỗ lẫn worker, trước khi đóng pool.
- `emulator.py`: QEMU không nhận VHAL_RENODE_POOL, không đi qua LeaseProxy.
  Proxy Renode đợi các handler checkout dở kết thúc: lease trả muộn gặp tree đã
  đóng sẽ bị kill trước khi close proxy hoàn tất.
- `process_control.py`: serialize kill/close; handle lease Windows có SYNCHRONIZE,
  chờ process bị terminate trước khi đóng handle. Không kill theo tên toàn cục.
- `clients.py`: grade_progress là event critical, không bị coalesce/drop để lấy
  chỗ cho các event firmware; client quá tải bị đóng như status/ready trước đây.
- CLI giữ nguyên lệnh, output và phản hồi. Tham số control là tùy chọn nội bộ.
- README cập nhật API/tiến độ/hủy và cách chạy pytest.

## Test mới

`test_grading_e3.py`, dùng Uvicorn HTTP/WebSocket thật và script process chậm:

- Nội dung/thứ tự build/tests/done; barrier làm test thứ tự hoàn thành tất định,
  không đoán thứ tự bằng sleep; HTTP report vẫn theo kịch bản.
- Không ID không phát progress; compile error không có tests event.
- Hai ID song song không lẫn nhau; lượt ba queued; hủy queued không build.
- ID sai/rỗng/Unicode/số/quá dài/trùng bị từ chối; cancel unknown/already-done
  idempotent.
- Hủy build: không spawn test, build directory được xóa, slot dùng lại ngay.
- Hủy tests native và QEMU giả: kiểm PID thật của cả parent/descendant, không
  còn process chấm sau response, không chạy pending test; directory được xóa.
  Firmware tương tác còn sống và trả lời UART; lượt chấm mới chạy được.
- QEMU giả ready có emulator:qemu và clock:virtual; build một lần, không pool/
  LeaseProxy ngay cả khi truyền pool_port, tối đa hai emulator đang chạy.
- Lease Renode về muộn trong lúc cancel: close proxy phải đợi handler và kill
  process mượn; job dọn khẩn cấp của test vẫn mở trong lúc assertion.

`test_qemu_grading_live.py`: 6 lab × 2 board ESP32, chấm cùng mã lời giải ở native
và emulator, điểm tối đa và từng test passed khớp, in thời gian cho từng engine.
Tự bật theo features.virtual_clock; hiện **12 skip** với đúng lý do
`QEMU chưa có đồng hồ ảo (E3)`. Không skip đường QEMU giả.

Một test mới ban đầu dùng sleep để dự đoán cleanup order bị lệch trên Windows;
đã thay bằng barrier điều khiển lượt hoàn thành. Kỳ vọng test cũ không thay đổi.

## Dọn dữ liệu và cấu hình pytest

Đã xóa đúng các mẫu trong brief: `.test-e1-*`, `.test-e13-*`, `.test-e2-*`,
`.test-native-job*` và `bridge/bridge/.cache-*`.
**45 thư mục, 6.301.659 byte**; số thực tế khác ước lượng 9 MB trong brief.
Trước khi xóa đã kiểm đường dẫn tuyệt đối nằm trong bridge, không có reparse
point và không còn pytest dùng chúng. Không xóa test/code/runtime cache ngoài
phạm vi; thư mục bridge/bridge rỗng cũng đã dọn.
Kiểm sau xóa: 0 thư mục/0 cache còn khớp mẫu.

`pytest.ini` + conftest: basetemp mới mỗi invocation ở TEMP; cache ở
`%TEMP%/bridge-pytest-cache`, override qua BRIDGE_PYTEST_CACHE. Không chỉnh
config.inicfg deprecated. Khi tắt cacheprovider, khai báo key dự phòng để không
còn Unknown config option: cache_dir. Đã chạy kiểm `-p no:cacheprovider`:
**1 passed, 1 warning in 0.38s**, chỉ còn Starlette/httpx deprecation.

## Kiểm chứng

Log đều ở TEMP, không tạo log mới trong bridge.

```powershell
python -m pytest bridge/tests/test_grading_e3.py bridge/tests/test_emulator.py bridge/tests/test_grade_api.py bridge/tests/test_planning_e2.py -q -s --tb=short
```

Lượt đầu: **23 passed, 1 warning in 38.36s** (`bridge-e3-unit.txt`).

```powershell
python -m pytest bridge/tests/test_grading_e3.py bridge/tests/test_qemu_grading_live.py -q -s --tb=short
```

**6 passed, 12 skipped in 12.56s** trước bổ sung test lease muộn
(`bridge-e3-progress.txt`).

```powershell
python -m pytest bridge/tests/test_grading_e3.py bridge/tests/test_emulator.py bridge/tests/test_native_job.py -q --tb=short
```

Bản cuối: **24 passed, 1 warning in 37.02s** (`bridge-e3-cancel-verified.txt`).

Lượt nghiệm thu toàn bộ, đúng yêu cầu brief:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short *> $env:TEMP/bridge-e3-acceptance.txt
```

**290 passed, 12 skipped, 1 warning in 974.64s (0:16:14)**; exit code 0.
Log: `%TEMP%/bridge-e3-acceptance.txt`. Cả 12 skip là QEMU chưa có đồng hồ ảo
(E3); đường QEMU giả vẫn chạy đạt. Warning duy nhất là deprecation của
Starlette/httpx, không còn cảnh báo cấu hình cache_dir.

Lượt trước dùng test sleep đã dừng để chạy lại toàn bộ với bản barrier/lease
cleanup cuối; không lấy lượt dở làm kết quả nghiệm thu. Sau thay đổi timeout
shutdown của fixture HTTP, đã chạy riêng lại E3: **7 passed in 14.23s**
(`bridge-e3-verified.txt`). Không thay đổi production code sau lượt nghiệm thu.

Kiểm lại sau lượt đầy đủ: **0** thư mục test cũ và **0** cache lồng còn khớp các
mẫu cleanup trong brief. Các kiểm tra emulator shutdown trong log đều báo
`new orphan processes={}`.
