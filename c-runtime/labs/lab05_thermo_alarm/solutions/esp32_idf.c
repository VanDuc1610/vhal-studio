/* Lời giải tham chiếu — Lab 05 (ESP32 · ESP-IDF 5.x)
 * LED0 = GPIO2 · LM75 qua i2c_master (SDA 21 / SCL 22) · TM1637 CLK 16 / DIO 17 · buzzer GPIO32 (LEDC) */
#include <stdlib.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "esp_timer.h"
#include "esp_rom_sys.h"

#define LED_GPIO GPIO_NUM_2
#define TM_CLK   GPIO_NUM_16
#define TM_DIO   GPIO_NUM_17

static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };
static i2c_master_dev_handle_t s_lm75;

/* BEGIN SOLUTION: Callback esp_timer đảo LED mỗi 500 ms. */
static void blink_cb(void *arg)
{
    static int led;
    (void)arg;
    led = !led;
    gpio_set_level(LED_GPIO, led);
}
/* END SOLUTION */

/* ---- TM1637 (GPIO_MODE_INPUT_OUTPUT_OD: 1 = thả dây) ---- */
static void tm_delay(void) { esp_rom_delay_us(50); }
static void tm_start(void) { gpio_set_level(TM_DIO, 0); tm_delay(); }
static void tm_stop(void)
{
    gpio_set_level(TM_CLK, 0); gpio_set_level(TM_DIO, 0); tm_delay();
    gpio_set_level(TM_CLK, 1); tm_delay(); gpio_set_level(TM_DIO, 1); tm_delay();
}
static void tm_byte(uint8_t b)
{
    for (int i = 0; i < 8; i++) {
        gpio_set_level(TM_CLK, 0); gpio_set_level(TM_DIO, b & 1); tm_delay();
        gpio_set_level(TM_CLK, 1); tm_delay();
        b >>= 1;
    }
    gpio_set_level(TM_CLK, 0); gpio_set_level(TM_DIO, 1); tm_delay();
    gpio_set_level(TM_CLK, 1); tm_delay();
    gpio_set_level(TM_CLK, 0); tm_delay();
}
static void tm_show(const uint8_t seg[4])
{
    tm_start(); tm_byte(0x40); tm_stop();
    tm_start(); tm_byte(0xC0); for (int i = 0; i < 4; i++) tm_byte(seg[i]); tm_stop();
    tm_start(); tm_byte(0x88 | 4); tm_stop();
}

/* BEGIN SOLUTION: Đọc LM75 -> nhiệt độ × 10 (số âm bù 2). */
static int read_temp_x10(void)
{
    uint8_t reg = 0, b[2];
    if (i2c_master_transmit_receive(s_lm75, &reg, 1, b, 2, 100) != ESP_OK) return 0;
    int16_t raw = (int16_t)((b[0] << 8) | b[1]);
    return (raw / 32) * 10 / 8;
}
/* END SOLUTION */

void app_main(void)
{
    gpio_config_t led = { .pin_bit_mask = 1ULL << LED_GPIO, .mode = GPIO_MODE_OUTPUT };
    gpio_config_t tm = { .pin_bit_mask = (1ULL << TM_CLK) | (1ULL << TM_DIO),
                         .mode = GPIO_MODE_INPUT_OUTPUT_OD, .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_set_level(TM_CLK, 1);
    gpio_set_level(TM_DIO, 1);
    gpio_config(&led);
    gpio_config(&tm);

    i2c_master_bus_config_t bus_cfg = { .i2c_port = I2C_NUM_0, .sda_io_num = 21, .scl_io_num = 22,
                                        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7 };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));
    i2c_device_config_t dev = { .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x48, .scl_speed_hz = 100000 };
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &dev, &s_lm75));

    ledc_timer_config_t lt = { .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                               .timer_num = LEDC_TIMER_0, .freq_hz = 2000, .clk_cfg = LEDC_AUTO_CLK };
    ledc_channel_config_t lc = { .gpio_num = 32, .speed_mode = LEDC_LOW_SPEED_MODE,
                                 .channel = LEDC_CHANNEL_0, .timer_sel = LEDC_TIMER_0, .duty = 0 };
    ESP_ERROR_CHECK(ledc_timer_config(&lt));
    ESP_ERROR_CHECK(ledc_channel_config(&lc));

    /* BEGIN SOLUTION: esp_timer 500 ms; mỗi 100 ms đọc nhiệt độ, hiện " 25.5", báo động > 30,0 °C. */
    esp_timer_handle_t blink;
    esp_timer_create_args_t args = { .callback = blink_cb, .name = "blink" };
    ESP_ERROR_CHECK(esp_timer_create(&args, &blink));
    ESP_ERROR_CHECK(esp_timer_start_periodic(blink, 500000));
    int last = -100000;
    while (1) {
        int t = read_temp_x10();
        if (t != last) {
            int v = abs(t);
            uint8_t seg[4];
            seg[3] = DIGITS[v % 10];
            seg[2] = (uint8_t)(DIGITS[(v / 10) % 10] | 0x80);
            seg[1] = v >= 100 ? DIGITS[(v / 100) % 10] : (t < 0 ? 0x40 : 0);
            seg[0] = (v >= 100 && t < 0) ? 0x40 : 0;
            last = t;
            tm_show(seg);
            ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, t > 300 ? 512 : 0);
            ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    /* END SOLUTION */
}
