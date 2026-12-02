/* Lời giải tham chiếu — Lab 02 (board generic) */
#include <stdio.h>
#include "vhal.h"

int main(void)
{
    vhal_init();

    /* BEGIN SOLUTION: Mỗi lần nhấn BTN0 (đã chống dội ~20 ms) đảo LED0 và in "LED0 ON"/"LED0 OFF". */
    uint8_t led = 0, stable = 0, last_raw = 0;
    uint32_t changed_at = 0;
    vhal_gpio_write(0, 0);
    for (;;) {
        uint8_t raw = vhal_button_read(0);
        uint32_t now = vhal_millis();
        if (raw != last_raw) {              /* mức vừa đổi: bắt đầu đếm lại */
            last_raw = raw;
            changed_at = now;
        }
        if (raw != stable && now - changed_at >= 20) {
            stable = raw;                   /* ổn định đủ 20 ms mới tin */
            if (stable) {
                led = !led;
                vhal_gpio_write(0, led);
                printf("LED0 %s\n", led ? "ON" : "OFF");
            }
        }
        vhal_delay_ms(5);
    }
    /* END SOLUTION */
}
