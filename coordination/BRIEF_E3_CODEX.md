# Brief E3 — Codex (`bridge/`)

Giai đoạn E3: chấm bài ESP32 trên QEMU + tiến độ/hủy chấm bài. Hợp đồng: **PROJECT_SPEC mục 14**, đọc trước khi làm. Người dùng chốt: bạn và Gemini làm trước, Claude làm runtime QEMU sau. Chỉ sửa `bridge/`.

## 1. Tiến độ và hủy chấm bài (14.3, mọi engine)
- `grade_id` tùy chọn trong `POST /api/grade`, kiểm định dạng, chặn trùng khi đang chạy.
- Phát `grade_progress` trên `/ws` theo đúng thứ tự 14.3 (`queued` chỉ khi phải chờ, `build`, `tests` done 0, rồi mỗi test xong một sự kiện có `index`, `test`, `passed`).
- `POST /api/grade/cancel`: idempotent; dừng cả cây process của mọi test đang chạy (native lẫn emulator), không chạy test mới, trả chỗ chấm, dọn thư mục build; lượt bị hủy trả `{"ok": false, "cancelled": true, "error": "Đã hủy chấm bài"}`.
- Thông điệp lỗi và phản hồi cuối hiện có giữ nguyên; test hiện có không được đổi kỳ vọng.
- CLI `python -m bridge.grade` không đổi.

Test (dùng firmware/runner giả chậm, không cần emulator thật):
- Thứ tự và nội dung sự kiện; không có `grade_id` thì không phát gì; lỗi biên dịch không có sự kiện `tests`.
- Hai lượt chấm khác `grade_id` chạy song song: sự kiện không lẫn nhau. Lượt thứ 3 phát `queued`.
- Hủy lúc đang chờ chỗ, lúc đang biên dịch, lúc đang chạy test. Sau khi hủy: 0 process firmware/runner/emulator sót (kiểm bằng PID thật), chỗ chấm được trả (lượt chấm mới chạy được ngay), thư mục build đã xóa.
- Hủy không đụng tới firmware tương tác đang chạy.
- `grade_id` sai định dạng, quá 64 ký tự, trùng.

## 2. Sẵn sàng chấm trên QEMU (tự bật khi runtime xong)
- Kiểm đường chấm `engine: emulator` cho board QEMU bằng runner giả nói giao thức 10.2 với `"emulator":"qemu"` (không có pool, không qua `LeaseProxy`). Phải chấm được, dọn sạch process, đúng giới hạn 2 emulator cùng lúc.
- Test live: chấm **lời giải** của cả 6 lab trên `esp32_arduino` (`solutions/esp32_arduino.ino`) và `esp32_idf` (`solutions/esp32_idf.c`), `engine: emulator`, so với native cùng file: điểm tối đa và từng test `passed` khớp.
  - `skipif` theo `api.engines()[board]["features"]` chưa có `virtual_clock`, lý do ghi đúng `QEMU chưa có đồng hồ ảo (E3)`. Hiện tại test sẽ skip; Claude xong runtime thì tự chạy.
  - In thời gian chấm từng lab cho cả hai engine (`-s`).

## Báo cáo
Ghi vào `bridge/REVIEW_E3_REPORT.md`: file đổi, lệnh test + kết quả thật, và chạy lại **toàn bộ** `pytest bridge/tests` (không chỉ các nhóm liên quan).

Dọn luôn việc tồn đọng sau E2: xóa các thư mục `.test-e1-*`, `.test-e13-*`, `.test-e2-*`, `.test-native-job*`, `bridge/bridge/.cache-*` trong `bridge/`, để `--basetemp` / cache ở `%TEMP%`. Sửa cảnh báo `Unknown config option: cache_dir` trong `pytest.ini`. Log để ở TEMP, không để trong `bridge/`.
