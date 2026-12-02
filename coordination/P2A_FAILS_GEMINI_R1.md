# P2a UI — round 1 (Claude ran the test 2026-11-30 ~15:10)

`web-ui/tests/test_p2a_sensors.py`: **4/7** pass (P2A-1, P2A-4, P2A-5, P2A-7). Log: `.agent_tmp/p2a_ui.txt`.

Rules as before:
- web-ui only, code only;
- do NOT run UI tests;
- do NOT edit `coordination/`;
- append a "Round 1" section to `web-ui/REVIEW_P2A_REPORT.md`, classifying each item as an app bug or a test bug.

## 1. P2A-2 and P2A-3: a 360 ms slider drag sends only 1 frame (32.7 wants ≤ 1 frame per 100 ms *while dragging*)
- Log:
  - `Expected >=2 throttled bme280 frames during 360ms drag: [(…, {'type': 'bme280', 'temp': -10500})]`
  - same for bh1750 (`lux 3`).
- **Most likely app bug.** The slider seems to send only on `change` (pointer release), or the throttle is leading-only and drops the in-between values.
- **Fix:** on `input`, send at most one frame per 100 ms, with a trailing send, so the last value is never lost. On `change`, send right away, unless that value was already sent (dedup).
- Check both the BME280 sliders (temp/hum/press) and the BH1750 log slider.
- If the test drags with only 2–3 `mouseMoved` events, that is too few for a 360 ms drag. In that case, also make the test move at least every 30 ms.

## 2. P2A-6: `SyntaxError: Identifier 'el' has already been declared`
- **Test bug.** A `p.js(...)` snippet declares `const el` / `let el` at top level. CDP `Runtime.evaluate` runs every call in the same global scope, so the second call fails.
- **Fix:** wrap every snippet in an IIFE, `(() => { … })()`, or use unique names. Grep the whole test for top-level `const `/`let ` in `p.js` strings.

## 3. On every `[FAIL]`, keep printing the diagnostics you already print
They were useful.
