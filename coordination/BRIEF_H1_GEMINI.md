# Brief H1 — Gemini (`web-ui/`)

H1 thêm **kiểm điện và báo cáo khả thi**: sinh viên biết trước khi mua linh kiện là mạch có chạy không, có cháy gì không, nguồn có đủ không, pin dùng bao lâu. Hợp đồng ở **PROJECT_SPEC mục 26**, đọc hết 26.1–26.8; phần của bạn là **26.6**. Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–F7, G1–G3 và các test cũ.

Dữ liệu từ runtime (Claude) và bridge (Codex), làm song song:
- `/api/project/analyze` và `/api/project/system` trả thêm `electrical`. Mỗi node có:
  - `rails`: đường nguồn, giới hạn, linh kiện trên đường, dòng điển hình/đỉnh;
  - `source`, `battery`;
  - `items`: `{level: danger|warning|info, code, node, slot?, pin?, message, why, fix}`.
- `POST /api/project/feasibility` → `{verdict: ok|risky|fail, summary, items, electrical, estimate_note}`; `?format=md` → file Markdown.
- WS `power_status`: `{node, rails: [{rail, ma, peak_ma, limit_ma, state}], battery}` khi chạy.
- `/api/boards`: `pins[i].ft`, `power.inputs` (các chân nhận nguồn); `/api/parts`: `elec`.

Trong lúc chờ, dùng dữ liệu giả đúng dạng 26.3/26.5. Claude sẽ ghi "Cập nhật: runtime H1 đã xong" vào brief này khi xong.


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
1. **Dây nguồn có ý nghĩa** (16.5 → 26.2):
   - bỏ câu "dây nguồn chỉ để vẽ";
   - nối VCC của linh kiện vào 3V3/5V → thanh trạng thái ghi "HC-SR04 ăn 5V của main";
   - dây nguồn vẫn lưu trong `scene.json → wires` như cũ (`to`), không đổi định dạng;
   - sau mỗi thay đổi đấu dây hoặc nguồn, gọi lại `analyze`/`system` (đã có, như `scheduleSystemCheck`) để lấy `electrical` mới.
2. **Huy hiệu trên cảnh:**
   - linh kiện (và chân board, nếu mục có `pin`) có mục `danger` → huy hiệu đỏ; có `warning` → huy hiệu vàng; trên cả 3D và 2D;
   - click linh kiện → bảng thuộc tính có mục "Điện" liệt kê `message`, `why`, `fix` của từng mục;
   - `info` chỉ hiện trong bảng thuộc tính và báo cáo, không có huy hiệu.
3. **Nguồn của board** (bảng thuộc tính board → mục "Nguồn"):
   - `source`: USB / Pin / Adapter (nhập V) / Từ board khác;
   - loại pin theo bảng 26.2 (`aa4`, `aa6`, `liion1s`, `liion2s`, `9v`, `lipo1s`) và dung lượng mAh;
   - chân cắm: chỉ các chân trong `power.inputs` của board;
   - ghi `vhal.json → power` của node đó, **một lệnh Undo**; chọn USB thì xóa khóa `power`.
4. **Tab "Nguồn"** (dock, cạnh Bus):
   - mỗi board một khối, mỗi đường nguồn một thanh dòng so với giới hạn;
   - khi dừng: số điển hình từ `electrical`; khi chạy: số trực tiếp từ `power_status`, có vạch đỉnh `peak_ma`;
   - màu theo `state` (`ok` xanh, `peak_over` vàng, `over` đỏ);
   - dưới mỗi thanh: linh kiện trên đường đó + dòng điển hình;
   - pin: dung lượng còn lại, giờ còn lại (`hours_left` khi chạy, `battery.hours_typ` khi dừng).
5. **Báo cáo khả thi:**
   - nút trên thanh công cụ → khung báo cáo gọi `/api/project/feasibility`;
   - hiện kết luận (OK / Rủi ro / Sẽ lỗi), câu `summary`, các mục nhóm theo mức, bảng nguồn theo board;
   - click một mục → chọn linh kiện/dây/chân tương ứng trên cảnh (`slot` + `node`, hoặc `pin`);
   - nút "Xuất Markdown" (tải file từ `?format=md`) và "In / PDF" (mở bản HTML in được, gọi `window.print()`);
   - luôn hiện câu `estimate_note`.
6. Lỗi và cảnh báo lấy nguyên từ runtime/bridge, UI không tự suy luận.
7. **Hook** cho nghiệm thu:
   - `__vhalStore.electrical()`: bản `electrical` mới nhất;
   - `__vhalPower.status(node)`: `power_status` mới nhất của node;
   - `__vhalReport.open()`, `__vhalReport.data()`;
   - `__vhalScene3d.screenPos({inst, badge: true})`: vị trí huy hiệu.

## Test
`web-ui/tests/test_h1_power.py`, chuột/phím thật qua CDP (như `test_g3_bus.py`), theo 26.8:
- HC-SR04 trên F446: VCC 3V3 → `undervolt`; VCC 5V + ECHO PA4 → huy hiệu đỏ; đổi ECHO sang PA8 → hết đỏ;
- ESP32 + LCD 1602 VCC 5V → `i2c_pullup_5v`;
- chọn nguồn pin cho ESP32 qua bảng thuộc tính, Undo/Redo một bước;
- tab Nguồn: thanh dòng có số; khi chạy (servo quay) số đổi theo `power_status`;
- báo cáo: mở, click mục → chọn đúng linh kiện, Xuất Markdown tải file có kết luận;
- zip → tải lại → `vhal.json → power` và dây nguồn giữ nguyên.

**Hồi quy:** các test UI F1–F7, G1–G3 của bạn, `coordination/ui_check.py`. Chạy tuần tự, không chạy song song với test của agent khác.

**Lưu ý khi viết test:**
- Bảng thuộc tính mở bên phải có thể che chân/linh kiện cần click: đóng nó trước, hoặc click mục bên phải trước.
- Chờ đủ lâu khi Run lại ESP32 (build lại có thể mất hơn 30 giây).
- Kiểm không có Chrome headless/uvicorn sót từ lần trước giữ cổng.

## Báo cáo
`web-ui/REVIEW_H1_REPORT.md`, gồm:
- file đã đổi;
- lệnh test và kết quả thật;
- ảnh chụp tab Nguồn và khung báo cáo;
- điểm lệch so với spec.
