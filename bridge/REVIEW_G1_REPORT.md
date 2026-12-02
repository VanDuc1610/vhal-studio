# Báo cáo G1 — sửa sau review C-G1-1, C-G1-2, C-G1-3

Phạm vi: mục “Việc sửa sau review (Claude, 2026-11-26)” trong `coordination/BRIEF_G1_CODEX.md`, PROJECT_SPEC 23.5 và 23.7. Chỉ sửa nguồn/test/báo cáo trong `bridge/`; không sửa runtime, UI hay coordination. Không dùng agent phụ.

**Kết quả:** C-G1-1 và C-G1-2 đã sửa và passed trong lượt toàn bộ. C-G1-3 đã chạy một lượt toàn bộ **hoàn chỉnh sau khi chờ và kiểm tra môi trường cô lập**: **663 passed, 1 failed, 1 skipped, 1 warning**, exit **1**, **3177.82 s (52 phút 57.82 giây)**. Bắt đầu **22:09:43 26/11/2026**, kết thúc **23:02:43 26/11/2026**, UTC+7. **Chưa phải toàn bộ xanh.** Không chạy lại riêng ca trượt hoặc chạy thêm một lượt toàn bộ sau kết quả này.

Có một lượt khởi chạy trước đó bị hủy khi phát hiện agent khác restart server; lượt đó không hoàn tất và không được dùng làm kết quả hồi quy. Chi tiết giữ rõ ở phần lịch sử bên dưới.

## C-G1-1 — expected của 5 test cũ

Thêm `node: main` vào expected của sự kiện qua WebSocket, kể cả frame cache/reconnect. Giữ nguyên payload firmware trong các script giả lập để kiểm chứng bridge thật sự thêm node. Không bỏ trường node khỏi sự kiện, không nới phép so sánh các trường còn lại.

Cả năm ca đều **passed trong lượt toàn bộ hoàn chỉnh**:

| File | Ca được sửa |
| --- | --- |
| `bridge/tests/test_input_sync.py` | `test_tabs_reconnect_and_invalid_input_keep_shared_cache` |
| `bridge/tests/test_phase_f5.py` | `test_lcd_four_rows_survive_websocket_reload` — live và replay LCD |
| `bridge/tests/test_phase_f6.py` | `test_outputs_survive_reload_and_clear_on_run` — live và cache motor/stepper/sr595 |
| `bridge/tests/test_projects_e1.py` | `test_ws_replay_and_forward_new_peripherals` — LCD/servo/RGB |
| `bridge/tests/test_server.py` | `test_api_websocket_headless_mock_shutdown` — cả hai client nhận echo |

## C-G1-2 — danh sách và ví dụ nhiều board

- `bridge/boards.py`: dùng chung `_example_files` cho thư mục ví dụ; áp `project.ignore_reason` của runtime. Đọc thêm từng thư mục `c-runtime/examples_multi/*/`, trả `name` có dấu `/`, `board: null`, `multi: true`, `files` giữ nguyên đường dẫn thư mục node. Các mục một board giữ envelope và thứ tự cũ.
- `bridge/tests/test_boards.py`, `bridge/tests/test_phase_c.py`: danh sách tham số của những test vốn biên dịch/chạy một board lọc rõ `multi`. Ví dụ nhiều board được kiểm riêng bằng test G1, tránh đưa `board: null` vào compiler một board hoặc phép tạo test ID bằng chuỗi.
- `bridge/tests/test_phase_g1.py`: fixture dùng trực tiếp `c-runtime/examples_multi/01_two_boards`, không còn fallback sai đường dẫn `examples/multi` hay ghép ví dụ khác.
- Hai ca API mới kiểm mục thật `01_two_boards/` và bộ lọc: giữ `system.json`, `scene.json`, `vhal.json`, `esp32_1/esp32_1.ino`; bỏ `Drivers/`, `build/`, file ảnh.
- Test native dùng F446 + ESP32 Arduino của ví dụ thật, chạy đồng thời; mọi frame nhận có node hợp lệ. Gửi DHT 31.5°C tới main → LCD `TEMP: 31.5 C`; gửi nút tới esp32_1 → servo từ 0° sang 90°. DHT không sang esp32_1, nút không đổi cache main. Stop ESP32 rồi nhận trạng thái stopped làm mốc, main tiếp tục ra UART. Run lại ESP32 replay nút đang giữ, servo lại về 90°, tiến trình main không bị thay. Tắt app dừng tất cả tiến trình đã ghi nhận.
- Servo kiểm 500/1500 µs với sai số 20 µs, cùng tiêu chí `t_g1_native` của runtime; test không phụ thuộc cách chia chunk UART.

**Toàn bộ 36 ca G1 passed**, gồm hai test API mới và native với ví dụ thật. **12 ca chấm QEMU live cũng passed** trong cùng lượt toàn bộ.

## C-G1-3 — môi trường, lệnh và kết quả thật

### Trước và trong lượt hoàn chỉnh

1. Kiểm tra bằng `Get-CimInstance Win32_Process`, không chỉ tên launcher. Khi thấy uvicorn cổng 8798, sau đó 8019, Renode/QEMU/firmware và các script nghiệm thu, đã chờ và giữ nguyên tiến trình của agent khác. Người dùng cũng xác nhận agent kia vẫn chạy.
2. Bộ chờ mở rộng nhận diện cả script `coordination/`, `c-runtime/tests/`, `renode_pool`, `renode_runner`, `qemu_runner`, `ui_check`; mốc trống được đặt lại mỗi khi phát hiện hoạt động. Khoảng trống ổn định cuối: **22:05:33–22:07:35**, hơn 120 giây không thấy tiến trình liên quan.
3. Kiểm tra ngay trước pytest lúc **22:09:43** tiếp tục ghi nhận **0** tiến trình liên quan; bằng chứng `G1_REVIEW_CLEAN_PREFLIGHT.json`. Chỉ sau đó mới khởi chạy lượt hoàn chỉnh.
4. Bộ theo dõi kiểm tra định kỳ 30 giây, xác định cây tiến trình theo launcher của chính lượt pytest và loại trừ cây đó. **102 lần quan sát từ 22:11:00 đến 23:02:24 đều có 0 tiến trình liên quan ngoài cây của mình**; bằng chứng `G1_REVIEW_CONCURRENCY_HISTORY.jsonl`, các record `phase: clean_run`. Bộ theo dõi tự kết thúc khi launcher pytest kết thúc.

Không chạy xdist, không chạy các nhóm test song song ở các lệnh khác. Những test có worker nội bộ vẫn giữ nguyên thiết kế hiện có.

```powershell
$env:PYTHONIOENCODING='utf-8'
$env:PYTHONUNBUFFERED='1'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTEST_ADDOPTS=''
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -vv --tb=short -rs -p no:cacheprovider *> bridge/G1_REVIEW_FULL_TEST_LOG.txt
```

Trước lệnh đã kiểm cú pháp cuối cả 9 file Python bằng `ast.parse`, thành công; đó không phải lượt chạy pytest riêng.

### Kết quả hoàn chỉnh

- Thu thập **665 ca**; **663 passed, 1 failed, 1 skipped**, exit **1**.
- **36/36 ca G1 passed**; **5/5 ca C-G1-1 passed**.
- Skip: test từ chối chấm QEMU cũ, do runtime đã có virtual clock; đường chấm QEMU mới được kiểm bằng 12 ca live và đều passed.
- Warning duy nhất: Starlette/httpx deprecation hiện có.
- Lỗi còn lại: `bridge/tests/test_emulator_live.py::test_ten_consecutive_run_stop_no_orphan`.

Ca lỗi chạy thành công **7/10 vòng đầu**, xen kẽ F446/Renode và ESP32-IDF/QEMU; từng vòng đã Stop và ghi `qemu orphans=0`. Ở vòng **8**, build **ESP32-IDF** trả `ok: false`. Assertion trượt tại `run_code`, dòng kiểm `result['ok']`, trước khi firmware vòng đó chạy. Stderr ghi panic `main.rs:220:10`:

```text
Failed to start child process: Os { code: 5, kind: PermissionDenied, message: "Access is denied." }
```

Log cũng có note deprecation của legacy I2C driver; lỗi làm build thất bại là thông báo khởi chạy tiến trình con nêu trên. Từ log hiện có chưa xác định được chính xác thành phần/tiến trình con nào bị Windows từ chối. Không quy nguyên nhân cho antivirus hay lượt của agent khác. Không đổi runtime/toolchain, không tăng timeout, không nới assertion và không chạy lại để thay kết quả toàn bộ.

### Sau lượt test

Kiểm tra lúc **23:03:48** không thấy pytest, Renode, QEMU, firmware.exe hay script nghiệm thu thuộc nhóm kiểm tra. Có hai tiến trình Python của một server uvicorn mới tại cổng **8794**, tạo lúc **23:03:47**, sau thời điểm pytest kết thúc **23:02:43**. Chúng được giữ nguyên; không coi server mới đó là orphan của lượt test. Bằng chứng có cả CreationDate: `G1_REVIEW_POSTFLIGHT.json`.

Các assertion G1 kiểm cleanup theo handle/Job của runner, không dùng số tiến trình toàn máy để kết luận orphan. Các test tự mở uvicorn bằng thread giữ shutdown/join; test hard-kill có ProcessTree/Job cleanup. Không thêm test Popen mở uvicorn mới trong lượt sửa này.

## Lịch sử lượt bị hủy và lượt cũ

Lần kiểm lúc **21:43:04** từng trống nên đã bắt đầu pytest. Kiểm tra lại lúc **21:46:37** phát hiện agent khác vừa restart uvicorn cổng 8019 và pool Renode. Đã xác minh command line của **launcher riêng PID 42692**, rồi dừng **toàn bộ cây của mình** bằng `taskkill /PID 42692 /T /F`, theo lưu ý launcher Python trên Windows. Không dừng server/pool của agent kia. Lượt chưa hoàn tất giữ riêng trong `G1_REVIEW_ABORTED_OVERLAP_LOG.txt` và `G1_REVIEW_ABORTED_OVERLAP.json`; không có kết luận pass/fail toàn bộ cho lượt bị hủy.

Sau đó đã tiếp tục chờ cả script nghiệm thu; các khoảng trống ngắn 30 giây không được dùng để khởi chạy lại. Chỉ sau khoảng trống ổn định hơn 120 giây và preflight cuối mới chạy lượt hoàn chỉnh duy nhất ở trên. Không có lượt pytest riêng hoặc lượt toàn bộ bổ sung sau kết quả **663 passed / 1 failed / 1 skipped**.

Theo review Claude, lượt cũ trước C-G1 này (09:20–11:15, 641 passed/12 failed/1 skipped, log `G1_FULL_TEST_LOG.txt`) chồng với nghiệm thu 09:30–10:07. Không dùng các lỗi timing/ReadTimeout cũ để kết luận. Lượt mới cho thấy watchdog đã passed và còn một lỗi build PermissionDenied cụ thể được ghi đầy đủ ở trên.

## File đổi và bằng chứng

Nguồn/test đổi trong lượt review: `bridge/boards.py`; năm file test C-G1-1 ở bảng trên; `bridge/tests/test_boards.py`, `bridge/tests/test_phase_c.py`, `bridge/tests/test_phase_g1.py`. Các sự kiện firmware vẫn giữ node bắt buộc theo 23.5.

Báo cáo/bằng chứng:

- `bridge/REVIEW_G1_REPORT.md`
- `bridge/G1_REVIEW_FULL_TEST_LOG.txt`, `bridge/G1_REVIEW_FULL_TEST_EXIT.json`
- `bridge/G1_REVIEW_CLEAN_PREFLIGHT.json`, `bridge/G1_REVIEW_STABLE_PREFLIGHT.json`
- `bridge/G1_REVIEW_PREFLIGHT_HISTORY.jsonl`, `bridge/G1_REVIEW_CONCURRENCY_HISTORY.jsonl`
- `bridge/G1_REVIEW_POSTFLIGHT.json`
- `bridge/G1_REVIEW_ABORTED_OVERLAP_LOG.txt`, `bridge/G1_REVIEW_ABORTED_OVERLAP.json`

**Điểm chưa đạt:** chưa có một lượt toàn bộ xanh do ca build ESP32-IDF ở vòng Run/Stop thứ 8. Không còn năm lỗi expected thiếu node; mục nhiều board và native ví dụ thật đã passed trong chính lượt toàn bộ hoàn chỉnh. Không thay đổi mã Python sau lượt hoàn chỉnh để rồi dùng kết quả trước sửa.
