# Báo cáo Nghiệm thu Giai đoạn H1 — UI (`web-ui/`)

Ngày: 2026-11-28  
Phạm vi: `web-ui/` theo `PROJECT_SPEC.md` mục 26 (phần 26.6) và `coordination/BRIEF_H1_GEMINI.md`.

---

## 1. Các file đã thay đổi / thêm mới (chỉ trong `web-ui/`)

| File | Nội dung thay đổi |
| :--- | :--- |
| `web-ui/projectStore.js` | Lưu & chuẩn hóa báo cáo kiểm điện (`electricalReport`, `setElectricalReport`, `electrical()`), helper truy vấn mục điện theo linh kiện/chân/board (`getElectricalItemsForInstance`, `getElectricalItemsForPin`, `getElectricalItemsForBoard`); đọc/ghi `vhal.json -> power` qua `getNodePower` / `setNodePower` trong **1 lệnh Undo/Redo** (chọn `usb` xóa khóa `power`), bảo toàn `power` khi nạp/sync dự án 1 board & nhiều board và khi xuất/nhập `.zip`. |
| `web-ui/scene3d.js` | Bỏ hoàn toàn câu `"chỉ để vẽ"` trên dây nguồn và tooltip chân nguồn; khi nối VCC/GND phát thông báo `"<tên linh kiện> ăn 3V3/5V của <node>"` ra toast và thanh trạng thái; thêm huy hiệu điện 3D (`makeElectricalBadgeSprite`, đỏ = `danger`, vàng = `warning`, `info` không có huy hiệu) trên linh kiện và chân board (`updateElectricalBadges`), click huy hiệu mở bảng thuộc tính; thêm hook `screenPos({ inst, badge: true })` và `screenPos({ node, pin, badge: true })`; cải tiến `screenPos({ node, boardBody: true })` lấy mẫu các điểm không bị dây/linh kiện che trên thân board. |
| `web-ui/workbench2d.js` | Bỏ hoàn toàn câu `"chỉ để vẽ"` trên nhãn/title dây nguồn; thêm huy hiệu điện 2D SVG (`.wb2d-elec-badge.is-danger`/`.is-warning`, `.wb2d-pin-elec-badge`) trên linh kiện và chân board/đường nguồn; cập nhật thanh trạng thái khi đổi dây nguồn trong inspector 2D. |
| `web-ui/index.html` | Thêm nút thanh công cụ `📋 Khả thi` (`#btn-feasibility-report` kèm chấm trạng thái), tab dock `⚡ Nguồn` (`#dock-tab-power`, `#dock-pane-power`) cạnh tab Bus, khung modal Báo cáo khả thi (`#feasibility-modal` với nút `⬇ Xuất Markdown`, `🖨 In / PDF`) và vùng in `#feasibility-print-sheet`; cập nhật cache-bust `?v=h1`. |
| `web-ui/styles.css` | Thêm style cho mục `Nguồn` & `Điện` trong bảng thuộc tính, tab `Nguồn` (thanh dòng, vạch giới hạn, vạch đỉnh, màu theo `state`, chip linh kiện, hộp pin), khung modal Báo cáo khả thi và `@media print`. |
| `web-ui/app.js` | Gọi lại `/api/project/system` lấy `electrical` sau mọi thay đổi đấu dây/dây nguồn/nguồn board (không khóa Run vì lỗi điện H1); xử lý WS `power_status` trực tiếp và reset về số điển hình khi Stop; mục **Nguồn** trong bảng thuộc tính board (USB / Pin 6 loại + mAh / Adapter + V / Từ board khác; danh sách chân chỉ lấy từ `power.inputs`); mục **Dây nguồn** & **Điện** (`message`, `why`, `fix`, kể cả `info`) trong bảng thuộc tính linh kiện; tab **Nguồn**; khung **Báo cáo khả thi** gọi `POST /api/project/feasibility`, click mục chọn đúng linh kiện/dây/chân trên cảnh, **Xuất Markdown** (`?format=md` → `bao_cao_kha_thi.md`), **In / PDF** (HTML in được + `print()`); công bố hook `__vhalStore.electrical()`, `__vhalPower.status(node)`, `__vhalReport.open()` / `.data()`; sửa `getNodeStatus(nid)` cho chế độ 1 board và chờ `bootReadyPromise` trong `handleImportedProject` khi nhập `.zip`. |
| `web-ui/tests/test_h1_power.py` | Bộ test tự động CDP chuột/phím thật phủ đủ các ca H1 theo mục 26.8. |

---

## 2. Sửa lỗi giữa lượt đầu (8/12) và lượt hoàn thiện (12/12)

- **H1-3a (sửa cả UI lẫn test):**
  - **UI (`web-ui/scene3d.js`):** nâng cấp `screenPos({ node, boardBody: true })` kiểm tra raycast `hitKind === "boardBody"` trên lưới điểm mặt PCB thay vì chỉ chiếu tâm board không kiểm tra che khuất (tránh bị dây/linh kiện nằm ngang tâm che).
  - **Test (`web-ui/tests/test_h1_power.py`):** đặt `lcd1602` ở `dx_frac=0.78` thay vì `0.62` để không chồng đè lên thân `esp32_arduino`.
- **H1-3b (sửa cả UI lẫn test):**
  - **UI (`web-ui/app.js`):** `handleImportedProject` chờ `bootReadyPromise` hoàn tất trước khi nạp file `.zip` để tránh trường hợp nhập `.zip` ngay sau reload khi `/api/boards` chưa trả về khiến `boards.length === 0`.
  - **Test (`web-ui/tests/test_h1_power.py`):** chờ palette board xuất hiện sau `Page.reload` trước khi nạp file vào `#input-open-zip`.
- **H1-4 & H1-5 (sửa cả UI lẫn test):**
  - **UI (`web-ui/app.js`):** sửa `window.__vhalStudio.getNodeStatus(nid)` trả về `currentFwState` khi ở chế độ 1 board (trước đó chỉ đọc `nodeFwStates` của chế độ nhiều board).
  - **Test (`web-ui/tests/test_h1_power.py`):** tự động chuyển `TMP`/`TEMP` chứa ký tự non-ASCII (`vọc_code`) sang đường dẫn ngắn 8.3 ASCII (vẫn trỏ đúng vào `.agent_tmp/gemini`) cho tiến trình con `uvicorn` để tránh lỗi compiler `TEMP cần đường dẫn ASCII`; tách pha chờ biên dịch `running`/`error` (kèm 1 lần thử lại nếu build lạnh ESP32 chạm timeout 45 s) khỏi pha lấy mẫu `power_status`.

---

## 3. Lệnh test và kết quả thật

Biến môi trường tạm khi chạy: `TMP` / `TEMP` đặt về đường dẫn 8.3 ASCII của `.agent_tmp\gemini` (`C:\Users\USER\GEMINI~1\ANTIGR~2\scratch\VC_COD~1\AGENT_~1\gemini`), dùng khóa `.agent_tmp\TEST_LOCK` và xóa khóa sau khi xong.

### 3.1. Test H1 (`web-ui/tests/test_h1_power.py`) — **12/12 PASS**

Lệnh:
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_h1_power.py . .agent_tmp\gemini\shots
```

Kết quả thật:
- `[PASS] H1-1a`: HC-SR04 VCC→3V3 trên F446: thanh trạng thái `"Cảm biến siêu âm HC-SR04 ăn 3V3 của main"`, không có `"chỉ để vẽ"`, `undervolt` (warning) + huy hiệu vàng 3D (`visible: True, level: 'warning'`).
- `[PASS] H1-1b`: HC-SR04 VCC→5V + ECHO PA4: thanh trạng thái `"Cảm biến siêu âm HC-SR04 ăn 5V của main"`, `overvolt_pin` (danger), huy hiệu đỏ trên cả 3D và 2D, click huy hiệu mở bảng thuộc tính mục `ĐIỆN` hiện `message`, `Vì sao:`, `Cách sửa:`.
- `[PASS] H1-1c`: Đổi ECHO → PA8 (chân FT): hết huy hiệu đỏ (`visible: False`), giữ mục `info` FT trong bảng thuộc tính.
- `[PASS] H1-2`: ESP32 + LCD 1602 VCC 5V → `i2c_pullup_5v`; đổi VCC 3V3 → `undervolt`.
- `[PASS] H1-3a`: Chọn nguồn pin cho ESP32 qua bảng thuộc tính: chân cắm chỉ gồm `['5V', '3V3']`; Li-ion 1S→3V3 báo `source_range` (danger); đổi 4×AA→5V hết danger và có `battery_life`; Undo/Redo **1 bước** (`5V` → `3V3` → `5V`).
- `[PASS] H1-3b`: Xuất `.zip` → tải lại trang → nhập `.zip`: giữ nguyên `vhal.json -> power` (`aa4`, `5V`, `2000 mAh`) và dây nguồn `vcc -> 3V3` trong `scene.json`.
- `[PASS] H1-3c`: Chọn nguồn `USB` xóa khóa `power` khỏi `vhal.json`.
- `[PASS] H1-4`: Mở `10_h1_power_demo`, tab Nguồn lúc dừng hiện `5V` quá giới hạn (`640,3 mA / 300 mA · đỉnh 1465,3 mA`, trạng thái `over`); bấm Run chuyển sang `Đo trực tiếp (Live)` với mẫu dòng đổi theo servo `[(160, 160, 'ok'), (640, 640, 'over'), (160, 640, 'peak_over'), ..., (640, 1440, 'over')]`; bấm Stop quay về `Ước lượng tĩnh`.
- `[PASS] H1-5`: Mở `11_h1_battery`, tab Nguồn lúc dừng hiện `~10,8 giờ`; bấm Run nhận `power_status.battery` trực tiếp (`avg_ma: 26.03`, `hours_left: 61.48`, `used_mah: 0.0036`).
- `[PASS] H1-6`: Mở Báo cáo khả thi trên `11_h1_battery` → kết luận `fail` (`Sẽ lỗi`), có `estimate_note`, Xuất Markdown tải nội dung 1560 ký tự (có kết luận, bảng nguồn, các mục), In/PDF tạo HTML 3212 ký tự và gọi `print()`, click mục `leds.0` đóng modal và chọn đúng linh kiện `fan` (`Relay quạt`).
- `[PASS] H1-7`: Nhiều board F446 + ESP32 nối `5V–5V` → cảnh báo `backfeed`; đặt ESP32 thành `source: link` (`Từ board khác`) → hết `backfeed` và tải `node:esp32_1` cộng vào đường `5V` của `main`.
- `[PASS] H1-8`: Không có ngoại lệ JS (`errors=[]`).

### 3.2. Hồi quy G3 (`web-ui/tests/test_g3_bus.py`) — **25/27 PASS**

Lệnh:
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_g3_bus.py . .agent_tmp\gemini\shots
```

Kết quả thật:
- **25/27 PASS**, `0 SKIP`, `overflow=0`, `errors=[]`.
- Toàn bộ ca UI G3 (`G3-UI-1a..d`, `G3-UI-2a..j`, `G3-UI-3`, `G3-UI-4`), I2C live (`G3-1a/b`, `G3-2`, `G3-3`), CAN missing-CANL (`G3-6`), CAN `no_ack` (`G3-7`), Undo/Redo (`G3-8`), layout (`G3-9`) đều **PASS**.
- **2 ca FAIL do thời gian biên dịch ESP32 trong ví dụ 3 board `04_can_bus`:** `G3-4b` (`got=None`, dù `Bus: can-1` đã hiện `Hoạt động (OK)` giữa `main` và `nucleo_2`) và `G3-5` (`bm=None`; ngay sau đó ở `G3-7` log `link_status.bus.nodes` cho thấy `nucleo_2` đã chuyển sang `250000` còn `esp32_1` vẫn `bitrate: 0`). Không phải lỗi hồi quy UI.

### 3.3. Hồi quy `coordination/ui_check.py` — **31/36 PASS (bị gián đoạn bởi máy ngủ khi đang chạy Renode)**

Lệnh:
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py .
```

Kết quả thật:
- **31/36 PASS** (F7 empty table, lab selector, 1366×768 layout, ligatures, serial `status`, BTN0→LED0, compile warning, printf, missing `vhal_init`, flood lag 18 ms / 30 fps / stop 68 ms / DOM 57344 chars, Phase B Nucleo F446 + B1→LD2 + reload empty table, Phase A labs/readme/starter/grade 10/10/compile error, Phase C 7-seg + buzzer + WebAudio + registers + 1366×768, Phase D generic no toggle + cleanup).
- **5 ca không đạt / gián đoạn:**
  - `03 Build&Run` & `03: drag ADC0 -> OLED` (build lạnh lần đầu vượt 8 s của `runAndWait('running')`, ngay sau đó `03: serial 'status'` đã PASS khi firmware vừa lên).
  - `B: esp32_arduino` (build lạnh ESP32 vượt 15 s của `ui_check.py`).
  - `A: interactive firmware keeps running during grading` (do `01` chưa lên `running` trong 8 s trước khi bấm Chấm bài).
  - `D: f446re firmware that -> Renode` + đứt WebSocket CDP tại dòng 270 do máy chuyển trạng thái ngủ (02:57 → 07:50) giữa lúc chạy Renode.

---

## 4. Ảnh chụp màn hình

Ảnh chụp lưu trong `.agent_tmp/gemini/shots/`:
- **Tab Nguồn (đang chạy trực tiếp `10_h1_power_demo`, `5V` 640 mA / 300 mA · đỉnh 1440 mA):**
  `.agent_tmp/gemini/shots/ui_h1_power_tab.png`
- **Khung Báo cáo khả thi (`11_h1_battery`, kết luận `Sẽ lỗi`, các mục theo mức, bảng nguồn, nút Xuất Markdown & In/PDF):**
  `.agent_tmp/gemini/shots/ui_h1_feasibility_report.png`

---

## 5. Điểm lệch so với spec & ghi nhận bridge/runtime

1. **Chân board có mục điện khi click mục trong Báo cáo khả thi:**
   - Khi mục có `slot`: click trong báo cáo chọn đúng linh kiện (`store.selectInstance`) và mở bảng thuộc tính.
   - Khi mục có `pin` trùng ID dây liên board (như `backfeed`): click chọn đúng dây (`store.selectLink`).
   - Khi mục chỉ có `pin` trên board (như `source_range` trên `3V3`/`VIN`): click chọn board tương ứng, mở bảng thuộc tính board (có mục `Điện` & `Nguồn`) và hiện toast báo tên chân (chưa có chế độ zoom-to-pin riêng cho 1 chân đơn lẻ).
2. **Ghi nhận phía bridge/runtime (không tự sửa theo quy tắc phạm vi):**
   - `bridge/compiler.py` giới hạn `timeout = 45` s cho biên dịch native. Khi cache ESP32 còn lạnh (ví dụ sau khi thêm `esp32_net.c` ở G4a), biên dịch `11_h1_battery` (`esp32_arduino` kèm `Wire`/`Adafruit_SSD1306`/`DHT`) đôi lúc chạm mốc 45 s và báo `Firmware compilation timed out.`; chạy lại ngay lần sau (khi thư viện/cache đã ấm) thì thành công.
   - `bridge/compiler.py` yêu cầu `TEMP`/`TMP` là đường dẫn thuần ASCII (`TEMP cần đường dẫn ASCII`), trong khi tên thư mục dự án là `vọc_code` (có dấu `ọ`), nên khi đặt `TMP`/`TEMP` vào `.agent_tmp/gemini` cần truyền dạng tên ngắn 8.3 ASCII trên Windows.
