# U1a – failures after Round 5 (run 2026-11-29 04:00–09:10)

Green now: F1 21/21, F2 16/16, F5 17/17, F6 18/18, G1 19/19, G2 24/24, G3 34/34, G4 20/20,
ui_check 61/61, U1a layout 11/11, all web-ui/tests except F4-7b. Round 5 fixed G3, G4, F6-6, F7 T4c.

Remaining (logs in `.agent_tmp/`, screenshots in `.agent_tmp/u1a_acc/`). Same rules as before:
web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/. Classify each item as app bug
or script. Append a "Round 6" section to `web-ui/REVIEW_U1A_REPORT.md`.

## 1. Performance – NOT an app bug (no action)
- F4-7b measured 10–12 fps during the night run, but a rerun on an idle machine gives
  `fps=31`, 15/15 passed. Do not change render code for this. Keep the render/tick path cheap.

## 2. F3 acceptance – `u1a_acc_f3_accept_final.txt` (4 fails)
- Drag to mounts: servo → mount_servo OK, scale h2 → mount_scale_B OK, but **LCD → mount_lcd = None and
  scale h1 → mount_scale_A = None** (still). See `f3_*.png`.
- Drag LED onto mount_lcd that already holds the LCD: expected blocked, got `{'led': None}` (follows from above).
- Ctrl+Z after deleting the enclosure: expect enclosure back with LCD + 2 scales attached + board;
  got `{'objs': 1, 'attached': 1, 'board': True}`.
- 2D: expect pins on the attached parts, got `pins: 2`.
  The last two may cascade from the first; check whether the drop target for mount_lcd / mount_scale_A
  is still covered (drawer, toolbar, popover) or the drop is rejected.

## 3. F7 acceptance – `u1a_acc_f7_accept_final.txt` (3 fails)
- s2: slider now works (TEMP: 33.5 C). But **holding the mouse on the 3D button no longer gives
  `BTN: DOWN`** (`down: null`, up true). The script does mouseMoved → mousePressed at the button's
  `screenPos({inst})`, waits 4 s, then mouseReleased. Likely regression of Round 5 item 1 (pointerdown on
  instBody now starts a drag / defers instead of pressing the button while Running). Pressing a part
  during Run must press it at pointerdown, as before.
- s6: after Thay (replace F446 by ESP32) the bench has an **extra `hx711`**:
  types `["button","dht","hx711","lcd1602","led"]`, expected `["button","dht","lcd1602","led"]`.
  The script never adds an HX711. Something in s3–s5 (palette search 'lcd', hover on the disabled
  max item, click LED item, drag LCD + R + Ctrl+Z/Y, Save → reload → Open recent) adds one.
  Find which action now inserts an HX711 (maybe a click on a palette item that the script only hovers,
  or the new pointerup path) and fix it. The second s6 fail (`n: 5`) is the same cause.

## 4. H1 acceptance – green (22/22), no action.
