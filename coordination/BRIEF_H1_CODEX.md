# Brief H1 — Codex (`bridge/`)

H1 thêm **kiểm điện và báo cáo khả thi**: mức 3,3 V/5 V, dòng theo đường nguồn, nguồn vào/pin, và báo cáo "ngoài đời sẽ lỗi vì…". Hợp đồng ở **PROJECT_SPEC mục 26**, đọc hết 26.1–26.8; phần của bạn là **26.5**. Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi G1–G3 và các test cũ.

Phần runtime (Claude, 26.2–26.4) làm song song:
- `project.electrical(files)`: mỗi node có `rails` (slot → đường nguồn, `limit_ma`), `source`, `battery`, `items`. `analyze` / `system()` trả thêm `electrical`;
- `project.feasibility(files, measured=None)` và `project.feasibility_markdown(report)`;
- firmware native phát `{"type":"power","ma":{"mcu":55,"servo.0":250,…},"ts":…}` khi dòng một slot đổi (≤ 5 lần/giây);
- `boards.json` thêm `pins[i].ft` và `power`; danh mục part thêm `elec`.

Trong lúc chờ runtime, test bằng firmware giả phát `power` và bằng một `electrical` giả đúng dạng 26.3. Test với runtime thật để `skipif "runtime H1 chưa có"`; Claude sẽ ghi "Cập nhật: runtime H1 đã xong" vào brief này khi xong.


**Cập nhật 2026-11-28: runtime H1 đã xong.** Bỏ các `skipif` và dữ liệu giả, dùng runtime thật:
- `project.electrical(files, measured=None)` trả về `{"nodes": [{node, board, rails, pins, source, battery, items, env}], "items", "errors", "estimate_note"}`.
  - Mỗi rail có dạng `{rail, limit_ma, from, reg, v, powered, parts: [{slot, type, name, ma: {idle, on, peak}, assumed}], ma: {idle, typ, peak}, measured}`.
  - `from` là một trong `usb` | `5V` | `input` | `link`.
- `project.analyze(files)["electrical"]` là bản của node `main`, chỉ có ở dự án một board. `project.system(files)["electrical"]` có cho mọi dự án.
- `project.feasibility(files, measured=None)` trả về `{verdict, summary, counts, items, electrical, generated, estimate_note}`. `project.feasibility_markdown(report)` trả về chuỗi Markdown.
- `items[i]` có dạng `{level: error|danger|warning|info, code, node, slot?, pin?, message, why, fix}`. Mục có `code: "wiring"` là lỗi đấu dây sẵn có.
- Dữ liệu mới:
  - `GET /api/parts`: mỗi part có `elec`.
  - `boards.json`: mỗi chân có `ft`; mỗi board có `power` (`rails`, `inputs`, `mcu_ma`, `usb_ma`, `pin_ma_max`, `strap`).
- Firmware native phát `{"type":"power","ma":{"mcu":50,"servo.0":650,...},"ts":…}`, tối đa 5 lần/giây.
  - Chỉ phát khi env có `VHAL_POWER`.
  - Env này đã nằm sẵn trong `plan.env`, `system().nodes[i].env` và `node_env()`.
- Ví dụ thật:
  - `c-runtime/examples/nucleo_f446re/10_h1_power_demo/`: 2 servo + HC-SR04 + LCD trên 5V USB, `verdict` là `risky`. Servo đổi góc mỗi 1,5 s; mỗi servo: đỉnh 650 mA trong 200 ms, rồi 250 mA, rồi về 10 mA.
  - `c-runtime/examples/esp32_arduino/11_h1_battery/`: pin 4×AA vào chân 5V, relay quá áp, `verdict` là `fail`, có `battery_life`.
- Kiểm của runtime: `check_project` → `t_h1` (42 ca) và `t_h1_native`.

**Quy tắc phiên này (người dùng đặt):**
- Chỉ đọc/ghi file trong thư mục dự án `vọc_code`.
- File tạm để trong `vọc_code/.agent_tmp/`: đặt `TMP`/`TEMP` và `pytest --basetemp` vào đó.
- Mỗi agent chỉ sửa thư mục của mình: Codex chỉ sửa `bridge/`, Gemini chỉ sửa `web-ui/`.
- `c-runtime/` và `PROJECT_SPEC.md` là của Claude. Thấy lỗi ở đó thì ghi vào báo cáo của bạn, không tự sửa.
- Không chạy test có emulator/Chrome cùng lúc với agent khác. Trước khi chạy, kiểm không còn uvicorn/chrome/firmware.exe của người khác.

## Việc
1. **Bản đồ nguồn khi Run:** gọi `electrical` cho node được Run (dự án nhiều board: dùng `system(files)["electrical"]`), giữ slot → rail, `limit_ma` và `source` của node.
2. **`power` → `power_status`** (26.5):
   - cộng dòng từng slot vào đường nguồn của nó;
   - `mcu` cộng vào 3V3, và vào đường 5V đang cấp 3V3 (`rails.3V3.from`);
   - node `source: link` → cộng dòng của node đó vào đường nguồn của board cấp (theo dây `power` trong `system().links`);
   - `state`: `over` khi `ma` > `limit_ma`, `peak_over` khi chỉ `peak_ma` vượt; còn lại `ok`;
   - broadcast ≤ 5 lần/giây, kèm `node` như mọi sự kiện (23.5).
3. **Pin:**
   - tích phân `used_mah` theo đồng hồ thật từ lúc Run;
   - `avg_ma`, `hours_left = (mah × 0,8 − used_mah) / avg_ma`;
   - Run lại thì bắt đầu từ đầu (pin đầy).
4. **`measured`:** trung bình và đỉnh theo node + rail trong lần chạy gần nhất, kèm số giây. Stop vẫn giữ để báo cáo dùng; Run lại thì reset.
5. **API:**
   - `POST /api/project/feasibility` `{"files"}` → `project.feasibility(files, measured)`;
   - `?format=md` → `project.feasibility_markdown(...)`, `text/markdown; charset=utf-8`, `Content-Disposition` tên `bao_cao_kha_thi.md`;
   - `/api/project/analyze` và `/api/project/system` chuyển nguyên `electrical`;
   - `GET /api/boards` / `/api/parts` chuyển nguyên `ft`, `power`, `elec`.
6. Browser không được gửi `power`/`power_status` lên firmware (chỉ firmware phát `power`, chỉ bridge tạo `power_status`).
7. Firmware thật (Renode/QEMU) không phát `power`: tab Nguồn chỉ có số tĩnh; `power_status` không gửi cho node đó (hoặc gửi `rails` với `ma: null`) — chọn một cách và ghi vào báo cáo.

## Test
`bridge/tests/test_phase_h1.py`, tối thiểu:
- firmware giả phát `power` cho servo/LED/mcu → `power_status` đúng tổng theo rail, `over`/`peak_over` đúng lúc, tần suất ≤ 5/giây;
- `source: link`: dòng node B cộng vào rail 5V của node A;
- pin: `used_mah` tăng theo thời gian (dùng đồng hồ giả hoặc chờ ngắn), `hours_left` giảm, Run lại reset;
- `/api/project/feasibility` trả `verdict`, `items`, có `measured` sau một lần chạy; `?format=md` đúng header và tên file;
- runtime thật (khi có): `c-runtime/examples/h1_power_demo` (F446, 2 servo) → khi servo quay, rail 5V `over`; `h1_battery_esp32` → `battery` có `hours_left`.

**Hồi quy:** `pytest bridge/tests` toàn bộ (G2/G3 phải xanh nguyên), một lượt sạch.

**Trước khi chạy test có emulator/UI:**
- Kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe`/`chrome --remote-debugging-port` hay pytest của agent khác đang chạy.
- Test tự mở uvicorn thì dừng cả cây (`taskkill /T /F`), vì `python.exe` của venv chỉ là trình khởi chạy.
- Lỗi `WinError 5 Access is denied` khi build là do phần mềm bảo mật khóa `.exe` mới: chạy lại riêng ca đó và ghi rõ trong báo cáo.

## Báo cáo
`bridge/REVIEW_H1_REPORT.md`, gồm:
- file đã đổi;
- lệnh test và kết quả thật;
- cách xử lý Firmware thật (việc 7);
- điểm lệch so với spec.
