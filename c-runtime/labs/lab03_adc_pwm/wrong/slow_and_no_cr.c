/* Bài sai mẫu: cập nhật mỗi 200 ms (quá chậm) và không bỏ '\r' của lệnh UART. */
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
        vhal_pwm_write(0, (uint8_t)((uint32_t)adc * 255u / 4095u));
        while (vhal_uart_available() > 0) {
            char c = (char)vhal_uart_read();
            if (c == '\n') {
                line[len] = '\0';
                if (strcmp(line, "adc") == 0) printf("ADC0=%u\n", (unsigned)adc);
                len = 0;
            } else if (len < sizeof line - 1) {
                line[len++] = c;
            }
        }
        vhal_delay_ms(200);
    }
}
