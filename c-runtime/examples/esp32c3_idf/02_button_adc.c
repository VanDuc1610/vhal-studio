/*
 * 02_button_adc — ESP32-C3-DevKitM-1 · ESP-IDF (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - Nút BOOT (GPIO9, kích thấp, pull-up trong): mỗi lần nhấn đảo LED GPIO3, in "LED0 ON"/"LED0 OFF".
 *  - Biến trở GPIO0 (ADC1 kênh 0, adc_oneshot): in "ADC=xxxx" mỗi 300 ms.
 */
#include <stdio.h>
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define LED_GPIO GPIO_NUM_3
#define BTN_GPIO GPIO_NUM_9

void app_main(void)
{
    gpio_config_t io = {.pin_bit_mask = 1ULL << BTN_GPIO, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&io);
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);
    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t ucfg = {.unit_id = ADC_UNIT_1};
    adc_oneshot_new_unit(&ucfg, &adc);
    adc_oneshot_chan_cfg_t ccfg = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12};
    adc_oneshot_config_channel(adc, ADC_CHANNEL_0, &ccfg);
    printf("02_button_adc: ESP32-C3-DevKitM-1\n");
    int led = 0, last = 1;
    int64_t t = 0;
    while (1) {
        int now = gpio_get_level(BTN_GPIO);
        if (last && !now) {
            led = !led;
            gpio_set_level(LED_GPIO, led);
            printf(led ? "LED0 ON\n" : "LED0 OFF\n");
        }
        last = now;
        if (esp_timer_get_time() - t >= 300000) {
            int raw = 0;
            t = esp_timer_get_time();
            adc_oneshot_read(adc, ADC_CHANNEL_0, &raw);
            printf("ADC=%d\n", raw);
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}
