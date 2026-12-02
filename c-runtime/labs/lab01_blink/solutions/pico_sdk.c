/* Lời giải tham chiếu — Lab 01 (Raspberry Pi Pico / Pico 2 · Pico SDK). LED0 = GP25 (LED trên board). */
#include "pico/stdlib.h"

#define LED_PIN PICO_DEFAULT_LED_PIN

int main(void)
{
    stdio_init_all();
    gpio_init(LED_PIN);
    gpio_set_dir(LED_PIN, GPIO_OUT);
    while (true) {
        /* BEGIN SOLUTION: Nháy LED: sáng 500 ms, tắt 500 ms. */
        gpio_put(LED_PIN, 1);
        sleep_ms(500);
        gpio_put(LED_PIN, 0);
        sleep_ms(500);
        /* END SOLUTION */
    }
}
