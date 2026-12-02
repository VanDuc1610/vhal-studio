/* Lời giải tham chiếu — Lab 01 (board generic) */
#include "vhal.h"

int main(void)
{
    vhal_init();

    /* BEGIN SOLUTION: Nháy LED0: sáng 500 ms, tắt 500 ms, lặp mãi. */
    for (;;) {
        vhal_gpio_write(0, 1);
        vhal_delay_ms(500);
        vhal_gpio_write(0, 0);
        vhal_delay_ms(500);
    }
    /* END SOLUTION */
}
