# Lab 03 — Biến trở chỉnh độ sáng LED

## Yêu cầu
1. Đọc biến trở **ADC0** (0..4095) và đặt độ sáng **LED0** bằng PWM, **tỉ lệ thuận**:
   `duty ≈ ADC0 × 255 / 4095`. Nghĩa là ADC0 = 0 thì LED tắt, ADC0 = 4095 thì sáng tối đa.
2. Khi vặn biến trở, LED phải cập nhật trong **50 ms**.
3. Giá trị biến trở đặt **trước khi chạy** phải được dùng ngay từ đầu.
4. Nhận lệnh UART theo dòng. Lệnh `adc` (kết thúc bằng `\n` hoặc `\r\n`) thì in `ADC0=<giá trị>`, VD `ADC0=1234`.

## Chân trên từng board
| Board | ADC0 | LED0 (PWM) | UART |
| --- | --- | --- | --- |
| generic | `vhal_adc_read(0)` | `vhal_pwm_write(0, duty 0..255)` | `vhal_uart_read`, `printf` |
| NUCLEO-F446RE / F411RE | `PA0` = `ADC_CHANNEL_0` (ADC1) | `PA5` = TIM2_CH1, `__HAL_TIM_SET_COMPARE` | USART2: `HAL_UART_Receive` |
| ESP32 · Arduino | GPIO34, `analogRead` | `ledcAttach(LED_BUILTIN, 5000, 8)` + `ledcWrite` | `Serial` |
| ESP32 · ESP-IDF | GPIO34 = `ADC_CHANNEL_6` (`adc_oneshot`) | GPIO2 qua LEDC | `uart_read_bytes(UART_NUM_0, ...)` |

## Cách chấm
- Đặt ADC0 = 4095, 0, 2048, 1024, 3072 và kiểm tra duty PWM của LED0, sai số cho phép vài đơn vị.
- Đổi nhanh ADC0 và đo thời gian phản hồi.
- Gửi `adc\n` và `adc\r\n` rồi kiểm tra câu trả lời.

## Gợi ý
- Với STM32: `CCR = ADC × (ARR + 1) / 4096`. Code mẫu đã cấu hình sẵn TIM2 (ARR = 999) và ADC1.
- Đọc UART **không chờ** (timeout 0) để không làm chậm vòng lặp PWM.
