/* Bài sai mẫu: bắt cạnh nhấn nhưng KHÔNG chống dội (poll mỗi 1 ms) ->
 * một lần nhấn có dội bị đếm nhiều lần. Phải trượt test "Chống dội phím". */
#include <stdio.h>
#include "vhal.h"

int main(void)
{
    uint8_t led = 0, last = 0;
    vhal_init();
    for (;;) {
        uint8_t now = vhal_button_read(0);
        if (now && !last) {
            led = !led;
            vhal_gpio_write(0, led);
            printf("LED0 %s\n", led ? "ON" : "OFF");
        }
        last = now;
        vhal_delay_ms(1);
    }
}
