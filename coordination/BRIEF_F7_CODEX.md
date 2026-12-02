# Brief F7 — Codex (`bridge/`)

F7 làm lại giao diện thành "bàn trống + kéo linh kiện theo nhóm" (PROJECT_SPEC mục 22). Gần như toàn bộ là việc của Gemini. Định dạng `vhal.json`, `scene.json` và zip dự án không đổi.

## Việc (nhỏ)
1. **`GET /api/parts`:** runtime giờ trả thêm `categories` và mỗi part có `category` (22.2).
   - Kiểm bridge chuyển nguyên hai trường này, không lọc bớt.
   - Thêm test `bridge/tests/test_phase_f7.py`:
     - có đủ 5 khóa `categories`;
     - mọi part có `category` thuộc `categories`;
     - `version` vẫn là 3.
2. **Dự án chưa có board** (bàn trống). UI sẽ không gọi Run/Lưu khi chưa có board. Nếu một endpoint nhận dự án thiếu board, nó phải trả lỗi 4xx rõ ràng (không 500). Kiểm các endpoint dự án/run hiện có và thêm test cho trường hợp này.
3. **Hồi quy:** `pytest bridge/tests` toàn bộ.

**Chạy tuần tự, không chạy cùng lúc với agent khác.**

## Báo cáo
Ghi vào `bridge/REVIEW_F7_REPORT.md`: file đổi, lệnh test, kết quả thật.
