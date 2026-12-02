/*
 * 02_traffic_fsm.c — Máy trạng thái (FSM) đèn giao thông 3 màu + log UART.
 *
 *   LED0 = ĐỎ, LED1 = VÀNG, LED2 = XANH, LED3 = đèn "đi bộ" (sáng khi ĐỎ)
 *   BTN0 = nút xin qua đường: khi đang XANH, rút ngắn pha xanh
 *          (nhưng vẫn giữ tối thiểu MIN_GREEN_MS).
 *
 * FSM dạng bảng: mỗi trạng thái có thời lượng, đèn tương ứng và trạng thái kế.
 * Vòng lặp không chặn: dùng vhal_millis() đo thời gian ở trạng thái hiện tại.
 */
#include <stdio.h>
#include "vhal.h"

#define PIN_RED     0
#define PIN_YELLOW  1
#define PIN_GREEN   2
#define PIN_WALK    3
#define BTN_PED     0

#define MIN_GREEN_MS  1500u
#define POLL_MS       10u

typedef enum {
    ST_RED = 0,
    ST_GREEN,
    ST_YELLOW,
    ST_COUNT
} light_state_t;

typedef struct {
    const char   *name;
    uint32_t      duration_ms;
    uint8_t       red, yellow, green;
    light_state_t next;
} state_def_t;

static const state_def_t k_states[ST_COUNT] = {
    [ST_RED]    = { "RED",    5000u, 1, 0, 0, ST_GREEN  },
    [ST_GREEN]  = { "GREEN",  6000u, 0, 0, 1, ST_YELLOW },
    [ST_YELLOW] = { "YELLOW", 1500u, 0, 1, 0, ST_RED    },
};

static light_state_t g_state;
static uint32_t      g_entered_at;
static uint8_t       g_ped_request;

static void log_line(const char *text)
{
    char buf[96];
    snprintf(buf, sizeof buf, "[%7lu ms] %s\n", (unsigned long)vhal_millis(), text);
    vhal_uart_print(buf);
}

static void enter_state(light_state_t s, const char *reason)
{
    const state_def_t *d = &k_states[s];
    char buf[80];

    g_state = s;
    g_entered_at = vhal_millis();

    vhal_gpio_write(PIN_RED, d->red);
    vhal_gpio_write(PIN_YELLOW, d->yellow);
    vhal_gpio_write(PIN_GREEN, d->green);
    vhal_gpio_write(PIN_WALK, s == ST_RED);

    if (s == ST_RED) {
        g_ped_request = 0;   /* người đi bộ được qua -> xóa yêu cầu */
    }
    snprintf(buf, sizeof buf, "-> %-6s (%lu ms) %s",
             d->name, (unsigned long)d->duration_ms, reason);
    log_line(buf);
}

int main(void)
{
    uint8_t btn_prev = 0;

    vhal_init();
    vhal_uart_print("02_traffic_fsm: RED -> GREEN -> YELLOW -> RED. BTN0 = xin qua duong\n");
    enter_state(ST_RED, "[boot]");

    for (;;) {
        uint32_t now = vhal_millis();
        uint32_t elapsed = now - g_entered_at;
        uint8_t  btn = vhal_button_read(BTN_PED);

        /* Bắt cạnh nhấn (đã poll mỗi 10 ms nên đủ lọc dội cho demo) */
        if (btn && !btn_prev) {
            if (g_state == ST_RED) {
                log_line("pedestrian: dang do, cu di");
            } else if (!g_ped_request) {
                g_ped_request = 1;
                log_line("pedestrian request accepted");
            }
        }
        btn_prev = btn;

        if (g_state == ST_GREEN && g_ped_request && elapsed >= MIN_GREEN_MS) {
            enter_state(k_states[ST_GREEN].next, "[pedestrian]");
        } else if (elapsed >= k_states[g_state].duration_ms) {
            enter_state(k_states[g_state].next, "[timeout]");
        }

        vhal_delay_ms(POLL_MS);
    }
}
