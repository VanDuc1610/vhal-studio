/*
 * vhal_periph.c — Ngoại vi nâng cao (PROJECT_SPEC mục 11):
 *   - Dịch vụ timer/ngắt (vhal_ptimer_*, vhal_timer_*)
 *   - Bus I2C ảo + thiết bị: SSD1306 @0x3C (OLED), LM75 @0x48 (nhiệt độ)
 *   - Bộ giải mã TM1637 (LED 7 đoạn 4 số) từ tín hiệu bit-bang trên 2 dây
 */
#include "vhal.h"
#include "vhal_port.h"
#include "vhal_wiring.h"
#include "vhal_devices.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ======================================================================= */
/* Timer                                                                     */
/* ======================================================================= */

#define VHAL_TIMER_MIN_US   10u
#define VHAL_CATCHUP_MAX    50      /* thời gian thực: số lần bù tối đa mỗi lần thức */

struct vhal_ptimer {
    void (*fn)(void *arg);
    void *arg;
    int isr;
    vhal_mutex_t *m;
    unsigned gen;          /* đổi mỗi lần start/stop: luồng cũ tự thoát */
    int running;
    int periodic;
    uint64_t period_us;
    uint64_t next_us;
    int refs;              /* 1 (chủ sở hữu) + số luồng còn sống */
};

typedef struct {
    vhal_ptimer_t *t;
    unsigned gen;
} ptimer_run_t;

static void ptimer_unref(vhal_ptimer_t *t)
{
    int last;
    vhal_mutex_lock(t->m);
    last = (--t->refs == 0);
    vhal_mutex_unlock(t->m);
    if (last) {
        vhal_mutex_destroy(t->m);
        free(t);
    }
}

static void ptimer_thread(void *p)
{
    ptimer_run_t run = *(ptimer_run_t *)p;
    vhal_ptimer_t *t = run.t;
    free(p);
    for (;;) {
        uint64_t next, period;
        int fires = 1, k, periodic;
        vhal_mutex_lock(t->m);
        if (!t->running || t->gen != run.gen) {
            vhal_mutex_unlock(t->m);
            break;
        }
        next = t->next_us;
        vhal_mutex_unlock(t->m);

        vhal_sleep_until_us(next);

        vhal_mutex_lock(t->m);
        if (!t->running || t->gen != run.gen) {
            vhal_mutex_unlock(t->m);
            break;
        }
        period = t->period_us;
        periodic = t->periodic;
        if (periodic) {
            /* Thời gian thực có thể thức trễ: bù các chu kỳ đã lỡ (đồng hồ ảo: luôn đúng giờ). */
            uint64_t now = vhal_now_us();
            t->next_us += period;
            while (t->next_us <= now && fires < VHAL_CATCHUP_MAX) {
                t->next_us += period;
                fires++;
            }
            if (t->next_us <= now) t->next_us = now + period;
        } else {
            t->running = 0;
        }
        vhal_mutex_unlock(t->m);

        for (k = 0; k < fires; k++) {
            if (t->isr == 1) vhal_isr_enter();
            t->fn(t->arg);
            if (t->isr == 1) vhal_isr_exit();
        }
        if (!periodic) break;
    }
    ptimer_unref(t);
}

vhal_ptimer_t *vhal_ptimer_create(void (*fn)(void *arg), void *arg, int isr)
{
    vhal_ptimer_t *t;
    if (fn == NULL) return NULL;
    t = (vhal_ptimer_t *)calloc(1, sizeof *t);
    if (t == NULL) return NULL;
    t->m = vhal_mutex_create();
    if (t->m == NULL) {
        free(t);
        return NULL;
    }
    t->fn = fn;
    t->arg = arg;
    t->isr = isr;
    t->refs = 1;
    return t;
}

void vhal_ptimer_start(vhal_ptimer_t *t, uint64_t period_us, int periodic)
{
    if (period_us < VHAL_TIMER_MIN_US) {
        vhal_warn_once("timer:min", "Chu ky timer qua ngan (< 10 us): dung 10 us");
        period_us = VHAL_TIMER_MIN_US;
    }
    vhal_ptimer_start_abs(t, vhal_now_us() + period_us, period_us, periodic);
}

void vhal_ptimer_start_abs(vhal_ptimer_t *t, uint64_t first_us, uint64_t period_us, int periodic)
{
    ptimer_run_t *run;
    if (t == NULL) return;
    if (periodic && period_us < VHAL_TIMER_MIN_US) {
        vhal_warn_once("timer:min", "Chu ky timer qua ngan (< 10 us): dung 10 us");
        period_us = VHAL_TIMER_MIN_US;
    }
    run = (ptimer_run_t *)malloc(sizeof *run);
    if (run == NULL) return;
    vhal_mutex_lock(t->m);
    t->gen++;
    t->running = 1;
    t->periodic = periodic;
    t->period_us = period_us;
    t->next_us = first_us;
    t->refs++;
    run->t = t;
    run->gen = t->gen;
    vhal_mutex_unlock(t->m);
    if ((t->isr ? vhal_thread_start_isr(ptimer_thread, run) : vhal_thread_start(ptimer_thread, run)) != 0) {
        free(run);
        vhal_mutex_lock(t->m);
        t->running = 0;
        vhal_mutex_unlock(t->m);
        ptimer_unref(t);
    }
}

void vhal_ptimer_stop(vhal_ptimer_t *t)
{
    if (t == NULL) return;
    vhal_mutex_lock(t->m);
    t->running = 0;
    t->gen++;
    vhal_mutex_unlock(t->m);
}

int vhal_ptimer_running(const vhal_ptimer_t *t)
{
    return t != NULL && t->running;
}

void vhal_ptimer_delete(vhal_ptimer_t *t)
{
    if (t == NULL) return;
    vhal_ptimer_stop(t);
    ptimer_unref(t);
}

/* ---- API timer cho board generic ------------------------------------- */

#define VHAL_TIMERS 4
static vhal_ptimer_t *g_timer[VHAL_TIMERS];
static vhal_timer_cb  g_timer_cb[VHAL_TIMERS];

static void generic_timer_fn(void *arg)
{
    vhal_timer_cb cb = g_timer_cb[(size_t)arg];
    if (cb) cb();
}

int vhal_timer_start(uint8_t id, uint32_t period_us, vhal_timer_cb cb)
{
    if (id >= VHAL_TIMERS || cb == NULL) return -1;
    if (g_timer[id] == NULL) {
        g_timer[id] = vhal_ptimer_create(generic_timer_fn, (void *)(size_t)id, 1);
        if (g_timer[id] == NULL) return -1;
    }
    g_timer_cb[id] = cb;
    vhal_ptimer_start(g_timer[id], period_us, 1);
    return 0;
}

void vhal_timer_stop(uint8_t id)
{
    if (id < VHAL_TIMERS) vhal_ptimer_stop(g_timer[id]);
}

/* ======================================================================= */
/* I2C: bus + thiết bị                                                       */
/* ======================================================================= */

static vhal_mutex_t *g_i2c_mtx;

static void i2c_init_once(void)
{
    /* Gọi lần đầu từ luồng firmware chính (trước khi có task khác dùng I2C). */
    if (g_i2c_mtx == NULL) g_i2c_mtx = vhal_mutex_create();
}

/* ---- LM75 + SSD1306: mô hình ở vhal_devices.c (dùng chung với agent ESP32) ---- */

static vd_lm75_t g_lm75 = { 0, 0, 0x4B00, 0x5000 };   /* như vd_lm75_init */
static vd_bme280_t g_bme = { 0, 0, 0, 0, 0, { 0x80, 0, 0, 0x80, 0, 0, 0x80, 0 }, 0, 0, 0 };   /* như vd_bme280_init */
static vd_bh1750_t g_bh = { 0, 0, 69, 0, 0, 0 };                                            /* như vd_bh1750_init */
static vd_ads1115_t g_ads = { 0, 0, { 0, 0 }, 0x8583, 0x8000, 0x7FFF, 0, 0, 0 };            /* như vd_ads1115_init */
static vd_ina219_t g_ina = { 0, 0, { 0, 0 }, 0x399F, 0, 0 };                                /* như vd_ina219_init */
#define VHAL_INA_SHUNT_MOHM 100                                                              /* R100 trên module */

static void lm75_write(const uint8_t *d, size_t n) { vd_lm75_write(&g_lm75, d, n); }
static void lm75_read(uint8_t *d, size_t n)        { vd_lm75_read(&g_lm75, d, n, vhal_temp_read_mc()); }

static struct {
    vd_ssd_t ssd;
    int used;
    vhal_ptimer_t *refresh;
} g_oled;

static void ssd_refresh(void *arg)
{
    static uint8_t fb[1024];
    int changed;
    (void)arg;
    vhal_mutex_lock(g_i2c_mtx);
    changed = vd_ssd_frame(&g_oled.ssd, fb);
    vhal_mutex_unlock(g_i2c_mtx);
    if (changed) vhal_oled_frame(fb);
}

static void ssd_touch(void)
{
    if (!g_oled.used) {
        g_oled.used = 1;
        vd_ssd_init(&g_oled.ssd);
        /* Màn hình thật tự quét GDDRAM liên tục: ~40 Hz là đủ cho UI và chấm bài.
         * Luồng ưu tiên ngắt -> thứ tự tất định với đồng hồ ảo. */
        g_oled.refresh = vhal_ptimer_create(ssd_refresh, NULL, 1);
        vhal_ptimer_start(g_oled.refresh, 25000u, 1);
    }
}

static void ssd_write(const uint8_t *d, size_t n) { vd_ssd_write(&g_oled.ssd, d, n); }

/* ---- LCD 1602 qua PCF8574 (mô hình ở vhal_devices.c) -------------------- */

static struct {
    vd_lcd_t lcd;
    int used;
    vhal_ptimer_t *refresh;
} g_lcd;

static void lcd_refresh(void *arg)
{
    uint8_t rows[4 * 20], cg[64];
    int bl, on, cr, cc, cm;
    int nr = vhal_wiring()->lcd_rows == 4 ? 4 : 2, nc = nr == 4 ? 20 : 16;     /* F5: LCD 2004 */
    (void)arg;
    vhal_mutex_lock(g_i2c_mtx);
    vd_lcd_view_n(&g_lcd.lcd, nr, nc, rows, &bl, &on, &cr, &cc, &cm);
    memcpy(cg, g_lcd.lcd.cgram, sizeof cg);
    vhal_mutex_unlock(g_i2c_mtx);
    vhal_lcd_emit_n(rows, nr, nc, cg, bl, on, cr, cc, cm);
}

static void lcd_write(const uint8_t *d, size_t n)
{
    size_t i;
    if (!g_lcd.used) {
        g_lcd.used = 1;
        vd_lcd_init(&g_lcd.lcd);
        g_lcd.refresh = vhal_ptimer_create(lcd_refresh, NULL, 1);    /* ~40 Hz như OLED */
        vhal_ptimer_start(g_lcd.refresh, 25000u, 1);
    }
    for (i = 0; i < n; i++) vd_lcd_port_write_at(&g_lcd.lcd, d[i], vhal_now_us(), 1);
}

/* ---- Bus --------------------------------------------------------------- */

/* ---- DS3231 (E4): giờ chạy theo đồng hồ firmware; mốc 2000-01-01 00:00:00 lúc khởi động ---- */

static struct {
    vd_ds3231_t rtc;
    int ready;
} g_rtc;

static void rtc_sync_locked(void)
{
    int64_t secs;
    uint64_t at;
    if (!g_rtc.ready) {
        if (vhal_wiring()->rtc_kind == 1307) vd_ds1307_init(&g_rtc.rtc, 0);     /* F5 (20.3) */
        else vd_ds3231_init(&g_rtc.rtc, 0);
        g_rtc.ready = 1;
    }
    if (vhal__rtc_take_pending(&secs, &at)) vd_ds3231_set(&g_rtc.rtc, secs, at);
}

/* Thiết bị theo đấu dây (vhal.json): địa chỉ có thể đổi, thiết bị có thể bị gỡ.
 * 1 = SSD1306, 2 = LM75, 3 = LCD 1602 (PCF8574), 4 = DS3231. */
static int i2c_dev(uint8_t addr)
{
    const char *d = vhal_wiring_i2c_dev(addr);
    if (d == NULL) return 0;
    if (!strcmp(d, "oled")) return 1;
    if (!strcmp(d, "lm75")) return 2;
    if (!strcmp(d, "ds3231")) return 4;
    if (!strcmp(d, "bme280")) return 5;           /* P2a (32.3) */
    if (!strcmp(d, "bh1750")) return 6;
    if (!strcmp(d, "ads1115")) return 7;          /* P2b (33.3) */
    if (!strcmp(d, "ina219")) return 8;
    if (!strcmp(d, "mcp23017")) return 9;         /* P2c (34.5) */
    if (!strcmp(d, "pca9685")) return 10;
    return 3;
}

/* ---- P2c (34.5): MCP23017 / PCA9685 — linh kiện nối chân mở rộng ---------- */

static struct {
    vhal_mutex_t *m;
    vd_mcp23017_t mcp;
    vd_pca9685_t pca;
    uint16_t pressed;          /* bit i = nút i (trên chân MCP) đang nhấn */
    uint8_t led_mcp;           /* bit i = mức đã gửi của LED i trên chân MCP */
    int led_pca[8];            /* trạng thái đã gửi của LED i trên kênh PCA: 0 tắt, 1..256 duty+1, 1000 sáng hẳn */
    uint32_t servo[18];        /* µs đã gửi của servo i trên kênh PCA (0 = mất xung) */
    int int_sent[2];           /* mức INTA/INTB đã báo (-1 = chưa) */
    int warned_pull;
} g_ext;

typedef struct {
    int n;
    struct { char kind; int slot; uint32_t v; char ep[12]; } e[64];
    int edge_pin[2], edge_lv[2];
} ext_out_t;

static void ext_push(ext_out_t *o, char kind, int slot, uint32_t v, const char *ep)
{
    if (o->n >= 64) return;
    o->e[o->n].kind = kind;
    o->e[o->n].slot = slot;
    o->e[o->n].v = v;
    snprintf(o->e[o->n].ep, sizeof o->e[o->n].ep, "%s", ep);
    o->n++;
}

static void ext_drive_locked(void)
{
    const vhal_wiring_t *w = vhal_wiring();
    uint16_t drv = 0, ext = 0;
    int i;
    for (i = 0; i < w->nbtn; i++) {
        int b = w->btn[i] - VHAL_EXT_MCP, pressed = (g_ext.pressed >> i) & 1;
        if (b < 0 || b > 15) continue;
        if (w->btn_low[i] == 0) {                      /* kích mức cao: linh kiện luôn lái chân */
            drv |= (uint16_t)(1u << b);
            if (pressed) ext |= (uint16_t)(1u << b);
        } else if (pressed) {                          /* kích mức thấp: nhấn kéo về 0, nhả thì hở */
            drv |= (uint16_t)(1u << b);
        }
    }
    vd_mcp23017_drive(&g_ext.mcp, drv, ext);
}

static void ext_init_once(void)
{
    if (g_ext.m == NULL) {
        g_ext.m = vhal_mutex_create();
        vd_mcp23017_init(&g_ext.mcp);
        vd_pca9685_init(&g_ext.pca);
        g_ext.int_sent[0] = g_ext.int_sent[1] = -1;
        ext_drive_locked();
    }
}

static void ext_collect_locked(ext_out_t *o)
{
    const vhal_wiring_t *w = vhal_wiring();
    uint16_t pins = vd_mcp23017_pins(&g_ext.mcp), dir = vd_mcp23017_dir(&g_ext.mcp);
    char ep[12];
    int i, k;
    o->n = 0;
    o->edge_pin[0] = o->edge_pin[1] = -1;
    for (i = 0; i < w->nled && i < 8; i++) {
        int c = w->led[i];
        if (c >= VHAL_EXT_MCP && c < VHAL_EXT_MCP + 16) {
            int b = c - VHAL_EXT_MCP, lv = !((dir >> b) & 1) && ((pins >> b) & 1);   /* chân vào: không lái LED */
            if (lv != ((g_ext.led_mcp >> i) & 1)) {
                g_ext.led_mcp ^= (uint8_t)(1u << i);
                snprintf(ep, sizeof ep, "MCP0:GP%c%d", b < 8 ? 'A' : 'B', b & 7);
                ext_push(o, 'g', i, (uint32_t)lv, ep);
            }
        } else if (c >= VHAL_EXT_PCA && c < VHAL_EXT_PCA + 16) {
            uint32_t us, d;
            int st = vd_pca9685_channel(&g_ext.pca, c - VHAL_EXT_PCA, &us, &d), key;
            key = st == 1 ? (int)d + 1 : st == 2 ? 1000 : 0;
            if (key != g_ext.led_pca[i]) {
                g_ext.led_pca[i] = key;
                snprintf(ep, sizeof ep, "PCA0:%d", c - VHAL_EXT_PCA);
                ext_push(o, 'p', i, st == 1 ? d : st == 2 ? 255u : 0u, ep);
                if (st != 1) ext_push(o, 'g', i, st == 2 ? 1u : 0u, ep);
            }
        }
    }
    for (i = 0; i < w->nservo && i < 18; i++) {
        int c = w->servo[i];
        if (c >= VHAL_EXT_PCA && c < VHAL_EXT_PCA + 16) {
            uint32_t us, d;
            int st = vd_pca9685_channel(&g_ext.pca, c - VHAL_EXT_PCA, &us, &d);
            uint32_t v = st == 1 ? us : 0u;                                  /* full-ON/OFF, SLEEP: mất xung */
            if (v != g_ext.servo[i]) {
                g_ext.servo[i] = v;
                snprintf(ep, sizeof ep, "PCA0:%d", c - VHAL_EXT_PCA);
                ext_push(o, 's', i, v, ep);
            }
        }
    }
    for (k = 0; k < 2; k++) {
        int pin = k ? w->mcp_intb : w->mcp_inta, lv;
        if (pin < 0) continue;
        lv = vd_mcp23017_int(&g_ext.mcp, k);
        if (lv != g_ext.int_sent[k]) {
            if (g_ext.int_sent[k] >= 0) {
                o->edge_pin[k] = pin;
                o->edge_lv[k] = lv;
            }
            g_ext.int_sent[k] = lv;
        }
    }
}

static void ext_flush(const ext_out_t *o)       /* ngoài khóa: phát tin + cạnh EXTI */
{
    int i, k;
    for (i = 0; i < o->n; i++) {
        if (o->e[i].kind == 'g') vhal__gpio_ep((uint8_t)o->e[i].slot, (uint8_t)o->e[i].v, o->e[i].ep);
        else if (o->e[i].kind == 'p') vhal__pwm_ep((uint8_t)o->e[i].slot, (uint8_t)o->e[i].v, o->e[i].ep);
        else vhal__servo_ep((uint8_t)o->e[i].slot, o->e[i].v, o->e[i].ep);
    }
    for (k = 0; k < 2; k++)
        if (o->edge_pin[k] >= 0) vhal__pin_edge(o->edge_pin[k], o->edge_lv[k]);
}

/* Đọc GPIO của MCP: nút kích mức thấp trên chân không bật GPPU thì thả nổi -> cảnh báo một lần */
static void ext_check_pull_locked(void)
{
    const vhal_wiring_t *w = vhal_wiring();
    uint16_t dir = vd_mcp23017_dir(&g_ext.mcp), pu = vd_mcp23017_pullup(&g_ext.mcp);
    int i;
    if (g_ext.warned_pull) return;
    for (i = 0; i < w->nbtn; i++) {
        int b = w->btn[i] - VHAL_EXT_MCP;
        if (b < 0 || b > 15 || w->btn_low[i] == 0 || !((dir >> b) & 1) || ((pu >> b) & 1)) continue;
        g_ext.warned_pull = 1;
        vhal_warn_once("mcp_no_pullup", "MCP23017 GP%c%d (nút %d): chưa bật pull-up GPPU - khi nhả chân thả nổi, đọc sai. "
                       "Ghi bit tương ứng vào GPPU (0x0C/0x0D).", b < 8 ? 'A' : 'B', b & 7, i);
        return;
    }
}

void vhal_periph_ext_btn(int id, int pressed)
{
    ext_out_t o;
    if (id < 0 || id >= 16) return;
    ext_init_once();
    vhal_mutex_lock(g_ext.m);
    if (pressed) g_ext.pressed |= (uint16_t)(1u << id);
    else g_ext.pressed &= (uint16_t)~(1u << id);
    ext_drive_locked();
    ext_collect_locked(&o);
    vhal_mutex_unlock(g_ext.m);
    ext_flush(&o);
}

static void ext_xfer(int dev, const uint8_t *w, size_t wl, uint8_t *r, size_t rl)
{
    ext_out_t o;
    ext_init_once();
    vhal_mutex_lock(g_ext.m);
    if (dev == 9) {
        if (w) vd_mcp23017_write(&g_ext.mcp, w, wl);
        if (r) {
            ext_check_pull_locked();
            vd_mcp23017_read(&g_ext.mcp, r, rl);
        }
    } else {
        if (w) vd_pca9685_write(&g_ext.pca, w, wl);
        if (r) vd_pca9685_read(&g_ext.pca, r, rl);
    }
    ext_collect_locked(&o);
    vhal_mutex_unlock(g_ext.m);
    ext_flush(&o);
}

int vhal_i2c_write(uint8_t addr, const uint8_t *data, size_t len)
{
    vhal_api_cost();                        /* mỗi giao dịch = 1 lần gọi API (thời gian ảo tiến) */
    i2c_init_once();
    int dev = i2c_dev(addr);
    if (!dev) return -1;
    if (len > 0 && data == NULL) return -1;
    if (dev == 9 || dev == 10) {                   /* P2c: khóa riêng, tin ra phát ngoài khóa */
        ext_xfer(dev, data, len, NULL, 0);
        return 0;
    }
    vhal_mutex_lock(g_i2c_mtx);
    if (dev == 1) {
        ssd_touch();
        ssd_write(data, len);
    } else if (dev == 2) {
        lm75_write(data, len);
    } else if (dev == 5 || dev == 6) {            /* P2a: BME280 / BH1750 theo đồng hồ firmware */
        int32_t e[4];
        vhal_env_read(e);
        if (dev == 5) vd_bme280_write(&g_bme, data, len, vhal_now_us(), e[0], e[1], e[2]);
        else vd_bh1750_write(&g_bh, data, len, vhal_now_us(), e[3]);
    } else if (dev == 7 || dev == 8) {            /* P2b: ADS1115 / INA219 */
        int32_t q[6];
        vhal_meas_read(q);
        if (dev == 7) vd_ads1115_write(&g_ads, data, len, vhal_now_us(), q);
        else vd_ina219_write(&g_ina, data, len, q[4], q[5], VHAL_INA_SHUNT_MOHM);
    } else if (dev == 4) {
        uint64_t now = vhal_now_us();
        rtc_sync_locked();
        if (vd_ds3231_write(&g_rtc.rtc, data, len, now)) {
            int64_t secs = vd_ds3231_now(&g_rtc.rtc, now);
            vhal_mutex_unlock(g_i2c_mtx);
            vhal_rtc_emit(secs);                  /* firmware vừa đặt giờ: UI hiện theo */
            return 0;
        }
    } else {
        lcd_write(data, len);
    }
    vhal_mutex_unlock(g_i2c_mtx);
    return 0;
}

int vhal_i2c_read(uint8_t addr, uint8_t *data, size_t len)
{
    vhal_api_cost();
    i2c_init_once();
    int dev = i2c_dev(addr);
    if (!dev) return -1;
    if (len > 0 && data == NULL) return -1;
    if (dev == 9 || dev == 10) {
        ext_xfer(dev, NULL, 0, data, len);
        return 0;
    }
    vhal_mutex_lock(g_i2c_mtx);
    if (dev == 1) {
        size_t i;                           /* byte trạng thái: bit6 = màn hình tắt */
        for (i = 0; i < len; i++) data[i] = g_oled.used ? vd_ssd_status(&g_oled.ssd) : 0x40u;
    } else if (dev == 2) {
        lm75_read(data, len);
    } else if (dev == 5 || dev == 6) {
        int32_t e[4];
        vhal_env_read(e);
        if (dev == 5) vd_bme280_read(&g_bme, data, len, vhal_now_us(), e[0], e[1], e[2]);
        else vd_bh1750_read(&g_bh, data, len, vhal_now_us(), e[3]);
    } else if (dev == 7 || dev == 8) {
        int32_t q[6];
        vhal_meas_read(q);
        if (dev == 7) vd_ads1115_read(&g_ads, data, len, vhal_now_us(), q);
        else vd_ina219_read(&g_ina, data, len, q[4], q[5], VHAL_INA_SHUNT_MOHM);
    } else if (dev == 4) {
        rtc_sync_locked();
        vd_ds3231_read(&g_rtc.rtc, data, len, vhal_now_us(), vhal_temp_read_mc());
    } else {
        size_t i;
        for (i = 0; i < len; i++) data[i] = vd_lcd_port_read(&g_lcd.lcd);
    }
    vhal_mutex_unlock(g_i2c_mtx);
    return 0;
}

int vhal_i2c_write_read(uint8_t addr, const uint8_t *w, size_t wl, uint8_t *r, size_t rl)
{
    if (vhal_i2c_write(addr, w, wl) != 0) return -1;
    return vhal_i2c_read(addr, r, rl);
}

/* ======================================================================= */
/* TM1637                                                                    */
/* ======================================================================= */

static vd_tm_t g_tm = { 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, {0}, {0} };   /* như vd_tm_init */

void vhal_tm1637_lines(int clk, int dio)
{
    if (vd_tm_lines(&g_tm, clk, dio)) vhal_seg7_write(g_tm.disp, (uint8_t)g_tm.on);
}

int vhal_tm1637_dio_read(void)
{
    return vd_tm_dio(&g_tm);
}

/* ======================================================================= */
/* DHT, HC-SR04, servo, LED RGB: shim báo thay đổi chân / PWM (13.6)         */
/* ======================================================================= */

static struct {
    vhal_mutex_t *m;
    vd_dht_t dht;
    vd_sr04_t sr04;
    int dht_ready;
    uint8_t rgb[3];          /* độ sáng kênh theo mức chân (trước khi xử lý common_anode) */
    vd_hx711_t hx[2];        /* E4: cân HX711 (mẫu đầu tiên sau 1 chu kỳ kể từ khởi động) */
    vd_ow_t ow;              /* P3: DS18B20 trên 1-Wire */
    int ow_ready, ow_pull_int, ws_edges;
} g_dev;

static void dev_init_once(void)
{
    if (g_dev.m == NULL) {
        int i;
        g_dev.m = vhal_mutex_create();
        vd_sr04_init(&g_dev.sr04);
        for (i = 0; i < 2; i++) {
            vd_hx711_init(&g_dev.hx[i], i < vhal_wiring()->nhx ? vhal_wiring()->hx[i].rate : 10, 0);
            /* thời gian thực: Windows có thể tạm dừng luồng vài ms giữa 2 lần lái SCK -> chỉ coi là
             * ngủ khi SCK cao > 50 ms (chip thật: 60 µs; đồng hồ ảo giữ đúng datasheet). */
            if (!vhal__clock_is_virtual()) g_dev.hx[i].pd_us = 50000u;
        }
    }
    if (!g_dev.dht_ready) {
        vd_dht_init(&g_dev.dht, vhal_wiring()->dht_type);
        g_dev.dht_ready = 1;
    }
    if (!g_dev.ow_ready) {
        const vhal_wiring_t *w = vhal_wiring();
        vd_ow_init(&g_dev.ow, w->ow_sensors, w->ow_pullup || g_dev.ow_pull_int);
        g_dev.ow_ready = 1;
    }
}

/* P3: board báo cấu hình pull-up trong của chân (pull-up trong thay được điện trở 4,7 kΩ của DS18B20). */
void vhal_periph_pin_pull(int pin, int pullup)
{
    const vhal_wiring_t *w = vhal_wiring();
    if (pin < 0 || pin != w->ow_pin) return;
    dev_init_once();
    vhal_mutex_lock(g_dev.m);
    g_dev.ow_pull_int = pullup != 0;
    g_dev.ow.pull_ok = w->ow_pullup || g_dev.ow_pull_int;
    vhal_mutex_unlock(g_dev.m);
    if (!w->ow_pullup && pullup)
        vhal_warn_once("ow_internal_pullup", "DS18B20: dùng pull-up trong (~40 kΩ) thay điện trở 4,7 kΩ - mạch thật có thể "
                       "không ổn định khi dây dài hoặc nhiều cảm biến");
}

static void rgb_update_locked(void)
{
    const vhal_wiring_t *w = vhal_wiring();
    uint8_t c[3];
    int i;
    for (i = 0; i < 3; i++) c[i] = w->rgb_common_anode ? (uint8_t)(255u - g_dev.rgb[i]) : g_dev.rgb[i];
    vhal_rgb_write(c[0], c[1], c[2]);
}

/* ======================================================================= */
/* P4.0 (42.4): nền SPI — CS do firmware lái bằng GPIO, byte tới thiết bị đang chọn                */
/* ======================================================================= */

static struct {
    vhal_mutex_t *m;
    int ready, cs_low[2];
    vd_max7219_t m72;
    vd_mcp3008_t m38;
} g_spi;

static void spi_lock(void)
{
    if (g_spi.m == NULL) g_spi.m = vhal_mutex_create();
    vhal_mutex_lock(g_spi.m);
    if (!g_spi.ready) {
        vd_max7219_init(&g_spi.m72, vhal_wiring()->m72_count);
        vd_mcp3008_select(&g_spi.m38);
        g_spi.ready = 1;
    }
}

static void m72_publish_unlocked(void)
{
    uint8_t rows[VD_MAX7219_MAX * 8], inten[VD_MAX7219_MAX];
    int k, count;
    spi_lock();
    count = g_spi.m72.count;
    for (k = 0; k < count; k++) {
        vd_max7219_rows(&g_spi.m72, k, rows + k * 8);
        inten[k] = g_spi.m72.m[k].intensity;
    }
    vhal_mutex_unlock(g_spi.m);
    vhal__max7219_emit(rows, inten, count);
}

static void spi_cs_edge(int dev, int low)
{
    int pub = 0;
    spi_lock();
    if (low != g_spi.cs_low[dev]) {
        g_spi.cs_low[dev] = low;
        if (dev == 1 && low) vd_mcp3008_select(&g_spi.m38);
        if (dev == 0 && !low) { vd_max7219_latch(&g_spi.m72); pub = 1; }   /* MAX7219 chốt ở cạnh lên CS */
    }
    vhal_mutex_unlock(g_spi.m);
    if (pub) m72_publish_unlocked();
}

static uint32_t mcp_max_hz(int32_t vdd_mv)       /* 3,6 MHz @5 V, 1,35 MHz @2,7 V, nội suy tuyến tính */
{
    if (vdd_mv >= 5000) return 3600000u;
    if (vdd_mv <= 2700) return 1350000u;
    return (uint32_t)(1350000 + (int64_t)(vdd_mv - 2700) * 2250000 / 2300);
}

int vhal_spi_xfer(int bus, const uint8_t *tx, uint8_t *rx, size_t n, int mode, int lsb_first, uint32_t hz)
{
    static const char *names[2] = { "max7219", "mcp3008" };
    const vhal_wiring_t *w = vhal_wiring();
    uint8_t logrx[64];
    int32_t mv[8];
    int sel[2], d, nsel = 0;
    const char *dev = NULL, *cs = NULL, *dev2 = NULL, *cs2 = NULL;
    size_t i;
    if (n == 0) return 0;
    if (hz == 0) hz = 1000000u;
    vhal__api_cost_us((uint32_t)(((uint64_t)n * 8u * 1000000u + hz - 1u) / hz) + 1u);   /* n × 8 / hz */
    vhal_spi_adc_read(mv);
    spi_lock();
    for (d = 0; d < 2; d++) {
        int csp = d == 0 ? w->m72_cs : w->m38_cs;
        sel[d] = csp >= 0 && g_spi.cs_low[d];
        if (sel[d] && bus != w->spi_bus) {
            sel[d] = 0;
            vhal_warn_once("spi_bus", "[spi_bus] code truyen tren SPI bus %d nhung %s noi o %s (vhal.json): thiet bi khong nhan",
                           bus, names[d], w->spi_name[0] ? w->spi_name : "bus khac");
        }
        if (!sel[d]) continue;
        /* log: thiết bị CS đang chọn (kể cả khi khung bị bỏ do mode/thứ tự bit, 42.5) */
        if (nsel++ == 0) { dev = names[d]; cs = d == 0 ? w->m72_name : w->m38_name; }
        else { dev2 = names[d]; cs2 = d == 0 ? w->m72_name : w->m38_name; }
        if (mode == 1 || mode == 2) {
            char key[24];
            snprintf(key, sizeof key, "spi_mode:%d", d);
            vhal_warn_once(key, "[spi_mode] SPI mode %d: %s lay mau o canh len SCK, can mode 0 (hoac 3) - khung bi bo qua",
                           mode, names[d]);
            sel[d] = 0;
            continue;
        }
        if (lsb_first) {
            char key[24];
            snprintf(key, sizeof key, "spi_bit_order:%d", d);
            vhal_warn_once(key, "[spi_bit_order] %s nhan MSB truoc, code dat LSB first - khung bi bo qua", names[d]);
            sel[d] = 0;
            continue;
        }
        if (hz > (d == 0 ? 10000000u : mcp_max_hz(w->m38_vref))) {
            char key[24];
            snprintf(key, sizeof key, "spi_speed:%d", d);
            vhal_warn_once(key, "[spi_speed] SCK %lu Hz vuot toi da cua %s (%lu Hz): mach that co the doc/ghi sai",
                           (unsigned long)hz, names[d], (unsigned long)(d == 0 ? 10000000u : mcp_max_hz(w->m38_vref)));
        }
    }
    if (nsel == 2)
        vhal_warn_once("spi_cs_conflict", "[spi_cs_conflict] MAX7219 va MCP3008 cung duoc chon (CS cung thap): tren mach that "
                       "hai chip tranh duong MISO");
    for (i = 0; i < n; i++) {
        uint8_t b = tx ? tx[i] : 0xFFu, r = 0xFFu;
        if (sel[0]) vd_max7219_byte(&g_spi.m72, b);           /* DOUT của MAX7219 không nối MISO */
        if (sel[1]) r &= vd_mcp3008_byte(&g_spi.m38, b, mv, w->m38_vref);
        if (rx) rx[i] = r;
        if (i < sizeof logrx) logrx[i] = r;
    }
    vhal_mutex_unlock(g_spi.m);
    vhal__spi_log(bus, dev, cs, dev2, cs2, tx, logrx, n, mode, lsb_first, hz);
    return 0;
}

static int f6_pin_out(int pin, int is_output, int level);    /* F6: cuối file */
static int f6_pin_in(int pin, int *level);
static int f6_pwm(int pin, uint32_t duty255);

void vhal_periph_pin_out(int pin, int is_output, int level)
{
    const vhal_wiring_t *w = vhal_wiring();
    int ch;
    if (pin < 0) return;
    vhal_link_pin_state(pin, is_output, level);         /* G2: chân có dây sang board khác */
    if ((ch = vhal_wiring_spi_cs(pin)) >= 0) {             /* P4.0: CS thiết bị SPI (thấp = chọn) */
        spi_cs_edge(ch, is_output && !level);
        return;
    }
    if (f6_pin_out(pin, is_output, level)) return;
    if ((ch = vhal_wiring_hx_sck(pin)) >= 0) {             /* E4: SCK của HX711 (chân output do MCU lái) */
        int32_t v = vd_hx711_value(w->hx[ch].offset, w->hx[ch].scale, vhal_weight_mg(ch));
        uint64_t now = vhal_now_us();
        dev_init_once();
        vhal_mutex_lock(g_dev.m);
        vd_hx711_sck(&g_dev.hx[ch], is_output && level, now, v);
        vhal_mutex_unlock(g_dev.m);
        return;
    }
    if (pin == w->ws_pin && is_output) {                     /* P3: bit-bang WS2812 tay không mô phỏng được */
        if (++g_dev.ws_edges == 48)
            vhal_warn_once("ws2812_bitbang", "WS2812: bit-bang tay bằng digitalWrite không mô phỏng được ở Mô phỏng "
                           "nhanh - dùng thư viện Adafruit_NeoPixel (shim) hoặc vhal_ws2812_show()");
        return;
    }
    if (pin == w->ow_pin) {                                   /* P3: DS18B20 */
        int32_t t[4];
        uint64_t now = vhal_now_us();
        vhal_ds18b20_temps(t);
        dev_init_once();
        vhal_mutex_lock(g_dev.m);
        vd_ow_mcu(&g_dev.ow, is_output && !level, now, t);
        vhal_mutex_unlock(g_dev.m);
        vhal__time_burst(now + 2000u);    /* khe 1-Wire ~70 µs: đồng hồ co giãn trong lúc giao tiếp */
        return;
    }
    if (pin != w->dht_pin && pin != w->sr04_trig && vhal_wiring_rgb(pin) < 0) return;
    dev_init_once();
    vhal_mutex_lock(g_dev.m);
    if (pin == w->dht_pin) {
        int was = g_dev.dht.active;
        vd_dht_mcu(&g_dev.dht, is_output && !level, vhal_now_us(), vhal_dht_temp_mc(), vhal_dht_hum_mpct());
        if (g_dev.dht.active && !was)       /* trả lời ~4,5 ms: đồng hồ co giãn (thời gian thực) */
            vhal__time_burst(g_dev.dht.t0 + g_dev.dht.edge[g_dev.dht.nedge - 1] + 300u);
    }
    if (pin == w->sr04_trig) {
        uint64_t prev_end = g_dev.sr04.echo_end;
        vd_sr04_trig(&g_dev.sr04, is_output && level, vhal_now_us(), vhal_distance_mm());
        if (g_dev.sr04.echo_end != prev_end) vhal__time_burst(g_dev.sr04.echo_end + 300u);
    }
    if ((ch = vhal_wiring_rgb(pin)) >= 0 && is_output) {
        g_dev.rgb[ch] = level ? 255u : 0u;
        rgb_update_locked();
    }
    vhal_mutex_unlock(g_dev.m);
}

int vhal_periph_pin_in(int pin, int *level)
{
    const vhal_wiring_t *w = vhal_wiring();
    int ch;
    if (pin >= 0 && vhal_link_pin_ext(pin, level)) {      /* G2: mức do board khác lái qua dây */
        vhal_api_cost();
        return 1;
    }
    if (pin >= 0 && (pin == w->mcp_inta || pin == w->mcp_intb) && w->mcp_addr >= 0) {   /* P2c: INTA/INTB */
        vhal_api_cost();
        ext_init_once();
        vhal_mutex_lock(g_ext.m);
        *level = vd_mcp23017_int(&g_ext.mcp, pin == w->mcp_intb);
        vhal_mutex_unlock(g_ext.m);
        return 1;
    }
    if (pin >= 0 && f6_pin_in(pin, level)) return 1;
    if (pin >= 0 && (ch = vhal_wiring_hx_dt(pin)) >= 0) {   /* E4: DT của HX711 */
        uint64_t now = vhal_now_us(), wait = 0;
        dev_init_once();
        vhal_mutex_lock(g_dev.m);
        *level = vd_hx711_dout(&g_dev.hx[ch], now);
        if (*level && !g_dev.hx[ch].reading && g_dev.hx[ch].next_ready > now) wait = g_dev.hx[ch].next_ready - now;
        vhal_mutex_unlock(g_dev.m);
        /* Đồng hồ ảo: vòng while(DT == 1) chờ mẫu (10 mẫu/s) tốn 100 000 lần đọc nếu mỗi lần 1 µs. Chưa có mẫu
         * thì mỗi lần đọc tốn tới 100 µs: code thấy mẫu trễ <= 100 µs (chip giữ mẫu tới khi được đọc). */
        vhal__api_cost_us(wait > 100u ? 100u : wait ? (uint32_t)wait : 1u);
        return 1;
    }
    if (pin >= 0 && pin == w->ow_pin) {                       /* P3: DS18B20 */
        vhal_api_cost();
        dev_init_once();
        vhal_mutex_lock(g_dev.m);
        *level = vd_ow_level(&g_dev.ow, vhal_now_us());
        vhal_mutex_unlock(g_dev.m);
        return 1;
    }
    if (pin < 0 || (pin != w->dht_pin && pin != w->sr04_echo)) return 0;
    vhal_api_cost();       /* mỗi lần đọc tốn 1 µs ảo: vòng chờ while(ReadPin) vẫn tiến ở đồng hồ ảo */
    dev_init_once();
    vhal_mutex_lock(g_dev.m);
    if (pin == w->dht_pin) *level = g_dev.dht.mcu_low ? 0 : vd_dht_level(&g_dev.dht, vhal_now_us());
    else *level = vd_sr04_echo(&g_dev.sr04, vhal_now_us());
    vhal_mutex_unlock(g_dev.m);
    return 1;
}

void vhal_periph_pwm(int pin, uint32_t pulse_us, uint32_t duty255)
{
    int i;
    if (pin < 0) return;
    if (f6_pwm(pin, pulse_us ? duty255 : 0u)) return;
    if ((i = vhal_wiring_servo(pin)) >= 0) vhal_servo_write((uint8_t)i, pulse_us);
    if ((i = vhal_wiring_rgb(pin)) >= 0) {
        dev_init_once();
        vhal_mutex_lock(g_dev.m);
        g_dev.rgb[i] = (uint8_t)(duty255 > 255u ? 255u : duty255);
        rgb_update_locked();
        vhal_mutex_unlock(g_dev.m);
    }
}

long vhal_periph_pulse_in(int pin, int state, uint32_t timeout_us)
{
    const vhal_wiring_t *w = vhal_wiring();
    uint64_t start = vhal_now_us(), t_on, t_off;
    if (pin < 0 || pin != w->sr04_echo || state != 1) return -1;     /* chân khác: shim tự đo */
    dev_init_once();
    vhal_mutex_lock(g_dev.m);
    t_on = g_dev.sr04.echo_start;
    t_off = g_dev.sr04.echo_end;
    vhal_mutex_unlock(g_dev.m);
    /* Arduino-ESP32: timeout tính cho CẢ phép đo kể từ lúc gọi — xung chưa kết thúc kịp (VD HC-SR04 không có
     * vật: ECHO 38 ms với timeout 30 ms) -> 0 sau timeout µs. Khớp agent QEMU (echo_pulse). */
    if (t_off == 0 || t_off <= start || t_on > start + timeout_us || t_off > start + timeout_us) {
        vhal_sleep_until_us(start + timeout_us);
        return 0;
    }
    if (t_on < start) {                 /* đang ở giữa xung: Arduino chờ xung kế tiếp -> hết giờ */
        vhal_sleep_until_us(start + timeout_us);
        return 0;
    }
    vhal_sleep_until_us(t_off);
    return (long)(t_off - t_on);
}

/* ======================================================================= */
/* F6 (PROJECT_SPEC 21.3): motor L298N, stepper ULN2003, 74HC595, encoder KY-040, bàn phím 4x4               */
/* Mô hình ở vhal_devices.c (dùng chung agent QEMU). Khóa riêng: hook ngắt encoder gọi ngoài khóa.          */
/* ======================================================================= */

static struct {
    vhal_mutex_t *m;
    int mot_in[2][2], mot_en_gpio[2], mot_en_pwm[2];  /* mot_en_pwm < 0: EN đang là GPIO / không nối */
    vd_motor_t mot[2];
    vd_stepper_t stp[2];
    unsigned stp_mask[2];
    int stp_dirty[2];
    uint64_t stp_t[2];       /* lúc mask đổi lần cuối (chỉ để chẩn đoán; chốt không chờ đứng yên, vhal_devices.h) */
    int32_t stp_sent[2];
    uint64_t stp_last_us[2];
    vd_sr595_t sr[2];
    int sr_lv[2][3];
    vd_encoder_t enc[2];
    vd_keypad_t kp;
    int joy_sw[2];           /* P1: SW joystick đang nhấn */
    int line_low[8];         /* bàn phím: 0..3 hàng, 4..7 cột, 1 = MCU đang kéo xuống 0 */
    vhal_ptimer_t *tick;     /* 1 ms: cạnh encoder (ngắt) + tin stepper dồn lại */
} g_f6;

static void f6_tick(void *arg);

static void f6_init_once(void)
{
    if (g_f6.m == NULL) {
        int i;
        g_f6.m = vhal_mutex_create();
        for (i = 0; i < 2; i++) {
            g_f6.mot_en_gpio[i] = 1;
            g_f6.mot_en_pwm[i] = -1;
            vd_stepper_init(&g_f6.stp[i]);
            vd_sr595_init(&g_f6.sr[i]);
            vd_encoder_init(&g_f6.enc[i]);
        }
        if (vhal_wiring()->nenc > 0 || vhal_wiring()->nstp > 0) {
            g_f6.tick = vhal_ptimer_create(f6_tick, NULL, 0);
            vhal_ptimer_start(g_f6.tick, 1000u, 1);
        }
    }
}

static int f6_motor_duty(int i)
{
    const vhal_wiring_t *w = vhal_wiring();
    if (w->mot[i].en < 0) return 255;                        /* jumper ENA */
    if (g_f6.mot_en_pwm[i] >= 0) return g_f6.mot_en_pwm[i];
    return g_f6.mot_en_gpio[i] ? 255 : 0;
}

/* Gọi trong khóa; trả mask tin cần phát: bit i = motor i, bit 4+i = stepper i, bit 8+i = 595 i */
static unsigned f6_eval_locked(uint64_t now)
{
    unsigned out = 0;
    int i;
    for (i = 0; i < vhal_wiring()->nmot; i++)
        if (vd_motor_eval(&g_f6.mot[i], g_f6.mot_in[i][0], g_f6.mot_in[i][1], f6_motor_duty(i))) out |= 1u << i;
    for (i = 0; i < vhal_wiring()->nstp; i++)
        if (g_f6.stp_dirty[i]) {                      /* chốt mọi mẫu cuộn đổi (vhal_devices.h: không chờ đứng yên) */
            g_f6.stp_dirty[i] = 0;
            if (vd_stepper_coils(&g_f6.stp[i], g_f6.stp_mask[i]) && now - g_f6.stp_last_us[i] >= 20000u) out |= 1u << (4 + i);
        }
    return out;
}

static void f6_emit(unsigned out, uint64_t now)
{
    int i;
    for (i = 0; i < 2; i++) {
        if (out & (1u << i)) vhal_motor_emit(i, g_f6.mot[i].dir, g_f6.mot[i].duty, g_f6.mot[i].brake);
        if (out & (1u << (4 + i))) {
            g_f6.stp_sent[i] = g_f6.stp[i].pos;
            g_f6.stp_last_us[i] = now;
            vhal_stepper_emit(i, g_f6.stp[i].pos);
        }
        if (out & (1u << (8 + i))) vhal_sr595_emit(i, g_f6.sr[i].q);
    }
}

/* Cạnh encoder đi TỪNG CẠNH MỘT, gọi ngắt ngay sau mỗi cạnh (ngoài khóa): ISR đọc DT thấy đúng mức lúc CLK đổi,
 * kể cả khi timer bị hệ điều hành trễ và nhiều cạnh đến hạn cùng lúc. Đọc chân KHÔNG đẩy mô hình đi tiếp. */
static void f6_tick(void *arg)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i;
    unsigned out = 0;
    uint64_t now = vhal_now_us();
    (void)arg;
    for (i = 0; i < w->nenc; i++) {
        for (;;) {
            uint64_t next;
            int ch, lv_clk, lv_dt;
            vhal_mutex_lock(g_f6.m);
            ch = vd_encoder_step(&g_f6.enc[i], now, &next);
            lv_clk = g_f6.enc[i].clk;
            lv_dt = g_f6.enc[i].dt;
            vhal_mutex_unlock(g_f6.m);
            if (!ch) break;
            if (ch & 1) vhal__pin_edge(w->enc[i].clk, lv_clk);
            if (ch & 2) vhal__pin_edge(w->enc[i].dt, lv_dt);
        }
    }
    vhal_mutex_lock(g_f6.m);
    out = f6_eval_locked(now) & 0xF0u;            /* chốt mẫu cuộn đã đứng yên (bỏ phần motor: không đổi ở đây) */
    for (i = 0; i < w->nstp; i++)                 /* stepper dừng: gửi vị trí cuối còn dồn */
        if (g_f6.stp[i].pos != g_f6.stp_sent[i] && now - g_f6.stp_last_us[i] >= 20000u) out |= 1u << (4 + i);
    vhal_mutex_unlock(g_f6.m);
    f6_emit(out, now);
}

/* Trả 1 nếu chân thuộc F6 (đã xử lý) */
static int f6_pin_out(int pin, int is_output, int level)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i, k, lv = is_output && level;
    unsigned out = 0;
    uint64_t now;
    if (vhal_wiring_f6_out(pin) < 0) return 0;
    f6_init_once();
    now = vhal_now_us();
    vhal_mutex_lock(g_f6.m);
    for (i = 0; i < w->nmot; i++) {
        if (pin == w->mot[i].in1) g_f6.mot_in[i][0] = lv;
        if (pin == w->mot[i].in2) g_f6.mot_in[i][1] = lv;
        if (pin == w->mot[i].en) { g_f6.mot_en_gpio[i] = lv; g_f6.mot_en_pwm[i] = -1; }
    }
    out |= f6_eval_locked(now);                      /* chốt mẫu cuộn cũ đã đứng yên đủ lâu trước khi đổi */
    for (i = 0; i < w->nstp; i++)
        for (k = 0; k < 4; k++)
            if (pin == w->stp[i].in[k]) {
                unsigned m = (g_f6.stp_mask[i] & ~(1u << k)) | ((unsigned)lv << k);
                if (m != g_f6.stp_mask[i]) { g_f6.stp_mask[i] = m; g_f6.stp_dirty[i] = 1; g_f6.stp_t[i] = now; }
            }
    for (i = 0; i < w->nsr; i++) {
        if (pin == w->sr[i].ds) g_f6.sr_lv[i][0] = lv;
        if (pin == w->sr[i].sh) g_f6.sr_lv[i][1] = lv;
        if (pin == w->sr[i].st) g_f6.sr_lv[i][2] = lv;
        if (pin == w->sr[i].ds || pin == w->sr[i].sh || pin == w->sr[i].st)
            if (vd_sr595_pins(&g_f6.sr[i], g_f6.sr_lv[i][0], g_f6.sr_lv[i][1], g_f6.sr_lv[i][2])) out |= 1u << (8 + i);
    }
    for (k = 0; k < 4; k++) {
        if (pin == w->kp_row[k]) g_f6.line_low[k] = is_output && !level;
        if (pin == w->kp_col[k]) g_f6.line_low[4 + k] = is_output && !level;
    }
    out |= f6_eval_locked(now);
    vhal_mutex_unlock(g_f6.m);
    f6_emit(out, now);
    return 1;
}

static int f6_pin_in(int pin, int *level)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i, k;
    if (vhal_wiring_f6_in(pin) < 0) return 0;
    f6_init_once();
    vhal_api_cost();
    vhal_mutex_lock(g_f6.m);
    *level = 1;
    for (i = 0; i < w->nenc; i++) {
        if (pin == w->enc[i].clk) *level = g_f6.enc[i].clk;
        else if (pin == w->enc[i].dt) *level = g_f6.enc[i].dt;
        else if (pin == w->enc[i].sw) *level = g_f6.enc[i].sw ? 0 : 1;
    }
    for (i = 0; i < w->njoy; i++) if (pin == w->joy[i].sw) *level = g_f6.joy_sw[i] ? 0 : 1;   /* KY-023: nhấn = GND */
    for (k = 0; k < 4; k++) {
        if (pin == w->kp_row[k]) *level = vd_keypad_line(&g_f6.kp, k, g_f6.line_low);
        if (pin == w->kp_col[k]) *level = vd_keypad_line(&g_f6.kp, 4 + k, g_f6.line_low);
    }
    vhal_mutex_unlock(g_f6.m);
    return 1;
}

static int f6_pwm(int pin, uint32_t duty255)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i, hit = 0;
    unsigned out;
    uint64_t now;
    for (i = 0; i < w->nmot; i++) if (pin == w->mot[i].en) hit = 1;
    if (!hit) return 0;
    f6_init_once();
    now = vhal_now_us();
    vhal_mutex_lock(g_f6.m);
    for (i = 0; i < w->nmot; i++) if (pin == w->mot[i].en) g_f6.mot_en_pwm[i] = (int)(duty255 > 255u ? 255u : duty255);
    out = f6_eval_locked(now);
    vhal_mutex_unlock(g_f6.m);
    f6_emit(out, now);
    return 1;
}

void vhal_periph_encoder(int id, int32_t steps)
{
    if (id < 0 || id >= vhal_wiring()->nenc || steps == 0) return;
    f6_init_once();
    vhal_mutex_lock(g_f6.m);
    vd_encoder_add(&g_f6.enc[id], steps, vhal_now_us());
    vhal_mutex_unlock(g_f6.m);
}

void vhal_periph_encoder_sw(int id, int pressed)
{
    int pin;
    if (id < 0 || id >= vhal_wiring()->nenc) return;
    f6_init_once();
    vhal_mutex_lock(g_f6.m);
    pressed = pressed ? 1 : 0;
    if (g_f6.enc[id].sw == pressed) { vhal_mutex_unlock(g_f6.m); return; }
    g_f6.enc[id].sw = pressed;
    pin = vhal_wiring()->enc[id].sw;
    vhal_mutex_unlock(g_f6.m);
    if (pin >= 0) vhal__pin_edge(pin, pressed ? 0 : 1);
}

void vhal_periph_joystick_sw(int id, int pressed)
{
    int pin;
    if (id < 0 || id >= vhal_wiring()->njoy) return;
    f6_init_once();
    vhal_mutex_lock(g_f6.m);
    pressed = pressed ? 1 : 0;
    if (g_f6.joy_sw[id] == pressed) { vhal_mutex_unlock(g_f6.m); return; }
    g_f6.joy_sw[id] = pressed;
    pin = vhal_wiring()->joy[id].sw;
    vhal_mutex_unlock(g_f6.m);
    if (pin >= 0) vhal__pin_edge(pin, pressed ? 0 : 1);
}

void vhal_periph_keypad(int key, int pressed)
{
    if (key < 0 || key > 15 || vhal_wiring()->kp_row[0] < 0) return;
    f6_init_once();
    vhal_mutex_lock(g_f6.m);
    if (pressed) g_f6.kp.pressed |= (uint16_t)(1u << key);
    else g_f6.kp.pressed &= (uint16_t)~(1u << key);
    vhal_mutex_unlock(g_f6.m);
}
