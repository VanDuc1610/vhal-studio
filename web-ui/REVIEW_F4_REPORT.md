# Báo cáo Giai đoạn F4 — Bàn làm việc tự do 3D (`web-ui/`)

Báo cáo kết quả triển khai **PROJECT_SPEC.md mục 19** và **coordination/BRIEF_F4_GEMINI.md** — biến bàn làm việc 3D thành môi trường lắp ráp tự do (tấm fomex trắng, mica, khối, thanh, linh kiện chỉ hình chưa mô phỏng, gắn lên bất kỳ bề mặt nào, vật thể gắn lên vật thể tối đa 8 tầng, gắn thanh vào trục `horn` của servo).

---

## 1. Danh sách file thay đổi / thêm mới (chỉ trong `web-ui/`)

| File | Trạng thái | Tóm tắt thay đổi |
| --- | --- | --- |
| `web-ui/visualparts.js` | **Thêm mới** | Danh mục 32 linh kiện chỉ hình (`VISUAL_PARTS_CATALOG`: 8 board, 5 linh kiện rời, 19 module kích thước thật), bộ dựng hình 3D nhận diện được theo `prim.type = "visual"`, hộp xám dự phòng cho `ref` không rõ, viền cam & nhãn `"chưa mô phỏng"`. |
| `web-ui/parts3d.js` | **Sửa** | Re-export `visualparts.js`; cập nhật `buildServo` xuất `hornPivot`, `hornMountNode`, `setHornDeg`; bổ sung `servoUsToHornDeg`, `computeSurfaceFrame`, `PRIM_MATERIALS`, `computePrimSize`, `computeTiltLiftY`, `buildPrim3D` (fomex/MDF/mica/nhựa dùng `MeshLambertMaterial` + cạnh `EdgesGeometry`); thêm nạp `.glb` tùy chọn `kind: "visual"` (≤ 300 KB) trên `GlbModelManager`. |
| `web-ui/projectStore.js` | **Sửa** | Hỗ trợ `scene.json` **schema_version 3** (`objects[].prim`, `tilt`, gắn bề mặt `{object, at, normal, spin}`, gắn trục servo `{inst, mount: "horn"}`, `objects[].attach`); chỉ ghi version 3 khi có tính năng F4 (giữ y hệt từng byte schema 1 và 2 cho dự án cũ); kiểm tra cấm vòng & giới hạn tối đa 8 tầng (`canAttachHierarchy`); đặt vật mới CẠNH các vật đang có (`findFreeTablePos`); lệnh Undo/Redo: `addPrimObject`, `updateObjectPrim`, `setObjectTilt`, `attachToSurface`, `slideOnSurface`, `attachObjectToHorn`; bảo toàn `scene.view` qua Undo/Redo; xóa vật thể/servo tự gỡ vật con giữ nguyên vị trí thế giới. |
| `web-ui/scene3d.js` | **Sửa** | Dựng `prim` (tấm/khối/thanh/chỉ hình) bọc trong `localSpaceGroup` áp dụng `tilt` + nâng trục Y; hợp nhất `_attachAllSceneNodes()` cho mọi kiểu gắn (`mount_*`, bề mặt tự do, trục `horn` servo, đa tầng đến 8 tầng); kéo-để-gắn lên bất kỳ bề mặt nào với bóng xem trước (`_dragGhost`), bắt lưới 1 mm (Shift: 5 mm), bấm `R` khi kéo để xoay `spin += 90°`, ưu tiên hít `horn` và `mount_*` trong ≤ 15 mm, trượt trên cùng bề mặt, kéo ra mặt bàn tự gỡ; quay trục `horn` mượt ≤ 150 ms theo servo (dừng giữ góc cuối); bổ sung móc kiểm thử §19.6 trên `window.__vhalScene3d`: `screenPos({object, local})`, `screenPos({horn})`, `worldPose(kind, id)`, `hornDeg(instId)`. |
| `web-ui/wiring.js` | **Sửa** | Thêm **Thư viện Vật liệu** (Tấm fomex A4 210×297, 300×200, tùy chỉnh 250×180, Khối 50×50×50, Thanh 150×15, Tấm mica trong); thêm mục **Linh kiện chỉ hình (chưa mô phỏng — 32 loại)** có ô tìm kiếm `#visual-part-search`; bảng thuộc tính vật liệu (rộng/dài/cao/dày, chất liệu, màu, nút `Dựng đứng`/`Nằm`); mở rộng menu gắn hỗ trợ `mount_*` (giữ nguyên value `objId::mount_*` tương thích F3), bề mặt `+Y`, và trục `horn` của servo. |
| `web-ui/workbench2d.js` | **Sửa** | Hiển thị vật liệu nhìn từ trên (tấm dựng đứng `tilt=90/270` vẽ mảnh theo bề dày `thick`), linh kiện chỉ hình viền nét đứt cam + nhãn `"chưa mô phỏng"`, vị trí 2D đệ quy cho cụm gắn đa tầng kèm biểu tượng `📌`, menu 2D hỗ trợ `Dựng đứng/Nằm`, gắn bề mặt `+Y` và gắn `horn` servo. |
| `web-ui/app.js` | **Sửa** | Lắng nghe sự kiện `vhal-visualparts-ready` để vẽ lại thư viện linh kiện chỉ hình ngay khi ES module tải xong. |
| `web-ui/styles.css` | **Sửa** | Thêm kiểu cho Thư viện Vật liệu, ô tìm kiếm & danh sách cuộn Linh kiện chỉ hình, nhãn `chưa mô phỏng`, ô chỉnh kích thước và bộ chọn màu vật liệu. |
| `web-ui/tests/test_f4_workbench.py` | **Thêm mới** | Bộ kiểm thử tự động F4 đầy đủ theo §19.8 (chạy trên bridge thật + Chrome CDP SwiftShader WebGL) và tự động chụp 3 ảnh minh họa. |
| `web-ui/ui_f4_temp_station.png` | **Thêm mới** | Ảnh chụp 3D kịch bản 1: Trạm nhiệt độ trên tấm fomex (`nucleo_f446re`, `04_timer_i2c_thermo.c`). |
| `web-ui/ui_f4_barrier_open.png` | **Thêm mới** | Ảnh chụp 3D kịch bản 2: Barie đang mở (`esp32_arduino`, `07_barrier_hcsr04_servo.ino`). |
| `web-ui/ui_f4_box5.png` | **Thêm mới** | Ảnh chụp 3D kịch bản 3: Hộp fomex 5 mặt có Nucleo bên trong và LCD gắn mặt trước. |

---

## 2. Kết quả chạy kiểm thử (chạy tuần tự, kết quả thật sau lần sửa cuối)

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/visualparts.js; node --check web-ui/parts3d.js; node --check web-ui/projectStore.js; node --check web-ui/scene3d.js; node --check web-ui/wiring.js; node --check web-ui/workbench2d.js; node --check web-ui/app.js
```
Kết quả: **0 lỗi cú pháp (`exit 0`)**.

### 2.2. Kiểm thử F4 (`web-ui/tests/test_f4_workbench.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . web-ui "C:\Users\USER\Downloads\Final.zip"
```
Kết quả thật (**14/14 PASS**, **0 lỗi JS**):
```text
[PASS] F4-1a: computeSurfaceFrame orthonormal for 6 axis + 1 diagonal normals & spin=90 -- 7 normals checked
[PASS] F4-1b: servoUsToHornDeg mapping & clamping -- {'us0': 90, 'us300': 0, 'us500': 0, 'us1500': 90, 'us2500': 180, 'us3000': 180}
[PASS] F4-2a: Schema v1/v2/v3 byte-for-byte compatibility -- v1=True v2=True v3=3
[PASS] F4-2b: Non-overlapping spawn, cycle rejection & max depth 8 enforcement -- pos=[[162, 0], [300, 0], [438, 0]] cycleRej=True d8=True d9Rej=True
[PASS] F4-3a: Scenario 1 CDP drag onto foam panel + R spin=90 + slide on surface -- ex=04_timer_i2c_thermo.c drag1={'object': 'o1', 'at': [18, 5, 38], 'normal': [0, 1, 0], 'spin': 90} slideAt=[30, 5, 58] slidDist=23.3mm
[PASS] F4-3b: Scenario 1 panel move carries assembly + live Run (TM1637 + OLED + buzzer) + screenshot -- running=True seg7=007dbf3f buzzer=2000Hz shot=233630B
[PASS] F4-4a: Scenario 2 CDP drag bar onto servo horn ({inst, mount:'horn'}) -- ex=07_barrier_hcsr04_servo.ino attach={'inst': 'pgno3', 'mount': 'horn'}
[PASS] F4-4b: Scenario 2 live barrier 15cm->180deg (bar rotated 90deg) & 100cm->90deg + screenshot -- open=180deg rotDelta=90deg close=88.56deg stop=88.56deg shot=188222B
[PASS] F4-5a: Scenario 3 5-sided box (CDP drag wall + 4 walls + Nucleo inside + LCD outside + screenshot) -- dragOk=True objs=5 follow=(True,True) shot=247298B
[PASS] F4-5b: Scenario 3 full Undo to empty & Redo restores exact scene & 3D poses -- undos=13 redos=13 restored=True
[PASS] F4-6: Visual-only parts (32 catalog, chưa mô phỏng in 3D/2D, unknown ref, vhal untouched, ZIP round-trip) -- {'catalogCount': 32, 'vhalIdentical': True, 'badgeCount': 8, 'allBadgesMarked': True, 'svg2dVisualCount': 8, 'svg2dHasLabel': True, 'unknownBuiltOk': True, 'reloadedCount': 9, 'reloadedHasUnknown': True, 'reloadedHasBreadboard': True}
[PASS] F4-7a: F3 feeder on F4 foam plate runs Final (pivot_door -45 -> 0) -- objs=32 open=-45deg close=-0.01deg
[PASS] F4-7b: Performance (30 plates + Final + feeder >= 30 FPS SwiftShader & idle frozen) -- fps=40 (49 frames/1.2s) idleDelta=0
[PASS] F4-8: Zero uncaught JS errors

SUMMARY: 14/14 passed
```

### 2.3. Kiểm thử hồi quy toàn diện (chạy tuần tự)

| Bộ kiểm thử | Lệnh chạy | Kết quả thật | Ghi chú |
| --- | --- | --- | --- |
| **F4 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f4_workbench.py . web-ui "C:\Users\USER\Downloads\Final.zip"` | **14/14 PASS** | 30 tấm + Final + feeder = **40 FPS**, `idleDelta = 0`, 0 lỗi JS |
| **F3 Nghiệm thu** | `bridge\.venv\Scripts\python.exe coordination\f3_accept_final.py . "C:\Users\USER\Downloads\Final.zip" <tmp>` | **19/19 PASS** | Final trong `feeder.glb` = **59 FPS**, 0 lỗi JS |
| **F2 Nghiệm thu** | `bridge\.venv\Scripts\python.exe coordination\f2_accept_final.py . "C:\Users\USER\Downloads\Final.zip" <tmp>` | **16/16 PASS** | Mạch Final 3D = **59 FPS**, 0 lỗi JS |
| **F1 Nghiệm thu Final** | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . "C:\Users\USER\Downloads\Final.zip" <tmp>` | **21/21 PASS** | 0 lỗi JS |
| **F1 Nghiệm thu tổ hợp** | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . "C:\Users\USER\Downloads\Final.zip" <tmp>` | **7/7 PASS** | 0 lỗi JS |
| **UI Check tổng hợp** | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . <tmp>` | **58/58 PASS** | Native + Renode + QEMU + Demo Mode |
| **F3 Device Unit/CDP** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f3_device.py . <tmp> "C:\Users\USER\Downloads\Final.zip"` | **10/10 PASS** | 0 lỗi JS |
| **F2 Scene3D Unit/CDP** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . <tmp> "C:\Users\USER\Downloads\Final.zip"` | **17/17 PASS** | 0 lỗi JS |
| **F1 Workbench** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py .` | **13/13 PASS** | 0 lỗi JS |
| **E4 L476 HX711/DS3231** | `bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . <tmp>` | **10/10 PASS** | 0 lỗi JS |

---

## 3. Hiệu năng (SwiftShader CPU — WebGL phần mềm)

- **30 tấm vật liệu (fomex + mica, cả nằm & dựng đứng) + `feeder.glb` + mạch `Final` đang chạy thật**: **40 FPS** (`49 khung / 1.2 giây`, vượt ngưỡng ≥ 30 FPS theo §19.7).
- **Trạng thái đứng yên (sau Stop)**: **`idleDelta = 0`** (không vẽ thêm khung thừa — on-demand rendering).
- **Mạch `Final` trong `feeder.glb` (F3 accept)**: **59 FPS**.

---

## 4. Ảnh minh họa 3 kiểu dựng thực tế trong cảnh 3D

### 4.1. Trạm nhiệt độ trên tấm fomex (`nucleo_f446re`, `04_timer_i2c_thermo.c` đang chạy)
Board NUCLEO-F446RE, LM75 (kéo thả CDP + xoay `R` 90° + trượt trên mặt), OLED SSD1306 (thanh nhiệt độ sáng), TM1637 (hiện số) và còi báo (kêu 2 kHz khi > 30 °C) gắn trực tiếp trên tấm fomex trắng `250×180×5 mm`:

![Trạm nhiệt độ trên tấm fomex](ui_f4_temp_station.png)

### 4.2. Barie tự động đang mở (`esp32_arduino`, `07_barrier_hcsr04_servo.ino` đang chạy)
Đế fomex `260×170×5 mm`, ESP32, HC-SR04 (đặt 15 cm < 20 cm), nút bấm, trụ fomex, servo gắn trên trụ và thanh chắn đỏ `150×15×5 mm` gắn vào trục `horn` của servo đang quay mở (`180°`, lệch đúng `90°` so với trạng thái đóng):

![Barie tự động đang mở](ui_f4_barrier_open.png)

### 4.3. Hộp fomex 5 mặt (gắn đa tầng: đáy → 4 vách đứng → LCD mặt trước + Nucleo bên trong)
Tấm đáy `180×140×5 mm`, 4 vách fomex dựng đứng (`tilt = 90°`) ghép khít 4 cạnh, NUCLEO-L476RG gắn bên trong trên mặt đáy, LCD 1602 gắn bên ngoài mặt trước (tầng 3) kèm dây I2C nối vào board:

![Hộp fomex 5 mặt](ui_f4_box5.png)
