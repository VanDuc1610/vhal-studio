/*
 * 02_tasks_queue_adc.c — ESP32 · ESP-IDF: ngắt GPIO + queue + 2 task + ADC + LEDC
 *
 *  - Ngắt cạnh xuống trên nút BOOT (GPIO0) -> gửi sự kiện vào queue
 *  - button_task: nhận sự kiện, đảo LED GPIO4
 *  - adc_task   : đọc biến trở GPIO34 (ADC1_CH6, adc_oneshot) -> độ sáng LED GPIO2 (LEDC 13 bit)
 */
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"

#define BTN_GPIO   GPIO_NUM_0
#define LED1_GPIO  GPIO_NUM_4
#define PWM_GPIO   GPIO_NUM_2
#define POT_CH     ADC_CHANNEL_6      /* GPIO34 */

static QueueHandle_t s_evt_queue;

static void IRAM_ATTR button_isr(void *arg)
{
    uint32_t gpio = (uint32_t)(uintptr_t)arg;
    xQueueSendFromISR(s_evt_queue, &gpio, NULL);
}

static void button_task(void *arg)
{
    uint32_t gpio;
    int led = 0, count = 0;
    (void)arg;
    for (;;) {
        if (xQueueReceive(s_evt_queue, &gpio, portMAX_DELAY)) {
            count++;
            led = !led;
            gpio_set_level(LED1_GPIO, led);
            ESP_LOGI("button_task", "nut BOOT (lan %d) -> LED1 -> %d", count, led);
        }
    }
}

static void adc_task(void *arg)
{
    adc_oneshot_unit_handle_t adc = arg;
    int raw = 0, shown = -1000;
    for (;;) {
        ESP_ERROR_CHECK(adc_oneshot_read(adc, POT_CH, &raw));
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, (uint32_t)raw * 8191u / 4095u);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
        if (raw - shown > 100 || shown - raw > 100) {
            shown = raw;
            ESP_LOGI("adc_task", "ADC = %d -> duty %d%%", raw, raw * 100 / 4095);
        }
        vTaskDelay(pdMS_TO_TICKS(50));
    }
}

void app_main(void)
{
    /* LED1 + nút BOOT có ngắt */
    gpio_config_t led = { .pin_bit_mask = 1ULL << LED1_GPIO, .mode = GPIO_MODE_OUTPUT };
    gpio_config_t btn = {
        .pin_bit_mask = 1ULL << BTN_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    ESP_ERROR_CHECK(gpio_config(&led));
    ESP_ERROR_CHECK(gpio_config(&btn));

    /* LEDC 5 kHz, 13 bit trên GPIO2 */
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_13_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = 5000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t channel = {
        .gpio_num = PWM_GPIO,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ESP_ERROR_CHECK(ledc_channel_config(&channel));

    /* ADC oneshot (IDF 5.x) */
    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_chan_cfg_t chan_cfg = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12 };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, POT_CH, &chan_cfg));

    s_evt_queue = xQueueCreate(10, sizeof(uint32_t));
    xTaskCreate(button_task, "button_task", 2048, NULL, 10, NULL);
    xTaskCreate(adc_task, "adc_task", 2048, adc, 5, NULL);

    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_isr_handler_add(BTN_GPIO, button_isr, (void *)(uintptr_t)BTN_GPIO));
    ESP_LOGI("main", "San sang: nhan BOOT, keo bien tro GPIO34");
}
