# Phase H2 Implementation Report — Cấu hình chân & ngoại vi kiểu CubeMX (`web-ui/`)

## 1. Scope & Constraints
- Implemented Phase H2 UI (`PROJECT_SPEC.md` §29.5 & §29.7, `coordination/BRIEF_H2_GEMINI.md`) strictly inside `web-ui/`.
- Did **not** modify `coordination/`, `bridge/`, `c-runtime/`, or `PROJECT_SPEC.md`.
- Code-only delivery: did **not** launch UI tests, headless Chrome, or uvicorn servers. Performed static syntax and DOM/selector verification only.
- Preserved all existing F1–F7, G1–G4, H1, U1a, and U1b behaviours and regression contracts (including `10_h1_power_demo` warning count on `U1a-4` and `05_cubemx_uart_adc_dma` 0-issue `.ioc` reporting).

---

## 2. Files Created & Modified

| File | Action | Summary |
|---|---|---|
| `web-ui/config.js` | Created | Standalone `VhalConfigController` implementing Pin Map, `pin_choices` menu, `pinout.json` creation prompt & editing, Clock tree form, Peripherals form, 3-column Compare table, Issues list with `file:line` jump & `"Dùng <alt.pin>"` button, Codegen preview/apply modal, WS `config_status` ingestion, and `window.__vhalConfig` hook API. |
| `web-ui/projectStore.js` | Modified | Extended `_commitCommand` / `undo()` / `redo()` with `affectsFiles: true` snapshot support and added `commitFileChanges(label, mutator, { targetNodeId })` for atomic Undo/Redo of `pinout.json` and generated code files without disturbing `vhal.json`/`scene.json`/`system.json`. |
| `web-ui/index.html` | Modified | Added `#dock-tab-config` (`🧩 Cấu hình` + `#tool-badge-config`) inside `#tools-menu-dropdown` next to `#dock-tab-power`; added `#dock-pane-config` inside `#studio-dock-content`; added `#pinout-create-modal` and `#config-codegen-modal`; loaded `config.js?v=h2` before `app.js?v=h2`. |
| `web-ui/styles.css` | Modified | Added full H2 styles for toolbar, subtabs, pin map grid, 8 color-coded pin function badges, conflict/mismatch borders, pin editor, clock tree over-limit red highlights (`.config-clock-box.is-over`), peripheral cards, 3-column compare table, issue cards, modals, and `.wb2d-config-badge` across U1 Dark & Light themes with zero horizontal overflow at 1366×768. |
| `web-ui/app.js` | Modified | Registered `config` in `TOOL_META`; added `openFileAtLine()` and `buildConfigFilesPayload()` (avoiding synthetic default board wiring that would create false `wired_mode` warnings on `.ioc` projects); instantiated `VhalConfigController`; wired WS `config_status`, code editor input, store changes, board/example loads, Run/Stop lifecycle, Ctrl+K `"Cấu hình chân/clock"`, topbar/statusbar indicators, `handleStudioSceneAction("openConfig")`, H1 Feasibility Report read-only `#report-config-section`, and `window.__vhalConfig`. |
| `web-ui/scene3d.js` | Modified | Added distinct 3D board `"Cấu hình"` sprite badge (`makeConfigBadgeSprite`, indigo/purple pill with red/amber border at `(0, T + 9.5, -H * 0.40)`, clear of H1 electrical badges, radio, and Wi-Fi badges), raycast hit handling (`hitKind: "configBadge"`), hover tooltip, click → `onStudioAction("openConfig")`, and `screenPos({ node?, configBadge: true })`. |
| `web-ui/workbench2d.js` | Modified | Added `setConfigStatusMap()` and clickable SVG pill `.wb2d-config-badge` on 2D boards (top-center, distinct from H1 electrical badges) that opens the Config tool panel for that board. |
| `web-ui/tests/test_h2_config.py` | Created | Real-CDP acceptance suite (`H2-1`..`H2-8`) with `.agent_tmp/TEST_LOCK` 900s safety timeout, per-check `try/except`, and `SUMMARY: n/m passed`. |

---

## 3. Requirement Mapping (§29.5 & §29.7)

1. **U1 Layout Integration:**
   - `#dock-tab-config` (`🧩 Cấu hình`) placed in `Công cụ ▾` right after `#dock-tab-power`; opens bottom tool panel `#dock-pane-config` inside `#studio-dock` and supports pinning (`#btn-tool-pin` → `#studio-pinned-bar`).
   - Command Palette (`Ctrl+K`) includes `"Cấu hình chân/clock"` (`cau hinh pinout clock cubemx chan ngoai vi config`).
   - Topbar `Công cụ ▾` dot & badge (`#tool-badge-config`) reflect config errors/warnings without ever auto-opening the panel. Verified `10_h1_power_demo` produces 0 config issues so `U1a-4` remains unaffected.
2. **Pin Map & `pin_choices` Menu:**
   - Built dynamically from `boards.json` `layout` (`CN7`/`CN6`/`CN8`/`CN5`/`CN9`/`CN10` for Nucleo, `TOP`/`BOTTOM` for Blue Pill, `J2`/`J3` for ESP32) and `pins`, color-coded across 8 functions (`OUT`, `IN`, `EXTI`, `ADC`, `PWM`, `UART`, `I2C`, `CAN`) with legend, label display, and red/yellow borders for conflicts/mismatches.
   - Clicking a pin fetches `GET /api/project/pin_choices?board=<id>` (cached per board), lists valid functions/signals, renders invalid choices gray & `disabled` with Vietnamese `why`, and edits `label`, `pull`, EXTI `edge`, `level`, and `od`.
   - First edit on a project without `pinout.json` shows `#pinout-create-modal` (`"Tạo pinout.json từ cấu hình hiện tại (code/.ioc)?"`) cloning the full current config into `pinout.json` (or `<nodeDir>/pinout.json` in multi-board mode) via `store.commitFileChanges(...)` for atomic Undo/Redo.
3. **Clock & Peripherals Forms:**
   - STM32 supports quick `"SYSCLK muốn có (MHz)"` (`#cfg-clock-sysclk-mhz` + `#btn-cfg-clock-apply-mhz`) as well as detailed source/PLL M/N/P and AHB/APB1/APB2 dividers; ESP32 supports 80/160/240 MHz.
   - Calls `POST /api/project/clock_tree` and highlights over-limit clocks in red (`.config-clock-box.is-over`) with error messages and fixes.
   - Peripherals subtab renders forms for used UART (`baud/bits/parity/stop`), I2C (`100/400 kHz`), TIM (`PSC/ARR` with live computed Hz), and ADC (`bits`), plus a one-click `+ Bật USART2/USART1/UART0 (115200 baud)` helper for console/VCP UARTs.
4. **3-Column Compare Table (`Cấu hình | Code | Đo khi chạy`):**
   - Compares Clock, Peripherals, and Pins side by side; highlights mismatched cells; shows `"tính lúc chạy"` for non-constant values, `"chỉ có ở Mô phỏng nhanh"` when running in real-firmware emulator mode, and `"đo ở lần chạy trước"` after Stop.
5. **Issues List & Code Jump / Alt-Pin Fix:**
   - Expandable `"Vì sao / Cách sửa"` per issue; clicking opens the file at exact `file:line` in Right Drawer Code tab (`openFileAtLine` + `window.__vhalConfigLastJump`).
   - Issues with `alt` suggestions render `"Dùng <alt.pin>"` buttons (`data-config-alt-pin`) that update `pinout.json` only (leaving user C/C++ code untouched) with atomic Undo/Redo.
6. **Codegen Preview & Insert (`⚙ Sinh code`):**
   - Calls `POST /api/project/config/codegen` for the selected node, previews generated files in `#config-codegen-modal` (displaying backend validation errors cleanly on HTTP 400), and inserts into `projectFiles` on `"Chèn vào dự án"` with atomic Undo/Redo (preserving HAL `USER CODE BEGIN/END` and Arduino `// VHAL CONFIG BEGIN/END` via backend codegen).
7. **Scene Board Badges & Feasibility Report:**
   - 3D (`scene3d.js`) and 2D (`workbench2d.js`) show a distinct `"⚙ Cấu hình (N)"` badge on boards with config issues; clicking opens the Cấu hình tool panel for that board.
   - H1 Feasibility Report modal appends a read-only `#report-config-section` (`"Cấu hình chân / clock"`) without altering H1's verdict/counts/items/markdown contract.
8. **Hooks (`window.__vhalConfig`):**
   - Exposes `{ report(node), choices(pin, board), select(pin, node), pinout(node), refresh() }`.

---

## 4. Static Verification Performed
- `node --check web-ui/projectStore.js web-ui/config.js web-ui/app.js web-ui/scene3d.js web-ui/workbench2d.js`: **PASS (exit 0)**
- `python ast.parse` on `web-ui/tests/test_h2_config.py`: **PASS (`AST OK`)**
- DOM ID integrity check (`config.js` `getElementById` vs `index.html`): **22/22 present, 0 missing**
- Test selector integrity check (`test_h2_config.py` IDs vs `index.html` + `config.js` + `app.js`): **35/35 present, 0 missing**
- Backend schema cross-checks (`bridge.projects.config_report` on `05_cubemx_uart_adc_dma`, `10_h1_power_demo`, `12_h2_pins`, and empty `nucleo_f446re`):
  - Caught and prevented a subtle regression where synthesizing default `boards.json` wiring into `vhal.json` would have caused a spurious `wired_mode` warning on `PA4` for `05_cubemx_uart_adc_dma`; solved via `buildConfigFilesPayload()` passing board-only `{ board }` fallback only when no `.ioc`/`pinout.json`/`vhal.json` exists.

---

## Round 1 Fixes (`coordination/H2_FAILS_GEMINI_R1.md`)

Baseline from Claude's run: `ui_check` 61/61, `U1b` 10/10, `U1a` 11/11, `H1` 12/12, `G3` 27/27, `G4` 9/9 (all green); `test_h2_config.py` 4/8 (`H2-4`, `H2-5`, `H2-7`, `H2-8` passed; `H2-1`, `H2-2`, `H2-3`, `H2-6` failed).

### Item Classification & Fixes

1. **H2-1 (`Sample not found in menu: 05_cubemx_uart_adc_dma`) — Test bug**
   - **Cause:** `web-ui/app.js` already calls `renderSamplesMenu()` immediately after `/api/examples` resolves (`loadBoardsAndExamples()`). However, `open_sample_mouse()` in `web-ui/tests/test_h2_config.py` opened `#btn-samples-menu` before `/api/examples` finished, saw `FALLBACK_EXAMPLES` (`length > 0`), and immediately failed when `05_cubemx_uart_adc_dma` was not yet in the list.
   - **Fix (`web-ui/tests/test_h2_config.py`):** Updated `open_sample_mouse()` to wait until `#samples-examples-list button` contains an entry whose `dataset.exampleName` / text matches `name_substr`, then open `#btn-samples-menu` (if hidden) and click the matching button with real CDP mouse input. Also added an assertion verifying `PC8` PWM (`PWM`/`TIM3`) in the Compare Measured view after Run.

2. **H2-2 (`Could not replace 115200 with 9600 in main.c`) — Test bug**
   - **Cause:** Cascaded from H2-1 (example 05 had not loaded), plus H2-2 toggled `#btn-open-code` unconditionally (which closes the drawer if already open on Code) and did not explicitly select `Core/Src/main.c`.
   - **Fix (`web-ui/tests/test_h2_config.py`):** Made H2-2 self-contained (ensures `05_cubemx_uart_adc_dma` is loaded and `#dock-pane-config` is open via `ensure_config_open()`), added `ensure_code_drawer_open()` so it never accidentally toggles the Code drawer closed, explicitly selects `Core/Src/main.c` via `#code-file-select` (and waits for `115200` in `#code-editor`), then tests `cfg_baud` jump and restoration.

3. **H2-3 (`Element not visible/clickable: #config-subtabs button[data-config-tab="pins"]`) — Test bug**
   - **Cause:** Cascaded from H2-1 leaving `#dock-pane-config` closed. Verified in `web-ui/styles.css` that `.config-toolbar` (holding `#config-subtabs`) has `flex-shrink: 0` pinned at the top of `.config-panel` inside the bottom tool drawer (already passed in H2-4 and H2-5 at 1366×768).
   - **Fix (`web-ui/tests/test_h2_config.py`):** H2-3 now ensures `05_cubemx_uart_adc_dma` is loaded, opens `#dock-pane-config` itself via `ensure_config_open()`, asserts `#config-subtabs` fits inside the `1366×768` viewport, and waits for `PA5` / `gpio_in` controls before clicking.

4. **H2-6 (`Element not visible/clickable: #btn-project-new`) — Test bug + defensive App hardening**
   - **Test cause:** In the U1 layout, `#btn-project-new` ("Dự án mới") is inside the `☰` menu (`#btn-open-menu`). H2-6 also started typing into Ctrl+K before `requestAnimationFrame(() => cmdPaletteInput.focus())` completed.
   - **Test fix (`web-ui/tests/test_h2_config.py`):** Added `click_project_new_via_menu()` (sets `window.confirm = () => true`, opens `#btn-open-menu`, waits for `#open-menu-dropdown`, clicks `#btn-project-new`), waited for `document.activeElement?.id === 'cmd-palette-input'` before typing `"cau hinh"`, and waited for `PA5` label `"LED"` persistence before switching subtabs.
   - **Defensive App fix (`web-ui/app.js`):** In `buildConfigFilesPayload()`, kept the minimal board-only `vhal.json` (`{ "board": selectedBoardId }`, no default wiring) whenever `!map["vhal.json"]` and no `.ioc` file exists — even after `pinout.json` is created — so `config_codegen` never fails board detection on custom/blank projects where `main.c` lacks a board-identifying header. Verified via `bridge.projects.config_report` and `config_codegen` that `05_cubemx_uart_adc_dma` (0 issues), `11_h2_config_mistakes`, `12_h2_pins`, and blank `nucleo_f446re` codegen roundtrip all stay clean.

### Static Verification (Round 1)
- `node --check web-ui/app.js`: **PASS (exit 0)**
- `python ast.parse` on `web-ui/tests/test_h2_config.py`: **PASS (`AST OK`)**

---

## Round 2 Fixes (`coordination/H2_FAILS_GEMINI_R2.md`)

Baseline from Claude's run: `test_h2_config.py` 4/8 (`H2-3`, `H2-4`, `H2-5`, `H2-8` passed; `H2-1`, `H2-2`, `H2-6`, `H2-7` failed). Kept Claude's fix adding `"config"` to `validTools` in `openDockTab()` (`web-ui/app.js`).

### Item Classification & Fixes

0. **Tool whitelists audit (`web-ui/app.js`) — Verified clean**
   - Checked all tool-name lists in `web-ui/app.js`: `TOOL_META` (line 619), `openDockTab` `validTools` (line 7593, kept Claude's fix), and `pinnedTools` localStorage restore (`arr.filter((k) => Boolean(TOOL_META[k]))`) all include `"config"`. No other tool list misses `"config"`.

1. **H2-1 (`fw-status-badge` timeout) — Test bug**
   - **Cause:** `data-state` lives on `#fw-status-text`, not `#fw-status-badge`.
   - **Fix (`web-ui/tests/test_h2_config.py`):** Replaced all `fw-status-badge` `.dataset.state` checks (H2-1 Run, H2-1 Stop, H2-6 Run, H2-6 Stop) with `document.getElementById('fw-status-text')?.dataset?.state`.

2. **H2-2 (`cfg_baud` never appeared after editing `Core/Src/main.c`) — App bug (stale pre-edit `measured` telemetry)**
   - **Cause:** After running and stopping example 05 (`USART2 = 115200`), `bridge/configuration.py` retains `measured.uart.USART2.baud = 115200` for `"đo ở lần chạy trước"`. When the user subsequently edited `Core/Src/main.c` (`BaudRate = 9600`), `codeEditor`'s `input` listener only called `POST /api/project/config`, which passed that stale `115200` `measured` value into `c-runtime/project/config.py` (`other = mb if mb else kb`), masking the `9600` code edit and suppressing `cfg_baud`.
   - **Fix (`web-ui/app.js`, `web-ui/config.js`):** Passed `{ sourceEdited: true }` from `codeEditor` `input` into `configController.scheduleCheck()`. In `VhalConfigController.scheduleCheck()`, when a debounced source edit occurs while firmware is stopped and cached `measured` telemetry exists for the node, `config.js` clears its local live entry and first posts `POST /api/project/analyze` so bridge `sync_nodes` forgets stale pre-edit measurements before `POST /api/project/config` runs. (Before any code edit, `"đo ở lần chạy trước"` after Stop remains intact.)

3. **H2-6 (`TypeError: Cannot read properties of null (reading 'hidden') at <anonymous>:1:46`) — Test bug**
   - **Cause:** `test_h2_config.py` checked `document.getElementById('cmd-palette-modal').hidden`, whereas the real element ID in `web-ui/index.html` is `command-palette-modal`.
   - **Fix (`web-ui/tests/test_h2_config.py`):** Corrected ID to `command-palette-modal` and made every `document.getElementById(...).hidden` expression null-safe (`?.hidden === false` / `?.hidden !== false`).

4. **H2-7 (`samples-menu-dropdown` did not open) — Test bug (cascade from H2-6 leaving `#command-palette-modal` open)**
   - **Cause:** Because H2-6 threw immediately after `Ctrl+K` opened `#command-palette-modal`, the modal backdrop stayed open over `#btn-samples-menu` when H2-7 began.
   - **Fix (`web-ui/tests/test_h2_config.py`):** Added `reset_overlays(p)` at the start of every step (`H2-1`–`H2-8`) to press `Escape`, dismiss any open modal/dropdown, and stop running firmware if left over from an earlier failure. Enhanced `click_sel()` to verify via `document.elementFromPoint(cx, cy)` that the target element is on top before clicking.

5. **Diagnostics on `[FAIL]` (`web-ui/tests/test_h2_config.py`)**
   - Added `fail_diag(p)` to every `except` handler so any failure prints `#fw-status-text` state/text, any open modal/menu IDs, `window.__vhalConfig?.report?.()?.summary`, and the last 300 characters of `#compiler-log`.

### Static Verification (Round 2)
- `node --check web-ui/app.js web-ui/config.js`: **PASS (exit 0)**
- `python ast.parse` on `web-ui/tests/test_h2_config.py`: **PASS (`AST OK`)**
- `test_h2_config.py` selector audit: **0 occurrences of `fw-status-badge`, 0 occurrences of `cmd-palette-modal`, 23/23 `getElementById` IDs verified present (0 missing)**
