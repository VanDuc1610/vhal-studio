# Brief P4.0 — Codex (`bridge/`)

P4.0 làm **nền SPI** và thêm 2 part chứng minh nền:
- `max7219`: ma trận LED 8×8 (module FC-16), nối chuỗi 1–4 module;
- `mcp3008`: ADC 10 bit, 8 kênh.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 42 (v2)**. Đọc kỹ 42.2, 42.3, 42.5 và 42.7.

Phần lớn góp ý trong `bridge/REVIEW_P4_0_CONTRACT.md` của bạn đã được nhận:
- `spi_log` → `bus_log` với `bus = "spi-<node>-<port>"`, node lấy từ runner sở hữu stdout;
- bus SPI **không** gắn `link_status`;
- MAX7219 đi theo đường ảnh WS2812: giới hạn 30 khung/giây ở đường ra browser, snapshot sau `status`;
- runtime không giới hạn tin `max7219`;
- MCP3008: cache thưa từng kênh, danh tính cache gồm `(board, bus, sck, miso, mosi, mcp3008.cs)`;
- bước chấm `expect.max7219 {mod, rows}`; `bar` để sau.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–P3 và test cũ.

## Runtime (Claude) đã có
Runtime nằm trên `main` trước khi bạn chạy.
- `PARTS_VERSION = 9`. Part `max7219` và `mcp3008` có `shape: "spi"`; slot là `spi.max7219` / `spi.mcp3008`.
- **Wiring đã resolve:** `"spi": {"bus", "sck", "miso", "mosi", "max7219": {cs, count} | null, "mcp3008": {cs, vref_mv} | null}`, hoặc `"spi": null` khi không lắp.
- **`vhal.json`:** mọi họ board ghi chân `sck` / `mosi` / `miso`; `bus` tùy chọn.
- **`/api/boards`:** có `spis` (cùng kiểu `i2cs`), và `caps` có token `spi`. Bạn chỉ chuyển nguyên, không tự thêm `{}`.
- **`issues[]`:** có trường tùy chọn `code`: `spi_pin_role`, `spi_bus_mismatch`, `spi_cs_shared`.
- **Firmware → stdout:**
  - `{"type":"max7219","mods":[{"rows":"<16 hex>","intensity":0..15}],"ts":ms}` mỗi lần ảnh đổi;
  - `{"type":"spi_log","bus":"SPI1","items":[{t,dev,cs,tx,rx,mode,hz,len?,lsb?,selected?}],"dropped":n,"ts":ms}`. Runtime gom ≤ 10 tin/s, ≤ 200 mục/s.
- **Stdin:** firmware đọc `{"type":"mcp3008","ch0".."ch7": mV 0..5500}`, giá trị đầu mọi kênh 0.
- **Ví dụ** `c-runtime/examples/{nucleo_f446re,esp32_arduino,esp32_idf,uno_r3,pico_sdk}/17_p4_spi_matrix_adc`:
  - in `CH0=512 (1.65V)` khi `ch0=1650` (Uno: Vref 5 V, in `CH0=338 (1.65V)`);
  - `ch0=1650` → ảnh module 0 `f0f0f0f0f0f0f0f0`.
- **`features`:** `"max7219"`, `"mcp3008"`, `"spi_log"` có ở native, QEMU (ESP32/S3/C3) và Renode (STM32 trừ H743). Engine nào thiếu thì không có feature (xem 42.10).
- **Emulator:** runner phát cùng tin `max7219` / `spi_log` như native; tin `mcp3008` đi vào runner như native. Gợi ý thêm (không bắt buộc): `/api/run` với engine emulator nên build ngoài event loop. Hiện build ESP32 > 20 s làm ping WS hết hạn khi máy tải (test e13 lúc hồi quy M6).

## Việc
1. **Tin vào `mcp3008`** (42.5):
   - allowlist + `validate_input`: có ít nhất một kênh; số nguyên thật 0..5500 (không bool/float/chuỗi/âm); một kênh sai bỏ cả tin; trường lạ bỏ qua;
   - chuyển theo `node`;
   - không lắp MCP3008 → bỏ tin, không cache.
2. **Cache MCP3008:**
   - cache thưa từng kênh, gồm cả 0 đặt rõ;
   - phát lại sau `ready` lần đầu, trước `sync`, dưới khóa input;
   - `input_state.mcp3008 = {ch0..}` chỉ chứa kênh đã đặt (`{}` = chưa đặt);
   - đổi danh tính hoặc bỏ part → xóa cả 8 kênh + pending, broadcast `input_state`;
   - đổi `count` MAX7219 hoặc `vref_mv` **không** xóa.
3. **`spi_log` → `bus_log`** (ánh xạ đúng 42.5):
   - `bus` → `"spi-<node>-<port>"`, thêm `from`, `dev` → `to` (giữ `null`), `tx` → `hex`;
   - giữ `rx`, `cs`, `mode`, `hz`, `len`, `lsb`, `selected`, `dropped`; `t` là ms mô phỏng;
   - kiểm schema: mục sai bị bỏ, giữ thứ tự mục hợp lệ, cảnh báo có giới hạn;
   - trần 200 mục/giây theo `(node, port, thế hệ Run)`; mục bridge bỏ cộng vào `dropped` đúng một lần;
   - tin chỉ có `dropped > 0` vẫn chuyển;
   - Run mới / xóa node: hủy buffer cũ, không phát log cũ.
4. **MAX7219:**
   - kiểm khung: `mods` dài đúng `count` của wiring, `rows` 16 hex chữ thường, `intensity` 0..15, `ts` nguyên ≥ 0; khung sai bỏ nguyên;
   - giới hạn 30 khung/giây theo monotonic thực, timer khung cuối, gắn thế hệ Run;
   - snapshot khung hợp lệ mới nhất (có `node`) sau `status`;
   - vòng đời như WS2812: Run mới → ảnh đen đúng `count`; Stop giữ ảnh cuối, hủy khung chờ; đổi board/bus/CS/count hoặc bỏ part → xóa ảnh, hủy timer.
5. **Bộ chấm** (42.5):
   - `initial.mcp3008` và bước `mcp3008` dùng chung validator với WS; mỗi test là process riêng, kênh bắt đầu 0;
   - `expect.max7219 {mod, rows}`: `mod` nguyên `< count`; so 8 byte của ảnh **mới nhất** từ đường runtime (trước giới hạn 30 khung/giây); chưa có ảnh thì chưa đạt (kể cả khi mong ảnh đen);
   - engine thiếu feature → "không hỗ trợ".
6. **`/api/boards`:** chuyển nguyên `spis`.
7. **Test** `bridge/tests/test_phase_p4_0.py`: phủ đủ danh sách ở 42.7.
   - Ca native `skipif` khi chưa có `c-runtime/examples/nucleo_f446re/17_p4_spi_matrix_adc`.
   - Ca native: gửi `ch0=1650` thì Serial có `CH0=512` và nhận `max7219` với `rows` `f0f0f0f0f0f0f0f0`.
8. **Test cũ:** không khóa cứng `parts().version` hay số part; dùng `>=`. Dự án v8 (không có part SPI) mở/lưu giống hệt từng byte.

**Môi trường:** sandbox của bạn không chạy được Python của venv. Claude sẽ chạy test và gửi lỗi lại.

## Báo cáo
`bridge/REVIEW_P4_0_REPORT.md` (tiếng Việt):
- tệp đã sửa;
- test đã viết;
- điểm lệch khỏi spec và lý do;
- lỗi thấy ở runtime/UI.
