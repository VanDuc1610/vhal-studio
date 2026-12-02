# Brief P3 — Codex (`bridge/`)

P3 thêm 2 part:
- `ds18b20`: tối đa 4 cảm biến nhiệt trên một dây 1-Wire;
- `ws2812`: dải LED RGB, tối đa 64 LED.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 35**. Gần như mọi điểm trong `bridge/REVIEW_P3_CONTRACT.md` của bạn đã được nhận. Đọc kỹ 35.2, 35.3 và 35.5.

Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi F1–P2c và test cũ.

## Runtime (Claude) làm song song
- `PARTS_VERSION = 8`, part `ds18b20` (khóa `onewire`, props `sensors`, `pullup`) và `ws2812` (khóa `ws2812`, prop `count`);
- wiring đã resolve có `onewire: {pin, sensors, pullup}`, `ws2812: {pin, count}`, `onewire_roms`;
- `features` có `"ds18b20"` trên cả 3 engine; `"ws2812"` chỉ ở native và QEMU;
- firmware đọc stdin `{"type":"ds18b20","id":i,"temp":mC}` và phát `{"type":"ws2812","pixels":"...","ts":ms}` chỉ khi khung đổi (như OLED, không giới hạn tốc độ).

## Việc
1. **Tin vào `ds18b20`** (35.3):
   - validate kiểu và miền, `id < sensors`;
   - cache theo id; `input_state.ds18b20` là mảng đúng `sensors` phần tử, mặc định 25000, `[]` khi không lắp;
   - reset toàn bus khi đổi `(board, pin, sensors)` hoặc bỏ part, bỏ pending cũ, broadcast;
   - replay mọi cảm biến trước `sync`.
2. **Tin ra `ws2812`** (35.3):
   - kiểm định dạng và `count`, bỏ khung sai, cảnh báo có giới hạn tần suất;
   - giới hạn 30 khung/giây theo monotonic thực ở đường ra browser, có timer phát khung cuối, gắn thế hệ Run;
   - khung đen khi Run mới; Stop giữ khung cuối;
   - snapshot: gửi một tin `ws2812` có `node` ngay sau `status` cho client mới.
3. **Bộ chấm** (35.5): `initial.ds18b20`, bước `ds18b20`, điều kiện `expect.ws2812/rgb/tol`.
   - Đọc mọi khung, không qua giới hạn 30 khung/giây.
   - Chưa có khung thì không coi là đen.
   - Engine thiếu `ws2812` → báo "không hỗ trợ".
4. **Test** `bridge/tests/test_phase_p3.py`, phủ các ca:
   - validate (bool/float/chuỗi, id biên, chưa lắp);
   - cache/reset/replay;
   - format `pixels` sai;
   - giới hạn 30 khung/giây + timer khung cuối;
   - snapshot sau `status`;
   - grade đúng/sai GRB, `tol` biên, chưa có khung;
   - 64 LED liên tục không làm trễ input quá 100 ms.
   - Ca native (`skipif` khi chưa có `c-runtime/examples/nucleo_f446re/18_p3_onewire_neopixel`): gửi `ds18b20` id 1 = 30000 thì Serial in `T1=30.00`; có tin `ws2812` đủ 8 LED.
5. Test cũ không khóa cứng `parts().version`. Dùng `>=`.

**Môi trường:** sandbox của bạn không chạy được Python của venv. Claude sẽ chạy test và gửi lỗi lại.

## Báo cáo
`bridge/REVIEW_P3_REPORT.md`.
