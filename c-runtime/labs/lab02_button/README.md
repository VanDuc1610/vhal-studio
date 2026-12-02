# Lab 02 — Nút nhấn đảo LED

## Yêu cầu
1. Khi khởi động, **LED0 tắt**.
2. Mỗi lần **nhấn** BTN0, LED0 **đảo trạng thái** (tắt → sáng → tắt …), phản hồi trong **100 ms**.
3. **Giữ** nút lâu chỉ tính là **một** lần nhấn. **Nhả** nút không làm đổi LED.
4. **Chống dội phím:** nút cơ học khi nhấn/nhả sẽ "rung" vài mili giây (bật–tắt liên tục). Một lần nhấn có rung vẫn chỉ được đảo LED **một** lần.
5. Mỗi lần đảo, in qua UART đúng một dòng `LED0 ON` hoặc `LED0 OFF`.

## Chân trên từng board
| Board | BTN0 | LED0 | UART |
| --- | --- | --- | --- |
| generic | `vhal_button_read(0)` (1 = đang nhấn) | `vhal_gpio_write(0, ...)` | `printf` |
| NUCLEO-F446RE / F411RE | `PC13` (B1) — **nhấn đọc ra `GPIO_PIN_RESET`** | `PA5` (LD2) | USART2 (`printf`) |
| ESP32 · Arduino | GPIO0 (BOOT), `INPUT_PULLUP` — **nhấn đọc ra `LOW`** | `LED_BUILTIN` | `Serial` |
| ESP32 · ESP-IDF | GPIO0 (BOOT), pull-up — **nhấn đọc ra 0** | GPIO2 | `printf` |

## Cách chấm
- Nhấn từng lần, giữ lâu 1,5 s, và nhấn có rung (đổi mức mỗi 2 ms).
- Kiểm tra LED0 sau mỗi lần và nội dung UART.

## Gợi ý
- Chỉ tin trạng thái nút khi nó **giữ nguyên ≥ 20 ms**. Sau đó bắt **cạnh** "vừa nhấn" (trước chưa nhấn, giờ đã nhấn ổn định).
- Đọc nút định kỳ (mỗi 5–10 ms) trong vòng lặp có delay.
