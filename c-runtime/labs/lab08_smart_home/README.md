# Lab 08 — Nhà thông minh

Làm bộ điều khiển nhà thông minh nhỏ:
- cảm biến chuyển động **PIR** và **quang trở** bật đèn qua **relay** khi có người lúc trời tối;
- cảm biến gas **MQ-2** kích **còi** khi nồng độ cao;
- **LCD 2004** hiện giờ từ **DS1307** và trạng thái.

Board: NUCLEO-F446RE, NUCLEO-F411RE (cùng một code). Bản ESP32 Arduino của bài này có ở ví dụ `08_smart_home`.

## Đấu dây (lab tự gắn sẵn)
| Linh kiện | Chân |
| :--- | :--- |
| PIR HC-SR501 (OUT, mức cao khi có người) | PA10 |
| Quang trở (AO) | PA0 = ADC1_IN0 |
| MQ-2 (AO) | PA1 = ADC1_IN1 |
| Relay đèn (IN, **kích mức thấp**: 0 = đóng) | PB5 |
| Còi | PB4 = TIM3_CH1, 2 kHz |
| LCD 2004 @0x27, DS1307 @0x68 | I2C1: PB8 SCL / PB9 SDA |
| Log | USART2 (Serial Monitor) |

Đổi ADC ra đơn vị (đúng như thanh trượt trên board ảo):
- độ sáng `lux = (4000 − adc) × 1000 / 3700`, kẹp 0..1000;
- gas `ppm = 200 + (adc − 400) × 9800 / 3400`, kẹp 200..10000.

## Yêu cầu
Mỗi vòng lặp (khoảng 200 ms):
1. Có người **và** tối (dưới 100 lux) thì bật đèn; đèn sáng thêm **5 giây** kể từ lần cuối thấy người. Đổi trạng thái thì in UART `DEN BAT` / `DEN TAT`.
2. Gas trên 1000 ppm thì còi kêu 2 kHz, hết thì tắt.
3. LCD 2004:
   - hàng 0: giờ DS1307 `HH:MM:SS  DD/MM` (VD `18:30:00  22/11`);
   - hàng 1: `Anh sang: <lux> lux`;
   - hàng 2: `Den: BAT` / `Den: TAT`;
   - hàng 3: `Gas: <ppm> ppm`, hoặc `CANH BAO GAS` khi đang báo.

Gợi ý: hàng 0..3 của LCD 2004 bắt đầu ở địa chỉ DDRAM 0x00, 0x40, 0x14, 0x54.

## Chấm điểm (10 đ)
| Test | Điểm |
| :--- | :---: |
| LCD 2004 hiện giờ DS1307 và độ sáng | 2 |
| Có người lúc tối thì bật đèn 5 giây | 3 |
| Trời sáng thì không bật đèn | 2 |
| Cảnh báo gas | 2 |
| Ghi log UART | 1 |
