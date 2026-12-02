/* Lời giải tham chiếu — Lab 04 (board generic) */
#include <stdio.h>
#include <string.h>
#include "vhal.h"

/* BEGIN SOLUTION: Trạng thái 8 LED và hàm xử lý một dòng lệnh. */
static uint8_t g_led[8];

static void set_led(int i, int on)
{
    g_led[i] = (uint8_t)(on != 0);
    vhal_gpio_write((uint8_t)i, g_led[i]);
}

static void handle(const char *line)
{
    char cmd[16], extra;
    int n;
    if (strcmp(line, "status") == 0) {
        char s[9];
        for (n = 0; n < 8; n++) s[n] = g_led[n] ? '1' : '0';
        s[8] = '\0';
        printf("LEDS=%s\n", s);
        return;
    }
    if (sscanf(line, "%15s %d %c", cmd, &n, &extra) == 2 && n >= 0 && n < 8) {
        if (strcmp(cmd, "on") == 0)     { set_led(n, 1);         puts("OK"); return; }
        if (strcmp(cmd, "off") == 0)    { set_led(n, 0);         puts("OK"); return; }
        if (strcmp(cmd, "toggle") == 0) { set_led(n, !g_led[n]); puts("OK"); return; }
    }
    puts("ERR");
}
/* END SOLUTION */

int main(void)
{
    vhal_init();

    /* BEGIN SOLUTION: Gom ký tự UART thành dòng (bỏ '\r'), xử lý khi gặp '\n'. */
    char line[64];
    size_t len = 0;
    for (;;) {
        while (vhal_uart_available() > 0) {
            char c = (char)vhal_uart_read();
            if (c == '\r') continue;
            if (c == '\n') {
                line[len] = '\0';
                if (len > 0) handle(line);
                len = 0;
            } else if (len < sizeof line - 1) {
                line[len++] = c;
            }
        }
        vhal_delay_ms(5);
    }
    /* END SOLUTION */
}
