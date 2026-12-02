# H2 bridge — round 1 (Claude ran tests 2026-11-29 15:30)

The runtime is now real: `project.config_report`, `config_codegen`, `pin_choices`, `clock_tree` live in
`c-runtime/project/config.py`. The data shapes are settled in PROJECT_SPEC 29.3, block "Dạng dữ liệu đã chốt". Read it.

`pytest bridge/tests/test_phase_h2.py`: **29/30**. The skipif cases now run against the real runtime and pass.

Rules as before: only `bridge/`. You cannot run the venv; Claude runs the tests.
Append "Round 1" to `bridge/REVIEW_H2_REPORT.md`.

## 1. `test_fake_firmware_http_measurements_ws_forward_and_replay` (test_phase_h2.py:320)
```
with http.websocket_connect('/ws') as other:
    assert other.receive_json()['type'] == 'status'
    other.send_json(dict(type='uart_rx', text='empty replay barrier'))
>   assert other.receive_json()['type'] == 'echo'
E   AssertionError: assert 'net_status' == 'echo'
```
- A new WS client also receives replayed `net_status` (G4) and possibly other replays before the echo.
- Fix the test: read until `echo`, then assert that no `config_status` arrived before it (the real
  intent is "no empty config_status on connect"). Do not change the server's replay order unless it is wrong.

## 2. Check after the runtime landed
- `uart_cfg` is now sent for every UART init. A UART with no link wire can have empty `tx`/`rx`, e.g. Serial on
  USART2 / UART0. Make sure `ConfigTracker` still records `uart.<port>.baud` when `tx`/`rx` are empty.
  `links.py` already ignores those (needs non-empty tx/rx). Keep it that way.
- Add one test: a fake firmware sends `uart_cfg` with `tx: ""`. Measured gets the baud, and links/G2 routing
  does not change.
