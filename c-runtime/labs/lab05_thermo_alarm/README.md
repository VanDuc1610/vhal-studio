# Lab 05 — Nhiệt kế báo động

## Yêu cầu
1. **LED0 nháy 1 Hz** (sáng 500 ms, tắt 500 ms) bằng **ngắt timer**, để vòng lặp chính rảnh tay làm việc khác.
2. Cứ **≤ 200 ms** đọc nhiệt độ từ cảm biến **LM75** qua I2C (địa chỉ `0x48`, thanh ghi `0x00`).
3. Hiện nhiệt độ trên **LED 7 đoạn** với 1 chữ số thập phân, căn phải:
   - `25.5` (25,5 °C), `9.5`, `-5.5` (nhiệt độ âm có dấu `-`).
   - Dấu chấm thập phân là **bit 7 của chữ số thứ 3** (chữ số 2 nếu đếm từ 0).
4. **Buzzer kêu 2 kHz khi nhiệt độ > 30,0 °C**, im khi ≤ 30,0 °C.

## LM75: đọc nhiệt độ
- Đọc 2 byte `MSB`, `LSB`. Ghép thành số **có dấu** 16 bit: `int16_t raw = (MSB << 8) | LSB;`
- 11 bit trên là nhiệt độ theo bước 0,125 °C: `°C = (raw / 32) * 0.125`.
- Nhiệt độ âm dùng **bù 2**. Nếu ghép thành số không dấu (`uint16_t`), −5,5 °C sẽ hiện thành khoảng 250 °C.

## LED 7 đoạn (TM1637)
- Mỗi chữ số là 1 byte: bit0..bit6 = đoạn a..g, bit7 = dấu chấm (riêng chữ số thứ 2 là dấu hai chấm `:`).
- Mã các số 0–9: `0x3F 0x06 0x5B 0x4F 0x66 0x6D 0x7D 0x07 0x7F 0x6F`; dấu `-` là `0x40`.
- Giao thức 2 dây (CLK, DIO), kiểu I2C nhưng gửi **LSB trước**:
  1. Lệnh dữ liệu `0x40`.
  2. Lệnh địa chỉ `0xC0`, theo sau là 4 byte chữ số.
  3. Lệnh bật hiển thị `0x88 | độ sáng`.

  Mỗi lệnh nằm giữa START (DIO xuống khi CLK cao) và STOP (DIO lên khi CLK cao). Sau mỗi byte có 1 nhịp ACK.

## Chân trên từng board
| Board | LED0 | I2C (LM75 @0x48) | TM1637 | Buzzer |
| --- | --- | --- | --- | --- |
| generic | `vhal_gpio_write(0, …)` | `vhal_i2c_write_read(0x48, …)` | `vhal_seg7_write(seg, 1)` | `vhal_tone(hz)` |
| NUCLEO-F446RE / F411RE | PA5 (LD2) | I2C1: PB8 SCL / PB9 SDA, `HAL_I2C_Mem_Read(&hi2c1, 0x48 << 1, …)` | CLK PA4 / DIO PB0 (open-drain) | PB4 = TIM3_CH1 (AF2), PWM |
| ESP32 · Arduino | `LED_BUILTIN` | `Wire` (SDA 21 / SCL 22) | CLK 16 / DIO 17 | GPIO32, `tone()` |
| ESP32 · ESP-IDF | GPIO2 | `i2c_master` (SDA 21 / SCL 22) | CLK 16 / DIO 17 | GPIO32 qua LEDC |

## Cách chấm
- Đo chu kỳ nháy của LED0.
- Đặt nhiệt độ 25,5 / 18 / 9,5 / −5,5 / 31 / 29 / 30 °C rồi kiểm tra LED 7 đoạn và buzzer.
- Trên board ảo, bạn tự thử bằng thanh trượt **Nhiệt độ**.

## Gợi ý
- Ngắt timer: `HAL_TIM_Base_Start_IT` + `HAL_TIM_PeriodElapsedCallback` (STM32); `timerBegin` / `timerAlarm` (Arduino); `esp_timer` hoặc `gptimer` (ESP-IDF); `vhal_timer_start` (generic).
- Chỉ cập nhật LED 7 đoạn khi nhiệt độ **đổi**, vì gửi TM1637 khá tốn thời gian.
