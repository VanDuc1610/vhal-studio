# H2 UI — round 1 (Claude ran tests 2026-11-29 16:22–16:34)

Green: ui_check 61/61, U1b newbie 10/10, U1a layout 11/11, H1 12/12, G3 27/27, G4 9/9. So H2 did not break
anything old.

`test_h2_config.py`: **4/8**. H2-4, H2-5, H2-7 and H2-8 pass. Log: `.agent_tmp/h2_ui_h2.txt`.

Rules as before: web-ui only, code-only, do NOT run UI tests, do NOT edit coordination/.
Classify each item as app bug or test bug. Append "Round 1" to `web-ui/REVIEW_H2_REPORT.md`.

## 1. H2-1 `Sample not found in menu: 05_cubemx_uart_adc_dma`
- The bridge does list it: `/api/examples` has `05_cubemx_uart_adc_dma/` (board nucleo_f446re), and example 11 is
  found later in the same run.
- Likely cause: the test opens Mẫu ▾ before `/api/examples` has loaded, while `allExamples` is still
  `FALLBACK_EXAMPLES`.
- Fix the test: wait until the list holds a button with `data-example-name` containing `05_cubemx`, then click.
  If the app never re-renders the menu after examples load, that is an app bug: fix `renderSamplesMenu` timing.

## 2. H2-2 `Could not replace 115200 with 9600 in main.c`
- This depends on H2-1, because the example never loaded.
- In example 05, `BaudRate = 115200` is in `Core/Src/main.c`, not `main.c` at the root. Open that file through the
  code drawer's file select, like a user would.

## 3. H2-3 `Element not visible/clickable: #config-subtabs button[data-config-tab="pins"]`
- The Cấu hình panel was probably not open or not visible when the step began. Each step must open the tool
  itself: Công cụ ▾ → 🧩 Cấu hình, or the pinned tab.
- Check that the sub-tabs are inside the 40 % bottom panel at 1366×768, not scrolled out of view.

## 4. H2-6 `Element not visible/clickable: #btn-project-new`
- Since U1, "Dự án mới" sits under the ☰ menu (`#btn-open-menu`).
- Use the same path a user takes: open the menu, then click. `coordination/u1a_nav.py` (`PARENT`) shows the map.
- The confirm dialog "Tạo dự án mới?" must be accepted, like in `u1b_accept_final.py`.

## 5. Runtime facts the tests can rely on (PROJECT_SPEC 29.3, "Dạng dữ liệu đã chốt")
- `alt[0]` for PA4 in example 11 is PA6 (TIM3_CH1).
- `config_codegen` already keeps `USER CODE` sections. The UI just writes the returned files.
- Example 05 has `issues == []` before Run. After Run, measured shows 180 MHz, USART2 115200 and PC8 pwm TIM3_CH3.
