/*
 * 05_lcd_dht_servo.c — board generic (API vhal), giai đoạn E1.2
 *
 *  - LCD 1602 ảo trên bus I2C @0x27 (gửi byte PCF8574 như mạch thật)
 *  - Cảm biến DHT ảo: vhal_dht_temp_mc() / vhal_dht_hum_mpct()
 *  - HC-SR04 ảo: vhal_distance_mm()
 *  - Servo 0: góc theo khoảng cách; LED RGB: xanh (xa) -> vàng -> đỏ (gần)
 */
#include <stdio.h>
#include "vhal.h"

static void lcd_send(uint8_t v, uint8_t rs)
{
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
    vhal_i2c_write(0x27, b, 4);
}

static void lcd_init(void)
{
    static const uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
    for (int i = 0; i < 3; i++) { vhal_i2c_write(0x27, n3, 2); vhal_delay_ms(5); }
    vhal_i2c_write(0x27, n2, 2);
    lcd_send(0x28, 0);
    lcd_send(0x0C, 0);
    lcd_send(0x06, 0);
    lcd_send(0x01, 0);
}

static void lcd_line(int row, const char *s)
{
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

int main(void)
{
    char l0[40], l1[40];
    vhal_init();
    lcd_init();
    vhal_uart_print("05_lcd_dht_servo: keo DHT / khoang cach tren board ao\n");
    for (;;) {
        int32_t t = vhal_dht_temp_mc(), h = vhal_dht_hum_mpct(), mm = vhal_distance_mm();
        int32_t at = t < 0 ? -t : t;
        uint32_t near = mm == 0 || mm > 400 ? 0 : (uint32_t)(400 - mm) * 255 / 400;
        snprintf(l0, sizeof l0, "T:%s%ld.%ld%cC H:%ld%%", t < 0 ? "-" : "", (long)(at / 1000), (long)(at % 1000 / 100),
                 0xDF, (long)((h + 500) / 1000));
        if (mm) snprintf(l1, sizeof l1, "D:%ld.%ldcm", (long)(mm / 10), (long)(mm % 10));
        else snprintf(l1, sizeof l1, "D: khong co vat");
        lcd_line(0, l0);
        lcd_line(1, l1);
        vhal_servo_write(0, 500u + (uint32_t)(mm == 0 || mm > 400 ? 400 : mm) * 2000u / 400u);
        vhal_rgb_write((uint8_t)(near > 127 ? 255 : near * 2), (uint8_t)(near > 127 ? (255 - near) * 2 : 255), 0);
        vhal_delay_ms(200);
    }
}
