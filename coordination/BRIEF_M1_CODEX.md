# Brief M1 — Codex (`bridge/`)

M1 thêm hai board: `nucleo_f401re` và `stm32f407g_disc1`.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 36**; đọc kỹ 36.1, 36.3 và 36.5.
- Góp ý của bạn (`bridge/REVIEW_M1_CONTRACT.md`) được nhận gần như toàn bộ: không thêm allowlist board, giữ schema `/api/boards`, chấm theo slot.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Runtime (Claude) đã có
- `boards.json` có 2 board mới: `layout.model`, `leds[].color`, `pins[].onboard`, wiring F407 `btn=0H` (PA0 kích cao).
- Ví dụ `examples/nucleo_f401re` (6) và `examples/stm32f407g_disc1` (5) chạy native.
- `check_boards`: F401 dùng TIM6 → lỗi biên dịch.

## Runtime (Claude) đang làm
- Renode cho 2 board (`api.STM32`, repl, startup/linker);
- lab: F401 mọi lab có F411; F407 lab01–03 (`disc1.c`).

## Việc
1. Rà lại toàn bộ để chắc không còn chỗ giả định board là Nucleo (grade, emulator, examples, labs, cache build). Sửa nếu có.
2. Viết `bridge/tests/test_phase_m1.py` theo 36.5:
   - manifest + `/api/boards` có 2 id mới; dùng board giả để chứng minh bridge không phụ thuộc tên board;
   - engines;
   - `/api/labs` đúng tập lab từng board; chấm F407 lab04 bị từ chối;
   - grade native lab01 F401 + lab01–03 F407; đặt `skipif` khi lab chưa khai báo board đó, vì Claude đang thêm lab;
   - cực tính `btn.state` với PA0 kích cao;
   - `/api/examples` có 6 + 5 ví dụ;
   - đổi board Nucleo → Discovery thì reset input;
   - F401 dùng TIM6 → lỗi biên dịch.
3. Test cũ không khóa cứng số board, nếu có.

**Môi trường:** sandbox của bạn không chạy được Python venv. Claude sẽ chạy test.

## Báo cáo
`bridge/REVIEW_M1_REPORT.md`.
