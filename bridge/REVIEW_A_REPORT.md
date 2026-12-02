# Báo cáo giai đoạn A — bridge/

Ngày 2026-11-19. Thực hiện BRIEF_A_CODEX.md và PROJECT_SPEC mục 10. Chỉ sửa trong bridge; runtime, labs, scenario và script tham chiếu giữ nguyên.

## Kết quả

**143 passed, 1 warning in 250.16s (0:04:10)**, không fail/skip. Lượt cuối chạy toàn bộ bridge/tests sau bản sửa EOF/exit trên Windows.

- 20 tổ hợp lab × board trong solutions đạt điểm tối đa.
- Cả 7 mutants fail đầy đủ các test liệt kê trong must_fail.
- Ba bài được đối chiếu bằng process chạy `check_labs.py --grade`: score, passed và failure.step khớp **từng test**. Production bridge không import module từ c-runtime/tests.
- API: ba request chấm đồng thời đều xong và đúng; đo số bài active lớn nhất bằng 2. Trong lúc chấm, firmware tương tác vẫn trả UART/GPIO qua WS; không có time hoặc output riêng của bài chấm lọt ra WS.
- Validator bắt khóa lạ, hai hành động/bước, UART lồng trong hold, chỉ số sai, version sai; lỗi nêu rõ test/bước khi lỗi nằm ở bước.
- Watchdog treo, tự thoát, thiếu ready và runtime không có clock virtual đều được kiểm tra bằng binary thật; process được kill/wait và đóng pipe kể cả khi constructor chưa xong handshake.

## File thay đổi

- **Mới build_cache.py**: bundle object runtime, key theo profile/board, flags, đường dẫn và --version của CC/CXX cùng hash nội dung mọi file runtime/header trong staging. Publish thư mục tạm bằng rename nguyên khối; restore kiểm tra SHA-256. Không cache file người dùng/executable. Cache mặc định ở temp user, ngoài repo.
- **compiler.py**: áp dụng cache cho mọi compile_code, gồm Run/Grade; luôn build lại object người dùng và link. Giữ compiler log runtime trên cache hit. Thêm cache_hit và điểm tiêm use_cache/cache_root cho kiểm thử. Có VHAL_BUILD_CACHE=0 để debug.
- **Mới grade.py**: validator, virtual firmware riêng, điều kiện/step interpreter theo tham chiếu, báo cáo, load/list lab, grade_code và CLI. Build một lần/bài; process mới/test; ThreadPoolExecutor với --jobs (mặc định 4), kết quả giữ thứ tự scenario. Failure/desc/lỗi runtime tiếng Việt có dấu; UART cuối tối đa 2000 ký tự và warnings.
- **server.py**: GET /api/labs chỉ metadata, readme, starter, tên/điểm test; không có steps/solutions. POST /api/grade dùng semaphore 2 bài, request thứ ba đợi; không dùng runner/operation_lock/broadcast tương tác. Worker hoàn thành cleanup trước khi trả slot nếu caller bị hủy.
- **README.md**, **.gitignore**: lệnh CLI/API, cache, mã thoát, lab:null và test artifact tạm.
- **tests/test_compiler.py**, **tests/test_boards.py**: tắt cache ở test mock cần kiểm tra trọn công thức build; các ca thật vẫn dùng cache.
- **Mới tests/test_build_cache.py**: cold/warm, chỉ cache runtime, đổi header dù giữ mtime, đổi version/flags/compiler, publish song song và object hỏng, hai build compiler thật song song.
- **Mới tests/test_grade.py**: toàn bộ solutions/mutants, ba đối chiếu tham chiếu, watchdog/exit/ready/clock, thứ tự --jobs, build-error schema và CLI một/nhiều file/exit 0/1/2.
- **Mới tests/test_scenario_validation.py**: validator và describe tự sinh tiếng Việt.
- **Mới tests/test_grade_api.py**: dữ liệu labs không lộ steps, board ngoài lab/path traversal, ba request xếp hàng, tương tác WS không bị ảnh hưởng.
- **pytest-a.txt**: output toàn bộ suite và benchmark thật. **REVIEW_A_REPORT.md**: báo cáo này. Các báo cáo B/R2 là lịch sử, không sửa.

Không thêm dependency ngoài stdlib và các thư viện bridge đang có. Giữ nguyên API Run/Stop/Boards/Examples và static UI.

## Lệnh chạy từ root vọc_code/

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai.c --board generic --lab lab02_button --json ketqua.json
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai1.c bai2.c --board nucleo_f446re --scenario scenario.json --jobs 4 --json ketqua.json
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --port 8000
```

CLI một file xuất object, nhiều file xuất mảng theo thứ tự file. Exit 0 nếu mọi bài đạt tối đa; 1 nếu chưa đạt/build lỗi; 2 nếu tham số/kịch bản/file lỗi. **--scenario không có lab trả lab:null**, đã được người dùng chọn trong phiên này.

## Thời gian đo được

Môi trường: Windows, CPython 3.14.3 trong bridge/.venv, MSYS2 UCRT64 GCC/G++ 16.2 theo VHAL_CC của User. Thời gian đo end-to-end bao gồm compile file học viên, link, spawn và chạy mọi test. Không tuyên bố kết quả native trên Linux/macOS trong lượt này.

- Cache runtime Nucleo: cold **2.460 s**, warm **1.081 s** (warm/cold=0.439, giảm khoảng 56.1%).
- Chấm 20 lời giải sau cache: **2.739–4.102 s/bài**; tất cả dưới mục tiêu 8 s.

| Board | Lab 01 (s) | Lab 02 (s) | Lab 03 (s) | Lab 04 (s) |
| --- | ---: | ---: | ---: | ---: |
| generic | 2.791 | 3.413 | 3.163 | 2.995 |
| nucleo_f446re | 2.929 | 3.328 | 3.091 | 3.172 |
| nucleo_f411re | 2.739 | 3.293 | 3.080 | 3.211 |
| esp32_arduino | 3.217 | 4.084 | 4.025 | 4.102 |
| esp32_idf | 2.837 | 3.512 | 3.323 | 3.198 |

Cache test dùng thư mục riêng để thực sự đo cold build; benchmark chấm ở lượt toàn suite dùng cache đã nóng. Không đưa thời gian compile của script tham chiếu vào thời gian bridge.

## Đối chiếu từng test

| Bài | Score bridge = tham chiếu | Test fail và failure.step |
| --- | --- | --- |
| lab02_button/wrong/no_debounce.c | 8/10 | Chống dội phím: 16 |
| lab03_adc_pwm/wrong/wrong_scale.c | 2/11 | ADC tối đa: 3; ADC về 0: 3; tuyến tính: 3; cập nhật nhanh: 3; ADC đặt trước khi chạy: 1 |
| lab04_uart_cmd/wrong/naive_parser.c | 5/11 | status: 8; lệnh sai: 3; CRLF: 5; lệnh nhiều mảnh: 5 |

Test so cả passed/step của các test **đạt** (failure null), không chỉ các dòng fail trong bảng. Log REFERENCE MATCH trong pytest-a.txt chứa chữ ký đầy đủ.

## Output pytest thật

Phần kết thúc log nguyên văn:

```text
============================== warnings summary ===============================
bridge\.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\\Users\\USER\\.gemini\\antigravity-ide\\scratch\\v\u1ecdc_code\\bridge\\.venv\\Lib\\site-packages\\fastapi\\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.\n    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
143 passed, 1 warning in 250.16s (0:04:10)
```

Output đầy đủ, bao gồm 20 phép đo và ba chữ ký đối chiếu: [pytest-a.txt](pytest-a.txt). Warning Starlette TestClient/httpx là warning dependency đã có từ vòng trước; không che warning hoặc thay hợp đồng dependency sang httpx2.

## Điểm cần điều phối biết / khác biệt với tham chiếu

- Semantics thời gian 1 ms, cursor UART và thứ tự xét all/any được giữ theo check_labs.py, kể cả cách xét các nhánh trước khi tổng hợp kết quả. Không tối ưu nhảy thời gian khiến failure.step/điểm thay đổi.
- Tham chiếu dùng real_timeout_s cho mỗi lần đợi event stdout trong run_to; mục 10.4 diễn đạt là sau một run. Bridge giữ cách tham chiếu theo yêu cầu khớp kết quả; chưa tự đổi thành hạn tuyệt đối cho cả run. Nếu cần deadline tuyệt đối khi còn output nhưng không có time, điều phối cần chốt và cập nhật tham chiếu. Các ca treo bắt buộc không phát time đều đã kiểm thử watchdog.
- Validator trả ScenarioError rõ ràng cho initial sai kiểu/chỉ số không chuyển được thành int, version boolean, timeout không dương/không hữu hạn, thay vì để ValueError/AttributeError hoặc timeout queue lỗi. Những đầu vào lỗi này không được tham chiếu xử lý đầy đủ; không thay kết quả các scenario hợp lệ đã đối chiếu.
- Sửa cleanup constructor để không để lại process nếu thiếu ready/clock. Tham chiếu gán fw sau constructor nên có thể bỏ sót cleanup trong nhánh đó; đây là sửa quản lý tài nguyên, không đổi điểm.
- Phân biệt EOF stdout với timeout: Windows có thể đóng pipe trước khi handle process báo thoát; đợi handle tối đa 0,5 s khi EOF để báo đúng “thoát (mã 7)”, thay vì báo nhầm “treo”. Ca này đã tái hiện và được kiểm thử bằng binary thật. Không đổi kết quả ba bài đối chiếu vốn chạy vòng lặp liên tục.
- Chưa thay đổi UI hoặc coordination/STATUS.md; tích hợp giao diện và đóng giai đoạn thuộc lượt review điều phối.
