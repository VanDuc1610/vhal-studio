/*
 * esp_idf_drivers.c — driver ESP-IDF (GPIO, LEDC, ADC, UART) trên board ảo.
 */
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/adc.h"
#include "driver/uart.h"
#include "esp_adc/adc_oneshot.h"
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- GPIO -------------------------------------------------------------- */

static struct {
    uint8_t input, output, pullup, pulldown;
    gpio_int_type_t intr;
    uint8_t intr_enabled;
    gpio_isr_t handler;
    void *arg;
} s_gpio[ESP32_GPIO_COUNT];
static int s_isr_service;

static int valid(gpio_num_t g) { return esp32_pin_exists((int)g); }

static void apply(gpio_num_t g)
{
    esp32_pin_config((int)g, s_gpio[g].input, s_gpio[g].output, s_gpio[g].pullup, s_gpio[g].pulldown);
    if (s_isr_service && s_gpio[g].handler && s_gpio[g].intr_enabled) {
        esp32_pin_set_isr((int)g, (int)s_gpio[g].intr, s_gpio[g].handler, s_gpio[g].arg);
    } else {
        esp32_pin_set_isr((int)g, ESP32_EDGE_NONE, NULL, NULL);
    }
}

static void set_mode(gpio_num_t g, gpio_mode_t mode)
{
    s_gpio[g].input = (uint8_t)((mode & 1) != 0);
    s_gpio[g].output = (uint8_t)((mode & 2) != 0);
}

esp_err_t gpio_config(const gpio_config_t *cfg)
{
    int g;
    if (cfg == NULL || cfg->pin_bit_mask == 0 || (ESP32_GPIO_COUNT < 64 && (cfg->pin_bit_mask >> (ESP32_GPIO_COUNT % 64)) != 0)) return ESP_ERR_INVALID_ARG;
    for (g = 0; g < ESP32_GPIO_COUNT; g++) {
        if (!(cfg->pin_bit_mask & (1ULL << g))) continue;
        if (!valid((gpio_num_t)g)) return ESP_ERR_INVALID_ARG;
        if ((cfg->mode & 2) && g >= 34) {
            vhal_printf("E (%lu) gpio: GPIO%d chi la INPUT, khong the cau hinh output\n", (unsigned long)vhal_millis(), g);
            return ESP_ERR_INVALID_ARG;
        }
    }
    for (g = 0; g < ESP32_GPIO_COUNT; g++) {
        if (!(cfg->pin_bit_mask & (1ULL << g))) continue;
        set_mode((gpio_num_t)g, cfg->mode);
        s_gpio[g].pullup = (uint8_t)(cfg->pull_up_en == GPIO_PULLUP_ENABLE);
        s_gpio[g].pulldown = (uint8_t)(cfg->pull_down_en == GPIO_PULLDOWN_ENABLE);
        s_gpio[g].intr = cfg->intr_type;
        s_gpio[g].intr_enabled = (uint8_t)(cfg->intr_type != GPIO_INTR_DISABLE);
        apply((gpio_num_t)g);
    }
    return ESP_OK;
}

esp_err_t gpio_reset_pin(gpio_num_t g)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    memset(&s_gpio[g], 0, sizeof s_gpio[g]);
    s_gpio[g].pullup = 1;               /* như IDF: bật pull-up, tắt input/output */
    esp32_pin_reset((int)g);
    return ESP_OK;
}

esp_err_t gpio_set_direction(gpio_num_t g, gpio_mode_t mode)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    if ((mode & 2) && g >= 34) return ESP_ERR_INVALID_ARG;
    set_mode(g, mode);
    apply(g);
    return ESP_OK;
}

esp_err_t gpio_set_level(gpio_num_t g, uint32_t level)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    esp32_pin_write((int)g, level != 0);
    return ESP_OK;
}

int gpio_get_level(gpio_num_t g)
{
    return valid(g) ? esp32_pin_read((int)g) : 0;
}

esp_err_t gpio_set_pull_mode(gpio_num_t g, gpio_pull_mode_t pull)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    s_gpio[g].pullup = (uint8_t)(pull == GPIO_PULLUP_ONLY || pull == GPIO_PULLUP_PULLDOWN);
    s_gpio[g].pulldown = (uint8_t)(pull == GPIO_PULLDOWN_ONLY || pull == GPIO_PULLUP_PULLDOWN);
    apply(g);
    return ESP_OK;
}

esp_err_t gpio_pullup_en(gpio_num_t g)    { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].pullup = 1; apply(g); return ESP_OK; }
esp_err_t gpio_pullup_dis(gpio_num_t g)   { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].pullup = 0; apply(g); return ESP_OK; }
esp_err_t gpio_pulldown_en(gpio_num_t g)  { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].pulldown = 1; apply(g); return ESP_OK; }
esp_err_t gpio_pulldown_dis(gpio_num_t g) { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].pulldown = 0; apply(g); return ESP_OK; }

esp_err_t gpio_set_intr_type(gpio_num_t g, gpio_int_type_t type)
{
    if (!valid(g) || type >= GPIO_INTR_MAX) return ESP_ERR_INVALID_ARG;
    s_gpio[g].intr = type;
    s_gpio[g].intr_enabled = (uint8_t)(type != GPIO_INTR_DISABLE);
    apply(g);
    return ESP_OK;
}

esp_err_t gpio_intr_enable(gpio_num_t g)  { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].intr_enabled = 1; apply(g); return ESP_OK; }
esp_err_t gpio_intr_disable(gpio_num_t g) { if (!valid(g)) return ESP_ERR_INVALID_ARG; s_gpio[g].intr_enabled = 0; apply(g); return ESP_OK; }

esp_err_t gpio_install_isr_service(int flags)
{
    int g;
    (void)flags;
    if (s_isr_service) return ESP_ERR_INVALID_STATE;
    s_isr_service = 1;
    for (g = 0; g < ESP32_GPIO_COUNT; g++) if (s_gpio[g].handler) apply((gpio_num_t)g);
    return ESP_OK;
}

void gpio_uninstall_isr_service(void)
{
    int g;
    s_isr_service = 0;
    for (g = 0; g < ESP32_GPIO_COUNT; g++) if (s_gpio[g].handler) apply((gpio_num_t)g);
}

esp_err_t gpio_isr_handler_add(gpio_num_t g, gpio_isr_t handler, void *arg)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    if (!s_isr_service) {
        vhal_printf("E (%lu) gpio: gpio_isr_handler_add: GPIO isr service is not installed, call gpio_install_isr_service() first\n",
                    (unsigned long)vhal_millis());
        return ESP_ERR_INVALID_STATE;
    }
    s_gpio[g].handler = handler;
    s_gpio[g].arg = arg;
    apply(g);
    return ESP_OK;
}

esp_err_t gpio_isr_handler_remove(gpio_num_t g)
{
    if (!valid(g)) return ESP_ERR_INVALID_ARG;
    s_gpio[g].handler = NULL;
    s_gpio[g].arg = NULL;
    apply(g);
    return ESP_OK;
}

/* ---- LEDC -------------------------------------------------------------- */

static struct { uint32_t bits, freq; int configured; } s_ledc_timer[LEDC_SPEED_MODE_MAX][LEDC_TIMER_MAX];
static struct { int gpio, configured, invert; ledc_timer_t timer; uint32_t duty; } s_ledc_ch[LEDC_SPEED_MODE_MAX][LEDC_CHANNEL_MAX];

esp_err_t ledc_timer_config(const ledc_timer_config_t *cfg)
{
    if (cfg == NULL || cfg->speed_mode >= LEDC_SPEED_MODE_MAX || cfg->timer_num >= LEDC_TIMER_MAX
        || cfg->duty_resolution < LEDC_TIMER_1_BIT || cfg->duty_resolution >= LEDC_TIMER_BIT_MAX) {
        return ESP_ERR_INVALID_ARG;
    }
    s_ledc_timer[cfg->speed_mode][cfg->timer_num].bits = (uint32_t)cfg->duty_resolution;
    s_ledc_timer[cfg->speed_mode][cfg->timer_num].freq = cfg->freq_hz;
    s_ledc_timer[cfg->speed_mode][cfg->timer_num].configured = 1;
    return ESP_OK;
}

static esp_err_t ledc_apply(ledc_mode_t mode, ledc_channel_t ch)
{
    uint32_t bits, max, duty;
    if (mode >= LEDC_SPEED_MODE_MAX || ch >= LEDC_CHANNEL_MAX || !s_ledc_ch[mode][ch].configured) {
        return ESP_ERR_INVALID_STATE;
    }
    bits = s_ledc_timer[mode][s_ledc_ch[mode][ch].timer].bits;
    if (bits == 0) {
        vhal_warn_once("idf:ledc:timer", "ledc_channel_config truoc ledc_timer_config: mac dinh 13 bit");
        bits = 13;
    }
    max = 1u << bits;
    duty = s_ledc_ch[mode][ch].duty;
    if (s_ledc_ch[mode][ch].invert) duty = duty > max ? 0 : max - duty;
    esp32_pin_pwm_freq(s_ledc_ch[mode][ch].gpio, s_ledc_timer[mode][s_ledc_ch[mode][ch].timer].freq);
    esp32_pin_pwm(s_ledc_ch[mode][ch].gpio, duty, max);
    return ESP_OK;
}

esp_err_t ledc_channel_config(const ledc_channel_config_t *cfg)
{
    if (cfg == NULL || cfg->speed_mode >= LEDC_SPEED_MODE_MAX || cfg->channel >= LEDC_CHANNEL_MAX
        || cfg->timer_sel >= LEDC_TIMER_MAX || !esp32_pin_exists(cfg->gpio_num)) {
        return ESP_ERR_INVALID_ARG;
    }
    s_ledc_ch[cfg->speed_mode][cfg->channel].gpio = cfg->gpio_num;
    s_ledc_ch[cfg->speed_mode][cfg->channel].timer = cfg->timer_sel;
    s_ledc_ch[cfg->speed_mode][cfg->channel].duty = cfg->duty;
    s_ledc_ch[cfg->speed_mode][cfg->channel].invert = cfg->flags.output_invert;
    s_ledc_ch[cfg->speed_mode][cfg->channel].configured = 1;
    return ledc_apply(cfg->speed_mode, cfg->channel);
}

esp_err_t ledc_set_duty(ledc_mode_t mode, ledc_channel_t ch, uint32_t duty)
{
    if (mode >= LEDC_SPEED_MODE_MAX || ch >= LEDC_CHANNEL_MAX) return ESP_ERR_INVALID_ARG;
    s_ledc_ch[mode][ch].duty = duty;
    return ESP_OK;
}

esp_err_t ledc_update_duty(ledc_mode_t mode, ledc_channel_t ch) { return ledc_apply(mode, ch); }

esp_err_t ledc_set_duty_and_update(ledc_mode_t mode, ledc_channel_t ch, uint32_t duty, uint32_t hpoint)
{
    esp_err_t e = ledc_set_duty(mode, ch, duty);
    (void)hpoint;
    return e == ESP_OK ? ledc_apply(mode, ch) : e;
}

uint32_t ledc_get_duty(ledc_mode_t mode, ledc_channel_t ch)
{
    return (mode < LEDC_SPEED_MODE_MAX && ch < LEDC_CHANNEL_MAX) ? s_ledc_ch[mode][ch].duty : 0;
}

esp_err_t ledc_set_freq(ledc_mode_t mode, ledc_timer_t t, uint32_t freq)
{
    if (mode >= LEDC_SPEED_MODE_MAX || t >= LEDC_TIMER_MAX) return ESP_ERR_INVALID_ARG;
    s_ledc_timer[mode][t].freq = freq;
    {
        int ch;   /* áp tần số mới cho mọi kênh dùng timer này (buzzer đổi nốt) */
        for (ch = 0; ch < LEDC_CHANNEL_MAX; ch++) {
            if (s_ledc_ch[mode][ch].configured && s_ledc_ch[mode][ch].timer == t) ledc_apply(mode, (ledc_channel_t)ch);
        }
    }
    return ESP_OK;
}

uint32_t ledc_get_freq(ledc_mode_t mode, ledc_timer_t t)
{
    return (mode < LEDC_SPEED_MODE_MAX && t < LEDC_TIMER_MAX) ? s_ledc_timer[mode][t].freq : 0;
}

esp_err_t ledc_stop(ledc_mode_t mode, ledc_channel_t ch, uint32_t idle_level)
{
    int g;
    if (mode >= LEDC_SPEED_MODE_MAX || ch >= LEDC_CHANNEL_MAX || !s_ledc_ch[mode][ch].configured) {
        return ESP_ERR_INVALID_ARG;
    }
    g = s_ledc_ch[mode][ch].gpio;
    esp32_pin_pwm(g, idle_level ? 1u : 0u, 1u);
    return ESP_OK;
}

/* ---- ADC --------------------------------------------------------------- */

static int scale(int raw12, int bits)
{
    return (bits >= 9 && bits < 12) ? raw12 >> (12 - bits) : raw12;
}

static int s_legacy_bits = 12;

esp_err_t adc1_config_width(adc_bits_width_t w)
{
    if (w >= ADC_WIDTH_MAX) return ESP_ERR_INVALID_ARG;
    s_legacy_bits = 9 + (int)w;
    return ESP_OK;
}

esp_err_t adc1_config_channel_atten(adc1_channel_t ch, adc_atten_t atten)
{
    (void)atten;
    return (ch >= ADC1_CHANNEL_MAX) ? ESP_ERR_INVALID_ARG : ESP_OK;
}

int adc1_get_raw(adc1_channel_t ch)
{
    if (ch >= ADC1_CHANNEL_MAX) return -1;
    return scale(esp32_pin_adc_raw12(esp32_adc1_channel_gpio((int)ch)), s_legacy_bits);
}

struct adc_oneshot_unit_ctx_t {
    adc_unit_t unit;
    int bits[10];
};

esp_err_t adc_oneshot_new_unit(const adc_oneshot_unit_init_cfg_t *cfg, adc_oneshot_unit_handle_t *ret)
{
    struct adc_oneshot_unit_ctx_t *u;
    int i;
    if (cfg == NULL || ret == NULL || (cfg->unit_id != ADC_UNIT_1 && cfg->unit_id != ADC_UNIT_2)) return ESP_ERR_INVALID_ARG;
    u = (struct adc_oneshot_unit_ctx_t *)calloc(1, sizeof *u);
    if (u == NULL) return ESP_ERR_NO_MEM;
    u->unit = cfg->unit_id;
    for (i = 0; i < 10; i++) u->bits[i] = 12;
    *ret = u;
    return ESP_OK;
}

esp_err_t adc_oneshot_config_channel(adc_oneshot_unit_handle_t h, adc_channel_t ch, const adc_oneshot_chan_cfg_t *cfg)
{
    if (h == NULL || cfg == NULL || (int)ch < 0 || (int)ch > 9) return ESP_ERR_INVALID_ARG;
    h->bits[ch] = cfg->bitwidth == ADC_BITWIDTH_DEFAULT ? 12 : (int)cfg->bitwidth;
    return ESP_OK;
}

esp_err_t adc_oneshot_read(adc_oneshot_unit_handle_t h, adc_channel_t ch, int *out)
{
    int g;
    if (h == NULL || out == NULL || (int)ch < 0 || (int)ch > 9) return ESP_ERR_INVALID_ARG;
    if (h->unit == ADC_UNIT_1) {
        g = esp32_adc1_channel_gpio((int)ch);
        if (g < 0) return ESP_ERR_INVALID_ARG;
        *out = scale(esp32_pin_adc_raw12(g), h->bits[ch]);
    } else {
        vhal_warn_once("idf:adc2", "ADC2 khong noi bien tro ao (chi ADC1_CH6 = GPIO34, ADC1_CH7 = GPIO35); doc ra 0");
        *out = 0;
    }
    return ESP_OK;
}

esp_err_t adc_oneshot_del_unit(adc_oneshot_unit_handle_t h)
{
    free(h);
    return ESP_OK;
}

/* ---- UART -------------------------------------------------------------- */

static int s_uart_installed[UART_NUM_MAX];

/* G2 (24.3): UART1/UART2 nối dây sang board khác. Chân mặc định như IDF: UART1 TX10/RX9, UART2 TX17/RX16. */
typedef struct { int tx, rx; uint32_t baud; char frame[4]; int linked; } idf_uart_t;
static idf_uart_t s_iu[UART_NUM_MAX] = {
    { 1, 3, 115200, "8N1", 0 }, { 10, 9, 115200, "8N1", 0 }, { 17, 16, 115200, "8N1", 0 },
};

static void uart_link_update(uart_port_t p)
{
    char port[8], txn[12], rxn[12], key[24];
    idf_uart_t *u = &s_iu[p];
    if (p == UART_NUM_0) return;
    snprintf(port, sizeof port, "UART%d", p);
    snprintf(txn, sizeof txn, "GPIO%d", u->tx);
    snprintf(rxn, sizeof rxn, "GPIO%d", u->rx);
    u->linked = vhal_link_uart_cfg(port, txn, rxn, u->baud, u->frame);
    snprintf(key, sizeof key, "idf:uart:%d", p);
    if (u->linked) {
        vhal_warn_cancel(key);
    } else {
        vhal_warn_deferred(key, "UART_NUM_%d khong noi Serial Monitor (chi UART_NUM_0) va chan TX%d/RX%d khong co day sang board khac",
                           p, u->tx, u->rx);
    }
}

static int uart_ok(uart_port_t p)
{
    return p >= 0 && p < UART_NUM_MAX;
}

esp_err_t uart_driver_install(uart_port_t p, int rx, int tx, int qs, QueueHandle_t *q, int flags)
{
    (void)rx; (void)tx; (void)qs; (void)flags;
    if (!uart_ok(p)) return ESP_ERR_INVALID_ARG;
    if (q) *q = NULL;
    s_uart_installed[p] = 1;
    uart_link_update(p);
    return ESP_OK;
}

esp_err_t uart_driver_delete(uart_port_t p)
{
    if (p < 0 || p >= UART_NUM_MAX) return ESP_ERR_INVALID_ARG;
    s_uart_installed[p] = 0;
    return ESP_OK;
}

esp_err_t uart_param_config(uart_port_t p, const uart_config_t *cfg)
{
    idf_uart_t *u;
    unsigned db;
    if (!uart_ok(p) || cfg == NULL) return ESP_ERR_INVALID_ARG;
    u = &s_iu[p];
    db = (unsigned)cfg->data_bits;
    u->baud = cfg->baud_rate > 0 ? (uint32_t)cfg->baud_rate : 115200u;
    u->frame[0] = (char)('5' + (db > 3 ? 3 : db));
    u->frame[1] = cfg->parity == UART_PARITY_EVEN ? 'E' : cfg->parity == UART_PARITY_ODD ? 'O' : 'N';
    u->frame[2] = cfg->stop_bits == UART_STOP_BITS_2 ? '2' : '1';
    u->frame[3] = '\0';
    uart_link_update(p);
    return ESP_OK;
}

esp_err_t uart_set_pin(uart_port_t p, int tx, int rx, int rts, int cts)
{
    (void)rts; (void)cts;
    if (!uart_ok(p)) return ESP_ERR_INVALID_ARG;
    if (tx != UART_PIN_NO_CHANGE) s_iu[p].tx = tx;
    if (rx != UART_PIN_NO_CHANGE) s_iu[p].rx = rx;
    uart_link_update(p);
    return ESP_OK;
}

static int uart_getc_p(uart_port_t p)
{
    char port[8];
    if (p == UART_NUM_0) return vhal_uart_read();
    if (!s_iu[p].linked) return -1;
    snprintf(port, sizeof port, "UART%d", p);
    return vhal_link_uart_getc(port);
}

static int need_driver(uart_port_t p)
{
    if (p < 0 || p >= UART_NUM_MAX) return 0;
    if (!s_uart_installed[p]) {
        vhal_printf("E (%lu) uart: uart driver error (UART_NUM_%d chua uart_driver_install)\n", (unsigned long)vhal_millis(), p);
        return 0;
    }
    return 1;
}

int uart_write_bytes(uart_port_t p, const void *src, size_t size)
{
    if (!need_driver(p) || src == NULL) return -1;
    if (p == UART_NUM_0) {
        vhal_uart_write((const uint8_t *)src, size);
    } else if (s_iu[p].linked) {
        char port[8];
        snprintf(port, sizeof port, "UART%d", p);
        vhal_link_uart_tx(port, (const uint8_t *)src, size);
    }
    return (int)size;
}

int uart_read_bytes(uart_port_t p, void *buf, uint32_t length, TickType_t ticks)
{
    uint32_t start = vhal_millis(), limit = ticks == portMAX_DELAY ? 0xFFFFFFFFu : pdTICKS_TO_MS(ticks);
    uint32_t got = 0;
    if (!need_driver(p) || buf == NULL) return -1;
    while (got < length) {
        int c = uart_getc_p(p);
        if (c >= 0) {
            ((uint8_t *)buf)[got++] = (uint8_t)c;
            continue;
        }
        if (limit != 0xFFFFFFFFu && vhal_millis() - start >= limit) break;
        vhal_sleep_ms(1);
    }
    return (int)got;
}

esp_err_t uart_get_buffered_data_len(uart_port_t p, size_t *size)
{
    if (!need_driver(p) || size == NULL) return ESP_FAIL;
    if (p == UART_NUM_0) {
        *size = (size_t)vhal_uart_available();
    } else if (s_iu[p].linked) {
        char port[8];
        snprintf(port, sizeof port, "UART%d", p);
        *size = vhal_link_uart_avail(port);
    } else {
        *size = 0;
    }
    return ESP_OK;
}

esp_err_t uart_flush(uart_port_t p)
{
    if (uart_ok(p)) while (uart_getc_p(p) >= 0) { }
    return ESP_OK;
}

esp_err_t uart_flush_input(uart_port_t p) { return uart_flush(p); }
esp_err_t uart_wait_tx_done(uart_port_t p, TickType_t t) { (void)p; (void)t; return ESP_OK; }
