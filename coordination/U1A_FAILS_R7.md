# U1a – failures after Round 6 (run 2026-11-29 09:20–10:30)

Green now: all web-ui/tests (ui_check 61/61, U1a 11/11, E2–H1), acceptance F1, F2, F4, F5, F7 22/22, G1.
F6 s4–s6 failed only because of a Claude script timeout (fixed in coordination/, rerun pending).
G2 24/24, G3 34/34, G4 20/20, H1 22/22, F1 combos 7/7: all green. F3 is the only remaining item.

Same rules: web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/. Classify each
item as app bug or script. Append a "Round 7" section to `web-ui/REVIEW_U1A_REPORT.md`.

## 1. F3 acceptance – `u1a_acc_f3_accept_final.txt` (3 fails, one root cause)

```
DIAG drag lcd mount_lcd ({'x': 34.8, 'y': 866.1, 'visible': False}, {'x': 986.7, 'y': 907.1, 'visible': True})
DIAG hit None
[FAIL] Kéo servo/LCD/2 cân ... 'lcd': (False, None), sv/h1/h2 OK
[FAIL] Kéo LED vào mount_lcd đã có LCD: bị chặn  -- {'led': None}        (cascade)
[FAIL] Ctrl+Z: vỏ trở lại cùng LCD + 2 cân đang gắn -- {'attached': 2}   (cascade)
```

- `screenPos({inst: lcd})` is at x=34.8 (behind the left part library) and correctly reports
  `visible: false` now. So after the script's `fit` (Final.zip scene + feeder object on the table),
  the LCD is still framed outside the uncovered canvas area.
- Round 6 changed `fitToContent()` to an 8-corner projection. Check that it includes **every
  instance** (LCD from Final.zip is far left), and that the left limit is the canvas edge not covered by
  the part library (the canvas starts under `#part-library`?). If the canvas extends under the
  library panel, the fit must treat the library width like the right drawer overlap.
- Expected: after fit, every part, board and object has a `visible: true` screenPos inside the area not
  covered by the library, the right drawer, or the toolbars.
- Look at `.agent_tmp/u1a_acc/f3_*.png` for the framing.
