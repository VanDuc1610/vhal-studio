# M3 — bridge vòng 1 (Claude chạy 02/12/2026 ~02:30, runtime M3 đã xong)

Runtime M3 xong: `boards.json` 3 id (`avr` {mcu, variant, board_define, flash_max, ram_max}, `fqbn`, `logic_v`, `specs.adc_bits/eeprom_kb`), shim native, `project.avr_check(board, files, *, timeout, cancel)`, `project.analyze(files, board_hint=None)` (+ `board_notes`: `board_guess` / `board_conflict` / `board_ambiguous`), `api.engines()` bản ghi AVR có `reason`, ví dụ 4/id, lab01–03.
`check_project` t_m3 10/10, t_m3_import 12/12, t_m3_avrcheck 18/18, t_m3_native 11/11; check_boards AVR 24/24; check_labs AVR 9/9.

`pytest bridge/tests/test_phase_m3.py`: **50 pass, 3 fail**.

## 1. Lab 03 trên Uno/Nano: `wiring_by_board` (mới, runtime đã có)
- `lab.json` có thể có `"wiring_by_board": {board: {khóa wiring...}}`, **gộp nông** lên `"wiring"` của lab cho đúng board đó. Runtime: `project.lab_wiring(lab_meta, board)` trả wiring đã gộp (hoặc `None`).
- Lab 03: Uno/Nano LED0 = **D10** (chân PWM; D13 không có PWM, D9 dành cho servo). Mega giữ D13.
- Cần sửa:
  - `grade.py`: chỗ `wiring = metadata.get("wiring")` → dùng `project.lab_wiring(metadata, board)` (hoặc tự gộp như trên).
  - `/api/labs`: thêm khóa `"wiring_by_board": lab.get("wiring_by_board")` (UI dùng khi mở lab trên đúng board). Giữ `"wiring"` như cũ.
- Test lỗi hiện tại: `test_real_avr_lab_solution_native_grade[lab03_adc_pwm-uno_r3|nano_v3]` 2/11.
- Kịch bản Lab 03 lệnh "adc" nay chấp nhận cả giá trị 10 bit của AVR (`1234|308`, `4000|999`).

## 2. `test_run_starts_without_waiting_check_reconnect_and_firmware_spoof`
WS gửi `net_status` trước `avr_check` → `assert event['type'] == 'avr_check'` hỏng. Sửa test: bỏ qua sự kiện không liên quan (đọc tới khi gặp `avr_check` hoặc hết thời gian), không đổi thứ tự sự kiện của server.

## Quy tắc như cũ
- Chỉ sửa `bridge/`. Không chạy venv (Claude chạy).
- Ghi mục "Vòng 1" vào `bridge/REVIEW_M3_REPORT.md`.
