# Báo cáo F6 — bridge

Trạng thái: hoàn tất phần bridge F6. Lượt pytest toàn bộ cuối đạt
**597 passed, 1 skipped, 1 warning**; cả **53 ca F6 đều passed**.
Phạm vi: PROJECT_SPEC 21.2–21.4 và BRIEF_F6_CODEX. Chỉ sửa `bridge/`.

## File đổi

- `projects.py`: giới hạn slot lấy từ LIMITS hoặc `parts().parts[].max`;
  runtime cũ không khai báo loại mới thì giới hạn là 0, không viết cứng.
- `runner.py`: kiểm encoder steps/sw, keypad; encoder không replay. Nhớ
  tập phím đang giữ để replay trước sync. Cache motor/stepper/sr595 theo
  `(type,id)`, giữ nguyên các trường, clear khi chạy firmware mới.
- `server.py`: gửi snapshot từng đầu ra mới cho WebSocket mới/reload.
- `grade.py`: bước encoder/encoder_sw/key, initial.keypad, điều kiện
  motor/stepper/sr595, cache đầu ra, mô tả và kiểm hợp lệ có context bước.
  Trạng thái reset của bộ chấm là 0 theo tham chiếu; motor.dir tùy chọn.
  Snapshot WS vẫn chỉ gửi tin thật đã nhận, không tạo tin reset giả.
- `tests/test_phase_f6.py`: test giao thức độc lập, virtual-clock qua pipe
  thật, WS reload/clear, Run/chấm conveyor và lab09 native/Renode.
  Test cần runtime mới dùng skipif `project.parts()["version"] < 3`, lý do
  `runtime F6 chưa có`.
- `REVIEW_F6_REPORT.md`, các `F6_*_LOG.txt`, `F6_FULL_TEST_EXIT.json`:
  báo cáo, log thực tế và thời gian/exit code lượt cuối.

## Lượt pytest toàn bộ cuối — sạch, tuần tự

Ngày 2026-11-23, bắt đầu **03:03:27**, kết thúc **03:47:52** (UTC+7).
Lệnh duy nhất cho toàn bộ suite:

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONUNBUFFERED='1'
$env:VHAL_CC='C:\msys64\ucrt64\bin\gcc.exe'
$env:PYTEST_ADDOPTS=''
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -v --tb=short -rs -p no:cacheprovider
```

- **597 passed, 1 skipped, 1 warning**, **2663.85s**, exit code **0**.
  Không lọc ca, không xdist, không retry; thư mục tạm mới theo conftest.
- Đã chờ các lượt kiểm runtime kết thúc và ít nhất 60 giây không có test
  khác trước khi khởi chạy. Giám sát tiến trình mỗi 10 giây, ghi snapshot
  khi thay đổi trong `F6_TEST_PROCESS_LOG.txt`. Trong khoảng chạy toàn bộ,
  có 21 snapshot / 40 tiến trình test hoặc subprocess được ghi nhận;
  tất cả thuộc cây pytest của lượt này (launcher 26996, worker 27052),
  không ghi nhận test agent khác chạy đồng thời.
- **53/53 F6 passed**, không ca F6 nào bị skip: Run/chấm conveyor F446
  và ESP32; initial.keypad, encoder/sw, stepper 512, sr595; lab09 native
  và Renode F446/F411; chuyển tiếp engine features; validation và WS
  reload/clear/replay. Các dự án/lab trước F6 cũng qua trong cùng suite.
- Skip duy nhất: `test_grade_qemu_rejected` tại
  `tests/test_emulator_live.py:261`: “QEMU đã có đồng hồ ảo; kiểm đường
  chấm ở test_qemu_grading_live”. Đây là nhánh kiểm cũ không còn áp dụng.
- Warning duy nhất: Starlette/httpx deprecation hiện có.
- Bằng chứng: `F6_FULL_TEST_LOG.txt`, `F6_FULL_TEST_EXIT.json`,
  `F6_TEST_PROCESS_LOG.txt`. Sau lượt xanh chỉ cập nhật báo cáo,
  không sửa implementation/test hoặc chạy thêm test.

## Các lượt kiểm trong phát triển

Dùng `bridge/.venv/Scripts/python.exe`, `PYTHONIOENCODING=utf-8`,
`VHAL_CC=C:\msys64\ucrt64\bin\gcc.exe`. Chạy ngoài sandbox vì sandbox
không mở được Python base executable (Access is denied).

1. `-m pytest bridge/tests/test_phase_f6.py bridge/tests/test_scenario_validation.py
   bridge/tests/test_runner.py bridge/tests/test_stopped_inputs_c1.py
   -q --tb=short -rs -p no:cacheprovider`
   → **2 failed, 88 passed, 4 skipped**, 8.23s. Runtime vừa quảng bá parts
   v3 nhưng hai ví dụ conveyor chưa có file; lab09 chưa xuất hiện (4 skip).
2. `-m pytest bridge/tests/test_phase_f6.py -k 'not real_conveyor and not lab09'
   -q --tb=short -rs -p no:cacheprovider`
   → **46 passed, 6 deselected**, 1.25s. Test cache đã kiểm thêm ghi đè
   cùng id, giữ riêng nhiều id và xóa khi Run mới.
3. `-m pytest bridge/tests/test_phase_f6.py -k 'real_conveyor and nucleo'
   -v --tb=short -rs -p no:cacheprovider`
   → **1 passed, 51 deselected**, 11.63s. F446 Run/encoder thật; chấm
   motor, keypad `512#`, stepper 512 nửa bước và sr595=255.
4. `-m pytest bridge/tests/test_phase_f6.py -k 'real_conveyor and esp32'
   -v --tb=short -rs -p no:cacheprovider`
   → **1 failed, 51 deselected**, 22.41s. Run nhận encoder (UART SPEED 3),
   nhưng motor.duty=0; runtime cảnh báo GPIO27 PWM bị bỏ qua và GPIO32
   không nối nút nhấn/ngắt. Tin motor được bridge chuyển tiếp nguyên vẹn;
   giữ nguyên yêu cầu duty > 0, chờ runtime hoàn tất shim Arduino F6.
5. Bổ sung kiểm thật initial.keypad=["5"], chờ setup 100ms, quay đúng
   5 nấc (duty 120–135), nhấn encoder SW đảo chiều rồi nhập `12#`.
   Kiểm riêng F446 cùng selector ở lượt 3:
   **1 failed, 52 deselected**, 13.40s (`F6_CONVEYOR_INITIAL_LOG.txt`).
   Motor/đảo chiều và phím ban đầu đều đúng, UART có STEP 512 / DONE 512,
   nhưng tin stepper cuối pos=510, nên không đạt kỳ vọng 512. Chưa kết luận
   chập chờn vì kịch bản đã đổi; đang xem đường flush tin cuối của runtime.
   `vhal_periph.c` cũng được runtime cập nhật lúc 01:11, giữa hai lượt
   conveyor F446; không dùng hai lượt này như phép lặp trên cùng một bản.
6. Nhóm giao thức + hồi quy validator: **67 passed, 7 deselected**, 1.82s,
   log `F6_VALIDATION_TEST_LOG.txt`.
7. Lượt tích hợp đủ F6 (`-m pytest bridge/tests/test_phase_f6.py -v
   --tb=short -rs -p no:cacheprovider`) bắt đầu 01:35:07. 49 ca đầu đạt,
   gồm hai conveyor và engine. Hai lab09 native và ca Renode F446 lỗi;
   dừng lượt này trước khi hoàn tất để sửa khác biệt đã xác định ở bridge.
   Đây không phải lượt toàn bộ bridge/tests. Log giữ nguyên ở
   `F6_RUNTIME_INTEGRATION_LOG.txt`.
   Trong lượt phát triển này cũng xuất hiện `check_labs.py --only lab09`
   của runtime; không dùng lượt đó làm bằng chứng nghiệm thu sạch.
   Tham chiếu mới khởi tạo motor/stepper/sr595 bằng 0, bridge trước sửa
   chờ tin đầu tiên nên không kiểm được “chốt không quay” ở pos=0.
8. Sau sửa, `-m pytest bridge/tests/test_phase_f6.py -k 'not lab09'
   -q --tb=short -rs -p no:cacheprovider` → **49 passed, 4 deselected**,
   13.18s. Log `F6_FIXED_PROTOCOL_LOG.txt`. Cả hai conveyor mạnh đều đạt;
   các lỗi PWM/pos trước đó không còn với bản runtime cập nhật.
9. `-m pytest bridge/tests/test_phase_f6.py -k 'lab09 and native'
   -v -s --tb=short -rs -p no:cacheprovider`
   → **2 passed, 51 deselected**, 15.51s. F446/F411 lời giải 10/10;
   hai mutant F446 8/10. Log `F6_LAB09_NATIVE_LOG.txt`.
10. `-m pytest bridge/tests/test_phase_f6.py -k 'lab09 and emulator'
    -v -s --tb=short -rs -p no:cacheprovider`
    → **2 passed, 51 deselected**, 390.53s. Renode F446/F411 lời giải
    10/10; hai mutant F446 8/10. Log `F6_LAB09_RENODE_LOG.txt`.

## Ca chập chờn / lỗi đã gặp

Không phát hiện ca chập chờn trong lượt toàn bộ cuối; không chạy lại riêng
ca nào sau lượt đó. Các lỗi phát triển ở trên có nguyên nhân cụ thể:
artifact runtime chưa xuất hiện, shim PWM ESP32 chưa hoàn tất, tin stepper
cuối chưa chốt đúng trên bản runtime đang đổi, và reset state của bộ chấm
bridge chưa khớp tham chiếu. Sau các cập nhật, hai conveyor qua ở lượt 8
và lượt toàn bộ; lab09 qua native/Renode ở lượt 9–10 và lượt toàn bộ.
Các lượt này không phải phép lặp trên cùng bản runtime để kết luận flaky.
Không thêm retry hoặc nới assertion/timeout để cho qua lỗi.
