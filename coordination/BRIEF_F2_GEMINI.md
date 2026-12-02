# Brief F2 — Gemini (`web-ui/`)

Giai đoạn F2 làm bàn làm việc **3D** cho trình dựng mà bạn đã làm ở F1. Hợp đồng ở **PROJECT_SPEC mục 17**, đọc trước khi làm. Chỉ sửa `web-ui/`.

F2 là **một lớp hiển thị và thao tác mới trên cùng `projectStore`**. Không đổi định dạng `vhal.json`/`scene.json`, không thêm luật đấu dây trong JS. Mọi thao tác đi qua command có sẵn của store, Undo/Redo dùng chung với 2D.

Claude thêm `boards.json → layout` (kích thước board, vị trí header thật, 17.2). `/api/boards` tự trả về trường này. Trong lúc chờ, bạn dùng layout giả đúng định dạng 17.2.

## 1. Thư viện three.js (17.7)
- Vendor trong `web-ui/vendor/three/`:
  - `three.module.min.js` và chỉ các addon thật sự dùng (OrbitControls…);
  - `LICENSE` (MIT);
  - `VERSION` ghi phiên bản cố định và checksum SHA-256 từng file.
- Tải **một lần** từ npm (gói `three`). Không CDN, không build step.
- Nạp bằng `<script type="module">`. Các script thường hiện có giữ nguyên cách nạp.

## 2. `scene3d.js`: cảnh và hệ tọa độ (17.3)
- 1 đơn vị = 1 mm. Mặt bàn là `Y = 0`. `scene.pos [x, y, z?]` ánh xạ sang `(X, Y, Z) = (x, z ?? 0, y)`. `rot` quay quanh trục `Y`, chiều kim đồng hồ khi nhìn từ trên, giống 2D.
- Board dựng từ `layout`:
  - tấm mạch theo `size`/`thickness`/`color`;
  - header (thân nhựa + chốt kim loại) đúng vị trí và pitch;
  - các linh kiện trên board (`parts`: MCU, LD2, B1).
- `view.mode` / `view.camera` lưu vào `scene.json` (17.3). Đổi `view` **không** tạo bước Undo.

## 3. `parts3d.js`: registry hình 3D (17.4)
- 14 loại của danh mục: mesh dựng bằng code, kích thước như module thật, điểm neo **mọi** chân (kể cả chân nguồn).
- LCD và OLED: mặt hiển thị là `CanvasTexture` từ **chính canvas của board ảo**.
- `type` lạ: hộp xám có nhãn, chân xếp một hàng. Không bao giờ lỗi.

### 3b. Model `.glb` tùy chọn (17.4b)
- Hình dựng bằng code (mục 3) luôn là mặc định. Thêm đường nạp `.glb` theo `web-ui/models/manifest.json`: có file hợp lệ thì dùng, không thì giữ hình code.
- Vendor thêm `GLTFLoader` cùng three.js. Nạp chậm, cache theo `type`.
- Dùng node `anchor_<role>` trong file làm điểm neo chân; chân nào thiếu thì giữ điểm neo của `parts3d.js`.
- Mọi lỗi (thiếu file, hỏng, quá 300 KB, kích thước lệch > 10 %) → hình code + cảnh báo console, 0 lỗi JS.
- File mẫu đã có sẵn ở `coordination/assets/models/` (`hx711.glb`, `manifest.json`, script nguồn `hx711.py`). Chép `hx711.glb` và `manifest.json` vào `web-ui/models/` để nghiệm thu tiêu chí 17.9 mục 8. Model này mới là **ước lượng** (`verified: false`): kích thước chip theo datasheet, kích thước bo và vị trí hàng chân chưa đo thật.

## 4. Thao tác (17.5)
- **Camera:** OrbitControls, nút "Nhìn từ trên" (trực giao), "Vừa khung", không cho camera xuống dưới mặt bàn.
- **Linh kiện:**
  - click chọn;
  - kéo trên mặt bàn, bắt lưới 1 mm (Shift: 5 mm);
  - `R` xoay 90°, `Delete` xóa, `Ctrl+D` nhân bản;
  - **một lần kéo = một bước Undo**.
- **Nối dây:**
  - click chân linh kiện rồi click chân header, hoặc theo chiều ngược lại;
  - chân hợp lệ sáng theo `need`/`caps`, chân bị giữ không nhấn được;
  - `Esc` hủy;
  - hover hiện tooltip phóng to: tên, `role`, `label` chân, lỗi từ `issues`.
- **I2C:**
  - STM32: chọn bus theo chân đúng vai trò trong `i2c_buses` (`[scl, sda]`); chân không thuộc bus nào thì báo và không nối;
  - ESP32: ghi `sda`/`scl`.
- **Nguồn:** chân `power` nối vào header `3V3`/`5V`/`GND`, gọi `setWire(…, {to})`.
- **Tháo dây:** chọn dây, nhấn `Delete`.
  - Dây tín hiệu: linh kiện về `slot: null` kèm `draft` các chân còn lại, slot phía sau lùi chỉ số, tất cả trong **một** lệnh Undo. Nếu store chưa có command này thì thêm, kèm test.
  - Dây I2C: chỉ thiết bị đó về nháp.

## 5. Trạng thái khi chạy và tương tác (17.6)
- **Đầu ra** lấy từ cùng sự kiện của board ảo:
  - LED (cả LD2), RGB;
  - servo quay theo góc;
  - LCD/OLED (canvas texture);
  - TM1637, buzzer, giờ DS3231.
- **Đầu vào:**
  - nút (cả B1): nhấn chuột là nhấn, thả là nhả;
  - cảm biến: click mở popover chứa **chính widget của board ảo**, không làm thanh trượt thứ hai.

## 6. Chuyển chế độ, dự phòng, hiệu năng (17.7)
- **Nút 2D/3D.** Mở lần đầu theo `view.mode`; không có thì chọn 3D nếu có WebGL.
- **Không WebGL hoặc `webglcontextlost`:** tự về 2D, hiện một dòng thông báo, 0 lỗi JS.
- **Vẽ theo yêu cầu:** chỉ render khi có thay đổi; tab ẩn thì dừng.
- **Đo fps** khi chạy mạch `Final` và ghi vào báo cáo.

## 7. Móc kiểm thử `window.__vhalScene3d` (17.8, bắt buộc)
- `ready`, `mode`, `frames`;
- `screenPos(target)` trả tọa độ client (CSS px) cho:
  - `{inst, role}`;
  - `{board: "PA5"}` hoặc `{board: "GND", index: 0}`;
  - `{inst}`;
  - `{wire: [inst, role]}`.

Claude sẽ nghiệm thu bằng **click chuột thật của CDP** vào các tọa độ này, nên tọa độ phải đúng điểm click được: không bị che, nằm trong canvas, `visible: false` nếu khuất.

## Test (của bạn)
- **Không cần GPU:** ánh xạ tọa độ scene ↔ 3D, chọn bus I2C theo chân, lệnh tháo dây (store), registry đủ điểm neo cho cả 14 loại, `type` lạ không lỗi.
- **WebGL qua Chrome headless + SwiftShader** (`--use-angle=swiftshader --enable-unsafe-swiftshader`):
  - canvas có pixel khác nền;
  - click `screenPos({board: "PA5"})` chọn đúng chân;
  - ảnh chụp mạch `Final` khi chạy.
- **Dự phòng:** Chrome `--disable-gpu --disable-software-rasterizer` tự về 2D; giả lập mất context bằng `WEBGL_lose_context`.
- **Hồi quy:** `test_f1_workbench.py`, `test_e4_*`, `coordination/f1_accept_final.py`, `coordination/f1_accept_combos.py`, `coordination/ui_check.py`.
- Chạy **tuần tự**, không cùng lúc với agent khác.

## Báo cáo
Ghi vào `web-ui/REVIEW_F2_REPORT.md`:
- danh sách file đổi;
- phiên bản three.js và checksum;
- lệnh test cùng kết quả thật;
- số fps đo được;
- ảnh 3D mạch `Final` đang chạy.
