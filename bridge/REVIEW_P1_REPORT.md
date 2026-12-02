# Báo cáo P1 — bridge

Ngày: 29/11/2026. Căn cứ: `.agent_tmp/prompt_p1_codex.md`, `coordination/BRIEF_P1_CODEX.md`, PROJECT_SPEC mục 31 (đặc biệt 31.2–31.4 và 31.6).

## Đã làm

- Nhận tin `joystick` qua allowlist `validate_input`, dùng `slot_limit("joysticks")` của runtime. `id`, `x`, `y`, `sw` phải là số nguyên thật, không nhận bool; kiểm miền giá trị và yêu cầu ít nhất một trường. Một trường sai loại bỏ cả tin trước khi đổi cache hoặc gửi firmware.
- Payload firmware chỉ có `type`, `id` và các trường `x`/`y`/`sw` thực sự được gửi. Dùng tuyến node sẵn có: thiếu node là `main`, node không tồn tại bị bỏ qua.
- Mỗi runner giữ cache thưa theo slot cho riêng các trục đã đặt. Tin riêng X/Y được gộp, giữ đúng giá trị 0. SW không vào cache, không phát lại. Sau `ready` lần đầu mỗi Run, replay theo id tăng dần, trước `sync`; `ready` lặp không replay lại.
- `input_state.joysticks` dùng khóa id dạng chuỗi, chỉ chứa slot có trục đã đặt. Với slot đó, snapshot trả đủ X/Y, trục chưa đặt hiển thị 2048. SW-only không tạo slot cache. Snapshot không chia sẻ đối tượng mutable với cache.
- Mỗi tin joystick hợp lệ, kể cả SW-only hoặc khi firmware dừng, broadcast `input_state` đúng node. Khi cấu hình Run làm đổi cache, dùng broadcast hiện có của server.
- So danh tính từng slot bằng bộ chân `(x, y, sw)`, coi SW vắng/None là không nối. Đổi chân hoặc bỏ slot chỉ xóa slot đó; đổi board xóa toàn bộ joystick. Không chuyển giá trị theo instance khi slot lùi chỉ số; metadata không thuộc bộ chân không gây xóa cache.
- Theo dõi riêng từng trục được đặt khi không có firmware để áp dụng ngoại lệ 16.6 sau đổi dây/board. Trục còn lại không được bảo vệ; SW không bảo vệ trục. Chỉ spawn thành công mới tiêu thụ tập trục chờ, giống cơ chế input cũ.
- Bước chấm nhận `{"joystick":{"id":0,"x":0,"y":4095,"sw":1}}`, dùng cùng validator, báo lỗi tiếng Việt cho cú pháp sai, gồm dạng phẳng `{"joystick":0,"x":1}`. Gửi một tin ngay tại thời điểm ảo hiện tại, không chờ/nhả tự động; có mô tả tiếng Việt và hỗ trợ `desc`.
- Giữ cách khởi động firmware riêng cho mỗi test của grader, không lấy cache Runner. Mặc định 2048/2048/0 do runtime khởi tạo; không thêm `initial.joystick`.
- Bốn linh kiện dùng `buttons` không cần nhánh xử lý mới. Không thay logic encoder/keypad hay input cũ.

## File thay đổi

| File | Nội dung |
| --- | --- |
| `bridge/runner.py` | Validator, cache trục, snapshot, replay, xóa theo danh tính và bảo vệ trục đặt lúc dừng. |
| `bridge/server.py` | Thêm joystick vào nhóm input được broadcast trạng thái sau tin hợp lệ. |
| `bridge/grade.py` | Action joystick, kiểm cú pháp, mô tả và gửi tin chấm. |
| `bridge/tests/test_phase_p1.py` | Test hợp đồng P1, firmware giả và ca native có điều kiện. |
| `bridge/tests/test_input_sync.py` | Chỉ thêm `joysticks: {}` vào helper snapshot kỳ vọng. |
| `bridge/tests/test_stopped_inputs_c1.py` | Chỉ thêm `joysticks: {}` vào snapshot kỳ vọng. |
| `bridge/REVIEW_P1_REPORT.md` | Báo cáo này. |

Hai chỉnh sửa test cũ là cập nhật schema snapshot, không bỏ hay làm yếu các assertion cũ. Không sửa `test_phase_f6.py`, `test_phase_g1.py`, `test_server.py`, runtime, UI, coordination hoặc PROJECT_SPEC.

## Test đã viết

`bridge/tests/test_phase_p1.py` bao gồm:

- Payload hợp lệ, biên 0/4095 và SW 0/1; giới hạn lấy từ runtime (fixture nâng lên 3 để phát hiện ghi số cứng).
- Tin thiếu trường/id, sai kiểu, bool, quá miền; kiểm nguyên tử với cả snapshot và danh sách gửi firmware.
- Gộp X/Y riêng lẻ; SW-only; bản sao snapshot.
- Firmware giả qua pipe thật: Run → Stop → Run, replay có thứ tự, 0 không mất, trục chưa đặt giữ 2048, SW về 0, chỉ replay ở ready đầu, payload live loại trường thừa.
- Đổi từng chân X/Y/SW, bỏ slot, SW optional/None, metadata không đổi danh tính, slot lùi chỉ số.
- Đổi dây/board chỉ bảo vệ đúng trục đặt lúc dừng; SW lúc dừng không giữ trục cũ; spawn thất bại không tiêu thụ trục chờ.
- WS hai node và hai client: cache lúc dừng, broadcast, live forwarding, reconnect snapshot, node mặc định, node lạ và tin sai bị bỏ qua. Kiểm live echo/state không phụ thuộc thứ tự hai loại sự kiện.
- API Run broadcast sau xóa cache do đổi một slot hoặc đổi board; chỉ slot còn hợp lệ được replay. Ca này thay riêng wiring đã resolve để chạy được khi runtime chưa có P1.
- Bước chấm sai cú pháp/giá trị; gửi đúng một tin mà không đổi thời điểm ảo; mô tả/desc; từ chối `initial.joystick`.
- Firmware giả của grader: mỗi lần test bắt đầu 2048/2048/0, gộp trục và giữ SW trong cùng test.
- Dự án theo cấu trúc cũ không có `joysticks` vẫn Run và nhận ADC; dữ liệu nguồn không đổi.
- Native `nucleo_f446re/13_p1_inputs_mix`, `skipif(slot_limit("joysticks") == 0)`. Đã đọc ví dụ hiện có: firmware in góc `PAN = X*180/4095`, `TILT = Y*180/4095`. Test đợi `PAN 90 TILT 90`, gửi `x=4095`, đợi `PAN 180 TILT 90`; ghép các mảnh UART trước khi kiểm để hỗ trợ HAL gửi từng ký tự.

## Trạng thái kiểm chứng

**Chưa chạy pytest, native hoặc kiểm tra cú pháp bằng Python.** Prompt/brief thông báo sandbox không chạy được Python của `bridge/.venv` và giao Claude chạy test. Đã rà soát mã và test bằng đọc source; không có kết quả pass/fail thực thi để báo cáo. Không tạo file tạm ngoài workspace.

Claude cần chạy nhóm P1 trước, sau đó toàn bộ hồi quy. Ví dụ PowerShell từ thư mục workspace, dùng thư mục mới cho mỗi lượt pytest vì pytest có thể dọn `--basetemp`:

```powershell
$p1Temp = Join-Path (Get-Location).Path '.agent_tmp'
$env:TEMP = $p1Temp
$env:TMP = $p1Temp
$env:TMPDIR = $p1Temp
$env:BRIDGE_PYTEST_CACHE = Join-Path $p1Temp 'p1_pytest_cache'
& .\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_p1.py -q --basetemp=.agent_tmp/p1_target_tmp
& .\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q --basetemp=.agent_tmp/p1_regression_tmp
```

Ưu tiên xem kết quả `test_server`, `test_input_sync`, `test_phase_g1`, `test_phase_f6` và `test_stopped_inputs_c1`. Encoder vẫn không có cache; keypad vẫn chỉ replay phím đang giữ.

## Điểm còn cần xác nhận

- Cần kết quả test thật từ Claude, nhất là native và toàn bộ F1–H2; báo cáo này không xác nhận đã đóng P1.
- Ca native phụ thuộc runtime cung cấp đủ ví dụ và toolchain. Nếu runtime công bố joysticks nhưng ví dụ thiếu hoặc không build được, test sẽ fail để lộ thiếu sót; chỉ skip khi runtime chưa có họ slot này.
- Snapshot luôn trả đủ hai trục cho slot đã đặt, dùng 2048 cho trục chưa đặt; cache/replay nội bộ vẫn thưa để không bảo vệ nhầm trục khi đổi dây. Đây là cách áp dụng đồng thời dạng snapshot `{x,y}` và ngoại lệ từng trục trong 31.6.
- Mặc định SW/trục của grader và lúc Run dựa vào runtime mới khởi tạo; bridge chủ động không gửi/cache SW trong replay. Test firmware giả và ca native đã được viết nhưng chưa thực thi.
