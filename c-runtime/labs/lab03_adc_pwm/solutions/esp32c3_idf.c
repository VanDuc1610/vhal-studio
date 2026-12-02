/* Lời giải tham chiếu — Lab 03 (ESP32-C3 · ESP-IDF)
 * ADC0 = GPIO0 (ADC1_CH0, adc_oneshot), LED0 = GPIO3 (LEDC 8 bit), UART0. */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/ledc.h"
#include "driver/uart.h"
#include "esp_adc/adc_oneshot.h"

#define LED_GPIO 3
#define POT_CH   ADC_CHANNEL_0        /* GPIO0 */

void app_main(void)
{
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_8_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = 5000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t channel = {
        .gpio_num = LED_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ESP_ERROR_CHECK(ledc_channel_config(&channel));

    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_chan_cfg_t chan_cfg = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12 };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, POT_CH, &chan_cfg));

    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));

    /* BEGIN SOLUTION: Mỗi ~10 ms: duty LEDC = ADC0 >> 4; lệnh UART "adc" -> in "ADC0=<giá trị>". */
    char line[32];
    size_t len = 0;
    while (1) {
        int raw = 0;
        ESP_ERROR_CHECK(adc_oneshot_read(adc, POT_CH, &raw));
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, (uint32_t)raw >> 4);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);

        uint8_t c;
        while (uart_read_bytes(UART_NUM_0, &c, 1, 0) == 1) {
            if (c == '\r') continue;
            if (c == '\n') {
                line[len] = '\0';
                if (strcmp(line, "adc") == 0) printf("ADC0=%d\n", raw);
                len = 0;
            } else if (len < sizeof line - 1) {
                line[len++] = (char)c;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    /* END SOLUTION */
}
