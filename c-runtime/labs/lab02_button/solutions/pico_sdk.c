/* Lời giải tham chiếu — Lab 02 (Raspberry Pi Pico / Pico 2 · Pico SDK)
 * BTN0 = GP16 (kéo lên trong chip, nhấn nối GND = 0), LED0 = GP25. UART0 (stdio) in trạng thái. */
#include <stdbool.h>
#include "pico/stdlib.h"

#define LED_PIN PICO_DEFAULT_LED_PIN
#define BTN_PIN 16

int main(void)
{
    stdio_init_all();
    gpio_init(LED_PIN);
    gpio_set_dir(LED_PIN, GPIO_OUT);
    gpio_put(LED_PIN, 0);
    gpio_init(BTN_PIN);
    gpio_set_dir(BTN_PIN, GPIO_IN);
    gpio_pull_up(BTN_PIN);

    /* BEGIN SOLUTION: Mỗi lần nhấn (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
    bool led = false, stable_down = false, last_down = false;
    uint32_t changed_at = 0;
    while (true) {
        bool down = !gpio_get(BTN_PIN);
        uint32_t now = to_ms_since_boot(get_absolute_time());
        if (down != last_down) {
            last_down = down;
            changed_at = now;
        }
        if (down != stable_down && now - changed_at >= 20) {
            stable_down = down;
            if (stable_down) {
                led = !led;
                gpio_put(LED_PIN, led);
                printf(led ? "LED0 ON\n" : "LED0 OFF\n");
            }
        }
        sleep_ms(5);
    }
    /* END SOLUTION */
}
