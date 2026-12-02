# Brief F5 — Codex (`bridge/`)

F5 đợt 1 thêm 11 linh kiện và board `bluepill_f103`. Hợp đồng ở **PROJECT_SPEC mục 20** (đọc 20.2 và 20.6). **Không có loại tin mới.** Chỉ sửa `bridge/`.

Runtime (Claude) làm song song. Test cần runtime mới thì `skipif` theo `project.parts()["version"] < 2`, lý do `runtime F5 chưa có`.

## Việc
1. **Bỏ số cứng về giới hạn:** `N_BTN`, `N_ADC`, `range(2)`, `0 <= id < 2`… trong `grade.py`, `runner.py` và mọi chỗ khác.
   - Đọc từ runtime (`project.parts()`: `max` theo `key`, hoặc `project.LIMITS`).
   - Sau F5: `buttons` 8, `adc` 4.
   - Áp cho ba chỗ: tin vào lúc Run, cache giá trị lúc dừng và replay khi Run (16.6), kiểm `lab.json` (`initial`, bước `btn`/`adc`).
   - Giới hạn **giá trị** (btn 0/1, ADC 0–4095) giữ như cũ.
2. **Tin `lcd` 4 hàng** (`rows` dài 4, có `cols: 20`): chuyển qua và cache nguyên vẹn, kể cả khi UI tải lại trang.
3. **Test với runtime thật:**
   - Run + chấm trên `bluepill_f103` (Mô phỏng nhanh) với ví dụ của board;
   - dự án dùng đủ 11 part mới: Run được, `vhal.json` qua `/api/project/analyze` đúng; 8 nút/cảm biến số và 4 kênh analog cùng lúc nhận đúng giá trị (gửi `btn` id 0–7, `adc` ch 0–3, đọc lại qua UART của firmware test);
   - `lab08_smart_home` (đã có, chỉ `nucleo_f446re`/`nucleo_f411re`): lời giải 10/10, bài sai thấp hơn, cả native và Renode;
   - 1602 + 2004 cùng lúc và DS1307 + DS3231 cùng lúc → `/api/wiring/check` trả lỗi ở cả hai slot;
   - dự án/lab trước F5 chạy và chấm như cũ.
4. `engines()` có feature mới `lcd2004`, `ds1307`; Renode của Blue Pill có thể `available: false` kèm lý do. Bridge chỉ chuyển tiếp, test lại cho chắc.
5. **Cuối giai đoạn:** chạy **toàn bộ** `pytest bridge/tests` một lượt sạch, tuần tự, không cùng lúc với agent khác. Có ca chập chờn thì ghi rõ ca nào, chạy lại riêng mấy lần, lý do.

## Báo cáo
Ghi vào `bridge/REVIEW_F5_REPORT.md`: danh sách file đổi, lệnh test và kết quả thật.
