# P1 UI — round 1 (Claude ran the test 2026-11-30)

`web-ui/tests/test_p1_parts.py`: **4/8** pass (P1-1, P1-5, P1-6 and P1-8). Log: `.agent_tmp/p1_ui.txt`.

Rules as before:
- web-ui only, code only;
- do NOT run UI tests;
- do NOT edit `coordination/`;
- append a "Round 1" section to `web-ui/REVIEW_P1_REPORT.md`.

For each item, say whether it was an app bug or a test bug.

## 1. P1-2 and P1-3: `sw: 1` is sent but `sw: 0` never is (2D SW button, and short click on the 3D stick)
- **Most likely app bug.** After every valid `joystick` message the bridge broadcasts `input_state` with `"joysticks": {"0": {"x", "y"}}`. That packet has **no `sw`**, by design (31.6: `sw` is not cached).
- If the app rebuilds `joystickStates[i]` from this packet, `sw` falls back to 0/undefined. Then `relSw` (board.js ~2507: `if (this.joystickStates[i]?.sw)`) and the 3D release path both skip sending `sw: 0`.
- **Fix:** when applying `input_state.joysticks`, update only `x`/`y` and keep the local `sw`. Make the release path send `sw: 0` whenever **this pointer** sent `sw: 1`, whatever the synced state says.
- The 3D 100 ms pulse after a short click has the same problem. Check both paths.

## 2. P1-4: `hall_a3144 sensor not visible: {'x': 1104.9, 'y': 603.3, 'visible': False}`
- `screenPos({inst, part: "sensor"})` returns a point that is hidden (probably behind another part, or behind the right drawer, x = 1104 at 1366 wide).
- **Test:** before clicking, close the right drawer, press Fit and, if needed, rotate the camera.
- **App:** `screenPos` should try several points on the sensor and return one that raycasts to that part, like `base` already does.
- If two parts end up overlapping after they are added, spread them apart when adding them (test or app).

## 3. P1-7: `v3 project polluted with empty joysticks key: {'hasJoysticksKey': True}`, log `Đã mở 3 file từ p1_roundtrip.zip`
- The log shows the "legacy v3" step opened **`p1_roundtrip.zip`**: the P1 project from P1-6, which has a joystick. If so, this is a **test bug**. Build a real v3 project in the test (no P1 parts, `vhal.json` with no `joysticks` key), open that, and compare the bytes of `vhal.json` before and after.
- If the v3 project still gains `"joysticks": []` or `false` after that, it is an **app bug**. Check `F6_OMIT_WHEN_EMPTY_KEYS` in `serializeVhalJson` for every path, including `applyWiring` / reconcile after opening.

## 4. On every `[FAIL]`, also print
- the last 5 joystick frames sent, each with a timestamp;
- `joystickStates`;
- the visible / hidden state of the right drawer.
