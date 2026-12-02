/* Bài sai mẫu: bật LED rồi treo trong vòng lặp không gọi API nào ->
 * bộ chấm phải báo "Firmware treo" (watchdog thời gian thực), không bị kẹt. */
#include "vhal.h"

int main(void)
{
    volatile unsigned long spin = 0;
    vhal_init();
    vhal_gpio_write(0, 1);
    for (;;) {
        spin++;
    }
}
