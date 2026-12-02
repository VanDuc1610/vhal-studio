# Báo cáo E4 — bridge

Theo `coordination/BRIEF_E4_CODEX.md` và PROJECT_SPEC mục 15. Chỉ sửa `bridge/`.

**Trạng thái:** phần bridge đã triển khai, gồm bổ sung 15.8. Nhóm kiểm chứng
bridge đạt **115 passed**. Đã chạy toàn bộ suite: **391 passed, 7 failed,
1 skipped**; hai lỗi fixture bridge đã được sửa và chạy lại đạt. Lab07 của
runtime vẫn chưa đạt 10/10: bản cập nhật mới nhất cho **7/10 ở cả bridge và
tham chiếu**; còn timeout kịch bản và mutant ngưỡng chưa thể quan sát lỗi.
Chưa thể kết luận nghiệm thu toàn bộ xanh. Chi tiết và log thật ở dưới.

## File thay đổi

- `sensors.py`: parser dùng chung cho giờ DS3231. Đúng chuỗi ASCII
  `YYYY-MM-DDTHH:MM:SS`, năm 2000–2099; kiểm ngày nhuận và mọi trường ngày/giờ.
  Khởi tạo datetime theo từng trường để Python không tự chuẩn hóa `24:00`
  thành ngày hôm sau.
- `runner.py`: kiểm weight (kênh 0–1, mg nguyên −5000000..50000000, không nhận
  bool/float), rtc; cache cân từng kênh, chỉ replay kênh đã đặt, kể cả số 0.
  Cache RTC gồm giờ người dùng đặt và thời điểm monotonic nhận; replay cộng
  số giây trôi, giữ nguyên mốc qua nhiều lần Run/Stop, không mất phần giây lẻ.
  Input sai không đổi cache. Mọi replay trước sync. Clock có thể tiêm vào test.
  Output rtc firmware vẫn chuyển tiếp; không dùng để cập nhật cache người dùng.
- `grade.py`: kiểm bước/initial weight và rtc bằng ScenarioError tiếng Việt;
  g trong −5000..50000 đổi thành mg với `int(round(g * 1000))` như cách đổi
  đơn vị hiện có. Bước và initial rtc gửi nguyên chuỗi, không cộng thời gian
  thực. Initial gửi trước sync. Có mô tả bước tiếng Việt và tôn trọng desc.
  CLI/direct chấm code lab dùng plan với wiring từ metadata; list_labs trả wiring.
- `projects.py`: prepare nhận wiring tùy chọn, gọi API files_from_code của
  runtime để sinh vhal.json cho code một file; dự án files giữ nguyên.
- `server.py`: preflight Grade đọc wiring lab trong worker thread rồi chuẩn
  bị plan đúng một lần, truyền lại vào grader/compiler như E2; kiểm grade_id,
  queued/cancel và firmware tương tác giữ nguyên.
- `tests/test_phase_e4.py`: kiểm biên hợp lệ/sai; ngày nhuận, năm, định dạng,
  bool/NaN/Infinity; cache/replay bằng clock giả qua ngày nhuận, giao thừa,
  nhiều lần restart; firmware không được đặt cache; HTTP/WebSocket qua
  TestClient; grader chạy process Python giả để kiểm thứ tự initial/sync và
  giá trị đổi đơn vị/giờ gửi xuống. Test độc lập runtime E4.
- `tests/test_pet_feeder_live.py`: hai board nucleo_l476rg/nucleo_f446re,
  yêu cầu lab07 đạt 10/10 và đối chiếu score/name/passed/t_end/failure.step
  với script tham chiếu. Skipif khi chưa có lab07, đúng lý do `lab07 chưa có (E4)`.
- `tests/test_qemu_grading_live.py`: chỉ tạo ca ESP32 nếu lab có lời giải cho
  board đó; tránh lỗi collection khi runtime thêm lab07 chỉ dành cho STM32.
- `README.md`: giao thức, đơn vị, semantics RTC, lệnh test E4.
- `tests/test_phase_c.py`: chọn theo ví dụ thermo thực có, giữ nguyên các
  kiểm tra HTTP/WS của mọi ví dụ hiện có. L476RG chỉ có ví dụ pet feeder,
  không còn gây StopIteration vì giả định cũ rằng mọi board có file thermo;
  board mới được kiểm bằng các test live lab07.
- `tests/test_grade_api.py`: kiểm schema thêm wiring và đối chiếu nguyên giá
  trị với lab.json, kể cả null khi metadata không có.
- `tests/test_emulator.py`: fixture test shutdown tạo metadata cho lab giả,
  vì preflight mới cần đọc wiring. Giữ nguyên assertion về thứ tự worker dọn
  xong trước khi đóng pool; không nới timeout hay bỏ kiểm tra.

Phần `/ws` sẵn có đã gọi validate_input/Runner.send, còn sự kiện firmware đã
được chuyển nguyên. `/api/boards` đọc manifest động. Test cấp một
manifest có L476RG (giữ bản thật nếu runtime đã có, thêm profile trong TEMP
nếu chưa có) và kiểm emulator:null, Run/Grade engine emulator đều trả
`Board nucleo_l476rg chưa có chế độ firmware thật` trước khi build.

## Kiểm chứng

```powershell
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_e4.py bridge/tests/test_pet_feeder_live.py bridge/tests/test_runner.py bridge/tests/test_scenario_validation.py -q --tb=short
```

**116 passed, 2 skipped, 1 warning in 2.28s**, exit code 0.
Log `%TEMP%/bridge-e4-unit.txt`. Hai skip là lab07 chưa có; cảnh báo là
Starlette/httpx deprecation đã có từ trước.

Lượt đầu phát hiện Python hiện tại chấp nhận ISO `24:00`; đã sửa parser kiểm
từng trường và chạy lại đạt. Không nới kỳ vọng test để chấp nhận giờ sai.

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short *> "$env:TEMP\bridge-e4-full.txt"
```

Lượt này đã dừng khi runtime/brief bổ sung mục 15.8 trong lúc đang chạy;
không dùng lượt dở làm kết quả nghiệm thu. Sẽ chạy lại toàn bộ trên bản cuối.

## Phụ thuộc runtime

Tại lúc bắt đầu kiểm chứng, runtime chưa có lab07, L476RG và weight/rtc trong
`c-runtime/tests/check_labs.py`. Chúng đã xuất hiện trong lượt pytest đầu;
brief cũng được bổ sung mục 15.8 (đấu dây riêng lab).

Đã bổ sung `projects.prepare(..., wiring=...)`, preflight API grade trong
worker thread đọc wiring của lab, CLI/direct grade cũng lập plan với wiring.
Không ghi đè dự án gửi files. `/api/labs` trả wiring nguyên metadata/null;
test schema API cũ cập nhật đúng hợp đồng mới. Mô tả bước và quy tắc initial
weight rỗng đã đồng bộ với script tham chiếu E4 vừa có.

**Phát hiện live ban đầu:** bridge chấm lab07 **5/10** trên cả L476RG/F446RE.
Chạy riêng script tham chiếu trên L476RG cũng **5/10**, cùng passed mask,
t_end và bước lỗi. Hai test `Cho ăn đầu phút khi thiếu` (3 điểm) và
`Đủ thức ăn thì không mở` (2 điểm) bắt đầu bằng hold servo tại t=0, khi
firmware chưa khởi tạo/phát servo. Cả hai trượt bước 1 tại t=0. Ba test
còn lại đạt, t_end lần lượt 1327, 2111, 527 ms.

Log `%TEMP%/bridge-e4-live.txt`: **2 failed, 102 passed, 1 warning in 52.39s**.
Chi tiết CLI bridge `%TEMP%/bridge-e4-actual.json` và `.txt`; script tham chiếu
`%TEMP%/bridge-e4-reference.json`. Lỗi message khác cách diễn đạt servo chưa
khởi tạo (bridge None, reference 0 µs), nhưng điểm/mask/bước/t_end trùng nhau.

Đây là vấn đề ở kịch bản runtime cần chủ module runtime xử lý. Không sửa
runtime, không đổi nghĩa hold, không hạ kỳ vọng 10/10 và không skip test để
giấu lỗi. Test live vẫn đối chiếu tham chiếu rồi kiểm 10/10.

Chẩn đoán bổ sung (không sửa file runtime): thử thêm expect servo trước hai
hold trong bản kịch bản chỉ nằm trong bộ nhớ vẫn cho 5/10 ở cả bridge và
reference, trượt sau 1000 ms (`%TEMP%/bridge-e4-startup-diagnostic.json`).
Vì vậy chỉ thêm bước chờ khởi tạo là **chưa đủ**.

Dấu vết raw tới 1000 ms (`%TEMP%/bridge-e4-servo-events.json`) xác nhận plan
có servo PA11, firmware phát `{"type":"servo","id":0,"us":1000,"ts":0}`,
bridge giải mã thành **45°**. Đúng công thức PROJECT_SPEC 13.6 và
`check_labs.py:servo_angle`: `(1000 - 500) / 2000 * 180 = 45`.
Nhưng các điều kiện cửa đóng của scenario lab07 yêu cầu **15..30°**, không
chứa 45°. Runtime cần đồng bộ khoảng góc với xung 1000 µs (hoặc lời giải)
và chờ trạng thái ban đầu trước hold; không sửa công thức bridge để chạy theo
khoảng sai. Xem kết quả nghiệm thu và cập nhật runtime ở cuối báo cáo.

## Nghiệm thu bản có mục 15.8

```powershell
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_e4.py bridge/tests/test_planning_e2.py -q --tb=short
```

**93 passed, 1 warning in 5.99s**, exit code 0; log
`%TEMP%/bridge-e4-wiring.txt`. Gồm hai ca code/files kiểm cả API và direct
grader dùng lab wiring hoặc giữ nguyên vhal.json riêng của dự án.

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short -rs *> "$env:TEMP\bridge-e4-acceptance.txt"
```

**391 passed, 7 failed, 1 skipped, 1 warning in 1675.15s (0:27:55)**,
exit code 1; log `%TEMP%/bridge-e4-acceptance.txt`.

Phân loại lỗi ở snapshot runtime lúc chạy:

- 3 lời giải lab07 (L476RG, F446RE, F411RE) ra 5/10.
- 2 test live lab07: khớp tham chiếu, nhưng cả hai bên chỉ 5/10.
- Fixture shutdown thiếu metadata lab: đã sửa và kiểm lại đạt.
- Test nhiệt độ giả định L476RG có ví dụ thermo: đã sửa chọn theo ví dụ
  thực có và kiểm lại đạt.

**12/12 ca QEMU thật** (lab01–lab06 × hai board ESP32) đều đạt điểm tối đa,
khớp native từng test. Skip duy nhất là test cũ yêu cầu QEMU từ chối chấm;
nay QEMU có virtual_clock nên test đó chủ động skip để kiểm đường chấm thật.
Warning duy nhất là deprecation Starlette/httpx đã có từ trước.

Nhóm board/compiler/cache chạy riêng: **58 passed, 1 warning in 132.88s**
(`%TEMP%/bridge-e4-early-failure.txt`). Lỗi sớm trong lượt đầy đủ được khoanh
vùng là `test_shutdown_drains_cancelled_grade_before_closing_pool`: fixture
cũ mock grader nhưng không có file lab.json/scenario.json nên preflight trả
lỗi trước khi vào mock. Đã thêm metadata hợp lệ vào fixture.

```powershell
python -m pytest bridge/tests/test_phase_e4.py bridge/tests/test_emulator.py bridge/tests/test_grading_e3.py bridge/tests/test_grade_api.py bridge/tests/test_planning_e2.py bridge/tests/test_server.py -q --tb=short
```

Sau sửa fixture: **115 passed, 1 warning in 48.76s**, exit code 0, log
`%TEMP%/bridge-e4-final-unit.txt`. Không đổi production code sau khi bắt đầu
lượt nghiệm thu cuối; fixture được sửa sau khi test tương ứng đã chạy trong
lượt đầy đủ, vì vậy kết quả đầy đủ vẫn sẽ ghi lỗi fixture cũ nếu có.

## Cập nhật runtime sau lượt đầy đủ

Phía runtime đã thêm expect servo khởi tạo và sửa khoảng góc đóng/mở trong
scenario. Chạy lại các ca từng lỗi và mutant:

```powershell
python -m pytest bridge/tests/test_grade.py bridge/tests/test_pet_feeder_live.py bridge/tests/test_emulator.py bridge/tests/test_phase_c.py -k 'lab07 or pet_feeder or shutdown_drains or real_temperature_examples' -q -s --tb=short
```

**7 passed, 6 failed, 109 deselected, 1 warning in 61.88s**; log
`%TEMP%/bridge-e4-resolved.txt`. Hai fixture bridge đã sửa đều đạt (shutdown
và các ví dụ nhiệt độ). Sáu lỗi hiện tại đều thuộc lab07: 3 lời giải, 2 test
live yêu cầu 10/10, 1 mutant threshold_200 chưa trượt must_fail.

Lời giải hiện **7/10** trên ba board; test live xác nhận bridge và script tham
chiếu khớp từng test trên L476RG/F446RE. Chỉ test `Cho ăn đầu phút khi thiếu`
(3 điểm) trượt. Log CLI `%TEMP%/bridge-e4-updated.json` và `.txt`:
bước 3 kết thúc tại **5001 ms**, servo vẫn 45°, LED0=0, LCD='DONG'.

Đo trực tiếp firmware tới 5500 ms (`%TEMP%/bridge-e4-feed-timing.json`) thấy
**FEED 08:00:00, servo 2000 µs, LED0=1 đều tại 5127 ms**. Scenario hiện chờ
3500 ms + expect within 1500 ms sau expect khởi tạo chỉ tốn 1 ms, nên deadline
5001 ms kết thúc trước vòng lấy mẫu đầu phút. Cần runtime nới cửa sổ tới sau
5127 ms (tính cả chu kỳ lấy mẫu), không sửa đồng hồ/timeout logic của grader.

Mutant `wrong/threshold_200.c` đổi điều kiện mở thành `grams < 200` nhưng còn
giữ `if (feeding && grams >= 100) feeding = 0`. Với 150 g, trạng thái mở bị
hủy ngay trong cùng vòng lặp trước khi xuất GPIO/servo, nên test `Đủ thức ăn
thì không mở` vẫn đạt; metadata must_fail hiện không khớp hành vi mutant.
Cần chủ runtime điều chỉnh mutant hoặc kịch bản bắt lỗi quan sát được.

Không đổi tiêu chí 10/10, không xfail/skip các lỗi lab07. Không chỉnh file
runtime. Cần hoàn tất hai điểm runtime trên rồi chạy lại nghiệm thu toàn bộ.
