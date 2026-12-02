# M3 — UI vòng 1 (Claude chạy 02/12/2026 ~02:30, runtime + bridge M3 thật)

Runtime M3 đã xong (`boards.json` 3 id với layout thật, ví dụ 4/id, lab01–03, `avr_check` thật). `web-ui/tests/test_m3_boards.py`: **3/5** (M3-1, M3-3, M3-5 xanh).

## M3-2: bàn trống Uno, Bảng mạch ảo không hiện LED nào
`{'visLeds': [], 'readoutMax': ''}` — mong đợi đúng 1 LED `L (D13)` và ADC hiện `5.00V` + `1023`.
- `boards.json` Uno: `wiring.leds = ["D13","D12","D11","D10"]`, `layout.parts` có `{"name":"L","kind":"led","role":"gpio","pin":"D13"}`; `pins[]` D13 có `"onboard": "LED L"`.
- Kiểm `_profileOnboardLeds()` / lọc LED onboard với `role:"gpio"` + tên chân `D13` (không phải `GPIOx`/`PAx`).
- ADC: `#adc-grid` không có card hiện ra sau `addInstance('pot', {pins:{pin:'A0'}})` → kiểm nhánh chân `A0` (AVR) trong wiring/ADC slot.

## M3-4: lần Run thứ hai (sketch quá RAM) không ra `avrCheck()`
Sau khi `04_int16` chạy và nhảy dòng đúng, test dừng, đặt code mới vào `#code-editor` rồi bấm Run. Kết quả: `avrCheck() = null`, banner rỗng, Serial vẫn là output của `04_int16` (không thấy `42`).
- Runtime với đúng đoạn code đó trả `status:"error"`, `avr_ram_full`, `ram {used:3188, max:2048}` (Claude đã gọi thẳng `project.avr_check`).
- Nghi vấn: (a) đổi `#code-editor` bằng `value` + `input` không cập nhật nội dung dự án/node được Run (Run dùng code cũ); hoặc (b) `avrCheck()` bị xóa khi `compiling` rồi kết quả mới (khác `build_id`) bị bỏ vì so sai `build_id` / node. Kiểm cả hai; nếu (a) là do test, sửa test dùng đúng API đặt code (như các test khác).

## Thêm theo hợp đồng (runtime đã có, UI chưa dùng)
1. **Lab theo board:** `/api/labs` sắp có `wiring_by_board` (Codex). Khi mở lab trên board có khóa trong `wiring_by_board`, đấu dây = `{...lab.wiring, ...lab.wiring_by_board[board]}` (gộp nông). Lab 03 Uno/Nano: LED0 = D10.
2. **Nhãn SDA/SCL trên header:** `layout.headers[].labels` = `{"<chỉ số chân trong header>": "SCL"|"SDA"}` (Uno/Mega `J_D8_13`: `{"0":"SCL","1":"SDA"}`). Hiện nhãn phụ, chân vẫn là `A5`/`A4` (Mega `D21`/`D20`).
3. **Ghi chú board khi import:** `analysis.board_notes` = `[{code:"board_guess"|"board_conflict"|"board_ambiguous", message}]` → hiện như cảnh báo (vàng) khi mở dự án.
4. `clock_tree` AVR: `{fixed:true, sysclk:16000000, hclk:null, pclk1:null, pclk2:null, ...}` (null thay vì vắng khóa).

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI dài.
- Ghi mục "Vòng 1" vào `web-ui/REVIEW_M3_REPORT.md`.
