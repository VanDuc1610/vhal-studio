# Báo cáo F1 — bridge

Theo coordination/BRIEF_F1_CODEX.md và PROJECT_SPEC mục 16. Chỉ sửa bridge.

**Bổ sung C1 sau nghiệm thu:** xem mục cuối báo cáo. Ngoại lệ input đặt lúc
firmware dừng đã được triển khai; các kết quả F1 dưới đây là lịch sử trước C1.

**Trạng thái:** đã triển khai F1; 16 test F1 đạt, gồm API/runtime thật. Đã chạy
toàn bộ bridge/tests hai lượt, mỗi lượt 419 passed / 1 failed / 1 skipped.
Hai lỗi ở hai lượt là fixture/audit test; đã sửa và kiểm lại đạt (72 test
nhiệt độ/cache và vòng 10 Run/Stop). Không ghi kết quả cộng các lượt thành
một lượt full-suite xanh; xem số liệu/log từng lượt bên dưới.

## Triển khai

- projects.py: adapter parts/check_wiring gọi runtime, không dựng lại danh
  mục hay luật đấu dây/scene. Chỉ kiểm kiểu object của HTTP wiring envelope
  theo brief; runtime tự cho phép null/default ở Python API, HTTP không nhận.
- server.py: GET /api/parts, POST /api/wiring/check qua asyncio.to_thread.
  Kết quả runtime đi qua nguyên vẹn; ValueError/ProjectError thành ok:false,
  error. Analyze vốn giữ nguyên analysis runtime, đã kiểm thêm ba trường F1.
- runner.py: theo dõi board và bản sao sâu plan.wiring lần Run trước.
  Xóa đúng input khi chân/slot mất hoặc đổi. HX711 chỉ so sck/dt, không so
  scale/offset/rate. Buttons so cả pin/active_low; dht/hcsr04 so cấu hình;
  LM75/DS3231 so địa chỉ và bus/sda/scl. Đổi board xóa tất cả.
- Việc áp dụng wiring diễn ra sau build thành công, trước spawn firmware/
  ready/replay, trong operation_lock và input_lock. Build lỗi không làm mất
  cache hay thay baseline wiring; Run đầu giữ cache, Stop giữ baseline.
- input_state bổ sung buttons, adcs, temp_mc, dht, distance (bản sao) ngoài
  weight/rtc. Nếu cấu hình làm thay đổi cache, broadcast snapshot mới trước
  khởi động firmware. Grade không gọi cấu hình cache.
- tests/test_phase_f1.py: kiểm cache từng loại input, bus/chân bus, xóa/reindex
  HX711 qua HTTP+process mock, calibration, đổi board, deep copy, first Run,
  Grade độc lập; API runtime thật, passthrough thread, analyze fields, Run và
  chấm thực với scene đúng/hỏng. Test phụ thuộc runtime có skipif parts chưa
  có, lý do đúng `runtime F1 chưa có`.
- tests/test_input_sync.py: cập nhật expectation snapshot bổ sung các cache
  theo F1, giữ nguyên các kiểm tra reconnect/Chrome/tare.
- tests/test_phase_c.py: server fixture riêng cho từng test. Fixture module
  cũ giữ board từ test trước, làm test replay nhiệt độ vô tình đổi board và
  bị xóa cache đúng theo F1. Không đổi assertion first=31500 hay cách replay.
- tests/test_emulator_live.py: audit Run/Stop giữ handle QEMU thuộc Windows
  Job của runner đang thử, thay vì tính mọi QEMU mới xuất hiện trên máy.
  Với Run QEMU phải tìm được ít nhất một process trong Job; ngay sau Stop
  các handle phải báo đã thoát (WaitForSingleObject timeout 0). Không bỏ
  kiểm tra orphan, không thêm khoảng đợi để che process còn sống.
- README.md: hợp đồng API và lifecycle cache.

Không sửa compiler/grader để diễn giải scene; files đi qua runtime chuẩn,
bao gồm kiểm đường dẫn/giới hạn. Không sửa file runtime hoặc UI.

## Kiểm chứng

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
python -m pytest bridge/tests/test_phase_f1.py -q --tb=short
```

**16 passed, 1 warning in 10.28s**, exit code 0;
log `%TEMP%/bridge-f1-final-unit.txt`. Không skip: runtime F1 đã có trong máy.

Lượt đầu bắt gặp runtime đang được cập nhật: parts() lỗi KeyError hx711.
Sau khi runtime bổ sung LIMITS, lượt mới gọi runtime thật đã đạt. Không
chuyển lỗi thành skip hoặc thêm danh mục thay runtime trong bridge.

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short -rs *> "$env:TEMP\bridge-f1-acceptance.txt"
```

Lượt này: **419 passed, 1 failed, 1 skipped, 1 warning in 1724.31s (0:28:44)**.
Lỗi duy nhất là fixture nhiệt độ dùng chung server/board đã mô tả ở trên.
Tất cả F1, scene, live lab07 (10/10 trên ba Nucleo), native/Renode và 12 ca
QEMU đối chiếu native đều đạt. Skip là test từ chối QEMU cũ khi virtual_clock
đã có; các ca chấm QEMU thật không skip.

Sau sửa fixture:

```powershell
python -m pytest bridge/tests/test_phase_c.py bridge/tests/test_phase_f1.py bridge/tests/test_input_sync.py -q --tb=short
```

**72 passed, 1 warning in 37.98s**, exit code 0,
log `%TEMP%/bridge-f1-isolation.txt`. Payload F1 kiểm thêm board sai kiểu đã
chạy riêng: **16 passed, 1 warning in 9.59s**, log `%TEMP%/bridge-f1-payload.txt`.

Nghiệm thu toàn bộ sau sửa fixture:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short -rs *> "$env:TEMP\bridge-f1-final-acceptance.txt"
```

Lượt toàn bộ sau cô lập fixture nhiệt độ:
**419 passed, 1 failed, 1 skipped, 1 warning in 1873.79s (0:31:13)**,
exit code 1; log `%TEMP%/bridge-f1-final-acceptance.txt`.

Fixture nhiệt độ đã đạt trong lượt này. Lỗi duy nhất là
`test_ten_consecutive_run_stop_no_orphan`, audit cũ đếm QEMU toàn máy và báo
hai PID mới mà không giữ thông tin ownership. Các PID đó không còn khi đọc
lại sau suite, nên không thể kết luận nguồn tạo chúng từ log cũ. Đã sửa audit
để chỉ đo process thuộc Job của chính runner, giữ handle tránh nhầm PID reuse.

```powershell
python -m pytest bridge/tests/test_emulator_live.py::test_ten_consecutive_run_stop_no_orphan -q -s --tb=short
```

**1 passed in 162.62s (0:02:42)**, exit code 0; log
`%TEMP%/bridge-f1-owned-process.txt`. Cả 10 vòng Run/Stop firmware thật trên
Renode/QEMU sạch process, và cuối fixture có `new orphan processes={}`.
Đây là lần chạy lại test audit đã sửa; chưa chạy thêm toàn bộ suite sau thay
đổi test này. Production code F1 không đổi bởi sửa fixture/audit.

Mọi test F1 đều chạy, không skip vì runtime. 12 ca QEMU × lab/board đều khớp
native. Skip duy nhất là test phủ định QEMU cũ, vì runtime đã có virtual_clock.
Log và dữ liệu test ở TEMP. Warning đơn lẻ là Starlette/httpx deprecation.

## C1 — Input đặt khi firmware dừng (PROJECT_SPEC 16.6, ngoại lệ)

- runner.py: từng mục cache ghi nhận input hợp lệ nhận lúc không có process
  sống (kể cả process đã tự thoát). configure_inputs chỉ giữ lại những mục
  đó sau khi áp dụng xóa theo board/chân. Các mục khác vẫn bị xóa như F1.
- Spawn thành công tiêu thụ dấu bảo vệ. Stop, snapshot, configure, lỗi build
  hoặc lỗi spawn không biến input cũ thành input mới và không tiêu thụ dấu.
  RTC giữ nguyên mốc nhận monotonic khi được bảo vệ, không đặt lại giờ.
- tests/test_stopped_inputs_c1.py: 7 loại input, chỉ giữ slot được sửa; board
  đổi/wiring đổi; WS DHT=30.5°C/65%, distance=150 mm trước Run được replay;
  cân 500 g từ lần đang chạy cũ vẫn bị xóa; Run tiếp theo không giữ dấu cũ;
  input sai, spawn lỗi, firmware tự thoát.
- tests/test_phase_f1.py: test cache cũ thực sự start/stop firmware để giá trị
  thuộc lần chạy cũ, thay vì coi mọi input đặt offline là dữ liệu cần xóa.
- README.md cập nhật ngoại lệ. Không sửa UI/runtime/coordination.

Test liên quan chạy trước UI check:

```powershell
python -m pytest bridge/tests/test_stopped_inputs_c1.py bridge/tests/test_phase_f1.py bridge/tests/test_input_sync.py bridge/tests/test_runner.py -q --tb=short
```

**41 passed, 1 warning in 20.03s**, exit code 0;
log `%TEMP%/bridge-c1-unit.txt`.

### Nghiệm thu UI không dựa vào G2

Khi kiểm tra workspace, UI đã có G2 gửi lại cảm biến sau ready. Harness
`bridge/tests/run_ui_check_c1.py` chạy nguyên coordination/ui_check.py bằng
runpy, không sửa các ca/assertion hoặc file UI trên đĩa. Chỉ đổi app ASGI
của child sang cùng server production có middleware phục vụ app.js snapshot
với G2 tắt: vô hiệu nhánh ready gửi lại, cờ resync khi đổi Run, và guard bỏ
qua snapshot trong khi Run. Mỗi mẫu source phải xuất hiện đúng một lần;
source khác dự kiến thì harness dừng. Header X-C1-G2-Disabled được kiểm trước
Chrome; chỉ thành công nếu đủ 58 kết quả và tất cả đạt. Log ghi hash source.

Đã phát hiện lượt ui_check của agent khác và chờ kết thúc, không kill process
đó; kiểm lại danh sách process trước khi chạy. Các bước của Codex chạy tuần tự.
Lượt đầu dừng do console cp1252 không in được tên ca tiếng Việt (11/11 ca đã
chạy đạt), log `%TEMP%/bridge-c1-ui-check-no-g2.txt`. Chạy lại với UTF-8:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
$env:PYTHONIOENCODING = 'utf-8'
python -m bridge.tests.run_ui_check_c1
```

**UI check: 58/58 passed, exit code 0**, G2 bị tắt trong bản JS phục vụ cho
test. Log `%TEMP%/bridge-c1-ui-check-no-g2-utf8.txt`. Hai ca E2 F446RE/F411RE
đọc đúng T:30.5°C H:65% / D:15.0cm từ giá trị đặt trước Run, sau đó đổi thành
T:-5.2°C / D:30.0cm đúng. Lab06 Renode đạt 10/10. Shutdown không còn emulator.

Chỉ sau khi UI check kết thúc và kiểm lại không có test agent khác mới chạy:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest bridge/tests -q -s --tb=short -rs
```

**431 passed, 1 skipped, 1 warning in 1778.93s (0:29:38)**, exit code 0;
log `%TEMP%/bridge-c1-full.txt`. Đây là một lượt toàn bộ sạch, chạy sau UI check.
Cả 12 ca QEMU (6 lab × 2 board ESP32) chạy thật và khớp native từng test;
10 lượt Run/Stop đều sạch process, các lần shutdown pool báo
`new orphan processes={}`. Skip duy nhất là test từ chối chấm QEMU cũ vì runtime
đã có đồng hồ ảo; đường chấm QEMU được kiểm bằng nhóm live thay thế.
Warning duy nhất là Starlette/httpx deprecation, không phải lỗi test.

Kết luận nghiệm thu C1: input hợp lệ đặt khi firmware dừng được giữ cho Run
kế tiếp, kể cả đổi board; input cũ từ lúc firmware chạy vẫn bị xóa khi đổi
đấu dây. UI đạt 58/58 khi tắt G2, rồi toàn bộ pytest đạt trong một lượt sạch.
