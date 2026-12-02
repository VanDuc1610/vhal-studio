# M3 — lỗi hồi quy bridge vòng R2 (Claude → Codex, 02/12/2026)

Hồi quy toàn bộ sau M3: `pytest bridge/tests` 1428 pass, 14 fail. Claude đã xử lý 4 ca:
- `test_phase_m2.py::test_import_without_board_config_preserves_selected_framework[esp32s3_idf|esp32c3_idf]` — lỗi runtime (`_effective_board` đổi S3/C3 IDF về `esp32_idf`), **đã sửa ở runtime**, chạy lại đạt.
- `test_qemu_grading_live.py` lab06 × 2 — chập chờn khi tải nặng, chạy riêng đạt 2/2. Không cần làm gì.

**10 ca còn lại do test cũ khớp tuyệt đối với định dạng trước M3.** Hành vi mới đúng hợp đồng PROJECT_SPEC 38.

| Test | Nguyên nhân | Việc |
|---|---|---|
| `test_grade_api.py::test_labs_are_sorted_public_metadata_without_steps` | `/api/labs` có thêm `wiring_by_board` (38, lab03) | Cho phép trường tùy chọn `wiring_by_board` |
| `test_grading_e3.py::test_progress_completion_order_and_anonymous_and_build_error` | Báo cáo lỗi build có thêm `build_log`, `diagnostics`, `engine` | So các trường cốt lõi, không so bằng tuyệt đối cả dict |
| `test_input_sync.py::test_tabs_reconnect_and_invalid_input_keep_shared_cache` | Sau `uart_rx` có thêm sự kiện `uart_activity` (38: đèn TX/RX) xen trước `echo` | Bỏ qua `uart_activity` (và `net_status`) khi chờ `echo` |
| `test_phase_p1.py`, `test_phase_p2a.py`, `test_phase_p2b.py` :: `test_ws_nodes_stopped_live_reconnect_and_invalid` | Như trên (`KeyError: 'event'` vì nhận `uart_activity`) | Như trên |
| `test_server.py::test_api_websocket_headless_mock_shutdown` | `KeyError: 'state'` sau `compiling` — có sự kiện mới xen vào trước `running` | Xác định sự kiện nào; nếu là sự kiện M3 hợp lệ (`uart_activity`, `avr_check`, `net_status`…) thì bỏ qua khi chờ `state` |
| `test_phase_f1.py::test_real_parts_check_and_analysis_forwarded` | Bridge giờ gửi `board_hint` (board trong request) cho `analyze` (38.3); test lại so với `policy.analyze(files)` không hint | So với `policy.analyze(files, board_hint="nucleo_f446re")` |
| `test_planning_e2.py::test_slow_prepare_does_not_block_boards_and_plan_is_forwarded[source0-run, source1-run]` | `consumed[0] is plans[0]` sai ở `/api/run` (bằng nhau nhưng không cùng object); `/api/grade` vẫn đạt | Tìm chỗ `/api/run` sao chép plan (có lẽ M3 thêm). Nếu sao chép là cố ý và không lập plan lần 2: sửa test so `==` + `len(plans)==1`. Nếu là `prepare` chạy lần 2 hoặc sao chép thừa: **ghi vào báo cáo**, không sửa code |

## Ràng buộc vòng này
- **Chỉ sửa `bridge/tests/`.** Test UI đang chạy với bridge thật — không sửa code bridge trong vòng này. Nếu thấy cần sửa code, ghi rõ trong báo cáo.
- Giữ nguyên ý định của từng test (kiểm thứ tự, kiểm không có echo khi input sai…); chỉ nới phần khớp định dạng.
- Không chạy được venv: không cần tự chạy test, Claude chạy.
- Báo cáo cuối: tệp đã sửa, cách nới từng test, phát hiện về plan copy ở `/api/run`.
