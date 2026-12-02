/* Lab 06 — Lời giải tham chiếu (board generic, API vhal). */
#include <stdio.h>
#include "vhal.h"

#define LCD 0x27

static void lcd_send(uint8_t v, uint8_t rs)
{
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
    vhal_i2c_write(LCD, b, 4);
}

static void lcd_init(void)
{
    static const uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
    for (int i = 0; i < 3; i++) { vhal_i2c_write(LCD, n3, 2); vhal_delay_ms(5); }
    vhal_i2c_write(LCD, n2, 2);
    lcd_send(0x28, 0);
    lcd_send(0x0C, 0);
    lcd_send(0x06, 0);
    lcd_send(0x01, 0);
    vhal_delay_ms(2);
}

static void lcd_line(int row, const char *s)        /* ghi đè đủ 16 ký tự: không nhấp nháy */
{
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

int main(void)
{
    char l0[40];
    vhal_init();
    lcd_init();
    for (;;) {
        /* BEGIN SOLUTION: đọc vhal_dht_temp_mc() / vhal_dht_hum_mpct(), hiện 2 dòng LCD, LED0 khi > 30,0 °C */
        long mc = vhal_dht_temp_mc(), mp = vhal_dht_hum_mpct();
        long t10 = mc >= 0 ? (mc + 50) / 100 : -((-mc + 50) / 100);     /* DHT22: 0,1 °C */
        long at = t10 < 0 ? -t10 : t10;
        long h = (mp + 500) / 1000;
        snprintf(l0, sizeof l0, "T:%s%ld.%ldC H:%ld%%", t10 < 0 ? "-" : "", at / 10, at % 10, h);
        lcd_line(0, l0);
        lcd_line(1, t10 > 300 ? "NONG!" : t10 < 100 ? "LANH!" : "OK");
        vhal_gpio_write(0, t10 > 300);
        /* END SOLUTION */
        vhal_delay_ms(300);
    }
}
