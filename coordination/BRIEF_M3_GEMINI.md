# Brief M3 — Gemini (`web-ui/`)

M3 thêm 3 board AVR: Arduino Uno R3 (`uno_r3`), Nano (`nano_v3`), Mega 2560 (`mega2560_r3`), `family:"avr"`. Chỉ Mô phỏng nhanh.
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 38**; đọc kỹ 38.1, 38.2 và 38.7.
- Góp ý của bạn (`web-ui/REVIEW_M3_CONTRACT.md`) được nhận gần như toàn bộ:
  - schema `layout` mở rộng tùy chọn (`headers[].style`, `parts[].side`, `usb.variant usbb/mini`, `jack.variant dc`, `mcu dip/tqfp`, `reset`, `icsp`, LED `role`);
  - khe 160 mil bằng 2 header `J_D8_13` + `J_D0_7`; lỗ SDA/SCL mang tên chân thật (A4/A5, D20/D21);
  - `i2c_buses {"I2C": [SCL, SDA]}`; `/ws` ADC giữ 0–4095, UI đọc `logic_v` và `specs.adc_bits`;
  - `clock_tree.fixed:true` → H2 chỉ đọc;
  - ngưỡng thanh bộ nhớ: vàng `> 0.75`, đỏ `> 1`;
  - WS `avr_check` dạng lồng, ghép theo `build_id`; TX/RX nháy theo sự kiện mới `uart_activity`.

Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi cũ và test cũ.

## Runtime (Claude) — đang làm
`boards.json` 3 id (dữ liệu layout thật), ví dụ, lab. Bridge (Codex): `avr_check`, `uart_activity`. Trong lúc chờ, dùng dữ liệu giả đúng định dạng 38.2/38.4 rồi bỏ khi dữ liệu thật có (chỉ một nguồn dữ liệu, như F2).

## Việc
1. Bỏ nhánh `esp32 ? … : stm32` ở các file liệt kê trong góp ý của bạn; đọc metadata.
2. Bộ chọn board nhóm "Arduino AVR", thư viện linh kiện 1 mục/board, Ctrl+K.
3. 3D Uno/Nano/Mega theo `layout`; LED `L`/`TX`/`RX`/`ON` theo `role`.
4. Bảng mạch ảo, thông tin board, thanh Flash/RAM, `#avr-check-banner`, `#avr-check-diagnostics` (click nhảy dòng), chấm báo khi ngăn phải đóng, tooltip "Hạn chế Mô phỏng nhanh".
5. Hook: `boardModelId`, `onboardLeds` (4 phần tử có `role`), `window.__vhalStudio.avrCheck(nodeId?)`.
6. `web-ui/tests/test_m3_boards.py` (CDP, 1366×768), dùng selector/hook trong góp ý của bạn.

**Quy tắc:** chỉ sửa code, không chạy test UI dài (Claude chạy rồi gửi lỗi lại).

## Báo cáo
`web-ui/REVIEW_M3_REPORT.md`.
