/* Bài sai mẫu: đọc lệnh theo từng gói (mỗi lần poll coi như một dòng), không
 * bỏ '\r', không kiểm tra phạm vi -> trượt các test \r\n, nhiều mảnh, ERR. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vhal.h"

static uint8_t g_led[8];

int main(void)
{
    char buf[64];
    vhal_init();
    for (;;) {
        size_t len = 0;
        while (vhal_uart_available() > 0 && len < sizeof buf - 1) {
            buf[len++] = (char)vhal_uart_read();
        }
        buf[len] = '\0';
        if (len > 0) {
            char *nl = strchr(buf, '\n');
            if (nl) *nl = '\0';
            if (strncmp(buf, "on ", 3) == 0) {
                int n = atoi(buf + 3) & 7;
                g_led[n] = 1; vhal_gpio_write((uint8_t)n, 1); puts("OK");
            } else if (strncmp(buf, "off ", 4) == 0) {
                int n = atoi(buf + 4) & 7;
                g_led[n] = 0; vhal_gpio_write((uint8_t)n, 0); puts("OK");
            } else if (strncmp(buf, "toggle ", 7) == 0) {
                int n = atoi(buf + 7) & 7;
                g_led[n] = !g_led[n]; vhal_gpio_write((uint8_t)n, g_led[n]); puts("OK");
            } else if (strcmp(buf, "status") == 0) {
                char s[9];
                for (int i = 0; i < 8; i++) s[i] = g_led[i] ? '1' : '0';
                s[8] = '\0';
                printf("LEDS=%s\n", s);
            }
        }
        vhal_delay_ms(5);
    }
}
