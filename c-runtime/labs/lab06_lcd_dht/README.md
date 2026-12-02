# Lab 06 — Trạm thời tiết LCD

Đọc cảm biến **DHT22** và hiện nhiệt độ, độ ẩm lên **LCD 1602** (mạch I2C PCF8574, địa chỉ `0x27`). Cảnh báo khi quá nóng hoặc quá lạnh.

## Phần cứng (đấu dây mặc định của board)

| Linh kiện | generic | NUCLEO-F446RE / F411RE | ESP32 (Arduino + IDF) |
| :--- | :--- | :--- | :--- |
| LCD 1602 @0x27 | `vhal_i2c_write(0x27, …)` | I2C1: PB8 SCL / PB9 SDA | SDA GPIO21 / SCL GPIO22 |
| DHT22 | `vhal_dht_temp_mc()`, `vhal_dht_hum_mpct()` | PC10 (bit-bang) | GPIO15 |
| LED0 | `vhal_gpio_write(0, …)` | PA5 (LD2) | GPIO2 |

Byte gửi tới PCF8574: P0 = RS, P2 = EN, P3 = đèn nền, P4..P7 = D4..D7 (như thư viện LiquidCrystal_I2C). Code mẫu đã có sẵn hàm điều khiển LCD.

## Yêu cầu
1. Đọc DHT22 ít nhất **2 lần mỗi giây**.
2. **Dòng 0** của LCD: `T:<nhiệt độ>C H:<độ ẩm>%`.
   - Nhiệt độ có đúng **1 chữ số thập phân**, kể cả số âm: `T:25.0C`, `T:-5.2C`.
   - Độ ẩm **làm tròn tới số nguyên**: 45,6 % → `46%`.
   - Ví dụ: `T:30.5C H:65%`.
3. **Dòng 1**:
   - `NONG!` khi nhiệt độ **> 30,0 °C**;
   - `LANH!` khi nhiệt độ **< 10,0 °C**;
   - `OK` trong các trường hợp còn lại (đúng 30,0 °C vẫn là `OK`).
4. **LED0 sáng** khi `NONG!`, tắt trong mọi trường hợp khác.
5. Không xóa cả màn hình (`0x01`) mỗi vòng lặp: ghi đè từng dòng (đủ 16 ký tự) để chữ không nhấp nháy.

## Gợi ý
- DHT22 trả 5 byte: độ ẩm × 10 (16 bit), nhiệt độ × 10 (16 bit; **bit cao nhất = dấu âm**, không phải bù 2), checksum.
- Bit 0 là mức cao ~26 µs, bit 1 là mức cao ~70 µs: đo độ rộng mức cao rồi so với ~40 µs.
- STM32: dùng TIM2 đếm 1 µs (PSC = 15 ở HSI 16 MHz) để đo, như ví dụ `05_lcd_dht_sr04.c`. (F411 không có TIM6/TIM7.)

## Chấm điểm (10 điểm)
| Test | Điểm |
| :--- | :--- |
| Hiện số đo lúc khởi động | 2 |
| Cập nhật khi DHT thay đổi | 3 |
| Nhiệt độ âm + cảnh báo lạnh | 2 |
| Cảnh báo nóng + LED0 | 2 |
| Đúng 30,0 °C thì chưa báo | 1 |
