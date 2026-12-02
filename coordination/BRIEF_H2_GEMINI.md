# Brief H2 — Gemini (`web-ui/`)

H2 thêm **cấu hình kiểu CubeMX** cho từng board: bảng chân, clock, ngoại vi. Rồi so ba nguồn:
- cấu hình dự án (`pinout.json` do UI ghi, hoặc `.ioc` của CubeMX, chỉ đọc);
- code (runtime đọc tĩnh, có `file:line`);
- **đo khi chạy** (firmware Mô phỏng nhanh báo).

Hợp đồng ở **PROJECT_SPEC mục 29**; phần của bạn là **29.5**. Đọc hết mục 29. Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–F7, G1–G4, H1 và test cũ.

**Chờ runtime/bridge trước khi làm phần dữ liệu thật.** Claude làm runtime, Codex làm bridge, song song. Dữ liệu sẽ có:
- `POST /api/project/config {files, node?}` → `{nodes: [{id, board, source: "pinout|ioc|code", file, pins: [...], clock: {...}, periph: [...], issues: [...]}], errors, issues, summary}`;
  - `pins[i] = {pin, label, cfg, code: {..., file, line}, measured, wired: [{slot, part, role}], state: "ok|mismatch|unused|conflict"}`;
  - `issues[i] = {level, code, node, pin, message, why, fix, file?, line?, alt?, from?}`;
- `POST /api/project/config/codegen {files, node, style?}` → `{style, files: [{path, content}], snippet}`;
- `GET /api/project/pin_choices?board=…` → mỗi chân `[{func, signal, ok, why?}]`;
- `POST /api/project/clock_tree {board, clock}` → `{sysclk, hclk, pclk1, pclk2, timclk1, timclk2, max, errors}`;
- WS `config_status {node, report}`: kết quả mới khi chạy; và tin thường `gpio_cfg`, `clock`, `pwm_cfg`.

Trong lúc chờ: dựng khung tab và sơ đồ chân bằng `boards.json → layout` + `pins` (đã có `caps`, `funcs`, `uarts`, `i2cs`, `cans`), dùng dữ liệu giả **chỉ trong test của bạn**, không để trong code chạy thật.

## Việc
1. **Công cụ "Cấu hình"** của board đang chọn. Dự án nhiều board: theo board chọn trên cảnh hoặc cây file.
   - **Theo bố cục U1 (đã đóng 2026-11-29, mục 30):**
     - thêm mục `#dock-tab-config` "🧩 Cấu hình" vào menu **Công cụ ▾**, cạnh `#dock-tab-power`;
     - mở trong bảng công cụ dưới bàn (`#studio-dock`) và ghim được, giống ⚡ Nguồn;
     - thêm mục Ctrl+K "Cấu hình chân/clock" (từ khóa `cau hinh pinout clock cubemx`).
   - Ngăn phải giữ nguyên Code/Serial. Click `file:line` thì mở ngăn phải ở tab Code và nhảy tới dòng.
   - Ở 1366×768: cuộn dọc bên trong bảng, không tràn ngang. Menu Công cụ ▾ vẫn nằm trọn trong màn hình (U1a-1b).
   - Dùng `coordination/u1a_nav.py` làm mẫu cách test mở công cụ.
2. **Sơ đồ chân:**
   - các header theo `layout` (Nucleo: Morpho + Arduino; ESP32 / Blue Pill: hai hàng);
   - tô màu theo chức năng, có chú thích màu; hiện label;
   - viền đỏ/vàng ở chân lệch.
3. **Click chân → menu chức năng** từ `pin_choices`:
   - mục `ok: false` thì xám, kèm `why`;
   - có ô label, pull, cạnh EXTI, mức đầu; chọn xong ghi `pinout.json` (vào `projectStore`, có Undo/Redo);
   - chưa có `pinout.json`: lần sửa đầu hỏi "Tạo pinout.json từ cấu hình hiện tại (code/.ioc)?", chọn Có thì chép toàn bộ cấu hình đang hiện rồi mới sửa. Dự án nhiều board: file nằm trong thư mục node.
4. **Clock:**
   - chọn nguồn, PLL M/N/P (hoặc ô "SYSCLK muốn có (MHz)"), các bộ chia;
   - gọi `clock_tree` → hiện SYSCLK/HCLK/PCLK1/PCLK2; vượt giới hạn thì đỏ, kèm câu;
   - ESP32: chọn 80/160/240 MHz.
5. **Ngoại vi:** UART (baud, khung), I2C (tốc độ), TIM (PSC/ARR → Hz), ADC (bit). Chỉ hiện ngoại vi có chân dùng.
6. **Ba cột "Cấu hình | Code | Đo khi chạy"** cho chân, ngoại vi, clock:
   - ô lệch tô màu;
   - code `null` + `why: "tính lúc chạy"` → hiện "tính lúc chạy";
   - firmware thật → cột Đo ghi "chỉ có ở Mô phỏng nhanh".
7. **Danh sách lệch:**
   - mỗi mục có `message` và "Vì sao / Cách sửa";
   - click mục → chọn chân trên sơ đồ và **nhảy tới `file:line`** trong editor;
   - mục có `alt` → nút "Dùng PA6" sửa `pinout.json`, không sửa code.
   Gọi lại `config_report` khi code, `pinout.json` hoặc đấu dây đổi (debounce như `scheduleSystemCheck`), và khi có `config_status`.
8. **Nút "Sinh code":**
   - gọi codegen, hiện khung xem trước;
   - "Chèn vào dự án" chỉ ghi sau khi người dùng xác nhận, có Undo;
   - với HAL, giữ nguyên phần trong `USER CODE BEGIN/END`.
9. **Trên cảnh:**
   - board có lệch error/warning hiện huy hiệu "Cấu hình", khác huy hiệu điện của H1; click → mở tab;
   - báo cáo khả thi H1 thêm nhóm "Cấu hình chân/clock" (chỉ hiện).
10. **Hook:** `__vhalConfig.report(node)`, `__vhalConfig.choices(pin)`, `__vhalConfig.select(pin)`, `__vhalConfig.pinout(node)`.

## Test
`web-ui/tests/test_h2_config.py`: CDP Chrome headless, **chuột/phím thật**; JS chỉ đọc trạng thái. Kịch bản bám **29.7**:
- ví dụ 05 (`.ioc`) không lệch, Run thấy cột Đo;
- sửa baud trong code → mục lệch có dòng → click nhảy dòng;
- đổi PA5 thành ngõ vào → hỏi tạo `pinout.json` → lệch → Undo;
- PA4 không có PWM, nút "Dùng PA6";
- SYSCLK 200 MHz đỏ;
- ESP32 GPIO34 / ADC2;
- Sinh code → Chèn → Run chạy được, không lệch;
- dự án nhiều board;
- 1366×768 không tràn ngang, không lỗi JS.

**Hồi quy:** `ui_check.py`, `test_h1_power.py`, `test_g4_wireless.py`, `test_g3_bus.py`.

Như U1: bạn chỉ viết code và test, **không chạy test UI**. Claude chạy rồi gửi lỗi. Test phải tự lấy `.agent_tmp/TEST_LOCK` như `test_u1b_newbie.py`, và mỗi check lỗi không được làm dừng cả bộ: luôn in `SUMMARY: n/m`.

## Báo cáo
`web-ui/REVIEW_H2_REPORT.md`.
