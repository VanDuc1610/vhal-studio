# Brief M2 — Codex (`bridge/`)

M2 thêm 4 board: `esp32s3_arduino`, `esp32s3_idf`, `esp32c3_arduino`, `esp32c3_idf`.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 37**; đọc kỹ 37.1, 37.2 và 37.4.
- Góp ý của bạn (`bridge/REVIEW_M2_CONTRACT.md`) được nhận gần như toàn bộ:
  - profile có `chip` và `framework` cho cả 6 id ESP32;
  - `available` / `features` theo từng chip;
  - `virtual_clock` chỉ khi đã kiểm thật;
  - build mồi / recipe theo chip;
  - LED RGB trên board là bus `ws2812` mặc định.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Runtime (Claude)
**Đã có:**
- `boards.json` có 4 id mới, `chip`/`framework`/`specs`;
- ví dụ 3 mỗi id, build native được.

**Đang làm:**
- QEMU S3/C3 (`api.engines()` theo chip);
- lab01–03 cho 4 id;
- `project.py` nhận diện import không ép về ESP32 cũ.

## Việc
1. Rà bridge: không suy chip từ id, không còn giả định `esp32_arduino` / `esp32_idf`. Sửa nếu có.
2. Viết `bridge/tests/test_phase_m2.py` theo 37.4:
   - `/api/boards` có 4 id + `chip` / `framework`;
   - board giả trong manifest để chứng minh bridge không phụ thuộc tên;
   - engines theo chip;
   - `/api/labs`: đặt `skipif` khi lab chưa khai báo board, vì Claude đang thêm;
   - grade native lab01 mỗi id;
   - cache build native phân biệt chip;
   - đổi board ESP32 → S3 → C3 thì reset input / khung WS2812;
   - `/api/examples` có 3 ví dụ mỗi id.
3. Test cũ không khóa cứng số board.

**Môi trường:** sandbox của bạn không chạy được Python venv. Claude sẽ chạy test.

## Báo cáo
`bridge/REVIEW_M2_REPORT.md`.
