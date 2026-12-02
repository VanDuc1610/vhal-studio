/*
 * 01_blink_button.c — ESP32 · ESP-IDF
 *
 *  - Nút BOOT (GPIO0, pull-up -> nhấn đọc ra 0): đảo LED GPIO2
 *  - GPIO4: nhịp tim 500 ms
 *  - Log qua ESP_LOGI (UART0)
 */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_log.h"

#define LED_GPIO       GPIO_NUM_2
#define HEARTBEAT_GPIO GPIO_NUM_4
#define BTN_GPIO       GPIO_NUM_0

static const char *TAG = "blink";

void app_main(void)
{
    gpio_config_t out = {
        .pin_bit_mask = (1ULL << LED_GPIO) | (1ULL << HEARTBEAT_GPIO),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config_t btn = {
        .pin_bit_mask = 1ULL << BTN_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&out));
    ESP_ERROR_CHECK(gpio_config(&btn));

    int led = 0, beat = 0, last = 1;
    TickType_t last_beat = xTaskGetTickCount();
    gpio_set_level(LED_GPIO, 0);
    ESP_LOGI(TAG, "Nhan nut BOOT de dao LED (GPIO%d)", LED_GPIO);

    while (1) {
        int now = gpio_get_level(BTN_GPIO);
        if (last == 1 && now == 0) {               /* cạnh xuống = vừa nhấn */
            led = !led;
            gpio_set_level(LED_GPIO, led);
            ESP_LOGI(TAG, "Nut BOOT -> LED -> %d", led);
        }
        last = now;
        if (xTaskGetTickCount() - last_beat >= pdMS_TO_TICKS(500)) {
            last_beat += pdMS_TO_TICKS(500);
            beat = !beat;
            gpio_set_level(HEARTBEAT_GPIO, beat);
        }
        vTaskDelay(pdMS_TO_TICKS(20));             /* poll 20 ms = chống dội đơn giản */
    }
}
