/*
 * 01_blink_button.c — GPIO output + đọc nút nhấn có chống dội (debounce).
 *
 *   BTN0 : nhấn để ĐẢO trạng thái LED0 (toggle, bắt cạnh nhấn sau debounce)
 *   BTN1 : giữ để bật LED2, nhả là tắt (theo mức, có debounce)
 *   LED1 : nhịp tim — tự nhấp nháy mỗi 500 ms, không dùng delay chặn
 *
 * Ý tưởng debounce: nút cơ khí "dội" nhiều lần trong vài ms khi nhấn. Ta chỉ
 * chấp nhận trạng thái mới khi tín hiệu thô giữ nguyên đủ DEBOUNCE_MS.
 */
#include <stdio.h>
#include "vhal.h"

#define LED_TOGGLE      0
#define LED_HEARTBEAT   1
#define LED_HOLD        2

#define BTN_TOGGLE      0
#define BTN_HOLD        1

#define DEBOUNCE_MS     30u
#define HEARTBEAT_MS    500u
#define POLL_MS         5u

typedef struct {
    uint8_t  id;
    uint8_t  stable;        /* trạng thái đã lọc */
    uint8_t  last_raw;      /* lần đọc thô gần nhất */
    uint32_t last_change;   /* thời điểm tín hiệu thô đổi lần cuối */
} debouncer_t;

/* Trả về +1 khi vừa nhấn, -1 khi vừa nhả, 0 nếu không có gì mới. */
static int debounce_update(debouncer_t *d, uint32_t now)
{
    uint8_t raw = vhal_button_read(d->id);
    if (raw != d->last_raw) {
        d->last_raw = raw;
        d->last_change = now;
    }
    if (raw != d->stable && (uint32_t)(now - d->last_change) >= DEBOUNCE_MS) {
        d->stable = raw;
        return raw ? 1 : -1;
    }
    return 0;
}

int main(void)
{
    debouncer_t btn_toggle = { BTN_TOGGLE, 0, 0, 0 };
    debouncer_t btn_hold   = { BTN_HOLD, 0, 0, 0 };
    uint8_t  led_state = 0;
    uint8_t  beat = 0;
    uint32_t press_count = 0;
    uint32_t last_beat;
    char msg[64];

    vhal_init();
    vhal_uart_print("01_blink_button: BTN0 = toggle LED0, giu BTN1 = LED2, LED1 = heartbeat\n");

    vhal_gpio_write(LED_TOGGLE, 0);
    vhal_gpio_write(LED_HEARTBEAT, 0);
    vhal_gpio_write(LED_HOLD, 0);
    last_beat = vhal_millis();

    for (;;) {
        uint32_t now = vhal_millis();
        int ev;

        /* BTN0: đảo LED0 ở cạnh nhấn */
        ev = debounce_update(&btn_toggle, now);
        if (ev == 1) {
            led_state = (uint8_t)!led_state;
            press_count++;
            vhal_gpio_write(LED_TOGGLE, led_state);
            snprintf(msg, sizeof msg, "BTN0 press #%lu -> LED0 %s\n",
                     (unsigned long)press_count, led_state ? "ON" : "OFF");
            vhal_uart_print(msg);
        }

        /* BTN1: LED2 theo mức */
        ev = debounce_update(&btn_hold, now);
        if (ev != 0) {
            vhal_gpio_write(LED_HOLD, ev == 1);
            vhal_uart_print(ev == 1 ? "BTN1 held -> LED2 ON\n" : "BTN1 released -> LED2 OFF\n");
        }

        /* Heartbeat không chặn */
        if ((uint32_t)(now - last_beat) >= HEARTBEAT_MS) {
            last_beat += HEARTBEAT_MS;
            beat = (uint8_t)!beat;
            vhal_gpio_write(LED_HEARTBEAT, beat);
        }

        vhal_delay_ms(POLL_MS);
    }
}
