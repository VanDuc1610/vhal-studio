# Báo cáo bridge G3 — 27/11/2026

Phạm vi: BRIEF_G3_CODEX.md và PROJECT_SPEC 25.1–25.6, triển khai 25.4. Chỉ sửa bridge/. Giữ nguyên file test và hành vi UART/GPIO G2.

## File và hành vi

- buses.py (mới): topology SDA/SCL và CANH/CANL, ID bus ổn định theo node/port; seed cấu hình chân từ env runtime để nhận biết bus khi peer chưa chạy, ánh xạ can.N theo wiring của plan. I2C ID riêng, kiểm nguồn response, padding FF, NACK ngay, timeout 40 ms, conflict địa chỉ/local/nhiều master. Timer và reply không chờ broadcast/log. CAN fan-out, thứ tự theo reader node, lọc bitrate/mode, silent nhận nhưng không ACK, no_ack và TEC. Bus log batch 100 ms, cửa sổ trượt 200 item/giây/bus, dropped; hủy timer/task khi đóng hoặc đổi project.
- links.py: kết hợp BusRouter, snapshot bus cùng giới hạn 5 Hz G2, không chuyển GPIO trên dây đã nhận là I2C; lifecycle và cache pin G2 giữ nguyên. Emulator gate mở rộng signal hoặc can.
- runner.py: gửi nội bộ i2c_req/i2c_done/can_rx/can_err qua stdin với whitelist/validation. validate_input browser giữ nguyên nên không cho tiêm tin bus.
- server.py: chuyển wiring CAN từ plan sang router. Env node tiếp tục gộp nguyên vào plan.env như G2; /api/boards vốn chuyển cả dict nên tự giữ i2cs/cans, được test.
- tests/test_phase_g3.py (mới): firmware Python giả đúng tin 25.3 qua subprocess/pipe Runner thật; test I2C, CAN, giới hạn log, 409/metadata/browser. Hai ví dụ native 03_i2c_slave/04_can_bus có skipif reason chính xác 'runtime G3 chưa có'. Không chỉnh tests/test_phase_g2.py.

## Kiểm chứng

Mọi lệnh dùng bridge/.venv/Scripts/python.exe -m pytest, tuần tự, -vv -s --tb=short -ra -p no:cacheprovider, PYTHONIOENCODING=utf-8, PYTHONDONTWRITEBYTECODE=1. Preflight Win32_Process trước test: uvicorn, pytest, Renode, QEMU, firmware.exe, Chrome remote-debugging và script test/emulator wrapper của agent khác. Lượt full có cây PID riêng và lịch sử lấy mẫu 30 giây; không kill tiến trình agent khác. Test G3 dùng TestClient, không mở uvicorn subprocess riêng.

| Lượt | Đối tượng | Kết quả | Log |
|---|---|---|---|
| Ban đầu | bridge/tests/test_phase_g3.py | 4 passed, 1 failed, 2 skipped; test burst gửi quá giới hạn input, đã sửa để firmware tự phát burst | G3_TARGET_LOG.txt |
| G3 + G2 | bridge/tests/test_phase_g3.py bridge/tests/test_phase_g2.py | 14 passed, 2 skipped, 109.73s; G2 nguyên vẹn 9/9 | G3_RECHECK_LOG.txt |
| Thêm kiểm đa master | bridge/tests/test_phase_g3.py | 5 passed, 1 failed, 2 skipped; phát hiện state conflict bị ghi đè nack, đã sửa | G3_FINAL_TARGET_LOG.txt |
| G3 cuối | bridge/tests/test_phase_g3.py | **6 passed, 2 skipped**, 6.79s, exit 0 | G3_VERIFIED_TARGET_LOG.txt |
| Full cuối | bridge/tests | **679 passed, 3 skipped**, 3993.62s (1:06:33), exit 0 | G3_FULL_LOG.txt |

Độ trễ đo từ lúc bridge nhận i2c_xfer tới khi firmware master phát xác nhận đã nhận i2c_done (pipe hai chiều thật): 20 giao dịch, min 0.4905 ms, mean 0.7327 ms, max 1.4209 ms ở lượt G3 cuối. Đạt mục tiêu <10 ms cho slave trả ngay trên máy kiểm tra; không phải bảo đảm hard realtime trên mọi tải. Test timeout cũng đo đợi ~40 ms; có test reply vẫn nhanh khi bus_log broadcast chậm 200 ms.

## Giới hạn / đối chiếu spec

Hai ví dụ thật chưa sẵn sàng tại collection của full nên skip đúng yêu cầu. Runtime xuất hiện trong lúc full chạy; sau full, cả hai test native và kiểm chứng Serial thật đã qua, xem kết quả bổ sung dưới đây. Bus CAN chưa có ACK từ chip sau filter/FIFO: bridge coi ghi stdin thành công của node normal là ACK theo 25.4; filter/FIFO runtime xử lý. Chỉ mô phỏng topology, không bit timing/arbitration. Không sửa runtime hoặc UI.

Full đã hoàn tất, không có lỗi WinError 5 trong các lượt G3 nên không cần retry ca build. Giữ nguyên log đầy đủ, không thay kết quả full bằng lượt test mục tiêu.

## Kết luận cuối và runtime thật

- Full duy nhất trên mã cuối: bắt đầu 13:58:13, kết thúc 15:04:50 ngày 27/11/2026 (UTC+7). 679 passed, 3 skipped, 1 warning, exit 0. G2 giữ nguyên test và qua đủ 9/9. G3 qua 6 test giao thức; 2 test native skip tại collection khi runtime chưa sẵn sàng. Skip còn lại là test từ chối QEMU cũ vì QEMU đã có clock; đường chấm thật đã qua trong test_qemu_grading_live.
- Độ trễ I2C ngay trong full (20 giao dịch): min 0.8821 ms, mean 1.0430 ms, max 1.4210 ms. Bus log chậm không chặn reply; padding/NACK/timeout/conflict/incomplete và CAN đều qua.
- Sau full, runtime thật đã xuất hiện: lệnh bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_g3.py -k native_examples -vv -s --tb=short -ra -p no:cacheprovider: **2 passed, 6 deselected**, 14.59s, không skip. Log G3_NATIVE_AFTER_FULL_LOG.txt. Không sửa mã production hoặc file test sau full.
- Bổ sung script kiểm chứng bridge/G3_NATIVE_PROBE.py (chỉ thu bằng chứng, không thuộc test suite), chạy bridge/.venv/Scripts/python.exe -m bridge.G3_NATIVE_PROBE, exit 0: F446 in 'doc 0x42: 0'; L476 in 'nhan T=25.0'; F446 in heartbeat từ esp32_1. Snapshot bus I2C/CAN state ok. Log đầy đủ G3_NATIVE_PROBE_LOG.txt. Script dùng firmware ví dụ thật, không mock.
- Preflight mọi lượt sạch. 131 mẫu PID trong full đều foreign=[]; hash 5 file production/test đã ghi không đổi sau full và sau kiểm chứng native. Postflight cuối G3_FINAL_POSTFLIGHT.json processes=[]. Không có test/emulator mồ côi. Không gặp WinError 5 trong lượt G3 này nên không có retry build để báo thêm.
- Warning pytest duy nhất: StarletteDeprecationWarning có sẵn từ FastAPI TestClient/httpx. Không thay đổi API/định dạng env của runtime. Không thực hiện nghiệm thu UI 25.6 thuộc agent UI. Kết quả native sau full được ghi riêng, không gộp thành số pass giả cho lượt full.
