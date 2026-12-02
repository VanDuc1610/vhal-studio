# Brief F6 — Codex (`bridge/`)

F6 thêm 5 linh kiện mới: motor, stepper, sr595, encoder, keypad. Hợp đồng ở **PROJECT_SPEC mục 21** (đọc 21.2–21.4). Có **tin mới**, nên bridge phải chuyển tiếp, cache và chấm được. Chỉ sửa `bridge/`.

Runtime (Claude) làm song song. Test cần runtime mới thì `skipif` theo `project.parts()["version"] < 3`, lý do `runtime F6 chưa có`.

## Việc
1. **Tin ra** `motor`, `stepper`, `sr595`:
   - chuyển qua WebSocket;
   - cache trạng thái cuối, để UI tải lại trang thấy đúng;
   - xóa cache khi chạy firmware mới.
2. **Tin vào** `encoder` (`steps` / `sw`) và `keypad` (`key`, `state`):
   - kiểm dạng (id trong giới hạn runtime, `steps` là số nguyên khác 0 và |steps| ≤ 100, `key` thuộc `0-9 A-D * #`) rồi gửi xuống firmware;
   - không cache như giá trị đặt lúc dừng (16.6), vì đó là sự kiện;
   - riêng phím đang giữ thì nhớ để gửi lại khi Run.
3. **Chấm bài** (`grade.py`, 21.4):
   - bước `encoder`, `encoder_sw`, `key` (nhấn-thả theo `ms`, hoặc giữ theo `state`);
   - điều kiện `motor` (`dir`, `min`/`max` duty), `stepper` (`min`/`max` pos), `sr595` (`is`);
   - `initial.keypad`;
   - validator báo lỗi rõ ràng như các bước cũ. Giới hạn id lấy từ runtime.
4. **Test với runtime thật:**
   - Run/chấm `09_conveyor` (F446, ESP32) và `lab09_door_lock` (native + Renode) khi Claude xong;
   - tin mới đi qua và cache đúng khi tải lại trang;
   - kịch bản lab sai dạng bị từ chối;
   - dự án/lab trước F6 chạy và chấm như cũ.
5. **Cuối giai đoạn:** chạy **toàn bộ** `pytest bridge/tests` một lượt sạch, tuần tự, không cùng lúc với agent khác. Có ca chập chờn thì ghi rõ ca nào, chạy lại riêng mấy lần, lý do.

## Báo cáo
Ghi vào `bridge/REVIEW_F6_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật.
