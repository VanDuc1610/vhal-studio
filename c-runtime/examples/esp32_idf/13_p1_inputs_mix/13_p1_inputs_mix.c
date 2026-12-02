/*
 * 13_p1_inputs_mix — ESP32 DevKit · ESP-IDF (giai đoạn P1, PROJECT_SPEC 31.5)
 *
 *  - Joystick KY-023: VRx GPIO34 (ADC1_CH6), VRy GPIO35 (ADC1_CH7), SW GPIO25 (pull-up, nhấn = 0)
 *      -> 2 servo pan GPIO18 / tilt GPIO19 (LEDC 50 Hz, 14 bit); nhấn SW thì cả hai về giữa (90°)
 *  - Công tắc hành trình GPIO27 (pull-up, chạm = 0) -> dừng động cơ DC (L298N IN1 GPIO16, IN2 GPIO17)
 *  - Cảm biến Hall A3144 GPIO26 (ngắt cạnh xuống) -> đếm vòng, in vòng/phút mỗi giây
 *  - Cảm biến rung SW-420 GPIO14 (rung = 1) hoặc cảm biến nghiêng SW-520D GPIO13 (pull-up, nghiêng = 1)
 *      -> còi GPIO23 (LEDC 2 kHz)
 */
#include <stdio.h>
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define JOY_X_CH    ADC_CHANNEL_6    /* GPIO34 */
#define JOY_Y_CH    ADC_CHANNEL_7    /* GPIO35 */
#define JOY_SW      GPIO_NUM_25
#define SERVO_PAN   GPIO_NUM_18
#define SERVO_TILT  GPIO_NUM_19
#define LIMIT_GPIO  GPIO_NUM_27
#define HALL_GPIO   GPIO_NUM_26
#define VIB_GPIO    GPIO_NUM_14
#define TILT_GPIO   GPIO_NUM_13
#define MOTOR_IN1   GPIO_NUM_16
#define MOTOR_IN2   GPIO_NUM_17
#define BUZZER_GPIO GPIO_NUM_23

static volatile uint32_t s_hall;

static void IRAM_ATTR hall_isr(void *arg) { (void)arg; s_hall++; }

static void servo_deg(ledc_channel_t ch, int deg)
{
    uint32_t us = 500u + (uint32_t)deg * 2000u / 180u;
    ledc_set_duty(LEDC_LOW_SPEED_MODE, ch, us * 16384u / 20000u);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, ch);
}

static void ledc_setup(void)
{
    ledc_timer_config_t servo_t = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_14_BIT,
        .timer_num = LEDC_TIMER_0, .freq_hz = 50, .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_timer_config_t buz_t = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
        .timer_num = LEDC_TIMER_1, .freq_hz = 2000, .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t c0 = { .gpio_num = SERVO_PAN, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_0,
                                 .timer_sel = LEDC_TIMER_0, .duty = 0, .hpoint = 0 };
    ledc_channel_config_t c1 = { .gpio_num = SERVO_TILT, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_1,
                                 .timer_sel = LEDC_TIMER_0, .duty = 0, .hpoint = 0 };
    ledc_channel_config_t c2 = { .gpio_num = BUZZER_GPIO, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_2,
                                 .timer_sel = LEDC_TIMER_1, .duty = 0, .hpoint = 0 };
    ESP_ERROR_CHECK(ledc_timer_config(&servo_t));
    ESP_ERROR_CHECK(ledc_timer_config(&buz_t));
    ESP_ERROR_CHECK(ledc_channel_config(&c0));
    ESP_ERROR_CHECK(ledc_channel_config(&c1));
    ESP_ERROR_CHECK(ledc_channel_config(&c2));
}

void app_main(void)
{
    gpio_config_t in_pu = {
        .pin_bit_mask = (1ULL << JOY_SW) | (1ULL << LIMIT_GPIO) | (1ULL << TILT_GPIO),
        .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE,
    };
    gpio_config_t in_vib = { .pin_bit_mask = 1ULL << VIB_GPIO, .mode = GPIO_MODE_INPUT };
    gpio_config_t in_hall = {
        .pin_bit_mask = 1ULL << HALL_GPIO, .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE, .intr_type = GPIO_INTR_NEGEDGE,
    };
    gpio_config_t out = { .pin_bit_mask = (1ULL << MOTOR_IN1) | (1ULL << MOTOR_IN2), .mode = GPIO_MODE_OUTPUT };
    adc_oneshot_unit_handle_t adc;
    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_chan_cfg_t chan_cfg = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12 };
    int pan = -1, tilt = -1, run = -1, alarm = -1;
    uint32_t hall_prev = 0;
    int64_t t_rpm = 0;

    ESP_ERROR_CHECK(gpio_config(&in_pu));
    ESP_ERROR_CHECK(gpio_config(&in_vib));
    ESP_ERROR_CHECK(gpio_config(&in_hall));
    ESP_ERROR_CHECK(gpio_config(&out));
    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_isr_handler_add(HALL_GPIO, hall_isr, NULL));
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, JOY_X_CH, &chan_cfg));
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, JOY_Y_CH, &chan_cfg));
    ledc_setup();
    printf("13_p1_inputs_mix: joystick = pan/tilt, SW = ve giua, hanh trinh = dung motor, Hall = rpm, rung/nghieng = coi\n");

    while (1) {
        int rx = 0, ry = 0;
        adc_oneshot_read(adc, JOY_X_CH, &rx);
        adc_oneshot_read(adc, JOY_Y_CH, &ry);
        int p = rx * 180 / 4095, t = ry * 180 / 4095;
        int sw = gpio_get_level(JOY_SW) == 0;
        int hit = gpio_get_level(LIMIT_GPIO) == 0;
        int vib = gpio_get_level(VIB_GPIO) == 1;
        int tlt = gpio_get_level(TILT_GPIO) == 1;
        int a = vib || tlt;
        if (sw) { p = 90; t = 90; }
        if (p != pan || t != tilt) {
            pan = p; tilt = t;
            servo_deg(LEDC_CHANNEL_0, pan);
            servo_deg(LEDC_CHANNEL_1, tilt);
            printf("PAN %d TILT %d%s\n", pan, tilt, sw ? " (SW)" : "");
        }
        if (!hit != run) {
            run = !hit;
            gpio_set_level(MOTOR_IN1, run);
            gpio_set_level(MOTOR_IN2, 0);
            printf(run ? "MOTOR RUN\n" : "LIMIT -> MOTOR STOP\n");
        }
        if (a != alarm) {
            alarm = a;
            ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2, alarm ? 512u : 0u);
            ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2);
            printf("ALARM %d (rung %d, nghieng %d)\n", alarm, vib, tlt);
        }
        if (esp_timer_get_time() - t_rpm >= 1000000) {
            uint32_t n = s_hall;
            t_rpm = esp_timer_get_time();
            if (n != hall_prev) printf("HALL %lu RPM %lu\n", (unsigned long)n, (unsigned long)((n - hall_prev) * 60u));
            hall_prev = n;
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
