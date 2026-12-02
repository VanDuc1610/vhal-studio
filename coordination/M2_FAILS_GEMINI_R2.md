# M2 — lỗi UI vòng 2 (Claude chạy 01/12/2026 17:40)

**Đã xanh:**
- `test_m2_boards` 4/5;
- `test_f7_studio` 25/25;
- nghiệm thu `coordination/m2_accept_final.py` 5/5 (chọn board, LED RGB S3 và C3 đổi màu, nút BOOT C3).

## M2-4: xóa dải ngoài thì LED onboard phải quay về bus mặc định
Sau khi xóa dải WS2812 ngoài (GPIO12), `onboardLeds()` trả `{pin: 'GPIO48', color: '#000000', on: false}`.

Lúc này firmware không chạy nên LED tắt là đúng; không thể đòi `on:true`. Điều cần chốt (37.2) là **bus `ws2812` quay về chân onboard**.

**Cần làm:**
- Trên S3/C3, khi xóa instance `ws2812` ngoài thì `vhal.json` `wiring.ws2812` trở lại `{"pin": "GPIO48", "count": 1}` (C3: `GPIO8`), không bị mất khóa. Nhờ vậy firmware gọi `rgbLedWrite(RGB_BUILTIN, …)` vẫn chạy.
- LED onboard gắn lại vào bus: `onboardLeds()` của LED RGB có `pin` onboard; khung tiếp theo sẽ hiện màu.
- Sửa test M2-4 kiểm đúng điều này: `wiring.ws2812.pin` là chân onboard sau khi xóa; nếu muốn kiểm màu thì Run `01_blink_rgb` rồi mới đòi `on:true`. Không đòi LED sáng khi đang dừng.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Ghi mục "Vòng 2" vào `web-ui/REVIEW_M2_REPORT.md`.
