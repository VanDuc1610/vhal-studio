# Bridge G2 — kiểm chứng firmware thật (27/11/2026)

Phạm vi: coordination/BRIEF_G2_CODEX.md và toàn bộ PROJECT_SPEC 24.1–24.6; phần triển khai 24.4. Chỉ sửa bridge/.

## Mã bridge và đối chiếu

- links.py: giữ cấu hình UART theo node/port; tìm dây TX → RX và so baud/frame trước khi giao link_rx, cùng logic t_g2_native() của c-runtime/tests/check_project.py. Hai chiều độc lập; giữ thứ tự, gói tối đa 256 byte, bytes/dropped; UART không replay. GPIO out/od → in/od, conflict khi hai out, dedup, cache mức cuối và replay trước sync. UART init mới thay cấu hình trước đó. link_status đổi mới broadcast, tối đa 5 lần/giây; cảnh báo no_gnd lấy từ runtime.
- server.py: gộp nguyên system(files).nodes[i].env vào plan.env khi Run/Grade; không tự tính env chân. Đồng bộ lifecycle/router và WS theo node; 409 đúng câu khi xin emulator trên node có signal; GET /api/boards giữ nguyên uarts.
- runner.py: send_link nội bộ có kiểm dữ liệu/trạng thái; GPIO replay trước sync. Browser không được tiêm link_rx/pin qua validate_input.
- clients.py: link_status là control event.
- tests/test_phase_g2.py: thay toàn bộ harness firmware Python, topology/env giả và compiler/backend giả bằng chương trình F446/ESP32 biên dịch thật. Không còn skipif, không mock firmware/runtime. Dùng TestClient/WS, reader có deadline, /api/stop và lifecycle cleanup. Mã router/server/runner trên đã có từ lượt trước, được rà lại với runtime G2 đã hoàn tất; lượt này tập trung thay và mở rộng kiểm chứng thật.

## Test thật

Nguồn cơ sở: c-runtime/examples_multi/02_uart_link (F446 USART1 PA9/PA10 ↔ ESP32 Serial2 GPIO16/17; PB0 → GPIO27; GND). Các biến thể trong test chỉ đổi code project gửi API, không sửa c-runtime/:

1. UART T=25.0 → T=31.5, ACK chiều về, LED, servo 1500 us, attachInterrupt báo đúng một cạnh, sự kiện WS có node, env khớp project.node_env.
2. ESP32 9600 8N1 hoặc 115200 7E1: không giao byte, dropped tăng và câu baud_mismatch đúng; Run lại 115200 8N1 thì nhận lại ACK.
3. GPIO27 output gây conflict đúng câu và không nhận mức; Run lại input thì phục hồi ngắt.
4. Receiver chưa chạy/dừng: UART dropped tăng; GPIO cache; Run lại firmware đọc INITIAL 1 ngay startup và UART hoạt động trở lại.
5. Xóa GND: cảnh báo nguyên văn nhưng vẫn truyền; xóa toàn bộ topology: links=[]; input link_rx/pin của browser bị từ chối.
6. Run/Grade emulator trên node có dây trả 409; bỏ dây thì main chạy emulator thật được.
7. F446 gửi 8192 byte binary qua HAL UART, ESP32 kiểm đủ byte và thứ tự bằng Serial2, trả ACK; mọi link_tx ≤256 byte; kiểm nhịp link_status trên WS.
8. /api/boards trả nguyên uarts của manifest thật.

Runtime bản đầu chỉ phát pin dir in/out, nên test thật không giả sự kiện od/af. Bridge vẫn hỗ trợ các mode đó theo 24.4. Để receiver có trước khi kiểm binary, test chạy node RX trước node TX; API Run vẫn biên dịch từng node, không thêm API Run-all/build-all.

## Lệnh và kết quả

Các lượt chạy tuần tự bằng bridge/.venv/Scripts/python.exe -m pytest, PYTHONIOENCODING=utf-8, PYTHONUNBUFFERED=1, PYTHONDONTWRITEBYTECODE=1; dùng -p no:cacheprovider.

| Lượt | Lệnh sau -m pytest | Kết quả | Log |
|---|---|---|---|
| Test thật lần đầu | bridge/tests/test_phase_g2.py -vv -s --tb=short -ra | 7 passed, 2 failed, 2685.18s | G2_REAL_TARGET_LOG.txt |
| Test thật sau chỉnh | bridge/tests/test_phase_g2.py -vv -s --tb=short -ra | **9 passed**, 86.93s, exit 0; không skip | G2_REAL_RECHECK_LOG.txt |
| Hồi quy toàn bộ phiên bản này | bridge/tests -vv -s --tb=short -ra | **672 passed, 1 failed, 1 skipped**, 4234.23s (1:10:34), exit 1 | G2_REAL_FULL_LOG.txt |

Hai lỗi đầu được giữ nguyên log: SERIAL_7E2 chưa được runtime khai báo (sửa test sang SERIAL_7E1, vẫn kiểm lệch frame); và một build main timeout trước khi chạy ca replay. Lượt kiểm lại đã qua cả hai ca, không đổi timeout hoặc bỏ assertion. Một warning StarletteDeprecationWarning từ FastAPI TestClient/httpx.

## Phối hợp và bằng chứng

Trước mỗi lượt đều kiểm Win32_Process: uvicorn, pytest, Renode, QEMU, firmware.exe, Chrome remote-debugging, các script coordination/runtime tests và emulator wrappers. Preflight các lượt trên đều processes=[]. Test G2 không mở uvicorn subprocess riêng; emulator/firmware thật đóng theo runner/job. Lượt full được theo dõi cây PID riêng mỗi khoảng 30 giây để phát hiện test khác (G2_REAL_FULL_PROCESS_HISTORY.jsonl), không dừng tiến trình của agent khác. G2_REAL_SOURCE_HASHES.json ghi hash mã trước full; kết quả nằm trong G2_REAL_FULL_RESULT.json; postflight G2_REAL_POSTFLIGHT.json có processes=[]. Hash của cả 5 file nguồn không đổi sau full. Có 139 mẫu cây PID trong lượt full, foreign=[] ở mọi mẫu.

Báo cáo/log các lượt trước khi chuyển hoàn toàn sang firmware thật được giữ riêng trong REVIEW_G2_PRE_REAL_REPORT.md và G2_* cũ; không dùng thay cho lượt full hiện tại. Không thực hiện nghiệm thu UI 24.6 của agent UI. Hồi quy toàn bộ cuối chưa xanh vì lỗi build Windows mô tả dưới đây.

## Kết luận cuối

Bắt đầu full lúc 11:08:00, kết thúc 12:18:37 ngày 27/11/2026 (UTC+7). Chạy đầy đủ 674 test trong một lượt tuần tự, không fail-fast hoặc chạy lại full: 672 passed, 1 failed, 1 skipped, 1 warning. **Cả 9 test G2 firmware thật đều PASSED trong lượt đầy đủ, không skip.** G1 và các nhóm F1–F7 cũng đã qua.

Lỗi duy nhất: test_qemu_grading_live.py::test_qemu_lab_solution_matches_native[lab05_thermo_alarm/esp32_arduino]. Native đạt 10/10; build emulator trả ok=false, score=0, tests=[] vì 'Biên dịch firmware thật thất bại ... [WinError 5] Access is denied'. Assertion thất bại do build không thành công, chưa có test chấm điểm nào được chạy; không phải kết quả sai hành vi UART/GPIO. Cảnh báo I2C legacy phía trước là pragma warning; lỗi kết thúc là WinError 5. Log và traceback giữ nguyên ở G2_REAL_FULL_LOG.txt. Các ca QEMU lab05 ESP-IDF và lab06 sau đó vẫn qua. Chưa xác định nguyên nhân sâu hơn của lỗi quyền/truy cập Windows; không sửa toolchain/runtime ngoài bridge/, không bỏ test hoặc thay kết quả để che lỗi.

Skip duy nhất là test_emulator_live.py:261: QEMU đã có đồng hồ ảo nên không còn dùng ca từ chối chấm cũ; đường chấm QEMU được kiểm trong test_qemu_grading_live. Warning pytest duy nhất là StarletteDeprecationWarning từ FastAPI TestClient/httpx. Không có test hay emulator mồ côi tại postflight và không phát hiện test của agent khác xen vào 139 lần lấy mẫu. Kết quả đầy đủ được báo đúng là còn một lỗi, không thay bằng kết quả 9/9 của bộ G2.
