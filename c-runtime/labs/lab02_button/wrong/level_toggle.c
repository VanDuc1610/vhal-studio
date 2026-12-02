/* Bài sai mẫu: đảo LED theo MỨC (đang nhấn là đảo, mỗi 200 ms) thay vì theo
 * cạnh -> giữ nút lâu thì LED nháy. Phải trượt test "Giữ nút lâu chỉ đảo một lần". */
#include <stdio.h>
#include "vhal.h"

int main(void)
{
    uint8_t led = 0;
    vhal_init();
    for (;;) {
        if (vhal_button_read(0)) {
            led = !led;
            vhal_gpio_write(0, led);
            printf("LED0 %s\n", led ? "ON" : "OFF");
            vhal_delay_ms(200);
        }
        vhal_delay_ms(10);
    }
}
