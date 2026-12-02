# Báo cáo triển khai M3 — bridge

Ngày 02/12/2026. Căn cứ: `.agent_tmp/prompt_m3_codex.md`, `coordination/BRIEF_M3_CODEX.md`, hợp đồng đã chốt tại `PROJECT_SPEC.md` mục 38 và ma trận trong `bridge/REVIEW_M3_CONTRACT.md` mục 8. Chỉ sửa/thêm file trong `bridge/`.

## Thay đổi

- `avr.py`: chủ sở hữu tác vụ kiểm theo node, `build_id` riêng, snapshot sâu nguồn/profile (gồm FQBN), kết quả lồng đúng schema; loại kết quả cũ bằng identity và cờ hủy. Dùng chung semaphore hai compiler cho Run và grade/CLI. Thời gian xếp hàng được tính vào ngân sách timeout 30 giây; runtime nhận thời gian còn lại cùng `threading.Event` để dừng gcc thật. Shutdown chờ worker kết thúc, không hủy riêng coroutine rồi bỏ thread chạy nền. Không đọc stdout/stderr của AVR compiler ở bridge.
- `server.py`: native và kiểm AVR dùng `plan.files` từ cùng snapshot, chạy độc lập; native không đợi kết quả kiểm. HTTP trả `build_id`, `avr_check`, `avr_check_state`; lỗi native giữ diagnostics cùng identity kiểm. WS gửi kết quả mới, replay kết quả hoàn tất khi reconnect. Chặn firmware giả `avr_check`/`uart_activity`. Run mới, thay nguồn/cấu hình/board, xóa node và thay dự án làm mất hiệu lực kiểm cũ; Stop giữ kết quả đã xong, hủy kiểm đang chạy. Có revision guard để request Run cũ chuẩn bị chậm không thay Run mới; Stop cũng thu hồi revision đang chuẩn bị.
- `clients.py`: `avr_check` thuộc nhóm sự kiện điều khiển, không bị loại âm thầm bởi flood UART/GPIO.
- `emulator.py`: ưu tiên nguyên văn `reason` của runtime; board có `family:avr` bị từ chối emulator trước build/spawn, không có allowlist ba id trong production.
- `projects.py`: truyền `board_hint`, dùng board hiệu lực do runtime phân tích để lập plan, giữ các trường phân tích và metadata plan mới. Có đường tương thích với runtime cũ chưa nhận `board_hint`; bỏ các trường nội bộ nguồn/generated/env khỏi HTTP như trước.
- `grade.py`: kiểm đúng một lần cho snapshot đã chuẩn bị, dùng cờ hủy của GradeControl, gắn `avr_check` và `engine` vào báo cáo, giữ điểm và scenario native. Lỗi native vẫn thất bại và có diagnostics.
- `compiler.py`: `CompilationError.diagnostics`; ánh xạ lỗi thanh ghi AVR không được hỗ trợ về file/dòng/cột/symbol từ chẩn đoán native. Chỉ áp dụng cho profile AVR. Giữ nguyên log. Kiểm cache: compiler chép toàn bộ thư mục include/source của profile, `runtime_key()` đã hash mọi file được chép và toàn profile; không thêm allowlist shim hay khóa cache riêng theo tên board.
- `uart_activity`: UART0 có dữ liệu TX hợp lệ, RX từ Serial Monitor được gửi thành công, hoặc RX G2 được gửi thành công đều kích hoạt; raw log, metadata, UART1–3 không kích hoạt. Giới hạn tổng tối đa 20 event/giây/node; đường router UART và nội dung Serial Monitor giữ nguyên.

## Test đã bổ sung

`bridge/tests/test_phase_m3.py` tách backend giả và ca runtime/công cụ thật:

- Bốn status, giữ trường tùy chọn mới, snapshot nguồn, envelope/build identity, replay và Stop giữ kết quả.
- Hủy A khi Run B/đổi board, bỏ kết quả cũ, hủy cả việc đang xếp hàng, giới hạn hai compiler và drain khi shutdown.
- Check không giữ native Run; native lỗi vẫn có identity và diagnostics; non-AVR không kiểm; emulator Run/grade bị từ chối trước prepare/build.
- WS chống giả kết quả và bảo vệ kiểm khỏi flood; UART0 TX/RX, Serial Monitor và đường gửi G2; không kích hoạt bởi raw log/UART1.
- Grade kiểm một lần cho nhiều scenario, cả bốn trạng thái không đổi điểm; cache phân biệt profile và sửa shim; ánh xạ diagnostics native.
- Ca tích hợp: ba manifest/four examples/engine reason, lab01–03 × ba board, RAM buffer volatile 3000 byte có sử dụng, cảnh báo int16 đúng vị trí, thanh ghi native unsupported, import vhal/FQBN/PlatformIO và hint, clock cố định, Nano A6/A7, wiring mặc định, ADC 0/2048/4095 → 0/512/1023, router Mega Serial1 ↔ Uno UART0.
- Ca gọi avr-gcc thật chỉ skip khi runtime trả `status:unavailable`, kèm reason. Thiếu board/API M3 không bị che thành skip. Đo bộ nhớ sau link lỗi chấp nhận `ram:null` đúng hợp đồng, nhưng yêu cầu diagnostics lỗi; không chấp nhận số 0 giả.

## Kết quả kiểm chứng tại sandbox

1. **Đạt:** parse AST cả tám file Python thay đổi bằng Python hệ thống; đã kiểm lại sau các lần sửa.
2. **Đạt, backend giả, không cần pytest:** chạy trực tiếp kiểm identity và kết quả cũ, Stop giữ snapshot, giới hạn hai worker, tín hiệu hủy và shutdown drain. Không còn worker của phép kiểm này khi kết thúc.
3. **Đạt, dữ liệu giả:** kiểm trực tiếp ánh xạ `TCCR1A` về `firmware.ino:5:3` và `avr_reg_unsupported`.
4. **Chưa chạy được pytest:** lệnh `python -m pytest bridge/tests/test_phase_m3.py -q -k 'not real' -p no:cacheprovider` kết thúc với `C:\msys64\ucrt64\bin\python.exe: No module named pytest`. Không cài thêm package hay công cụ; không chạy executable venv.
5. Hai lần thử kiểm phụ bằng script stdlib (grade/analyze/queue và trích các test độc lập) không trả output trong sandbox và đã được ngắt qua từng session; **không tính là đạt**. Các script dùng backend/compiler giả, không yêu cầu khởi chạy firmware hay avr-gcc thật.

## Bàn giao xác minh

Chưa tuyên bố pytest xanh, nghiệm thu M3 hay hồi quy hoàn tất. Ở lần đọc runtime trong lượt này, `project.analyze` vẫn chưa có `board_hint`, chưa thấy `project.avr_check`; brief cho biết Claude đang triển khai các phần đó.

Claude cần chạy `python -m pytest bridge/tests/test_phase_m3.py` rồi `python -m pytest bridge/tests` bằng môi trường dev đã có runtime M3. Cần xác nhận thêm trên công cụ thật: thời gian cache ấm, hủy gcc/process tree và temp, memory/linker, nhiều tab/header, tràn flash/ngưỡng RAM, ma trận H1, baud/frame/GND của Mega–Uno và bài nghiệm thu UI cuối. Các ca kiểm runtime chuyên sâu vẫn do bộ `check_project`/`check_boards`/`check_labs` và hồi quy G2/H1/H2 hiện có xác minh cùng bộ bridge mới.

Điểm phụ thuộc bắt buộc: runtime phải thực thi `cancel` để dừng tiến trình gcc và dọn temp trước khi trả về; bridge cố ý chờ worker chứ không thể giết đúng tiến trình compiler do runtime sở hữu bằng cách hủy coroutine.

## Vòng 1

Ngày 02/12/2026. Thực hiện theo `coordination/M3_FAILS_CODEX_R1.md`; chỉ sửa trong `bridge/`, không chạy venv.

- `grade.py`: dùng `project_runtime().lab_wiring(metadata, board)` để lấy wiring đã gộp nông theo board. Lab 03 trên Uno/Nano nhận LED0 = D10; Mega giữ wiring mặc định. `list_labs` bổ sung `wiring_by_board`, giữ nguyên trường `wiring` (có thể là `None`).
- `server.py`: bước chuẩn bị của `/api/grade` cũng dùng `runtime().lab_wiring(...)`; plan được chuẩn bị trước phải nhận cùng wiring với đường chấm trực tiếp.
- `tests/test_phase_m3.py`: nhận WS đến khi gặp `avr_check`, bỏ qua các sự kiện không liên quan như `net_status`, giới hạn tổng thời gian chờ ba giây cho cả kết quả mới và replay. Vẫn kiểm identity và nội dung để phát hiện firmware giả; không thay thứ tự sự kiện server. Bổ sung ca `/api/labs` giữ wiring gốc và overrides theo board, kể cả lab không có wiring gốc.

Kiểm chứng:

- Đạt: parse AST cả ba file Python sửa bằng Python hệ thống.
- Đạt: gọi helper runtime với metadata Lab 03 thật; Uno/Nano có LED0 = D10, Mega trả `None` để dùng mặc định. Dữ liệu giả xác nhận gộp nông giữ servo D9 và không sửa wiring gốc.
- Đạt: chạy riêng hàm `list_labs` trích bằng AST với metadata Lab 03 thật, xác nhận `wiring: None` và `wiring_by_board` nguyên vẹn. Đây là kiểm tra hàm dữ liệu, chưa phải kiểm thử HTTP.
- Chưa chạy được pytest: `python -B -m pytest bridge/tests/test_phase_m3.py -q -p no:cacheprovider` báo Python hệ thống thiếu module `pytest`. Không chạy venv theo yêu cầu; không tuyên bố bộ test đã xanh. Claude cần chạy lại toàn bộ `bridge/tests/test_phase_m3.py` trong môi trường dev, gồm hai ca Lab 03 Uno/Nano, WS reconnect/chống giả và ca API mới.
