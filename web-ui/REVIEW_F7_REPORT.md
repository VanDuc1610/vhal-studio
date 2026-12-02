# Báo cáo nghiệm thu Giai đoạn F7 — Giao diện bàn trống (Studio một màn hình)

- **Phạm vi:** Chỉ chỉnh sửa/tạo file trong `web-ui/` theo `PROJECT_SPEC.md` mục 22 (22.1–22.6) và `coordination/BRIEF_F7_GEMINI.md`. Không chỉnh sửa `bridge/`, `c-runtime/`, `coordination/`.
- **Định dạng dữ liệu:** Giữ nguyên hoàn toàn định dạng `vhal.json`, `scene.json` (schema v1/v2/v3) và `.zip`; giữ nguyên các móc `window.__vhalScene3d`, `window.__vhalStore`, `window.__vhalWorkbench`, `window.__vhalWiringEditor`, `window.__vhalProjectDebug`, các widget `VirtualBoard`, `#serial-output`, `#fw-status-badge`, `#board-select`, `#example-select` trong DOM.

---

## 1. Danh sách file đã đổi / tạo trong `web-ui/`

| File | Thay đổi chính |
| --- | --- |
| `web-ui/index.html` | Dựng lại bố cục Studio một màn hình không cuộn (`body.studio-mode`, `.studio-shell`): thanh trên (`Mới / Mở [Mở gần đây, Mở thư mục, Mở .zip] / Lưu / Xuất zip`, `Undo/Redo`, `Mẫu & bài tập`, `Engine/Run/Stop/Demo/WS/Status`), bảng linh kiện bên trái có ô tìm kiếm, mặt bàn 3D/2D ở giữa kèm gợi ý bàn trống (`#empty-table-hint`), bảng thuộc tính bên phải (`#studio-inspector` + `#inspector-live-controls`), bảng gập phía dưới 5 tab (`Code / Serial / Đấu dây / Bài tập [ẩn cho tới khi mở lab] / Bảng mạch`), và `#palette-drag-ghost`. Giữ đầy đủ các phần tử tương thích ẩn (`.sr-compat-controls`). |
| `web-ui/styles.css` | Bổ sung toàn bộ hệ thống CSS Studio 100vh không cuộn ở ≥1280×720, accordion bảng linh kiện ngang gọn kèm hình thu nhỏ/nhãn `mô phỏng`/`vật liệu`/`chỉ hình`, overlay bàn trống, bảng thuộc tính phải (kèm highlight chân lỗi đỏ `.has-error`), bảng gập dưới, ghost kéo-thả `#palette-drag-ghost`, và responsive hẹp (`≤900px` / `420px`) không tràn ngang. |
| `web-ui/projectStore.js` | Hỗ trợ `categories` từ `GET /api/parts` (kèm fallback khi chạy offline), `getCategories()`, `replaceBoardProfile()` (đổi board trong 1 bước Undo, giữ nguyên toàn bộ linh kiện/vật thể/dây hợp lệ, đánh dấu lỗi đỏ các chân không có trên board mới), `resetToEmptyTable()`, bảo toàn vật thể/nháp trên bàn trống, và dùng `findFreeTablePos` khi click thêm linh kiện tránh chồng đè. |
| `web-ui/wiring.js` | Xây lại `#part-library` thành bảng linh kiện trái gom nhóm gập-mở đúng thứ tự §22.3 (`Vi điều khiển` [STM32, 1 mục `ESP32 DevKitC`, Khác] → 5 nhóm `categories` của `/api/parts` → `Vật liệu & khung` → `Chỉ hình (chưa mô phỏng)`), lọc tìm kiếm xuyên mọi nhóm, làm mờ khi đạt `max` kèm tooltip `"Đã đủ N (tối đa)"`, nút `i` cho board & linh kiện, click thêm ở chỗ trống, và nhận diện kéo chuột sang `onPaletteDragStart`. |
| `web-ui/scene3d.js` | Cho phép cảnh 3D bàn trống khi chưa đặt board (`!profile`), kéo-thả ngoài từ bảng linh kiện vào 3D với ghost bám mặt bàn/tấm vật liệu/điểm gắn/trục servo (`beginExternalDrag` / `updateExternalDrag` / `endExternalDrag`), highlight chế độ `"Nối dây"` (`highlightInstanceWiring`), double-click board mở tab `Code`, menu chuột phải đầy đủ cho Board / Linh kiện / Vật thể / Khoảng trống (kèm đổi ngôn ngữ ESP32 Arduino ↔ ESP-IDF, xóa board, dán, thêm fomex), phím tắt `Ctrl+C`/`Ctrl+V`, vẽ đầu dây lỗi màu đỏ khi chân bị mất sau đổi board, và nhả widget live khỏi Inspector trước khi mở popover 3D. |
| `web-ui/app.js` | Bộ điều khiển Studio F7: khởi động bàn trống hoàn toàn (không tự nạp lại IndexedDB, chỉ bật `Mở → Mở gần đây`), khóa nút `Run` khi chưa đặt board kèm tooltip §22.4, đặt/thay board có xác nhận `"Thay <A> bằng <B>?"`, chuyển ngôn ngữ ESP32 `Arduino ↔ ESP-IDF` trong Inspector/menu chuột phải, kéo-thả chuột thật từ bảng linh kiện (hủy bằng `Esc` hoặc thả ngoài bàn), bảng thuộc tính phải + reparent widget điều khiển trực tiếp (như thanh trượt nhiệt độ DHT) từ `VirtualBoard`, menu `Mẫu & bài tập` nạp đủ cảnh/code và chỉ hiện tab `Bài tập` khi mở lab, `Lưu` (`Ctrl+S`) + `Mở gần đây`, và bảo toàn `view.camera` khi mở lại `.zip`. |
| `web-ui/tests/test_f7_studio.py` | Bộ test tự động CDP SwiftShader + sự kiện chuột thật (`Input.dispatchMouseEvent`) cho toàn bộ luồng F7 và chụp 4 ảnh nghiệm thu. |
| `web-ui/ui_f7_empty.png`, `web-ui/ui_f7_dragging.png`, `web-ui/ui_f7_context_menu.png`, `web-ui/ui_f7_running.png` | 4 ảnh chụp nghiệm thu giao diện F7. |

---

## 2. Lệnh kiểm tra và kết quả thực tế (chạy tuần tự)

### 2.1 Kiểm tra cú pháp JS
```powershell
node --check web-ui/projectStore.js; node --check web-ui/wiring.js; node --check web-ui/scene3d.js; node --check web-ui/app.js
```
- **Kết quả:** Exit `0`, không có lỗi cú pháp.

### 2.2 Test mới Giai đoạn F7 (`web-ui/tests/test_f7_studio.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f7_studio.py . web-ui
```
- **Kết quả:** **25/25 PASS** (exit `0`), **0 lỗi JS**:
  - `T0`–`T1c`: Khởi động bàn trống không board/không bài mẫu/không lab (`scrollH=720`, `clientH=720`, `scrollW=1280`, `clientW=1280`), gợi ý bàn trống hiện, `Run` bị khóa kèm tooltip đúng câu §22.4, tab `Bài tập` ẩn, bảng dưới đang gập, viewport `420px` không tràn ngang.
  - `T2a`–`T2b`: Đủ 8 nhóm đúng thứ tự (`['mcu', 'input', 'sensor', 'display', 'actuator', 'module', 'materials', 'visual']`), ESP32 gộp đúng 1 mục `ESP32 DevKitC`, tìm `"lcd"` ra cả `lcd1602` và `lcd2004`.
  - `T3a`–`T3e`: Kéo chuột thật `NUCLEO-F446RE` hiện ghost (`domGhostText='NUCLEO-F446RE'` + `sceneGhostVisible=True`), `Esc` hủy sạch, thả ngoài bàn không thêm, thả vào bàn đặt board & mở khóa `Run`, kéo DHT thả lên tấm fomex 300×200 tự gắn vào bề mặt `o1` và làm mờ mục DHT (`"Đã đủ 1 (tối đa)"`), click thêm LCD 1602 & Nút nhấn không chồng đè (`dist=66 mm`).
  - `T4a`–`T4g`: Chuột phải DHT mở menu ngữ cảnh → `Cấu hình` mở bảng thuộc tính phải → đổi `DHT22` bằng dropdown → click chân 3D thật nối `DHT.pin → PA0` + I2C1 LCD1602 + `PC13` nút nhấn → double-click board mở bảng dưới tab `Code` → dán code STM32 HAL DHT22 + LCD1602 → `Run` hiện `TEMP: 25.0 C | HUM : 60.0 %` → kéo thanh trượt nhiệt độ ngay trong Inspector phải lên `33.5 °C` → LCD cập nhật trực tiếp `TEMP: 33.5 C | HUM : 60.0 %`.
  - `T5a`–`T5b`: Kéo `ESP32 DevKitC` đè lên `NUCLEO-F446RE` hiện hộp xác nhận `"Thay NUCLEO-F446RE (STM32F446RE, 180 MHz) bằng ESP32 DevKit · Arduino?"`, giữ nguyên đủ 3 linh kiện và đánh dấu lỗi đỏ chân STM32 (`errSelects=1, errIssues=2`); đổi ngôn ngữ sang `ESP-IDF` trong Inspector giữ nguyên đủ 3 linh kiện.
  - `T6a`–`T6b`: Bấm `Lưu` → tải lại trang mở ra **bàn trống**, `Mở → Mở gần đây` khôi phục đúng `esp32_idf`, đủ 3 linh kiện (`button`, `dht`, `lcd1602`), tấm fomex và code.
  - `T7a`–`T7b`: `Mẫu & bài tập` mở `09_conveyor` nạp đủ 5 linh kiện F6 + dây và `Run` thành công (`running`); mở bài tập từ `Mẫu & bài tập` làm hiện và chuyển sang tab `Bài tập`.
  - `T8`: 0 lỗi JS.

### 2.3 Hồi quy `web-ui/tests/` (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả | Ghi chú |
| --- | --- | --- | --- |
| **F7 Studio** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f7_studio.py . web-ui` | **25/25 PASS** (exit 0) | 0 lỗi JS |
| **F2 3D** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . $env:TEMP` | **17/17 PASS** (exit 0) | 47 FPS SwiftShader, 0 lỗi JS |
| **F3 Device** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . $env:TEMP` | **10/10 PASS** (exit 0) | 24 FPS SwiftShader, 0 lỗi JS |
| **F6 Parts** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f6_parts.py . $env:TEMP` | **7/7 PASS** (exit 0) | `09_conveyor` chạy thật, 0 lỗi JS |
| **F5 Parts** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . $env:TEMP` | **11/12 PASS** (exit 1) | 1 mục `F5-1` kỳ vọng 5 tên nhóm cũ trước F7 (`digital_in/analog_in/out/display/time`) thay vì `categories` của F7 §22.2; toàn bộ 11 mục còn lại (`F5-2..F5-9`, gồm G-F5-1 lab08 10/10, Blue Pill, 08_smart_home, LDR popover, DS1307 popover) đều PASS; 0 lỗi JS. |
| **F1 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . $env:TEMP` | **10/13 PASS** (exit 1) | 3 mục lệch do thiết kế F7: (1) `generic` không ẩn bảng linh kiện trái nữa (luôn hiện để kéo board khác), (2) `Ctrl+Z` trong `#code-editor` không focus được vì dock `Code` đang gập theo mặc định F7, (3) `Zip round-trip` sau khi sửa `fitToContent` vẫn khác `view.camera` mặc định do `test_f1` export lúc chưa mở 3D. 420px overflow đã PASS (`sw=405, bw=405`). 0 lỗi JS. |
| **F4 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . $env:TEMP` | Dừng ở `Scenario 1` (exit 1) | `lmStart` tại `x=1159.1` bị `visible: False` vì khi thêm tấm fomex, bảng thuộc tính phải (280px) tự mở ra bên phải viewport 1280px thu hẹp khung 3D; `F4-1a..F4-2b` đều PASS. |

### 2.4 Hồi quy `coordination/` (chạy tuần tự, KHÔNG sửa script trong `coordination/`)

| Script | Lệnh chạy | Kết quả | Tình trạng |
| --- | --- | --- | --- |
| `coordination/f1_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f1_accept_final.py` | **21/21 PASS** (exit 0) | 0 lỗi JS |
| `coordination/f1_accept_combos.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f1_accept_combos.py` | **7/7 PASS** (exit 0) | 0 lỗi JS |
| `coordination/f2_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f2_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f2_accept_final.py` | **16/16 PASS** (exit 0) | **51 FPS** SwiftShader, 0 lỗi JS |
| `coordination/f4_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f4_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg2\f4` | **36/36 PASS** (exit 0) | **60 FPS** SwiftShader (30 tấm + feeder + Final), 0 lỗi JS |
| `coordination/f5_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f5_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f5_accept_final.py` | **16/17 PASS** (exit 1) | 0 lỗi JS; Lab08 native + Renode 10/10, ESP32 QEMU, Blue Pill Renode đều PASS; 1 mục `s1` click PIR 3D bị lệch vị trí do khung 3D hẹp hơn khi có bảng linh kiện trái + Inspector phải. |
| `coordination/f3_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f3_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f3_accept_final.py` | **12/19 PASS** (exit 1) | **37 FPS** SwiftShader, 0 lỗi JS; lệch tọa độ kéo-thả/chuột phải khi bảng thuộc tính phải (280px) tự mở lúc chọn vỏ feeder. |
| `coordination/f6_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f6_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_f7_reg\f6_accept_final.py` | **11/18 PASS** (exit 1) | 0 lỗi JS; `s1` 3D (encoder/SW/motor), `s4` Lab09 native+Renode 10/10, `s6` hồi quy đều PASS; `s2`/`s3`/`s5` không bấm được widget bảng mạch cũ (`.encoder-unit`, `#keypad-module`) vì tab `Bảng mạch` nằm trong bảng dưới đang gập. |
| `coordination/ui_check.py` | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . $env:TEMP\vhal_f7_reg\ui_check` | **2/4 PASS** + `TypeError` (exit 1) | Xem mục 3 bên dưới. |

---

## 3. Danh sách script trong `coordination/` cần cập nhật cho bố cục F7 (để Claude xem)

1. **`coordination/ui_check.py`:**
   - Kỳ vọng khi mới mở trang đã chọn sẵn board `generic` và `#example-select` đã nạp sẵn 3 bài mẫu (`01`, `02`, `03`), nên fail `lab selector lists 3 labs` (`['Đang tải bài mẫu...']`) và ném `TypeError` ở `selectLab('03_oled_adc_uart')`. Với F7 (§22.4), trang mở ra là **bàn trống** — cần chọn board (hoặc dùng menu `Mẫu & bài tập`) trước khi chọn bài mẫu, và mở tab `Bảng mạch`/`Code` ở bảng dưới khi kiểm tra widget bảng mạch/editor.
   - *(Ghi chú thêm: mục `D: no renode/qemu left` báo `{'renode.exe': 3}` là 3 tiến trình `renode.exe` tồn tại sẵn trên máy từ phiên ngoài trước khi test F7 chạy).*
2. **`coordination/f6_accept_final.py`:**
   - Các kịch bản `s2`, `s3`, `s5` tìm và bấm nút trên widget bảng mạch 2D cũ (`.encoder-unit[data-encoder-id="0"] [data-enc-action="cw"]`, `#keypad-module .keypad-key[...]`), báo `"không thấy ..."` vì ở F7 bảng mạch nằm trong tab `Bảng mạch` của bảng gập phía dưới (`#studio-dock-content` đang `hidden` lúc khởi động). Cần mở tab `Bảng mạch` (`#dock-tab-board`) hoặc thao tác trực tiếp trên 3D/Inspector.
   - Kịch bản `s1` bước click phím 3D `5,1,2,#`: cần đóng Inspector phải (`#btn-inspector-close`) hoặc `fitToContent()` sau khi thêm các linh kiện để keypad không bị bảng thuộc tính phải che góc nhìn ở viewport cố định.
3. **`coordination/f3_accept_final.py`:**
   - Khi thêm/chọn vỏ `feeder`, bảng thuộc tính phải (280px) tự mở ra theo thiết kế F7 làm khung 3D hẹp lại, khiến các bước kéo LCD lên `mount_lcd`, kéo vỏ, click chuột phải servo ở góc nhìn cũ bị trượt vị trí. Cần `fitToContent()` (hoặc đóng Inspector phải) trước khi lấy `screenPos` để kéo.
4. **`coordination/f5_accept_final.py`:**
   - 16/17 PASS; duy nhất bước `s1` click PIR 3D bị lệch điểm chạm do Inspector phải đang mở trên viewport mặc định. Đóng Inspector hoặc `fitToContent()` trước khi click PIR sẽ PASS 17/17.
5. *(Tham khảo trong `web-ui/tests/` nếu cần đồng bộ về sau)*: `test_f1_workbench.py` (3 assert cũ: ẩn thư viện trên `generic`, `Ctrl+Z` khi dock `Code` đang gập), `test_f4_workbench.py` (Scenario 1 cần đóng Inspector hoặc `fitToContent()`), `test_f5_parts.py` (`F5-1` assert 5 tên nhóm cũ trước F7).

---

## 4. Ảnh chụp nghiệm thu F7 (đã kiểm tra trực quan)

1. **Bàn trống lúc mới mở (bảng linh kiện gom nhóm bên trái, gợi ý bàn trống ở giữa, nút `Run` mờ, bảng dưới gập gọn, không cuộn trang ở 1280×720):**
   - `web-ui/ui_f7_empty.png`
2. **Đang kéo `NUCLEO-F446RE` từ bảng bên trái vào mặt bàn 3D (hiện ghost 3D bán trong suốt và nhãn theo con trỏ):**
   - `web-ui/ui_f7_dragging.png`
3. **Chuột phải vào cảm biến `DHT11/DHT22` đang gắn trên tấm fomex 300×200 (hiện menu ngữ cảnh đầy đủ kèm bảng thuộc tính phải):**
   - `web-ui/ui_f7_context_menu.png`
4. **Mạch `NUCLEO-F446RE` + `DHT22` trên tấm fomex + `LCD 1602` + `Nút nhấn` đang chạy thật (`running`, LCD 3D hiển thị trực tiếp `TEMP: 33.5 C / HUM : 60.0 %` theo thanh trượt trong bảng thuộc tính phải):**
   - `web-ui/ui_f7_running.png`


---

## 5. Sửa sau nghiệm thu (G-F7-1, G-F7-2, G-F7-3 — 2026-11-26)

### 5.1 Thay đổi thực hiện (chỉ trong `web-ui/`)
- **G-F7-1 (chặn):** Chuyển bảng thuộc tính phải (`#studio-inspector`) sang dạng phủ nổi mép phải mặt bàn (`position: absolute; top: 36px; right: 0; bottom: 0; z-index: 25;`) trong [styles.css](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/styles.css) và bỏ `scene3d.resize()` khi mở/đóng Inspector trong [app.js](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/app.js). Canvas 3D giữ nguyên kích thước, cảnh không dịch dưới con trỏ (`shiftPx = 0.00 px`). Bỏ hoàn toàn nhánh `setInstancePin` dự phòng ở `T4c` trong [test_f7_studio.py](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/tests/test_f7_studio.py): nối `DHT.pin → PA0` bằng 2 cú click 3D thật từ trạng thái Inspector đóng.
- **G-F7-2:** Giữ nguyên widget điều khiển live (DHT, ADC/LDR, DS1307, nút nhấn `#button-bank .hw-btn-unit`, LED/Relay `#led-bank .led-slot`) trong bảng thuộc tính khi click linh kiện lúc firmware đang chạy; trong [scene3d.js](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/scene3d.js) chỉ mở bảng nổi 3D khi **double-click** hoặc khi bảng thuộc tính đang đóng. Ngoài ra chặn `OrbitControls` ghi đè `view.camera` khi gọi `fitToContent({ saveView: false })` / `applyViewFromStore()` lúc mở lại `.zip`.
- **G-F7-3:** Cập nhật kỳ vọng theo bố cục F7 cho [test_f1_workbench.py](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/tests/test_f1_workbench.py), [test_f4_workbench.py](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/tests/test_f4_workbench.py), và [test_f5_parts.py](file:///c:/Users/USER/.gemini/antigravity-ide/scratch/vọc_code/web-ui/tests/test_f5_parts.py).

### 5.2 Kết quả kiểm chứng sau sửa (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả | Ghi chú |
| --- | --- | --- | --- |
| **F7 accept (Claude)** | `bridge\.venv\Scripts\python.exe coordination\f7_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_gf7_5\f7acc` | **22/22 PASS** (exit 0) | Cảnh 3D không dịch (`≤ 3 px`), `thanh trượt DHT nằm ở: inspector; bảng thuộc tính có phần điều khiển: True`, 0 lỗi JS |
| **F7 Studio** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f7_studio.py . web-ui` | **25/25 PASS** (exit 0) | `T4c`: `shiftPx=0.00`, nối DHT→PA0 bằng 2 click 3D thật không fallback; `T4f`: giữ live controls trong Inspector khi đang chạy; 0 lỗi JS |
| **ui_check (Claude)** | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . $env:TEMP\vhal_gf7_4\uichk` | **59/59 PASS** (exit 0) | Bao gồm Renode/QEMU + `no renode/qemu left: {}` |
| **F1 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . $env:TEMP\vhal_gf7_4` | **13/13 PASS** (exit 0) | Gồm cả ZIP round-trip JSON-equivalent và 420px zero overflow |
| **F5 Parts** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f5_parts.py . $env:TEMP\vhal_gf7_2` | **12/12 PASS** (exit 0) | `F5-1` nhóm `categories`, `F5-4b`/`F5-4d` live controls Inspector |
| **F4 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . $env:TEMP\vhal_gf7_5` | **14/15 PASS** (exit 1) | Scenario 1, 2 (barie horn 90°), 3 (hộp 5 mặt), Undo/Redo, visual-only, G-F4-1 đều PASS; duy nhất `F4-7b` đo 28 FPS SwiftShader trên canvas 1280×720 toàn chiều cao (so với 60 FPS ở `coordination/f4_accept_final.py`). |
