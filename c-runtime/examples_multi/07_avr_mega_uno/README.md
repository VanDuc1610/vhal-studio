# 07_avr_mega_uno — Mega 2560 nói chuyện với Uno qua UART (M3)

- **mega**: `Serial1` (D18 TX, D19 RX) gửi `PING n` mỗi giây; nhấn nút D2 gửi `LED`. In câu trả lời của Uno ra Serial Monitor.
- **uno**: `Serial` (D0 RX, D1 TX — cũng là cổng USB) trả `PONG n`; lệnh `LED` đảo LED L (D13). Đèn RX/TX trên Uno nháy khi có byte.

Dây: Mega D18 → Uno D0, Uno D1 → Mega D19, GND chung. Cả hai 9600 8N1.

Thử lỗi như thật: đổi baud của một bên → bảng hệ thống báo lệch baud; bỏ dây GND → cảnh báo thiếu GND chung.
