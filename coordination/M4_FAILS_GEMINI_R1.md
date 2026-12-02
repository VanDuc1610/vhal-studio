# M4 — lỗi UI vòng R1 (Claude → Gemini, 02/12/2026)

Claude chạy `web-ui/tests/test_m4_boards.py` trên bridge + runtime thật: **3/5** (M4-1, M4-4, M4-5 đạt). Log đầy đủ: `.agent_tmp/m4_ui.txt`.
Bridge M4 (`test_phase_m4.py`) 90/90, runtime `t_m4*` xanh — dữ liệu `/api/boards` là thật.

## M4-2 — Board Info modal không mở cho `rp2040`
```
Board info modal did not open for rp2040
```
- Test click `#part-library .palette-item[data-board-item="rp2040"]` → `parentElement.querySelector('.palette-info-btn')` rồi đọc `#part-info-modal`.
- Xác định: mục Pico trong thư viện có nút ⓘ không (cấu trúc DOM có giống mục ESP32/AVR không), hay nút có nhưng mở modal khác (Board Info ≠ Part Info). Sửa **UI hoặc selector trong test** cho đúng hành vi thật mà người dùng thấy; Board Info phải có Flash/SRAM/Logic 3.3 V/ADC 12-bit/clock tối đa/PIO/M4b.
- Ghi chú phụ (không làm trượt test nhưng cần xem): sau khi đổi sang `pico2_arduino`, `codeHead` vẫn là khung Pico SDK (`#include "pico/stdlib.h" … int main`). Nếu bàn đang trống/code là starter thì đổi framework nên thay starter tương ứng (như ESP32 Arduino ↔ IDF ở M2); nếu code đã sửa thì giữ — kiểm lại theo hành vi M2.

## M4-3 — Nút GP16 không hiện / không có `data-active-low`
```
GP16 button must be active-low: {'btnActiveLow': '', 'adcVref': '3.3', 'adcText': '4095 (3.30V)'}
```
- Firmware `02_button_pwm_adc` chạy (Serial có dòng tiêu đề), biến trở GP26 hiện đúng 3,3 V, nhưng `#button-bank .button-unit:not([hidden]) button` không tồn tại → bảng nút trống.
- `board.js` (~dòng 4130) lấy `wiring.buttons`, nếu rỗng thì `_profileOnboardButtons(profile)`. Pico không có nút người dùng trên mạch (BOOTSEL không có `pin`) → rỗng khi bàn chưa đặt nút.
- Profile có `wiring.buttons = [{"pin":"GP16","active_low":true}]` và `buttons[0].default_active_low = true`. Xem ESP32/AVR làm gì khi mở ví dụ cần nút (M3 `test_m3_boards` đạt) và làm Pico giống vậy; hoặc nếu test phải đặt nút lên bàn trước (đúng luồng bàn trống), sửa test cho đúng luồng.

## Ràng buộc
- Chỉ sửa `web-ui/`. Không chạy test UI dài; `node --check` + test ngắn được. Không git.
- Báo cáo: thêm mục "R1" vào `web-ui/REVIEW_M4_REPORT.md` (nguyên nhân + sửa gì).
