# M2 — lỗi UI vòng 1 (Claude chạy 01/12/2026 17:00)

**Đã xanh:**
- `test_m2_boards` 3/5;
- `test_m1_boards` 7/7, `test_f2_scene3d` 17/17, `test_h2_config` 8/8, `test_g1_multiboard` 18/18, `test_p3_onewire_neopixel` 6/6.

Runtime M2:
- QEMU S3/C3 có đồng hồ ảo, `check_emu` 12/12;
- lab01–03 cho 4 id đều 19/19;
- bridge `test_phase_m2` + `test_phase_m1` 65/65.

Log: `.agent_tmp/m2ui_*.txt`.

## M2-3
Hết giờ chờ `document.getElementById('status-badge')?.dataset.state === 'running'`. Nhưng `onboardLeds()` đã cho thấy LED RGB GPIO48 đang `#004000`, `on:true`, tức firmware đang chạy.

Có thể test chờ sai phần tử trạng thái: từ U1 trạng thái nằm ở `#fw-status-text[data-state]`. Xem các test khác chờ "running" thế nào và sửa cho đúng. Nếu là lỗi UI thì sửa UI.

## M2-4
Lỗi JS `Uncaught` ở dòng 5 của một script do test chèn (`scriptId 52`). Tìm đoạn `p.js(...)` gây lỗi và sửa. Mục tiêu giữ nguyên: đổi `ws2812` sang GPIO12 thì LED onboard tắt; xóa đi thì LED onboard trở lại.

## F7 T2a (`test_f7_studio.py`)
Test cũ đòi thư viện chỉ có **một** mục ESP32 (`espCount=3`). Hợp đồng M2 (37.5) đã chốt "Thư viện linh kiện: S3 và C3 mỗi chip một mục". Cập nhật kỳ vọng: 3 mục ESP32 (ESP32, ESP32-S3, ESP32-C3), mỗi mục gộp Arduino/IDF. Giữ các kiểm khác của T2a.

## Chập chờn đã biết (không cần sửa)
U1a-1b (menu), U1b-6a (tour).

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Ghi mục "Vòng 1" vào `web-ui/REVIEW_M2_REPORT.md`.
