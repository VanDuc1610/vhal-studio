/* Lời giải tham chiếu — Lab 04 (ESP32 · ESP-IDF)
 * LED0..LED7 = GPIO 2, 4, 5, 18, 19, 23, 25, 26. UART0 (uart_read_bytes). */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/uart.h"

static const gpio_num_t LED_GPIO[8] = {
    GPIO_NUM_2, GPIO_NUM_4, GPIO_NUM_5, GPIO_NUM_18, GPIO_NUM_19, GPIO_NUM_23, GPIO_NUM_25, GPIO_NUM_26
};

/* BEGIN SOLUTION: Trạng thái 8 LED và hàm xử lý một dòng lệnh. */
static int s_led[8];

static void handle(const char *line)
{
    char cmd[16], extra;
    int n;
    if (strcmp(line, "status") == 0) {
        char s[9];
        for (n = 0; n < 8; n++) s[n] = s_led[n] ? '1' : '0';
        s[8] = '\0';
        printf("LEDS=%s\n", s);
        return;
    }
    if (sscanf(line, "%15s %d %c", cmd, &n, &extra) == 2 && n >= 0 && n < 8) {
        int ok = 1;
        if (strcmp(cmd, "on") == 0)          s_led[n] = 1;
        else if (strcmp(cmd, "off") == 0)    s_led[n] = 0;
        else if (strcmp(cmd, "toggle") == 0) s_led[n] = !s_led[n];
        else ok = 0;
        if (ok) {
            gpio_set_level(LED_GPIO[n], s_led[n]);
            printf("OK\n");
            return;
        }
    }
    printf("ERR\n");
}
/* END SOLUTION */

void app_main(void)
{
    uint64_t mask = 0;
    for (int i = 0; i < 8; i++) mask |= 1ULL << LED_GPIO[i];
    gpio_config_t out = { .pin_bit_mask = mask, .mode = GPIO_MODE_OUTPUT };
    ESP_ERROR_CHECK(gpio_config(&out));
    for (int i = 0; i < 8; i++) gpio_set_level(LED_GPIO[i], 0);
    ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0));

    /* BEGIN SOLUTION: Đọc UART0 từng byte (chờ tối đa 10 ms), gom dòng, xử lý khi gặp '\n'. */
    char line[64];
    size_t len = 0;
    while (1) {
        uint8_t c;
        if (uart_read_bytes(UART_NUM_0, &c, 1, pdMS_TO_TICKS(10)) != 1) continue;
        if (c == '\r') continue;
        if (c == '\n') {
            line[len] = '\0';
            if (len > 0) handle(line);
            len = 0;
        } else if (len < sizeof line - 1) {
            line[len++] = (char)c;
        }
    }
    /* END SOLUTION */
}
