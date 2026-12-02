/* Code mẫu — Lab 01 (ESP32-S3 · ESP-IDF). LED0 = GPIO2. */
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"

#define LED_GPIO GPIO_NUM_2

void app_main(void)
{
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);

    /* TODO: Nháy GPIO2: sáng 500 ms, tắt 500 ms, lặp mãi. */
}
