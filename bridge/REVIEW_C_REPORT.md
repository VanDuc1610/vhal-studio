# Báo cáo giai đoạn C — bridge/

Ngày 2026-11-19. Thực hiện BRIEF_C_CODEX.md, PROJECT_SPEC mục 11 và giữ các hợp đồng B/A. Chỉ sửa bridge; không sửa c-runtime, examples/labs, tham chiếu, UI hoặc STATUS.md.

## Kết quả

**212 passed, 1 warning in 411.57s (0:06:51)**, không fail/skip. Bao gồm 25 lời giải, 9 mutants và mọi regression bridge.

- 52 test giai đoạn C đã chạy riêng và pass trước lượt hồi quy toàn bộ.
- Input WS temp: int m°C -55000..125000, loại bool/float/string/ngoài miền. Cache cả trước Run; replay btn → adc → temp → sync. Giá trị 0 được replay; chưa gửi thì giữ mặc định runtime 25 °C.
- Bộ chấm nhận bước temp/initial.temp (°C), đổi int(round(value*1000)); tone đúng bằng/khoảng; seg7 giải mã/strip; cả hai dùng trong hold/all/any, desc/message tiếng Việt.
- Qua **Uvicorn HTTP + WebSocket thật**, cả 5 board chạy ví dụ nhiệt kế: 31500 → seg7 004f866d/on=1, tone 2000; 22000 → seg7 005bdb3f/on=1, tone 0, đều trong 2 s sau input. Có kiểm tra ts trong event.
- Replay trước Run: chương trình C đọc vhal_temp_read_mc() ngay sau vhal_init(), UART first=31500; temp sai gửi sau giá trị hợp lệ không làm hỏng cache.
- Nucleo F446RE registers/SysTick: LED0 đảo, BTN0 nhấn/nhả/nhấn làm gpio pin1 đảo 1 rồi 0 qua WS.
- Runner và grader thử lại PermissionError tối đa 40 lần, cách 250 ms (~10 s). Test exhaustion chạy bằng sleep giả, test phục hồi thật có hai lỗi PermissionError đầu rồi spawn thành công. Không retry FileNotFoundError.
- Cleanup bỏ qua file lock sau khi owner đã kill/wait process; không bỏ qua bước reaping. Temp directory có thể còn nếu AV chưa nhả file, đúng brief.

## File sửa/thêm

- **runner.py**: validate/cache/replay temp; async retry CreateProcess; Popen fallback retry trong worker thread để không chặn event loop.
- **Mới launch.py**: retry sync/async dùng chung, giống 40 lần × 250 ms của retry_launch tham chiếu.
- **grade.py**: validator/bước/initial temp; SEG7_CHARS và seg7_text tự chứa theo tham chiếu; state tone/seg7, apply/check/cond_text/describe; retry Popen; chấp nhận command list cho firmware giả trong test. Không import c-runtime/tests.
- **compiler.py**: TemporaryDirectory(ignore_cleanup_errors=True), cleanup chịu PermissionError. Luồng stop/run/shutdown và grader vẫn dọn process trước dọn build.
- **build_cache.py**: staging cache bỏ qua cleanup lock; key đã hash toàn bộ nội dung source/header staging và profile, nên tự bắt các source giai đoạn C mới. Không thay định dạng key để ép invalidate giả.
- **tests/test_build_cache.py**: fixture theo profile nguồn mới, thêm header mới và source mới đều buộc cache miss; giữ các ca đổi nội dung/version/flags/compiler và atomic parallel build.
- **tests/test_compiler.py**: số compile stage/log theo manifest, không còn giả định generic chỉ có một runtime source.
- **tests/test_grade.py**: tự thu thập 5 lab × board/9 mutants; hang.c phải 3/10 và fail vì output, không vì treo; watchdog dùng Python script ready virtual rồi không trả time. Thêm lab05 solution + 2 mutants đối chiếu score/passed/failure.step/t_end. Lỗi exit/no-ready/clock cũ vẫn được kiểm tra riêng.
- **tests/test_grade_api.py**: endpoint labs có 5 lab, gồm lab05, vẫn không lộ steps.
- **Mới tests/test_phase_c.py**: 52 test riêng: temp bounds/types, validator, giải mã chấm/hai chấm/ký tự lạ/tắt, hold, rounding, replay thứ tự/0/restart, retry/exhaustion/cleanup, native HTTP/WS 5 board, replay dòng đầu, registers/SysTick. Fixture server cổng ephemeral, shutdown và join thread sau test.
- **README.md**: giao thức/đơn vị nhiệt độ, replay, outputs mới, retry/cleanup, scenario mới và ngữ nghĩa bộ phá kẹt.
- **pytest-c.txt**: output đầy đủ của lượt cuối. **pytest-phase-c.txt**: lượt 52 test riêng. **REVIEW_C_REPORT.md**: báo cáo này. Báo cáo giai đoạn cũ giữ làm lịch sử.

Không cần sửa clients.py/server.py cho output tone/seg7: không có whitelist event output. Native test kiểm chứng dữ liệu mới được gửi nguyên vẹn (data/on/freq/ts).

## Lệnh chạy (root vọc_code/)

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_c.py -q -s --tb=short
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai.c --board generic --lab lab05_thermo_alarm --json ketqua.json
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --port 8000
```

Môi trường native: Windows x64, CPython 3.14.3 trong bridge/.venv, GCC/G++ MSYS2 UCRT64 từ VHAL_CC của User. Không tuyên bố đã chạy native trên Linux/macOS ở lượt này.

## Thời gian chấm lab05 và đối chiếu

| Board | Thời gian chấm lab05 (s) | Điểm |
| --- | ---: | ---: |
| generic | 3.200 | 10/10 |
| nucleo_f446re | 3.204 | 10/10 |
| nucleo_f411re | 3.184 | 10/10 |
| esp32_arduino | 3.568 | 10/10 |
| esp32_idf | 3.180 | 10/10 |

Lab05: **3.180–3.568 s/bài** với cache nóng, gồm build file người dùng, link và chạy mọi test (jobs=4).
Cache runtime Nucleo: cold **4.478 s**, warm **1.396 s**, warm/cold=0.312.

Score bridge = tham chiếu: lời giải **10/10**, unsigned_temp **7/10**, threshold_ge **9/10**.

Mỗi ô: kết quả; bước fail (— khi đạt); t_end (ms).

| Test | Lời giải | unsigned_temp | threshold_ge |
| --- | --- | --- | --- |
| LED0 nháy 1 Hz (± 30 ms) | Đạt; —; 3500 | Đạt; —; 3500 | Đạt; —; 3500 |
| Hiện nhiệt độ lúc khởi động | Đạt; —; 1 | Đạt; —; 1 | Đạt; —; 1 |
| Cập nhật khi nhiệt độ thay đổi (kể cả âm) | Đạt; —; 501 | Trượt; 7; 701 | Đạt; —; 501 |
| Buzzer báo động khi > 30 °C | Đạt; —; 401 | Đạt; —; 401 | Đạt; —; 401 |
| Đúng 30,0 °C thì chưa báo động | Đạt; —; 1000 | Đạt; —; 1000 | Trượt; 1; 1 |

Chữ ký đối chiếu trong log gồm tên, passed, failure.step (null khi đạt), t_end cho từng test; không chỉ tổng điểm. Các lời giải của cả năm lab đều phải tối đa, mutants phải fail toàn bộ must_fail. Hang.c đổi theo contract 11.3: điểm 3/10; watchdog được xác minh bằng process giả độc lập.

## Output pytest thật

Phần kết thúc log nguyên văn:

```text
============================== warnings summary ===============================
bridge\.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\\Users\\USER\\.gemini\\antigravity-ide\\scratch\\v\u1ecdc_code\\bridge\\.venv\\Lib\\site-packages\\fastapi\\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.\n    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
212 passed, 1 warning in 411.57s (0:06:51)
```

Output đầy đủ: [pytest-c.txt](pytest-c.txt); test riêng: [pytest-phase-c.txt](pytest-phase-c.txt).

## Điểm lệch / lưu ý

- Không phát hiện khác biệt chức năng với mục 11/brief C trong các ca đã kiểm chứng.
- Với cleanup lock, có thể còn thư mục tạm; không dùng ignore lỗi để bỏ qua kill/wait. Object cache và file người dùng vẫn tách biệt.
- Tần suất/giải mã seg7, rounding nhiệt độ và thứ tự xét điều kiện giữ tham chiếu; không tự đổi ngữ nghĩa all/any/cursor UART của giai đoạn A.
- Watchdog giữ cách đợi event của tham chiếu. Điểm cần điều phối về deadline tuyệt đối so với timeout từng event đã ghi trong REVIEW_A_REPORT.md, không tự thay hợp đồng trong lượt C.
- Bridge hiển thị/output phần cứng mới và native API đã test; chưa thao tác UI thật hay thay module UI. Tích hợp UI/đóng giai đoạn do điều phối review.
