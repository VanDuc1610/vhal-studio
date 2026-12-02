/* Bài sai mẫu: nháy bằng vòng lặp bận chờ millis (hợp lệ) nhưng sai chu kỳ
 * (300/300 ms) -> phải trượt test chu kỳ và test sáng/tắt 500 ms. */
#include "vhal.h"

static void wait_ms(uint32_t ms)
{
    uint32_t t = vhal_millis();
    while (vhal_millis() - t < ms) { }
}

int main(void)
{
    vhal_init();
    for (;;) {
        vhal_gpio_write(0, 1);
        wait_ms(300);
        vhal_gpio_write(0, 0);
        wait_ms(300);
    }
}
