# U1b – failures, round 2 (Claude run 2026-11-29 12:30–14:xx)

Green: every web-ui test (ui_check 61/61, newbie 10/10, U1a layout 11/11, E2–H1), acceptance F1–F7, G1–G4, H1
(F6 17/18: stepper s5, Claude reruns alone). Logs: `.agent_tmp/u1b_*.txt`.

Rules as before: web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/.
Append "Round 2" to `web-ui/REVIEW_U1B_REPORT.md`.

## 1. First sample card loads a `generic` example with no parts – `.agent_tmp/u1b_acc_u1b_accept_final.txt` s1
```
card: {"name": "05_lcd_dht_servo.c", "title": "Trạm đo nhiệt độ & LCD", "pill": "generic"}, board: "generic", n: 0 parts
```
- `openSampleGalleryModal()` (app.js ~10660) matches the preset regex `/05_lcd_dht_servo|.../` against
  `allExamples` and takes the first hit, which is the legacy `c-runtime/examples/05_lcd_dht_servo.c`
  (board `generic`, no scene, nothing on the bench). A newbie sees an empty bench after picking a sample.
- Fix: sample cards (preset matches AND the fill-up loop) must skip examples whose board is `generic`
  (or has no real board). For this preset prefer a real-board example with parts, e.g.
  `nucleo_f446re/05_lcd_dht_sr04.c` or `esp32_arduino/05_thu_vien_lcd_dht_servo.ino` (regex may be widened).
- After opening any card the bench must show the board and its parts (scene loaded), board pill on the card
  = the board that actually loads.
- Keep the other 3 cards as they are (they pass).
