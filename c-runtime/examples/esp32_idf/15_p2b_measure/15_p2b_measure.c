/*
 * 15_p2b_measure — ESP32 DevKit · ESP-IDF (giai đoạn P2b, PROJECT_SPEC 33.5)
 *
 *  - I2C0 (SDA GPIO21, SCL GPIO22):
 *      ADS1115 @0x49 (ADDR -> VDD): đo A0 so với GND, single-shot, PGA ±4,096 V
 *      INA219  @0x40: shunt 0,1 Ω, calibration 4096 -> 0,1 mA/LSB, công suất 2 mW/LSB
 *  - In mỗi giây: A0=1234mV BUS=5000mV I=0.0mA P=0mW
 *  - LED GPIO2 sáng khi dòng > 500 mA (quá tải)
 */
#include <stdio.h>
#include <stdlib.h>
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define I2C_PORT     I2C_NUM_0
#define ADS1115_ADDR 0x49
#define INA219_ADDR  0x40
#define LED_GPIO     GPIO_NUM_2
#define TMO          pdMS_TO_TICKS(100)

static esp_err_t reg16_write(uint8_t dev, uint8_t reg, uint16_t v)
{
    uint8_t b[3] = { reg, (uint8_t)(v >> 8), (uint8_t)v };
    return i2c_master_write_to_device(I2C_PORT, dev, b, 3, TMO);
}

static esp_err_t reg16_read(uint8_t dev, uint8_t reg, uint16_t *v)
{
    uint8_t b[2] = { 0, 0 };
    esp_err_t e = i2c_master_write_read_device(I2C_PORT, dev, &reg, 1, b, 2, TMO);
    *v = (uint16_t)((b[0] << 8) | b[1]);
    return e;
}

/* OS=1, MUX=100 (AIN0-GND), PGA=001 (±4,096 V), MODE=1 (single-shot), DR=100 (128 SPS) */
static int ads_read_a0(int *mv)
{
    uint16_t cfg = 0, raw = 0;
    int64_t t0 = esp_timer_get_time();
    if (reg16_write(ADS1115_ADDR, 0x01, 0xC383) != ESP_OK) return 0;
    do {
        if (reg16_read(ADS1115_ADDR, 0x01, &cfg) != ESP_OK) return 0;
    } while (!(cfg & 0x8000) && esp_timer_get_time() - t0 < 50000);
    if (reg16_read(ADS1115_ADDR, 0x00, &raw) != ESP_OK) return 0;
    *mv = (int)(int16_t)raw / 8;
    return 1;
}

void app_main(void)
{
    i2c_config_t ic = {
        .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 100000,
    };
    gpio_config_t led = { .pin_bit_mask = 1ULL << LED_GPIO, .mode = GPIO_MODE_OUTPUT };
    uint16_t id = 0;
    int ok_ads, ok_ina, over = -1;

    i2c_param_config(I2C_PORT, &ic);
    i2c_driver_install(I2C_PORT, I2C_MODE_MASTER, 0, 0, 0);
    gpio_config(&led);
    printf("15_p2b_measure: ADS1115 + INA219 tren I2C\n");
    ok_ads = reg16_read(ADS1115_ADDR, 0x01, &id) == ESP_OK;
    if (!ok_ads) printf("ADS1115: khong tra loi (NACK) o 0x%02X\n", ADS1115_ADDR);
    ok_ina = reg16_write(INA219_ADDR, 0x05, 4096) == ESP_OK;
    if (!ok_ina) printf("INA219: khong tra loi (NACK) o 0x%02X\n", INA219_ADDR);

    while (1) {
        int a0 = 0, cur10 = 0, pw = 0, bus = 0;
        uint16_t r = 0;
        if (ok_ads && !ads_read_a0(&a0)) printf("ADS1115: loi doc\n");
        if (ok_ina) {
            reg16_read(INA219_ADDR, 0x02, &r); bus = (r >> 3) * 4;
            reg16_read(INA219_ADDR, 0x04, &r); cur10 = (int16_t)r;
            reg16_read(INA219_ADDR, 0x03, &r); pw = r * 2;
        }
        printf("A0=%dmV BUS=%dmV I=%d.%dmA P=%dmW\n", a0, bus, cur10 / 10, abs(cur10) % 10, pw);
        if ((cur10 > 5000) != over) {
            over = cur10 > 5000;
            gpio_set_level(LED_GPIO, over);
            printf(over ? "QUA TAI > 500mA -> BAT DEN\n" : "DONG BINH THUONG\n");
        }
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
