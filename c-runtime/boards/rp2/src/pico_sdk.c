/*
 * pico_sdk.c — Cài đặt shim Pico SDK (PROJECT_SPEC 39.3) trên lớp chân / bus dùng chung
 * với ESP32 (esp32_pins.c, esp32_bus.c, esp_timer). Số GPIO = GP n.
 */
#include "rp2_sdk.h"
#include "esp32_pins.h"
#include "esp_timer.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdlib.h>
#include <string.h>

#undef printf
#undef getchar

#define NGPIO 30

#if defined(VHAL_RP2350)
#define SYS_HZ_DEFAULT 150000000u
#define SYS_HZ_MAX     150000000u
#else
#define SYS_HZ_DEFAULT 125000000u
#define SYS_HZ_MAX     133000000u
#endif

static uint32_t s_sys_hz = SYS_HZ_DEFAULT;
/* Console = Serial Monitor: UART0 (mặc định), UART1 hoặc USB (-1); runtime đặt VHAL_RP2_CONSOLE theo
 * wiring.serial / pico_enable_stdio_usb trong CMakeLists.txt (PROJECT_SPEC 39.3). */
static int s_console = 0;

/* ======================================================================= */
/* Khởi động                                                                 */
/* ======================================================================= */

static void report_clock(void)
{
    vhal_cfg_clock(s_sys_hz, s_sys_hz, s_sys_hz, s_sys_hz);
}

static void rp2_boot(void)
{
    static int done;
    if (done) return;
    done = 1;
    vhal_init();
    esp32_pins_init();
    {
        const char *c = getenv("VHAL_RP2_CONSOLE");
        if (c && strcmp(c, "UART1") == 0) s_console = 1;
        else if (c && strcmp(c, "USB") == 0) s_console = -1;
    }
#if defined(ARDUINO)
    s_console = -1;           /* Arduino: Serial = USB; main() của core Arduino báo clock 133/150 MHz */
    s_sys_hz = SYS_HZ_MAX;
#else
    report_clock();
#endif
}

__attribute__((constructor)) static void rp2_boot_ctor(void) { rp2_boot(); }

static void warn_rp2(const char *key, const char *msg)
{
    vhal_warn_once(key, "%s", msg);
}

/* ======================================================================= */
/* Thời gian                                                                 */
/* ======================================================================= */

void sleep_ms(uint32_t ms) { vhal_delay_ms(ms); }

void sleep_us(uint64_t us)
{
    while (us >= 1000000u) { vhal_delay_ms(1000); us -= 1000000u; }
    if (us >= 1000u) { vhal_delay_ms((uint32_t)(us / 1000u)); us %= 1000u; }
    if (us) vhal_delay_us((uint32_t)us);
}

void busy_wait_us_32(uint32_t us) { sleep_us(us); }
void busy_wait_us(uint64_t us) { sleep_us(us); }
void busy_wait_ms(uint32_t ms) { vhal_delay_ms(ms); }
uint64_t time_us_64(void) { vhal_api_cost(); return vhal_micros64(); }
uint32_t time_us_32(void) { return (uint32_t)time_us_64(); }
absolute_time_t get_absolute_time(void) { return time_us_64(); }
absolute_time_t make_timeout_time_us(uint64_t us) { return time_us_64() + us; }
absolute_time_t make_timeout_time_ms(uint32_t ms) { return time_us_64() + (uint64_t)ms * 1000u; }
bool time_reached(absolute_time_t t) { return time_us_64() >= t; }

void sleep_until(absolute_time_t t)
{
    uint64_t now = time_us_64();
    if (t > now) sleep_us(t - now);
}

/* ---- repeating timer / alarm qua esp_timer ------------------------------ */

static void rt_fire(void *arg)
{
    repeating_timer_t *rt = (repeating_timer_t *)arg;
    if (rt->callback && !rt->callback(rt)) {
        esp_timer_stop((esp_timer_handle_t)rt->impl);
    }
}

bool add_repeating_timer_us(int64_t delay_us, repeating_timer_callback_t cb, void *user_data, repeating_timer_t *out)
{
    esp_timer_create_args_t a;
    esp_timer_handle_t h = NULL;
    uint64_t period = (uint64_t)(delay_us < 0 ? -delay_us : delay_us);
    rp2_boot();
    if (out == NULL || cb == NULL) return false;
    if (period == 0) period = 1;
    memset(out, 0, sizeof *out);
    out->delay_us = delay_us;
    out->callback = cb;
    out->user_data = user_data;
    memset(&a, 0, sizeof a);
    a.callback = rt_fire;
    a.arg = out;
    a.name = "repeating_timer";
    if (esp_timer_create(&a, &h) != 0) return false;
    out->impl = h;
    out->alarm_id = 1;
    return esp_timer_start_periodic(h, period) == 0;
}

bool add_repeating_timer_ms(int32_t delay_ms, repeating_timer_callback_t cb, void *user_data, repeating_timer_t *out)
{
    return add_repeating_timer_us((int64_t)delay_ms * 1000, cb, user_data, out);
}

bool cancel_repeating_timer(repeating_timer_t *rt)
{
    if (rt == NULL || rt->impl == NULL) return false;
    esp_timer_stop((esp_timer_handle_t)rt->impl);
    esp_timer_delete((esp_timer_handle_t)rt->impl);
    rt->impl = NULL;
    return true;
}

#define MAX_ALARMS 32
static struct alarm_slot {
    int used;
    alarm_callback_t cb;
    void *user;
    esp_timer_handle_t h;
} s_alarm[MAX_ALARMS];

static void alarm_fire(void *arg)
{
    int idx = (int)(intptr_t)arg;
    struct alarm_slot *a = &s_alarm[idx];
    int64_t again;
    if (!a->used || a->cb == NULL) return;
    again = a->cb((alarm_id_t)(idx + 1), a->user);
    if (again != 0 && a->used) {
        esp_timer_start_once(a->h, (uint64_t)(again < 0 ? -again : again));
    } else {
        a->used = 0;
    }
}

alarm_id_t add_alarm_in_us(uint64_t us, alarm_callback_t cb, void *user_data, bool fire_if_past)
{
    int i;
    (void)fire_if_past;
    rp2_boot();
    if (cb == NULL) return PICO_ERROR_INVALID_ARG;
    for (i = 0; i < MAX_ALARMS; i++) {
        if (!s_alarm[i].used) {
            esp_timer_create_args_t a;
            memset(&a, 0, sizeof a);
            a.callback = alarm_fire;
            a.arg = (void *)(intptr_t)i;
            a.name = "alarm";
            if (s_alarm[i].h == NULL && esp_timer_create(&a, &s_alarm[i].h) != 0) return PICO_ERROR_GENERIC;
            s_alarm[i].used = 1;
            s_alarm[i].cb = cb;
            s_alarm[i].user = user_data;
            esp_timer_start_once(s_alarm[i].h, us ? us : 1);
            return (alarm_id_t)(i + 1);
        }
    }
    return PICO_ERROR_GENERIC;
}

alarm_id_t add_alarm_in_ms(uint32_t ms, alarm_callback_t cb, void *user_data, bool fire_if_past)
{
    return add_alarm_in_us((uint64_t)ms * 1000u, cb, user_data, fire_if_past);
}

alarm_id_t add_alarm_at(absolute_time_t t, alarm_callback_t cb, void *user_data, bool fire_if_past)
{
    uint64_t now = time_us_64();
    return add_alarm_in_us(t > now ? t - now : 0, cb, user_data, fire_if_past);
}

bool cancel_alarm(alarm_id_t id)
{
    int i = (int)id - 1;
    if (i < 0 || i >= MAX_ALARMS || !s_alarm[i].used) return false;
    esp_timer_stop(s_alarm[i].h);
    s_alarm[i].used = 0;
    return true;
}

/* ======================================================================= */
/* GPIO                                                                      */
/* ======================================================================= */

static struct {
    uint8_t func, out, up, down, inited, level;
    uint32_t irq_events;
} s_g[NGPIO];
static gpio_irq_callback_t s_irq_cb;

static int gok(uint g)
{
    rp2_boot();
    if (g >= NGPIO || !esp32_pin_exists((int)g)) {
        char key[32], msg[96];
        snprintf(key, sizeof key, "rp2:nopin:%u", g);
        snprintf(msg, sizeof msg, "GP%u khong ton tai tren Pico (GP23/GP24/GP29 la chan noi bo)", g);
        warn_rp2(key, msg);
        return 0;
    }
    return 1;
}

static void apply_cfg(uint g)
{
    esp32_pin_config((int)g, 1, s_g[g].out, s_g[g].up, s_g[g].down);
}

void gpio_set_function(uint g, gpio_function_t fn);

void gpio_init(uint g)
{
    if (!gok(g)) return;
    s_g[g].inited = 1;
    s_g[g].out = 0;
    s_g[g].level = 0;
    gpio_set_function(g, GPIO_FUNC_SIO);
    esp32_pin_write((int)g, 0);
    apply_cfg(g);
}

void gpio_deinit(uint g) { if (gok(g)) { s_g[g].func = GPIO_FUNC_NULL; esp32_pin_reset((int)g); } }

void gpio_init_mask(uint32_t mask)
{
    uint g;
    for (g = 0; g < NGPIO; g++) if (mask & (1u << g)) gpio_init(g);
}

gpio_function_t gpio_get_function(uint g) { return g < NGPIO ? (gpio_function_t)s_g[g].func : GPIO_FUNC_NULL; }

void gpio_set_dir(uint g, bool out)
{
    if (!gok(g)) return;
    if (!s_g[g].inited && s_g[g].func != GPIO_FUNC_SIO) {
        char key[32], msg[128];
        snprintf(key, sizeof key, "rp2:noinit:%u", g);
        snprintf(msg, sizeof msg, "GP%u: goi gpio_set_dir truoc gpio_init (tren Pico that chan chua o che do SIO)", g);
        warn_rp2(key, msg);
    }
    s_g[g].out = out ? 1 : 0;
    apply_cfg(g);
}

bool gpio_get_dir(uint g) { return g < NGPIO && s_g[g].out; }
bool gpio_is_dir_out(uint g) { return gpio_get_dir(g); }

void gpio_put(uint g, bool v)
{
    if (!gok(g)) return;
    s_g[g].level = v ? 1 : 0;
    esp32_pin_write((int)g, v ? 1 : 0);
}

bool gpio_get(uint g)
{
    if (!gok(g)) return false;
    return esp32_pin_read((int)g) != 0;
}

bool gpio_get_out_level(uint g) { return g < NGPIO && s_g[g].level; }

void gpio_set_mask(uint32_t m) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_put(g, 1); }
void gpio_clr_mask(uint32_t m) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_put(g, 0); }
void gpio_xor_mask(uint32_t m) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_put(g, !s_g[g].level); }
void gpio_put_masked(uint32_t m, uint32_t v) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_put(g, (v >> g) & 1u); }
void gpio_put_all(uint32_t v) { gpio_put_masked(0x3FFFFFFFu & ~((1u << 23) | (1u << 24) | (1u << 29)), v); }
void gpio_set_dir_out_masked(uint32_t m) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_set_dir(g, true); }
void gpio_set_dir_in_masked(uint32_t m) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_set_dir(g, false); }
void gpio_set_dir_masked(uint32_t m, uint32_t v) { uint g; for (g = 0; g < NGPIO; g++) if (m & (1u << g)) gpio_set_dir(g, (v >> g) & 1u); }

uint32_t gpio_get_all(void)
{
    uint32_t v = 0;
    uint g;
    for (g = 0; g < NGPIO; g++) if (s_g[g].inited && gpio_get(g)) v |= 1u << g;
    return v;
}

void gpio_set_pulls(uint g, bool up, bool down)
{
    if (!gok(g)) return;
    s_g[g].up = up ? 1 : 0;
    s_g[g].down = down ? 1 : 0;
    apply_cfg(g);
}
void gpio_pull_up(uint g) { gpio_set_pulls(g, true, false); }
void gpio_pull_down(uint g) { gpio_set_pulls(g, false, true); }
void gpio_disable_pulls(uint g) { gpio_set_pulls(g, false, false); }
bool gpio_is_pulled_up(uint g) { return g < NGPIO && s_g[g].up; }
bool gpio_is_pulled_down(uint g) { return g < NGPIO && s_g[g].down; }

static void irq_tramp(void *arg)
{
    uint g = (uint)(uintptr_t)arg;
    uint32_t ev = s_g[g].irq_events, got;
    int level;
    if (s_irq_cb == NULL) return;
    level = esp32_pin_read((int)g);
    if ((ev & (GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL)) == (GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL))
        got = level ? GPIO_IRQ_EDGE_RISE : GPIO_IRQ_EDGE_FALL;
    else
        got = ev & (GPIO_IRQ_EDGE_RISE | GPIO_IRQ_EDGE_FALL | GPIO_IRQ_LEVEL_LOW | GPIO_IRQ_LEVEL_HIGH);
    s_irq_cb(g, got);
}

void gpio_set_irq_enabled(uint g, uint32_t events, bool enabled)
{
    int type = ESP32_EDGE_NONE;
    if (!gok(g)) return;
    if (enabled) s_g[g].irq_events |= events; else s_g[g].irq_events &= ~events;
    events = s_g[g].irq_events;
    if ((events & GPIO_IRQ_EDGE_RISE) && (events & GPIO_IRQ_EDGE_FALL)) type = ESP32_EDGE_ANY;
    else if (events & GPIO_IRQ_EDGE_RISE) type = ESP32_EDGE_RISING;
    else if (events & GPIO_IRQ_EDGE_FALL) type = ESP32_EDGE_FALLING;
    else if (events & GPIO_IRQ_LEVEL_LOW) type = ESP32_LEVEL_LOW;
    else if (events & GPIO_IRQ_LEVEL_HIGH) type = ESP32_LEVEL_HIGH;
    esp32_pin_set_isr((int)g, type, type == ESP32_EDGE_NONE ? NULL : irq_tramp, (void *)(uintptr_t)g);
}

void gpio_set_irq_callback(gpio_irq_callback_t cb) { s_irq_cb = cb; }

void gpio_set_irq_enabled_with_callback(uint g, uint32_t events, bool enabled, gpio_irq_callback_t cb)
{
    if (cb) s_irq_cb = cb;
    gpio_set_irq_enabled(g, events, enabled);
}

void gpio_acknowledge_irq(uint g, uint32_t events) { (void)g; (void)events; }
void irq_set_enabled(uint num, bool enabled) { (void)num; (void)enabled; }
uint32_t save_and_disable_interrupts(void) { esp32_isr_lock(); return 1; }
void restore_interrupts(uint32_t status) { (void)status; esp32_isr_unlock(); }

/* ======================================================================= */
/* PWM: chân n -> slice (n >> 1) & 7, kênh n & 1 (GP0..29 cả RP2040 và RP2350A) */
/* ======================================================================= */

static struct {
    uint16_t top, level[2];
    float div;
    uint8_t enabled, phase;
} s_pwm[12];
static int s_pwm_inited;

static void pwm_defaults(void)
{
    int i;
    if (s_pwm_inited) return;
    for (i = 0; i < 12; i++) { s_pwm[i].top = 0xFFFFu; s_pwm[i].div = 1.0f; }
    s_pwm_inited = 1;
}

uint pwm_gpio_to_slice_num(uint g) { return (g >> 1u) & 7u; }
uint pwm_gpio_to_channel(uint g) { return g & 1u; }

static void pwm_apply_gpio(uint g)
{
    uint sl = pwm_gpio_to_slice_num(g), ch = pwm_gpio_to_channel(g);
    uint32_t span = (uint32_t)s_pwm[sl].top + 1u;
    double hz = (double)s_sys_hz / ((double)s_pwm[sl].div * (double)span * (s_pwm[sl].phase ? 2.0 : 1.0));
    uint32_t lvl = s_pwm[sl].level[ch];
    if (lvl > span) lvl = span;
    esp32_pin_pwm_freq((int)g, (uint32_t)(hz + 0.5));     /* + pwm_cfg H2 (PWMn, kênh A/B) */
    esp32_pin_pwm((int)g, s_pwm[sl].enabled ? lvl : 0u, span);
}

static void pwm_apply_slice(uint sl)
{
    uint g;
    for (g = 0; g < NGPIO; g++)
        if (s_g[g].func == GPIO_FUNC_PWM && pwm_gpio_to_slice_num(g) == sl) pwm_apply_gpio(g);
}

pwm_config pwm_get_default_config(void)
{
    pwm_config c;
    c.csr = 0;
    c.div = 16u;      /* 1.0 dạng 8.4 */
    c.top = 0xFFFFu;
    return c;
}
void pwm_config_set_clkdiv(pwm_config *c, float div) { c->div = (uint32_t)(div * 16.0f); }
void pwm_config_set_clkdiv_int(pwm_config *c, uint div) { c->div = div << 4; }
void pwm_config_set_clkdiv_int_frac(pwm_config *c, uint8_t i, uint8_t f) { c->div = ((uint32_t)i << 4) | (f & 15u); }
void pwm_config_set_wrap(pwm_config *c, uint16_t wrap) { c->top = wrap; }
void pwm_config_set_phase_correct(pwm_config *c, bool p) { c->csr = (c->csr & ~2u) | (p ? 2u : 0u); }
void pwm_config_set_clkdiv_mode(pwm_config *c, enum pwm_clkdiv_mode m) { (void)c; if (m != PWM_DIV_FREE_RUNNING) warn_rp2("rp2:pwmmode", "PWM dem xung vao (PWM_DIV_B_*) chua duoc mo phong"); }
void pwm_config_set_output_polarity(pwm_config *c, bool a, bool b) { (void)c; (void)a; (void)b; }

void pwm_init(uint sl, pwm_config *c, bool start)
{
    rp2_boot();
    pwm_defaults();
    if (sl >= NUM_PWM_SLICES || c == NULL) return;
    s_pwm[sl].top = (uint16_t)c->top;
    s_pwm[sl].div = (c->div ? (float)c->div : 16.0f) / 16.0f;
    s_pwm[sl].phase = (c->csr & 2u) ? 1 : 0;
    s_pwm[sl].level[0] = s_pwm[sl].level[1] = 0;
    s_pwm[sl].enabled = start ? 1 : 0;
    pwm_apply_slice(sl);
}

#define SLICE_OK(sl) (pwm_defaults(), (sl) < NUM_PWM_SLICES)
void pwm_set_wrap(uint sl, uint16_t w) { if (SLICE_OK(sl)) { s_pwm[sl].top = w; pwm_apply_slice(sl); } }
void pwm_set_clkdiv(uint sl, float d) { if (SLICE_OK(sl)) { s_pwm[sl].div = d < 1.0f ? 1.0f : d; pwm_apply_slice(sl); } }
void pwm_set_clkdiv_int_frac(uint sl, uint8_t i, uint8_t f) { pwm_set_clkdiv(sl, (float)i + (float)f / 16.0f); }
void pwm_set_phase_correct(uint sl, bool p) { if (SLICE_OK(sl)) { s_pwm[sl].phase = p ? 1 : 0; pwm_apply_slice(sl); } }
void pwm_set_output_polarity(uint sl, bool a, bool b) { (void)sl; (void)a; (void)b; }
void pwm_set_chan_level(uint sl, uint ch, uint16_t l) { if (SLICE_OK(sl) && ch < 2) { s_pwm[sl].level[ch] = l; pwm_apply_slice(sl); } }
void pwm_set_both_levels(uint sl, uint16_t a, uint16_t b) { if (SLICE_OK(sl)) { s_pwm[sl].level[0] = a; s_pwm[sl].level[1] = b; pwm_apply_slice(sl); } }
void pwm_set_gpio_level(uint g, uint16_t l) { if (g < NGPIO) pwm_set_chan_level(pwm_gpio_to_slice_num(g), pwm_gpio_to_channel(g), l); }
void pwm_set_enabled(uint sl, bool e) { if (SLICE_OK(sl)) { s_pwm[sl].enabled = e ? 1 : 0; pwm_apply_slice(sl); } }
void pwm_set_mask_enabled(uint32_t m) { uint sl; for (sl = 0; sl < NUM_PWM_SLICES; sl++) pwm_set_enabled(sl, (m >> sl) & 1u); }
uint16_t pwm_get_counter(uint sl) { (void)sl; return 0; }
void pwm_set_counter(uint sl, uint16_t c) { (void)sl; (void)c; }
void pwm_clear_irq(uint sl) { (void)sl; }
void pwm_set_irq_enabled(uint sl, bool e) { (void)sl; if (e) warn_rp2("rp2:pwmirq", "Ngat PWM wrap chua duoc mo phong"); }
uint32_t pwm_get_irq_status_mask(void) { return 0; }

/* ======================================================================= */
/* ADC: input 0..2 = GP26..28, 3 = GP29 (VSYS/3), 4 = cảm biến nhiệt (27 °C)  */
/* ======================================================================= */

static uint s_adc_in;
static int s_adc_inited;

void adc_init(void) { rp2_boot(); s_adc_inited = 1; }
void adc_gpio_init(uint g)
{
    if (!gok(g)) return;
    if (g < 26 || g > 29) {
        char key[32], msg[80];
        snprintf(key, sizeof key, "rp2:noadc:%u", g);
        snprintf(msg, sizeof msg, "GP%u khong phai chan ADC (chi GP26..GP28)", g);
        warn_rp2(key, msg);
        return;
    }
    s_g[g].func = GPIO_FUNC_NULL;
}
void adc_select_input(uint in) { s_adc_in = in < NUM_ADC_CHANNELS ? in : 0; }
uint adc_get_selected_input(void) { return s_adc_in; }
void adc_set_temp_sensor_enabled(bool en) { (void)en; }

uint16_t adc_read(void)
{
    rp2_boot();
    if (!s_adc_inited) warn_rp2("rp2:adcinit", "adc_read truoc adc_init()");
    vhal_api_cost();
    if (s_adc_in <= 2) return (uint16_t)esp32_pin_adc_raw12(26 + (int)s_adc_in);
    if (s_adc_in == 3) return 2068u;          /* VSYS 5 V / 3 */
    return 876u;                              /* 0,706 V = 27 °C */
}
void adc_set_round_robin(uint m) { (void)m; }
void adc_set_clkdiv(float d) { (void)d; }
void adc_run(bool r) { (void)r; }
void adc_fifo_setup(bool en, bool dreq, uint16_t th, bool err, bool shift) { (void)en; (void)dreq; (void)th; (void)err; (void)shift; }
bool adc_fifo_is_empty(void) { return false; }
uint8_t adc_fifo_get_level(void) { return 1; }
uint16_t adc_fifo_get(void) { return adc_read(); }
uint16_t adc_fifo_get_blocking(void) { return adc_read(); }
void adc_fifo_drain(void) {}

/* ======================================================================= */
/* UART: UART0 là console (Serial Monitor) + dây G2; UART1 chỉ dây           */
/* ======================================================================= */

struct uart_inst { int idx, tx, rx, enabled, linked; uint baud; char frame[4]; };
static struct uart_inst s_uart[2] = { { 0, 0, 1, 0, 0, 115200, "8N1" }, { 1, 4, 5, 0, 0, 115200, "8N1" } };
uart_inst_t *const vhal_rp2_uart0 = &s_uart[0];
uart_inst_t *const vhal_rp2_uart1 = &s_uart[1];

#define CONSOLE_UART s_console

static void uart_link_update(struct uart_inst *u)
{
    char port[8], txn[8], rxn[8];
    if (!u->enabled) return;
    snprintf(port, sizeof port, "UART%d", u->idx);
    snprintf(txn, sizeof txn, "GP%d", u->tx);
    snprintf(rxn, sizeof rxn, "GP%d", u->rx);
    u->linked = vhal_link_uart_cfg(port, txn, rxn, u->baud, u->frame);
    vhal_cfg_uart(port, txn, rxn, u->baud, u->frame);
    if (!u->linked && u->idx != CONSOLE_UART) {
        char key[24];
        snprintf(key, sizeof key, "rp2:uart:%d", u->idx);
        vhal_warn_deferred(key, "uart%d (TX GP%d / RX GP%d) khong phai console va khong co day sang board khac",
                           u->idx, u->tx, u->rx);
    }
}

uint uart_init(uart_inst_t *u, uint baud)
{
    rp2_boot();
    if (u == NULL) return 0;
    u->enabled = 1;
    u->baud = baud ? baud : 115200u;
    uart_link_update(u);
    return u->baud;
}
void uart_deinit(uart_inst_t *u) { if (u) u->enabled = 0; }
uint uart_set_baudrate(uart_inst_t *u, uint baud) { if (u) { u->baud = baud; uart_link_update(u); } return baud; }
void uart_set_format(uart_inst_t *u, uint db, uint sb, uart_parity_t par)
{
    if (u == NULL) return;
    u->frame[0] = (char)('0' + (db >= 5 && db <= 8 ? db : 8));
    u->frame[1] = par == UART_PARITY_EVEN ? 'E' : par == UART_PARITY_ODD ? 'O' : 'N';
    u->frame[2] = sb == 2 ? '2' : '1';
    u->frame[3] = '\0';
    uart_link_update(u);
}
void uart_set_hw_flow(uart_inst_t *u, bool c, bool r) { (void)u; (void)c; (void)r; }
void uart_set_fifo_enabled(uart_inst_t *u, bool e) { (void)u; (void)e; }
void uart_set_translate_crlf(uart_inst_t *u, bool t) { (void)u; (void)t; }
void uart_set_irq_enables(uart_inst_t *u, bool rx, bool tx) { (void)u; (void)tx; if (rx) warn_rp2("rp2:uartirq", "Ngat UART RX chua duoc mo phong: hay doc bang uart_is_readable() trong vong lap"); }
uint uart_get_index(uart_inst_t *u) { return u ? (uint)u->idx : 0; }
bool uart_is_enabled(uart_inst_t *u) { return u && u->enabled; }
bool uart_is_writable(uart_inst_t *u) { (void)u; return true; }

static int uart_getc_raw(struct uart_inst *u)
{
    char port[8];
    if (u->idx == CONSOLE_UART) {
        int c = vhal_uart_read();
        if (c >= 0) return c;
    }
    if (!u->linked) return -1;
    snprintf(port, sizeof port, "UART%d", u->idx);
    return vhal_link_uart_getc(port);
}

static int uart_peek_avail(struct uart_inst *u)
{
    char port[8];
    if (u->idx == CONSOLE_UART && vhal_uart_available() > 0) return 1;
    if (!u->linked) return 0;
    snprintf(port, sizeof port, "UART%d", u->idx);
    return vhal_link_uart_avail(port) > 0;
}

bool uart_is_readable(uart_inst_t *u) { vhal_api_cost(); return u && uart_peek_avail(u); }

bool uart_is_readable_within_us(uart_inst_t *u, uint32_t us)
{
    uint64_t end = time_us_64() + us;
    while (!uart_is_readable(u)) {
        if (time_us_64() >= end) return false;
        vhal_delay_ms(1);
    }
    return true;
}

void uart_tx_wait_blocking(uart_inst_t *u) { (void)u; }
void uart_default_tx_wait_blocking(void) {}

void uart_write_blocking(uart_inst_t *u, const uint8_t *src, size_t len)
{
    char port[8];
    if (u == NULL || src == NULL) return;
    if (!u->enabled) {
        char key[24];
        snprintf(key, sizeof key, "rp2:uartoff:%d", u->idx);
        vhal_warn_once(key, "uart%d chua uart_init(): byte gui di bi bo qua", u->idx);
        return;
    }
    if (u->idx == CONSOLE_UART) vhal_uart_write(src, len);
    if (u->linked) {
        snprintf(port, sizeof port, "UART%d", u->idx);
        vhal_link_uart_tx(port, src, len);
    }
}

void uart_read_blocking(uart_inst_t *u, uint8_t *dst, size_t len)
{
    size_t i = 0;
    if (u == NULL || dst == NULL) return;
    while (i < len) {
        int c = uart_getc_raw(u);
        if (c >= 0) { dst[i++] = (uint8_t)c; continue; }
        vhal_delay_ms(1);
    }
}

void uart_putc_raw(uart_inst_t *u, char c) { uart_write_blocking(u, (const uint8_t *)&c, 1); }
void uart_putc(uart_inst_t *u, char c) { uart_putc_raw(u, c); }
void uart_puts(uart_inst_t *u, const char *s) { if (s) uart_write_blocking(u, (const uint8_t *)s, strlen(s)); }
char uart_getc(uart_inst_t *u) { uint8_t c = 0; uart_read_blocking(u, &c, 1); return (char)c; }

/* ---- stdio ------------------------------------------------------------- */

bool stdio_init_all(void)
{
    rp2_boot();
    if (CONSOLE_UART >= 0) uart_init(&s_uart[CONSOLE_UART], 115200);
    return true;
}
bool stdio_uart_init(void) { return stdio_init_all(); }
void stdio_uart_init_full(void *u, uint baud, int tx, int rx)
{
    struct uart_inst *x = (struct uart_inst *)u;
    if (x == NULL) return;
    if (tx >= 0) x->tx = tx;
    if (rx >= 0) x->rx = rx;
    uart_init(x, baud);
}
bool stdio_usb_init(void) { rp2_boot(); return true; }
bool stdio_usb_connected(void) { return true; }
void stdio_flush(void) {}
void stdio_set_translate_crlf(void *d, bool t) { (void)d; (void)t; }

int getchar_timeout_us(uint32_t us)
{
    uint64_t end = time_us_64() + us;
    rp2_boot();
    for (;;) {
        int c = vhal_uart_read();
        if (c >= 0) return c;
        if (time_us_64() >= end) return PICO_ERROR_TIMEOUT;
        vhal_delay_ms(1);
    }
}

int vhal_rp2_getchar(void)
{
    for (;;) {
        int c = vhal_uart_read();
        if (c >= 0) return c;
        vhal_delay_ms(1);
    }
}

/* ======================================================================= */
/* I2C: chân chẵn SDA / lẻ SCL; bus = (n >> 1) & 1                          */
/* ======================================================================= */

struct i2c_inst { int idx, sda, scl, inited, cfg_done; uint baud; };
static struct i2c_inst s_i2c[2] = { { 0, -1, -1, 0, 0, 100000 }, { 1, -1, -1, 0, 0, 100000 } };
i2c_inst_t *const vhal_rp2_i2c0 = &s_i2c[0];
i2c_inst_t *const vhal_rp2_i2c1 = &s_i2c[1];

static void i2c_cfg_maybe(struct i2c_inst *b)
{
    if (b->inited && !b->cfg_done && b->sda >= 0 && b->scl >= 0) {
        b->cfg_done = 1;
        esp32_i2c_cfg(b->idx, b->sda, b->scl, b->baud, -1);
    }
}

uint i2c_init(i2c_inst_t *b, uint baud)
{
    rp2_boot();
    if (b == NULL) return 0;
    b->inited = 1;
    b->baud = baud ? baud : 100000u;
    b->cfg_done = 0;
    i2c_cfg_maybe(b);
    return b->baud;
}
void i2c_deinit(i2c_inst_t *b) { if (b) b->inited = 0; }
uint i2c_set_baudrate(i2c_inst_t *b, uint baud) { if (b) b->baud = baud; return baud; }
void i2c_set_slave_mode(i2c_inst_t *b, bool slave, uint8_t addr)
{
    (void)b; (void)addr;
    if (slave) warn_rp2("rp2:i2cslave", "I2C slave tren Pico SDK chua duoc mo phong o M4");
}
uint i2c_get_index(i2c_inst_t *b) { return b ? (uint)b->idx : 0; }
size_t i2c_get_write_available(i2c_inst_t *b) { (void)b; return 16; }
size_t i2c_get_read_available(i2c_inst_t *b) { (void)b; return 0; }

static int i2c_xfer(struct i2c_inst *b, uint8_t addr, const uint8_t *w, size_t wl, uint8_t *r, size_t rl)
{
    int lok;
    if (b == NULL) return PICO_ERROR_INVALID_ARG;
    rp2_boot();
    if (!b->inited) {
        char key[24];
        snprintf(key, sizeof key, "rp2:i2cinit:%d", b->idx);
        vhal_warn_once(key, "i2c%d chua i2c_init(): giao dich bi tu choi", b->idx);
        return PICO_ERROR_GENERIC;
    }
    if (b->sda < 0 || b->scl < 0) {
        char key[24];
        snprintf(key, sizeof key, "rp2:i2cpins:%d", b->idx);
        vhal_warn_once(key, "i2c%d chua gan chan: goi gpio_set_function(SDA/SCL, GPIO_FUNC_I2C)", b->idx);
        return PICO_ERROR_GENERIC;
    }
    i2c_cfg_maybe(b);
    if (!esp32_i2c_route(b->idx, b->sda, b->scl, &lok)) return PICO_ERROR_GENERIC;
    if (vhal_i2c_bus_xfer(esp32_i2c_port(b->idx), lok, addr, w, wl, r, rl) != 0) return PICO_ERROR_GENERIC;
    return (int)(rl ? rl : wl);
}

int i2c_write_blocking(i2c_inst_t *b, uint8_t a, const uint8_t *s, size_t n, bool nostop) { (void)nostop; return i2c_xfer(b, a, s, n, NULL, 0); }
int i2c_read_blocking(i2c_inst_t *b, uint8_t a, uint8_t *d, size_t n, bool nostop) { (void)nostop; return i2c_xfer(b, a, NULL, 0, d, n); }
int i2c_write_timeout_us(i2c_inst_t *b, uint8_t a, const uint8_t *s, size_t n, bool ns, uint t) { (void)t; return i2c_write_blocking(b, a, s, n, ns); }
int i2c_read_timeout_us(i2c_inst_t *b, uint8_t a, uint8_t *d, size_t n, bool ns, uint t) { (void)t; return i2c_read_blocking(b, a, d, n, ns); }
int i2c_write_blocking_until(i2c_inst_t *b, uint8_t a, const uint8_t *s, size_t n, bool ns, absolute_time_t u) { (void)u; return i2c_write_blocking(b, a, s, n, ns); }
int i2c_read_blocking_until(i2c_inst_t *b, uint8_t a, uint8_t *d, size_t n, bool ns, absolute_time_t u) { (void)u; return i2c_read_blocking(b, a, d, n, ns); }

/* ======================================================================= */
/* SPI tối thiểu                                                             */
/* ======================================================================= */

/* P4.0 (42.4): byte tới thiết bị SPI ảo đang chọn bằng CS (gpio_put), qua vhal_spi_xfer. Bus = 0/1. */
struct spi_inst { int idx; uint baud; int mode, bits, slave; };
static struct spi_inst s_spi[2] = { { 0, 1000000, 0, 8, 0 }, { 1, 1000000, 0, 8, 0 } };
spi_inst_t *const vhal_rp2_spi0 = &s_spi[0];
spi_inst_t *const vhal_rp2_spi1 = &s_spi[1];

uint spi_set_baudrate(spi_inst_t *s, uint baud)
{
    /* thuật toán của SDK (hardware_spi): prescale chẵn 2..254, postdiv 1..256, lấy tần số <= baud gần nhất */
    uint32_t in = clock_get_hz(clk_peri), pre, post;
    if (s == NULL || baud == 0) return 0;
    for (pre = 2; pre <= 254; pre += 2) if ((uint64_t)in < (uint64_t)(pre + 2) * 256u * baud) break;
    if (pre > 254) pre = 254;
    for (post = 256; post > 1; --post) if (in / (pre * (post - 1)) > baud) break;
    s->baud = in / (pre * post);
    return s->baud;
}
uint spi_init(spi_inst_t *s, uint baud) { rp2_boot(); if (s) { s->mode = 0; s->bits = 8; s->slave = 0; } return spi_set_baudrate(s, baud); }
void spi_deinit(spi_inst_t *s) { (void)s; }
uint spi_get_baudrate(const spi_inst_t *s) { return s ? s->baud : 0; }
void spi_set_format(spi_inst_t *s, uint b, spi_cpol_t p, spi_cpha_t h, spi_order_t o)
{
    if (s == NULL) return;
    s->bits = b > 8 ? 16 : 8;
    s->mode = (p ? 2 : 0) | (h ? 1 : 0);
    if (o != SPI_MSB_FIRST)
        warn_rp2("rp2:spi_lsb", "spi_set_format: PL022 cua RP2040/RP2350 chi ho tro SPI_MSB_FIRST (SDK assert)");
}
void spi_set_slave(spi_inst_t *s, bool sl)
{
    if (s) s->slave = sl;
    if (sl) warn_rp2("spi_slave", "[spi_slave] SPI che do slave chua mo phong o P4.0 - khong truyen");
}
static int spi_go(spi_inst_t *s, const uint8_t *tx, uint8_t txfill, uint8_t *rx, size_t n)
{
    uint8_t tb[64], rb[64];
    size_t off = 0;
    if (s == NULL) return 0;
    if (s->slave) { if (rx) memset(rx, 0, n); return (int)n; }
    while (off < n) {
        size_t k, m = n - off > sizeof tb ? sizeof tb : n - off;
        for (k = 0; k < m; k++) tb[k] = tx ? tx[off + k] : txfill;
        vhal_spi_xfer(s->idx, tb, rb, m, s->mode, 0, s->baud);
        if (rx) memcpy(rx + off, rb, m);
        off += m;
    }
    return (int)n;
}
int spi_write_blocking(spi_inst_t *s, const uint8_t *src, size_t n) { return spi_go(s, src, 0, NULL, n); }
int spi_read_blocking(spi_inst_t *s, uint8_t tx, uint8_t *dst, size_t n) { return spi_go(s, NULL, tx, dst, n); }
int spi_write_read_blocking(spi_inst_t *s, const uint8_t *src, uint8_t *dst, size_t n) { return spi_go(s, src, 0, dst, n); }
int spi_write16_blocking(spi_inst_t *s, const uint16_t *src, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {                                  /* khung 16 bit: MSB trước */
        uint8_t t[2] = { (uint8_t)(src[i] >> 8), (uint8_t)src[i] };
        spi_go(s, t, 0, NULL, 2);
    }
    return (int)n;
}

/* ======================================================================= */
/* gpio_set_function: gán chân cho UART / I2C / PWM                          */
/* ======================================================================= */

void gpio_set_function(uint g, gpio_function_t fn)
{
    if (!gok(g)) return;
    s_g[g].func = (uint8_t)fn;
    if (fn == GPIO_FUNC_UART) {
        struct uart_inst *u = &s_uart[((g + 4u) >> 3) & 1u];
        if ((g & 3u) == 0u) u->tx = (int)g;
        else if ((g & 3u) == 1u) u->rx = (int)g;
        else warn_rp2("rp2:uartfn", "GPIO_FUNC_UART tren chan CTS/RTS: chua mo phong dieu khien luong");
        uart_link_update(u);
    } else if (fn == GPIO_FUNC_I2C) {
        struct i2c_inst *b = &s_i2c[(g >> 1) & 1u];
        if (g & 1u) b->scl = (int)g; else b->sda = (int)g;
        b->cfg_done = 0;
        i2c_cfg_maybe(b);
    } else if (fn == GPIO_FUNC_PWM) {
        pwm_defaults();
        pwm_apply_gpio(g);
    } else if (fn == GPIO_FUNC_PIO0 || fn == GPIO_FUNC_PIO1) {
        warn_rp2("rp2:pio", "PIO chua duoc mo phong o M4 (PROJECT_SPEC 39.1)");
    }
}

/* ======================================================================= */
/* Clock / watchdog / multicore / id                                         */
/* ======================================================================= */

bool set_sys_clock_khz(uint32_t khz, bool required)
{
    rp2_boot();
    if (khz < 12000u) {
        if (required) warn_rp2("rp2:clk", "set_sys_clock_khz: tan so duoi 12 MHz khong dat duoc");
        return false;
    }
    s_sys_hz = khz * 1000u;
    if (s_sys_hz > SYS_HZ_MAX) {
        char msg[96];
        snprintf(msg, sizeof msg, "set_sys_clock_khz(%lu): vuot toi da %lu MHz cua chip (ep xung)",
                 (unsigned long)khz, (unsigned long)(SYS_HZ_MAX / 1000000u));
        warn_rp2("rp2:clkover", msg);
    }
    report_clock();
    {
        uint g;
        for (g = 0; g < NGPIO; g++) if (s_g[g].func == GPIO_FUNC_PWM) pwm_apply_gpio(g);
    }
    return true;
}
void set_sys_clock_48mhz(void) { set_sys_clock_khz(48000u, true); }

uint32_t clock_get_hz(clock_handle_t c)
{
    switch (c) {
    case clk_sys: case clk_peri: return s_sys_hz;
    case clk_usb: case clk_adc: return 48000000u;
    case clk_ref: return 12000000u;
    case clk_rtc: return 46875u;
    default: return 0;
    }
}
uint32_t frequency_count_khz(uint src) { (void)src; return s_sys_hz / 1000u; }
bool clock_configure(clock_handle_t c, uint32_t s, uint32_t a, uint32_t sf, uint32_t f)
{
    (void)s; (void)a; (void)sf;
    if (c == clk_sys) { s_sys_hz = f; report_clock(); }
    return true;
}

void watchdog_enable(uint32_t ms, bool p) { (void)ms; (void)p; warn_rp2("rp2:wdt", "Watchdog: chua mo phong reset (watchdog_update van goi duoc)"); }
void watchdog_update(void) {}
bool watchdog_caused_reboot(void) { return false; }
bool watchdog_enable_caused_reboot(void) { return false; }

void multicore_launch_core1(void (*entry)(void))
{
    (void)entry;
    warn_rp2("rp2:core1", "multicore_launch_core1: core1 KHONG chay trong Mo phong nhanh M4 (PROJECT_SPEC 39.1) - ham core1 bi bo qua");
}
void multicore_reset_core1(void) {}
void multicore_fifo_push_blocking(uint32_t d) { (void)d; }
uint32_t multicore_fifo_pop_blocking(void) { return 0; }
bool multicore_fifo_rvalid(void) { return false; }
bool multicore_fifo_wready(void) { return true; }
void multicore_fifo_drain(void) {}
uint get_core_num(void) { return 0; }

void pico_get_unique_board_id(pico_unique_board_id_t *id)
{
    static const uint8_t v[8] = { 0xE6, 0x61, 0x41, 0x03, 0xE7, 0x5A, 0x2B, 0x2C };
    if (id) memcpy(id->id, v, 8);
}
void pico_get_unique_board_id_string(char *out, uint len)
{
    pico_unique_board_id_t id;
    uint i;
    if (out == NULL || len == 0) return;
    pico_get_unique_board_id(&id);
    out[0] = '\0';
    for (i = 0; i < 8 && (i * 2 + 2) < len; i++) snprintf(out + i * 2, len - i * 2, "%02X", id.id[i]);
}
