# U1b – failures, round 1 (Claude run 2026-11-29 11:04–12:00)

Green: ui_check 61/61, E2–E4, F1–F4, F6, G1–G4, H1 UI tests; acceptance F1, F2, F3, F5, F6, F7, G1, G2
G3 34/34, G4 20/20, H1 22/22, F1 combos 7/7. Logs: `.agent_tmp/u1b_*.txt`.

Rules as before: web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/.
Classify each item: app bug / test needs update (only when the U1b contract 30.3 changed the
behaviour on purpose — say which sentence) / script for Claude. Append "Round 1" to
`web-ui/REVIEW_U1B_REPORT.md`.

## 1. `test_u1b_newbie.py` crashes (no SUMMARY) – `.agent_tmp/u1b_newbie.txt`
```
File "web-ui/tests/test_u1b_newbie.py", line 426, in run_suite
  await p.wait_for("!document.getElementById('code-sync-panel').hidden", timeout=8.0)
TimeoutError
```
- `#code-sync-panel` never becomes visible in the "Nối theo code" step. Find whether the app never shows
  it (app bug: `code_pins` call, debounce, panel show condition) or the test does not do what a user does
  (enable checkbox in the right place, edit code, wait for the debounce).
- Also: a crash must not end the suite. Wrap each check so one failure reports `[FAIL]` and the rest
  still run, and always print `SUMMARY: n/m`.

## 2. `test_u1a_layout.py` 9/11 – `.agent_tmp/u1b_u1a_layout.txt`
- U1a-1b: `#stage-actions-dropdown` h=449, `inside: False` at 1366×768. The Thao tác ⋯ menu grew in U1b and
  now overflows the viewport. Keep every menu fully inside the viewport (scroll inside the menu,
  or open upward / move items).
- U1a-5: after reload `reloadDark3d={'theme': 'dark', 'mode3d': 'false'}`. Switching to 3D no longer
  persists across reload (theme does). Regression from U1b, fix in the app.

## 3. Palette grouping – `u1b_test_f5_parts.txt` F5-1 and `u1b_test_f7_studio.txt` T2a
- F5-1 sees groups `board(0) sense(12) input(4) display(7) actuator(5) comm(3) material(7) visual(22)`;
  T2a expects keys `['mcu','sensor','input','display','actuator','module','materials','visual']`.
- U1b (30.3) groups "Tất cả" by `group` on purpose, so the old expected keys may need updating in these
  two tests. **But** `board` group has `count: 0`: boards must still appear in the palette (Tất cả tab
  and/or board section). Check that boards are not lost; fix the app if they are.
- Update F5-1/T2a only for what 30.3 changed on purpose, keep their other checks (8/8 shared limit,
  single ESP32 entry, visual collapsed).

## 4. F4 acceptance s7 fps 15 (`u1b_acc_f4_accept_final.txt`)
- Probably machine load (same as U1a). Claude reruns it alone; no action unless asked.
