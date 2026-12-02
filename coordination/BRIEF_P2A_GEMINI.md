# Brief P2a — Gemini (`web-ui/`)

**Làm sau khi xong P1 UI** (`BRIEF_P1_GEMINI.md`). P2a thêm 2 cảm biến I2C:
- `bme280`: nhiệt độ, độ ẩm, áp suất;
- `bh1750`: ánh sáng.

Hợp đồng ở **PROJECT_SPEC mục 32**; phần của bạn là **32.7**, đọc cả 32.2 và 32.4. Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–P1, U1 và test cũ.

## Dữ liệu (runtime Claude + bridge Codex làm song song)
- **`GET /api/parts`:** `version: 5`, có 2 part `i2c` mới.
  - Mỗi part có prop `address` dạng enum: 118/119 cho BME280, 35/92 cho BH1750.
  - Fallback catalog trong `projectStore.js` cũng thêm 2 part này.
- **`vhal.json`:** `wiring.i2c.bme280` và `wiring.i2c.bh1750` mang địa chỉ (số thập phân).
- **Tin gửi:** `{"type":"bme280","temp"?,"hum"?,"press"?}` (mC, m%RH, Pa) và `{"type":"bh1750","lux"?}`, kèm `node` khi có nhiều board.
- **Bridge broadcast:** `input_state.bme280` và `input_state.bh1750`. UI đồng bộ thanh trượt theo các gói này.
- **Kiểm điện:** trùng địa chỉ và cảnh báo H1 do runtime trả; UI chỉ hiện như các lỗi khác.

## Việc
Làm đúng 32.7:
- hình 2D/3D cho 2 module;
- thanh trượt T/H/P và lux (lux theo thang log, có nút nhanh);
- chọn địa chỉ;
- nhịp gửi tin;
- thẻ thông tin;
- hook `sensorValues(instId)` và DOM `input[data-env-field]`, `select[data-i2c-addr]`.

## Test
Viết `web-ui/tests/test_p2a_sensors.py`: CDP Chrome headless, **chuột/phím thật**; JS chỉ dùng để đọc trạng thái. Các ca:
- thêm 2 part, nối I2C;
- kéo thanh trượt, kiểm tin gửi đi và nhịp ≤ 1 tin/100 ms;
- đổi địa chỉ thì `vhal.json` đổi;
- lưu → tải lại → mở zip giữ địa chỉ, còn giá trị đo không lưu;
- 1366×768 không tràn ngang, không lỗi JS.

**Như P1:**
- Bạn chỉ viết code và test, **không chạy test UI**.
- Test tự lấy TEST_LOCK và luôn in `SUMMARY: n/m`.
- Xóa profile Chrome tạm sau khi trình duyệt thoát.
- **Không sửa `coordination/`.**

## Báo cáo
`web-ui/REVIEW_P2A_REPORT.md`.
