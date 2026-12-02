/* Bài sai mẫu: đọc LM75 như số KHÔNG dấu -> nhiệt độ âm hiện sai. */
#include "vhal.h"

static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

/* BEGIN SOLUTION: Ngắt timer đảo LED0 mỗi 500 ms. */
static volatile uint8_t g_led;
static void blink_isr(void)
{
    g_led = !g_led;
    vhal_gpio_write(0, g_led);
}
/* END SOLUTION */

/* BEGIN SOLUTION: Đọc LM75 (@0x48, thanh ghi 0) -> nhiệt độ × 10, xử lý cả số âm. */
static int read_temp_x10(void)
{
    uint8_t reg = 0x00, b[2];
    uint16_t raw;                              /* SAI: quên số âm bù 2 */
    if (vhal_i2c_write_read(0x48, &reg, 1, b, 2) != 0) return 0;
    raw = (uint16_t)((b[0] << 8) | b[1]);
    return (int)((raw / 32) * 10 / 8);
}
/* END SOLUTION */

/* BEGIN SOLUTION: Hiện t10 dạng " 25.5" / " -5.5" (dấu chấm = bit7 chữ số 2). */
static void show(int t10)
{
    int v = t10 < 0 ? -t10 : t10;
    uint8_t seg[4];
    seg[3] = DIGITS[v % 10];
    seg[2] = (uint8_t)(DIGITS[(v / 10) % 10] | 0x80);
    seg[1] = v >= 100 ? DIGITS[(v / 100) % 10] : (t10 < 0 ? 0x40 : 0);
    seg[0] = (v >= 100 && t10 < 0) ? 0x40 : 0;
    vhal_seg7_write(seg, 1);
}
/* END SOLUTION */

int main(void)
{
    vhal_init();

    /* BEGIN SOLUTION: Timer 500 ms; vòng lặp đọc nhiệt độ mỗi 100 ms, hiện số, báo động > 30,0 °C. */
    vhal_timer_start(0, 500000, blink_isr);
    int last = -100000;
    for (;;) {
        int t10 = read_temp_x10();
        if (t10 != last) {
            last = t10;
            show(t10);
            vhal_tone(t10 > 300 ? 2000 : 0);
        }
        vhal_delay_ms(100);
    }
    /* END SOLUTION */
}
