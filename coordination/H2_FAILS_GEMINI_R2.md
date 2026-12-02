# H2 UI — round 2 (Claude 2026-11-29 ~17:40)

After round 1: 3/8. Then Claude fixed one app bug (below), and it is now **4/8**. H2-3, H2-4, H2-5 and H2-8 pass.
Log: `.agent_tmp/h2_ui_h2_r1b.txt`.
Rules as before: web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/.
Append "Round 2" to `web-ui/REVIEW_H2_REPORT.md`.

## 0. App bug Claude already fixed (keep it)
- `openDockTab()` in app.js had a whitelist `validTools = ["bus","power","network","wiring","labs","board"]` with no
  `"config"`. So clicking Công cụ ▾ → 🧩 Cấu hình did nothing. Claude added `"config"`.
- Checked by hand in the browser: the panel now opens. Search the app for any other list of tool names that
  is missing `config`, for example pin/unpin restore and localStorage of pinned tools.

## 1. H2-1 `Timed out waiting for: document.getElementById('fw-status-badge')?.dataset?.state === 'running'`
- **Test bug.** `data-state` is on `#fw-status-text`, not on `#fw-status-badge` (index.html:1380).
- Checked by hand: example 05 → open Cấu hình → Run gives "Firmware running (nucleo_f446re)" in about 2 s.
- Use `document.getElementById('fw-status-text').dataset.state` everywhere. Grep the test for every
  `fw-status-badge` `.dataset.state` and replace them all.

## 2. H2-2 `cfg_baud` never shows up in `__vhalConfig.report()`
- Likely a knock-on of H2-1. Also check that after editing `Core/Src/main.c` the app calls `config_report` again:
  debounce on code change (29.5 / brief step 7). If it only refreshes on Run or on wiring change, that is an
  app bug.
- The runtime returns `cfg_baud` with `file: "Core/Src/main.c"` and the line number when the code says 9600.

## 3. H2-6 `TypeError: Cannot read properties of null (reading 'hidden') at <anonymous>:1:46`
- This error comes from one of the TEST's own `p.js(...)` / `wait_for(...)` expressions (url is empty), which reads
  `document.getElementById('<id>').hidden` for an id that does not exist at that moment.
- Find the step and use the real id, or `?.hidden`. Ids that do exist: `open-menu-dropdown`,
  `samples-menu-dropdown`, `tools-menu-dropdown`, `cmd-palette` (check), `pinout-create-modal`.

## 4. H2-7 `Timed out waiting for: !document.getElementById('samples-menu-dropdown').hidden`
- The Mẫu ▾ click did not open the menu. Most likely something covers the button, or a menu is already open and
  the click toggles it closed. Possible culprits: an open modal (codegen preview / pinout modal from H2-6), the
  palette, or the confirm.
- Each step must start clean: Esc, close every modal/menu, then check with `elementFromPoint` at the
  button centre that the button is on top before clicking. If a modal from H2-6 stays open, that is an app bug.

## 5. Make failures easier to read
On every `[FAIL]`, print: `fw-status-text` state, the last 300 chars of `#compiler-log`, any open
modal/menu ids, and `__vhalConfig.report()?.summary`.
