# Brief M3 — Codex (`bridge/`)

M3 thêm 3 board AVR: `uno_r3`, `nano_v3`, `mega2560_r3` (`family:"avr"`). Chỉ Mô phỏng nhanh.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 38**; đọc kỹ 38.1, 38.4 và 38.6.
- Góp ý của bạn (`bridge/REVIEW_M3_CONTRACT.md`) được nhận gần như toàn bộ:
  - `avr_check` là tác vụ riêng, chạy song song với native từ cùng snapshot, có `build_id`;
  - WS lồng `{"type":"avr_check","node","board","build_id","avr_check":{…}}`, replay khi reconnect, thuộc nhóm điều khiển;
  - engine AVR có bản ghi `available:false` + `reason`, từ chối emulator trước build;
  - analyze không biên dịch, nhận `board` (board đang chọn) làm `board_hint`;
  - UART chuẩn `UART0`–`UART3`, ADC giữ thang 0–4095 trên `/ws`.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Runtime (Claude) — đang làm
- `boards.json` 3 id (`fqbn`, `logic_v`, `specs.eeprom_kb`, `specs.adc_bits`, `uarts`, `i2c_buses`, layout);
- shim native AVR, ví dụ 4 mỗi id, lab01–03;
- `project.avr_check(board, files, *, timeout=30, cancel=None) -> dict` (38.4), `project.analyze(files, board_hint=None)`;
- `api.engines()` bản ghi AVR có `reason`;
- `CompilationError`/lỗi native có `diagnostics` có cấu trúc (`avr_reg_unsupported`).
Cho tới khi runtime xong, dùng backend giả đúng schema 38.4 trong test.

## Việc
1. Engine: dùng `reason` của runtime khi không khả dụng; AVR + `engine:"emulator"` bị từ chối trước build/spawn.
2. `avr_check` theo 38.6: `build_id`, snapshot, chạy song song, `avr_check_state` trong response `/api/run`, WS event, hủy check cũ (dừng gcc thật), replay khi reconnect, giới hạn 2 check đồng thời, dọn khi tắt. Không giữ `operation_lock` trong lúc check.
3. Analyze: truyền `board` từ request vào `board_hint`; không làm rơi khóa mới.
4. Grade: kiểm một lần, đính `avr_check` + `engine:"native"` vào báo cáo, không ảnh hưởng điểm.
5. `diagnostics` có cấu trúc trong lỗi build.
6. `uart_activity` (UART0, tx/rx, ≤ 20/s mỗi node), gồm byte vào từ Serial Monitor và từ dây G2 tới D0.
7. `bridge/tests/test_phase_m3.py` theo bảng mục 8 trong góp ý của bạn; ca cần công cụ thật `skipif` khi `unavailable`.

**Môi trường:** sandbox của bạn không chạy được Python venv. Claude sẽ chạy test.

## Báo cáo
`bridge/REVIEW_M3_REPORT.md`.
