# Brief F3 — Gemini (`web-ui/`)

Giai đoạn F3 dựng dự án thành **một thiết bị hoàn chỉnh**: vỏ máy (vật thể không có điện), gắn board và linh kiện vào vỏ, cửa xả quay theo servo. Hợp đồng ở **PROJECT_SPEC mục 18**, đọc trước khi làm. Chỉ sửa `web-ui/`.

**Chỉ bắt đầu khi F2 đã đóng.** Trước đó bạn còn việc F2 mục 17.4b: nạp `.glb` tùy chọn bằng `GLTFLoader`, theo `BRIEF_F2_GEMINI.md` mục 3b, vì báo cáo F2 của bạn làm trước khi có điều khoản này.

## 1. Thư viện model (18.2)
- Đọc `web-ui/models/manifest.json` version 2:
  - `kind: "part"` là linh kiện (17.4b);
  - `kind: "object"` là vật thể;
  - manifest version 1 thì coi mọi mục là `part`.
- Giới hạn vật thể: ≤ 1 MB mỗi file, ≤ 8 MB cả thư mục. Linh kiện vẫn ≤ 300 KB.
- Lệch `size` hơn 10 %, nạp lỗi, hoặc thiếu file: vẽ hộp xám có nhãn và **giữ dữ liệu**.
- Đọc node `pivot_*` (quay quanh trục X cục bộ, giới hạn góc lấy từ `extras`) và `mount_*` (điểm gắn, Y cục bộ ra ngoài, Z cục bộ là phía trước).

## 2. `projectStore`: dữ liệu schema 2 (18.3)
- `objects[]` gồm `id` (duy nhất trên cả objects và instances), `model`, `name`, `pos`, `rot`, `anim`.
- `attach: {object, mount}` ở instance và `board`. Khi có `attach`, `pos`/`rot` là tọa độ **cục bộ** của mount.
- **Chỉ ghi `schema_version: 2`** khi có object hoặc attach. Dự án không dùng F3 phải lưu ra **y hệt từng byte** như trước.
- Command mới, mỗi cái là **một** bước Undo:
  - thêm/xóa/nhân bản/đổi tên/kéo/xoay vật thể;
  - gắn, gỡ (gỡ giữ vị trí thế giới);
  - xóa vật thể thì gỡ mọi thứ đang gắn và giữ vị trí thế giới, không xóa linh kiện;
  - đặt `anim`.
- **Mỗi mount một thứ.** Gắn trùng mount thì bị chặn kèm thông báo.

## 3. 3D (18.4, 18.5)
- **Thư viện vật thể:** thêm vào cảnh, kéo, xoay. Mọi thứ đang gắn đi theo.
- **Gắn bằng kéo:** kéo instance hoặc board tới gần mount (≤ 15 mm) thì mount sáng, thả ra thì gắn.
- **Gỡ:** menu chuột phải hoặc nút "Gỡ khỏi vỏ".
- **Nút "Hiện điểm gắn"** và **"Vỏ trong suốt"**. `screenPos` trả `visible: false` khi chân bị vỏ che.
- **Bảng thuộc tính vật thể:** chọn servo cho từng `pivot_*` và nhập `map` (mặc định `[[1000, 0], [2000, -90]]`, hoặc theo `min_deg/max_deg`).
- **Chuyển động:** sự kiện `servo` của instance được chọn sẽ quay pivot theo `map` (nội suy tuyến tính, kẹp ở hai đầu, đổi mượt ≤ 150 ms).
  - Stop thì giữ góc cuối.
  - Chuyển động không ghi vào scene, không tạo Undo.
- **Móc kiểm thử:** thêm `window.__vhalScene3d.pivotDeg(objectId, pivotName)`.

## 4. 2D (18.4)
- Vật thể là hình chữ nhật theo `size` nhìn từ trên, có tên, kéo/xoay được.
- Thứ đang gắn vẽ ở vị trí thế giới, có biểu tượng ghim.
- Gắn/gỡ qua menu (chọn mount theo tên).

## 5. Model mẫu (18.6)
- Claude đặt `feeder.glb` + `manifest.json` ở `coordination/assets/models/`. Bạn chép vào `web-ui/models/`.
- File hiện có `pivot_door` nhưng **chưa có `mount_*`**. Người dùng sẽ tạo lại file có mount. Trong lúc chờ, test bằng file hiện có: chuyển động cửa đã kiểm được; phần gắn chờ file mới.

## Test (của bạn, không cần GPU nếu được)
- **Store:**
  - schema 1 ↔ 2 (dự án không có vật thể lưu y hệt byte);
  - gắn/gỡ giữ vị trí thế giới;
  - xóa vật thể không xóa linh kiện;
  - Undo một bước cho cả cụm;
  - chặn trùng mount.
- **Ánh xạ** `map` µs → góc (nội suy, kẹp, `us = 0` giữ 0°).
- **WebGL** (SwiftShader, click chuột thật):
  - gắn bằng kéo;
  - kéo vỏ thì cả cụm đi theo;
  - Run `Final` → `pivotDeg` đúng −45° rồi 0°.
- **Dự phòng:** model hỏng → hộp xám, 0 lỗi JS.
- **Hồi quy:** F1 + F2 + `ui_check`. Chạy **tuần tự**, không cùng lúc với agent khác.

## Báo cáo
Ghi vào `web-ui/REVIEW_F3_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- fps khi chạy `Final` trong vỏ;
- ảnh: thiết bị nhìn trước, nhìn sau, cửa đang mở khi chạy.
