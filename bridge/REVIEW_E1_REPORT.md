# Báo cáo E1 — bridge

Ngày 2026-11-20. Theo `coordination/BRIEF_E1_CODEX.md`, PROJECT_SPEC mục 13.
Chỉ sửa `bridge/`; không sửa runtime, thư viện, ví dụ, lab hay UI.

## Thay đổi

- `projects.py`: adapter tới runtime `project.py`, dùng `analyze`, `plan`,
  `files_from_code`, `write_project`; không sao chép luật chọn file/đấu dây.
- `server.py`: Run/Grade nhận code hoặc files, phân tích lỗi trước khi dừng
  firmware hiện tại; API `/api/project/analyze`; middleware đếm body tối đa
  6 MB trước parse JSON, kể cả request không có Content-Length.
- `compiler.py`: ghi project/generated vào TEMP ASCII, build mỗi unit theo
  lang/force_include; project include trước board include ở unit dự án.
  Link CXX khi có C++ kể cả board C. Runtime object cache vẫn tách khỏi unit
  học viên; cảnh báo plan không ghi vào bundle cache runtime. Truyền plan.env.
- `emulator.py`: kiểm tra dự án rồi ghi nguyên cây file gốc, không ghi generated;
  gọi runtime API build với thư mục. Runtime tự plan/build/wiring. Truyền plan.env.
- `boards.py`: examples có cả code và files, lọc bằng ignore_reason của runtime.
  Những examples_dir của board khác nằm dưới generic examples/ được loại theo
  manifest, tránh trả cả thư mục board thành dự án generic. `/api/boards` vốn
  chuyển nguyên manifest nên tự có pins/wiring/i2c_buses.
- `runner.py`: validate/cache/replay dht và distance trước sync; LCD/servo/RGB
  giữ nguyên khi broadcast, dùng cùng đường xử lý event như các ngoại vi cũ.
- `grade.py`: files cho grader; initial/bước DHT và distance; LCD is/re,
  degree/CGRAM, servo góc kẹp 0..180, RGB/tol; hỗ trợ hold/all/any và validation.
  Đóng stdin trước native kill để script Python giả không giữ pipe khi venv
  launcher bị dừng trên Windows.
- README và tests cập nhật hợp đồng prototype Arduino `.ino` và examples dạng
  thư mục; thêm `test_projects_e1.py`.

## Kiểm chứng riêng

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_projects_e1.py -q -s --tb=short -k 'not emulator_cubemx'
```

Lượt bổ sung: **14 passed, 1 skipped, 1 deselected, 1 warning in 13.91s**.
Lab06 chưa tồn tại trong runtime nên skip có lý do; emulator CubeMX kiểm trong
lượt toàn bộ. Warning hiện tại: Starlette/httpx deprecation.

Đã xác nhận native thật qua FastAPI/WebSocket:

- CubeMX có thư mục gốc chung: nhận kind cubemx/board f446re; Drivers nằm trong
  ignored, giữ IRQ/MSP, bỏ system/syscalls theo plan.
- UART `@ 180 MHz`; ADC0=4095/ADC1=1000 qua UART; PWM LED1 ≥250; nút0 → LED0=1.
- Sketch nhiều file: LED1 GPIO27 đổi cả 0/1, ping → pong.
- Code Arduino gọi hàm trước định nghĩa build thành công nhờ prototype runtime.
- Dự án C/C++ hỗn hợp dùng header ở inc/ và cần CXX để link std::string.
- Grade nhận files, lab01 đạt đủ điểm.
- Mock API kiểm emulator nhận nguyên đường dẫn Sketch/ và không có `.ino.cpp`
  do bridge sinh; env VHAL_WIRING có giá trị mặc định.
- Trùng PA5, đường dẫn ../ và ổ đĩa, code+files, request >6 MB bị từ chối.
- DHT/distance replay cả giá trị biên/0 trước sync; dữ liệu sai không ghi đè cache.
- LCD/servo/RGB chuyển nguyên qua WS; decode LCD có ° và CGRAM NUL; so sánh đúng/sai,
  regex, range/tol, hold/all và validate khóa/chỉ số/phạm vi sai.

Build native khi cache runtime ấm: CubeMX **2.680 s**, Arduino nhiều file
**3.210 s** (đo từ HTTP Run gồm phần HTTP + build; không tính chờ ready).
Lượt đầu CubeMX 5.398 s, Arduino 6.492 s.

## Toàn bộ regression

Lệnh chính dùng `--basetemp=bridge/.test-e1-final -o cache_dir=bridge/.cache-e1-final`;
stdout/stderr chuyển vào `%TEMP%/bridge-e1-final.txt`, không tạo log mới trong bridge.
Các lượt trước dùng mã đang chỉnh đã được dừng; kết quả nghiệm thu lấy lượt cuối
và các lượt bổ sung sau sửa. Báo cáo giữ rõ lỗi/skip thực tế, không xfail hoặc
nới tiêu chí để làm xanh test.

Nhóm bổ sung sau chỉnh sửa cuối (project/API/grade mới + compiler + runtime cache):
**26 passed, 1 skipped, 1 deselected, 1 warning in 22.89s**.
Log `%TEMP%/bridge-e1-last-unit.txt`. Bao gồm POST /api/grade với files,
bước DHT/distance và hold/all, C/C++ hỗn hợp, nguyên cây emulator và cache.

Trong lượt hồi quy hiện tại, lab05 Renode đã đạt 10/10; hai mutant HAL do người
dùng chọn đạt 7/10 và 9/10, khớp mask native từng test. Lỗi reset được báo trong
REVIEW_D_REPORT.md không tái hiện ở các ca đó trong lượt này; không sửa runtime
hay nới tiêu chí chấm để đạt kết quả này.

Lượt hồi quy trước sửa cuối: **1 failed, 238 passed, 1 skipped, 1 error in 678.05s**.
Một fail do race: reader runtime có thể trả time tick đầu ngay trước main return 7;
grader kiểm mã thoát trong 20 ms sau bước cuối trước khi kill, tránh pass sai.
Một teardown error đếm nhầm hai Renode của pool ngoài lượt test (parent 20568,
pool wrapper 29872, không phải pytest PID 4588). Không dừng pool bên ngoài.
Fixture hiện xác minh membership Windows Job của pool do nó sở hữu trước shutdown,
rồi kiểm các PID đó đã thoát, thay vì coi mọi Renode mới trên máy là của test.

Sau sửa: nhóm đầy đủ E1 (kể cả CubeMX Renode) + test thoát/ready/watchdog:
**16 passed, 1 skipped, 1 warning in 78.43s**; `new orphan processes={}`.
Log `%TEMP%/bridge-e1-verify.txt`.

Lượt nghiệm thu toàn bộ bản cuối dùng `--basetemp=bridge/.test-e1-acceptance`
và log `%TEMP%/bridge-e1-acceptance.txt`:

```text
248 passed, 1 skipped, 1 warning in 719.31s (0:11:59)
```

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short --basetemp=bridge/.test-e1-acceptance -o cache_dir=bridge/.cache-e1-acceptance *> $env:TEMP/bridge-e1-acceptance.txt
```

Exit code 0. Không fail/error/xfail. Skip duy nhất: runtime chưa có
`lab06_lcd_dht`. Warning duy nhất: Starlette/httpx deprecation.

- CubeMX native và Renode đều pass UART/ADC DMA/PWM/nút đúng yêu cầu.
- Arduino nhiều file, prototype, project C/C++ hỗn hợp và mọi mock ngoại vi pass.
- Toàn bộ test cũ pass, gồm native/emulator, lab05 Renode 10/10 và hai mutant
  7/10, 9/10 khớp native từng test, cùng các đối chiếu check_labs.py.
- 10 Run/Stop pass; cả hai fixture emulator báo `new orphan processes={}`
  cho pool thuộc quyền sở hữu của test. Không dừng pool bên ngoài.
- Build E1 native ở lượt cuối: CubeMX 2.704 s, Arduino nhiều file 3.139 s.
- Cache benchmark trong lượt cuối: cold 4.073 s, warm 1.285 s (tỷ lệ 0.315).

Không còn điểm lệch chức năng E1 cần xử lý trong bridge. Ngoại vi E1.2 được
kiểm bằng firmware giả như brief yêu cầu; test lab06 sẽ tự chạy khi runtime thêm lab.

## Bổ sung E1.3 — 2026-11-20, sau khi runtime hoàn tất

Đọc cả hai phần bổ sung cuối brief Codex. Runtime hiện đã có lab06 và thư viện thật;
kết quả skip ở lượt E1 trước là lịch sử, không áp dụng cho lượt dưới đây.

- `compiler.py`: timeout native mặc định **45 s**, giữ nguyên include thư viện
  tuyệt đối; chỉ unit có trường `library` được thêm `-w`. Mã học viên và runtime
  vẫn giữ `-Wall -Wextra`.
- `build_cache.py`: cache object thư viện riêng, dùng lại cơ chế bundle atomic và
  kiểm SHA-256 khi restore. Key gồm lệnh dịch chuẩn hóa đường dẫn TEMP, fingerprint
  toolchain/runtime, mtime_ns/kích thước nguồn và cây thư viện; hash header dự án
  để tránh cache sai khi override include. Không cache object/mã nguồn học viên.
  Đổi code học viên vẫn rebuild object học viên, nhưng tái dùng object thư viện.
  `use_cache=False` và `VHAL_BUILD_CACHE=0` tắt cả hai cache.
- `grade.py`: kiểm virtual_clock trước requires; lab06 trên Renode bị từ chối
  vì thiếu dht, QEMU vẫn bị từ chối vì chưa có virtual_clock. `/api/labs` thêm
  requires; decode LCD ký tự lạ và rstrip khớp đúng tham chiếu E1.2 mới.
- Thêm `tests/test_libraries_e13.py`, cập nhật test timeout/metadata và đối chiếu
  ba bài lab06 với tham chiếu. Chỉ sửa bridge; không sửa runtime/thư viện thật.

Các lượt kiểm chứng riêng:

```text
test_libraries_e13 (cache/requires) + test_build_cache + test_compiler:
14 passed in 11.74s

test_libraries_e13 (kể cả native/QEMU thật):
3 passed in 93.35s

test_grade -k lab06:
10 passed, 44 deselected in 65.56s
```

Log đều ở TEMP: `bridge-e13-unit.txt`, `bridge-e13-live.txt`, `bridge-e13-lab06.txt`.

Ví dụ `05_thu_vien_lcd_dht_servo.ino` qua HTTP/WebSocket:
gửi dht 30500/65000 và distance 150; cả native và QEMU hiện LCD dòng 0
`T:30.5\xdfC H:65%`, dòng 1 `D:15.0cm`. Build native lần đầu **17.030 s**,
lần sau **3.225 s**; QEMU **20.514 s** (cache runtime API đã có). Shutdown pool
do test quản lý không còn tiến trình sót.

Lab06: năm lời giải native đều 10/10. Lời giải generic 10/10, threshold_ge 9/10,
no_negative 8/10 khớp từng test passed/failure-step/t_end với check_labs.py.

Hồi quy toàn bộ, bản cuối:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short --basetemp=bridge/.test-e13-full -o cache_dir=bridge/.cache-e13-full *> $env:TEMP/bridge-e13-full.txt
```

```text
269 passed, 1 warning in 2490.48s (0:41:30)
```

Exit code 0; không fail/skip/xfail. Warning duy nhất là Starlette/httpx deprecation
đã có trước. Log `%TEMP%/bridge-e13-full.txt`; không tạo log kiểm thử mới trong bridge.
Lab06 hiện đã chạy thật, không còn skip như lượt E1 ban đầu.

Trong lượt toàn bộ, ví dụ thư viện thật build native (cache ấm) 3.652 / 3.563 s,
QEMU 28.766 s; LCD đúng dữ liệu yêu cầu. Lab06 và các đối chiếu tham chiếu đều pass.
Cả ba fixture emulator đều dọn sạch pool thuộc quyền sở hữu của test.

## Sửa lỗi native mồ côi khi kill cứng bridge

Theo phản hồi người dùng: native trước đây chỉ kill/wait khi Stop hoặc lifespan
chạy bình thường; không thuộc Job nên server bị kill cứng có thể để lại firmware.exe.

- `runner.py`: native Windows dùng cùng cơ chế tạo suspended → gắn Windows Job
  → resume như emulator, cho cả asyncio và Selector/Popen fallback. Native không
  chiếm semaphore emulator. Stop/watchdog đóng Job trước khi đợi các pipe reader
  để dọn cả descendant giữ pipe; giữ timeout và terminate/kill native hiện tại.
- `grade.py`: áp dụng Job cho native grading, tránh cùng loại mồ côi khi server
  hoặc CLI bị kill cứng trong lúc chấm. Native không chờ grace 5 giây của emulator.
- `process_control.py`: chế độ require_job kiểm cả việc bật kill-on-close và gắn
  Job; lỗi thì không resume child. Caller kill/wait child suspended khi start lỗi.
- `tests/test_native_job.py`: Uvicorn thật với firmware.exe biên dịch thật;
  taskkill đúng PID interpreter bridge, **không /T**, không lifespan/shutdown.
  Kiểm firmware qua handle SYNCHRONIZE giữ danh tính PID. Lặp 2 lần mỗi chế độ:
  asyncio, Selector fallback và native grader. Job dọn khẩn cấp của test vẫn mở
  trong lúc assertion, nên không thể là nguyên nhân làm firmware chết.
  Có thêm ca AssignProcessToJobObject bị từ chối: child không chạy.

Test kill cứng: **7 passed in 18.28s**, log `%TEMP%/bridge-native-job-fix.txt`.
Nhóm runner/review/emulator ban đầu có 47 pass; bốn lỗi chỉ ở route test đặt sau
static mount, đã sửa thứ tự route trong worker test. Không thêm endpoint vào server.

Sau bổ sung cleanup nhánh gắn Job thất bại, chạy lại toàn nhóm native-job/runner/
review-R2/emulator: **52 passed, 1 warning in 25.08s**. Bao gồm 8 test Windows Job
(6 lần kill cứng và 2 ca từ chối gắn Job). Log `%TEMP%/bridge-native-job-final-check.txt`.
Fixture real compiler skip có lý do nếu thiếu runtime/CC; các ca script kiểm Job
không phụ thuộc compiler C.

Hồi quy toàn bộ:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short --basetemp=bridge/.test-native-job-full -o cache_dir=bridge/.cache-native-job-full *> $env:TEMP/bridge-native-job-full.txt
```

```text
276 passed, 1 warning in 894.32s (0:14:54)
```

Exit code 0; không fail/skip/xfail. Full suite thu thập trước khi thêm ca Runner
cleanup lúc gắn Job thất bại; ca bổ sung này đã nằm trong lượt **52 pass** nêu trên.
Warning duy nhất vẫn là Starlette/httpx deprecation.
Run/Stop, hai event loop, native grading, emulator, thư viện và các đối chiếu
tham chiếu đều pass; mọi fixture emulator dọn sạch pool thuộc quyền sở hữu của nó.
Không dùng kill theo tên toàn cục hoặc chạm vào tiến trình của phiên khác.
