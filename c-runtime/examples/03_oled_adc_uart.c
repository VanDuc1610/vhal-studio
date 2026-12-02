/*
 * 03_oled_adc_uart.c — ADC + OLED 128x64 + lệnh UART.
 *
 *   ADC0 : biến trở chính -> hiển thị giá trị, %, điện áp và thanh progress
 *   ADC1 : biến trở phụ   -> độ sáng LED0 qua PWM (0..255)
 *   UART : gõ lệnh (kết thúc bằng Enter):
 *            help            liệt kê lệnh
 *            status          in giá trị hiện tại
 *            hold | run      đóng băng / tiếp tục cập nhật màn hình
 *            led on|off      bật/tắt LED1
 *            msg <text>      hiển thị dòng chữ ở cuối màn hình
 */
#include <stdio.h>
#include <string.h>
#include "vhal.h"

#define PWM_PIN         0
#define LED_PIN         1
#define REFRESH_MS      50u
#define VREF_MV         3300u

#define BAR_X           4
#define BAR_Y           38
#define BAR_W           120
#define BAR_H           10

#define CMD_MAX         48

static char    g_cmd[CMD_MAX];
static size_t  g_cmd_len;
static int     g_cmd_overflow;
static uint8_t g_hold;
static char    g_footer[22] = "UART: help";

/* ---- Vẽ hình cơ bản trên framebuffer ---------------------------------- */

static void draw_hline(int x, int y, int w)
{
    int i;
    for (i = 0; i < w; i++) vhal_oled_pixel((uint8_t)(x + i), (uint8_t)y, 1);
}

static void draw_rect(int x, int y, int w, int h)
{
    int i;
    draw_hline(x, y, w);
    draw_hline(x, y + h - 1, w);
    for (i = 0; i < h; i++) {
        vhal_oled_pixel((uint8_t)x, (uint8_t)(y + i), 1);
        vhal_oled_pixel((uint8_t)(x + w - 1), (uint8_t)(y + i), 1);
    }
}

static void fill_rect(int x, int y, int w, int h)
{
    int i;
    for (i = 0; i < h; i++) draw_hline(x, y + i, w);
}

/* ---- Màn hình ----------------------------------------------------------- */

static void render(uint16_t adc0, uint16_t adc1)
{
    char line[24];
    unsigned pct = (unsigned)adc0 * 100u / VHAL_ADC_MAX;
    unsigned mv  = (unsigned)adc0 * VREF_MV / VHAL_ADC_MAX;
    int fill     = (int)((unsigned long)adc0 * (BAR_W - 4) / VHAL_ADC_MAX);

    vhal_oled_clear();
    vhal_oled_text(0, 0, "VHAL ADC MONITOR");
    if (g_hold) vhal_oled_text(104, 0, "HLD");
    draw_hline(0, 9, 128);

    snprintf(line, sizeof line, "ADC0 %4u  %3u%%", (unsigned)adc0, pct);
    vhal_oled_text(0, 13, line);
    snprintf(line, sizeof line, "%u.%02u V   PWM %3u", mv / 1000u, (mv % 1000u) / 10u,
             (unsigned)(adc1 >> 4));
    vhal_oled_text(0, 24, line);

    draw_rect(BAR_X, BAR_Y, BAR_W, BAR_H);
    if (fill > 0) fill_rect(BAR_X + 2, BAR_Y + 2, fill, BAR_H - 4);

    vhal_oled_text(0, 54, g_footer);
    vhal_oled_flush();
}

/* ---- Lệnh UART ---------------------------------------------------------- */

static void print_status(void)
{
    char buf[80];
    snprintf(buf, sizeof buf, "ADC0=%u ADC1=%u mode=%s\n",
             (unsigned)vhal_adc_read(0), (unsigned)vhal_adc_read(1),
             g_hold ? "HOLD" : "RUN");
    vhal_uart_print(buf);
}

static void handle_command(char *cmd)
{
    /* bỏ khoảng trắng đầu/cuối */
    size_t n;
    while (*cmd == ' ' || *cmd == '\t') cmd++;
    n = strlen(cmd);
    while (n > 0 && (cmd[n - 1] == ' ' || cmd[n - 1] == '\t')) cmd[--n] = '\0';
    if (n == 0) return;

    if (strcmp(cmd, "help") == 0) {
        vhal_uart_print("commands: help | status | hold | run | led on | led off | msg <text>\n");
    } else if (strcmp(cmd, "status") == 0) {
        print_status();
    } else if (strcmp(cmd, "hold") == 0) {
        g_hold = 1;
        vhal_uart_print("OK display frozen\n");
    } else if (strcmp(cmd, "run") == 0) {
        g_hold = 0;
        vhal_uart_print("OK display running\n");
    } else if (strcmp(cmd, "led on") == 0) {
        vhal_gpio_write(LED_PIN, 1);
        vhal_uart_print("OK LED1 ON\n");
    } else if (strcmp(cmd, "led off") == 0) {
        vhal_gpio_write(LED_PIN, 0);
        vhal_uart_print("OK LED1 OFF\n");
    } else if (strncmp(cmd, "msg ", 4) == 0) {
        snprintf(g_footer, sizeof g_footer, "%s", cmd + 4);
        vhal_uart_print("OK message shown\n");
        g_hold = 0;
    } else {
        char buf[CMD_MAX + 40];
        snprintf(buf, sizeof buf, "ERR unknown command '%s' (try help)\n", cmd);
        vhal_uart_print(buf);
    }
}

/* Gom ký tự từ UART thành dòng lệnh ('\n' hoặc '\r' kết thúc). */
static void poll_uart(void)
{
    int c;
    while ((c = vhal_uart_read()) >= 0) {
        if (c == '\n' || c == '\r') {
            if (g_cmd_overflow) {
                vhal_uart_print("ERR command too long\n");
            } else {
                g_cmd[g_cmd_len] = '\0';
                handle_command(g_cmd);
            }
            g_cmd_len = 0;
            g_cmd_overflow = 0;
        } else if (g_cmd_len < CMD_MAX - 1) {
            g_cmd[g_cmd_len++] = (char)c;
        } else {
            g_cmd_overflow = 1;
        }
    }
}

int main(void)
{
    uint32_t last_refresh;

    vhal_init();
    vhal_uart_print("03_oled_adc_uart ready. Type 'help'.\n");
    vhal_gpio_write(LED_PIN, 0);
    render(vhal_adc_read(0), vhal_adc_read(1));
    last_refresh = vhal_millis();

    for (;;) {
        uint32_t now = vhal_millis();
        uint16_t adc1 = vhal_adc_read(1);

        poll_uart();
        vhal_pwm_write(PWM_PIN, (uint8_t)(adc1 >> 4));   /* 12-bit -> 8-bit */

        if ((uint32_t)(now - last_refresh) >= REFRESH_MS) {
            last_refresh = now;
            if (!g_hold) {
                render(vhal_adc_read(0), adc1);   /* flush tự bỏ qua nếu khung không đổi */
            }
        }
        vhal_delay_ms(5);
    }
}
