/*
 * 04_lcd_dht_sr04_servo.c — ESP32 · ESP-IDF (giai đoạn E1.2)
 *
 *  - LCD 1602 qua PCF8574 @0x27, I2C0 (SDA GPIO21 / SCL GPIO22), driver I2C legacy
 *  - DHT22 trên GPIO15: bit-bang, đo độ rộng xung bằng esp_timer_get_time()
 *  - HC-SR04: TRIG GPIO12, ECHO GPIO39
 *  - Servo trên GPIO33 (LEDC 50 Hz): góc tỉ lệ khoảng cách 0..40 cm -> 0..180°
 */
#include <stdio.h>
#include <string.h>
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "driver/ledc.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "e12";

#define LCD_ADDR   0x27
#define DHT_GPIO   GPIO_NUM_15
#define TRIG_GPIO  GPIO_NUM_12
#define ECHO_GPIO  GPIO_NUM_39
#define SERVO_GPIO GPIO_NUM_33

/* ---- LCD 1602 (PCF8574: P0 RS, P2 EN, P3 đèn nền, P4..P7 = D4..D7) ---- */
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
    lcd_raw(n2, 2);                                  /* chuyển sang 4 bit */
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

/* ---- DHT22 ------------------------------------------------------------- */
static int wait_level(gpio_num_t g, int level, int timeout_us)
{
    int64_t t0 = esp_timer_get_time();
    while (gpio_get_level(g) != level) {
        if (esp_timer_get_time() - t0 > timeout_us) return -1;
    }
    return (int)(esp_timer_get_time() - t0);
}

static int dht22_read(int *t10, int *h10)
{
    uint8_t d[5] = {0};
    gpio_set_direction(DHT_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(DHT_GPIO, 0);
    esp_rom_delay_us(1200);                          /* tín hiệu bắt đầu >= 1 ms */
    gpio_set_level(DHT_GPIO, 1);
    gpio_set_direction(DHT_GPIO, GPIO_MODE_INPUT);   /* nhả dây */
    if (wait_level(DHT_GPIO, 0, 100) < 0 || wait_level(DHT_GPIO, 1, 100) < 0 || wait_level(DHT_GPIO, 0, 100) < 0)
        return -1;
    for (int i = 0; i < 40; i++) {
        int high;
        if (wait_level(DHT_GPIO, 1, 80) < 0) return -1;
        high = wait_level(DHT_GPIO, 0, 100);
        if (high < 0) return -1;
        d[i / 8] = (uint8_t)((d[i / 8] << 1) | (high > 40));
    }
    if ((uint8_t)(d[0] + d[1] + d[2] + d[3]) != d[4]) return -1;
    *h10 = (d[0] << 8) | d[1];
    *t10 = ((d[2] & 0x7F) << 8) | d[3];
    if (d[2] & 0x80) *t10 = -*t10;
    return 0;
}

/* ---- HC-SR04: mm, -1 nếu không có vật ---------------------------------- */
static int sr04_mm(void)
{
    int w;
    gpio_set_level(TRIG_GPIO, 1);
    esp_rom_delay_us(10);
    gpio_set_level(TRIG_GPIO, 0);
    if (wait_level(ECHO_GPIO, 1, 2000) < 0) return -1;
    w = wait_level(ECHO_GPIO, 0, 30000);
    return w < 0 ? -1 : w * 343 / 2000;
}

/* ---- Servo: LEDC 50 Hz, 14 bit ----------------------------------------- */
static void servo_us(uint32_t us)
{
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, us * 16384 / 20000);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
}

void app_main(void)
{
    i2c_config_t ic = {
        .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000,
    };
    ledc_timer_config_t tc = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_14_BIT,
        .timer_num = LEDC_TIMER_0, .freq_hz = 50, .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t cc = {
        .gpio_num = SERVO_GPIO, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_0,
        .timer_sel = LEDC_TIMER_0, .duty = 0, .hpoint = 0,
    };
    char l0[40], l1[40];

    i2c_param_config(I2C_NUM_0, &ic);
    i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0);
    ledc_timer_config(&tc);
    ledc_channel_config(&cc);
    gpio_reset_pin(TRIG_GPIO);
    gpio_set_direction(TRIG_GPIO, GPIO_MODE_OUTPUT);
    gpio_set_level(TRIG_GPIO, 0);
    gpio_set_direction(ECHO_GPIO, GPIO_MODE_INPUT);
    gpio_set_pull_mode(DHT_GPIO, GPIO_PULLUP_ONLY);
    gpio_set_direction(DHT_GPIO, GPIO_MODE_INPUT);
    lcd_init();
    ESP_LOGI(TAG, "LCD 0x27, DHT22 GPIO15, HC-SR04 GPIO12/39, servo GPIO33");

    while (1) {
        int t10, h10, mm = sr04_mm(), ok = dht22_read(&t10, &h10) == 0;
        if (ok) {
            /* 0xDF = dấu độ trong bảng font của HD44780 */
            snprintf(l0, sizeof l0, "T:%d.%d%cC H:%d%%", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, 0xDF, (h10 + 5) / 10);
        } else {
            snprintf(l0, sizeof l0, "DHT loi");
        }
        if (mm >= 0) snprintf(l1, sizeof l1, "D:%d.%dcm", mm / 10, mm % 10);
        else snprintf(l1, sizeof l1, "D: khong co vat");
        lcd_line(0, l0);
        lcd_line(1, l1);
        servo_us(500 + (uint32_t)(mm < 0 ? 400 : mm > 400 ? 400 : mm) * 2000 / 400);
        if (ok) ESP_LOGI(TAG, "T=%d.%dC H=%d%% | %s", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, (h10 + 5) / 10, l1);
        else ESP_LOGI(TAG, "DHT loi | %s", l1);
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}
