# Báo cáo Giai đoạn F2 — Trình dựng 3D & Model `.glb` tùy chọn (`web-ui/`, Gemini)

Hoàn thành giai đoạn **F2** (bao gồm bổ sung **§17.4b nạp model `.glb` tùy chọn**) theo `PROJECT_SPEC.md` mục 17 và `coordination/BRIEF_F2_GEMINI.md` (gồm mục 3b). Toàn bộ thay đổi chỉ nằm trong `web-ui/`, là lớp hiển thị và thao tác 3D dựng trên cùng `ProjectStore` của F1 (không đổi định dạng `vhal.json`/`scene.json`, không thêm luật đấu dây trong JS, không CDN, không build step).

---

## 1. Danh sách file thêm mới / chỉnh sửa

| File | Trạng thái | Tóm tắt thay đổi |
|---|---|---|
| `web-ui/vendor/three/three.module.min.js` | Thêm mới | Vendor `three@0.170.0` tải một lần từ npm. |
| `web-ui/vendor/three/OrbitControls.js` | Thêm mới | Addon `OrbitControls` từ `three@0.170.0` (đổi import `'three'` → `'./three.module.min.js'`). |
| `web-ui/vendor/three/GLTFLoader.js` | Thêm mới (§17.4b) | Addon `GLTFLoader` từ `three@0.170.0` (đổi import `'three'` → `'./three.module.min.js'` và `'../utils/BufferGeometryUtils.js'` → `'./BufferGeometryUtils.js'`). |
| `web-ui/vendor/three/BufferGeometryUtils.js` | Thêm mới (§17.4b) | Phụ thuộc trực tiếp (`toTrianglesDrawMode`) của `GLTFLoader` từ `three@0.170.0` (đổi import `'three'` → `'./three.module.min.js'`). |
| `web-ui/vendor/three/LICENSE` | Thêm mới | Giấy phép MIT gốc của `three@0.170.0`. |
| `web-ui/vendor/three/VERSION` | Cập nhật | Ghi phiên bản cố định `0.170.0` và SHA-256 của cả 5 file vendor. |
| `web-ui/models/hx711.glb` | Thêm mới (§17.4b) | Chép từ `coordination/assets/models/hx711.glb` (172.004 B, ~168 KB, đơn vị mm, +Y lên, có các node `anchor_SCK`/`anchor_DT`/`anchor_VCC`/`anchor_GND` và hàng chân cảm biến chỉ hiển thị). |
| `web-ui/models/manifest.json` | Thêm mới (§17.4b) | Chép từ `coordination/assets/models/manifest.json` (`version: 1`, đăng ký `hx711 -> hx711.glb`, `verified: false`). |
| `web-ui/parts3d.js` | Cập nhật (§17.4b) | Registry hình 3D dựng bằng code (procedural) cho đủ **14 loại linh kiện** kèm điểm neo mọi chân (tín hiệu + nguồn), LCD/OLED dùng chính `#lcd-canvas` / `#oled-canvas` làm `THREE.CanvasTexture`, fallback hộp xám cho `type` lạ; `getBoardLayout(profile)` chỉ đọc `profile.layout` thật từ `boards.json` (đã xóa `FALLBACK_BOARD_LAYOUTS`, board không có `layout` không hiện 3D). Bổ sung `GlbModelManager` (`modelManager`) nạp chậm theo `web-ui/models/manifest.json`, cache theo `type` (hỗ trợ cả `board_<board_id>.glb`), clone độc lập cho từng instance, đọc node `anchor_<role>` (không phân biệt hoa thường, giữ neo procedural cho chân thiếu, chân ngoài danh mục chỉ hiển thị), kiểm tra giới hạn **≤ 300 KB/file**, tổng `models/` **≤ 6 MB**, và **sai lệch kích thước thân ≤ 10 %** so với `parts3d.js`; mọi lỗi đều rơi về hình code + `console.warn`, 0 lỗi JS. |
| `web-ui/scene3d.js` | Cập nhật (§17.4b) | Trình dựng và tương tác 3D (1 đơn vị = 1 mm, `[x, y, z?]` ↔ `(X, Y, Z) = (x, z ?? 0, y)`, OrbitControls không xuống dưới `Y = 0`, Top View trực giao, Fit View, kéo thả 1 mm / Shift 5 mm, `R`/`Delete`/`Ctrl+D`/`Esc`, nối dây hai chiều + I2C theo bus + dây nguồn + tháo dây 1 bước Undo, tooltip chân, trạng thái chạy trực tiếp, popover cảm biến dùng chính widget DOM board ảo, vẽ theo yêu cầu, dự phòng WebGL/context-lost, móc `window.__vhalScene3d`). Tích hợp nạp `.glb` bất đồng bộ: vẽ ngay bằng hình code, tự nâng cấp sang `.glb` + nối lại dây vào `anchor_<role>` khi tải xong, tô sáng cả chốt kim loại `pin_<role>` trên model `.glb` khi đang nối dây. |
| `web-ui/projectStore.js` | Sửa | Giữ nguyên tọa độ thứ 3 `pos[2]` nếu có; thêm `setView(patch)` không tạo bước Undo; thêm `findI2cBusForPinRole`, `connectI2cPin` và `disconnectWire` (1 bước Undo). |
| `web-ui/workbench2d.js` | Sửa | Thêm `setActive(isActive)` để chuyển mượt giữa chế độ 2D và 3D. |
| `web-ui/board.js` | Sửa | Thêm `setVisualChangeListener(fn)` báo cập nhật `#oled-canvas`, `#lcd-canvas`, DS3231, HX711 sang cảnh 3D. |
| `web-ui/index.html` | Sửa | Thêm nút chuyển chế độ `2D / 3D`, banner dự phòng `#webgl-fallback-banner`, khung `#workbench-3d`, và `<script type="module" src="scene3d.js">`. |
| `web-ui/styles.css` | Sửa | Style cho mặt bàn 3D, thanh công cụ 3D, toast nổi `position: absolute`, tooltip chân và popover cảm biến. |
| `web-ui/app.js` | Sửa | Khởi tạo `Scene3DWorkbench`, nối sự kiện phần cứng sang cảnh 3D, tự về 2D kèm thông báo khi không có WebGL, neo vị trí cuộn của canvas sau cả `board.applyWiring` lẫn `wiringEditor.render` để tránh lệch tọa độ click khi `#part-library` / `#wiring-errors` đổi chiều cao. |
| `web-ui/tests/test_f2_scene3d.py` | Cập nhật (§17.9 mục 8) | Mở rộng lên **17 ca kiểm thử**: 5 ca GPU-free + 7 ca WebGL SwiftShader (click chuột thật CDP qua `screenPos`, kéo thả, tháo dây, chạy `Final`, đo FPS, mất context `WEBGL_lose_context`) + **4 ca `.glb` (§17.9 mục 8)** (nạp `hx711.glb` thật và kiểm tọa độ dây nối `anchor_sck`/`anchor_dt` sai số `0 mm`; thiếu file 404 & file hỏng; quá 300 KB & lệch kích thước > 10 %; thiếu `manifest.json`) + 1 ca Chrome không WebGL. |
| `web-ui/ui_f2_final_3d.png` | Cập nhật | Ảnh chụp cảnh 3D mạch `Final` đang chạy thật với 2 module `hx711.glb` đã nạp. |

---

## 2. Phiên bản `three.js` và Checksum SHA-256 (`web-ui/vendor/three/VERSION`)

- **Package:** `three`
- **Version:** `0.170.0` (MIT License, tải một lần từ npm; `OrbitControls.js`, `GLTFLoader.js`, `BufferGeometryUtils.js` sửa import về đường dẫn cục bộ `./...`)

```text
08fd7545d13d2c7fb65ab691530a802dafefd638596501854f267d0fb13c39e7  three.module.min.js
e9c4f26866d39a36c8c9e8215e7d2a90a8a0b50ea6d44a005906e3d1fc726b8f  OrbitControls.js
d6b517ee599c974f9b3648b11621dc23d41de24adcac3c826b3985a9313f6b84  GLTFLoader.js
b9ea77ef3aacbf82d386c33311067e6ea4a3aac4190b32e001bdd11d063fb6ae  BufferGeometryUtils.js
4c40a1ef62450b857c3b2aaf294936304cd552d965fbcd9d32d4c5bcf4ba4454  LICENSE
```

---

## 3. Lệnh kiểm thử và kết quả thực tế (chạy tuần tự sau sửa cuối)

### 3.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/app.js; node --check web-ui/parts3d.js; node --check web-ui/scene3d.js; node --check web-ui/vendor/three/GLTFLoader.js; node --check web-ui/vendor/three/BufferGeometryUtils.js
```
Kết quả: thoát mã `0` (`JS_OK=0`).

### 3.2. Bộ kiểm thử F2 gồm tiêu chí `.glb` 17.9 mục 8 (`web-ui/tests/test_f2_scene3d.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_f2_scene3d.py . web-ui "C:\Users\USER\Downloads\Final.zip"
```
Kết quả: **17/17 passed** (`F2_RC=0`):
- `[PASS] F2 Unit: Coordinate mapping scene <-> 3D (pos [x,y,z?] + clockwise rot)`
- `[PASS] F2 Unit: parts3d registry covers all 14 catalog types, all signal/power anchors, and unknown type fallback`
- `[PASS] F2 Unit: Real boards.json layouts cover 100% of pins for all 5 boards; board without layout hides 3D (no fallback)`
- `[PASS] F2 Unit: STM32 I2C connectI2cPin (PB7->I2C1_ALT, PB9->I2C1, PA0->rejected)`
- `[PASS] F2 Unit: disconnectWire demotes signal to draft, shifts trailing slot & widget value (50g), I2C keeps other devices, 1 Undo step + setView no Undo`
- `[PASS] F2 WebGL Smoke: mode=3d, ready=true, canvas renders non-background pixels, idle frames do NOT increase` (`nonBg: 21171`, `f0: 5 -> f1: 5` sau 1 giây đứng yên)
- `[PASS] F2 CDP Real Clicks: forward LED->PA5, reverse PC13->BTN, power GND, and I2C PB7(I2C1_ALT)/PB9(I2C1)/PA0(error)`
- `[PASS] F2 CDP Real Click Wire + Delete: h1 demotes to draft, h2 shifts to hx711.0 with 50.0g`
- `[PASS] F2 CDP Real Drag in 3D: updates scene.json coords in exactly 1 Undo step`
- `[PASS] F2 GLB (§17.4b): Valid hx711.glb loads, wires attach directly to anchor_sck & anchor_dt, extra pins display-only` (`status: ok`, `source: glb`, `pinRoles: ['dt', 'gnd', 'sck', 'vcc']`, `sckErrMm: 0`, `dtErrMm: 0`, `anchorSck: [15.5, 3, -1.27]`, `anchorDt: [15.5, 3, 1.27]`)
- `[PASS] F2 GLB (§17.4b): Missing file (404) and corrupt .glb fall back to procedural with console.warn, 0 JS errors`
- `[PASS] F2 GLB (§17.4b): File > 300 KB and size deviation > 10% are rejected with console.warn and procedural fallback` (`317440 B` vượt 300 KB; model phóng ngang `43.75×21.00 mm` lệch > 10 % so với `35×21 mm`)
- `[PASS] F2 GLB (§17.4b): Missing manifest.json (404) cleanly falls back to procedural without fetching .glb` (`status: none`, `glbFetched: False`, `warnCount: 0`)
- `[PASS] F2 Final in 3D: runs live, LCD renders on 3D CanvasTexture, FPS measured & screenshot captured`
- `[PASS] F2 Fallback: WEBGL_lose_context automatically switches to 2D with notice banner`
- `[PASS] F2 SwiftShader: Zero JS runtime errors`
- `[PASS] F2 No-WebGL Chrome (--disable-gpu --disable-software-rasterizer): auto-falls back to 2D with notice, 0 JS errors`

### 3.3. Hiệu năng đo được trên mạch `Final` (có 2× `hx711.glb` + `layout` thật từ `boards.json`)
- **Vẽ theo yêu cầu:** cảnh đứng yên 1,0 s có `frames` giữ nguyên (`f0 = 5, f1 = 5`, tăng 0 khung).
- **FPS khi chạy mạch `Final` (8 linh kiện gồm 2× `hx711.glb` + 14 dây 3D + `CanvasTexture` LCD):**
  - Chrome headless + **SwiftShader CPU** (không dùng GPU phần cứng): **30 FPS** (`34` khung trong `1124 ms`), đạt mục tiêu **≥ 30 FPS** ngay cả khi render bằng phần mềm (trên GPU tích hợp đạt 60 FPS).

### 3.4. Hồi quy F1 / E4 / Tổng thể (chạy tuần tự)
| Bộ kiểm thử | Lệnh | Kết quả |
|---|---|---|
| `test_f1_workbench.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_f1_workbench.py . <out>` | **13/13 passed** |
| `test_e4_l476_hx711_ds3231.py` | `bridge\.venv\Scripts\python.exe web-ui\tests\test_e4_l476_hx711_ds3231.py . <out>` | **10/10 passed** |
| `coordination/f1_accept_final.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip <out>` | **21/21 passed** |
| `coordination/f1_accept_combos.py` | `bridge\.venv\Scripts\python.exe coordination\f1_accept_combos.py . - <out>` | **7/7 passed** |
| `coordination/ui_check.py` | `bridge\.venv\Scripts\python.exe coordination\ui_check.py . <out>` | **58/58 passed** |

---

## 4. Ảnh 3D mạch `Final` đang chạy (với model `hx711.glb`)

Ảnh chụp mạch `Final` (`NUCLEO-L476RG` + `LCD 1602 I2C` hiện chữ qua `CanvasTexture` + `DS3231` + **2× `hx711.glb`** với dây nối thẳng vào `anchor_sck`/`anchor_dt` + `Servo SG90` + `LED` bơm nước + `LD2` + `Nút B1`) đang chạy trên trình duyệt:

![Mặt bàn 3D mạch Final đang chạy với hx711.glb](ui_f2_final_3d.png)
