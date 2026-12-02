# Báo cáo Giai đoạn F1 — `web-ui/` (Gemini)

Hoàn thành giai đoạn **F1** theo `coordination/BRIEF_F1_GEMINI.md` và `PROJECT_SPEC.md` mục 16 (dữ liệu và trình dựng mạch tự do trên mặt bàn 2D, trước khi làm renderer 3D ở F2). Tất cả thay đổi chỉ nằm trong `web-ui/`, thuần HTML/CSS/Vanilla ES6 JS, không có build step, không CDN.

---

## 1. Danh sách file đã thêm / sửa

| File | Trạng thái | Tóm tắt thay đổi |
|---|---|---|
| `web-ui/projectStore.js` | Thêm mới | Một nguồn duy nhất `{ files, vhal, scene }` với Command Pattern (do/undo/redo, tối đa 150 bước ≥ 100); các lệnh `addInstance`, `duplicateInstance`, `renameInstance`, `moveInstance`, `rotateInstance`, `removeInstance` (tự dồn chỉ số slot phía sau cùng loại như `hx711.1` → `hx711.0` trong cùng 1 lệnh Undo mà giữ nguyên ID + tên), `setInstancePin`, `setInstancePinsBatch`, `setI2cBus`, `setInstanceProp`, `setSerial`, `setWire`, `removePowerWire`, `resetToBoardDefault`, `clearToEmptyCircuit`; đồng bộ hai chiều với `vhal.json`/`scene.json`; bảo vệ `scene.json` hỏng (`sceneCorrupt` không ghi đè cho tới khi người dùng xác nhận). |
| `web-ui/workbench2d.js` | Thêm mới | Mặt bàn lắp mạch 2D (SVG tương tác theo tọa độ mm): board nằm ở tâm `(0, 0)` cùng header chân + thanh nguồn `3V3`/`5V`/`GND`; kéo thả linh kiện quanh board (snap 5 mm), xoay theo bước 90°; vẽ dây tín hiệu theo `connections` kết hợp màu và điểm gấp `via` từ `scene.wires`; hỗ trợ dây nguồn trang trí (`to: "3V3"\|"5V"\|"GND"`) có nhãn rõ `"Dây nguồn (chỉ để vẽ)"`; linh kiện nối dở (`slot: null`) hiện viền đứt nét + nhãn `"Chưa nối"`. |
| `web-ui/wiring.js` | Viết lại | 100% sinh động từ danh mục `GET /api/parts` (bỏ toàn bộ hard-code loại linh kiện và giới hạn `max`). Thư viện linh kiện làm mờ và ghi lý do khi đủ `max`, gắn nhãn `"chưa chạy trên Firmware thật"` khi engine đang chọn thiếu `feature`, ẩn hoàn toàn trên `generic`. Mỗi dòng bảng đấu dây là một instance có ô đổi tên + `#id`, lọc chân theo `need` / `caps` của board, sinh ô thuộc tính từ `props`, hiển thị `issues` từ `POST /api/wiring/check` đúng dòng + đúng ô (`slot` + `role`) và lỗi toàn cục (`slot: null`) ở đầu bảng; ghi chú bus I2C dùng chung; giữ ô chọn `serial` cho STM32. |
| `web-ui/project.js` | Sửa | Cho phép `scene.json` (tối đa 256 KB) đi qua bộ lọc file mở thư mục / zip / kéo-thả theo mục 16.4, vẫn từ chối các file `.json` khác. |
| `web-ui/board.js` | Sửa | Thêm `applyInstanceNames(instances)` để các widget trên Virtual Hardware Board hiển thị tên instance tùy biến; thêm `getCurrentSensorEvents(wiring)` để gửi lại giá trị hiện tại của mọi cảm biến theo slot mới sau khi Run với đấu dây đã đổi. |
| `web-ui/index.html` | Sửa | Nạp `projectStore.js` và `workbench2d.js`; bổ sung nút `Undo`, `Redo`, `Mạch trống`, banner cảnh báo `scene.json` hỏng kèm nút xác nhận ghi đè, khung `#part-library` và `#workbench-2d` trong `#wiring-panel` (mặc định đóng để giữ nguyên bố cục 1366×768). |
| `web-ui/styles.css` | Sửa | Style cho Thư viện linh kiện, Mặt bàn 2D, thanh thanh tra dây/linh kiện, dòng bảng đấu dây có tên + `#id` + highlight lỗi inline, banner `scene.json` hỏng, và responsive 420 px không tràn ngang. |
| `web-ui/app.js` | Sửa | Gọi `GET /api/parts` khi khởi động; gắn `ProjectStore` + `WiringEditor` + `Workbench2D`; gọi `POST /api/wiring/check` có debounce (180 ms); phím tắt `Ctrl+Z` / `Ctrl+Y` tách biệt hoàn toàn khỏi lịch sử editor code; cảnh báo trước khi Run trên Firmware thật nếu mạch có linh kiện thiếu `feature`; xuất `.zip` kèm `scene.json`; tự sinh scene cho lab có `lab.wiring` và dự án E1–E4 không có `scene.json`; gửi lại giá trị cảm biến sau `ready` khi đấu dây thay đổi trên cùng board. |
| `web-ui/tests/test_f1_workbench.py` | Thêm mới | Bộ kiểm thử tự động F1 không cần GPU (13 ca qua Chrome CDP với `bridge.server:app` thật). |
| `web-ui/tests/test_e4_l476_hx711_ds3231.py` | Sửa | Cập nhật kỳ vọng toggle emulator của `nucleo_l476rg` đọc động theo `/api/boards` (do E4.2 đã bật Renode cho L476) và thích ứng quy trình thêm HX711 qua Thư viện linh kiện + nút `Tự nối`. |
| `web-ui/ui_f1_workbench_2d.png` | Thêm mới | Ảnh chụp mặt bàn 2D + Thư viện linh kiện + Bảng đấu dây sau khi dựng mạch `Final` từ mạch trống. |

---

## 2. Lệnh kiểm thử và kết quả thực tế

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/project.js; node --check web-ui/projectStore.js; node --check web-ui/workbench2d.js; node --check web-ui/wiring.js; node --check web-ui/board.js; node --check web-ui/app.js
```
Kết quả: **exit code 0 — `ALL JS SYNTAX OK`**.

### 2.2. Bộ kiểm thử F1 (`web-ui/tests/test_f1_workbench.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . web-ui
```
Kết quả thực tế: **13/13 passed (0 skipped, 0 failed)**:
- `[PASS] F1: generic board hides Part Library & 2D Workbench`
- `[PASS] F1: GET /api/parts loaded dynamically into ProjectStore` (`catalogFromServer: True`, `partsCount: 14`)
- `[PASS] F1: Store removes hx711.0 -> remaining keeps ID & name & shifts to hx711.0; Undo/Redo restores all + Ctrl+Z isolated from editor` (`boardWidgetNames: ['Cân Trái', 'Cân Phải']`, `bIdSame: True`, `bNameSame: True`, `bSlotShifted: True`)
- `[PASS] F1: Custom catalog max (hx711=3, led=1) dynamically updates Part Library limits without code edits` (`led: 1/1` mờ & khóa, `hx711` thêm được tới `3/3` rồi khóa)
- `[PASS] F1: ESP32 pin dropdown filters by need/caps (out excludes GPIO34 input_only; adc only lists ADC pins)`
- `[PASS] F1: Debounced POST /api/wiring/check highlights conflicting pins inline at exact slot+role` (`errSelects: 2`, `Chân PA5 đang dùng cho cả LED0 và LED1`)
- `[PASS] F1: Zip round-trip preserves vhal.json & scene.json (JSON-equivalent)` (`entries=['firmware.c', 'scene.json', 'vhal.json']`)
- `[PASS] F1: Legacy E1-E4 project without scene.json opens and auto-generates scene instances` (`15` instances)
- `[PASS] F1: Corrupt scene.json warns and is NOT overwritten until user clicks confirm` (`bannerVisible: True`, `preservedRaw: True`, `bannerAfterConfirm: True`)
- `[PASS] F1: Build Final circuit from empty via Part Library -> draft promotes -> Run -> LCD shows text` (`draftBadgeSeen: True`, `i2cNoteSeen: True`, `instCount: 6`, `svgWires: 12`, LCD: `FINAL W1:250g` / `W2:0g OK`)
- `[PASS] F1: Missing-feature badge on Part Library & pre-Run warning on Firmware thật` (QEMU thiếu `hx711`, hiện nhãn trên Thư viện linh kiện và cảnh báo xác nhận trước khi Run)
- `[PASS] F1: 420px narrow viewport has zero horizontal overflow with Part Library & 2D Workbench open` (`scrollWidth: 405 <= 420`)
- `[PASS] F1: Zero JS runtime errors`

### 2.3. Kiểm thử hồi quy E4 (`web-ui/tests/test_e4_l476_hx711_ds3231.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . <tmp_dir>
```
Kết quả thực tế: **10/10 passed** (bao gồm `USART6`, `LPUART1`, `HX711` x2 + `DS3231`, đồng bộ hai chiều `vhal.json`, và đồng bộ `input_state` sau reload).

### 2.4. Kiểm thử hồi quy tổng (`coordination/ui_check.py`)
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py . <tmp_dir>
```
Kết quả thực tế: **58/58 passed** (0 tiến trình `renode`/`qemu` bị sót sau khi tắt bridge; cả hai ca `E2: nucleo_f446re / nucleo_f411re 05_lcd_dht_sr04 on Renode` đều đạt `T:30.5°C H:65%` / `D:15.0cm` rồi đổi theo `-5.2°C` + `30 cm`).

---

## 2B. Bổ sung sau nghiệm thu lần 1 (G1 & G2)

### Đã sửa
- **G1 — Giá trị widget cảm biến đi theo instance khi lùi chỉ số (`web-ui/board.js`, `web-ui/app.js`):**
  - Theo dõi giá trị các cảm biến theo chỉ số (`hx711`, `adc`, `buttons`) gắn với `instance.id` trong `VirtualBoard` (`instanceSensorState` + `slotInstanceIds`). Khi xóa phần tử đầu (`hx711.0`, `adc.0`, `buttons.0`), phần tử còn lại lùi về slot `0` kéo theo đúng giá trị widget của nó (`50.0 g`, `1234`, `pressed`), và Undo/Redo khôi phục đủ cả 2 kênh; đồng thời lần đầu gắn từ `null` vẫn giữ giá trị `input_state` sau reload trang.
  - Khi bridge broadcast `input_state` đã xóa cache trong lúc `POST /api/run` (`isRunInFlight` / `shouldResyncSensorsOnReady`), UI không ghi đè giá trị đang hiện trên widget bằng `0`, mà gửi lại đúng giá trị hiện tại (`{"type":"weight","ch":0,"mg":50000}`, `adc`, `btn`, `dht`, `distance`, `temp`, `rtc`) ngay khi nhận `ready`.
- **G2 — Đổi board cũng tính là đổi đấu dây (`web-ui/app.js`, `web-ui/board.js`):**
  - Thay điều kiện chỉ so đấu dây trên cùng board bằng `lastRunKey = JSON.stringify({ board: selectedBoardId, wiring: activeWiring || {} })` để đổi board cũng kích hoạt gửi lại giá trị đang hiện trên widget của board mới sau `ready` (hỗ trợ cả `generic`).
- **Mở rộng test (`web-ui/tests/test_f1_workbench.py`):**
  - Bổ sung kiểm tra giá trị widget (không chỉ tên) khi xóa slot `0` và Undo/Redo cho cả `hx711` (`500 g` / `50 g` → `50.0 g`), `adc` (`3000` / `1234` → `1234`), và `buttons` (`released` / `pressed` → `pressed`).

### Kết quả chạy lại tuần tự sau khi sửa G1 & G2
| Bộ kiểm thử | Lệnh | Kết quả |
|---|---|---|
| `test_f1_workbench.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . web-ui` | **13/13 passed** |
| `test_e4_l476_hx711_ds3231.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . <out>` | **10/10 passed** |
| `coordination/f1_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip <out>` | **21/21 passed** |
| `coordination/f1_accept_combos.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . - <out>` | **7/7 passed** |
| `coordination/ui_check.py` | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . <out>` | **58/58 passed** |

---

## 3. Ảnh chụp mặt bàn 2D

Ảnh chụp sau khi dựng mạch `Final` (`LCD 1602 I2C`, `DS3231`, 2× `HX711`, `LED`, `Nút nhấn`, `Serial: USART1`) từ mạch trống trên `NUCLEO-L476RG`:

![Mặt bàn lắp mạch 2D F1](ui_f1_workbench_2d.png)
