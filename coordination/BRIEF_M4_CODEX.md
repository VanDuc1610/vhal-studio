# Brief M4 — Codex (`bridge/`)

M4 thêm 4 board Raspberry Pi Pico, `family:"rp2"`: `pico_sdk`, `pico_arduino` (RP2040), `pico2_sdk`, `pico2_arduino` (RP2350). Chỉ Mô phỏng nhanh.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 39** (đọc 39.1–39.4 và **39.7** — ghi chú khi làm runtime).
- Góp ý của bạn (`bridge/REVIEW_M4_CONTRACT.md`) được nhận: không whitelist board, không nhánh `family == "rp2"`, engine từ chối qua `reason` runtime trước build/spawn, CMake chỉ đọc văn bản ở runtime, core1 không chạy (cảnh báo), bảng test mục 7.
- **Runtime đã xong và chạy được** (`check_project` t_m4 43/43, lab Pico 76/76): test bridge chạy trên runtime thật.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Hành vi runtime cần biết
- `api.engines()[id] = {"emulator": null, "available": false, "features": [], "reason": "…M4b"}`.
- `project.analyze(files, board_hint)` nhận diện `CMakeLists.txt` (`pico_sdk_init`, `set(PICO_BOARD pico2)`), `.ino` có dấu hiệu RP2, `sketch.yaml` FQBN `rp2040:rp2040:rpipico|rpipico2`, PlatformIO `board = rpipico|rpipico2|pico`; `board_notes` `board_guess|board_conflict` như M3.
- `plan.env`: `VHAL_WIRING`, có thể có `VHAL_RP2_CONSOLE` (`UART1`|`USB`). `plan.warnings` có cảnh báo core1 (`[rp2_core1_unsupported]`) và stdio USB.
- Console: `uart_tx`/`uart_rx` không có `port` (như mọi board) → không cần đổi giao thức WS. Arduino `Serial` = USB.
- H2: `clock_tree` `mode:"range"`; codegen style mới `pico_sdk` (board SDK) — `projects.config_codegen` / endpoint cấu hình phải nhận giá trị này (hiện chỉ `hal|arduino|idf`).

## Việc
1. Cho phép style `pico_sdk` ở đường codegen/pin_defines (chuyển nguyên cho runtime, lỗi runtime trả về như cũ).
2. Rà mọi chỗ bridge giả định `family in (esp32, avr, stm32)` (avr_check chỉ chạy khi `family == "avr"`; native Pico không chạy `avr_check`).
3. `bridge/tests/test_phase_m4.py` theo bảng mục 7 góp ý của bạn: manifest 4 id + trường mới (`power_rails`, `specs.unsimulated`, `layout.castellated`); engine từ chối trước build; import CMake/.ino/FQBN/PlatformIO + mâu thuẫn; ví dụ 12/12 chạy native (`examples/<id>/0[1-3]_*`); lab01–03 × 4 grade native đạt điểm tối đa; console SDK (UART0) + Arduino (USB) qua `/ws`; cache phân biệt chip/framework; H2 clock range + codegen `pico_sdk`; cảnh báo core1 đi tới phản hồi `/api/run`. Tách test giao thức (fake) khỏi test native thật.

**Quy tắc:** không chạy được venv — Claude chạy test. Không git commit.

## Báo cáo
`bridge/REVIEW_M4_REPORT.md`.
