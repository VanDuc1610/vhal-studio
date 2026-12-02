# Brief F2 — Codex (`bridge/`)

Giai đoạn F2 làm bàn làm việc 3D trên giao diện. Hợp đồng ở **PROJECT_SPEC mục 17**. Phần lớn việc là của Gemini (UI) và Claude (`boards.json → layout`). Bridge **không thêm API** nào. Chỉ sửa `bridge/`.

## Việc
1. `GET /api/boards` trả nguyên trường `layout` mới của mỗi board (17.2). Thêm test kiểm:
   - `layout` đi qua nguyên vẹn;
   - board `generic` không có `layout`.
2. File tĩnh `web-ui/vendor/three/*.js` nạp bằng `<script type="module">` phải được phục vụ với MIME `text/javascript`. Thêm test bằng một file `.js` giả trong thư mục `web-ui` tạm. Nếu StaticFiles đã đúng thì chỉ cần test.
3. Sau khi Gemini xong: chạy **toàn bộ** `pytest bridge/tests` một lượt, **tuần tự**, không cùng lúc với agent khác.

## Báo cáo
Ghi vào `bridge/REVIEW_F2_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật.
