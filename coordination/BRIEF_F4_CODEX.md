# Brief F4 — Codex (`bridge/`)

Giai đoạn F4 thêm vật liệu dựng sẵn (tấm, khối, thanh), gắn bề mặt tự do và gắn vào trục servo vào `scene.json` (schema 3). Hợp đồng ở **PROJECT_SPEC mục 19**. Bridge **không thêm API** và không hiểu nội dung scene. Chỉ sửa `bridge/`. Bắt đầu khi F3 đóng.

## Việc
1. Test: dự án có `scene.json` schema 3 (`prim`, `tilt`, attach bề mặt, attach `horn`), cả bản hợp lệ lẫn bản hỏng:
   - Run và chấm bài vẫn như không có scene;
   - `/api/project/analyze` trả nguyên `scene` của runtime.
   - Dùng runtime thật. `skipif` theo `SCENE_VERSION < 3`, lý do `runtime F4 chưa có`.
2. Cuối giai đoạn: chạy **toàn bộ** `pytest bridge/tests` **một lượt sạch**, tuần tự, không cùng lúc với agent khác.
   - Lượt F3 của bạn có 10 lỗi và 5 error rồi chỉ chạy lại các ca lỗi. Lần này cần **một lượt toàn bộ xanh**.
   - Nếu có ca chập chờn, ghi rõ ca nào, chạy lại riêng mấy lần, và lý do.

## Báo cáo
Ghi vào `bridge/REVIEW_F4_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật.
