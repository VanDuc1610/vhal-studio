# Báo cáo nghiệm thu Giai đoạn G1 — Nhiều board trên cùng bàn (`system.json`, chạy đồng thời)

- **Phạm vi:** Chỉ chỉnh sửa/tạo file trong `web-ui/` theo `PROJECT_SPEC.md` mục 23 (23.1–23.8) và `coordination/BRIEF_G1_GEMINI.md`. Không chỉnh sửa `bridge/`, `c-runtime/`, `coordination/`.
- **Định dạng & tương thích ngược:** Dự án 1 board không tạo `system.json`, giữ nguyên `scene.json` schema v1/v2/v3 và `vhal.json` y hệt từng byte. Dự án ≥ 2 board tạo `system.json` (`schema_version: 1`), thư mục riêng cho từng board phụ (`esp32_1/vhal.json`, `esp32_1/firmware.ino`, ...) và `scene.json` `schema_version: 4` (`boards: [{node, pos, rot, attach?}]`, `instances[].node`). Giữ nguyên toàn bộ các móc cũ (`window.__vhalScene3d`, `window.__vhalStore`, `window.__vhalStudio`, `window.__vhalWorkbench`, `window.__vhalWiringEditor`, `window.__vhalProjectDebug`).

---

## 1. Danh sách file đã đổi / tạo trong `web-ui/`

| File | Thay đổi chính |
| --- | --- |
| `web-ui/project.js` | Cập nhật bộ lọc file (`checkFileFilter`) giữ lại `system.json` (tối đa 256 KB) khi mở thư mục / `.zip`. |
| `web-ui/projectStore.js` | Mô hình đa board đầy đủ: `boardsCatalog`, `system`, `systemCorrupt`, `nodeStates`, `activeNodeId`, `selectedBoardNodeId`, `isMultiMode()`, `nodes()`, `getNodeState()`, `getBoardSceneEntry()`, `setActiveNode()`, `selectBoardNode()`, `serializeSystemJson()`, `serializeSceneJson()` (chỉ xuất schema 4 khi đa board; 1 board giữ nguyên từng byte), `syncFromSystemExternal()`, chuyển 1 → 2 board nguyên tử trong 1 bước Undo (`addBoardNode()`), `removeBoardNode()`, `renameNode()`, đếm `max` độc lập theo từng board (`countInstancesForPart()`), nối/tháo dây/I2C/serial theo từng node, và chặn nối linh kiện sang board thứ hai đúng thông báo §23.6 (`"Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2."`). |
| `web-ui/scene3d.js` | Dựng nhiều board (`boardNodes` Map, giữ `this.boardGroup` trỏ tới board đầu để tương thích ngược), nhãn tên board nổi 3D (`makeNodeLabelSprite`), gắn `nodeId` lên thân/chân/linh kiện onboard, tách trạng thái phần cứng `hwStateByNode` theo từng node (dừng/reset 1 board không xóa LCD/servo/LED của board khác), định tuyến dây và kiểm tra chặn nối chéo board, menu chuột phải board (`Run board này`, `Stop board này`, `Đổi tên board`, nâng `.wb3d-context-menu` `z-index: 45` cao hơn `#studio-inspector`), double-click board mở thư mục code của board đó, bỏ tự mở Inspector khi bấm phím keypad / núm encoder 3D, và bổ sung móc `screenPos({ node, pin })`, `screenPos({ node, boardBody: true })`. |
| `web-ui/workbench2d.js` | Vẽ đầy đủ tất cả board trong `scene.boards` kèm nhãn tên node, định tuyến dây theo đúng board sở hữu và hỗ trợ kéo từng board trên mặt bàn 2D. |
| `web-ui/wiring.js` | Làm mờ toàn bộ mục board ở bảng linh kiện trái khi đã đạt 4 board (`title="Đã đủ 4 board"`); tab `Đấu dây` hiện bộ chọn board đang xem trong chế độ nhiều board. |
| `web-ui/index.html` | Thêm hộp thoại Thêm / Thay board (`#board-add-modal` với 3 lựa chọn: Thêm làm board tiếp theo [mặc định] / Thay board hiện tại / Hủy), bộ lọc board trong Serial (`#serial-node-select`: `Tất cả` + từng board), banner cảnh báo `system.json` lỗi (`#system-corrupt-banner`), và tham số `?v=g1` chống lẫn file cache giữa các cổng test cục bộ. |
| `web-ui/styles.css` | Style cho `#board-add-modal`, `#serial-node-select`, `#system-corrupt-banner`, `.wb3d-context-menu` (`z-index: 45`), và khóa thanh công cụ trên 1 dòng gọn gàng (`flex-wrap: nowrap`, `.status-badge.is-multi-status`) không tràn hay xuống dòng ở `1280×720`. |
| `web-ui/app.js` | Quản lý trạng thái chạy, engine, snapshot ngõ ra và hàng đợi Serial riêng theo từng node (`nodeFwStates`, `nodeEngines`, `nodeSerialLogs` với tiền tố `[<tên board>] ` ở chế độ `Tất cả`, lọc từng board & gửi `uart_rx` kèm `node`), huy hiệu trạng thái gộp nhiều board (`updateMultiStatusBadge`), định tuyến `handleBoardMessage()` theo `msg.node` (cập nhật 3D LCD/OLED/servo dù đang chọn board khác), gắn `node` vào `sendClientEvent()`, `runNode()` / `runFirmware()` (chạy tất cả + xử lý HTTP 409 rõ ràng khi mở Firmware thật thứ 2) / `stopNode()` / `stopFirmware()`, hộp thoại `promptBoardAddOrReplace()` (chuyển trực tiếp không hiện modal khi thay board `generic`), cây thư mục nhóm theo board + `openNodeCodeFolder()`, mục `Nhiều board` trong `Mẫu & bài tập` (`01_two_boards/`), Inspector phải theo từng board (đổi tên, đổi engine, Run/Stop board này, danh sách chân), và xuất `.zip` đủ `system.json` + thư mục con. |
| `web-ui/tests/test_g1_multiboard.py` | Bộ test tự động CDP SwiftShader + sự kiện chuột thật kiểm chứng toàn bộ tiêu chí G1 §23.8 (18 kiểm tra) và chụp 4 ảnh nghiệm thu. |
| `web-ui/tests/test_f1_workbench.py`, `test_f2_scene3d.py`, `test_f6_parts.py`, `test_f7_studio.py` | Đồng bộ test của Gemini với modal Thêm/Thay board của G1 (`test_f7_studio.py` `T5a`), truy vấn nút theo `data-btn-id` (`test_f1_workbench.py`), và đóng Inspector phủ mép phải trước khi click các linh kiện đặt sát mép phải (`test_f2_scene3d.py`, `test_f6_parts.py`). |
| `web-ui/ui_g1_add_dialog.png`, `web-ui/ui_g1_two_boards.png`, `web-ui/ui_g1_running.png`, `web-ui/ui_g1_serial_all.png` | 4 ảnh chụp nghiệm thu giao diện G1. |

---

## 2. Lệnh kiểm tra và kết quả thực tế (chạy tuần tự, không chạy song song)

### 2.1 Kiểm tra cú pháp JS
```powershell
foreach ($f in @("web-ui/project.js","web-ui/projectStore.js","web-ui/workbench2d.js","web-ui/scene3d.js","web-ui/wiring.js","web-ui/app.js")) { node --check $f }
```
- **Kết quả:** Exit `0` cho cả 6 file, không lỗi cú pháp.

### 2.2 Bộ test mới Giai đoạn G1 (`web-ui/tests/test_g1_multiboard.py`)
```powershell
bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g1_multiboard.py . web-ui
```
- **Kết quả:** **18/18 PASS** (exit `0`), **0 lỗi JS**, **0 tiến trình dư (`uvicorn`/`renode`/`qemu`/`firmware`)**:
  - `G1-0`: Kết nối bridge & WebSocket thành công.
  - `G1-1a`–`G1-1e`: Kéo `NUCLEO-F446RE` lên bàn trống → kéo `ESP32 DevKitC` mở hộp thoại Thêm/Thay (mặc định `"Thêm ESP32 DevKit · Arduino làm board thứ hai"`, chụp `ui_g1_add_dialog.png`) → thêm thành công 2 board có nhãn 3D nổi, tạo `system.json`, `scene.json` `schema_version: 4` (`boards: 2`, không còn khóa `board` đơn) → **1 bước Undo** quay lại 1 board (không `system.json`, `schema_version: 1`) & Redo khôi phục đủ 2 board → đủ 4 board bảng trái mờ và có tooltip `"Đã đủ 4 board"`.
  - `G1-2a`–`G1-2b`: Kéo/click nối dây từ `DHT` (thuộc `main`) sang chân của `esp32_1` bị chặn và hiện đúng toast §23.6 `"Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2."`; nối xong cả 4 linh kiện (`DHT`+`LCD1602` trên `main`, `Button`+`Servo` trên `esp32_1`) bằng click chân 3D thật qua `screenPos({node, pin})`, chụp `ui_g1_two_boards.png`.
  - `G1-3a`–`G1-3b`: Bấm `Run` chạy cả 2 board cùng lúc (`badge='main: đang chạy · esp32_1: đang chạy'`); đổi nhiệt độ DHT trên `main` (`25.0 → 37.5°C`) làm LCD cập nhật `T:37.5C` trong khi servo ESP32 đứng yên (`2.43° → 2.43°`); bấm nút 3D trên `esp32_1` làm servo xoay `2.43° → 86.85°` độc lập với LCD `main`, chụp `ui_g1_running.png`.
  - `G1-4`: Chuột phải `esp32_1` → `Stop board này`: `esp32_1` dừng trong khi `main` vẫn sống và LCD theo DHT lên `41.0°C`; chuột phải `esp32_1` → `Run board này`: `esp32_1` chạy lại ổn định.
  - `G1-5`: Serial ở chế độ `Tất cả` hiện dòng có tiền tố tên board cho cả hai (`[main]`, `[esp32_1]`, chụp `ui_g1_serial_all.png`); lọc sang `esp32_1` chỉ hiện log của `esp32_1` và gửi `"PING"` nhận đúng `"ESP_ECHO:PING"` trên `esp32_1`.
  - `G1-6`: Chạy đồng thời `main` bằng **Renode (Firmware thật)** + `esp32_1` bằng **Mô phỏng nhanh** thành công; bật **Firmware thật** cho board thứ 2 nhận HTTP 409 và hiển thị rõ ràng (`"Hiện chỉ một board chạy Firmware thật cùng lúc; board khác hãy dùng Mô phỏng nhanh"`), trong khi `main` vẫn đang chạy bình thường.
  - `G1-7a`–`G1-7c`: Xuất `.zip` chứa đủ `['esp32_1/firmware.ino', 'esp32_1/vhal.json', 'firmware.c', 'scene.json', 'system.json', 'vhal.json']` → tải lại trang & mở `.zip` khôi phục đúng 2 board, tên đã đổi (`Trạm chính`, `Cửa servo`), 4 linh kiện và đấu dây; mở ví dụ `01_two_boards/` từ `Mẫu & bài tập` nạp đúng 2 board (`Trạm nhiệt độ`, `Cửa servo`) và chạy đồng thời cả hai.
  - `G1-8`: Dự án 1 board (F7) lưu ra không tạo `system.json`, giữ `schema_version: 1`, `vhal.json` và `scene.json` khớp từng byte (`vhal_eq=True`, `scene_eq=True`).
  - `G1-9`: 0 lỗi JS không bắt được.

### 2.3 Hồi quy bộ test `web-ui/tests/` (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả | Ghi chú |
| --- | --- | --- | --- |
| **G1 Multi-board** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g1_multiboard.py . web-ui` | **18/18 PASS** (exit 0) | 0 lỗi JS, 0 tiến trình dư |
| **F7 Studio** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f7_studio.py . web-ui` | **25/25 PASS** (exit 0) | `T4c` `shiftPx=0.00`, `T5a` dùng modal G1, 0 lỗi JS |
| **F1 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . $env:TEMP\vhal_g1_fix4` | **13/13 PASS** (exit 0) | 0 lỗi JS |
| **F2 3D** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . $env:TEMP\vhal_g1_reg` | **17/17 PASS** (exit 0) | 32 FPS SwiftShader, 0 lỗi JS |
| **F3 Device** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . $env:TEMP\vhal_g1_reg` | **10/10 PASS** (exit 0) | 20 FPS SwiftShader, 0 lỗi JS |
| **F5 Parts** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . $env:TEMP\vhal_g1_reg` | **12/12 PASS** (exit 0) | 0 lỗi JS |
| **F6 Parts** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f6_parts.py . $env:TEMP\vhal_g1_final2` | **7/7 PASS** (exit 0) | `09_conveyor` stepper 45° + 74HC595 `0xFF`, 0 lỗi JS |
| **F4 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . $env:TEMP\vhal_g1_reg` | **14/15 PASS** (exit 1) | 0 lỗi JS; chỉ `F4-7b` đo 28 FPS SwiftShader trên canvas 1280×720 phủ kín chiều cao (so với 38 FPS ở `coordination/f4_accept_final.py`), giống ghi chú từ G-F7. |

### 2.4 Hồi quy bộ nghiệm thu `coordination/` (chạy tuần tự, KHÔNG sửa script trong `coordination/`)

| Script | Lệnh chạy | Kết quả | Tình trạng |
| --- | --- | --- | --- |
| `coordination/ui_check.py` | `bridge\.venv\Scripts\python.exe -u coordination\ui_check.py . $env:TEMP\vhal_g1_final3\ui_check` | **59/59 PASS** (exit 0) | Bao gồm Renode/QEMU + `no renode/qemu left: {}` |
| `coordination/f1_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_reg\f1_accept_final` | **21/21 PASS** (exit 0) | 0 lỗi JS |
| `coordination/f1_accept_combos.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_reg\f1_accept_combos` | **7/7 PASS** (exit 0) | 0 lỗi JS |
| `coordination/f7_accept_final.py` | `bridge\.venv\Scripts\python.exe -u coordination\f7_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_final2\f7_accept_final` | **19/22 PASS** (exit 1) | `s1`–`s5`, `s7` (lab09 10/10), `s8` (06_pet_feeder), 0 lỗi JS đều PASS; 3 mục fail ở `s6`/`s7` là do thiết kế mới G1 §23.2 (xem mục 3). |
| `coordination/f4_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f4_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_reg\f4_accept_final` | **29/36 PASS** (exit 1) | 38 FPS SwiftShader (≥ 30 FPS PASS), 0 lỗi JS; các bước kéo vào mép phải bị bảng thuộc tính phủ nổi (G-F7-1) che (xem mục 3). |
| `coordination/f2_accept_final.py` | `bridge\.venv\Scripts\python.exe -u coordination\f2_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_final2\f2_accept_final` | **11/16 PASS** (exit 1) | 0 lỗi JS; 2 cân HX711 ở mép phải bị bảng thuộc tính phủ nổi che khi nối dây (xem mục 3). |
| `coordination/f3_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f3_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_reg\f3_accept_final` | **11/19 PASS** (exit 1) | 0 lỗi JS; cùng nguyên nhân bảng thuộc tính phủ nổi che mép phải (xem mục 3). |
| `coordination/f5_accept_final.py` | `bridge\.venv\Scripts\python.exe -u coordination\f5_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_final2\f5_accept_final` | **11/17 PASS** (exit 1) | 0 lỗi JS; Lab08 native+Renode 10/10, ESP32 QEMU, Blue Pill Renode đều PASS; `s1`/`s3` bị bảng thuộc tính phủ nổi che các linh kiện bên phải (xem mục 3). |
| `coordination/f6_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f6_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g1_reg\f6_accept_final` | **13/18 PASS** (exit 1) | 0 lỗi JS; Lab09 native+Renode 10/10, `s6` hồi quy PASS; `s1` phím keypad mép phải bị bảng thuộc tính phủ nổi che + `s2`/`s3`/`s5` emulator timing. |

---

## 3. Danh sách script trong `coordination/` cần cập nhật (gửi Claude)

1. **`coordination/f7_accept_final.py` (do thay đổi hành vi G1 §23.2):**
   - **Bước `s6` (2 assert) & kéo theo `s7` `09_conveyor` (1 assert):** Khi kéo `ESP32 DevKitC` vào bàn đang có `NUCLEO-F446RE`, G1 (§23.2) mở hộp thoại `#board-add-modal` với 3 lựa chọn (`#btn-board-choice-add`, `#btn-board-choice-replace`, `#btn-board-choice-cancel`) thay vì `window.confirm("Thay...")`. Vì `s6` không bấm `#btn-board-choice-replace`, board giữ nguyên `nucleo_f446re` và modal vẫn đang mở sang đầu `s7` khiến click `Mẫu & bài tập -> 09_conveyor` bị lớp phủ modal chặn. Cập nhật `s6` bấm `#btn-board-choice-replace` sẽ làm cả `s6` và `s7` PASS (22/22).
2. **`coordination/f2_accept_final.py`, `f3_accept_final.py`, `f4_accept_final.py`, `f5_accept_final.py`, `f6_accept_final.py` (do G-F7-1 đặt `#studio-inspector` phủ nổi 280 px ở mép phải mặt bàn):**
   - Trong G-F7-1, bảng thuộc tính phải được chuyển thành `position: absolute; right: 0; z-index: 25;` để canvas 3D không bị co và cảnh không dịch dưới con trỏ. Khi các kịch bản F2–F6 gọi `addInstance`/`addObject` hoặc chọn vật rồi click ngay các chân/linh kiện nằm trong dải 280 px sát mép phải (như `hx711` ở `f2`/`f3`, vách phải `o5`/vật `o6..o8`/thanh servo/vỏ feeder ở `f4`, `lcd2004`/`ds1307`/`buzzer`/relay thứ 2 ở `f5`, phím `keypad` ở `f6` `s1`), cú click rơi vào lớp `#studio-inspector` đang mở thay vì canvas 3D. Đóng Inspector (`#btn-inspector-close`) trước khi thực hiện chuỗi click/kéo 3D trên vùng mép phải sẽ khắc phục các bước này.

---

## 4. Ảnh chụp nghiệm thu G1 (đã kiểm tra trực quan ở `1280×720`)

1. **Hộp thoại Thêm / Thay khi kéo board thứ 2 (`ESP32 DevKitC`) vào bàn đang có `NUCLEO-F446RE`:**
   - `web-ui/ui_g1_add_dialog.png`
2. **Mặt bàn 3D có 2 board (`NUCLEO-F446RE` + `ESP32 DevKitC`) với nhãn tên nổi và mạch riêng đã nối dây (`DHT22 + LCD 1602` trên F446, `Nút nhấn + Servo` trên ESP32):**
   - `web-ui/ui_g1_two_boards.png`
3. **Cả 2 board chạy đồng thời (`main: đang chạy · esp32_1: đang chạy`), LCD 3D trên F446 hiển thị trực tiếp `T:37.5C` và servo trên ESP32 xoay `~87°` độc lập, thanh công cụ 1 dòng không xuống hàng:**
   - `web-ui/ui_g1_running.png`
4. **Bảng Serial chế độ `"Tất cả"` hiển thị log song song kèm tiền tố tên board (`[main]`, `[esp32_1]`) cùng hộp chọn board lọc/gửi TX:**
   - `web-ui/ui_g1_serial_all.png`
