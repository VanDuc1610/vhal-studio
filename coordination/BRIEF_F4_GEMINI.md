# Brief F4 — Gemini (`web-ui/`)

Giai đoạn F4 biến trình dựng thành **bàn làm việc tự do**. Đây là yêu cầu chính của người dùng: tự lấy tấm bìa (fomex trắng), khối, board, linh kiện, thiết bị; đặt, ghép, gắn ở bất kỳ đâu để dựng **mọi** dự án, không chỉ máy cho ăn. Hợp đồng ở **PROJECT_SPEC mục 19**, đọc trước khi làm. Chỉ sửa `web-ui/`. Bắt đầu khi F3 đóng.

## 1. Vật liệu dựng sẵn (19.2)
- **`objects[].prim`**: `panel` (tấm), `block` (khối), `bar` (thanh). Có `size`, `thick`, `material` (`foam`/`mdf`/`acrylic`/`plastic`), `color`.
- **`tilt`** (quay quanh X cục bộ, sau `rot`).
- **Gốc** ở tâm mặt đáy, +Y lên, +Z trước. Mặt ký hiệu `±x`, `±y`, `±z`.
- **Dựng bằng code** (không file model). Fomex: trắng, mờ, cạnh hơi xám để nhìn rõ độ dày. Mica: trong suốt.
- **Thư viện "Vật liệu":**
  - tấm A4 210 × 297, tấm 300 × 200, tấm tùy chỉnh;
  - khối;
  - thanh;
  - mica.

  **Đặt cạnh các thứ đã có**, không đè lên. Áp dụng cho cả vật thể `.glb` (góp ý F2/F3).
- **Bảng thuộc tính:** tên, kích thước, độ dày, vật liệu, màu, Dựng đứng / Nằm, xoay 90°.

## 1b. Linh kiện chỉ hình (19.2b, gộp vào F4)
- `prim: {type: "visual", ref, size?, label?}`. Registry `web-ui/visualparts.js` có tối thiểu 30 `ref` theo 19.2b (breadboard, Arduino Uno/Nano, Blue Pill, ESP32-CAM, Pico, điện trở, tụ, transistor, IC DIP, relay, PIR, MPU6050, BME280, MQ-2, L298N, động cơ…), dựng bằng code với kích thước thật phổ biến.
- `ref` lạ: hộp xám có nhãn, không lỗi, không xóa dữ liệu. Có thể nạp `.glb` với manifest `kind: "visual"`.
- **Không chân nối, không vào `vhal.json`.** Luôn có nhãn **"chưa mô phỏng"** ở cả 3D lẫn 2D (2D: hình chữ nhật viền đứt).
- Thư viện có nhóm "Linh kiện chỉ hình (chưa mô phỏng)" kèm ô tìm kiếm.

## 2. Gắn bề mặt tự do (19.3)
- **`attach: {object, at, normal, spin}`** cho instance, board **và vật thể**. Khung gắn đúng như 19.3 (Y = normal; Z = hình chiếu +Z của cha, hoặc +Y của cha nếu normal song song Z; rồi quay `spin`).
- **Kéo để gắn:**
  - raycast mặt dưới con trỏ, bóng mờ, bắt lưới 1 mm (Shift: 5 mm) theo hệ của mặt;
  - `R` khi đang kéo thì `spin` += 90°;
  - mount gần (≤ 15 mm) thì hít;
  - thả là gắn (1 bước Undo); thả ngoài mọi bề mặt là gỡ, giữ X/Z thế giới.
- **Kéo thứ đang gắn:** trượt trên chính mặt đó (đổi `at`); ra khỏi mép thì gỡ hoặc gắn sang mặt khác.
- **Cấm vòng.** Tối đa 8 tầng. Di chuyển hoặc xóa cha: con đi theo / được gỡ giữ vị trí thế giới (như 18.4).

## 3. Gắn vào trục servo (19.3)
- **`attach: {inst: servoId, mount: "horn"}`**, chỉ cho vật thể. Vòng `horn` sáng khi kéo vật thể tới gần đầu trục servo.
- **Khi chạy:** khung quay theo góc servo `(us − 500)/2000 × 180°` (kẹp 0–180°). Chưa có xung thì 90°. Stop thì giữ góc. Đổi mượt ≤ 150 ms. Không ghi scene, không tạo Undo.

## 4. Schema 3 (19.4)
- Chỉ ghi `schema_version: 3` khi dùng tính năng F4. Dự án F1–F3 phải lưu ra **y hệt từng byte**.
- Kiểm cục bộ giống runtime (19.4) để báo sớm, nhưng **runtime là chuẩn**.

## 5. Móc kiểm thử (19.6)
- `screenPos({object, local: [x, y, z]})`;
- `screenPos({horn: instId})`;
- `worldPose(kind, id)` → `{pos, quat}`;
- `hornDeg(instId)`.

Điều phối sẽ nghiệm thu bằng **chuột/phím thật** theo 19.8. Các tọa độ phải click/kéo được thật: không bị che, hoặc `visible: false` nếu bị che.

## 6. 2D (19.5)
- Vật liệu là hình chữ nhật nhìn từ trên; tấm dựng đứng hiện là hình hẹp.
- Thứ đang gắn có ghim.
- Gắn/gỡ qua menu: gắn qua menu thì đặt ở tâm mặt `+y`.

## Test (của bạn, chạy TUẦN TỰ)
- **Store:**
  - prim/tilt/attach bề mặt/horn đúng schema 3;
  - v1/v2 y hệt từng byte khi không dùng F4;
  - chặn vòng gắn;
  - Undo/Redo từng bước dựng hộp 5 mặt.
- **Khung gắn:** tính đúng cho `normal` theo 6 hướng trục và một hướng nghiêng.
- **WebGL (SwiftShader, chuột thật):**
  - kéo-gắn lên mặt tấm;
  - trượt trên mặt;
  - gắn thanh vào horn;
  - Run barie (ví dụ `07_barrier_hcsr04_servo.ino` do Claude viết) thì `hornDeg` đúng.
- **Hiệu năng:** 30 tấm + `Final` ≥ 30 fps (`measureFps`); đứng yên không vẽ.
- **Hồi quy:** F1–F3 và `ui_check`.

## Báo cáo
Ghi vào `web-ui/REVIEW_F4_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- fps;
- ảnh 3 kiểu dựng: trạm nhiệt độ trên tấm fomex, barie đang mở, hộp 5 mặt.

## Sau nghiệm thu (Claude, 2026-11-22) — G-F4-1
Nghiệm thu `coordination/f4_accept_final.py`: 35/36. Ca trượt:
- Chọn `nucleo_f411re`, nạp ví dụ `06_servo_rgb` (đấu dây mặc định), thêm tấm, gắn board lên tấm, xuất zip.
- Zip chỉ có `firmware.c` + `scene.json`, **không có `vhal.json`**, nên mở lại thành `nucleo_f446re`. Ví dụ dùng chung ghi "F446RE / F411RE" nên runtime không đoán được từ code.

Việc (chỉ `web-ui/`, hợp đồng ở PROJECT_SPEC 19.4, gạch "Board phải đi theo zip"):
1. `getExportProjectFilesArray()`: nếu dự án chưa có `vhal.json` và board có chân (như điều kiện ghi `scene.json`), thêm `{"board": "<board đang chọn>", "wiring": "default"}`. `vhal.json` đã có thì giữ nguyên từng byte.
2. Test: xuất zip trên F411 với ví dụ dùng chung, mở lại khi đang ở board khác → `nucleo_f411re`; dự án đã có `vhal.json` xuất ra giữ nguyên byte.
3. Chạy lại `web-ui/tests/test_f4_workbench.py` và `coordination/f4_accept_final.py` (tuần tự, không chạy cùng agent khác).

## Sau nghiệm thu lần 2 (Claude, 2026-11-22) — G-F4-2 (chỉ sửa test)
G-F4-1 đạt: zip xuất ra có `vhal.json` với board, ca F411 mở lại đúng. Nhưng `web-ui/tests/test_f4_workbench.py` chạy tuần tự 2 lần, cả hai lần 13/15:
1. **F4-2a `v1=False`** (lần nào cũng trượt):
   - Claude dò bằng đúng trình tự đó (L476, chế độ 3D, LED → feeder → tấm → Undo 2 lần) và chờ đổi board xong thì v1 trước và sau 2 lần Undo **giống hệt từng byte**. Undo của sản phẩm đúng.
   - Nghi vấn: test gọi `pickBoard('nucleo_l476rg')` rồi chỉ `sleep(300)`. Đổi board tải ví dụ bất đồng bộ, nên store bị nạp lại sau khi đã chụp `v1Before`.
   - Sửa: chờ đổi board xong (board-select đúng, `__vhalScene3d.ready`, files đã nạp) trước khi `clearToEmptyCircuit`. Khi trượt thì in phần khác nhau giữa `v1Before` và `v1AfterUndo`.
2. **F4-7b fps 14 và 25** (lần trước của bạn được 40):
   - Nghiệm thu của Claude cũng đo 30 tấm + feeder + Final đang chạy bằng `measureFps(1200)` và vẫn qua ≥ 30. SwiftShader phụ thuộc tải CPU.
   - Kiểm lại cảnh lúc đo có đúng chỉ gồm 30 tấm + feeder + Final không (vật thể còn sót từ ca trước thì xóa đi), và in số vật thể, số mesh lúc đo.
   - Nếu cảnh đúng mà vẫn dưới 30: báo số liệu, đừng hạ ngưỡng.
3. Chạy lại test 2 lần liền, tuần tự, khi Claude báo máy rảnh. Ghi kết quả vào `web-ui/REVIEW_F4_REPORT.md`.
