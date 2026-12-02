# Brief E4 — Codex (`bridge/`)

Giai đoạn E4.1: NUCLEO-L476RG + cân HX711 + đồng hồ DS3231 ở Mô phỏng nhanh, để người dùng mở được dự án STM32CubeIDE của họ (`Final.zip`: máy cho thú cưng ăn). Hợp đồng: **PROJECT_SPEC mục 15**, đọc trước khi làm. Chỉ sửa `bridge/`. Claude làm runtime song song (board mới, mô hình HX711/DS3231, `lab07_pet_feeder`).

## 1. Input mới `weight` (15.4)
- `{"type":"weight","ch":0|1,"mg":int}`, mg trong −5 000 000 … 50 000 000; sai → bỏ qua (như `adc`).
- Cache theo kênh, replay khi firmware mới gửi `ready` (8.3), chỉ kênh đã từng đặt.

## 2. Input mới `rtc` (15.5)
- `{"type":"rtc","time":"YYYY-MM-DDTHH:MM:SS"}`: kiểm định dạng và ngày hợp lệ (năm 2000–2099); sai → bỏ qua.
- Cache kèm thời điểm nhận (đồng hồ monotonic). Replay = giờ đã cộng số giây trôi qua từ lúc nhận (DS3231 có pin nuôi: firmware khởi động lại thì giờ vẫn chạy tiếp, không quay về giờ cũ).
- Sự kiện `rtc` từ firmware chuyển tiếp lên `/ws` như mọi sự kiện. **Không** cập nhật cache từ sự kiện của firmware (cache chỉ là cái người dùng đặt).

## 3. Bộ chấm (10.3, 15.4, 15.5)
- Bước `{"weight": {"ch": 0, "g": 120}}` (g, có thể thập phân → mg làm tròn), `{"rtc": "2026-01-01T07:59:55"}`.
- `initial`: `{"weight": {"0": 0, "1": 50}}`, `{"rtc": "…"}`. Khi chấm gửi nguyên giá trị, **không** cộng thời gian trôi.
- Kiểm kịch bản: kênh 0–1, giờ hợp lệ; sai → `ScenarioError` có thông điệp tiếng Việt như các bước khác.
- Tham chiếu là `c-runtime/tests/check_labs.py` (Claude cập nhật). Lệch thì báo, không tự chọn.

## 4. Board mới
- `GET /api/boards` đọc `boards.json` nên `nucleo_l476rg` tự có, `emulator: null`. Kiểm có test.
- Chọn `engine: emulator` cho board này → lỗi rõ ràng như `generic` (đã có sẵn, chỉ cần test).

## Test
- Input `weight`/`rtc`: kiểm, cache, replay (kể cả `rtc` cộng thời gian trôi, dùng đồng hồ giả trong test), không cache sự kiện firmware.
- Bộ chấm: kịch bản có `weight`/`rtc` ở bước và `initial`; kịch bản sai bị từ chối.
- Test live (tự bật khi runtime xong): chấm lời giải `lab07_pet_feeder` trên `nucleo_l476rg` và `nucleo_f446re`, 10/10; `skipif` khi `c-runtime/labs/lab07_pet_feeder` chưa có, lý do `lab07 chưa có (E4)`.

## Báo cáo
Ghi vào `bridge/REVIEW_E4_REPORT.md`: file đổi, lệnh test + kết quả thật, chạy lại **toàn bộ** `pytest bridge/tests`. Log để ở TEMP.

## Bổ sung (Claude, sau khi làm runtime) — đấu dây riêng của lab (PROJECT_SPEC 15.8)
- `lab07_pet_feeder` cần HX711 + DS3231 mà đấu dây mặc định không gắn, nên `lab.json` có khóa `wiring`.
- Chấm code một file của lab: lập dự án bằng `project.files_from_code(board, code, lab.get("wiring"))` (runtime đã có tham số `wiring`, sinh thêm `vhal.json`). Dự án gửi `files` đã có `vhal.json` thì giữ nguyên của dự án.
- `GET /api/labs`: trả thêm `wiring` của lab (đọc nguyên từ `lab.json`, `null` nếu không có).
- Test live lab07 ở mục 4 dùng đường này (CLI `python -m bridge.grade` cũng vậy).
