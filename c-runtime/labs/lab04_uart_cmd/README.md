# Lab 04 — Điều khiển LED bằng lệnh UART

## Yêu cầu
Viết bộ thông dịch lệnh nhận **từng dòng** qua UART. Dòng kết thúc bằng `\n`; phải chấp nhận cả `\r\n`.

| Lệnh | Tác dụng | Trả lời |
| --- | --- | --- |
| `on N` | Bật LED N (N = 0..7) | `OK` |
| `off N` | Tắt LED N | `OK` |
| `toggle N` | Đảo LED N | `OK` |
| `status` | — | `LEDS=b0b1b2b3b4b5b6b7` (VD `LEDS=01000010` nghĩa là LED1 và LED6 sáng) |
| Lệnh khác, N ngoài 0..7, thiếu N | Không đổi LED nào | `ERR` |

Lưu ý:
- Một lệnh có thể đến thành **nhiều mảnh** (VD `tog` rồi 30 ms sau mới tới `gle 4\n`).
- Nhiều lệnh có thể đến **cùng lúc**.
- Phải gom ký tự thành dòng rồi mới xử lý.

## Chân trên từng board
| Board | LED0..LED7 | UART |
| --- | --- | --- |
| generic | `vhal_gpio_write(0..7, ...)` | `vhal_uart_read`, `printf` / `puts` |
| NUCLEO-F446RE / F411RE | PA5, PA6, PA7, PB6, PC7, PA9, PA8, PB10 | USART2: `HAL_UART_Receive`, `printf` |
| ESP32 · Arduino | GPIO 2, 4, 5, 18, 19, 23, 25, 26 | `Serial` |
| ESP32 · ESP-IDF | GPIO 2, 4, 5, 18, 19, 23, 25, 26 | `uart_read_bytes(UART_NUM_0, ...)`, `printf` |

## Cách chấm
- Gửi lần lượt các lệnh đúng và sai, kể cả lệnh kết thúc `\r\n` và lệnh bị chia mảnh.
- Kiểm tra LED và câu trả lời trên UART.

## Gợi ý
- Bỏ qua ký tự `\r`. Khi gặp `\n` thì kết thúc chuỗi và xử lý.
- `sscanf(line, "%15s %d %c", cmd, &n, &extra) == 2` giúp bắt đúng dạng `lệnh số`, không có gì thừa phía sau.
