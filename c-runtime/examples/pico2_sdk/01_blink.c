/*
 * 01_blink — Raspberry Pi Pico 2 (RP2350) · Pico SDK (giai đoạn M4, PROJECT_SPEC 39.3)
 *
 *  - LED trên board GP25 nháy 500 ms.
 *  - In "tick N" ra UART0 (stdio, GP0 TX / GP1 RX) — hiện trên Serial Monitor.
 */
#include "pico/stdlib.h"

int main(void)
{
    stdio_init_all();
    const uint LED_PIN = PICO_DEFAULT_LED_PIN;   /* GP25 */
    gpio_init(LED_PIN);
    gpio_set_dir(LED_PIN, GPIO_OUT);
    printf("01_blink: LED GP25 nhay 500 ms\n");

    uint32_t n = 0;
    while (true) {
        gpio_put(LED_PIN, 1);
        sleep_ms(500);
        gpio_put(LED_PIN, 0);
        sleep_ms(500);
        printf("tick %lu\n", (unsigned long)n++);
    }
}
