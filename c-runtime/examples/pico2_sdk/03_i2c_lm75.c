/*
 * 03_i2c_lm75 — Raspberry Pi Pico 2 (RP2350) · Pico SDK (M4, PROJECT_SPEC 39.3)
 *
 *  - I2C0 trên GP4 (SDA) / GP5 (SCL), 100 kHz.
 *  - Đọc nhiệt độ LM75 @0x48 mỗi giây (kéo thanh nhiệt độ trên UI để đổi).
 *  - Đọc thêm cảm biến nhiệt trong chip (ADC4) cho tham khảo.
 */
#include "pico/stdlib.h"
#include "hardware/i2c.h"
#include "hardware/adc.h"

#define LM75_ADDR 0x48

int main(void)
{
    stdio_init_all();
    i2c_init(i2c0, 100 * 1000);
    gpio_set_function(4, GPIO_FUNC_I2C);
    gpio_set_function(5, GPIO_FUNC_I2C);
    gpio_pull_up(4);
    gpio_pull_up(5);
    adc_init();
    adc_set_temp_sensor_enabled(true);
    printf("03_i2c_lm75: LM75 @0x48 tren I2C0 (GP4/GP5)\n");

    while (true) {
        uint8_t reg = 0, buf[2];
        int w = i2c_write_blocking(i2c0, LM75_ADDR, &reg, 1, true);
        int r = i2c_read_blocking(i2c0, LM75_ADDR, buf, 2, false);
        if (w < 0 || r < 0) {
            printf("LM75 khong tra loi (NACK)\n");
        } else {
            int16_t raw = (int16_t)((buf[0] << 8) | buf[1]) >> 7;   /* 0,5 °C mỗi bước */
            printf("LM75: %d.%d C\n", raw / 2, (raw & 1) ? 5 : 0);
        }
        adc_select_input(4);
        float v = adc_read() * 3.3f / 4096.0f;
        float chip = 27.0f - (v - 0.706f) / 0.001721f;
        printf("Chip: %.1f C\n", chip);
        sleep_ms(1000);
    }
}
