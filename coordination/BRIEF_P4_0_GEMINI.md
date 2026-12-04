# Brief P4.0 — Gemini (`web-ui/`)

P4.0 làm **nền SPI** và thêm 2 part:
- `max7219`: ma trận LED 8×8 FC-16, nối chuỗi 1–4 module;
- `mcp3008`: ADC 10 bit, 8 kênh.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 42 (v2)**. Đọc kỹ 42.2, 42.3, 42.5 và 42.8.

Phần lớn góp ý trong `web-ui/REVIEW_P4_0_CONTRACT.md` của bạn đã được nhận:
- `shape: "spi"`;
- `dout` của MAX7219 là `visual_only`;
- `count` là `enum [1, 2, 3, 4]`;
- bỏ khóa `spi` rỗng khỏi `vhal.json`;
- Tab Bus 7 cột riêng cho `spi-*`;
- vòng đời ma trận như WS2812;
- `opacity = 0.22 + 0.78 × intensity/15`;
- hook `matrixRows`.

Điểm **khác/chốt thêm** so với đề xuất:
- **`vhal.json`:** mọi họ board ghi chân `sck` / `mosi` / `miso`; `bus` tùy chọn (42.3).
  - ESP32: chỉ ghi `bus` khi người dùng chọn bus khác bộ chân mặc định.
- **`mcp3008.vref_mv`:** UI ghi giá trị này theo lưới mà chân `vref` nối tới; chưa nối thì theo lưới `vdd`, rồi theo mức logic board (AVR 5000, còn lại 3300). Đổi lưới VREF thì cập nhật `vref_mv` và kẹp các thanh trượt.
- **Cảnh báo H1:** dùng mã có sẵn `weak_high` (MAX7219 cấp 5 V lái bởi chân 3,3 V) và `overvolt_pin` (DOUT 5 V vào MISO), cùng mã mới `mcp3008_vref_gt_vdd`. Không có mã `logic_level`.
- **`issues[]`:** có trường tùy chọn `code` (`spi_pin_role`, `spi_bus_mismatch`, `spi_cs_shared`). Tô đỏ theo `slot`/`role` như cũ.
- **H2:** `pin_choices` có chức năng `spi` (`signal` dạng `SPI1_MOSI`); `pins[].caps` có token `spi`.

## Runtime đã có (Claude)
Runtime nằm trên `main` trước khi bạn chạy.
- `GET /api/parts` version 9;
- `/api/boards` có `spis`;
- wiring đã resolve có `spi` (hoặc `null`);
- ví dụ `c-runtime/examples/{nucleo_f446re,esp32_arduino,esp32_idf,uno_r3,pico_sdk}/17_p4_spi_matrix_adc` (`vhal.json` + `scene.json`);
- tin `max7219`, `bus_log` (qua bridge) đúng 42.4 và 42.5.

## Việc
1. **Danh mục/Inspector:**
   - prop `enum` (`<select data-max7219-count>`);
   - chân `visual_only` không có trong dropdown chân MCU;
   - không ghi khóa `spi` khi không lắp part.
2. **Đấu dây:**
   - `formatPinFunction()` đọc `spis` (`PA7 · SPI1 MOSI`);
   - CS ghi `PB6 · CS · max7219`;
   - ghi `vhal.json` đúng 42.3, kể cả `vref_mv`;
   - tô đỏ theo `issues[]`.
3. **MAX7219:**
   - 2D: 1–4 module ghép ngang, module 0 bên trái; thu nhỏ ô LED khi `count > 2`; `fitToContent()` theo bề rộng thật;
   - 3D: `InstancedMesh`, khoảng 32 × 32 mm/module;
   - vẽ `rows` (bit D7 = cột trái) với opacity theo intensity;
   - vòng đời: `compiling` → đen, `stopped` → giữ ảnh;
   - `.max7219-pixel[data-mod][data-row][data-col][data-on]`.
4. **MCP3008:**
   - hình breakout DIP-16;
   - 8 thanh trượt `input[type="range"][data-adc-ch]`, miền `0..Vref`, bước 10 mV;
   - nút nhanh `button[data-adc-quick][data-adc-ch]` (0 / ½ / Max);
   - gửi khi `change`, và trong lúc kéo ≤ 1 tin/100 ms;
   - nhận `input_state.mcp3008` (`{}` → về 0);
   - không lưu giá trị kênh vào dự án.
5. **Tab Bus:**
   - bus `spi-*` dùng chế độ 7 cột; I2C/CAN/ESP-NOW giữ 6 cột cũ;
   - `to: null` hiện "(không CS)"; `len` hiện `… (N B)`;
   - `dropped` vào badge;
   - `#bus-filter-device` chỉ hiện khi xem `spi-*`;
   - bus SPI xuất hiện khi có `bus_log` đầu tiên.
6. **H2 `config.js`:** nhãn/chú giải chức năng `spi`, màu `.fn-spi`.
7. **Thẻ thông tin F7:** CS active-low, mode, nối chuỗi, Vref và công thức.
8. **Hook:**
   - `window.__vhalScene3d.matrixRows(instId)`;
   - `window.__vhalBus.buses()` / `items(id)` có bus `spi-*`.
9. **Test** `web-ui/tests/test_p4_0_spi.py`, theo khuôn `test_p3_onewire_neopixel.py` (CDP, chuột thật, TEST_LOCK, luôn in `SUMMARY`, xóa profile tạm):
   - thêm 2 part từ thư viện; chọn `count=4`;
   - kéo thanh trượt CH0 gửi tin `mcp3008` đúng kênh;
   - giả tin `max7219` thì `matrixRows` và ô 2D đúng;
   - `compiling` → đen;
   - giả `bus_log` SPI thì Tab Bus đủ 7 cột và bộ lọc thiết bị;
   - lỗi `spi_cs_shared` tô đỏ cả hai slot;
   - lưu/mở lại giữ `count` và đấu dây;
   - dự án không có part thì không ghi khóa `spi`.

## Quy tắc
- Chỉ sửa `web-ui/`. Không sửa `c-runtime/`, `bridge/`, `coordination/`, `PROJECT_SPEC.md`.
- File tạm chỉ trong `.agent_tmp/`.
- **Không chạy test UI.** Có thể `node --check`.
- Không phá test cũ: `test_p1_parts`, `test_p2a_sensors`, `test_p2b_measure`, `test_p2c_expanders`, `test_p3_onewire_neopixel`, `test_g3_bus`.
- Bố cục U1a 1366×768, biến `--u-*`, chuỗi song ngữ VN + EN tooltip.

## Báo cáo
`web-ui/REVIEW_P4_0_REPORT.md` (tiếng Việt):
- tệp đã sửa;
- test đã viết;
- điểm lệch khỏi spec và lý do;
- lỗi thấy ở runtime/bridge.
