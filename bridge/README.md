# Python bridge

Theo hợp đồng trong `PROJECT_SPEC.md`. Chạy từ root `vọc_code/`, dùng
CPython 3.10+ và môi trường ảo riêng, không dùng Python MSYS2 đang có trong PATH.

```powershell
py -3.14 -m venv bridge/.venv
.\bridge\.venv\Scripts\python.exe -m pip install -r bridge/requirements.txt
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --host 127.0.0.1 --port 8000
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests
```

Linux/macOS: `python3 -m venv bridge/.venv`, sau đó dùng
`bridge/.venv/bin/python` thay executable Windows ở trên. Windows chạy Uvicorn
không có `--reload`/`--workers`. `python -m bridge` chọn Proactor loop rõ ràng;
nếu host dùng Selector loop không hỗ trợ asyncio subprocess, runner tự chuyển
sang `Popen` với các thread đọc/ghi pipe.

Compiler được chọn theo `VHAL_CC`, rồi `gcc`, rồi `clang` nếu biến chưa đặt.
`VHAL_CC` là tên executable hoặc đường dẫn đầy đủ, không phải chuỗi shell chứa
cờ lệnh. Nếu đã đặt mà compiler không tồn tại, build báo lỗi rõ ràng.
Thư mục compiler được thêm vào PATH cho cả build và firmware để tìm các DLL.
Biến môi trường User mới đặt chỉ có trong tiến trình khởi động từ shell mới;
cũng có thể đặt cho phiên PowerShell hiện tại:

```powershell
$env:VHAL_CC = 'C:\msys64\ucrt64\bin\gcc.exe'
```

Nguồn sự thật cho build là `c-runtime/boards/boards.json` (PROJECT_SPEC 9.2).
`generic` mặc định; các profile khác hiện là `nucleo_f446re`, `nucleo_f411re`,
`esp32_arduino`, `esp32_idf`. Bridge đọc nguồn, include_dirs, defines,
force_include, chuẩn ngôn ngữ và thư viện link từ manifest.
`VHAL_CXX` chọn C++ compiler; nếu chưa đặt, suy ra g++/clang++/c++ cùng thư mục
CC (giữ phần đuôi phiên bản/target). Không có CXX thì build C++ báo lỗi rõ ràng.
Thư mục của cả CC/CXX được thêm vào PATH để tìm DLL. Các board STM32/ESP32
trên Windows cần mingw-w64 GCC ≥8 hoặc clang; GCC 6.3 bị từ chối với hướng dẫn
đặt VHAL_CC, còn generic vẫn được hỗ trợ.

Bridge sao chép src và các thư mục source/include cần cho board vào build tạm,
truyền đường dẫn tương đối để hỗ trợ root Unicode. Mỗi nguồn được compile
thành object riêng bằng CC/C11 hoặc CXX/gnu++17; force_include chỉ dùng cho file
người dùng. Board lang=cpp link bằng CXX; file .ino được lưu thành firmware.cpp,
không tự sinh prototype như Arduino IDE. Warning/error giữ số dòng firmware.c
hoặc firmware.cpp. Timeout 30 giây áp dụng cho toàn bộ build, gồm các object/link.
File nguồn/binary tạm (`.exe` trên Windows) được thu hồi khi stop, chạy code
mới hoặc shutdown. Firmware tự thoát giữ build đến stop/run/shutdown tiếp theo.

Mở http://127.0.0.1:8000. Thiếu `web-ui/` vẫn khởi động và dùng API được;
thêm UI sau khi server chạy cần khởi động lại để mount.

- `GET /api/boards`: array các profile trong boards.json, giữ toàn bộ metadata.
- `GET /api/examples`: array `{name, board, code}` từ examples_dir của từng board;
  quét trực tiếp .c/.cpp/.ino, theo thứ tự board trong manifest rồi tên file.
  Các ví dụ generic vẫn ở trực tiếp c-runtime/examples/.
- `POST /api/run`: body `{"code":"...","board":"nucleo_f446re"}`; board thiếu
  mặc định generic; board lạ trả `{ok:false,error:"Unknown board ..."}` và giữ
  firmware đang chạy. Trả `{ok,message}` hoặc
  `{ok:false,error}`. Log warning có trong message và status running. Payload
  thiếu/rỗng trả HTTP 422.
- `POST /api/stop`: `{ok:true}`, gọi nhiều lần an toàn.
- `WS /ws`: nhận status hiện tại và firmware events. Input chỉ chấp nhận
  `btn` (id 0..3, state 0|1), `adc` (ch 0..1, val 0..4095), `uart_rx`
  (text ≤2048 ký tự) và `temp` (val là int m°C trong -55000..125000).
  Số trong input WS phải là int, không chấp nhận bool/float/string.

Mọi tab dùng chung một firmware và cache bốn nút/hai ADC/nhiệt độ. Input sai bị bỏ;
input đúng vẫn cập nhật cache khi chưa chạy hoặc đang compile. Khi nhận
`ready`, bridge replay mọi giá trị khác 0 trước khi forward ready ra browser.
Thứ tự replay là btn → adc → temp; temp được replay nếu đã nhận giá trị hợp lệ,
kể cả 0 °C. Chưa gửi temp thì giữ mặc định của runtime là 25 °C.
Sau replay luôn ghi `{"type":"sync"}`, kể cả khi cache toàn 0. UART không được
cache/replay. Runtime giai đoạn B chờ sync trong vhal_init/HAL_Init trước khi
chạy code người dùng, nên lần đọc ADC/nút đầu tiên đã có input replay.
`VHAL_SYNC_TIMEOUT_MS` mặc định 300 ms, đặt 0 thì runtime không chờ; việc tự tắt
handshake làm mất bảo đảm lần đọc đầu. Firmware cũ không biết sync sẽ bỏ qua nó.

Prelude do profile force-include chuyển printf/puts/putchar thành UART JSON;
stderr và stdout thô vẫn được bọc raw. Không dùng fprintf(stdout,...) hoặc
fwrite(stdout,...): có thể xen vào và làm hỏng dòng JSON.

Firmware không phát ready trong 3 giây bị kill và báo error gợi ý kiểm tra
`vhal_init()`. Dòng stdout không phải JSON object và mọi dòng stderr được bọc
`uart_tx` với `raw:true`, `ts:null`, kết thúc bằng newline. UTF-8 lỗi được thay
bằng ký tự replacement. Dòng vượt 1 MiB bị bỏ đến newline tiếp theo; stderr
vẫn giữ 8 KiB cuối để báo exit code. Stop đóng stdin, terminate, đợi tối đa
1 giây rồi kill/wait; shutdown dọn cả subprocess lẫn các task gửi WebSocket.

Mỗi client có queue tối đa 256 event, gửi theo cửa sổ 30 ms, tối đa 64 event
mỗi cửa sổ. OLED giữ frame mới nhất; GPIO/PWM giữ giá trị mới nhất theo pin và
loại event; UART liên tiếp cùng raw flag được gộp, giữ tối đa 8192 ký tự mới
nhất trong batch. Lúc quá tải bỏ event dữ liệu cũ, giữ status/ready. Queue chỉ
toàn status/ready mà vẫn đầy thì đóng 1013 để client reconnect, thay vì âm thầm
bỏ control event. Socket send quá 2 giây hoặc lỗi cũng đóng 1013. Một browser
chưa đọc nhưng transport vẫn nhận được dữ liệu chưa phải lỗi send.

`pytest.ini` đặt cache và thư mục tạm trong `bridge/`, được `.gitignore` bỏ qua;
không sinh thư mục test mới ở root. Mock script tests không cần C/compiler;
test C thật skip nếu thiếu runtime/compiler. Fixture compile cả ba lab và
thu hồi binary sau test. `test_e2e_scenario.py` kiểm tra toggle/debounce và
heartbeat, traffic FSM/pedestrian, pixel OLED theo ADC, PWM, UART status/bogus,
và replay khi khởi động lại. Các mục review 1–7 có test trong
`test_review_r2.py` và `test_compiler.py`. `test_boards.py` kiểm tra lệnh build
cho mọi profile, CXX, API, sync, compile/run toàn bộ ví dụ, nút active-low Nucleo,
UART Arduino và giá trị ADC đọc ngay sau init.

Bridge chạy C bằng quyền tài khoản hiện tại, dùng cho firmware tin cậy cục bộ.

## Ngoại vi giai đoạn C (PROJECT_SPEC 11)

Giao diện gửi nhiệt độ bằng m°C: `{"type":"temp","val":31500}` đặt 31,5 °C.
Firmware phát `tone` (`freq` Hz, 0 = tắt) và `seg7` (`data` 4 byte hex, `on`,
`ts`); bridge chuyển các event này nguyên vẹn tới WebSocket, không lọc theo
loại sự kiện. Source/header mới trong profile được compiler/cache đọc tự động,
gồm runtime I2C/timer/buzzer/seg7 và thanh ghi STM32.

Runner (cả asyncio và Popen fallback) và grader thử lại khi CreateProcess báo
PermissionError: tối đa 40 lần, cách nhau 250 ms (~10 s), như tham chiếu.
Các lỗi khác được báo ngay. Nhánh asyncio dùng sleep bất đồng bộ; fallback
chạy trong worker thread. Khi stop/shutdown vẫn kill/wait process trước cleanup.
Nếu phần mềm bảo mật còn khóa file sau khi process chết, cleanup bỏ qua lỗi đó;
thư mục tạm có thể còn lại, nhưng không giữ firmware đang chạy.

## Chấm bài (PROJECT_SPEC 10)

```powershell
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai.c --board generic --lab lab02_button --json ketqua.json
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai1.c bai2.c --board nucleo_f446re --scenario scenario.json --jobs 4 --json ketqua.json
```

CLI in bảng điểm tiếng Việt. Một file xuất một object JSON; nhiều file xuất
mảng theo thứ tự file. Exit code 0: tất cả đạt điểm tối đa; 1: có bài chưa đạt
hoặc build lỗi; 2: tham số/kịch bản/file không hợp lệ. `--jobs` là số test tối
đa chạy song song trong một bài, mặc định 4; kết quả giữ thứ tự scenario.
Với `--scenario` không chọn lab, trường `lab` trong báo cáo là `null`.

Build một lần cho mỗi bài; mỗi test là process mới với `VHAL_CLOCK=virtual`,
replay initial → sync → các lệnh run theo ms ảo. Grader không dùng runner tương
tác, không gửi event qua `/ws` và không đổi biến môi trường toàn cục. Watchdog
ready 10 giây; watchdog chờ time mặc định 5 giây (`real_timeout_s` trong scenario).
Thông điệp lỗi runtime và mô tả bước bằng tiếng Việt; báo cáo chứa tối đa 2000
ký tự cuối UART, warnings runtime, điểm từng test và bước fail đầu tiên.

Scenario giai đoạn C nhận `{"temp":31.5}` và `initial.temp` theo **°C**
(-55..125, không nhận bool), gửi `int(round(°C * 1000))` đúng như tham chiếu.
Điều kiện `{"tone":2000}` hoặc `{"tone":{"min":1900,"max":2100}}` xét buzzer;
`{"seg7":"31.5"}` xét chữ TM1637 sau khi strip hai đầu; chuỗi rỗng nghĩa tắt.
Cả tone và seg7 dùng được trong hold/all/any. Giải mã theo SEG7_CHARS của tham
chiếu: bit7 chữ số 1 là hai chấm, các vị trí khác là chấm thập phân, ký tự lạ
thành `?`. Ví dụ `004f866d` → `" 31.5"`, `06db4f66` → `"12:34"`.

Runtime C có bộ phá kẹt thời gian ảo: vòng lặp thuần `while(1){}` vẫn cho thời
gian tiến và trượt vì output sai, không còn tự động báo treo. Watchdog vẫn bắt
firmware thật sự không trả time; test dùng script giả gửi ready rồi im lặng.
Các vòng quay chờ được phá kẹt có thể chấm chậm hơn vì mỗi ms ảo tốn khoảng
2 ms CPU, đúng mục 11.3. Lab05 nhiệt kế/báo động được chấm trên cả năm board.

- `GET /api/labs`: metadata lab, đề Markdown, starter theo board, tên/điểm test
  và tổng điểm; không trả steps, solutions hoặc đường dẫn lời giải.
- `POST /api/grade`: `{"code":"...","board":"generic","lab":"lab02_button"}`.
  Trả báo cáo chấm; board không thuộc lab trả `{ok:false,error:...}`. Tối đa hai
  bài đang chấm đồng thời; các request tiếp theo chờ, không bị từ chối.

Runtime object cache mặc định ở thư mục temp user `vhal-runtime-objects-v1/`,
ngoài repo. Cache chứa `.o` runtime và log; **không** lưu nguồn/object học viên
hay executable của bài. Key gồm board/profile, flags, đường dẫn và `--version`
của CC/CXX, hash nội dung mọi file trong các thư mục source/include đã staging.
Đổi header dù mtime không đổi vẫn rebuild. Bundle được ghi vào thư mục tạm rồi
rename nguyên khối; hai builder có thể làm trùng công việc nhưng không thấy
bundle nửa chừng. Object restore kiểm tra SHA-256; cache lỗi được bỏ qua.
Cache áp dụng tự động cho cả Run và Grade. `VHAL_BUILD_CACHE=0` hoặc
`compile_code(..., use_cache=False)` tắt cache để debug; `cache_root` là điểm
tiêm thư mục riêng cho test. Bộ chấm tự chứa logic trong bridge, không import
`c-runtime/tests/check_labs.py`; test đối chiếu gọi script tham chiếu bằng process riêng.

## Firmware thật (PROJECT_SPEC 12)

Chạy server từ thư mục gốc bằng `python -m uvicorn bridge.server:app --reload`.
`POST /api/run` và `POST /api/grade` nhận `engine: "native"` (mặc định)
hoặc `engine: "emulator"`. Ví dụ Run:

```json
{"code":"...","board":"nucleo_f446re","engine":"emulator"}
```

`GET /api/boards` thêm trường `emulator` chứa tên emulator, `available` và
`features` từ `c-runtime/emu/api.py`; board generic nhận `null`. Toolchain thiếu,
board hoặc engine không hợp lệ đều trả `ok: false` và thông báo cụ thể.
Bridge chỉ dùng API build của runtime, giữ nguyên mã học viên; build chạy trong
thread, thư mục tạm ASCII trong TEMP. stdout/stderr và input WebSocket dùng
cùng giao thức như native, gồm replay nhiệt độ trước `sync`.

Khi có Renode, server tự mở pool một lần và giữ stdin mở đến shutdown. Pool
hâm nóng mỗi board STM32 khoảng 30–40 giây; trong lúc chưa có instance sẵn,
runner khởi động lạnh. Timeout ready emulator là 60 giây. Stop/Run mới đóng
stdin runner, chờ tối đa 5 giây rồi kill cả cây nếu cần. Shutdown đóng cả pool;
các Renode nhàn rỗi do pool quản lý được giữ lại giữa các lần Run. Bridge theo
dõi riêng instance mượn từ pool để dọn cả khi runner bị kill cưỡng bức.

```powershell
python -m bridge.grade bai.c --board nucleo_f446re --lab lab05_thermo_alarm --engine emulator --json ketqua.json
```

CLI tự quản lý pool trong suốt lần chấm. Emulator build một lần cho mỗi bài,
mỗi test mở runner mới với đồng hồ ảo; tối đa hai phiên emulator đang chạy
trong một bridge process (Run và Grade dùng chung giới hạn). Watchdog ready
và chờ output đều 60 giây. STM32/Renode hỗ trợ chấm; ESP32/QEMU hiện trả lỗi
"Chấm bài trên QEMU chưa hỗ trợ, hãy dùng chế độ mô phỏng nhanh".

Chạy `python -m pytest bridge/tests -q`. Các test mock chạy độc lập với toolchain;
`test_emulator_live.py` kiểm tra thật qua HTTP/WebSocket và tự skip theo
`api.engines()` khi công cụ không sẵn sàng. Test live cần vài phút cho pool,
build ESP32, 10 chu kỳ Run/Stop và đối chiếu chấm từng test. Kết quả kiểm chứng
giai đoạn D được ghi trong `bridge/REVIEW_D_REPORT.md`.

## Dự án và ngoại vi E1

Run và Grade nhận `files: [{"path":"Core/Src/main.c","content":"..."}]`
thay cho `code`; chỉ gửi một trong hai. `POST /api/project/analyze` nhận `files`
và `board` tùy chọn, trả nhận diện và kế hoạch rút gọn. Quy tắc chọn file,
prototype Arduino, giới hạn 300 file/4 MB và kiểm tra `vhal.json` đều do
`c-runtime/project/project.py` thực hiện. HTTP POST giới hạn 6 MB trước parse JSON.

Compiler native dùng từng unit/ngôn ngữ/force-include của plan, include dự án
đứng trước include board; runtime object cache giữ độc lập với mã học viên.
Emulator nhận nguyên cây file đã kiểm đường dẫn, để runtime tự lập kế hoạch.
`plan.env` được truyền ở cả Run/Grade. Ví dụ thư mục trả `files`, ví dụ lẻ trả `code`.

WebSocket nhận `dht` (m°C −40000..80000, m%RH 0..100000) và `distance`
(`mm`: 0 hoặc 20..4000), cache và replay trước sync. Grader dùng °C/% cho bước
`dht`, mm cho `distance`; thêm điều kiện LCD `is/re`, servo góc 0..180 và RGB
với `tol` mặc định 10, kể cả `hold/all/any`. Event LCD/servo/RGB được chuyển nguyên.
Test lab06 tự chạy khi runtime cung cấp thư mục lab tương ứng.

Bổ sung E1.3: build native có timeout mặc định 45 giây. Unit có `library`
được dịch với `-w`; mã học viên vẫn giữ cảnh báo. Include thư viện tuyệt đối
được giữ nguyên. Object thư viện cache ở `vhal-runtime-objects-v1/libraries-v1`
trong TEMP, tách khỏi object học viên. Khóa gồm lệnh dịch, toolchain/runtime,
mtime/kích thước thư viện và hash header dự án; đổi header/flags/toolchain sẽ rebuild.
`VHAL_BUILD_CACHE=0` hoặc `use_cache=False` tắt cả cache runtime và thư viện.
Metadata `/api/labs` có `requires`; chấm emulator kiểm virtual_clock trước,
rồi từ chối nếu thiếu tính năng lab yêu cầu (ví dụ lab06 cần dht).

Trên Windows, cả Run native và tiến trình chấm native đều thuộc Job Object có
`KILL_ON_JOB_CLOSE`. Child được tạo suspended, gắn Job thành công rồi mới resume;
nếu không gắn được thì build/run báo lỗi và dọn child. Vì vậy kill cứng tiến trình
bridge cũng dừng firmware native và các tiến trình con, kể cả nhánh Selector
fallback. Stop native vẫn dùng terminate/kill/wait như trước, sau đó đóng Job.

E2: Run/Grade lập plan trong worker thread. Build native nhận lại chính plan
đã kiểm qua tham số `compile_code(..., plan=...)`; gọi compiler/CLI trực tiếp
không truyền plan vẫn tự lập như trước. Emulator cũng tái dùng plan preflight
trong bridge; `api.build` của runtime tiếp tục tự lập plan cho firmware thật.
Test lab06 Renode tự bật khi features có `dht`, so từng test với native.

## Tiến độ và hủy chấm (E3)

`POST /api/grade` nhận `grade_id` tùy chọn: 1–64 ký tự `A-Z a-z 0-9 _ -`.
ID đang được dùng bị từ chối. Khi có ID, `/ws` phát `grade_progress`: `queued`
chỉ khi chờ chỗ, `build`, `tests` done=0/total, rồi một event sau mỗi test xong
với done/total/index/test/passed. Event theo thứ tự hoàn thành; báo cáo HTTP giữ
thứ tự kịch bản. Không gửi ID thì không phát tiến độ; CLI giữ giao diện cũ.

`POST /api/grade/cancel` với `{"grade_id":"..."}` hủy idempotent. API đợi
worker dọn cây process và thư mục build rồi trả `{"ok":true}`; POST grade trả
`{"ok":false,"cancelled":true,"error":"Đã hủy chấm bài"}`. Compiler đang chạy
có thể chạy nốt, nhưng không bắt đầu test mới. Firmware tương tác không bị hủy.

Chấm QEMU tự được bật khi features có `virtual_clock`; mỗi test chạy runner
riêng, không dùng pool/LeaseProxy. Test 6 lab × 2 board ESP32 tự skip đến khi
runtime hỗ trợ, với lý do `QEMU chưa có đồng hồ ảo (E3)`.

Chạy test bằng `python -m pytest bridge/tests`; basetemp mới được tạo trong TEMP,
cache ở TEMP/bridge-pytest-cache. Không cần tạo thư mục test/cache trong repo.

## Cân HX711 và đồng hồ DS3231 (E4)

WebSocket nhận `{"type":"weight","ch":0,"mg":125500}`: kênh 0–1,
mg nguyên −5000000..50000000. Bridge chỉ replay kênh đã được người dùng đặt,
kể cả giá trị 0, trước `sync` khi firmware mới gửi `ready`.

Đặt giờ bằng `{"type":"rtc","time":"2026-11-21T07:59:55"}`: giờ địa phương,
đúng đến giây, ngày hợp lệ trong năm 2000–2099. Bridge lưu giờ cùng thời điểm
monotonic nhận input; khi firmware khởi động lại, replay cộng số giây đã trôi.
Sự kiện `rtc` từ firmware chuyển nguyên lên UI và không thay cache của người dùng.
Các input sai bị bỏ qua, không đổi cache.

Grader hỗ trợ bước `{"weight":{"ch":0,"g":120.5}}`,
`{"rtc":"2026-01-01T07:59:55"}` và initial
`{"weight":{"0":0,"1":50},"rtc":"2026-01-01T07:59:55"}`.
Khối lượng tính bằng g (−5000..50000), đổi sang mg với `int(round(g * 1000))`;
giờ chấm luôn gửi nguyên giá trị kịch bản, không cộng thời gian thực.
Board L476RG tự đọc từ manifest, E4.1 chỉ hỗ trợ engine native.

`GET /api/labs` trả thêm `wiring` (null khi không có). Khi chấm `code` một
file theo lab, cả API và CLI lập plan với đấu dây trong metadata của lab,
như thêm `vhal.json`. Với dự án gửi `files`, giữ nguyên cấu hình dự án.
Run code lab từ UI gửi dự án có `vhal.json` tương ứng như mục 15.8.

Test độc lập: `python -m pytest bridge/tests/test_phase_e4.py`.
`test_pet_feeder_live.py` tự bật khi có `c-runtime/labs/lab07_pet_feeder`,
chấm 10/10 trên L476RG/F446RE và đối chiếu từng test với `check_labs.py`.

Mở lại trang giữ nguyên cache cân/giờ. Frame `status` đầu tiên có thêm
`input_state: {"weight":{"0":1199000,"1":0},"rtc":"2026-01-01T08:00:02"}`
(rtc null nếu chưa đặt). Sau input cân/giờ hợp lệ, bridge broadcast frame
`type: "input_state"` với cùng cấu trúc tới mọi tab. UI áp dụng mà không gửi
ngược giá trị mặc định; không xóa cache khi client cuối ngắt kết nối.
Giờ snapshot và replay cùng cộng thời gian monotonic. Hợp đồng ở PROJECT_SPEC
mục 8.4; test `bridge/tests/test_input_sync.py` có tái hiện Chrome headless.

## Trình dựng dự án F1

`GET /api/parts` trả nguyên danh mục `project.parts()` của runtime.
`POST /api/wiring/check` nhận `{ "board": "nucleo_f446re", "wiring": {} }`,
trả nguyên kết quả kiểm của runtime; payload wiring phải là object.
Cả hai API chạy ngoài event loop. `analysis` của `/api/project/analyze` giữ
nguyên các trường runtime, bao gồm `issues`, `connections`, `scene`.

`scene.json` đi qua pipeline dự án bình thường; bridge không diễn giải scene
hay tự kiểm luật điện. Scene hỏng chỉ được runtime cảnh báo, không chặn build.

Trước khi khởi động firmware mới sau build thành công, bridge so wiring đã
phân giải với lần Run trước. Chân/slot đổi hoặc mất sẽ xóa cache input tương
ứng và phát input_state mới trước ready/replay; đổi board xóa cache cũ. Đổi hệ số
HX711 scale/offset/rate không xóa cân. Lần Run đầu giữ cache, Stop không quên
wiring lần trước, và Grade không tham gia quản lý cache tương tác này.
Ngoại lệ C1: từng giá trị hợp lệ người dùng đặt khi không có firmware sống
được giữ cho Run sắp tới, kể cả khi đổi board/đấu dây. Run khởi động thành công
mới tiêu thụ ngoại lệ này; Stop, đọc snapshot và build/launch lỗi không tiêu thụ.
Giá trị đặt trong lần chạy cũ vẫn bị xóa khi đổi chân hoặc board theo luật trên.
Snapshot bổ sung buttons/adcs/temp_mc/dht/distance cùng weight/rtc để phản
ánh mọi cache bị xóa. RTC/LM75 bị xóa khi đổi địa chỉ hoặc bus/chân bus I2C.
