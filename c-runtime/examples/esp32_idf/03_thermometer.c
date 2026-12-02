/*
 * 03_thermometer.c — ESP32 · ESP-IDF 5.x: nhiệt kế
 *
 *  - gptimer 2 Hz (on_alarm như ISR): nháy GPIO2
 *  - I2C driver mới (i2c_master, SDA 21 / SCL 22): LM75 @0x48, OLED SSD1306 @0x3C
 *  - TM1637 (CLK 16 / DIO 17, GPIO_MODE_INPUT_OUTPUT_OD): hiện "25.5"
 *  - Buzzer GPIO32 qua LEDC 2 kHz khi > 30 °C
 *  Kéo thanh "Nhiệt độ" trên board ảo để thử.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/gptimer.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "esp_log.h"
#include "esp_rom_sys.h"

#define LED_GPIO    GPIO_NUM_2
#define TM_CLK      GPIO_NUM_16
#define TM_DIO      GPIO_NUM_17
#define BUZZER_GPIO 32

static const char *TAG = "thermo";
static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };
static i2c_master_dev_handle_t s_lm75, s_oled;

static bool on_blink(gptimer_handle_t t, const gptimer_alarm_event_data_t *e, void *ctx)
{
    static int led;
    (void)t; (void)e; (void)ctx;
    led = !led;
    gpio_set_level(LED_GPIO, led);
    return false;
}

/* ---- TM1637 ------------------------------------------------------------ */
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
    if (gpio_get_level(TM_DIO) != 0) ESP_LOGW(TAG, "TM1637 khong ACK");
    gpio_set_level(TM_CLK, 0); tm_delay();
}
static void tm_show(const uint8_t seg[4])
{
    tm_start(); tm_byte(0x40); tm_stop();
    tm_start(); tm_byte(0xC0); for (int i = 0; i < 4; i++) tm_byte(seg[i]); tm_stop();
    tm_start(); tm_byte(0x88 | 4); tm_stop();
}

/* ---- SSD1306 ------------------------------------------------------------ */
static void oled_init(void)
{
    static const uint8_t init[] = { 0x00, 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
                                    0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1,
                                    0xDB, 0x40, 0xA4, 0xA6, 0xAF };
    ESP_ERROR_CHECK(i2c_master_transmit(s_oled, init, sizeof init, 100));
}
static void oled_bar(int len)
{
    static uint8_t buf[1 + 1024];
    static const uint8_t win[] = { 0x00, 0x21, 0, 127, 0x22, 0, 7 };
    memset(buf, 0, sizeof buf);
    buf[0] = 0x40;
    for (int x = 0; x < 128; x++) {
        uint8_t *col = buf + 1 + x;
        for (int p = 0; p < 8; p++) col[p * 128] = (x == 0 || x == 127) ? 0xFF : 0x00;
        col[0] |= 0x01;
        col[7 * 128] |= 0x80;
        if (x < len) { col[4 * 128] = 0xFF; col[5 * 128] = 0xFF; }
    }
    i2c_master_transmit(s_oled, win, sizeof win, 100);
    i2c_master_transmit(s_oled, buf, sizeof buf, 100);
}

static int read_temp_x10(void)
{
    uint8_t reg = 0, b[2];
    if (i2c_master_transmit_receive(s_lm75, &reg, 1, b, 2, 100) != ESP_OK) return -9999;
    int16_t raw = (int16_t)((b[0] << 8) | b[1]);
    return (raw / 32) * 10 / 8;
}

void app_main(void)
{
    gpio_config_t led = { .pin_bit_mask = 1ULL << LED_GPIO, .mode = GPIO_MODE_OUTPUT };
    gpio_config_t tm = { .pin_bit_mask = (1ULL << TM_CLK) | (1ULL << TM_DIO),
                         .mode = GPIO_MODE_INPUT_OUTPUT_OD, .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_set_level(TM_CLK, 1);
    gpio_set_level(TM_DIO, 1);
    ESP_ERROR_CHECK(gpio_config(&led));
    ESP_ERROR_CHECK(gpio_config(&tm));

    /* I2C */
    i2c_master_bus_config_t bus_cfg = { .i2c_port = I2C_NUM_0, .sda_io_num = 21, .scl_io_num = 22,
                                        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
                                        .flags.enable_internal_pullup = 1 };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));
    i2c_device_config_t lm75 = { .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x48, .scl_speed_hz = 100000 };
    i2c_device_config_t oled = { .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x3C, .scl_speed_hz = 400000 };
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &lm75, &s_lm75));
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &oled, &s_oled));
    oled_init();

    /* Buzzer LEDC 2 kHz, 10 bit */
    ledc_timer_config_t lt = { .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                               .timer_num = LEDC_TIMER_0, .freq_hz = 2000, .clk_cfg = LEDC_AUTO_CLK };
    ledc_channel_config_t lc = { .gpio_num = BUZZER_GPIO, .speed_mode = LEDC_LOW_SPEED_MODE,
                                 .channel = LEDC_CHANNEL_0, .timer_sel = LEDC_TIMER_0, .duty = 0 };
    ESP_ERROR_CHECK(ledc_timer_config(&lt));
    ESP_ERROR_CHECK(ledc_channel_config(&lc));

    /* gptimer 1 MHz, báo động mỗi 250 ms, tự nạp lại */
    gptimer_handle_t timer;
    gptimer_config_t tc = { .clk_src = GPTIMER_CLK_SRC_DEFAULT, .direction = GPTIMER_COUNT_UP, .resolution_hz = 1000000 };
    gptimer_event_callbacks_t cbs = { .on_alarm = on_blink };
    gptimer_alarm_config_t alarm = { .alarm_count = 250000, .reload_count = 0, .flags.auto_reload_on_alarm = true };
    ESP_ERROR_CHECK(gptimer_new_timer(&tc, &timer));
    ESP_ERROR_CHECK(gptimer_register_event_callbacks(timer, &cbs, NULL));
    ESP_ERROR_CHECK(gptimer_set_alarm_action(timer, &alarm));
    ESP_ERROR_CHECK(gptimer_enable(timer));
    ESP_ERROR_CHECK(gptimer_start(timer));

    ESP_LOGI(TAG, "Nhiet ke ESP-IDF: keo thanh nhiet do (canh bao > 30.0 C)");
    int last = -10000;
    while (1) {
        int t = read_temp_x10();
        if (t != last) {
            int v = abs(t);
            uint8_t seg[4] = { t < 0 ? 0x40 : 0, v >= 100 ? DIGITS[(v / 100) % 10] : 0,
                               (uint8_t)(DIGITS[(v / 10) % 10] | 0x80), DIGITS[v % 10] };
            last = t;
            tm_show(seg);
            oled_bar(t < 0 ? 0 : (t > 500 ? 126 : t * 126 / 500));
            ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, t > 300 ? 512 : 0);
            ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
            ESP_LOGI(TAG, "T = %d.%d C%s", t / 10, v % 10, t > 300 ? "  -> BAO DONG" : "");
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
