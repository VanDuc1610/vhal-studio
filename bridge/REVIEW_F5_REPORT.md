# Báo cáo F5 — bridge

**Đạt phần bridge F5.** Một lượt toàn bộ sạch: **537 passed, 1 skipped,
1 warning**, exit 0, trong **3254.58s (54 phút 14 giây)**. Cả **13 ca F5**
đạt trong chính lượt này. Không chạy lại riêng ca nào sau lượt toàn bộ.

Theo hợp đồng cập nhật lúc 22:07, lab08 dùng F446/F411, ESP32 là ví dụ
riêng. Đã kiểm lời giải lab08 10/10 trên cả hai board, native và Renode;
hai bài sai được khai báo cho F446 có điểm thấp hơn ở cả hai engine.

Chỉ sửa `bridge/`, theo PROJECT_SPEC 20.2/20.6 và BRIEF_F5_CODEX.

## Thay đổi

- `projects.py`: `slot_limit(key)` đọc `runtime().LIMITS`.
- `runner.py`: validator, kích thước cache, reset khi đổi board và replay
  dùng giới hạn runtime; cả HX711 cũng lấy giới hạn runtime. Thay đổi
  DS1307 làm mất hiệu lực cache RTC như DS3231. Giữ nguyên tin LCD và cache
  bản sao nguyên vẹn; xóa cache LCD khi chạy firmware mới.
- `server.py`: gửi tin LCD đã cache ngay sau status cho WebSocket mới.
- `grade.py`: bỏ hằng số số slot LED/button/ADC/servo/HX711; kiểm initial,
  bước btn/press/adc theo runtime. Danh mục v2 cho phép hàng LCD 0–3;
  LCD tắt vẫn giữ đúng số hàng, đọc hàng chưa tồn tại trả chuỗi rỗng.
- `tests/test_phase_f5.py`: giới hạn thay đổi thực sự (thử 9/5 để phát hiện
  việc đổi sang hằng số 8/4), replay/reset; LCD 4×20 qua WS và reload;
  dự án đủ 11 part mới, 8 input số/4 ADC, Run/analyze/chấm thật; xung đột
  I2C; chuyển tiếp engine/parts; Blue Pill và lab08 native/emulator.
  Test phụ thuộc F5 dùng skipif `project.parts()["version"] < 2`, lý do
  `runtime F5 chưa có`. Lab08/engine chưa sẵn sàng có skip riêng.
- Các test cũ được cập nhật biên theo runtime: `test_phase_f1.py`,
  `test_input_sync.py`, `test_stopped_inputs_c1.py`, `test_review_r2.py`,
  `test_scenario_validation.py`, `test_projects_e1.py`.
- Các file `F5_*_LOG.txt`: log thực tế của từng lượt.

## Kiểm chứng đến hiện tại

Python: `bridge/.venv/Scripts/python.exe`; `VHAL_CC=C:\msys64\ucrt64\bin\gcc.exe`,
`PYTHONIOENCODING=utf-8`; các lệnh dùng `-p no:cacheprovider`.
Chạy ngoài sandbox do ACL helper của sandbox không khởi tạo được; không
thay đổi timeout hoặc thêm retry để che lỗi.

1. `-m pytest bridge/tests/test_phase_f5.py -k 'not bluepill and not lab08'
   bridge/tests/test_phase_f1.py bridge/tests/test_input_sync.py
   bridge/tests/test_stopped_inputs_c1.py bridge/tests/test_review_r2.py
   -q --tb=short -rs -p no:cacheprovider`
   → **4 failed, 58 passed, 6 deselected**, 41.90s. Lỗi: fixture mới thiếu
   name; default servo trùng ADC; fixture opaque API chưa cung cấp LIMITS;
   runtime engine chưa công bố lcd2004/ds1307. Ba lỗi fixture đã sửa.
2. `-m pytest bridge/tests/test_phase_f5.py -k 'not bluepill and not lab08
   and not engines' bridge/tests/test_phase_f1.py
   bridge/tests/test_scenario_validation.py bridge/tests/test_projects_e1.py
   -q --tb=short -rs -p no:cacheprovider`
   → **2 failed, 56 passed, 7 deselected**, 126.17s. Hai test cũ còn coi
   btn 4/ADC 2 là sai, đã sửa sang biên runtime.
3. `-m pytest bridge/tests/test_phase_f5.py -k 'not bluepill and not lab08
   and not engines' bridge/tests/test_scenario_validation.py
   -q --tb=short -rs -p no:cacheprovider`
   → **26 passed, 7 deselected**, 6.79s. Bao gồm gửi input khi dừng,
   gửi toàn bộ input khi chạy, Stop/Run lại, UART đọc đúng và chấm thật.

Các lượt trên đều có một Starlette/httpx deprecation warning hiện có.
Các failure ở những lượt đầu là lỗi fixture hoặc runtime đang xây dựng.
Lỗi khởi động Renode trong lượt trace được ghi riêng bên dưới. Các kết
quả nhóm nhỏ không thay cho lượt toàn bộ.

Người dùng đã xác nhận giữ riêng lượt pytest cuối, sẽ báo lúc bắt đầu.

4. `-m pytest bridge/tests/test_phase_f5.py -k bluepill -v --tb=short -rs
   -p no:cacheprovider` → **2 passed, 10 deselected**, 10.73s.
   Cả hai ví dụ Blue Pill Run/UART/Stop và chấm native đều đạt. Ví dụ
   `02_pir_relay_ldr` là dự án `main.c` + `vhal.json`, test nạp đủ cây tệp.

5. `-m pytest bridge/tests/test_phase_f5.py -k engines -q --tb=short -rs
   -p no:cacheprovider` → **1 passed, 11 deselected**, 0.46s.
6. `-m pytest bridge/tests/test_phase_f5.py::test_real_smart_home_lcd_reload
   bridge/tests/test_review_r2.py::test_replay_all_inputs_before_run_restart_and_during_startup
   bridge/tests/test_phase_f1.py -v --tb=short -rs -p no:cacheprovider`
   → **19 passed**, 14.18s. Gồm LCD 2004 từ firmware thật, reload, và
   thay đổi DS1307 làm mất hiệu lực cache RTC.
7. `-m pytest bridge/tests/test_phase_f5.py -v --tb=short -rs -p no:cacheprovider`
   → **3 failed, 10 passed**, 146.10s. Metadata lab08 mới có Nucleo,
   nên hai ca ESP32 KeyError; lời giải Renode Nucleo chỉ 5/10.
   Lượt nhóm nhỏ này có `check_labs` của runtime chạy song song;
   không dùng làm lượt toàn bộ sạch.
8. Chờ check_project khác kết thúc, chạy riêng
   `-m pytest bridge/tests/test_phase_f5.py -k 'lab08 and emulator and nucleo'
   -q -s --tb=short -rs -p no:cacheprovider`
   → **1 failed, 12 deselected**, 59.07s. Tái hiện 5/10: hai bài con
   “Có người lúc tối…” và “Trời sáng…” lỗi ở bước 1 vì LED1=0 thay vì 1.
   LCD/DS1307, gas và UART đều đạt. Chi tiết trong
   `F5_RENODE_DIAGNOSIS_LOG.txt`. Đây là lỗi tái hiện ổn định ở hai lượt,
   chưa phân loại là chập chờn; cần xem đường GPIO PB5 của runtime Renode.

Lượt trace tiếp theo không cho bằng chứng GPIO: cả 5 bài con lỗi khởi động
do Renode không mở cổng monitor, không gửi ready trong 60s. Lưu nguyên ở
`F5_RENODE_GPIO_TRACE.json`; không dùng trace rỗng này để suy luận PB5.
Trong lúc trace có test check_devices của runtime xuất hiện. Chưa dùng
lượt này để đánh giá chập chờn trong điều kiện chạy riêng.

Đọc mã runtime (không sửa): `_make_hook` trong
`c-runtime/emu/renode/vhal_renode.py` bỏ sự kiện khi mode chưa là OUTPUT;
firmware lab08 ghi PB5 HIGH trước `HAL_GPIO_Init`. Đây là một khả năng
làm mất sự kiện mức ban đầu; cần runtime kiểm chứng/sửa. Người dùng đã
xác nhận runtime vẫn đang được phát triển, nên chưa coi là bản hoàn tất.

Runtime đã bổ sung `_led_poll` trong `vhal_renode.py` lúc 21:51, để đọc bù
mức GPIO sau chuyển mode. Codex không sửa file runtime đó.
9. Kiểm lại riêng ca Renode sau bản sửa, cùng lệnh ở lượt 8, log
   `F5_RENODE_FIXED_LOG.txt` → **1 passed, 12 deselected**, 252.33s.
   Lời giải **10/10**, cả hai bài sai thấp hơn. Lỗi 5/10 trước đó là lỗi
   GPIO runtime đã được sửa, không phải ca được cho qua nhờ retry/timeout.
   Tại thời điểm đó còn chờ metadata/lời giải ESP32 theo hợp đồng cũ.

**Cập nhật hợp đồng 22:07:** đọc lại `coordination/BRIEF_F5_CODEX.md` và
PROJECT_SPEC 20.5/20.8 vừa sửa. Lab08 chỉ F446/F411 vì lab.json có một
wiring chung; bản ESP32 là ví dụ riêng. Thay hai ca lab08 ESP32 bằng
F411, vẫn yêu cầu 10/10 trên native và Renode. Không thêm skip để che lỗi;
hai lỗi KeyError ESP32 nêu trên thuộc ma trận theo hợp đồng cũ. Bài sai
được kiểm trên board khai báo trong metadata (hiện F446), ở cả hai engine.

## Lượt toàn bộ sạch

Đã chờ lần lượt các lượt kiểm bên ngoài `check_boards`, `check_devices`,
`check_project`, `check_labs`, `check_emu` và lượt kiểm lại board kết thúc.
Sau đó gate xác nhận 60 giây không có test khác. Bắt đầu lúc
**22:45:04 ngày 2026-11-22, Asia/Bangkok**:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUNBUFFERED = '1'
$env:VHAL_CC = 'C:\msys64\ucrt64\bin\gcc.exe'
$env:PYTEST_ADDOPTS = ''
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -v --tb=short -rs -p no:cacheprovider
```

Không xdist, không lọc ca, không `--lf`, không retry. Fixture hiện có tạo
basetemp mới. Log đầy đủ: `F5_FULL_TEST_LOG.txt`. Process launcher/worker
28340/24252; monitor đọc process và parent khoảng mỗi 10 giây, lưu snapshot
khi thay đổi trong `F5_TEST_PROCESS_LOG.txt`.

Kết thúc lúc **23:39:20 ngày 2026-11-22**, exit code **0**:

```text
537 passed, 1 skipped, 1 warning in 3254.58s (0:54:14)
```

Đối chiếu log: **0** trạng thái FAILED/ERROR; **13/13** ca F5 và **12/12**
ca đối chiếu QEMU/native đạt. F1–F4 đều đạt. Không đổi code trong lượt toàn
bộ. Monitor không ghi nhận test độc lập khác; các `check_labs.py --grade`
và script TEMP trong snapshot là subprocess của suite. Launcher/worker
pytest đã thoát; monitor kết thúc lúc 23:39:24.

Skip duy nhất: `test_emulator_live.py::test_grade_qemu_rejected`, vì
“QEMU đã có đồng hồ ảo; kiểm đường chấm ở test_qemu_grading_live”. Không
skip ca F5 nào. Warning duy nhất là Starlette/httpx deprecation hiện có.

## Chập chờn và kiểm lại

Trong lượt toàn bộ sạch không có ca lỗi hoặc chập chờn; số lượt chạy lại
riêng sau lượt toàn bộ: **0**. Chỉ chạy **một** lượt toàn bộ F5 và lượt đó
xanh; không dùng `--lf` hoặc ghép kết quả nhiều lượt.

Trước lượt toàn bộ, ca lab08 Renode F446 tái hiện 5/10 hai lần (lượt nhóm
F5 và một lượt kiểm lại riêng). Runtime sửa GPIO, sau đó kiểm lại riêng
một lần đạt, rồi đạt tiếp trong lượt toàn bộ. Đây là lỗi runtime được sửa,
không phải nới assertion hoặc timeout để cho qua.

Một invocation trace độc lập gặp “Renode không mở cổng monitor”, không
gửi ready trong 60s, nên cả 5 bài con 0/10; lúc đó có check_devices của
runtime chạy đồng thời. Nguyên nhân gốc của lỗi khởi động chưa xác định;
không quy kết cho AV hoặc bridge. Các lượt Renode sau đó và lượt toàn bộ
đã đạt. Giữ nguyên `F5_RENODE_GPIO_TRACE.json` để phân biệt lỗi khởi động
này với lỗi GPIO 5/10 đã sửa.
