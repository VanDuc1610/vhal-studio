# Brief M2 — Gemini (`web-ui/`)

M2 thêm 4 board: `esp32s3_arduino`, `esp32s3_idf`, `esp32c3_arduino`, `esp32c3_idf`.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 37**; đọc kỹ 37.1, 37.2 và 37.5.
- Góp ý của bạn (`web-ui/REVIEW_M2_CONTRACT.md`) được nhận gần như toàn bộ:
  - giữ `family: "esp32"`, thêm `chip` / `framework`;
  - `layout.model`: `esp32s3_devkitc` / `esp32c3_devkitm`;
  - `layout.parts` `kind:"ws2812"`, `kind:"usb"` có `variant`;
  - `specs`;
  - LED RGB trên board = bus `ws2812` mặc định, nối sang chân khác thì LED onboard tắt;
  - `onboardLeds()` có phần tử `kind:"ws2812"`;
  - wiring S3 đã tách GPIO8 (I2C) khỏi ADC (GPIO1 / GPIO10).

## Runtime đã có
- `c-runtime/boards/boards.json`: 4 id mới đủ dữ liệu; 2 id ESP32 cũ có thêm `chip` / `framework` / `specs`; mọi board có `specs`.
- Ví dụ `examples/esp32s3_arduino`, `esp32s3_idf`, `esp32c3_arduino`, `esp32c3_idf` (`01_blink_rgb`, `02_button_adc`, `03_i2c_lm75`), chạy native.

## Việc (37.5)
1. **Bỏ hardcode `esp32_arduino` / `esp32_idf`:** đổi ngôn ngữ / file người dùng, thư viện linh kiện, alias `TX0/RX0`, `getBlankStarterCode`… dùng `framework` / `chip` / `layout.model`.
2. **Bộ chọn board / Ctrl+K / thư viện:**
   - nhóm ESP32 gồm 3 chip × 2 framework;
   - từ khóa `s3`, `c3`, `riscv`;
   - thư viện linh kiện mỗi chip một mục, giữ test U1b.
3. **3D DevKitC-1 (S3) và DevKitM-1 (C3)** theo `layout`; LED RGB `kind:"ws2812"` sáng màu thật theo khung `ws2812`.
4. **Bảng mạch ảo:** ô LED RGB onboard.
5. **Thông tin board** từ `specs`; huy hiệu `pins[].onboard`.
6. **Hook:**
   - `boardModelId()`;
   - `onboardLeds()` gồm `{name, pin, color, on, brightness, kind:"ws2812"}`: tắt = `#000000`; giữ khung khi `stopped`, xóa khi `compiling`.
7. **Test:** `web-ui/tests/test_m2_boards.py`. Kiểm:
   - chọn 4 board;
   - `boardModelId`;
   - chạy native `01_blink_rgb` thì LED RGB đổi màu (`onboardLeds` có `#40…`);
   - đổi `ws2812` sang chân khác thì LED onboard tắt;
   - nhóm board;
   - không lỗi JS.

## Quy tắc
- Chỉ sửa `web-ui/`.
- **Không chạy test UI.** Có thể `node --check`.
- Không phá test cũ: U1a/U1b, F2/F4/F7, P1–P3, H2, M1.

## Báo cáo
`web-ui/REVIEW_M2_REPORT.md` (tiếng Việt).
