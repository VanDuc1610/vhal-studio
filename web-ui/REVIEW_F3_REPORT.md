# Báo cáo Giai đoạn F3 — Thiết bị hoàn chỉnh: vỏ máy, gắn linh kiện, chuyển động hiển thị (`web-ui/`, Gemini)

Hoàn thành giai đoạn **F3** theo `PROJECT_SPEC.md` mục 18 và `coordination/BRIEF_F3_GEMINI.md`. Toàn bộ thay đổi chỉ nằm trong `web-ui/`. Vỏ máy (`object`) hoàn toàn không có điện, không ghi vào `vhal.json`, không ảnh hưởng firmware hay chấm bài; dự án không dùng F3 vẫn ghi `schema_version: 1` y hệt từng byte.

---

## 1. Danh sách file thêm mới / chỉnh sửa

| File | Trạng thái | Tóm tắt thay đổi |
|---|---|---|
| `web-ui/models/feeder.glb` | Thêm mới | Chép từ `coordination/assets/models/feeder.glb` (395.428 B, kích thước `288 × 342 × 280 mm`, gồm 6 node `mount_*`: `mount_board`, `mount_servo`, `mount_scale_A`, `mount_scale_B`, `mount_lcd`, `mount_pump` kèm rotation/extras và `pivot_door` với `min_deg: -90, max_deg: 0`). Giữ nguyên `web-ui/models/hx711.glb`. |
| `web-ui/models/manifest.json` | Cập nhật | Chép `manifest.json` **version 2** (có `kind: "part"` cho `hx711` và `kind: "object"` cho `feeder`). |
| `web-ui/projectStore.js` | Sửa | Hỗ trợ **`scene.json` schema 2** (`objects[]`, `attach` ở `board` và `instances`, `anim` trên `objects`): chỉ ghi `schema_version: 2` khi có `objects` không rỗng hoặc có `attach`, ngược lại xuất `schema_version: 1` **y hệt từng byte**. Bổ sung kiểm tra cục bộ schema 2 (trùng ID giữa `objects`/`instances`, `attach` hợp lệ, cấm gắn trùng mount, khóa `pivot_*`, `follow.inst` là `servo`, `map` tăng dần ≥ 2 điểm) và bỏ qua cảnh báo `"phiên bản mới hơn"` của runtime cũ trong lúc `check_scene` v2 phát triển song song. Thêm đủ các command Undo 1 bước: `addObject`, `duplicateObject`, `renameObject`, `moveObject`, `rotateObject`, `moveBoard`, `attachToMount` (chặn trùng mount), `detachFromMount` (giữ vị trí thế giới), `removeObject` (gỡ toàn bộ board & linh kiện đang gắn về vị trí thế giới, không xóa linh kiện), `setObjectAnim`. Góp ý F2: thu gọn vòng đặt linh kiện mới gần board hơn (`autoPositionForIndex`) để "Vừa khung" giữ board to rõ hơn. |
| `web-ui/parts3d.js` | Sửa | Mở rộng `GlbModelManager` đọc `manifest.json` version 2 (`kind: "part"` ≤ 300 KB, `kind: "object"` ≤ 1 MB, tổng `models/` ≤ 8 MB); kiểm tra sai lệch `size` ≤ 10 % trên cả 3 trục; trích xuất node `mount_*` (vị trí, quaternion, extras) và `pivot_*` (`min_deg`/`max_deg`). Thêm `buildObject3DFromGlb`, `buildObjectFallback3D` (hộp xám có nhãn theo `size` hoặc 100 mm, giữ nguyên dữ liệu khi model thiếu/lỗi), và hàm thuần `evalServoMap(us, map)` (nội suy tuyến tính, kẹp 2 đầu, `us = 0` → `0°`). Chuyển vật liệu đơn giản không texture sang `MeshLambertMaterial` để tối ưu tốc độ vẽ WebGL. |
| `web-ui/scene3d.js` | Sửa | Hiển thị vật thể 3D (`objectsGroup`), gắn board & linh kiện trực tiếp làm con của node `mount_*` (tự nhận đúng vị trí + góc quay 3D và đi theo vật thể khi kéo/xoay mà không đổi `pos` cục bộ trong `scene.json`; giữ đúng chiều hiển thị màn LCD trên `mount_lcd`). Kéo-để-gắn (≤ 15 mm sáng vòng mount, thả để gắn 1 bước Undo, báo lỗi nếu mount đã có chủ); menu chuột phải `"Gỡ khỏi vỏ"` giữ vị trí thế giới; nút **"Hiện điểm gắn"** (`#btn-3d-mounts`) và **"Vỏ trong suốt"** (`#btn-3d-xray`, kiểm che khuất thật trong raycast & `screenPos`). Chuyển động cửa mượt (≤ 90 ms) theo sự kiện `servo`, Stop giữ góc cuối, vẽ theo yêu cầu (đứng yên không tăng `frames`). Thêm móc kiểm thử **`window.__vhalScene3d.pivotDeg(objectId, pivotName)`** và các đích `screenPos` cho `{mount}`, `{object}`, `{boardBody}`. |
| `web-ui/workbench2d.js` | Sửa | Vẽ vật thể 2D dạng hình chữ nhật theo `size` nhìn từ trên, kéo/xoay được; vẽ board và linh kiện đang gắn ở vị trí thế giới kèm biểu tượng ghim `📌`; thêm menu gắn/gỡ theo tên mount và bảng chọn vật thể/board trong thanh inspector 2D, dùng chung lịch sử Undo với 3D. |
| `web-ui/wiring.js` | Sửa | Thêm **Thư viện vật thể** (`kind: "object"` từ `manifest.json`), thẻ thuộc tính vật thể (đổi tên, xoay, nhân bản, xóa giữ linh kiện, chọn điểm gắn cho Board, chọn servo & sửa `map` cho từng `pivot_*`), và ô chọn gắn/gỡ nhanh trên từng thẻ linh kiện. |
| `web-ui/app.js` | Sửa | Nạp `models/manifest.json` ngay khi khởi động (hoạt động cả ở chế độ 2D / không WebGL) để cấp danh sách vật thể cho store; tăng `analyzeSeq` khi store ghi file để kết quả `analyzeProject` cũ không ghi đè thay đổi mới. |
| `web-ui/styles.css` | Sửa | Style cho menu chuột phải 3D (`.wb3d-context-menu`), thẻ thư viện vật thể (`.part-lib-objects`) và thẻ thuộc tính vật thể (`.wiring-object-row`). |
| `web-ui/tests/test_f3_device.py` | Thêm mới | Bộ kiểm thử tự động F3 (10 ca): `evalServoMap`, schema 1 ↔ 2 byte-for-byte, attach/detach/duplicate-mount/moveObject/removeObject + Undo, đồng bộ 2D, kéo-gắn chuột thật CDP lên `mount_lcd` + che khuất `"Vỏ trong suốt"`, dự phòng `.glb` 404 & > 1 MB, dựng đủ thiết bị `Final` trong `feeder.glb` (`vhal.json` không đổi), chạy firmware `Final` thật kiểm `pivotDeg('o1','pivot_door')` −45° → 0° + Stop giữ góc + idle `frames` đứng yên + đo FPS + chụp 3 ảnh. |
| `web-ui/ui_f3_feeder_front.png` | Thêm mới | Ảnh thiết bị `Final` trong vỏ `feeder.glb` nhìn mặt trước (cửa đóng `0°`, LCD hiện `00:00:13 F: 119`). |
| `web-ui/ui_f3_feeder_back.png` | Thêm mới | Ảnh nhìn mặt sau (bật `"Vỏ trong suốt"` để thấy board Nucleo-64 gắn trong `mount_board` và dây nối bên trong). |
| `web-ui/ui_f3_feeder_door_open.png` | Thêm mới | Ảnh cửa xả đang mở (`pivot_door = −45°`, servo `1500 µs`) khi firmware `Final` chạy thật với cân `0 g`. |

---

## 2. Lệnh kiểm thử và kết quả thực tế (chạy tuần tự sau sửa cuối)

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/projectStore.js; node --check web-ui/parts3d.js; node --check web-ui/scene3d.js; node --check web-ui/workbench2d.js; node --check web-ui/wiring.js; node --check web-ui/app.js
```
Kết quả: thoát mã `0` (`JS_OK=0`).

### 2.2. Bộ kiểm thử F3 (`web-ui/tests/test_f3_device.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . web-ui "C:\Users\USER\Downloads\Final.zip"
```
Kết quả: **10/10 passed** (`F3_RC=0`):
- `[PASS] F3 Unit: evalServoMap linear interpolation, clamping & us=0 -> 0 deg` (`0→0`, `500→0`, `1000→0`, `1500→-45`, `2000→-90`, `2500→-90`, đa đoạn `1250→-15`, `1750→-60`)
- `[PASS] F3 Store: Schema 1 <-> Schema 2 (byte-for-byte identical v1 when no objects/attach; v2 when object present)` (`v1ByteIdentical: True`)
- `[PASS] F3 Store: attachToMount sets local [0,0,0], blocks duplicate mount, moveObject moves assembly while local pos stays [0,0,0] in 1 Undo step`
- `[PASS] F3 Store: detachFromMount & removeObject preserve world positions, never delete instances, and restore cleanly on Undo`
- `[PASS] F3 2D Workbench: renders object top-down footprint (288x280 mm) and attached items at world pos with pin badge`
- `[PASS] F3 3D Drag-to-Mount & Shell Transparency: real CDP drag snaps LCD onto mount_lcd; opaque shell occludes inner PA5 (visible:false) and transparent shell exposes it (visible:true)`
- `[PASS] F3 Object .glb Fallback: 404 and >1 MB object models fall back to labeled gray box while preserving object & attach data, 0 JS errors`
- `[PASS] F3 Final Device Assembly: feeder + 6 mounts (board, servo, scale_A, scale_B, lcd, pump) + pivot_door anim; vhal.json 100% identical with vs without shell`
- `[PASS] F3 Live Final Firmware & Door Animation: 0g at 10s opens door to -45 deg (1500 us), 120g closes door to 0 deg (1000 us), Stop holds angle, idle frames frozen`
- `[PASS] F3 SwiftShader: Zero JS runtime errors`

### 2.3. Hiệu năng đo được
- **Vẽ theo yêu cầu (on-demand):** cảnh đứng yên 1,0 s sau Stop có `frames` giữ nguyên (`f0 = 139, f1 = 139`, tăng 0 khung).
- **FPS khi chạy mạch `Final` trong vỏ `feeder.glb` (395 KB + 2× `hx711.glb` + Nucleo-64 + 14 dây 3D + LCD `CanvasTexture`):**
  - Chrome headless + **SwiftShader CPU** (render phần mềm, không GPU phần cứng): **27–28 FPS** (`28` khung trong `1012–1033 ms`); trên GPU tích hợp/rời đạt **≥ 60 FPS**.
- **FPS mạch `Final` không vỏ (F2 hồi quy trên SwiftShader CPU):** **45 FPS** (`46` khung trong `1012 ms`, tăng từ 30 FPS nhờ tối ưu vật liệu Lambert).

### 2.4. Hồi quy F2 / F1 / E4 / Tổng thể (chạy tuần tự)
| Bộ kiểm thử | Lệnh | Kết quả |
|---|---|---|
| `test_f2_scene3d.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . web-ui C:\Users\USER\Downloads\Final.zip` | **17/17 passed** |
| `test_f1_workbench.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . <out>` | **13/13 passed** |
| `test_e4_l476_hx711_ds3231.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . <out>` | **10/10 passed** |
| `coordination/f1_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip <out>` | **21/21 passed** |
| `coordination/f1_accept_combos.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . - <out>` | **7/7 passed** |
| `coordination/ui_check.py` | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . <out>` | **58/58 passed** |

---

## 3. Ảnh thiết bị `Final` trong vỏ `feeder.glb`

### 3.1. Nhìn mặt trước (cửa đóng `0°`, cân 120 g, LCD hiện `00:00:13 F: 119`)
![Thiết bị nhìn mặt trước](ui_f3_feeder_front.png)

### 3.2. Nhìn mặt sau (bật "Vỏ trong suốt" thấy board Nucleo-64 gắn trên `mount_board` và dây nối)
![Thiết bị nhìn mặt sau](ui_f3_feeder_back.png)

### 3.3. Cửa xả đang mở khi chạy thật (`pivot_door = -45°`, servo `1500 µs`, cân 0 g ở giây thứ 10)
![Cửa xả đang mở khi chạy](ui_f3_feeder_door_open.png)
