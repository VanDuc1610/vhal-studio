# Lab 07 — Máy cho thú cưng ăn

Làm máy cho ăn tự động: cân bát thức ăn bằng **HX711**, xem giờ bằng **DS3231**, hiện lên **LCD 1602**, và mở cửa xả bằng **servo** đúng đầu mỗi phút nếu bát còn ít.

Board: NUCLEO-L476RG, NUCLEO-F446RE, NUCLEO-F411RE (cùng một code; khởi tạo I2C khác nhau giữa dòng L4 và F4).

## Đấu dây (lab tự gắn sẵn)
| Linh kiện | Chân |
| :--- | :--- |
| HX711: SCK / DT | PC0 / PC1 (420 số đếm / gam, 0 số đếm = 0 g) |
| DS3231 @0x68, LCD 1602 @0x27 | I2C1: PB8 SCL / PB9 SDA |
| Servo cửa xả | PA11 = TIM1_CH4, 50 Hz: 1000 µs = đóng, 2000 µs = mở |
| LED0 (đang cho ăn) | PA5 (LD2) |
| Nút trừ bì | B1 = PC13 (nhấn = mức thấp) |
| Log | USART2 (Serial Monitor) |

## Yêu cầu
Mỗi vòng lặp (khoảng 200 ms):
1. Đọc cân: số đếm 24 bit bù 2 từ HX711 → gam = (số đếm − bì) / 420, **làm tròn** tới gam gần nhất.
2. Đọc giờ DS3231 (thanh ghi 0x00 giây, 0x01 phút, 0x02 giờ, dạng BCD).
3. LCD dòng 0: `HH:MM:SS F:xxxx` (gam, rộng 4, căn phải) — VD `07:59:50 F:  50`. Dòng 1: `MO` khi đang cho ăn, `DONG` khi không.
4. **Đầu mỗi phút** (giây vừa chuyển sang 00): nếu bát **dưới 100 g** thì mở cửa xả (servo 2000 µs), bật LED0, gửi UART `FEED HH:MM:SS` (kèm `\r\n`).
5. Đang mở mà bát **đủ 100 g** trở lên thì đóng (servo 1000 µs), tắt LED0.
6. Nhấn B1: lấy số đếm hiện tại làm bì (bát đang có gì thì coi là 0 g).

## Chấm điểm (10 đ)
| Test | Điểm |
| :--- | :---: |
| Hiện giờ DS3231 và khối lượng (có làm tròn) | 2 |
| Cho ăn đầu phút khi thiếu, đủ thì đóng | 3 |
| Đủ thức ăn thì không mở | 2 |
| Ghi log UART khi cho ăn | 2 |
| Nút B1 trừ bì | 1 |

## Gợi ý
- HX711: chờ DT xuống thấp (có mẫu mới, 10 mẫu/s), rồi 24 xung SCK, đọc DT sau mỗi xung (MSB trước); thêm 1 xung nữa (xung 25) để chọn kênh A ×128 cho lần sau. Đừng giữ SCK cao quá 60 µs (chip sẽ ngủ).
- DS3231: `HAL_I2C_Mem_Read(&hi2c1, 0x68 << 1, 0x00, I2C_MEMADD_SIZE_8BIT, buf, 3, 100)`.
- "Đầu mỗi phút" = giây hiện tại là 0 và lần đọc trước khác 0, để chỉ mở một lần.
