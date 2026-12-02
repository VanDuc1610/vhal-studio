# Lab 01 — Nháy LED

## Yêu cầu
Viết chương trình cho **LED0** nhấp nháy mãi với chu kỳ **1 giây**:

1. LED0 **sáng ngay** khi chương trình bắt đầu.
2. Sáng **500 ms**, rồi tắt **500 ms**, rồi lặp lại.
3. Không bật các LED khác.

## Chân trên từng board
| Board | LED0 |
| --- | --- |
| generic | `vhal_gpio_write(0, ...)` |
| NUCLEO-F446RE / F411RE | `PA5` (LD2) — `HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, ...)` |
| ESP32 · Arduino | `LED_BUILTIN` (GPIO2) — `digitalWrite` |
| ESP32 · ESP-IDF | `GPIO_NUM_2` — `gpio_set_level` |

## Cách chấm
- Đo chu kỳ của LED0 qua 4 lần nháy liên tiếp: phải là **1000 ms ± 30 ms**.
- Kiểm tra LED0 tắt khoảng 500 ms rồi sáng khoảng 500 ms.
- Thời gian trong bộ chấm là **thời gian ảo**: kết quả giống hệt nhau trên mọi máy, nên không cần lo máy chạy nhanh hay chậm.

## Gợi ý
- Dùng `vhal_delay_ms`, `HAL_Delay`, `delay` hoặc `vTaskDelay(pdMS_TO_TICKS(...))`.
- `HAL_Delay(500)` thực tế chờ 501 ms, giống trên board thật. Sai số này vẫn nằm trong dung sai.
