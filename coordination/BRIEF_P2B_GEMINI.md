# Brief P2b — Gemini (`web-ui/`)

P2b thêm 2 thiết bị đo I2C:
- `ads1115`: ADC 16 bit, 4 kênh A0–A3;
- `ina219`: đo điện áp bus, dòng điện, công suất.

Hợp đồng ở **PROJECT_SPEC mục 33**, đọc 33.2 và 33.4. Khung giống P2a (mục 32), phần bạn vừa làm cho BME280/BH1750. Dùng lại cách làm thanh trượt, chọn địa chỉ và nhịp gửi tin (≤ 1 tin mỗi 100 ms khi kéo, có gửi cuối, không gửi giá trị trùng).

Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–P2a, U1 và test cũ (`test_p1_parts` 8/8, `test_p2a_sensors` 7/7).

## Dữ liệu
- **`GET /api/parts`:** `version: 6`, thêm `ads1115` và `ina219`.
  - Prop `address` dạng enum: 72..75 cho ADS1115; 64, 65, 68, 69 cho INA219.
  - INA219 có thêm prop `shunt_mohm` (mặc định 100).
  - Fallback catalog cũng thêm 2 part này.
- **Chân không nối MCU:** `a0`–`a3` của ADS1115 và `vin+`/`vin-` của INA219 là đầu đo. Không vẽ dây từ các chân này tới chân MCU; giá trị nhập ở bảng Thuộc tính.
- **Tin gửi:**
  - `{"type":"ads1115","a0"?..."a3"?}` (mV, −300..6000);
  - `{"type":"ina219","bus_mv"?,"current_ma"?}`.
- **Bridge broadcast:** `input_state.ads1115` và `input_state.ina219`.

## Việc
1. **Hình 2D/3D:**
   - ADS1115: module xanh 10 chân;
   - INA219: module tím, có cầu đấu VIN+/VIN−.
2. **Bảng Thuộc tính:**
   - ADS1115: 4 thanh trượt A0–A3 (0..5000 mV, bước 1);
   - INA219: thanh bus 0..26 V và thanh dòng −3,2..3,2 A;
   - chọn địa chỉ ở cả hai part.
3. **Thẻ thông tin:** giải thích ADDR, PGA/FS của ADS1115, shunt và calibration của INA219. Ghi rõ ADS1115 ở 0x48 trùng địa chỉ LM75.
4. **Hook:** `sensorValues(instId)` trả thêm các trường mới; DOM `input[data-env-field="a0|a1|a2|a3|bus_mv|current_ma"]`.

## Test
`web-ui/tests/test_p2b_measure.py`, cùng khung với `test_p2a_sensors.py`.

**Như các vòng trước:**
- Bạn chỉ viết code và test, **không chạy test UI**.
- Test tự lấy TEST_LOCK, luôn in `SUMMARY`, và xóa profile Chrome tạm.
- **Không sửa `coordination/`.**

## Báo cáo
`web-ui/REVIEW_P2B_REPORT.md`.
