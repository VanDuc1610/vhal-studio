/* Lab 06 — Lời giải tham chiếu (ESP32 · ESP-IDF).
 * LCD 1602 @0x27 trên I2C0 (SDA 21 / SCL 22), DHT22 trên GPIO15, LED0 = GPIO2. */
#include <stdio.h>
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define LCD_ADDR 0x27
#define DHT_GPIO GPIO_NUM_15
#define LED_GPIO GPIO_NUM_2

static void lcd_raw(const uint8_t *b, size_t n)
{
    i2c_master_write_to_device(I2C_NUM_0, LCD_ADDR, b, n, pdMS_TO_TICKS(100));
}

static void lcd_send(uint8_t v, uint8_t rs)
{
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
    lcd_raw(b, 4);
}

static void lcd_init(void)
{
    static const uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
    vTaskDelay(pdMS_TO_TICKS(50));
    for (int i = 0; i < 3; i++) { lcd_raw(n3, 2); vTaskDelay(pdMS_TO_TICKS(5)); }
    lcd_raw(n2, 2);
    lcd_send(0x28, 0);
    lcd_send(0x0C, 0);
    lcd_send(0x06, 0);
    lcd_send(0x01, 0);
    vTaskDelay(pdMS_TO_TICKS(2));
}

static void lcd_line(int row, const char *s)
{
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

static int wait_level(int level, int timeout_us)
{
    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level(DHT_GPIO) != level)
        if (esp_timer_get_time() - t0 > timeout_us) return -1;
    return (int)(esp_timer_get_time() - t0);
}

static int dht22_read(int *t10, int *h10)
{
    /* BEGIN SOLUTION: tín hiệu bắt đầu (kéo thấp >= 1 ms), chờ trả lời, đọc 40 bit, kiểm checksum */
    uint8_t d[5] = {0};
    gpio_set_direction(DHT_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(DHT_GPIO, 0);
    esp_rom_delay_us(1200);
    gpio_set_level(DHT_GPIO, 1);
    gpio_set_direction(DHT_GPIO, GPIO_MODE_INPUT);
    if (wait_level(0, 100) < 0 || wait_level(1, 100) < 0 || wait_level(0, 100) < 0) return -1;
    for (int i = 0; i < 40; i++) {
        int high;
        if (wait_level(1, 80) < 0) return -1;
        if ((high = wait_level(0, 100)) < 0) return -1;
        d[i / 8] = (uint8_t)((d[i / 8] << 1) | (high > 40));
    }
    if ((uint8_t)(d[0] + d[1] + d[2] + d[3]) != d[4]) return -1;
    *h10 = (d[0] << 8) | d[1];
    *t10 = ((d[2] & 0x7F) << 8) | d[3];
    if (d[2] & 0x80) *t10 = -*t10;
    return 0;
    /* END SOLUTION */
}

void app_main(void)
{
    i2c_config_t ic = {
        .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000,
    };
    char l0[40];
    i2c_param_config(I2C_NUM_0, &ic);
    i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0);
    gpio_reset_pin(LED_GPIO);
    gpio_set_direction(LED_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_pull_mode(DHT_GPIO, GPIO_PULLUP_ONLY);
    gpio_set_direction(DHT_GPIO, GPIO_MODE_INPUT);
    lcd_init();
    while (1) {
        int t10, h10;
        if (dht22_read(&t10, &h10) == 0) {
            /* BEGIN SOLUTION: hiện 2 dòng LCD theo yêu cầu, LED0 khi > 30,0 °C */
            int at = t10 < 0 ? -t10 : t10;
            snprintf(l0, sizeof l0, "T:%s%d.%dC H:%d%%", t10 < 0 ? "-" : "", at / 10, at % 10, (h10 + 5) / 10);
            lcd_line(0, l0);
            lcd_line(1, t10 > 300 ? "NONG!" : t10 < 100 ? "LANH!" : "OK");
            gpio_set_level(LED_GPIO, t10 > 300);
            /* END SOLUTION */
        }
        vTaskDelay(pdMS_TO_TICKS(300));
    }
}
