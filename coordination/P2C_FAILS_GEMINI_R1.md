# P2c — lỗi UI vòng 1 (Claude chạy 30/11/2026)

**Kết quả:**
- `test_p2c_expanders` 5/6;
- `test_p1_parts` 8/8, `test_p2a_sensors` 7/7, `test_p2b_measure` 7/7;
- `coordination/p2c_accept_final.py` 9/9: chuột thật, ví dụ 17 trên F446 và ESP32, Inspector, nối dây 2D hai chiều, xóa module + Undo, zip.

Phần lớn đã tốt, chỉ còn một lỗi.

## P2C-3: LED 0 trên `MCP0:GPB0` không sáng trong bảng mạch ảo (`#led-bank`)

Test gửi lần lượt:
```
{type:'gpio', pin:0, endpoint:'MCP0:GPB0', val:1}
{type:'pwm',  pin:1, endpoint:'PCA0:5',    duty:128}
```

Kết quả:
- `partVisualState(led0)` = `{active: true, brightness: 1}` (3D đúng);
- nhưng `#led-bank .led-slot[data-pin="0"]` **không có** `is-active` (`domLed0Active: false`);
- LED 1 qua `pwm` thì đúng.

Board là `nucleo_f446re`.

**Nghi vấn:** `board.js` `_renderLedSlot` dùng `ledProfileActiveLow[pin]`, lấy từ `profile.leds[i].active_low` theo thứ tự LED mặc định của board. Cực tính đó chỉ đúng khi slot đang nối đúng chân LED mặc định của board. Với chân mở rộng (`MCP0:*`, `PCA0:*`), hoặc bất kỳ chân nào khác chân mặc định, không được áp `active_low` của profile. Hãy kiểm lại cả `setPwm`.

Nếu nguyên nhân khác thì sửa theo đúng nguyên nhân. Mục tiêu: `gpio val:1` vào LED nối `MCP0:GPB0` thì ô LED 0 có `is-active`, hiện ON.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Không phá các test khác.
- Ghi thêm mục "Vòng 1" vào `web-ui/REVIEW_P2C_REPORT.md`.
