/* Bài sai mẫu: quên đổi thang (dùng adc >> 8, ra 0..15 thay vì 0..255). */
#include <stdio.h>
#include <string.h>
#include "vhal.h"

int main(void)
{
    char line[32];
    size_t len = 0;
    vhal_init();
    for (;;) {
        uint16_t adc = vhal_adc_read(0);
        vhal_pwm_write(0, (uint8_t)(adc >> 8));
        while (vhal_uart_available() > 0) {
            char c = (char)vhal_uart_read();
            if (c == '\r') continue;
            if (c == '\n') {
                line[len] = '\0';
                if (strcmp(line, "adc") == 0) printf("ADC0=%u\n", (unsigned)adc);
                len = 0;
            } else if (len < sizeof line - 1) {
                line[len++] = c;
            }
        }
        vhal_delay_ms(10);
    }
}
