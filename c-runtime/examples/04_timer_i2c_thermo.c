/*
 * 04_timer_i2c_thermo.c — board generic: ngoại vi giai đoạn C
 *
 *  - Ngắt timer 2 Hz (vhal_timer_start): nháy LED0 trong ISR
 *  - Đọc cảm biến LM75 qua I2C (@0x48, thanh ghi 0, 11 bit, 0,125 °C/LSB)
 *  - LED 7 đoạn: hiện nhiệt độ dạng "25.5" (dấu chấm = bit7 chữ số 2)
 *  - OLED: chữ + thanh nhiệt độ; buzzer kêu 2 kHz khi > 30 °C
 *  Kéo thanh "Nhiệt độ" trên board ảo để thử.
 */
#include <stdio.h>
#include "vhal.h"

static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

static volatile uint8_t g_led;
static void blink_isr(void)            /* chạy như ISR: ngắn gọn, không delay */
{
    g_led = !g_led;
    vhal_gpio_write(0, g_led);
}

/* Đọc LM75: trả về nhiệt độ × 10 (VD 255 = 25,5 °C), hoặc -9999 nếu không thấy cảm biến. */
static int read_temp_x10(void)
{
    uint8_t reg = 0x00, b[2];
    int16_t raw;
    if (vhal_i2c_write_read(0x48, &reg, 1, b, 2) != 0) return -9999;
    raw = (int16_t)((b[0] << 8) | b[1]);
    return (raw / 32) * 10 / 8;        /* 11 bit, 1/8 °C -> 1/10 °C */
}

static void show_seg7(int t10)
{
    uint8_t seg[4] = { 0, 0, 0, 0 };
    int v = t10 < 0 ? -t10 : t10;
    seg[3] = DIGITS[v % 10];
    seg[2] = (uint8_t)(DIGITS[(v / 10) % 10] | 0x80u);   /* dấu chấm thập phân */
    seg[1] = v >= 100 ? DIGITS[(v / 100) % 10] : 0;
    seg[0] = t10 < 0 ? 0x40 : (v >= 1000 ? DIGITS[(v / 1000) % 10] : 0);   /* '-' */
    vhal_seg7_write(seg, 1);
}

int main(void)
{
    int last = -10000;
    vhal_init();
    vhal_timer_start(0, 250000, blink_isr);              /* 250 ms -> nháy 2 Hz */
    printf("Nhiet ke: keo thanh nhiet do tren board ao (canh bao > 30.0 C)\n");

    for (;;) {
        int t10 = read_temp_x10();
        if (t10 != last) {
            char line[24];
            int x, bar = t10 < 0 ? 0 : (t10 > 500 ? 128 : t10 * 128 / 500);
            last = t10;
            show_seg7(t10);
            vhal_tone(t10 > 300 ? 2000 : 0);
            vhal_oled_clear();
            snprintf(line, sizeof line, "T = %d.%d C", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
            vhal_oled_text(0, 0, line);
            vhal_oled_text(0, 12, t10 > 300 ? "NONG!" : "binh thuong");
            for (x = 0; x < bar; x++) {
                int y;
                for (y = 40; y < 56; y++) vhal_oled_pixel((uint8_t)x, (uint8_t)y, 1);
            }
            vhal_oled_flush();
            printf("T = %d.%d C%s\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, t10 > 300 ? "  -> BAO DONG" : "");
        }
        vhal_delay_ms(100);
    }
}
