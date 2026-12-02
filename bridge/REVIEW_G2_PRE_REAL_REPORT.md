# Báo cáo bridge G2 — 27/11/2026

Phạm vi: coordination/BRIEF_G2_CODEX.md, PROJECT_SPEC 24.1–24.6, triển khai 24.4. Chỉ sửa bridge/.

## Thay đổi

- links.py (mới): định tuyến theo links runtime phân loại. UART hai chiều độc lập, cấu hình mới nhất, baud/frame mismatch đúng câu; thứ tự byte, gói tối đa 256 byte, bytes/dropped, không replay UART. GPIO out/od → in/od, dedup, conflict, cache/replay trước sync; đặt lại mức khi receiver trở về input. UART init mới ghi đè mode GPIO cũ; pin event mới hơn có thể chuyển lại GPIO. link_status khi đổi tối đa 5 lần/giây; no_gnd dùng nguyên cảnh báo runtime; đóng task khi shutdown.
- server.py: tích hợp router với node lifecycle/WS/project, HTTP 409 đúng câu cho Run/Grade emulator có signal; node không dây giữ G1. Gộp nguyên system().nodes[].env vào plan.env cho Run/Grade. Không tự tính định dạng env hoặc chính sách chân/dây.
- runner.py: send_link chỉ dùng nội bộ, kiểm dữ liệu/trạng thái; replay GPIO trước sync. Browser không thể gửi link_rx/pin qua validate_input. Compiler đã truyền nguyên plan.env, không cần sửa.
- clients.py: link_status là control event, không bị bỏ lặng khi queue đầy.
- tests/test_phase_g2.py (mới): firmware Python giả qua subprocess/stdin/stdout thật đúng 24.3; UART duplex, binary và 8192 byte theo thứ tự, mismatch/phục hồi, đổi mode GPIO/UART, conflict/dedup/replay, drop receiver chưa chạy/dừng, thiếu GND, đổi topology, env Run/Grade, 409 theo node, uarts nguyên vẹn, throttle. Test native 02_uart_link có skipif 'runtime G2 chưa có'; khi runtime có phải nhận T=<số> ở ESP32 và ACK <số> ở F446.

## Phối hợp tiến trình

Trước pytest phát hiện bốn Renode mồ côi (23892, 10576, 34308, 42108). Xác minh tên, config tạm vhal-renode-*, không có GUI và PID cha không còn; chỉ dừng đúng bốn cây này bằng taskkill /T /F sau auto-review chấp thuận (G2_ORPHAN_PREFLIGHT.json). Không dừng test đang sống của agent khác.

Sau đó chờ các lượt UI/test uvicorn/Chrome/Renode của agent khác kết thúc, đủ 120 giây yên tĩnh. Preflight target và full đầu đều processes=[]. Full đầu có 108 lần lấy mẫu, không thấy test bên ngoài. Test G2 dùng TestClient và firmware pipe, không mở uvicorn subprocess riêng; lifecycle đóng runner/job.

## Kết quả đã chạy

Lệnh dùng bridge/.venv/Scripts/python.exe -m pytest; chạy tuần tự, PYTHONIOENCODING=utf-8, PYTHONUNBUFFERED=1, PYTHONDONTWRITEBYTECODE=1, -p no:cacheprovider.

| Lượt | Đối tượng/tham số | Kết quả thật | Log |
|---|---|---|---|
| Cú pháp | ast.parse 5 file Python | qua | trước test |
| G2 ban đầu | bridge/tests/test_phase_g2.py -vv -s --tb=short -o faulthandler_timeout=30 | 10 passed, 1 skipped, 8.00s | G2_TARGET_TEST_LOG.txt |
| Full trước runtime G2 | bridge/tests -vv -s --tb=short -ra | 674 passed, 2 skipped, 3300.78s, exit 0 | G2_INITIAL_FULL_TEST_LOG.txt |
| Runtime mới + G1 | bridge/tests/test_phase_g2.py bridge/tests/test_phase_g1.py -vv -s --tb=short -ra -o faulthandler_timeout=45 | 46 passed, 1 failed, 80.21s | G2_RUNTIME_TEST_LOG.txt |
| Chẩn đoán native | bridge/tests/test_phase_g2.py::test_runtime_uart_example_native -vv -s --tb=short | 1 failed, 21.12s | G2_NATIVE_DIAGNOSTIC_LOG.txt |
| G2 sau sửa | bridge/tests/test_phase_g2.py -vv -s --tb=short -ra | 12 passed, 13.31s, exit 0; gồm native thật, không skip | G2_RUNTIME_RECHECK_LOG.txt |
| Full cuối | bridge/tests -vv -s --tb=short -ra | **675 passed, 1 failed, 1 skipped**, 3683.66s (1:01:23), exit 1 | G2_FULL_TEST_LOG.txt |

Giữ nguyên bằng chứng native từng thất bại: main phát link_tx T=25.0 nhưng ESP32 chưa nhận. Trace cho thấy PA9/PA10 báo dir=in trước uart_cfg; router cũ giữ mode trước đó và chặn UART. Đã sửa để uart_cfg mới là lần khởi tạo mới nhất, thêm test tái khởi tạo sau GPIO. Sau sửa, native thật T=/ACK đạt. Không sửa runtime hoặc chuyển test thành skip để che lỗi.

Hai skip ở full đầu: test QEMU chưa có clock đã lỗi thời (clock đã có, đường chấm được kiểm ở test_qemu_grading_live) và native G2 (runtime chưa có lúc collection). Warning pytest duy nhất: StarletteDeprecationWarning từ FastAPI TestClient/httpx. Warning linker RWX trong build_log firmware không phải lỗi pytest.

## Điểm so với spec và giới hạn

Runtime hiện cung cấp node env trong system().nodes[].env và node_env(); plan của bộ file đã tách không chứa env dây. Bridge gộp nguyên dict vào plan.env, không diễn giải chuỗi VHAL_LINKS/VHAL_LINK_UARTS. Đây là điểm nối API thực tế cần cho 24.3.

Firmware giả thay dữ liệu topology/env để kiểm riêng bridge trong lúc runtime đang viết; định tuyến thật đã kiểm lại bằng ví dụ G2. Không nghiệm thu UI 24.6 thuộc agent khác. G2 đạt đủ test, nhưng hồi quy đầy đủ cuối chưa xanh vì lỗi khởi chạy toolchain dưới đây.

## Kết luận lượt cuối

Lượt đầy đủ trên mã cuối bắt đầu 08:51:36 và kết thúc 09:53:03 ngày 27/11/2026 (UTC+7), 677 tests: 675 passed, 1 failed, 1 skipped, 1 warning. **Cả 12 test G2 đều PASSED trong lượt đầy đủ, gồm native 02_uart_link; G1 cũng qua.** Không dùng kết quả full trước đó để thay kết quả cuối, không tuyên bố hồi quy xanh.

Lỗi duy nhất: test_libraries_e13.py::test_real_arduino_libraries_native_and_qemu, assert response['ok'] tại dòng 96 khi Run emulator, sau hai build native thành công (3.489s, 3.210s). Backend trả lỗi biên dịch Arduino/QEMU, Rust launcher panic main.rs:220:10: Failed to start child process, Os code 5, PermissionDenied, Access is denied. Cảnh báo legacy I2C EOL ở phía trước chỉ là pragma warning; lỗi kết thúc là không khởi chạy được child process. Dấu lỗi giống lỗi toolchain đã ghi trong REVIEW_G1_REPORT.md. Chưa xác định được nguyên nhân sâu hơn của lỗi Windows; không sửa runtime/toolchain ngoài bridge/, không bỏ test hoặc thay expected để che lỗi. Log đầy đủ giữ nguyên G2_FULL_TEST_LOG.txt.

Skip duy nhất cuối: test_emulator_live.py:261 vì QEMU đã có clock; đường chấm QEMU thực đã được kiểm và qua trong test_qemu_grading_live. G2 native không còn skip.

Preflight cuối processes=[]. 121 mẫu cây PID trong suốt lượt cuối không có foreign process (G2_FULL_PROCESS_HISTORY.jsonl); toolchain lỗi xảy ra trong cây của lượt này. Postflight thấy lượt UI mới cổng 8026/Chrome 9486, nhưng CreationDate UTC xác nhận uvicorn khởi động 02:53:52, sau pytest kết thúc 02:53:03 khoảng 49 giây (G2_POSTFLIGHT_CREATION.json). Không dừng các tiến trình đó và không chạy test xen vào. Các log và JSON G2_* là bằng chứng kèm báo cáo, đều nằm trong bridge/.

