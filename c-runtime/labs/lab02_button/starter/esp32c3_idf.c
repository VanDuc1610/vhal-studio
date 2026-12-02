/* Code mẫu — Lab 02 (ESP32-C3 · ESP-IDF)
 * BTN0 = nút BOOT = GPIO9 (pull-up: nhấn đọc ra 0), LED0 = GPIO3. */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"

#define LED_GPIO GPIO_NUM_3
#define BTN_GPIO GPIO_NUM_9

void app_main(void)
{
    gpio_config_t out = {
        .pin_bit_mask = 1ULL << LED_GPIO,
        .mode = GPIO_MODE_OUTPUT,
    };
    gpio_config_t in = {
        .pin_bit_mask = 1ULL << BTN_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    gpio_config(&out);
    gpio_config(&in);
    gpio_set_level(LED_GPIO, 0);

    /* TODO: Mỗi lần nhấn BOOT (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
}
