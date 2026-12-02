# Bridge H2 review — section 29.4

Implemented within `bridge/` only. Read `coordination/BRIEF_H2_CODEX.md` and `PROJECT_SPEC.md` sections 29.2–29.4.

## Changes

- `projects.py`: thin adapters for `config_report`, `config_codegen`, `pin_choices`, and `clock_tree`. Preserve the complete project tree for runtime policy. Validate transport fields, codegen node/style and board existence; unknown nodes/boards return Vietnamese 404 errors.
- `server.py`: added POST/GET `/api/project/config`, POST `/api/project/config/codegen`, GET `/api/project/pin_choices`, and POST `/api/project/clock_tree`. Runtime calls use `asyncio.to_thread`. A requested config node returns that node's report object; no node returns the complete report. Invalid envelopes/JSON return Vietnamese 4xx responses. Missing runtime H2 capabilities return Vietnamese 503 responses.
- GET config uses files retained from successful system loading, analysis, or Run, including files generated for a code-only Run. POST config remains a read operation and does not replace the open project.
- `configuration.py`: per-node native measurement store for GPIO, clock, PWM, UART and I2C configuration. Latest pin/port observation replaces the previous value. Transport type/node/timestamp are excluded from measured payloads, so timestamp-only repeats do not trigger work.
- Stop retains observations and the last report. Run clears only the selected node before compilation/start. Project removal/source replacement clears affected nodes through the existing synchronization lifecycle. Emulator Run also clears previous native observations for that node, then collects none.
- Reports are computed in worker threads, coalesced, compared before publication, and sent no faster than once per 500 ms per node. Pending calculations are canceled on reset/removal/shutdown; a revision check discards calculations superseded by newer inputs. Pacing deadlines survive a Run reset.
- New WebSocket clients receive cached `config_status` only for nodes with measurements. No empty initial status is added. Ordinary `gpio_cfg`, `clock`, `pwm_cfg`, `uart_cfg` and `i2c_cfg` continue to the browser. Firmware cannot forge `config_status`.
- `clients.py`: `config_status` is a control event protected from ordinary output eviction. Existing browser `validate_input` already rejects `config_status`, `gpio_cfg`, `clock`, and `pwm_cfg`; it remains unchanged.
- `boards.py`: examples preserve `pinout.json`, including while the pre-H2 runtime still filters unknown JSON. Existing directory-ignore policy still applies.

## Tests written

`tests/test_phase_h2.py` includes:

- Runtime monkeypatch fakes for all four H2 functions, asserting calls occur outside the event loop.
- All API routes, list/dict file envelopes, current-project GET, complete multi-node input with node filtering, unknown board/node errors, invalid style/clock/files and malformed request bodies.
- Measurement shape, overwrite, timestamp deduplication, report equality suppression, pacing, Stop retention, node-local Run reset, and emulator exclusion.
- A slow fake runtime with an event-loop heartbeat.
- A subprocess fake firmware emitting all five measurement types; ordinary event forwarding, HTTP measured reports, Stop/reconnect replay, Run clearing, empty reconnect behavior, and browser injection rejection using an echoed barrier.
- Fake emulator subprocess: Run and static config report succeed without an H2 409 or live measurements.
- `/api/examples` preservation with a temporary example tree.
- Runtime-dependent zip/directory envelope normalization and `plan` source exclusion, plus the real native `05_cubemx_uart_adc_dma` example (180 MHz clock, USART2 at 115200, no report issues). Both use `skipif(not hasattr(projects.runtime(), 'config_report'))` with reason `runtime H2 chưa có`.

## Validation status and handoff

**No Python interpreter, pytest, compiler, or firmware was run.** Per the brief/user instruction, the venv interpreter was not invoked. Changes received manual source review only; no passing test result is claimed.

Claude should run:

```powershell
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_h2.py -q
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -q
```

Pay particular attention to `test_server`, `test_input_sync`, and `test_phase_g1` for initial WebSocket event ordering.

Runtime-owned H2 parsing, comparisons, code generation, `ignore_reason`/normalization, and the static report's `measured: null` / “Đo khi chạy chỉ có ở Mô phỏng nhanh” explanation remain runtime responsibilities. Bridge passes no measurements for emulator runs and adds no H2 engine restriction.

There are no bridge zip/upload endpoints: those transports supply project file envelopes. The new guarded test checks zip unpacking/directory envelopes through normalization and planning; browser zip/folder UI code is outside the authorized `bridge/` scope and was not changed or exercised. The bridge forwards the original files, including `pinout.json`, to runtime planning/configuration; runtime must retain it as metadata and exclude it from compilation units.

## Round 1

Read `coordination/H2_FAILS_CODEX_R1.md` and the settled runtime data shapes in `PROJECT_SPEC.md` section 29.3. Changes are confined to `bridge/`.

- Fixed the empty-config reconnect check in `tests/test_phase_h2.py`: collect replay events until the echoed browser barrier, verify its payload, and assert that no `config_status` appeared. This allows `net_status` and other legitimate replays. Server replay order is unchanged.
- Reviewed `ConfigTracker.receive`: UART observations are keyed by non-empty `port`, independently of `tx`/`rx`, so empty pins already retain `uart.<port>.baud`. No production change was needed. `links.py` still rejects UART configuration with an empty TX or RX pin before changing G2 state.
- Added `test_fake_firmware_empty_uart_pins_measured_without_changing_links`, parameterized for empty TX alone and both pins empty. Two fake firmware nodes initialize a wired USART2 at 115200, then emit a same-port configuration at 9600 with empty TX. HTTP reports must expose the new baud and empty pins, while G2 retains both wired port configurations and the active UART route at 115200. The fake compiler helper now accepts an optional telemetry list.

Validation: manual source review only; no Python interpreter, venv, pytest, compiler, or firmware was run. Claude should run `bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_h2.py -q`, followed by `bridge/.venv/Scripts/python.exe -m pytest bridge/tests -q`. No new passing test result is claimed.
