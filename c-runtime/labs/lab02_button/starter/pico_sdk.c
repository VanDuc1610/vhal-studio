/* Code mẫu — Lab 02 (Raspberry Pi Pico / Pico 2 · Pico SDK)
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

    /* TODO: Mỗi lần nhấn (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
    while (true) {
        sleep_ms(5);
    }
}
