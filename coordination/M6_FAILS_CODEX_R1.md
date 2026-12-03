# M6 — lỗi test bridge, vòng R1 (Codex)

Claude chạy: `bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m6.py -q -rfs` (03/12/2026)
→ **3 failed, 66 passed, 3 skipped**. Ba test Renode bị bỏ qua vì `TEST_LOCK` đang bận do hồi quy; Claude sẽ chạy lại sau. Log đầy đủ: `.agent_tmp/m6_bridge_r1.txt`.

## 1. `test_real_fdcan_unpowered_kernel_reports_clock_off_without_frames[nucleo_h743zi2]` — test cần cập nhật theo runtime đã sửa

Codex đã chỉ ra lỗi FDCAN H7 không kiểm HSE (cảm ơn). Claude đã sửa runtime như sau:
- `stm32_fdcan.c`: nhánh H7 nay trả `vhal_stm32_hse_on ? 8 MHz : 0`, giống H5.
- Ví dụ `c-runtime/examples/nucleo_h743zi2/06_fdcan_loopback.c` nay **bật HSE**: `RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE`, `HSEState = RCC_HSE_BYPASS`.

Test hiện chỉ bỏ HSE cho H5, nên với H7 ví dụ vẫn bật HSE và CAN vẫn chạy.

Cần làm: bỏ HSE cho **cả hai** board.
- Xóa ` | RCC_OSCILLATORTYPE_HSE`.
- Với H7, đổi `RCC_HSE_BYPASS;` thành `RCC_HSE_OFF;`. Với H5, đổi `RCC_HSE_BYPASS_DIGITAL` thành `RCC_HSE_OFF`, như đang làm.

Kiểm thêm: helper dựng dự án CAN cho H743 (`can_wiring`/`source`) vẫn bật HSE rõ ràng, để test CAN 2 node không phụ thuộc ví dụ.

## 2. `test_real_h2_http_save_reload_vos_overclock_codegen[nucleo_h743zi2|nucleo_h563zi]` — TimeoutError ở `ws_until(..., vos_status)` (dòng ~599)

Nguyên nhân: sự kiện `config_status` (`bridge/configuration.py`) tính báo cáo từ **tệp dự án đã lưu** (`self.files`, đặt bởi `/api/project/system`), không tính từ `code` gửi qua `/api/run`. Thứ tự trong test:
- dự án được lưu với `source(board)`, tức code không có VOS sai;
- sau đó `/api/run` chạy code `05_clock_*` đã đổi sang VOS1.

Vì vậy `config_status` không bao giờ có `clock_vos` từ code, và test chờ đến hết giờ.

Runtime đã kiểm: `project.config_report` với code `05_clock_*` (VOS1) trả `clock_vos`. `nodes[0].clock.code.config` có đủ khóa:
- H7: `apb1..apb4`, `vos`;
- H5: `apb1..apb3`, `hsidiv`, `vos`.

Cần làm: trước khi chạy, lưu dự án **có chính code VOS1 đó** qua `/api/project/system`, như cách `test_phase_m5.py` làm với `config_status`. Sau đó chờ `config_status` có `clock_vos`. Cũng có thể kiểm `[clock_vos]` ở stderr runner trước, rồi mới đến `config_status`.

Không sửa mã production `bridge/` nếu không cần. Nếu thấy đúng ra `/api/run` phải cập nhật `config_status`, ghi đề xuất vào báo cáo, **không** tự đổi hành vi.

## Quy tắc
Chỉ sửa `bridge/tests/test_phase_m6.py`, và `bridge/` nếu thật cần. Không chạy venv, không git. Tối đa 60 phút. Cập nhật `bridge/REVIEW_M6_REPORT.md` (mục "Vòng R1").
