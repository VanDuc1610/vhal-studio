# Báo cáo F2 — bridge

Ngày kiểm tra: 2026-11-22. Phạm vi: PROJECT_SPEC mục 17 và
coordination/BRIEF_F2_CODEX.md; chỉ sửa `bridge/`.

## File đổi

- `server.py`: đăng ký `.js` là `text/javascript` khi tạo app. Trên máy Windows
  hiện tại, StaticFiles trả `application/javascript` trước khi sửa, nên cần
  chuẩn hóa MIME để đáp ứng hợp đồng. Không thêm API.
- `tests/test_phase_f2.py`:
  - API chuyển nguyên layout mẫu lồng nhau, gồm header, null, số thực, parts và
    nhãn Unicode; generic không có layout.
  - Kiểm manifest runtime thật: mọi board khác generic có layout và API trả
    nguyên layout đó; generic không có trường này. Không skip khi thiếu dữ liệu.
  - File module giả tại `web-ui/vendor/three/three.module.min.js` trong TEMP
    được phục vụ nguyên nội dung UTF-8 với MIME `text/javascript`. Test chủ động
    đặt MIME host thành `application/javascript` để kiểm bản sửa.
- `REVIEW_F2_REPORT.md`: báo cáo này.

## Lệnh và kết quả thật

Dùng Python trong `bridge/.venv`. Kiểm process test bằng CIM trước mỗi lượt;
không phát hiện test agent khác tại thời điểm bắt đầu các lệnh dưới đây.

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest bridge/tests/test_phase_f2.py::test_static_javascript_module_mime bridge/tests/test_server.py -q --tb=short
```

**3 passed, 1 warning in 1.75s**, exit code 0.
Log: `%TEMP%/bridge-f2-mime-server.txt`.

Sau khi thêm test layout mẫu độc lập với runtime:

```powershell
python -m pytest bridge/tests/test_phase_f2.py bridge/tests/test_server.py -q --tb=short
```

**1 failed, 4 passed, 1 warning in 1.62s**, exit code 1.
Log: `%TEMP%/bridge-f2-targeted.txt`.
Ca thất bại: `test_boards_preserve_manifest_layout`, do `nucleo_f446re` trong
`c-runtime/boards/boards.json` chưa có `layout` tại thời điểm kiểm tra.
Test layout mẫu, MIME và hai test server đều đạt. Warning là
Starlette/httpx deprecation hiện có.

Các lượt đầu phát hiện MIME host không đúng hợp đồng và fixture ghi xuống
dòng CRLF trên Windows; đã sửa MIME production và ghi fixture bằng byte UTF-8.

## Chưa nghiệm thu toàn bộ

Chưa nhận xác nhận Gemini hoàn tất F2 và dừng test; chưa có báo cáo F2 của UI
trong workspace khi kiểm tra. Chưa chạy toàn bộ pytest để tuân thủ điều kiện
"sau khi Gemini xong" và không chạy đồng thời với agent khác.

Cần runtime bổ sung layout thật, sau đó nhận xác nhận Gemini xong, kiểm lại
không có test khác đang chạy và chạy đúng một lượt tuần tự:

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest bridge/tests -q -s --tb=short -rs
```

Chưa có kết quả toàn bộ cho F2; kết quả F1 trước đó không được dùng thay thế.
