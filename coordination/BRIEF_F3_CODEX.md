# Brief F3 — Codex (`bridge/`)

Giai đoạn F3 thêm vỏ máy (vật thể không có điện) và chuyển động hiển thị vào `scene.json` (schema 2). Hợp đồng ở **PROJECT_SPEC mục 18**. Bridge **không thêm API** và không hiểu nội dung scene. Chỉ sửa `bridge/`. Bắt đầu sau khi F2 đóng.

## Việc
1. Test: dự án có `scene.json` schema 2 (có `objects`, `attach`, `anim`), cả bản hợp lệ lẫn bản hỏng:
   - Run và chấm bài vẫn chạy như không có scene;
   - `/api/project/analyze` trả nguyên `scene` của runtime (`ok`, `warnings`).
   - Dùng runtime thật. `skipif` khi runtime chưa hỗ trợ schema 2, lý do `runtime F3 chưa có`.
2. Test: file `.glb` trong `web-ui/models/` được phục vụ đúng (status 200, nội dung nhị phân giữ nguyên, MIME `model/gltf-binary` hoặc `application/octet-stream`).
   - Nếu StaticFiles trả MIME khác mà trình duyệt vẫn nạp được thì chỉ cần ghi lại.
   - Nếu cần đăng ký MIME thì sửa trong `bridge/`.
3. Cuối giai đoạn: chạy **toàn bộ** `pytest bridge/tests` một lượt, **tuần tự**, không cùng lúc với agent khác.

## Báo cáo
Ghi vào `bridge/REVIEW_F3_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật.
