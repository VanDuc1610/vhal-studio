# Brief P2b — Codex (`bridge/`)

P2b thêm 2 thiết bị đo I2C:
- `ads1115`: ADC 16 bit, 4 kênh;
- `ina219`: đo điện áp bus, dòng điện, công suất.

Hợp đồng ở **PROJECT_SPEC mục 33**, đọc 33.2 và 33.4. Khung giống hệt P2a (mục 32), phần bạn vừa làm cho `bme280`/`bh1750`. Hãy làm theo đúng mẫu đó.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–P2a và test cũ.

## Runtime (Claude) làm song song
- `PARTS_VERSION = 6`, `wiring.i2c.ads1115` (72..75), `wiring.i2c.ina219` (64, 65, 68, 69);
- firmware native nhận:
  - `{"type":"ads1115","a0"?,"a1"?,"a2"?,"a3"?}` (mV);
  - `{"type":"ina219","bus_mv"?,"current_ma"?}`;
- `features` có `"ads1115"`, `"ina219"`.

## Việc
1. **Allowlist và `validate_input`:**
   - `a0`..`a3`: −300..6000;
   - `bus_mv`: 0..26000;
   - `current_ma`: −3200..3200;
   - giá trị là số nguyên, không nhận bool; một trường sai thì bỏ cả tin.
2. **Cache:** như P2a. Cache từng trường, phát lại trước `sync`, cập nhật `input_state.ads1115` / `input_state.ina219`. Đổi địa chỉ hoặc tháo thiết bị thì xóa cache của thiết bị đó.
3. **Bước chấm:** `{"ads1115": {...}}` và `{"ina219": {...}}`. Mỗi test bắt đầu ở giá trị mặc định:
   - ADS1115: 0 mV ở cả 4 kênh;
   - INA219: 5000 mV, 0 mA.
4. **Test** `bridge/tests/test_phase_p2b.py`, cùng danh sách ca như `test_phase_p2a.py`. Ca native (`skipif` khi runtime chưa có) chạy `c-runtime/examples/nucleo_f446re/15_p2b_measure` và gửi `ads1115 a0=1234`; Serial phải in `A0=1234mV`.
5. **Không phá test cũ:** test cũ không được khóa cứng `parts().version` bằng một số cụ thể. Dùng `>=`, như đã sửa ở `test_phase_f7.py`.

**Môi trường:** sandbox của bạn không chạy được Python của venv. Claude sẽ chạy test và gửi lỗi lại.

## Báo cáo
`bridge/REVIEW_P2B_REPORT.md`.
