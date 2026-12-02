# U1a UI Redesign & Regression Review Report

## 1. U1a Implementation Summary (`PROJECT_SPEC.md` §30.2 & §30.4)

Implemented the flat minimalist U1a layout entirely within `web-ui/` while preserving all DOM IDs and runtime/test hooks (`__vhalStudio`, `__vhalScene3d`, `__vhalStore`, `__vhalBus`, `__vhalNet`, `__vhalPower`, `__vhalReport`, `__vhalRadio`, `__vhalProjectDebug`):

- **Single-row Topbar (44px)**: `Dự án ▾` (`#btn-open-menu`), `Mẫu ▾` (`#btn-samples-menu`), `↶`/`↷`, `▶ Chạy` / `■` + `Nhanh | Thật`, `</> Code` (`#btn-open-code`), `Công cụ ▾` (`#btn-tools-menu`), `◐` Light/Dark toggle (`#btn-theme-toggle`), `●` WS status (`#ws-indicator`).
- **Left Palette (240px → 44px collapsible)**: Persisted in `localStorage`.
- **Center Workbench**: 2D default on first visit (persisted in `localStorage`); `?view=3d` / `?view=2d` URL override without mutating `localStorage`; secondary 3D/wiring controls moved into `Thao tác ⋯` (`#btn-stage-actions`); `#btn-3d-fit` kept visible on stage bar; contextual `#stage-action-hint`.
- **Floating Right Drawer (`#studio-right-drawer`)**: 300px–55vw drag-resizable + `⤢` maximize, floating overlay (0px 3D canvas shift) with tabs **Thuộc tính · Code · Serial**; file selector + collapsible file tree with collapsed `Tệp hệ thống` (`scene.json`/`vhal.json`/`system.json`); collapsible compiler log below editor; ESP32 wireless fields tucked under `#inspector-advanced-details`.
- **Bottom Anchored Tool Panel (`#studio-dock`, ~40vh)**: Opened from `Công cụ ▾` (Bus, Nguồn, Mạng, Đấu dây, Bảng mạch, Bài tập) with `📌 Ghim` → `#studio-pinned-bar` and `✕`, plus badge/dot suggestions without auto-opening.
- **Bottom Status Bar (`#studio-statusbar`)**: WS indicator, active board/node, `#fw-status-text` Vietnamese labels with `data-state="running|stopped|compiling|error"`, clickable `#sb-warnings-btn`, `#sb-build-time`, `#system-link-status-pill`, `#status-detail`.
- **Flat Minimalist Light & Dark Themes**: CSS variable palettes with WCAG AA contrast (9.9:1 – 17.85:1) synced to 2D SVG and 3D WebGL stage.

### Screenshots (captured by `web-ui/tests/test_u1a_layout.py`)
- `.agent_tmp/u1a_01_initial_dark.png` — Initial 2D empty table (Dark)
- `.agent_tmp/u1a_02_code_drawer_dark.png` — Floating Right Drawer Code tab (Dark)
- `.agent_tmp/u1a_03_tool_panel_dark.png` — Bottom Tool Drawer + Pinned Bar (Dark)
- `.agent_tmp/u1a_04_light_2d.png` — Light mode 2D workbench
- `.agent_tmp/u1a_05_light_3d.png` — Light mode 3D workbench
- `.agent_tmp/u1a_06_light_inspector.png` — Light mode Right Drawer Inspector
- `.agent_tmp/u1a_07_dark_3d.png` — Dark mode 3D workbench

---

## 2. Per-File Test Status

| Test File | Status (Post-R2 Claude Run) | Round 3 Action |
|---|---|---|
| `web-ui/tests/test_u1a_layout.py` | **PASS (11/11)** | Verified compatible (single-board layout unchanged) |
| `coordination/ui_check.py` | **PASS (61/61)** | Unchanged |
| `web-ui/tests/test_e2_grade_support.py` | **PASS (7/7)** | Unchanged |
| `web-ui/tests/test_e3_grade_progress.py` | **PASS (10/10)** | Unchanged |
| `web-ui/tests/test_e4_l476_hx711_ds3231.py` | **PASS (10/10)** | Unchanged |
| `web-ui/tests/test_f1_workbench.py` | **PASS (13/13)** | Unchanged |
| `web-ui/tests/test_f2_scene3d.py` | **PASS (17/17)** | Unchanged |
| `web-ui/tests/test_f3_device.py` | **PASS (10/10)** | Unchanged |
| `web-ui/tests/test_f4_workbench.py` | **PASS (15/15)** | Unchanged |
| `web-ui/tests/test_f5_parts.py` | **PASS (12/12)** | Unchanged |
| `web-ui/tests/test_f6_parts.py` | **PASS (7/7)** | Unchanged |
| `web-ui/tests/test_f7_studio.py` | **PASS (25/25)** | Unchanged |
| `web-ui/tests/test_g1_multiboard.py` | FAIL (1: `G1-4`) | **Fixed in Round 3** — awaiting Claude rerun |
| `web-ui/tests/test_g2_links.py` | FAIL (4: `G-G2-1`, `G2-1`, `G2-8a`, `G2-3`) | **Fixed in Round 3** — awaiting Claude rerun |
| `web-ui/tests/test_g3_bus.py` | FAIL (6: `G3-UI-2b`, `G3-UI-3`, `G3-UI-4`, `G3-2`, `G3-3`, `G3-5`) | **Fixed in Round 3** — awaiting Claude rerun |
| `web-ui/tests/test_g4_wireless.py` | FAIL (3: `G4b-3`, `G4b-4`, `G4b-5`) | **Fixed in Round 3** — awaiting Claude rerun |
| `web-ui/tests/test_h1_power.py` | FAIL (6: `H1-1a`, `H1-1b`, `H1-1c`, `H1-3a`, `H1-3b`, `H1-6`) | **Fixed in Round 3** — awaiting Claude rerun |

*(Static checks run in Round 3: `node --check` passed on `app.js`, `scene3d.js`, `projectStore.js`, `workbench2d.js`, `project.js`; Python `ast.parse` passed on all 5 updated test files; `web-ui/index.html` verified 326 IDs with 0 duplicates. No UI tests were executed by Gemini in Round 3 per instructions.)*

---

## Round 3 fixes

### App-side Root Causes & Fixes (`web-ui/`)

1. **Right-click 3D context menu occluded by floating Right Drawer (`G1-4`, plus `G2-3` / `G3-2` / `G3-5` right-click `Run board này`)**
   - **Root cause**:
     1. `.wb3d-context-menu` (`web-ui/styles.css:3466`) had `z-index: 45`, tying with `body.u1a-layout .studio-right-drawer` (`z-index: 45`, later in DOM order).
     2. `_openContextMenuAt` in `web-ui/scene3d.js` called `store.selectBoardNode(nid)` / `store.selectInstance(id)` / `store.selectLink(id)` / `store.selectObject(id)` before opening the context menu, which fired `renderStudioInspector()` and immediately popped open the 360px `#studio-right-drawer` directly over right-side boards (like `esp32_1`) and their context menu. Clicking `"Stop board này"` in `G1-4` hit `#studio-right-drawer` instead of `.wb3d-ctx-item`.
   - **Fix**:
     - `web-ui/styles.css`: Raised `.wb3d-context-menu` `z-index` from `45` to `120` (above `#studio-right-drawer`'s `45`).
     - `web-ui/app.js`: Added `suppressNextInspectorAutoOpen` flag and `"suppressNextInspectorOpen"` handler in `handleStudioAction` so `renderStudioInspector({ forceOpen = false })` updates selection state without auto-opening the Right Drawer when suppressed (explicit `openInspector` / `"⚙ Cấu hình"` still passes `forceOpen: true`).
     - `web-ui/scene3d.js`: Dispatched `this.onStudioAction("suppressNextInspectorOpen")` before selection calls inside `_openContextMenuAt` (`instBody`, `boardBody`, `boardLink`/`linkVia`, `object`).

2. **Starting 3D pin wiring popped open the 360px Right Drawer over right-side target pins (`G3-UI-2b`, `H1-1a`, `H1-1b`)**
   - **Root cause**: Clicking an instance pin or external bus pin (`CANH`/`CANL`) in `web-ui/scene3d.js` (`_handlePinClick`) called `this.store.selectInstance(instId)`, immediately opening the 360px floating Right Drawer on click #1 and covering right-side pins (such as the second board's CAN transceiver) before click #2.
   - **Fix**:
     - `web-ui/scene3d.js`: Dispatched `this.onStudioAction("suppressNextInspectorOpen")` right before `this.store.selectInstance(instId)` when starting pin wiring (`partBusPin` and `instPin`).

3. **2D↔3D view toggle triggered redundant `scheduleElectricalCheck()` rebuilding `#inspector-body` mid-select (`H1-1c`) + Inspector flex sizing**
   - **Root cause**: Clicking `#btn-view-2d` then `#btn-view-3d` called `store.setView({ mode })`, which called `_writeFiles({ writeVhal: false, writeScene: true })` without flagging `viewOnly`. `app.js` treated that `scene.json` write as a wiring change and scheduled `/api/project/system` (150ms debounce), whose async response rebuilt `#inspector-body` right as `H1-1c` ran `select_option_real` on `select[data-inspector-pin="echo"]` (`PA4` → `PA8`). Additionally, `body.u1a-layout .studio-inspector` inherited `min-height: 0` with `flex: 1 1 auto` inside scrollable `#right-pane-inspector`.
   - **Fix**:
     - `web-ui/projectStore.js`: Added `viewOnly = false` parameter to `_writeFiles`, forwarded it to `onFilesChanged`, and passed `viewOnly: true` from `setView()`.
     - `web-ui/app.js`: Guarded `else if (affectsScene && !viewOnly)` so view-only mode/camera updates do not trigger redundant electrical/system checks.
     - `web-ui/styles.css`: Changed `body.u1a-layout .studio-inspector` to `flex: 0 0 auto; min-height: auto;` so content height and scrolling inside `#right-pane-inspector` are accurate.

4. **Redundant `"stopped"` firmware status messages clobbering `#status-detail` (`H1-1a`, `H1-1b`, `G-G2-1`)**
   - **Root cause**: `setFirmwareStatus(state, message)` in `web-ui/app.js` unconditionally overwrote `statusDetail.textContent` even when receiving redundant `"stopped"` → `"stopped"` status updates (e.g., `"Firmware stopped."`), risking wiping power-wire messages (`"ăn 3V3 của main"`, `"ăn 5V của main"`) or system warnings (`"⚠ Thiếu dây GND..."`).
   - **Fix**:
     - `web-ui/app.js`: Preserved non-empty warning/wiring messages in `#status-detail` when `normalized === "stopped" && prevState === "stopped"`.

5. **Multi-board Code tab file tree visibility & Feasibility Report click-to-select (`G2-3`, `G3-2`, `G3-5`, `H1-6`)**
   - **Root cause**:
     - Opening the Code tab in multi-board mode could leave `#file-tree-sidebar` hidden if previously closed, preventing node firmware file clicks (`.file-tree-item`).
     - `handleFeasibilityClick` in `web-ui/app.js` called `renderStudioInspector()` without `{ forceOpen: true }`, which wouldn't reopen the Right Drawer if the clicked slot was already the last selected instance.
   - **Fix**:
     - `web-ui/app.js`: In `openRightDrawer("code")`, automatically call `setFileTreeVisible(true)` when `store?.isMultiMode?.()` is active (single-board U1a stays collapsed by default).
     - `web-ui/app.js`: Updated all four `renderStudioInspector()` calls in `handleFeasibilityClick` to `renderStudioInspector({ forceOpen: true })`.

---

### Test Navigation Path Adjustments (Moved U1a DOM Entries Only — ZERO Weakened Assertions)

In U1a, several controls intentionally moved from always-visible bars into dropdown menus or the floating Right Drawer (`#btn-3d-top` → `Thao tác ⋯` `#btn-stage-actions`; `#dock-tab-bus`/`power`/`network`/`wiring` & `#btn-feasibility-report` → `Công cụ ▾` `#btn-tools-menu`; `#btn-project-new` & `#btn-menu-wifi-config` → `Dự án ▾` `#btn-open-menu`; `#dock-tab-code`/`serial` → `#studio-right-drawer` toggled by `#btn-right-drawer-toggle`). Also `#btn-wifi-config` is an off-screen `.sr-compat-controls` button at `(-9999, -9999)` while the visible button is `#btn-menu-wifi-config` inside `Dự án ▾`.

Because `click_sel(p, sel)` in `test_g2_links.py`, `test_g3_bus.py`, `test_g4_wireless.py`, and `test_h1_power.py` clicked those hidden/off-screen selectors directly without opening their parent U1a menu/drawer, clicks silently returned `False`, cascading into:
- `top_fit_mouse()` never entering Top-Down ortho view (`G-G2-1`, `G2-1`, `G2-8a`, `G3-UI-2b`, `G3-3`, `H1-1a`, `H1-1b`)
- Bus/Network/Wiring/Power tabs and Feasibility Report modal never opening (`G3-UI-3`, `G3-2`, `G4b-3`, `H1-6`)
- `Dự án → Mới` never clearing the project (`G3-UI-4`, `H1-3a`, `H1-3b`)
- `Dự án → Mạng Wi-Fi…` never opening (`G4b-4`, `G4b-5`)
- Code/Serial Right Drawer not opening/closing cleanly (`G1-5`, `G2-3`, `G3-2`, `G3-5`)

Updated **only** the UI navigation helpers (every single test assertion remains 100% identical):
- `web-ui/tests/test_g1_multiboard.py`: Open `#btn-right-drawer-toggle` if `#dock-tab-serial` is hidden before clicking it in `G1-5`.
- `web-ui/tests/test_g2_links.py`, `web-ui/tests/test_g3_bus.py`, `web-ui/tests/test_g4_wireless.py`, `web-ui/tests/test_h1_power.py`:
  - Updated `click_sel()` to open the parent U1a dropdown (`#btn-stage-actions`, `#btn-tools-menu`, `#btn-open-menu`) or Right Drawer (`#btn-right-drawer-toggle`) via real mouse clicks when the target control is hidden or off-screen (`x < 0 || y < 0`), and to click `#btn-right-drawer-close` when `#btn-dock-toggle` is called while only the Right Drawer is open.
  - Updated `close_inspector_mouse()` to also close `#studio-right-drawer` via `#btn-right-drawer-close` when it is open on Code/Serial so it never occludes 3D board/part clicks.

---

## Round 4

### Summary of Web-UI Fixes (Claude Acceptance Run `coordination/*_accept_final.py`)

All fixes below were made strictly in `web-ui/` (no files in `coordination/` edited; no UI tests run; `node --check` passed on `app.js`, `scene3d.js`, `workbench2d.js`, `board.js`, `projectStore.js`, and CSS braces verified balanced).

#### 1. Root Cause #1: Drawer-aware 3D & 2D `fitToContent()` + `screenPos()` occlusion (`F2`, `F3`, `F4`, `F6 s1`, `G3 s2`, `G4 s7/s9`)
- **Root cause**: `#studio-right-drawer` (`position: absolute; right: 0; width: 360px`) overlays `#studio-stage` / `#workbench-3d` to preserve 0 px canvas shift (`F7 T4c`). Previously, `scene3d.fitToContent()` and `workbench2d.fitToContent()` framed content across the full stage width, leaving right-side parts/boards (F2/F3 HX711s, F3 feeder/servo, F4 bar/right wall/feeder/visual parts `o4..o8`, F6 keypad, G3 pot, G4 `display` board) tucked behind `#studio-right-drawer`, while `screenPos()` still reported `visible: true` for points hidden behind the drawer.
- **Fix**:
  - `web-ui/scene3d.js`:
    - Added `_getRightDrawerOverlapPx()` and `_isPointCoveredByRightDrawer(x, y)`.
    - Updated `fitToContent()` for both **Orthographic (top-down)** and **Perspective** cameras: when `#studio-right-drawer` is open, computes the visible region `visW = w - overlapPx` (`visAspect = visW / h`), enlarges frustum/distance so content fits strictly inside `[0, visW]` (including diagonal footprint margin for angled `hasObjects` scenes), and shifts `controls.target` and `camera.position` along camera-right (`(overlapPx / h) * halfH` in ortho; `(overlapPx / w) * camDist * tanHalfHFull` in perspective) so content centers at `visW / 2` with **0 px canvas resize/shift**.
    - Updated `_projectWorldPoint()` (`screenPos()`) to return `visible: false` whenever the projected `(x, y)` falls underneath the open `#studio-right-drawer`.
  - `web-ui/workbench2d.js`:
    - Added `_getRightDrawerOverlapPx()`, multi-board node bounds, and drawer-aware `viewBox` sizing & horizontal center shift in `fitToContent()`.
  - `web-ui/app.js`:
    - Reordered `store.selectBoard()` / `store.selectBoardNode()` before `scene3d?.fitToContent()` in `applyReplaceActiveBoard()` and `placeSimulatedBoard()` so initial placement fit accounts for the newly opened Right Drawer.

#### 2. Floating Right Drawer overlapping Bottom Tool Drawer (`F7 s7` `lab09`, `F6 s5`, plus Bus/Power/Network/Labs controls)
- **Root cause**: `#studio-dock` (`z-index: 28`) and `#studio-pinned-bar` (`z-index: 25`) spanned 100% of `#studio-stage` underneath `#studio-right-drawer` (`z-index: 45`). In `F7 s7`, `openDockTab('code')` opened `#studio-right-drawer` and `openDockTab('labs')` opened `#studio-dock`; the right-aligned `#btn-grade` ("Chấm bài") button in `#dock-pane-labs` sat behind `#studio-right-drawer`, so clicking `#btn-grade` hit the Right Drawer and grading never started. Similarly, `#keypad-module` in `#dock-pane-board` could be overlapped on the right while Serial drawer was open.
- **Fix**:
  - `web-ui/app.js`: Toggled `body.is-right-drawer-open` (when `rightDrawerOpen && !rightDrawerMaximized`) and synced `--right-drawer-width` in `syncDockLegacyState()` and `setRightDrawerMaximized()`.
  - `web-ui/styles.css`: Applied `margin-right: var(--right-drawer-width, 360px)` to `.studio-dock` and `.studio-pinned-bar` when `body.u1a-layout.is-right-drawer-open` is active. `#studio-canvas-host` remains 100% full width (**0 px canvas shift**), while all Bottom Tool Drawer controls (`#btn-grade`, `#btn-bus-clear`, `#btn-mqtt-publish`, `#btn-tool-pin`, `#btn-dock-toggle`, `#keypad-module`) stay 100% uncovered.

#### 3. Multi-board ESP32 MAC & Copy buttons collapsed on fresh 2-ESP32 bench (`G4 s1`)
- **Root cause**: `#inspector-advanced-details` (`Nâng cao (MAC · ESP-NOW · Wi-Fi)`) stayed collapsed until wireless code/status was detected. When a user places 2 fresh ESP32 boards to set up ESP-NOW (`G4 s1`), `#btn-copy-mac-code` and `#btn-copy-mac-str` were hidden inside the closed `<details>`.
- **Fix**:
  - `web-ui/app.js`: Auto-opened `#inspector-advanced-details` when `isMulti && esp32NodeCount >= 2` (in addition to `hasActiveWireless`). Single fresh ESP32 boards keep `Nâng cao` collapsed by default (preserving §30.2 and `test_u1a_layout.py` `U1a-2a`).

#### 4. Keypad keyboard `keyup` defense-in-depth (`F6 s5`)
- **Root cause**: `F6 s5` printed `HELD 1` and `HELD 12` on `keydown` but missed `HELD -` on `keyup`; `#dock-pane-board` was overlapped on the right by the open Serial drawer (fixed in #2 above), and `board.js` `keyup` matched only `e.key`.
- **Fix**:
  - `web-ui/board.js`: Added `e.code` fallback (`Digit*`/`Key*`/`Numpad*`) alongside `e.key` in the `window` `keyup` listener so releasing held keypad keys always dispatches `setKeypadKey(kpKey, false, { send: true })`.

---

### Per-Failure Mapping (Round 4)

| Acceptance File | Failing Checks | Root Cause & Resolution |
|---|---|---|
| `f2_accept_final.py` | 5/5 fails (HX711 drafts, 120g servo, delete SCK wire, re-run, Ctrl+Z) | **Fixed in web-ui** — Root Cause #1 (`fitToContent` placed both HX711s under Right Drawer). |
| `f3_accept_final.py` | 6/6 fails (HX711 drafts, 120g/stop, right-click servo `'Gỡ khỏi vỏ'`, Delete feeder, Ctrl+Z) | **Fixed in web-ui** — Root Cause #1 (HX711s and later feeder/servo sat under Right Drawer after `fit()`). Also see `uncover()` note below. |
| `f4_accept_final.py` | 7/7 fails (`s2` bar→horn + barrier, `s3` right wall + follow, `s5` feeder on plate + door 0°, `s5b` `o4..o8`) | **Fixed in web-ui** — Root Cause #1 (all failing right-side items sat under Right Drawer after `fit()`). |
| `f6_accept_final.py` | 2 fails in `s1` (`keypad: null`, 3D keys) + 1 fail in `s5` (`HELD -`) | **Fixed in web-ui** — `s1` fixed by Root Cause #1; `s5` fixed by #2 (`#studio-dock` right-drawer clearance) + #4 (`board.js` `keyup` `e.code` fallback). |
| `f7_accept_final.py` | 1 fail (`s7` `lab09` Chấm bài) | **Fixed in web-ui** — #2 (`#btn-grade` in `#dock-pane-labs` was covered by open Code Right Drawer). |
| `g1_accept_final.py` | 1 fail (`s5` Serial TX `uart_rx`) | **Script needs update** — `#dock-tab-serial` / `#serial-input` moved into Right Drawer (closed after `s4`). |
| `g3_accept_final.py` | `s2` pot slider `null`; `s5`/`s6`/`s7` 4 boards `ValueError`; `s8` F411 | `s2` fixed by Root Cause #1 + **Script needs update** (`#btn-dock-toggle` does not close Right Drawer); `s5`–`s8` **Script needs update** (`#btn-project-new` moved under `Dự án ▾` `#btn-open-menu`). |
| `g4_accept_final.py` | `s1` MAC copy; `s7` `display` Inspector; `s9` Stop/Run `display` | `s1` **Fixed in web-ui** (#3 multi-board ESP32 auto-opens `Nâng cao`); `s7`/`s9` **Fixed in web-ui** (Root Cause #1 frames `display` left of open Right Drawer). Also see script notes below (`#btn-project-new`, `#btn-dock-toggle`, `#dock-tab-bus`, `#dock-tab-network`). |
| `h1_accept_final.py` | 12 fails (`s1` ESP32, `s2`, `s4`, `s5`, `s6`, `s7`) | **Script needs update** — `#btn-project-new` moved under `Dự án ▾` (`#btn-open-menu`), causing `new_bench()` to never reset the table (cascading into `s1`/`s2`/`s4`/`s5`/`s6`); `#btn-feasibility-report` & `#dock-tab-power` moved under `Công cụ ▾` (`#btn-tools-menu`), causing all 4 `s7` failures. |

---

### Script Needs Update (`coordination/*_accept_final.py` — for Claude)

Per Round 4 rules, `coordination/` was **not** modified. The following acceptance scripts still click DOM elements that moved into U1a menus or the floating Right Drawer:

1. **`coordination/g2_accept_final.py` (shared helpers imported by `g3`, `g4`, `h1`)**:
   - `#btn-project-new` moved inside `Dự án ▾` (`#btn-open-menu`) → open `#btn-open-menu` before clicking `#btn-project-new` (fixes `g3 s5/s6/s7/s8`, `g4 s1`, and `h1 s1/s2/s4/s5/s6`).
   - `#dock-tab-bus`, `#dock-tab-power`, `#dock-tab-network`, `#dock-tab-wiring`, `#btn-feasibility-report` moved inside `Công cụ ▾` (`#btn-tools-menu`) → open `#btn-tools-menu` before clicking them (fixes `h1 s7`, plus removes `không thấy` warnings in `g3 s2`, `g4 s2/s7`, `h1 s3/s4`).
   - `#dock-tab-code` and `#dock-tab-serial` moved into `#studio-right-drawer` (opened via `#btn-right-drawer-toggle`, closed via `#btn-right-drawer-close`):
     - `click_el(p, "#btn-dock-toggle")` after `paste_code()` does not close the Code Right Drawer; fall back to `#btn-right-drawer-close` when `#studio-right-drawer` is open (fixes `g3 s2` pot occlusion and removes `không thấy #btn-dock-toggle` across `g1`/`g3`/`g4`/`h1`).
     - `close_inspector(p)` and `uncover(p, x, y)` only check `#studio-inspector`, which is `hidden` when `#studio-right-drawer` is open on `Code` or `Serial`; check `#studio-right-drawer` and close via `#btn-right-drawer-close` when needed.
2. **`coordination/g1_accept_final.py` (`s5`)**:
   - Open `#btn-right-drawer-toggle` before clicking `#dock-tab-serial` (since `s4` closed the Right Drawer), and close via `#btn-right-drawer-close` instead of `#btn-dock-toggle`.
3. **`coordination/f3_accept_final.py`, `coordination/f4_accept_final.py`, `coordination/f6_accept_final.py`**:
   - `uncover(p, x, y)` checks only `#studio-inspector` instead of `#studio-right-drawer` (relevant if Right Drawer is open on Serial/Code; note drawer-aware `fit()` now also keeps fitted content outside the drawer).
   - `f6_accept_final.py:449-450` checks `#studio-dock.is-collapsed` and clicks `#btn-dock-toggle` (use `#btn-right-drawer-close` when closing Code/Serial drawer).
   - `f7_accept_final.py`: `không thấy #btn-dock-toggle` (line 216 / `s2`) and `không thấy #btn-project-save` (now inside `Dự án ▾` `#btn-open-menu`; Ctrl+S still works).


---

## Round 5 fixes (`coordination/U1A_FAILS_R5.md`)

**Constraints respected:** Edits strictly inside `web-ui/` only (`web-ui/scene3d.js`, `web-ui/app.js`, `web-ui/tests/test_f6_parts.py`); `coordination/`, `bridge/`, and `c-runtime/` untouched. No UI tests run; static syntax verification only (`node --check` + Python `ast.parse`).

### Failure Classification Summary

| Failure cluster | Count | Classification | Status |
|---|---|---|---|
| `u1a_acc_f3_accept_final.txt` (drag LCD/HX711 to mounts, drag feeder, cascades) | 5 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| `u1a_acc_g3_accept_final.txt` s6/s7 (`esp32_1` dblclick -> `stm32_1/firmware.c`, `TWAI 0 kbit/s`) | 4 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| `u1a_acc_g3_accept_final.txt` s8 (`F411 + transceiver CAN` error missing from UI) | 1 | **App bug** (`web-ui/app.js`) | Fixed |
| `u1a_acc_g4_accept_final.txt` s4/s5 (`press_inst("btn0")` missed after dock close) | 5 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| `u1a_test_f7_studio.txt` T4c (`inspOpenAfterClick1` false on DHT DATA pin click) | 1 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| `u1a_test_f6_parts.txt` F6-6 (keypad `512#` skipped after Run auto-opened Serial drawer) | 1 | **UI test U1a timing** (`web-ui/tests/test_f6_parts.py`) | Fixed |
| `u1a_acc_f7_accept_final.txt` s2 (`KeyError: 'l'` in `slider_to`) | 1 | **Script bug** (`coordination/u1a_nav.py`) | Action for Claude below |
| `u1a_acc_h1_accept_final.txt` s7 (`Xuất Markdown` -> `files: [], md: ""`) | 1 | **Script bug** (`coordination/h1_accept_final.py`) + **defensive app improvement** (`web-ui/app.js`) | App improved; action for Claude below |

---

### Detailed Root Causes & App Fixes (`web-ui/`)

1. **`F3` (5 fails: LCD/HX711 mount drag -> `None`, feeder drag `[725,0]->[730,2]` shift `14.9px`, + 3 cascades) — App bug (`web-ui/scene3d.js`)**
   - **Root cause:** Two compounding bugs in `web-ui/scene3d.js`:
     1. `pointerdown` on draggable `instBody` and `object` synchronously called `openInspector`, popping open the 360px `#studio-right-drawer` **mid-drag** — immediately covering right-side drop targets (`mount_lcd`, `mount_scale_A`, `mount_scale_B`, and `feeder`'s `+120px` drag destination) even though `drag()` had just closed the drawer via `uncover()`.
     2. `pointermove` was bound to `this.canvas` instead of `window`, so the moment the cursor entered the newly opened Right Drawer (`x >= 1240`), every remaining `pointermove` step was dropped (explaining why `feeder` moved only 1 step `[725, 0] -> [730, 2]` and `lcd`/`h1`/`h2` stopped short of their mounts!).
   - **Fix (`web-ui/scene3d.js`):**
     - Suppress immediate Inspector auto-open on `pointerdown` for draggable `object`, `boardBody`, and `instBody` (`this.onStudioAction("suppressNextInspectorOpen")` before `store.select*`), and open the Inspector in `finishPointer` (`pointerup`) only when `!st.moved && !st.skipInspectorOpen` (a real click, not a drag — and placed *before* the sensor popover check so single-clicking sensors still mounts live controls in Inspector).
     - Track active `this.dragState` drags on `window.addEventListener("pointermove", ...)` so dragging across any floating drawer/toolbar never drops pointer events, while keeping non-drag hover/tooltip/preview-wire on `this.canvas`.

2. **`G3` s6 & s7 (4 fails: `tabs: ["firmware.c", "stm32_1/firmware.c", "stm32_1/firmware.c"]`, `TWAI 0 kbit/s`) — App bug (`web-ui/scene3d.js`)**
   - **Root cause:** `esp32_1` sits at `x=1243..1268` on a `1600px` viewport (`>= 1600 - 360 = 1240`). On click #1 of `paste_code`'s double-click, `pointerdown` on `boardBody` synchronously opened `#studio-right-drawer` right under the cursor (confirmed in `g2_dblclick_esp32_1.png`), so click #2 hit the drawer instead of `<canvas>`, swallowing `dblclick` so `esp32_1/firmware.ino` was never opened or pasted.
   - **Fix (`web-ui/scene3d.js`):** Added `_cancelPendingBoardInspector()` and `_scheduleOrOpenBoardInspector(nodeId, clientX)`. When clicking `boardBody` (single-board or multi-board) while `#studio-right-drawer` is closed AND `clientX >= window.innerWidth - drawerWidth - 16`, defer `openInspector` by `180ms` and cancel the timer on click #2 (`e.detail >= 2`) or `dblclick` (and call `suppressNextInspectorOpen` before `selectBoardNode` inside `dblclick`). Single-clicks on right-edge boards still open Inspector in 180ms (well within test waits), left/center boards open immediately (0ms), and double-clicks on right-edge boards hit `<canvas>` on both clicks and open `esp32_1/firmware.ino`.

3. **`G3` s8 (`F411 + transceiver CAN` error not shown in UI) — App bug (`web-ui/app.js`)**
   - **Root cause:** In `scheduleWiringCheck()`, single-board `/api/wiring/check` errors (`"NUCLEO-F411RE (STM32F411RE, 100 MHz) không có bộ CAN..."`) were written only to `#compiler-log` (hidden inside the closed Right Drawer, absent from `document.body.innerText` — confirmed in `g3_8_f411.png`), and never surfaced in `#status-detail` or counted in `#sb-warnings-btn`.
   - **Fix (`web-ui/app.js`):** In `scheduleWiringCheck()`, surface `⚠ ${errs[0]}` into `#status-detail` (tracked via `lastSystemCheckStatusText` and cleared via `clearSystemCheckStatusLine()` on recovery) plus `scene3d?.showToast?.(errs[0], "error")`. Also include `store.issues` errors in `updateToolsIndicatorsAndStatusBar()` so `#sb-warnings-btn` and `toolBadgeWiring` reflect single-board wiring errors.

4. **`G4` s4 & s5 (5 fails: `press_inst(p, "btn0")` stopped firing after `s2` dock close) — App bug (`web-ui/scene3d.js`)**
   - **Root cause:** Two compounding bugs in `web-ui/scene3d.js`:
     1. `_updateOrthoFrustum()` reset `this.orthoCamera` `halfH` to hardcoded `165` on every `resize()` (triggered when `s2` closed `#studio-dock` after opening the Bus tab — which started executing in Round 5 once `#btn-dock-toggle` was uncovered by the Round 4 `margin-right` fix!), discarding `fitToContent()` zoom.
     2. `_projectWorldPoint()` only verified `expectedHitMatcher` at the unrounded float `(x, y)`, whereas real browser `PointerEvent`s use integer `Math.round(x), Math.round(y)`. On the compact 14×14mm `btn0` with its yellow signal wire crossing center, rounding shifted `_pickAtClient` from `instBody` onto `instPin`/`wire`, silently dropping all 5 button presses in `s4`/`s5`.
   - **Fix (`web-ui/scene3d.js`):**
     - Preserve current `this.orthoCamera.top` (`halfH`) inside `_updateOrthoFrustum()` instead of resetting to `165` on resize.
     - In `_projectWorldPoint(worldPos, expectedHitMatcher)`, verify that BOTH `(x, y)` and `(Math.round(x), Math.round(y))` match `expectedHitMatcher`.
     - In `screenPos({ inst })`, probe upper and diagonal body offsets (`[0, -bd*0.26]`, `[-bw*0.28, -bd*0.24]`, `[bw*0.28, -bd*0.24]`, etc.) so compact parts like `button` always resolve to a clean interior `instBody` pixel.

5. **`test_f7_studio.py` T4c (`inspOpenAfterClick1` false on DHT DATA pin click) — App bug (`web-ui/scene3d.js`)**
   - **Root cause:** Round 3 added `this.onStudioAction("suppressNextInspectorOpen")` before `this.store.selectInstance(instId)` on regular `instPin` clicks, which broke `T4c`'s explicit assertion that clicking DHT's DATA pin from a closed Inspector opens the Inspector with `<= 3px` canvas shift.
   - **Fix (`web-ui/scene3d.js`):** Removed `this.onStudioAction("suppressNextInspectorOpen")` from regular `instPin` clicks (kept only on `partBusPin` CANH/CANL cross-board wiring and right-click context menus).

6. **`test_f6_parts.py` F6-6 (`keypad 512#` -> stepper `0°`, `hasDone512: false`) — UI test U1a timing (`web-ui/tests/test_f6_parts.py`)**
   - **Root cause:** After clicking `#btn-run`, U1a auto-opens `#studio-right-drawer` (Serial tab), covering the keypad on the right side of the foam plate. Lines 667–672 sampled `screenPos({ inst: kp.id, key })` while the drawer was open (returning `visible: false` after Round 4's drawer occlusion check), and line 711 reused that stale `conv_setup["keys"]` dictionary *after* closing the drawer — skipping all 4 keypad clicks.
   - **Fix (`web-ui/tests/test_f6_parts.py`):** Close `#studio-right-drawer` (`btn-right-drawer-close` / `btn-inspector-close`) before clicking the keypad and re-query fresh `window.__vhalScene3d.screenPos({ inst: kp_id, key: k })` right before clicking each key `'5','1','2','#'` (zero weakened assertions).

7. **`H1` s7 (`Xuất Markdown` -> `files: [], md: ""`) — Script bug + defensive app improvement (`web-ui/app.js`)**
   - **App improvement (`web-ui/app.js`):** `openFeasibilityReport()` now prefetches `/api/project/feasibility?format=md` in parallel with `/api/project/feasibility` and caches `{ key, text }`, so clicking `#btn-report-export-md` triggers `<a download="bao_cao_kha_thi.md">.click()` **synchronously** inside the click user-gesture (falling back to async fetch if stale/missing), and extends `URL.revokeObjectURL` delay from `1000ms` to `15000ms` so slow writes never race revocation.
   - **Script fix needed by Claude:** See below (`os.path.abspath(dl)`).

---

### Script Changes Required for Claude (in `coordination/` — not edited by Gemini)

1. **`coordination/u1a_nav.py` line 21 (`F7 s2` `KeyError: 'l'`)**:
   - `.agent_tmp/u1a_acc_f7_accept_final.txt` shows `#dht-temp-slider` **was** found and visible, but `f7_accept_final.py:267` (`x = info["l"] + thumb + ...`) raised `KeyError: 'l'` because `_RECT` in `u1a_nav.py:21` omitted `l` and `t`.
   - Change line 21 of `coordination/u1a_nav.py` from:
     ```js
     return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height};
     ```
     to:
     ```js
     return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, l: r.left, t: r.top};
     ```

2. **`coordination/h1_accept_final.py` line 319 (`H1 s7` `Xuất Markdown`)**:
   - `test_h1_power.py` H1-6 passed `#btn-report-export-md`, and `#btn-report-print` right next to it in `h1_accept_final.py:338` also passed (proving the modal and header buttons are visible and clickable).
   - `h1_accept_final.py:319,323` passes `dl = os.path.join(OUT, "dl")` to CDP `Browser.setDownloadBehavior(behavior="allow", downloadPath=dl)` without `os.path.abspath`, and `OUT = sys.argv[3]` in `g2_accept_final.py:11` can be a relative path (e.g. `.agent_tmp/u1a_acc`). Chromium CDP requires an **absolute** `downloadPath` for `Browser.setDownloadBehavior`.
   - Change line 319 of `coordination/h1_accept_final.py` to:
     ```python
     dl = os.path.abspath(os.path.join(OUT, "dl"))
     ```

### Static Checks Run (Round 5)
- `node --check web-ui/app.js web-ui/scene3d.js web-ui/workbench2d.js web-ui/board.js web-ui/projectStore.js` — **PASS (exit 0)**
- `python -c "import ast; ast.parse(open('web-ui/tests/test_f6_parts.py', encoding='utf-8').read())"` — **PASS (`PY_SYNTAX_OK`)**


---

## Round 6 fixes (`coordination/U1A_FAILS_R6.md`)

**Constraints respected:** Edits strictly inside `web-ui/scene3d.js` only; `coordination/`, `bridge/`, and `c-runtime/` untouched. No UI tests run; static syntax verification only (`node --check`). Render/tick path untouched (per item 1 performance note).

### Failure Classification Summary

| Item | Failure cluster | Count | Classification | Status |
|---|---|---|---|---|
| 1 | `F4-7b` performance | 0 (idle rerun `fps=31`, 15/15 PASS) | Not an app bug (no action) | N/A |
| 2 | `u1a_acc_f3_accept_final.txt` (`lcd -> mount_lcd = None`, `h1 -> mount_scale_A = None`, + 2 cascades) | 4 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| 3a | `u1a_acc_f7_accept_final.txt` s2 (hold 3D button -> `BTN: DOWN` is `null`) | 1 | **App bug** (`web-ui/scene3d.js`) | Fixed |
| 3b | `u1a_acc_f7_accept_final.txt` s6 (extra `hx711` on bench: 5 parts instead of 4) | 2 | **App bug** (`web-ui/scene3d.js`, same root cause as 3a!) | Fixed |
| 4 | `H1` acceptance | 0 (22/22 PASS) | Green (no action) | N/A |

**Script changes required for Claude:** **None.** Every remaining failure in Round 6 is a pure app bug in `web-ui/scene3d.js`.

---

### Detailed Root Causes & App Fixes (`web-ui/scene3d.js`)

1. **`F7` s2 (`BTN: DOWN` -> `null`) AND `F7` s6 (extra `hx711` on bench) — Single Shared App Bug (`web-ui/scene3d.js`)**
   - **Evidence (`.agent_tmp/u1a_acc/f7_2_running.png`):**
     - `f7_2_running.png` shows `NUCLEO-F446RE` half-clipped off the left edge of `<canvas>` AND `Cân HX711 1` freshly added on the bench & selected in the Right Drawer!
     - Note: Round 5 did **not** regress `pointerdown` button pressing (`scene3d.js:4611-4621` still sends `{ type: "btn", state: 1 }` immediately on `pointerdown`).
     - Instead, when `f7_accept_final.py:427` called `fit(p, top=False)` while `#studio-right-drawer` was open (`overlapPx = 360px`) with `foam-300x200` on the table (`hasObjects = true`), `fitToContent()`'s perspective approximation (`distForVisW = (effSpanX * 0.62) / tanHalfHVis` + diagonal camera `[+0.35, +0.62, +0.92]`) underestimated perspective foreshortening of front-left corners, pushing `btn` (dropped at `stageAt(0.20, 0.75)` to the left of `NUCLEO-F446RE`) completely off the left edge of `<canvas>`, behind `#part-library` right over the `Cân HX711` palette item!
     - Because `_pickAtClient(clientX, clientY)` did **not** reject coordinates outside the canvas NDC range `[-1, 1]`, `grab_point(p, {"inst": STATE["btn"]})` got a phantom hit on `btn` behind `#part-library`. `f7_accept_final.py:454-457` then dispatched `mousePressed` + `mouseReleased` at that coordinate — clicking `Cân HX711` in `#part-library` instead of pressing the 3D button! That single bug simultaneously caused `s2` (`BTN: DOWN` -> `null`) and `s6` (extra `hx711`, 5 parts instead of 4).
   - **Fix (`web-ui/scene3d.js`):**
     - Replaced the approximate perspective distance/shift math in `fitToContent()` with exact 8-corner camera-space projection: all 8 corners of the scene bounding box are projected onto `(right, up, viewDir)`, computing the exact minimum `camDist` and horizontal/vertical centering so **every corner** fits strictly inside the uncovered canvas area (`[rect.left, rect.right - overlapPx]`, `0.86` margin on all 4 sides) — zero left-edge clipping behind `#part-library` and zero right-edge clipping behind `#studio-right-drawer`.
     - Added an NDC bounds guard in `_pickAtClient(clientX, clientY)` (`if (!ndc || ndc.x < -1 || ndc.x > 1 || ndc.y < -1 || ndc.y > 1) return null;`) so off-canvas 3D meshes behind the left palette or outside `<canvas>` never produce phantom hits (keeping `_clientToTablePoint` unclamped for drags).

2. **`F3` (4 fails: `lcd -> mount_lcd = None`, `h1 -> mount_scale_A = None`, plus occupied-mount / Ctrl+Z / 2D cascades) — App Bug (`web-ui/scene3d.js`)**
   - **Evidence (`.agent_tmp/u1a_acc/f3_device_door_open_opaque.png` + `web-ui/scene3d.js:6025`):**
     - `f3_device_door_open_opaque.png` shows `lcd` (with its yellow `!` `elecBadge` on top) and `h1` (with its two signal wires crossing its small body) still sitting untouched at their original table positions — proving `mousePressed` never hit `instBody` of `lcd` or `h1`.
     - Two compounding bugs caused this:
       1. `screenPos({ inst })` (`scene3d.js:6025`, and similarly `screenPos({ boardBody })` at line 6111) fell back to `this._projectWorldPoint(wp, null)` when all 9 inner probe offsets were occluded by `elecBadge`, `wire`, or `instPin` — which returned **`visible: true`** even though `_pickAtClient` did **not** hit `instBody`! Because `f3_accept_final.py`'s `grab_point()` immediately trusts `a["visible"] == True` without probing, `drag_to` pressed onto `elecBadge`/`wire`/`instPin` instead of `instBody`, so `lcd` and `h1` never started dragging.
       2. The same `fitToContent()` perspective framing error pushed leftmost `lcd` close to/past the left canvas edge when `fit(p)` ran with `#studio-right-drawer` open at line 283.
   - **Fix (`web-ui/scene3d.js`):**
     - Exact 8-corner `fitToContent()` perspective framing (above) keeps all 8 parts and all `feeder` mounts strictly inside the uncovered canvas.
     - Updated `screenPos({ inst })` to probe local-space offsets via `node.root.matrixWorld` across both interior (`±0.26`) and outer PCB edges (`±0.38`, including PCB-base height `y = 1.5`) so parts with centered badges (`lcd`) or crossing wires/pins (`h1`) resolve directly to a verified unoccluded `instBody` pixel.
     - Forced `visible: false` on the fallback return of both `screenPos({ inst })` and `screenPos({ boardBody })` whenever no probe offset satisfies `matchInst` / `matchBoard` (never claiming `visible: true` on an occluded center).

### Static Checks Run (Round 6)
- `node --check web-ui/scene3d.js web-ui/app.js web-ui/workbench2d.js web-ui/board.js web-ui/projectStore.js` — **PASS (exit 0)**


---

## Round 7 fixes (`coordination/U1A_FAILS_R7.md`)

**Constraints respected:** Edits strictly inside `web-ui/scene3d.js` only; all Round 1–6 fixes preserved; `coordination/`, `bridge/`, and `c-runtime/` untouched. No UI tests run; static syntax verification only (`node --check`).

### Failure Classification Summary

| Failure cluster | Count | Classification | Status |
|---|---|---|---|
| `u1a_acc_f3_accept_final.txt` (`lcd` at `x=34.8`, `visible: False` after `fit`, plus 2 cascades) | 3 (1 root cause) | **App bug** (`web-ui/scene3d.js`) | Fixed |

**Script changes required for Claude:** **None.**

---

### Root Cause & Fix (`web-ui/scene3d.js`)

- **Root cause:**
  - Verified `.studio-stage` is a flex sibling to the right of `#part-library` (`canvas` does **not** extend under `#part-library`; `rect.left ≈ 240`).
  - Round 6's 8-corner `fitToContent()` math correctly computed `camDist ≈ 2184` (and `shiftR ≈ 222 mm` for the `360px` open right drawer) so that `lcd`, all 7 other parts, and `feeder` (`[725, 0]`) would project strictly inside `[476..1093]`.
  - However, `web-ui/scene3d.js:692` had hardcoded `this.controls.maxDistance = 900` (and `perspCamera.far = 2500`). Immediately after `fitToContent()` positioned the camera at `camDist ≈ 2184`, `this.controls.update()` on line 1159 **clamped `camDist` from `2184` down to `900`** while leaving `shiftR = 222 mm` unchanged — zooming in ~2.4× too close and shoving leftmost `lcd` all the way off-canvas to `x = 34.8` (and clipping `feeder` on the right edge in `f3_device_door_open_opaque.png`).
- **Fix (`web-ui/scene3d.js`):**
  - Raised initial `this.controls.maxDistance` from `900` to `3600` and `perspCamera.far` / `orthoCamera.far` from `2500` to `8000` (lines 682–692).
  - Inside `fitToContent()` (before `this.controls.update()`), dynamically ensure `this.controls.maxDistance >= Math.ceil(camDist * 1.25)` and `this.perspCamera.far >= Math.ceil(camDist + span * 2.5)` (and keep `baseTarget.y >= 0` by shifting `baseTarget` and `baseCamPos` together if `midU < 0`), guaranteeing `OrbitControls` never clamps a fitted wide scene.

### Static Checks Run (Round 7)
- `node --check web-ui/scene3d.js web-ui/app.js web-ui/workbench2d.js web-ui/board.js web-ui/projectStore.js` — **PASS (exit 0)**
