/*
 * 03_i2c_lm75 — ESP32-S3-DevKitC-1 · ESP-IDF (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - I2C0 SDA GPIO8 / SCL GPIO9 (driver i2c_master mới): LM75 @0x48, in "T=25.0" mỗi 500 ms.
 *  - > 30 °C: LED RGB trên board đỏ (vhal_ws2812_show), ngược lại xanh lá.
 */
#include <stdio.h>
#include <stdlib.h>
#include "driver/i2c_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

void vhal_ws2812_show(const uint8_t *grb, int n);

void app_main(void)
{
    i2c_master_bus_config_t bcfg = {.i2c_port = 0, .sda_io_num = 8, .scl_io_num = 9,
                                     .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
                                     .flags.enable_internal_pullup = true};
    i2c_master_bus_handle_t bus;
    i2c_new_master_bus(&bcfg, &bus);
    i2c_device_config_t dcfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x48, .scl_speed_hz = 100000};
    i2c_master_dev_handle_t dev;
    i2c_master_bus_add_device(bus, &dcfg, &dev);
    printf("03_i2c_lm75: LM75 @0x48\n");
    while (1) {
        uint8_t reg = 0, b[2];
        if (i2c_master_transmit_receive(dev, &reg, 1, b, 2, 100) == ESP_OK) {
            int16_t raw = (int16_t)((b[0] << 8) | b[1]) >> 5;
            int t10 = raw * 10 / 8;
            printf("T=%d.%d\n", t10 / 10, abs(t10) % 10);
            uint8_t grb[3] = {t10 > 300 ? 0 : 64, t10 > 300 ? 64 : 0, 0};
            vhal_ws2812_show(grb, 1);
        } else {
            printf("LM75 khong tra loi\n");
        }
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}
