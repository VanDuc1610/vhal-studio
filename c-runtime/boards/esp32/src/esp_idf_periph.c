/*
 * esp_idf_periph.c — Giai đoạn C cho ESP32 (dùng chung Arduino + ESP-IDF):
 * esp_timer, gptimer, FreeRTOS software timer, I2C (driver cũ + driver mới).
 */
#include "esp_timer.h"
#include "driver/gptimer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/timers.h"
#include <stdint.h>
#include "driver/i2c.h"
#include "driver/i2c_master.h"
#include "driver/spi_master.h"
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ======================================================================= */
/* esp_timer                                                                 */
/* ======================================================================= */

struct esp_timer {
    vhal_ptimer_t *pt;
    esp_timer_cb_t cb;
    void *arg;
};

static void esp_timer_fire(void *arg)
{
    struct esp_timer *t = (struct esp_timer *)arg;
    t->cb(t->arg);
}

esp_err_t esp_timer_create(const esp_timer_create_args_t *a, esp_timer_handle_t *out)
{
    struct esp_timer *t;
    if (a == NULL || a->callback == NULL || out == NULL) return ESP_ERR_INVALID_ARG;
    t = (struct esp_timer *)calloc(1, sizeof *t);
    if (t == NULL) return ESP_ERR_NO_MEM;
    t->cb = a->callback;
    t->arg = a->arg;
    /* ESP_TIMER_TASK: task ưu tiên cao (không giữ khóa ngắt); ESP_TIMER_ISR: ISR thật */
    t->pt = vhal_ptimer_create(esp_timer_fire, t, a->dispatch_method == ESP_TIMER_ISR ? 1 : 2);
    if (t->pt == NULL) {
        free(t);
        return ESP_ERR_NO_MEM;
    }
    *out = t;
    return ESP_OK;
}

esp_err_t esp_timer_start_once(esp_timer_handle_t t, uint64_t us)
{
    if (t == NULL) return ESP_ERR_INVALID_ARG;
    if (vhal_ptimer_running(t->pt)) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_start_abs(t->pt, vhal_now_us() + us, us, 0);
    return ESP_OK;
}

esp_err_t esp_timer_start_periodic(esp_timer_handle_t t, uint64_t period)
{
    if (t == NULL || period == 0) return ESP_ERR_INVALID_ARG;
    if (vhal_ptimer_running(t->pt)) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_start(t->pt, period, 1);
    return ESP_OK;
}

esp_err_t esp_timer_restart(esp_timer_handle_t t, uint64_t us)
{
    if (t == NULL) return ESP_ERR_INVALID_ARG;
    if (!vhal_ptimer_running(t->pt)) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_start(t->pt, us, 1);
    return ESP_OK;
}

esp_err_t esp_timer_stop(esp_timer_handle_t t)
{
    if (t == NULL) return ESP_ERR_INVALID_ARG;
    if (!vhal_ptimer_running(t->pt)) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_stop(t->pt);
    return ESP_OK;
}

esp_err_t esp_timer_delete(esp_timer_handle_t t)
{
    if (t == NULL) return ESP_ERR_INVALID_ARG;
    if (vhal_ptimer_running(t->pt)) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_delete(t->pt);
    free(t);
    return ESP_OK;
}

bool esp_timer_is_active(esp_timer_handle_t t) { return t != NULL && vhal_ptimer_running(t->pt); }

/* ======================================================================= */
/* gptimer                                                                   */
/* ======================================================================= */

struct gptimer_t {
    uint32_t res_hz;
    int up;
    gptimer_alarm_config_t alarm;
    int has_alarm;
    gptimer_alarm_cb_t on_alarm;
    void *ctx;
    int enabled, running;
    int in_cb;                     /* đang trong on_alarm */
    uint64_t cnt_base, t_base;     /* bộ đếm = cnt_base + (now - t_base) * res / 1e6 */
    vhal_ptimer_t *pt;
};

static uint64_t gpt_us_to_ticks(const struct gptimer_t *g, uint64_t us)
{
    return (us / 1000000u) * g->res_hz + (us % 1000000u) * g->res_hz / 1000000u;
}

static uint64_t gpt_ticks_to_us(const struct gptimer_t *g, uint64_t ticks)
{
    return (ticks / g->res_hz) * 1000000u + (ticks % g->res_hz) * 1000000u / g->res_hz;
}

static uint64_t gpt_count(const struct gptimer_t *g)
{
    if (!g->running) return g->cnt_base;
    return g->cnt_base + gpt_us_to_ticks(g, vhal_now_us() - g->t_base);
}

/* Lập lịch báo động kế tiếp tính từ (cnt_base, t_base): không trôi pha. */
static void gpt_schedule(struct gptimer_t *g)
{
    uint64_t first, period;
    vhal_ptimer_stop(g->pt);
    if (!g->running || !g->has_alarm || g->alarm.alarm_count <= g->cnt_base) return;
    first = g->t_base + gpt_ticks_to_us(g, g->alarm.alarm_count - g->cnt_base);
    if (g->alarm.flags.auto_reload_on_alarm && g->alarm.alarm_count > g->alarm.reload_count) {
        period = gpt_ticks_to_us(g, g->alarm.alarm_count - g->alarm.reload_count);
        vhal_ptimer_start_abs(g->pt, first, period ? period : 1u, 1);
    } else {
        vhal_ptimer_start_abs(g->pt, first, 0, 0);
    }
}

static void gpt_fire(void *arg)
{
    struct gptimer_t *g = (struct gptimer_t *)arg;
    gptimer_alarm_event_data_t ev;
    uint64_t alarm_before = g->alarm.alarm_count;
    int reload = g->alarm.flags.auto_reload_on_alarm;
    ev.count_value = alarm_before;
    ev.alarm_value = alarm_before;
    /* thời điểm báo động chính xác (đồng hồ ảo: = now) */
    g->t_base = g->t_base + gpt_ticks_to_us(g, alarm_before - g->cnt_base);
    g->cnt_base = reload ? g->alarm.reload_count : alarm_before;
    /* Không tự nạp lại: callback thường gọi gptimer_set_alarm_action với alarm_count
     * mới -> lập lịch lại từ mốc vừa rồi (xem gptimer_set_alarm_action). */
    g->in_cb = 1;
    if (g->on_alarm) g->on_alarm(g, &ev, g->ctx);
    g->in_cb = 0;
}

esp_err_t gptimer_new_timer(const gptimer_config_t *c, gptimer_handle_t *ret)
{
    struct gptimer_t *g;
    if (c == NULL || ret == NULL || c->resolution_hz == 0) return ESP_ERR_INVALID_ARG;
    g = (struct gptimer_t *)calloc(1, sizeof *g);
    if (g == NULL) return ESP_ERR_NO_MEM;
    g->res_hz = c->resolution_hz;
    g->up = c->direction == GPTIMER_COUNT_UP;
    if (!g->up) vhal_warn_once("idf:gptimer:down", "gptimer: chi mo phong GPTIMER_COUNT_UP");
    g->pt = vhal_ptimer_create(gpt_fire, g, 1);
    *ret = g;
    return ESP_OK;
}

esp_err_t gptimer_del_timer(gptimer_handle_t g)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (g->enabled) return ESP_ERR_INVALID_STATE;
    vhal_ptimer_delete(g->pt);
    free(g);
    return ESP_OK;
}

esp_err_t gptimer_register_event_callbacks(gptimer_handle_t g, const gptimer_event_callbacks_t *cbs, void *ud)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (g->enabled) return ESP_ERR_INVALID_STATE;     /* như IDF: đăng ký trước gptimer_enable */
    g->on_alarm = cbs ? cbs->on_alarm : NULL;
    g->ctx = ud;
    return ESP_OK;
}

esp_err_t gptimer_set_alarm_action(gptimer_handle_t g, const gptimer_alarm_config_t *c)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (c == NULL) {
        g->has_alarm = 0;
    } else {
        g->alarm = *c;
        g->has_alarm = 1;
    }
    /* Trong on_alarm, gpt_fire đã cập nhật (cnt_base, t_base) = mốc báo động vừa xảy ra,
     * nên lập lịch từ đó không trôi pha; gọi từ ngoài thì tính từ bộ đếm hiện tại. */
    if (g->running) {
        if (!g->in_cb) {
            g->cnt_base = gpt_count(g);
            g->t_base = vhal_now_us();
        }
        gpt_schedule(g);
    }
    return ESP_OK;
}

esp_err_t gptimer_enable(gptimer_handle_t g)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (g->enabled) return ESP_ERR_INVALID_STATE;
    g->enabled = 1;
    return ESP_OK;
}

esp_err_t gptimer_disable(gptimer_handle_t g)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (!g->enabled || g->running) return ESP_ERR_INVALID_STATE;
    g->enabled = 0;
    return ESP_OK;
}

esp_err_t gptimer_start(gptimer_handle_t g)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (!g->enabled || g->running) return ESP_ERR_INVALID_STATE;
    g->t_base = vhal_now_us();
    g->running = 1;
    gpt_schedule(g);
    return ESP_OK;
}

esp_err_t gptimer_stop(gptimer_handle_t g)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    if (!g->running) return ESP_ERR_INVALID_STATE;
    g->cnt_base = gpt_count(g);
    g->running = 0;
    vhal_ptimer_stop(g->pt);
    return ESP_OK;
}

esp_err_t gptimer_set_raw_count(gptimer_handle_t g, uint64_t v)
{
    if (g == NULL) return ESP_ERR_INVALID_ARG;
    g->cnt_base = v;
    g->t_base = vhal_now_us();
    if (g->running) gpt_schedule(g);
    return ESP_OK;
}

esp_err_t gptimer_get_raw_count(gptimer_handle_t g, uint64_t *v)
{
    if (g == NULL || v == NULL) return ESP_ERR_INVALID_ARG;
    *v = gpt_count(g);
    return ESP_OK;
}

/* ======================================================================= */
/* FreeRTOS software timer                                                   */
/* ======================================================================= */

struct vhal_rtos_timer {
    const char *name;
    TickType_t period;
    int autoreload;
    void *id;
    TimerCallbackFunction_t cb;
    vhal_ptimer_t *pt;
};

static void rtos_timer_fire(void *arg)
{
    struct vhal_rtos_timer *t = (struct vhal_rtos_timer *)arg;
    t->cb(t);
}

TimerHandle_t xTimerCreate(const char *name, TickType_t period, UBaseType_t autoreload, void *id,
                           TimerCallbackFunction_t cb)
{
    struct vhal_rtos_timer *t;
    if (period == 0 || cb == NULL) return NULL;
    t = (struct vhal_rtos_timer *)calloc(1, sizeof *t);
    if (t == NULL) return NULL;
    t->name = name;
    t->period = period;
    t->autoreload = autoreload != 0;
    t->id = id;
    t->cb = cb;
    t->pt = vhal_ptimer_create(rtos_timer_fire, t, 0);     /* timer service task */
    return t;
}

BaseType_t xTimerStart(TimerHandle_t t, TickType_t w)
{
    (void)w;
    if (t == NULL) return pdFAIL;
    vhal_ptimer_start(t->pt, (uint64_t)pdTICKS_TO_MS(t->period) * 1000u, t->autoreload);
    return pdPASS;
}

BaseType_t xTimerReset(TimerHandle_t t, TickType_t w) { return xTimerStart(t, w); }

BaseType_t xTimerStop(TimerHandle_t t, TickType_t w)
{
    (void)w;
    if (t == NULL) return pdFAIL;
    vhal_ptimer_stop(t->pt);
    return pdPASS;
}

BaseType_t xTimerChangePeriod(TimerHandle_t t, TickType_t p, TickType_t w)
{
    if (t == NULL || p == 0) return pdFAIL;
    t->period = p;
    return xTimerStart(t, w);          /* như FreeRTOS: đổi chu kỳ cũng khởi động timer */
}

BaseType_t xTimerDelete(TimerHandle_t t, TickType_t w)
{
    (void)w;
    if (t == NULL) return pdFAIL;
    vhal_ptimer_delete(t->pt);
    free(t);
    return pdPASS;
}

BaseType_t xTimerIsTimerActive(TimerHandle_t t) { return t != NULL && vhal_ptimer_running(t->pt) ? pdTRUE : pdFALSE; }
void *pvTimerGetTimerID(TimerHandle_t t) { return t ? t->id : NULL; }
void vTimerSetTimerID(TimerHandle_t t, void *id) { if (t) t->id = id; }
const char *pcTimerGetName(TimerHandle_t t) { return t ? t->name : NULL; }
TickType_t xTimerGetPeriod(TimerHandle_t t) { return t ? t->period : 0; }

/* ======================================================================= */
/* I2C                                                                       */
/* ======================================================================= */

static esp_err_t i2c_rc(int r) { return r == 0 ? ESP_OK : ESP_FAIL; }

/* ---- Driver cũ --------------------------------------------------------- */

#define SLV_BUF 1024
static struct {
    int sda, scl, configured, installed, slave, slave_addr, registered;
    uint32_t hz;
    uint8_t rx[SLV_BUF], tx[SLV_BUF];
    size_t rx_head, rx_cnt, rx_cap, tx_head, tx_cnt, tx_cap;
} s_port[I2C_NUM_MAX];

/* 1 nếu port là master đã cài và bus dùng được (thiết bị ảo hoặc dây G3); *lok = được dùng thiết bị ảo */
static int legacy_ready(i2c_port_t p, int *lok)
{
    if (p < 0 || p >= I2C_NUM_MAX) return 0;
    if (!s_port[p].installed || s_port[p].slave) {
        vhal_printf("E (%lu) i2c: i2c driver install error (goi i2c_param_config + i2c_driver_install truoc)\n",
                    (unsigned long)vhal_millis());
        return 0;
    }
    return esp32_i2c_route(p, s_port[p].sda, s_port[p].scl, lok);
}

/* G3: master ở board khác gọi slave của node này (luồng nhận, trong khóa ngắt như ISR I2C) */
static int slave_req(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx)
{
    int p = (int)(intptr_t)ctx, ack = 0;
    size_t k;
    vhal_isr_enter();
    if (p >= 0 && p < I2C_NUM_MAX && s_port[p].installed && s_port[p].slave) {
        ack = 1;
        for (k = 0; k < wl && s_port[p].rx_cnt < s_port[p].rx_cap; k++) {
            s_port[p].rx[(s_port[p].rx_head + s_port[p].rx_cnt) % SLV_BUF] = w[k];
            s_port[p].rx_cnt++;
        }
        for (k = 0; k < rl; k++) {
            if (s_port[p].tx_cnt == 0) break;                       /* phần thiếu giữ 0xFF */
            r[k] = s_port[p].tx[s_port[p].tx_head];
            s_port[p].tx_head = (s_port[p].tx_head + 1) % SLV_BUF;
            s_port[p].tx_cnt--;
        }
    }
    vhal_isr_exit();
    return ack;
}

esp_err_t i2c_param_config(i2c_port_t p, const i2c_config_t *c)
{
    if (p < 0 || p >= I2C_NUM_MAX || c == NULL) return ESP_ERR_INVALID_ARG;
    if (c->mode == I2C_MODE_SLAVE && c->slave.addr_10bit_en) {
        vhal_warn_once("esp32:i2cslave10", "I2C slave dia chi 10 bit chua duoc mo phong");
        return ESP_ERR_NOT_SUPPORTED;
    }
    s_port[p].sda = c->sda_io_num;
    s_port[p].scl = c->scl_io_num;
    s_port[p].slave = c->mode == I2C_MODE_SLAVE;
    s_port[p].slave_addr = (int)(c->slave.slave_addr & 0x7Fu);
    s_port[p].hz = c->mode == I2C_MODE_MASTER ? c->master.clk_speed : c->slave.maximum_speed;
    s_port[p].configured = 1;
    return ESP_OK;
}

esp_err_t i2c_driver_install(i2c_port_t p, i2c_mode_t mode, size_t rx, size_t tx, int flags)
{
    (void)flags;
    if (p < 0 || p >= I2C_NUM_MAX || mode >= I2C_MODE_MAX) return ESP_ERR_INVALID_ARG;
    if (s_port[p].installed) return ESP_FAIL;
    if (mode == I2C_MODE_SLAVE && (rx == 0 || tx == 0)) return ESP_ERR_INVALID_ARG;   /* IDF: slave cần bộ đệm */
    s_port[p].slave = mode == I2C_MODE_SLAVE;
    s_port[p].rx_cap = rx > SLV_BUF ? SLV_BUF : rx;
    s_port[p].tx_cap = tx > SLV_BUF ? SLV_BUF : tx;
    s_port[p].rx_head = s_port[p].rx_cnt = s_port[p].tx_head = s_port[p].tx_cnt = 0;
    s_port[p].installed = 1;
    esp32_i2c_cfg(p, s_port[p].sda, s_port[p].scl, s_port[p].hz, s_port[p].slave ? s_port[p].slave_addr : -1);
    if (s_port[p].slave) {
        if (!vhal_link_i2c_has(esp32_i2c_port(p))) {
            char key[32];
            snprintf(key, sizeof key, "esp32:i2cslave:%d", (int)p);
            vhal_warn_once(key, "I2C%d lam slave (0x%02X) nhung SDA=GPIO%d SCL=GPIO%d khong co day sang board khac: "
                           "khong master nao goi duoc", (int)p, s_port[p].slave_addr, s_port[p].sda, s_port[p].scl);
        }
        vhal_link_i2c_slave(esp32_i2c_port(p), slave_req, (void *)(intptr_t)p);
    }
    return ESP_OK;
}

esp_err_t i2c_driver_delete(i2c_port_t p)
{
    if (p < 0 || p >= I2C_NUM_MAX || !s_port[p].installed) return ESP_ERR_INVALID_ARG;
    vhal_isr_enter();
    s_port[p].installed = 0;
    vhal_isr_exit();
    return ESP_OK;
}

int i2c_slave_read_buffer(i2c_port_t p, uint8_t *data, size_t max_size, TickType_t ticks)
{
    TickType_t t0 = xTaskGetTickCount();
    size_t got = 0;
    if (p < 0 || p >= I2C_NUM_MAX || data == NULL || !s_port[p].installed || !s_port[p].slave) return -1;
    for (;;) {
        vhal_isr_enter();
        while (got < max_size && s_port[p].rx_cnt > 0) {
            data[got++] = s_port[p].rx[s_port[p].rx_head];
            s_port[p].rx_head = (s_port[p].rx_head + 1) % SLV_BUF;
            s_port[p].rx_cnt--;
        }
        vhal_isr_exit();
        if (got >= max_size || ticks == 0 || (ticks != portMAX_DELAY && xTaskGetTickCount() - t0 >= ticks)) break;
        vTaskDelay(1);
    }
    return (int)got;
}

int i2c_slave_write_buffer(i2c_port_t p, const uint8_t *data, int size, TickType_t ticks)
{
    int k;
    (void)ticks;
    if (p < 0 || p >= I2C_NUM_MAX || data == NULL || size < 0 || !s_port[p].installed || !s_port[p].slave) return -1;
    vhal_isr_enter();
    for (k = 0; k < size && s_port[p].tx_cnt < s_port[p].tx_cap; k++) {
        s_port[p].tx[(s_port[p].tx_head + s_port[p].tx_cnt) % SLV_BUF] = data[k];
        s_port[p].tx_cnt++;
    }
    vhal_isr_exit();
    return k;
}

esp_err_t i2c_reset_tx_fifo(i2c_port_t p)
{
    if (p < 0 || p >= I2C_NUM_MAX) return ESP_ERR_INVALID_ARG;
    vhal_isr_enter();
    s_port[p].tx_cnt = 0;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t i2c_reset_rx_fifo(i2c_port_t p)
{
    if (p < 0 || p >= I2C_NUM_MAX) return ESP_ERR_INVALID_ARG;
    vhal_isr_enter();
    s_port[p].rx_cnt = 0;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t i2c_master_write_to_device(i2c_port_t p, uint8_t a, const uint8_t *b, size_t n, TickType_t w)
{
    int lok;
    (void)w;
    if (!legacy_ready(p, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(p), lok, a, b, n, NULL, 0));
}

esp_err_t i2c_master_read_from_device(i2c_port_t p, uint8_t a, uint8_t *b, size_t n, TickType_t w)
{
    int lok;
    (void)w;
    if (!legacy_ready(p, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(p), lok, a, NULL, 0, b, n));
}

esp_err_t i2c_master_write_read_device(i2c_port_t p, uint8_t a, const uint8_t *wb, size_t wn,
                                       uint8_t *rb, size_t rn, TickType_t w)
{
    int lok;
    (void)w;
    if (!legacy_ready(p, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(p), lok, a, wb, wn, rb, rn));
}

/* ---- cmd link: ghi lại START / WRITE / READ / STOP rồi thực thi ---------- */

enum { OP_START, OP_WRITE, OP_READ, OP_STOP };
typedef struct { int op; uint8_t *data; size_t len; uint8_t *dst; } i2c_op_t;
typedef struct { i2c_op_t *ops; size_t n, cap; } i2c_cmd_t;

static esp_err_t cmd_add(i2c_cmd_handle_t h, int op, const uint8_t *data, size_t len, uint8_t *dst)
{
    i2c_cmd_t *c = (i2c_cmd_t *)h;
    i2c_op_t *o;
    if (c == NULL) return ESP_ERR_INVALID_ARG;
    if (c->n == c->cap) {
        size_t cap = c->cap ? c->cap * 2 : 8;
        i2c_op_t *ops = (i2c_op_t *)realloc(c->ops, cap * sizeof *ops);
        if (ops == NULL) return ESP_ERR_NO_MEM;
        c->ops = ops;
        c->cap = cap;
    }
    o = &c->ops[c->n];
    o->op = op;
    o->len = len;
    o->dst = dst;
    o->data = NULL;
    if (op == OP_WRITE && len > 0) {
        o->data = (uint8_t *)malloc(len);
        if (o->data == NULL) return ESP_ERR_NO_MEM;
        memcpy(o->data, data, len);
    }
    c->n++;
    return ESP_OK;
}

i2c_cmd_handle_t i2c_cmd_link_create(void) { return calloc(1, sizeof(i2c_cmd_t)); }

void i2c_cmd_link_delete(i2c_cmd_handle_t h)
{
    i2c_cmd_t *c = (i2c_cmd_t *)h;
    size_t i;
    if (c == NULL) return;
    for (i = 0; i < c->n; i++) free(c->ops[i].data);
    free(c->ops);
    free(c);
}

esp_err_t i2c_master_start(i2c_cmd_handle_t h) { return cmd_add(h, OP_START, NULL, 0, NULL); }
esp_err_t i2c_master_stop(i2c_cmd_handle_t h)  { return cmd_add(h, OP_STOP, NULL, 0, NULL); }
esp_err_t i2c_master_write_byte(i2c_cmd_handle_t h, uint8_t d, bool ack) { (void)ack; return cmd_add(h, OP_WRITE, &d, 1, NULL); }
esp_err_t i2c_master_write(i2c_cmd_handle_t h, const uint8_t *d, size_t n, bool ack) { (void)ack; return cmd_add(h, OP_WRITE, d, n, NULL); }
esp_err_t i2c_master_read_byte(i2c_cmd_handle_t h, uint8_t *d, i2c_ack_type_t ack) { (void)ack; return cmd_add(h, OP_READ, NULL, 1, d); }
esp_err_t i2c_master_read(i2c_cmd_handle_t h, uint8_t *d, size_t n, i2c_ack_type_t ack) { (void)ack; return cmd_add(h, OP_READ, NULL, n, d); }

/* Một đoạn START..(START|STOP): byte ghi đầu tiên = địa chỉ<<1 | R/W. */
static esp_err_t run_segment(int port, int lok, uint8_t addr_rw, const uint8_t *w, size_t wn, i2c_op_t *reads, size_t nreads)
{
    uint8_t a = (uint8_t)(addr_rw >> 1);
    if (addr_rw & 1u) {
        size_t i, total = 0, off = 0;
        uint8_t *buf;
        int r;
        for (i = 0; i < nreads; i++) total += reads[i].len;
        buf = (uint8_t *)malloc(total ? total : 1);
        if (buf == NULL) return ESP_ERR_NO_MEM;
        r = vhal_i2c_bus_xfer(esp32_i2c_port(port), lok, a, NULL, 0, buf, total);
        for (i = 0; i < nreads && r == 0; i++) {
            memcpy(reads[i].dst, buf + off, reads[i].len);
            off += reads[i].len;
        }
        free(buf);
        return i2c_rc(r);
    }
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(port), lok, a, w, wn, NULL, 0));
}

esp_err_t i2c_master_cmd_begin(i2c_port_t p, i2c_cmd_handle_t h, TickType_t wait)
{
    i2c_cmd_t *c = (i2c_cmd_t *)h;
    size_t i = 0;
    int lok;
    (void)wait;
    if (c == NULL) return ESP_ERR_INVALID_ARG;
    if (!legacy_ready(p, &lok)) return ESP_FAIL;
    while (i < c->n) {
        uint8_t wbuf[512], addr_rw = 0;
        size_t wn = 0, j, nreads = 0;
        int have_addr = 0;
        esp_err_t e;
        if (c->ops[i].op != OP_START) { i++; continue; }
        for (j = i + 1; j < c->n && c->ops[j].op != OP_START && c->ops[j].op != OP_STOP; j++) {
            i2c_op_t *o = &c->ops[j];
            size_t k = 0;
            if (o->op == OP_WRITE) {
                if (!have_addr && o->len > 0) { addr_rw = o->data[0]; have_addr = 1; k = 1; }
                for (; k < o->len && wn < sizeof wbuf; k++) wbuf[wn++] = o->data[k];
            } else if (o->op == OP_READ) {
                nreads++;
            }
        }
        if (have_addr) {
            i2c_op_t *reads = NULL;
            size_t r = 0;
            if (nreads > 0) {
                reads = (i2c_op_t *)malloc(nreads * sizeof *reads);
                if (reads == NULL) return ESP_ERR_NO_MEM;
                for (r = 0, j = i + 1; j < c->n && c->ops[j].op != OP_START && c->ops[j].op != OP_STOP; j++) {
                    if (c->ops[j].op == OP_READ) reads[r++] = c->ops[j];
                }
            }
            e = run_segment(p, lok, addr_rw, wbuf, wn, reads, nreads);
            free(reads);
            if (e != ESP_OK) return e;
        }
        i = j;
    }
    return ESP_OK;
}

/* ---- Driver mới (IDF >= 5.2) -------------------------------------------- */

struct i2c_master_bus_t { int sda, scl, port; };
struct i2c_master_dev_t { struct i2c_master_bus_t *bus; uint8_t addr; };

esp_err_t i2c_new_master_bus(const i2c_master_bus_config_t *c, i2c_master_bus_handle_t *ret)
{
    struct i2c_master_bus_t *b;
    if (c == NULL || ret == NULL) return ESP_ERR_INVALID_ARG;
    b = (struct i2c_master_bus_t *)calloc(1, sizeof *b);
    if (b == NULL) return ESP_ERR_NO_MEM;
    b->sda = c->sda_io_num;
    b->scl = c->scl_io_num;
    b->port = c->i2c_port == 1 ? 1 : 0;                 /* -1 = tự chọn: cổng 0 */
    esp32_i2c_cfg(b->port, b->sda, b->scl, 100000u, -1);
    *ret = b;
    return ESP_OK;
}

esp_err_t i2c_del_master_bus(i2c_master_bus_handle_t b) { free(b); return ESP_OK; }

esp_err_t i2c_master_bus_add_device(i2c_master_bus_handle_t b, const i2c_device_config_t *c, i2c_master_dev_handle_t *ret)
{
    struct i2c_master_dev_t *d;
    if (b == NULL || c == NULL || ret == NULL) return ESP_ERR_INVALID_ARG;
    if (c->dev_addr_length != I2C_ADDR_BIT_LEN_7) {
        vhal_warn_once("esp32:i2c10", "I2C dia chi 10 bit chua duoc mo phong");
        return ESP_ERR_NOT_SUPPORTED;
    }
    d = (struct i2c_master_dev_t *)calloc(1, sizeof *d);
    if (d == NULL) return ESP_ERR_NO_MEM;
    d->bus = b;
    d->addr = (uint8_t)(c->device_address & 0x7Fu);
    *ret = d;
    return ESP_OK;
}

esp_err_t i2c_master_bus_rm_device(i2c_master_dev_handle_t d) { free(d); return ESP_OK; }

esp_err_t i2c_master_transmit(i2c_master_dev_handle_t d, const uint8_t *w, size_t wn, int to)
{
    int lok;
    (void)to;
    if (d == NULL) return ESP_ERR_INVALID_ARG;
    if (!esp32_i2c_route(d->bus->port, d->bus->sda, d->bus->scl, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(d->bus->port), lok, d->addr, w, wn, NULL, 0));
}

esp_err_t i2c_master_receive(i2c_master_dev_handle_t d, uint8_t *r, size_t rn, int to)
{
    int lok;
    (void)to;
    if (d == NULL) return ESP_ERR_INVALID_ARG;
    if (!esp32_i2c_route(d->bus->port, d->bus->sda, d->bus->scl, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(d->bus->port), lok, d->addr, NULL, 0, r, rn));
}

esp_err_t i2c_master_transmit_receive(i2c_master_dev_handle_t d, const uint8_t *w, size_t wn,
                                      uint8_t *r, size_t rn, int to)
{
    int lok;
    (void)to;
    if (d == NULL) return ESP_ERR_INVALID_ARG;
    if (!esp32_i2c_route(d->bus->port, d->bus->sda, d->bus->scl, &lok)) return ESP_FAIL;
    return i2c_rc(vhal_i2c_bus_xfer(esp32_i2c_port(d->bus->port), lok, d->addr, w, wn, r, rn));
}

esp_err_t i2c_master_probe(i2c_master_bus_handle_t b, uint16_t a, int to)
{
    int lok;
    (void)to;
    if (b == NULL) return ESP_ERR_INVALID_ARG;
    if (!esp32_i2c_route(b->port, b->sda, b->scl, &lok)) return ESP_ERR_NOT_FOUND;
    return vhal_i2c_bus_xfer(esp32_i2c_port(b->port), lok, (uint8_t)(a & 0x7Fu), NULL, 0, NULL, 0) == 0 ? ESP_OK : ESP_ERR_NOT_FOUND;
}

/* ======================================================================= */
/* P4.0 (42.4): driver/spi_master — driver kéo spics_io_num quanh giao dịch */
/* ======================================================================= */

struct spi_device_t {
    spi_host_device_t host;
    spi_device_interface_config_t cfg;
    int hz, cs_held, used;
    spi_transaction_t *queued[8];
    int qhead, qcount;
};
static struct spi_device_t s_spidev[6];
static int s_spi_bus_up[SPI_HOST_MAX];

static int spi_wiring_bus(spi_host_device_t host)
{
#if defined(VHAL_ESP32_S3) || defined(VHAL_ESP32_C3)
    return host == SPI2_HOST ? 1 : host == SPI3_HOST ? 2 : 0;    /* FSPI / HSPI */
#else
    return host == SPI2_HOST ? 2 : host == SPI3_HOST ? 3 : 1;    /* HSPI / VSPI */
#endif
}

esp_err_t spi_bus_initialize(spi_host_device_t host_id, const spi_bus_config_t *bus_config, spi_dma_chan_t dma_chan)
{
    (void)dma_chan;
    if (host_id <= SPI1_HOST || host_id >= SPI_HOST_MAX || bus_config == NULL) return ESP_ERR_INVALID_ARG;
#if defined(VHAL_ESP32_C3)
    if (host_id == SPI3_HOST) return ESP_ERR_INVALID_ARG;          /* C3 chỉ có SPI2 cho người dùng */
#endif
    if (s_spi_bus_up[host_id]) return ESP_ERR_INVALID_STATE;
    s_spi_bus_up[host_id] = 1;
    return ESP_OK;
}

esp_err_t spi_bus_free(spi_host_device_t host_id)
{
    if (host_id >= SPI_HOST_MAX || !s_spi_bus_up[host_id]) return ESP_ERR_INVALID_STATE;
    s_spi_bus_up[host_id] = 0;
    return ESP_OK;
}

esp_err_t spi_bus_add_device(spi_host_device_t host_id, const spi_device_interface_config_t *dev_config,
                             spi_device_handle_t *handle)
{
    size_t i;
    if (host_id >= SPI_HOST_MAX || dev_config == NULL || handle == NULL) return ESP_ERR_INVALID_ARG;
    if (!s_spi_bus_up[host_id]) return ESP_ERR_INVALID_STATE;
    if (dev_config->clock_speed_hz <= 0) return ESP_ERR_INVALID_ARG;
    for (i = 0; i < sizeof s_spidev / sizeof s_spidev[0]; i++) {
        struct spi_device_t *d = &s_spidev[i];
        if (d->used) continue;
        memset(d, 0, sizeof *d);
        d->used = 1;
        d->host = host_id;
        d->cfg = *dev_config;
        {   /* APB 80 MHz chia nguyên: tần số thật <= yêu cầu */
            int div = (80000000 + dev_config->clock_speed_hz - 1) / dev_config->clock_speed_hz;
            d->hz = 80000000 / (div < 1 ? 1 : div);
        }
        if (dev_config->flags & SPI_DEVICE_HALFDUPLEX)
            vhal_warn_once("idf:spi_halfduplex", "spi_master: SPI_DEVICE_HALFDUPLEX mo phong nhu full-duplex");
        if (dev_config->spics_io_num >= 0) vhal_periph_pin_out(dev_config->spics_io_num, 1,
                                                               (dev_config->flags & SPI_DEVICE_POSITIVE_CS) ? 0 : 1);
        *handle = d;
        return ESP_OK;
    }
    return ESP_ERR_NO_MEM;
}

esp_err_t spi_bus_remove_device(spi_device_handle_t handle)
{
    if (handle == NULL || !handle->used) return ESP_ERR_INVALID_ARG;
    handle->used = 0;
    return ESP_OK;
}

static void spi_cs(struct spi_device_t *d, int active)
{
    int pos = (d->cfg.flags & SPI_DEVICE_POSITIVE_CS) != 0;
    if (d->cfg.spics_io_num < 0) return;
    vhal_periph_pin_out(d->cfg.spics_io_num, 1, active ? pos : !pos);
}

static void spi_send_bits(struct spi_device_t *d, uint64_t v, unsigned bits, const char *what)
{
    uint8_t b[8], r[8];
    unsigned i, n;
    if (bits == 0) return;
    if (bits % 8u) {
        char key[32];
        snprintf(key, sizeof key, "idf:spi_bits:%s", what);
        vhal_warn_once(key, "spi_master: pha %s %u bit khong la boi so 8 - lam tron len byte", what, bits);
    }
    n = (bits + 7u) / 8u;
    if (n > 8u) n = 8u;
    for (i = 0; i < n; i++) b[i] = (uint8_t)(v >> (8u * (n - 1u - i)));
    vhal_spi_xfer(spi_wiring_bus(d->host), b, r, n, d->cfg.mode & 3, (d->cfg.flags & SPI_DEVICE_TXBIT_LSBFIRST) != 0, (uint32_t)d->hz);
}

static esp_err_t spi_run(struct spi_device_t *d, spi_transaction_t *t)
{
    size_t nbytes, rbytes, off = 0;
    const uint8_t *tx;
    uint8_t *rx;
    if (d == NULL || !d->used || t == NULL) return ESP_ERR_INVALID_ARG;
    if (t->length % 8u)
        vhal_warn_once("idf:spi_len", "spi_master: length %u bit khong la boi so 8 - lam tron len byte", (unsigned)t->length);
    nbytes = (t->length + 7u) / 8u;
    rbytes = t->rxlength ? (t->rxlength + 7u) / 8u : nbytes;
    tx = (t->flags & SPI_TRANS_USE_TXDATA) ? t->tx_data : (const uint8_t *)t->tx_buffer;
    rx = (t->flags & SPI_TRANS_USE_RXDATA) ? t->rx_data : (uint8_t *)t->rx_buffer;
    if (((t->flags & SPI_TRANS_USE_TXDATA) && nbytes > 4) || ((t->flags & SPI_TRANS_USE_RXDATA) && rbytes > 4))
        return ESP_ERR_INVALID_ARG;
    if (d->cfg.pre_cb) d->cfg.pre_cb(t);
    if (!d->cs_held) spi_cs(d, 1);
    spi_send_bits(d, t->cmd, d->cfg.command_bits, "cmd");
    spi_send_bits(d, t->addr, d->cfg.address_bits, "addr");
    if (!(d->cfg.flags & SPI_DEVICE_NO_DUMMY)) spi_send_bits(d, 0, d->cfg.dummy_bits, "dummy");
    while (off < nbytes || off < rbytes) {
        uint8_t tb[64], rb[64];
        size_t k, total = nbytes > rbytes ? nbytes : rbytes, m = total - off > sizeof tb ? sizeof tb : total - off;
        for (k = 0; k < m; k++) tb[k] = (tx && off + k < nbytes) ? tx[off + k] : 0x00;
        vhal_spi_xfer(spi_wiring_bus(d->host), tb, rb, m, d->cfg.mode & 3,
                      (d->cfg.flags & SPI_DEVICE_TXBIT_LSBFIRST) != 0, (uint32_t)d->hz);
        if (rx) for (k = 0; k < m && off + k < rbytes; k++) rx[off + k] = rb[k];
        off += m;
    }
    d->cs_held = (t->flags & SPI_TRANS_CS_KEEP_ACTIVE) != 0;
    if (!d->cs_held) spi_cs(d, 0);
    if (d->cfg.post_cb) d->cfg.post_cb(t);
    return ESP_OK;
}

esp_err_t spi_device_transmit(spi_device_handle_t handle, spi_transaction_t *trans_desc) { return spi_run(handle, trans_desc); }
esp_err_t spi_device_polling_transmit(spi_device_handle_t handle, spi_transaction_t *trans_desc) { return spi_run(handle, trans_desc); }
esp_err_t spi_device_polling_start(spi_device_handle_t handle, spi_transaction_t *trans_desc, uint32_t ticks_to_wait)
{
    (void)ticks_to_wait;
    return spi_run(handle, trans_desc);
}
esp_err_t spi_device_polling_end(spi_device_handle_t handle, uint32_t ticks_to_wait)
{
    (void)ticks_to_wait;
    return handle ? ESP_OK : ESP_ERR_INVALID_ARG;
}

esp_err_t spi_device_queue_trans(spi_device_handle_t handle, spi_transaction_t *trans_desc, uint32_t ticks_to_wait)
{
    esp_err_t r;
    (void)ticks_to_wait;
    if (handle == NULL || trans_desc == NULL) return ESP_ERR_INVALID_ARG;
    if (handle->qcount >= 8) return ESP_ERR_TIMEOUT;
    r = spi_run(handle, trans_desc);                                /* chạy ngay; kết quả lấy bằng get_trans_result */
    if (r != ESP_OK) return r;
    handle->queued[(handle->qhead + handle->qcount) % 8] = trans_desc;
    handle->qcount++;
    return ESP_OK;
}

esp_err_t spi_device_get_trans_result(spi_device_handle_t handle, spi_transaction_t **trans_desc, uint32_t ticks_to_wait)
{
    (void)ticks_to_wait;
    if (handle == NULL || trans_desc == NULL) return ESP_ERR_INVALID_ARG;
    if (handle->qcount == 0) return ESP_ERR_TIMEOUT;
    *trans_desc = handle->queued[handle->qhead];
    handle->qhead = (handle->qhead + 1) % 8;
    handle->qcount--;
    return ESP_OK;
}

esp_err_t spi_device_acquire_bus(spi_device_handle_t device, uint32_t wait) { (void)wait; return device ? ESP_OK : ESP_ERR_INVALID_ARG; }
void spi_device_release_bus(spi_device_handle_t dev) { (void)dev; }
esp_err_t spi_device_get_actual_freq(spi_device_handle_t handle, int *freq_khz)
{
    if (handle == NULL || freq_khz == NULL) return ESP_ERR_INVALID_ARG;
    *freq_khz = handle->hz / 1000;
    return ESP_OK;
}
