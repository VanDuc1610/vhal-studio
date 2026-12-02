/* Code mẫu — Lab 04 (ESP32 · ESP-IDF)
 * LED0..LED7 = GPIO 2, 4, 5, 18, 19, 23, 25, 26. UART0 (uart_read_bytes). */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/uart.h"

static const gpio_num_t LED_GPIO[8] = {
    GPIO_NUM_2, GPIO_NUM_4, GPIO_NUM_5, GPIO_NUM_18, GPIO_NUM_19, GPIO_NUM_23, GPIO_NUM_25, GPIO_NUM_26
};

/* TODO: Trạng thái 8 LED và hàm xử lý một dòng lệnh. */

void app_main(void)
{
    uint64_t mask = 0;
    for (int i = 0; i < 8; i++) mask |= 1ULL << LED_GPIO[i];
    gpio_config_t out = { .pin_bit_mask = mask, .mode = GPIO_MODE_OUTPUT };
    ESP_ERROR_CHECK(gpio_config(&out));
    for (int i = 0; i < 8; i++) gpio_set_level(LED_GPIO[i], 0);
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));

    /* TODO: Đọc UART0 từng byte (chờ tối đa 10 ms), gom dòng, xử lý khi gặp '\n'. */
}
