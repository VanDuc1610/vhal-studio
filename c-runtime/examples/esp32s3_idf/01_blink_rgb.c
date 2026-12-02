/*
 * 01_blink_rgb — ESP32-S3-DevKitC-1 · ESP-IDF (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - LED RGB WS2812 trên board (GPIO48) đổi đỏ -> xanh lá -> xanh dương mỗi 500 ms qua vhal_ws2812_show()
 *    (API VHAL: khung G, R, B; trên chip thật dùng component led_strip).
 *  - LED thường GPIO2 nháy cùng nhịp. In "RGB=r,g,b".
 */
#include <stdio.h>
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define LED_GPIO GPIO_NUM_2

void vhal_ws2812_show(const uint8_t *grb, int n);

void app_main(void)
{
    static const uint8_t colors[3][3] = {{64, 0, 0}, {0, 64, 0}, {0, 0, 64}};
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);
    printf("01_blink_rgb: ESP32-S3-DevKitC-1\n");
    for (int i = 0;; i = (i + 1) % 3) {
        const uint8_t *c = colors[i];
        uint8_t grb[3] = {c[1], c[0], c[2]};
        vhal_ws2812_show(grb, 1);
        gpio_set_level(LED_GPIO, i % 2 == 0);
        printf("RGB=%d,%d,%d\n", c[0], c[1], c[2]);
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}
