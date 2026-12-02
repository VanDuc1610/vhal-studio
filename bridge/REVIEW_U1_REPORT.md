# Báo cáo U1b — Bridge

Đã đọc `coordination/BRIEF_U1_CODEX.md` và toàn bộ mục 30 của `PROJECT_SPEC.md`. Phạm vi thay đổi mã nguồn: chỉ `bridge/`.

## Thay đổi

- `bridge/projects.py`: thêm lớp chuyển tiếp `code_pins` và `pin_defines`. Kiểm tra envelope `files`, lấy danh sách node bằng chính sách runtime, mặc định node đầu tiên (dự án một board là node duy nhất; manifest một node có tên khác `main` cũng được hỗ trợ). Chuyển toàn bộ files và node cho runtime để runtime tự xử lý thư mục, board và chân.
- `bridge/server.py`: thêm `POST /api/project/code_pins` và `POST /api/project/pin_defines`. Trả nguyên kết quả runtime; toàn bộ xử lý dự án chạy trong `asyncio.to_thread`.
- Node không tồn tại trả 404 với thông báo tiếng Việt. Node sai kiểu/rỗng, files không hợp lệ, lỗi dự án và `ValueError` trả 400 với thông báo tiếng Việt. `ProjectError` của runtime kế thừa `ValueError`, nên cũng được xử lý. Style khác `arduino|idf|hal` trả 422; bỏ style hoặc gửi null để runtime tự chọn. Runtime chưa có U1 trả 400 thay vì 500.
- `/api/parts` đã chuyển nguyên kết quả runtime, nên giữ nguyên implementation; không bổ sung metadata giả khi runtime cũ chưa có.
- `bridge/tests/test_phase_u1.py`: kiểm tra dạng trả về, files dạng list/object, mặc định node, hai board có id khác `main`, chuyển style, 404/422, envelope lỗi, ProjectError/ValueError, runtime chưa có U1, catalogue cũ/mới và việc runtime thực thi ngoài event loop. Có ca runtime thật cho metadata, Arduino PIR GPIO4, HAL LED PA5, pin_defines và chọn GPIO4/GPIO13 theo node; dùng skipif với lý do `runtime U1 chưa có` khi chưa có hàm tương ứng.

Không sửa test cũ, hành vi route cũ hoặc mã runtime/UI.

## Kiểm tra đã thực hiện

- Python AST parse thành công cho `projects.py`, `server.py` và `test_phase_u1.py`.
- Runtime U1 xuất hiện trong lúc thực hiện. Smoke check trực tiếp bằng Python hệ thống xác nhận: Arduino `PIR_PIN 4` thành `GPIO4`, `guess.type == pir`; HAL `LED_Pin` + `LED_GPIO_Port` thành `PA5`.
- Smoke check dự án hai board xác nhận mặc định node `sensor` cho `GPIO4`, chọn node `control` cho `GPIO13`, giữ toàn bộ manifest và đường dẫn có tiền tố khi gọi runtime.
- Smoke check tạo khai báo thật cho Arduino, IDF và HAL thành công; có dòng khai báo, HAL tự chọn style `hal`.
- Kiểm tra toàn bộ catalogue thật có group hợp lệ, tags dạng list và popular dạng bool thành công.

## Giới hạn kiểm thử / bàn giao

Chưa thể xác nhận pytest xanh. Đã thử:

```powershell
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_u1.py -q -p no:cacheprovider
bridge/.venv/Scripts/python.exe -m pytest bridge/tests -q -p no:cacheprovider
```

Cả hai bị chặn trước khi chạy test: `Unable to create process ... Access is denied.` Đây đúng là giới hạn sandbox đã nêu trong brief.

Thử Python hệ thống với `python -m pytest bridge/tests -q -p no:cacheprovider` cũng không chạy được vì `No module named pytest`. Python hệ thống chạy được các smoke check thư viện chuẩn và runtime nêu trên; chúng không thay thế kiểm thử HTTP hoặc hồi quy toàn bộ.

Claude cần chạy lại hai lệnh pytest trên trong môi trường được phép dùng venv. Chưa có số lượng pass/fail pytest để báo cáo.
