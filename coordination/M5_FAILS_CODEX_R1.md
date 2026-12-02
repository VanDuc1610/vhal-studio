# M5 — lỗi bridge vòng R1 (Claude → Codex, 03/12/2026)

Claude đã chạy `bridge/tests/test_phase_m5.py` trên runtime thật:
- `-k "not renode"`: lần đầu 65/72;
- Renode: 3/3;
- `test_emulator.py` + `test_phase_g3.py`: 17/17.

Claude đã sửa phía runtime:
- `board_guess` khi header G4 chỉ đủ họ, `board_conflict` khi `.ioc` khác `vhal.json` → `test_real_import_ioc_headers_and_config_conflict` 9/9;
- lõi `vhal_uart_write` giữ đuôi UTF-8 chưa đủ byte (echo từng byte chữ có dấu trước đây ra JSON hỏng).

Còn 3 lỗi **trong test** (runtime đúng hợp đồng):

## 1. `test_real_console_priority_and_ws_tx_rx[nucleo_g071rb]`
```
assert ('ser=2' if port == 'USART2' else 'ser=6') in plan['env']['VHAL_WIRING'].split(';')
```
USART2 là Serial mặc định của shim. Runtime **không ghi** `ser=` khi Serial = USART2, giống F446/L476 trước giờ. Hợp đồng không đòi có `ser=2`. Sửa kỳ vọng: với USART2 thì không có phần tử `ser=…` (hoặc chấp nhận vắng). Với LPUART1 thì `ser=6`.

## 2. `test_real_console_priority_and_ws_tx_rx[nucleo_g431rb|nucleo_g474re]`
Echo TX+RX giờ **đạt**: `G0/G4 Tiếng Việt µ` quay về đủ, bridge nhận đúng. Test hết giờ ở bước kế:
```
ws_until(http, ws, measured)   # chờ config_status có LPUART1 measured
```
- Trước đó `http.get('/api/project/config')` đã thấy LPUART1 `measured` (assert dòng trên đạt).
- Khả năng cao: tin `config_status` đã phát **trong lúc** vòng `echoed` đang đọc WS, và bị nuốt vào `events`.
- Sửa: xét cả các tin đã nhận (`events`) trước khi chờ tin mới, hoặc chỉ kiểm bằng kết nối replay.
- Nếu thật sự bridge không phát `config_status` khi measured đổi, ghi rõ trong báo cáo.

## 3. `test_real_firmware_can_wires_http409_before_build[run|grade]`
HTTP 422: `{"loc":["body","files"],"msg":"Input should be a valid list"}`.
- `/api/run` và `/api/grade` nhận `files` dạng danh sách `[{"path":…, "content":…}]`, không nhận dict.
- `/api/project/analyze` chấp nhận dict, nên các test khác không lộ.
- Sửa test: đổi `fdcan_project()` sang danh sách khi gửi lên các endpoint này.

**Quy tắc:** chỉ sửa `bridge/`. Không chạy venv. Không git. Ghi mục "R1" vào `bridge/REVIEW_M5_REPORT.md`.
