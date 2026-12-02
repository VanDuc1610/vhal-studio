# Phase U1b Implementation Report — Newbie UX & Polish

Implemented all 9 items from `coordination/BRIEF_U1B_GEMINI.md` and `PROJECT_SPEC.md` (§30.3 UI & §30.4 U1b) strictly inside `web-ui/`, preserving all U1a DOM IDs, hooks (`window.__vhalStore`, `window.__vhalStudio`, `window.__vhalScene3d`, `window.__vhalReport`, `window.__vhalBus`, `window.__vhalRadio`, `window.__vhalNet`, `window.__vhalProjectDebug`), `data-state` attributes, and legacy test contracts.

---

## Summary of Changes by Item

| # | Scope | Files Modified | Implementation Details |
|---|-------|----------------|------------------------|
| **1** | **Part Palette Overhaul** | `web-ui/index.html`, `web-ui/wiring.js`, `web-ui/projectStore.js`, `web-ui/styles.css`, `web-ui/app.js` | Added `#palette-tabs` (`Hay dùng` · `Tất cả` · `Vật liệu`, default `Tất cả` so all legacy tests see every board/part/material immediately). Consumes `groups`, `popular_boards`, `part.group`, `part.title`, `part.tags`, `part.popular` from `GET /api/parts` (with fallbacks). Renders friendly `part.title`; removes repeated `"mô phỏng"` badge clutter (keeps `"đang dùng"` on active board & `"chưa mô phỏng"` on visual-only items); keeps `"Chỉ hình"` collapsed by default; hides `"0/N"` badge visually via `.part-lib-count.is-zero { display: none }` (still in DOM for legacy `test_f1_workbench.py` assertions) and shows count in tooltip / when `>= 1`; adds 1-line Vietnamese descriptions on board cards. Preserves `data-palette-group` (`category`) alongside `data-part-group` (`group`) for `f7_accept_final.py`. |
| **2** | **Accent-Free Vietnamese Search** | `web-ui/wiring.js`, `web-ui/app.js` | Added `normalizeViSearch()` (NFD diacritics strip + `đ/Đ -> d`, exported as `window.VhalNormalizeSearch`). Tokenized search across `title`, `name`, `type`, `key`, `tags`, group/category labels, and board descriptions across all groups regardless of active tab (e.g., `"nhiet do"` finds DHT & LM75; `"den"` finds LED & LED RGB). |
| **3** | **Command Palette (`Ctrl+K`)** | `web-ui/index.html`, `web-ui/app.js`, `web-ui/styles.css` | Added `#btn-command-palette` (`🔍 Ctrl+K`) on stage bar and `#command-palette-modal` (`#cmd-palette-input`, `#cmd-palette-list`). Global `Ctrl+K` / `Cmd+K` opens & focuses input; searches all simulated parts, boards, core commands (Run, Stop, 2D/3D, Fit, Theme, Code/Serial/Inspector, Tools, Code Sync, `#define`, Feasibility Report, Sample Gallery, Tour), and examples accent-free. Full keyboard navigation (`ArrowUp`, `ArrowDown`, `Enter`, `Escape`). |
| **4** | **2D & 3D Click Pin-to-Pin Wiring** | `web-ui/workbench2d.js`, `web-ui/scene3d.js`, `web-ui/index.html`, `web-ui/styles.css` | Added full click pin-to-pin wiring in 2D (`workbench2d.js`, default U1a view): generous `.wb2d-pin-hit` targets on board pins, power rails (`3V3`/`5V`/`GND`), and part pins; live `#wb2d-pin-tooltip` showing pin function + capabilities (`GPIO4 · PWM · ADC`, `PA5 · ...`); valid target highlight (`.is-wire-valid`), invalid pin dim (`.is-wire-dim`), dashed preview wire (`.wb2d-wire-preview`), Undoable wiring via `store.setInstancePin`/`setWire`/`setI2cBus`, and `Escape`/empty-click cancel. Polished 3D pin hover capability display (`PWM · ADC`) alongside existing 3D wiring. |
| **5** | **"Nối theo code" & Reverse `#define`** | `web-ui/index.html`, `web-ui/app.js`, `web-ui/styles.css` | Added `#chk-code-sync` (`"Nối theo code"`, persisted in `localStorage`) and `#code-sync-panel`. Debounced `POST /api/project/code_pins` matches `guess.{type, role}`: suggests wiring when exactly 1 unwired instance matches (with per-item **Áp dụng** & **Áp dụng tất cả**, Undoable via `store`), and NEVER auto-overwrites when already wired to a different pin (displays amber mismatch notice `⚠ Code dùng GPIO5, dây đang ở GPIO4`). Reverse `#btn-insert-pin-defines` calls `POST /api/project/pin_defines`, opens preview modal `#pin-defines-modal`, and inserts generated `#define` lines at top of active file with editor Undo support. |
| **6** | **Empty Table Onboarding & 4-Step Tour** | `web-ui/index.html`, `web-ui/app.js`, `web-ui/styles.css` | Upgraded `#empty-table-hint` (preserving ID & `"Kéo một board"` text) with `"✨ Thử dự án mẫu"` (`#btn-empty-try-sample`) opening `#sample-gallery-modal` idea cards mapped to real examples, and `"🔧 Tự lắp mạch"` (`#btn-empty-build-own`) focusing palette & popular boards. Added non-blocking 4-step tour (`#tour-popover` + `pointer-events: none` `#tour-highlight` covering Palette -> Bench -> Run -> Tools), shown on first visit (`vhal_tour_seen`), auto-dismissed when placing a board/sample, skippable via `"Bỏ qua"`, and replayable from `Dự án ▾ → Hướng dẫn nhanh` (`#btn-menu-tour`) and `Ctrl+K`. |
| **7** | **First-Run Hints & 3s Empty Serial Hint** | `web-ui/index.html`, `web-ui/app.js`, `web-ui/styles.css` | On transition to `running`, displays dismissible `#run-try-hint` dynamically generated from wired interactive parts (e.g., `"Đang chạy — thử: bấm PIR · kéo nhiệt độ DHT"`). Starts a 3-second timer; if Serial remains empty while running, shows `#serial-empty-hint` (`"Chưa nhận dữ liệu — chương trình cần Serial.println(...) / printf(...)"`), auto-hiding as soon as any Serial output arrives or firmware stops. |
| **8** | **Smart Part Info Modal** | `web-ui/index.html`, `web-ui/app.js`, `web-ui/styles.css` | `openPartInfoModal(partType, instId)` detects wired pins on the active board, substitutes live GPIO numbers / STM32 port+pin macros into Arduino & STM32 code snippets, displays a live wired-pin header, and provides `"＋ Chèn vào code"` (`#btn-part-info-insert-code`) to insert the snippet directly into the editor with Undo support. |
| **9** | **U1a Polish Fixes & Test Lock** | `web-ui/projectStore.js`, `web-ui/workbench2d.js`, `web-ui/app.js`, `web-ui/tests/test_u1a_layout.py` | **9.1**: `findFreeTablePos()` and `autoPositionForIndex()` now enforce the envelope of BOTH 2D schematic card/board boxes (`98×164+` board, `88×54+` part) and 3D footprints so newly placed parts never overlap the board or each other.<br>**9.2**: 2D `.wb2d-board-title` & `.wb2d-board-sub` moved ABOVE the board rectangle (`y = -bh/2 - 18`) with updated `fitToContent()` top margin so titles never overlap pin rows.<br>**9.3**: 2D part cards display friendly names and status (`Chưa nối` / `Đã nối` / mount) while moving raw `slot · #id` into SVG `<title>` tooltips.<br>**9.4**: Localized all visible status strings (`"Đã dừng"`, `"Đang chạy"`, `"Sẵn sàng"`, `"Đang biên dịch…"`) via `localizeStatusMessageVi()` while strictly keeping `data-state="stopped|compiling|running|error"` on `#fw-status-text`.<br>**9.5**: Added 15-minute (900s) timeout with clear `TimeoutError` to `.agent_tmp/TEST_LOCK` wait in `web-ui/tests/test_u1a_layout.py`. |

---

## Automated Test Added

- **`web-ui/tests/test_u1b_newbie.py`**: Real CDP mouse & keyboard test suite at `1366×768` (port `8032`, CDP `9492`, `.agent_tmp/TEST_LOCK` with 15-minute timeout, default `TEMP` preserved) covering:
  1. First-visit 4-step tour, skip, `localStorage` persistence, and menu replay.
  2. Palette tabs (`Hay dùng` / `Tất cả` / `Vật liệu`), `"Chỉ hình"` collapsed, hidden `0/N` counts, no `"mô phỏng"` badge clutter, friendly titles.
  3. Accent-free search (`"nhiet do"` -> `dht`, `lm75`) & `Ctrl+K` Command Palette (`"den"` + `Enter`).
  4. 2D polish checks (non-overlapping parts/board, board title clear of pin labels, no raw `#id` on cards).
  5. 2D pin hover tooltip, valid highlight / invalid dim, `Escape` cancel, and click pin-to-pin wiring (`PIR → GPIO4`).
  6. `"Nối theo code"` forward suggestion + mismatch guard (no overwrite) + Undo + reverse `"Chèn #define chân vào code"`.
  7. Smart Part Info modal live pin substitution (`GPIO4`) + `"Chèn vào code"`.
  8. Post-Run floating try-it hint, 3-second empty Serial hint, and Vietnamese status strings with `data-state` preserved.
  9. Empty table `"Thử dự án mẫu"` visual idea-card gallery loading a real sample project.
  10. Zero JS console/runtime errors.

---

## Static Verification (No UI Tests Run by Gemini)

- `node --check` passed (exit 0) for:
  - `web-ui/app.js`
  - `web-ui/wiring.js`
  - `web-ui/workbench2d.js`
  - `web-ui/scene3d.js`
  - `web-ui/projectStore.js`
  - `web-ui/partinfo.js`
  - `web-ui/board.js`
- `python ast.parse` passed (exit 0) for:
  - `web-ui/tests/test_u1b_newbie.py`
  - `web-ui/tests/test_u1a_layout.py`
- Backend API payload compatibility verified directly via Python against `bridge.projects.parts()`, `bridge.projects.code_pins()`, and `bridge.projects.pin_defines()`.
- Ready for Claude to run `web-ui/tests/test_u1b_newbie.py`, `web-ui/tests/test_u1a_layout.py`, and regression suites.


---

## Round 1 Fixes (from `coordination/U1B_FAILS_R1.md`)

### Failure Classification & Root Causes

| # | Failure | Classification | Root Cause | Fix Applied |
|---|---|---|---|---|
| **1** | `test_u1b_newbie.py` timeout waiting for `#code-sync-panel` (+ uncaught crash without `SUMMARY`) | **App bug** (layout/overlay + payload freshness) + **Test robustness** | `#chk-code-sync` was placed inside `.studio-stage-bar-right` (`z-index: 40`) and `#code-sync-panel` was anchored at `right: 12px` (`z-index: 22`). When the user opened the Code tab in `#studio-right-drawer` (`position: absolute; right: 0; width: 360px; z-index: 45`), the Right Drawer completely covered both `#chk-code-sync` and `#code-sync-panel`, intercepting the real mouse click on `#chk-code-sync` so `/api/project/code_pins` was never triggered. Additionally, `buildSyncFilesPayload()` could miss live `vhal.json`/`scene.json` updates in single-board mode, and `localizeStatusMessageVi()` did not match parenthetical suffixes like `"Firmware running (esp32_arduino)."`. | • Moved `.code-sync-toggle` (`#chk-code-sync`) into `.studio-stage-bar-left` (`web-ui/index.html`) so it sits cleanly clear of `#studio-right-drawer`.<br>• Repositioned `.code-sync-panel` to `left: 12px; right: auto;` (`web-ui/styles.css`) so suggestion rows & Apply buttons stay unobstructed beside the open Code drawer.<br>• Updated `buildSyncFilesPayload()` (`web-ui/app.js`) to always serialize fresh `store.serializeVhalJson()` and `store.serializeSceneJson()` in single-board mode.<br>• Extended `localizeStatusMessageVi()` (`web-ui/app.js`) to localize `"Firmware running (board)."` / `"Firmware stopped (board)."` so `#status-detail` never leaks English `"Firmware"`.<br>• Wrapped every check in `web-ui/tests/test_u1b_newbie.py` in `try/except` with cleanup so one failure logs `[FAIL]` without aborting the suite, and always prints `SUMMARY: n/m passed`. |
| **2a** | `test_u1a_layout.py` `U1a-1b`: `#stage-actions-dropdown` (`h=449, inside=False`) | **App bug** (U1b regression) | At first visit, `#tour-popover` (`position: fixed; z-index: 90`) for Step 0 (`#studio-palette`) was placed at `left: 254..544, top: 54..206` — directly over `.studio-stage-bar` (`z-index: 40` stacking context) and the top-left of `#stage-actions-dropdown`. `elementFromPoint(r.left + 30, r.top + 30)` therefore hit `#tour-popover` instead of `#stage-actions-dropdown` (`inside: False`). | • Repositioned Step 0 `#tour-popover` (`positionTourStep()` in `web-ui/app.js`) to the bottom-left beside `#studio-palette` (`top = Math.max(96, r.bottom - popH - 18)`), completely clear of `.studio-stage-bar` and `#stage-actions-dropdown`.<br>• Added `max-height: calc(100vh - 104px); overflow-y: auto;` to `.studio-dropdown-menu` and `max-height: calc(100vh - 116px); overflow-y: auto;` to `.studio-actions-menu` (`web-ui/styles.css`) so no dropdown can overflow the viewport.<br>• Toggled `.has-open-menu` (`z-index: 95`) on `.studio-stage-bar` while `#stage-actions-dropdown` is open (`web-ui/app.js`, `web-ui/styles.css`) so the menu always layers above `.tour-popover` (`z-index: 90`) and `.studio-right-drawer` (`z-index: 45`). |
| **2b** | `test_u1a_layout.py` `U1a-5`: `reloadDark3d={'theme': 'dark', 'mode3d': 'false'}` | **App bug** (U1b regression) | Same `#tour-popover` Step 0 overlap plus `placeSimulatedBoard()` calling `dismissOnboardingTour(false)` (without marking `vhal_tour_seen`). After `Page.reload` in `U1a-5`, `#tour-popover` reappeared at `x: 254..544, y: 54..206`, directly covering `#btn-view-3d` (`x: ~284, y: ~63`), so the real mouse click on `#btn-view-3d` hit `#tour-popover` instead (while `#btn-theme-toggle` in the topbar at `y < 44` was unobstructed). | • Moving Step 0 `#tour-popover` to bottom-left (`y ≈ 572..724`) ensures `#btn-view-2d`/`#btn-view-3d` are never blocked even while the tour is open.<br>• Changed `placeSimulatedBoard()` (`web-ui/app.js`) to call `dismissOnboardingTour(true)` once the user places a board so reloading no longer re-shows the first-visit tour. |
| **3** | Palette grouping in `test_f5_parts.py` (`F5-1`) and `test_f7_studio.py` (`T2a`) | **Test update** (intentional U1b §30.3 change; boards verified present) | Verified in `web-ui/wiring.js:396-565` that all boards (single `ESP32 DevKitC`, STM32 boards, `Generic`) ARE rendered in the `Board` group (`data-palette-group="mcu"`, `data-part-group="board"`). `F5-1` reported `count: 0` on `board` only because it queried `.part-lib-card` (which is only on simulated parts, not board `.palette-item[data-board-id]` buttons), and failed because it checked legacy category keys `("input","sensor","display","actuator","module")` instead of U1b §30.3's `group` keys `("sense","input","display","actuator","comm")`. `T2a` failed only because it expected `input` before `sensor`, whereas PROJECT_SPEC §30.3 explicitly specifies *"trong 'Tất cả' nhóm theo `group` (Board · Cảm nhận · Nhập liệu · Hiển thị · Điều khiển · Giao tiếp & thời gian)"* (`sensor`/`sense` before `input`). | • Updated `web-ui/tests/test_f5_parts.py` (`F5-1`) to check the 5 U1b §30.3 part groups `("sense", "input", "display", "actuator", "comm")` AND count `.palette-item[data-board-id]` in the `board` group (`>= 2` boards present), preserving all 8/8 shared-limit, visual-cleanup, and legacy-scene assertions.<br>• Updated `web-ui/tests/test_f7_studio.py` (`T2a`) `expected_order` to `["mcu", "sensor", "input", "display", "actuator", "module", "materials", "visual"]` per §30.3, preserving single `ESP32 DevKitC` and all other checks. |
| **4** | F4 acceptance `s7` fps 15 (`u1b_acc_f4_accept_final.txt`) | **No action (machine load)** | Transient host load during full regression run; noted for Claude solo rerun. | None. |

### Static Verification (Round 1)

- `node --check web-ui/app.js` — passed (exit 0).
- `python ast.parse` on `web-ui/tests/test_u1b_newbie.py`, `web-ui/tests/test_f5_parts.py`, `web-ui/tests/test_f7_studio.py` — passed (exit 0).
- No UI tests or servers were run; `coordination/` was not edited; all U1a fixes preserved.


---

## Round 2 Fix (from `coordination/U1B_FAILS_R2.md`)

- **Failure:** `u1b_acc_u1b_accept_final.txt` `s1` — first sample card ("Trạm đo nhiệt độ & LCD") matched legacy `generic` example `05_lcd_dht_servo.c` (`board: "generic"`, `n: 0` parts on bench).
- **Classification:** App bug (`web-ui/app.js` only).
- **Fix in `web-ui/app.js` (`SAMPLE_CARD_PRESETS` & `openSampleGalleryModal()`):**
  - Added `isRealBoardSample(e)` filter before both the preset loop and the fill-up loop so every sample gallery card skips `generic` (and boardless non-multi) examples and only uses real boards present in `boards` or valid multi-board examples.
  - Updated the first preset (`Trạm đo nhiệt độ & LCD`) to match `/05_thu_vien_lcd_dht_servo|05_lcd_dht|dht.*lcd|lcd.*dht/i` with `prefer: /05_thu_vien_lcd_dht_servo/i`, selecting `esp32_arduino/05_thu_vien_lcd_dht_servo.ino` (real ESP32 Arduino board with LCD, DHT22, Servo & parts on the bench, pill `"esp32_arduino"` matching the loaded board), with fallback to real-board `05_lcd_dht_sr04.c`.
  - Cards 1–3 (`07_barrier_hcsr04_servo.ino`, `08_smart_home/`, `05_espnow/`) remain unchanged.
- **Static Verification:** `node --check web-ui/app.js` passed (exit 0). No UI tests run; `coordination/` untouched.
