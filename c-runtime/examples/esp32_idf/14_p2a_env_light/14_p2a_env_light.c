/*
 * 14_p2a_env_light — ESP32 DevKit · ESP-IDF (giai đoạn P2a, PROJECT_SPEC 32.5)
 *
 *  - I2C0 (SDA GPIO21, SCL GPIO22):
 *      BME280 @0x76: chip id + hiệu chỉnh, mỗi giây đo một lần ở forced mode (oversampling x1)
 *      BH1750 @0x23: đo liên tục độ phân giải cao (120 ms)
 *  - In: T=25.00C H=50.0% P=1013.25hPa L=100lx
 *  - LED GPIO2 sáng khi tối (lux < 50); còi GPIO23 (LEDC 2 kHz) khi nhiệt độ > 35 °C
 *  Công thức bù lấy nguyên từ datasheet BME280 (mục 4.2.3).
 */
#include <stdio.h>
#include <stdlib.h>
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "driver/ledc.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define I2C_PORT    I2C_NUM_0
#define BME280_ADDR 0x76
#define BH1750_ADDR 0x23
#define LED_GPIO    GPIO_NUM_2
#define BUZZER_GPIO GPIO_NUM_23
#define TMO         pdMS_TO_TICKS(100)

static uint16_t dig_T1, dig_P1;
static int16_t dig_T2, dig_T3, dig_P2, dig_P3, dig_P4, dig_P5, dig_P6, dig_P7, dig_P8, dig_P9, dig_H2, dig_H4, dig_H5;
static uint8_t dig_H1, dig_H3;
static int8_t dig_H6;
static int32_t t_fine;

static esp_err_t bme_write(uint8_t reg, uint8_t v)
{
    uint8_t b[2] = { reg, v };
    return i2c_master_write_to_device(I2C_PORT, BME280_ADDR, b, 2, TMO);
}

static esp_err_t bme_read(uint8_t reg, uint8_t *buf, size_t n)
{
    return i2c_master_write_read_device(I2C_PORT, BME280_ADDR, &reg, 1, buf, n, TMO);
}

static int bme_init(void)
{
    uint8_t id = 0, c[26], h[7];
    if (bme_read(0xD0, &id, 1) != ESP_OK) { printf("BME280: khong tra loi (NACK) o 0x%02X\n", BME280_ADDR); return 0; }
    if (id != 0x60) { printf("BME280: chip id 0x%02X (can 0x60)\n", id); return 0; }
    bme_read(0x88, c, 26);
    bme_read(0xE1, h, 7);
    dig_T1 = (uint16_t)(c[1] << 8 | c[0]); dig_T2 = (int16_t)(c[3] << 8 | c[2]); dig_T3 = (int16_t)(c[5] << 8 | c[4]);
    dig_P1 = (uint16_t)(c[7] << 8 | c[6]); dig_P2 = (int16_t)(c[9] << 8 | c[8]); dig_P3 = (int16_t)(c[11] << 8 | c[10]);
    dig_P4 = (int16_t)(c[13] << 8 | c[12]); dig_P5 = (int16_t)(c[15] << 8 | c[14]); dig_P6 = (int16_t)(c[17] << 8 | c[16]);
    dig_P7 = (int16_t)(c[19] << 8 | c[18]); dig_P8 = (int16_t)(c[21] << 8 | c[20]); dig_P9 = (int16_t)(c[23] << 8 | c[22]);
    dig_H1 = c[25];
    dig_H2 = (int16_t)(h[1] << 8 | h[0]); dig_H3 = h[2];
    dig_H4 = (int16_t)((h[3] << 4) | (h[4] & 0x0F)); dig_H5 = (int16_t)((h[5] << 4) | (h[4] >> 4)); dig_H6 = (int8_t)h[6];
    printf("BME280 OK (chip id 0x60)\n");
    return 1;
}

static int32_t comp_T(int32_t adc_T)
{
  int32_t var1 = ((((adc_T >> 3) - ((int32_t)dig_T1 << 1))) * (int32_t)dig_T2) >> 11;
  int32_t var2 = (((((adc_T >> 4) - (int32_t)dig_T1) * ((adc_T >> 4) - (int32_t)dig_T1)) >> 12) * (int32_t)dig_T3) >> 14;
  t_fine = var1 + var2;
  return (t_fine * 5 + 128) >> 8;                       /* 0,01 °C */
}

static uint32_t comp_P(int32_t adc_P)
{
  int64_t var1 = (int64_t)t_fine - 128000, var2, p;
  var2 = var1 * var1 * (int64_t)dig_P6;
  var2 = var2 + ((var1 * (int64_t)dig_P5) << 17);
  var2 = var2 + (((int64_t)dig_P4) << 35);
  var1 = ((var1 * var1 * (int64_t)dig_P3) >> 8) + ((var1 * (int64_t)dig_P2) << 12);
  var1 = (((((int64_t)1) << 47) + var1) * (int64_t)dig_P1) >> 33;
  if (var1 == 0) return 0;
  p = 1048576 - adc_P;
  p = (((p << 31) - var2) * 3125) / var1;
  var1 = (((int64_t)dig_P9) * (p >> 13) * (p >> 13)) >> 25;
  var2 = (((int64_t)dig_P8) * p) >> 19;
  p = ((p + var1 + var2) >> 8) + (((int64_t)dig_P7) << 4);
  return (uint32_t)p;                                   /* Pa × 256 */
}

static uint32_t comp_H(int32_t adc_H)
{
  int32_t v = t_fine - (int32_t)76800;
  v = (((((adc_H << 14) - (((int32_t)dig_H4) << 20) - (((int32_t)dig_H5) * v)) + (int32_t)16384) >> 15)
       * (((((((v * (int32_t)dig_H6) >> 10) * (((v * (int32_t)dig_H3) >> 11) + (int32_t)32768)) >> 10)
            + (int32_t)2097152) * (int32_t)dig_H2 + 8192) >> 14));
  v = v - (((((v >> 15) * (v >> 15)) >> 7) * (int32_t)dig_H1) >> 4);
  v = v < 0 ? 0 : v;
  v = v > 419430400 ? 419430400 : v;
  return (uint32_t)(v >> 12);                           /* %RH × 1024 */
}

static int bme_measure(int32_t *t100, uint32_t *p_pa, uint32_t *h1024)
{
    uint8_t st = 0, d[8];
    int64_t t0 = esp_timer_get_time();
    bme_write(0xF2, 0x01);
    bme_write(0xF4, 0x25);
    vTaskDelay(pdMS_TO_TICKS(1));
    do {
        if (bme_read(0xF3, &st, 1) != ESP_OK) return 0;
    } while ((st & 0x08) && esp_timer_get_time() - t0 < 100000);
    if (bme_read(0xF7, d, 8) != ESP_OK) return 0;
    *t100 = comp_T((int32_t)(((uint32_t)d[3] << 12) | ((uint32_t)d[4] << 4) | (d[5] >> 4)));
    *p_pa = comp_P((int32_t)(((uint32_t)d[0] << 12) | ((uint32_t)d[1] << 4) | (d[2] >> 4))) / 256u;
    *h1024 = comp_H((int32_t)(((uint32_t)d[6] << 8) | d[7]));
    return 1;
}

static esp_err_t bh_cmd(uint8_t op)
{
    return i2c_master_write_to_device(I2C_PORT, BH1750_ADDR, &op, 1, TMO);
}

static int bh_start(void)
{
    if (bh_cmd(0x01) != ESP_OK) { printf("BH1750: khong tra loi (NACK) o 0x%02X\n", BH1750_ADDR); return 0; }
    bh_cmd(0x10);
    vTaskDelay(pdMS_TO_TICKS(180));
    return 1;
}

static uint32_t bh_lux(void)
{
    uint8_t b[2] = { 0, 0 };
    if (i2c_master_read_from_device(I2C_PORT, BH1750_ADDR, b, 2, TMO) != ESP_OK) return 0;
    return ((uint32_t)b[0] << 8 | b[1]) * 10u / 12u;
}

void app_main(void)
{
    i2c_config_t ic = {
        .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000,
    };
    gpio_config_t led = { .pin_bit_mask = 1ULL << LED_GPIO, .mode = GPIO_MODE_OUTPUT };
    ledc_timer_config_t buz_t = {
        .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
        .timer_num = LEDC_TIMER_1, .freq_hz = 2000, .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_channel_config_t buz_c = { .gpio_num = BUZZER_GPIO, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_2,
                                    .timer_sel = LEDC_TIMER_1, .duty = 0, .hpoint = 0 };
    int ok_bme, ok_bh, dark = -1, hot = -1;

    i2c_param_config(I2C_PORT, &ic);
    i2c_driver_install(I2C_PORT, I2C_MODE_MASTER, 0, 0, 0);
    gpio_config(&led);
    ledc_timer_config(&buz_t);
    ledc_channel_config(&buz_c);
    printf("14_p2a_env_light: BME280 + BH1750 tren I2C\n");
    ok_bme = bme_init();
    ok_bh = bh_start();

    while (1) {
        int32_t t100 = 0;
        uint32_t p = 0, h = 0, lux = 0;
        if (ok_bme && !bme_measure(&t100, &p, &h)) printf("BME280: loi doc\n");
        if (ok_bh) lux = bh_lux();
        printf("T=%ld.%02ldC H=%lu.%lu%% P=%lu.%02luhPa L=%lulx\n", (long)(t100 / 100), (long)(labs(t100) % 100),
               (unsigned long)(h / 1024u), (unsigned long)((h % 1024u) * 10u / 1024u),
               (unsigned long)(p / 100u), (unsigned long)(p % 100u), (unsigned long)lux);
        if ((lux < 50u) != dark) {
            dark = lux < 50u;
            gpio_set_level(LED_GPIO, dark);
            printf(dark ? "TROI TOI -> BAT DEN\n" : "TROI SANG -> TAT DEN\n");
        }
        if ((t100 > 3500) != hot) {
            hot = t100 > 3500;
            ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2, hot ? 512u : 0u);
            ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_2);
            printf(hot ? "NONG > 35C -> COI\n" : "NHIET DO BINH THUONG\n");
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
