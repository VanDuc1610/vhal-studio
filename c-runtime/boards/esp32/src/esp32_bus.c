/*
 * esp32_bus.c — G3 (PROJECT_SPEC 25.3): I2C ra dây (dùng chung Wire và driver IDF) + TWAI (CAN) của ESP32.
 *
 * TWAI: khung đi qua transceiver + dây CANH/CANL (vhal_link_can_*). Bitrate như chip; bộ lọc chấp nhận
 * (single/dual) áp dụng; hàng đợi nhận rx_queue_len (đầy: rx_missed); TEC tăng 8 mỗi lỗi ACK tới error passive
 * (ngoại lệ ACK của chuẩn CAN), có alert như driver thật.
 */
#include "driver/twai.h"
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdio.h>
#include <string.h>

/* ======================================================================= */
/* I2C                                                                      */
/* ======================================================================= */
const char *esp32_i2c_port(int num) { return num == 1 ? "I2C1" : "I2C0"; }

void esp32_i2c_cfg(int num, int sda, int scl, uint32_t hz, int addr7)
{
    char s[16], c[16];
    if (sda < 0 || scl < 0) return;
    esp32_pin_name(sda, s);          /* M3: "A4"/"D20" trên AVR, "GPIO21" trên ESP32 */
    esp32_pin_name(scl, c);
    vhal_link_i2c_cfg(esp32_i2c_port(num), s, c, hz ? hz : 100000u, addr7);
}

int esp32_i2c_route(int num, int sda, int scl, int *local_ok)
{
    *local_ok = sda == ESP32_I2C_SDA_GPIO && scl == ESP32_I2C_SCL_GPIO && sda >= 0;
    if (vhal_link_i2c_has(esp32_i2c_port(num))) return 1;
    if (*local_ok) return 1;
    {
        char key[48];
        snprintf(key, sizeof key, "esp32:i2cpins:%d:%d", sda, scl);
        if (ESP32_I2C_SDA_GPIO < 0)
            vhal_warn_once(key, "Khong co thiet bi I2C ao nao duoc dau (vhal.json: i2c = false) va bus SDA=GPIO%d "
                           "SCL=GPIO%d khong co day sang board khac: moi giao dich NACK", sda, scl);
        else
            vhal_warn_once(key, "I2C tren SDA=GPIO%d SCL=GPIO%d nhung thiet bi I2C ao noi SDA=GPIO%d SCL=GPIO%d "
                           "-> moi giao dich se NACK", sda, scl, ESP32_I2C_SDA_GPIO, ESP32_I2C_SCL_GPIO);
    }
    return 0;
}

/* ======================================================================= */
/* TWAI                                                                     */
/* ======================================================================= */
#define TWAI_RXQ_MAX 64

static struct {
    int installed, running;
    twai_general_config_t g;
    twai_timing_config_t t;
    twai_filter_config_t f;
    uint32_t bitrate;
    int linked, registered;
    twai_message_t rxq[TWAI_RXQ_MAX];
    uint32_t rx_head, rx_count, rx_len;
    uint32_t alerts, alerts_enabled;
    uint32_t tec, rec, tx_failed, rx_missed, bus_errors;
    void (*hook)(void *);
    void *hook_ctx;
} s_tw;

static uint32_t twai_rate(const twai_timing_config_t *t)
{
    uint32_t tq = 1u + t->tseg_1 + t->tseg_2;
    if (t->quanta_resolution_hz) return t->quanta_resolution_hz / tq;
    return 80000000u / (t->brp ? t->brp : 1u) / tq;
}

uint32_t vhal_twai_bitrate(void) { return s_tw.bitrate; }

void vhal_twai_set_rx_hook(void (*fn)(void *ctx), void *ctx)
{
    vhal_isr_enter();
    s_tw.hook = fn;
    s_tw.hook_ctx = ctx;
    vhal_isr_exit();
}

void vhal_twai_set_filter(uint32_t code, uint32_t mask, bool single)
{
    vhal_isr_enter();
    s_tw.f.acceptance_code = code;
    s_tw.f.acceptance_mask = mask;
    s_tw.f.single_filter = single;
    vhal_isr_exit();
}

static void tw_raise(uint32_t a) { s_tw.alerts |= a & s_tw.alerts_enabled; }

/* Bộ lọc chấp nhận kiểu SJA1000: bit mask = 1 là bỏ qua */
static int twai_accept(const vhal_can_frame_t *fr)
{
    uint32_t code = s_tw.f.acceptance_code, mask = s_tw.f.acceptance_mask, bits;
    if (s_tw.f.single_filter) {
        if (fr->ext) {
            bits = (fr->id << 3) | (fr->rtr ? 4u : 0u);
            mask |= 3u;
        } else {
            bits = (fr->id << 21) | (fr->rtr ? (1u << 20) : 0u)
                 | ((uint32_t)(fr->dlc > 0 ? fr->data[0] : 0) << 8) | (uint32_t)(fr->dlc > 1 ? fr->data[1] : 0);
            mask |= 0x000F0000u;
            if (fr->dlc < 1 || fr->rtr) mask |= 0xFF00u;
            if (fr->dlc < 2 || fr->rtr) mask |= 0x00FFu;
        }
        return ((bits ^ code) & ~mask) == 0;
    }
    /* dual: hai bộ lọc 16 bit trên phần ID (bỏ qua byte dữ liệu) */
    {
        uint32_t f1c = code >> 16, f1m = mask >> 16, f2c = code & 0xFFFFu, f2m = mask & 0xFFFFu, b16;
        if (fr->ext) b16 = (fr->id >> 13) & 0xFFFFu;
        else b16 = ((fr->id << 5) | (fr->rtr ? 0x10u : 0u)) & 0xFFF0u;
        if (!fr->ext) {
            f1m |= 0xFu;
            f2m |= 0xFu;
        }
        return ((b16 ^ f1c) & ~f1m & 0xFFFFu) == 0 || ((b16 ^ f2c) & ~f2m & 0xFFFFu) == 0;
    }
}

static void tec_add(uint32_t n)
{
    uint32_t before = s_tw.tec;
    if (s_tw.tec < 128) s_tw.tec += n;                 /* lỗi ACK không đẩy quá error passive */
    s_tw.bus_errors++;
    tw_raise(TWAI_ALERT_BUS_ERROR);
    if (before < 96 && s_tw.tec >= 96) tw_raise(TWAI_ALERT_ABOVE_ERR_WARN);
    if (before < 128 && s_tw.tec >= 128) tw_raise(TWAI_ALERT_ERR_PASS);
}

static void twai_push(const vhal_can_frame_t *fr)
{
    twai_message_t *m;
    void (*hook)(void *);
    void *ctx;
    if (!s_tw.running) return;
    if (s_tw.rec > 0) s_tw.rec--;
    if (!twai_accept(fr)) return;
    if (s_tw.rx_count >= s_tw.rx_len) {
        s_tw.rx_missed++;
        tw_raise(TWAI_ALERT_RX_QUEUE_FULL);
        return;
    }
    m = &s_tw.rxq[(s_tw.rx_head + s_tw.rx_count) % TWAI_RXQ_MAX];
    memset(m, 0, sizeof *m);
    m->extd = fr->ext ? 1u : 0u;
    m->rtr = fr->rtr ? 1u : 0u;
    m->identifier = fr->id;
    m->data_length_code = (uint8_t)fr->dlc;
    memcpy(m->data, fr->data, 8);
    s_tw.rx_count++;
    tw_raise(TWAI_ALERT_RX_DATA);
    hook = s_tw.hook;
    ctx = s_tw.hook_ctx;
    if (hook != NULL) hook(ctx);                   /* CAN.h onReceive (ngữ cảnh ngắt) */
}

static void twai_bus_in(const vhal_can_frame_t *fr, const char *what, void *ctx)
{
    (void)ctx;
    vhal_isr_enter();
    if (fr != NULL) twai_push(fr);
    else if (what != NULL && strcmp(what, "no_ack") == 0 && s_tw.running && s_tw.g.mode == TWAI_MODE_NORMAL) tec_add(8);
    vhal_isr_exit();
}

esp_err_t twai_driver_install(const twai_general_config_t *g, const twai_timing_config_t *t, const twai_filter_config_t *f)
{
    if (g == NULL || t == NULL || f == NULL) return ESP_ERR_INVALID_ARG;
    if (s_tw.installed) return ESP_ERR_INVALID_STATE;
    if (g->tx_io < 0 || g->rx_io < 0 || (t->brp == 0 && t->quanta_resolution_hz == 0)) return ESP_ERR_INVALID_ARG;
    vhal_isr_enter();
    memset(&s_tw.rxq, 0, sizeof s_tw.rxq);
    s_tw.g = *g;
    s_tw.t = *t;
    s_tw.f = *f;
    s_tw.bitrate = twai_rate(t);
    s_tw.rx_len = g->rx_queue_len == 0 ? 1u : g->rx_queue_len > TWAI_RXQ_MAX ? TWAI_RXQ_MAX : g->rx_queue_len;
    s_tw.rx_head = s_tw.rx_count = 0;
    s_tw.alerts = 0;
    s_tw.alerts_enabled = g->alerts_enabled;
    s_tw.tec = s_tw.rec = s_tw.tx_failed = s_tw.rx_missed = s_tw.bus_errors = 0;
    s_tw.installed = 1;
    s_tw.running = 0;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_driver_uninstall(void)
{
    if (!s_tw.installed || s_tw.running) return ESP_ERR_INVALID_STATE;
    s_tw.installed = 0;
    return ESP_OK;
}

esp_err_t twai_start(void)
{
    char tx[16], rx[16];
    if (!s_tw.installed || s_tw.running) return ESP_ERR_INVALID_STATE;
    if (!s_tw.registered) {
        vhal_link_can_handler("TWAI", twai_bus_in, NULL);
        s_tw.registered = 1;
    }
    snprintf(tx, sizeof tx, "GPIO%d", (int)s_tw.g.tx_io);
    snprintf(rx, sizeof rx, "GPIO%d", (int)s_tw.g.rx_io);
    s_tw.linked = vhal_link_can_has("TWAI")
               && vhal_link_can_cfg("TWAI", tx, rx, s_tw.bitrate,
                                    s_tw.g.mode == TWAI_MODE_LISTEN_ONLY ? "silent" : "normal");
    if (!s_tw.linked && !vhal_link_can_has("TWAI"))
        vhal_warn_deferred("esp32:twai:nolink", "TWAI khong co transceiver/day CAN sang board khac: "
                           "khung gui di khong ai nhan (loi ACK)");
    vhal_isr_enter();
    s_tw.running = 1;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_stop(void)
{
    if (!s_tw.running) return ESP_ERR_INVALID_STATE;
    vhal_isr_enter();
    s_tw.running = 0;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_transmit(const twai_message_t *m, TickType_t ticks)
{
    vhal_can_frame_t fr;
    (void)ticks;
    if (m == NULL || m->data_length_code > TWAI_FRAME_MAX_DLC) return ESP_ERR_INVALID_ARG;
    if (!s_tw.running) return ESP_ERR_INVALID_STATE;
    if (s_tw.g.mode == TWAI_MODE_LISTEN_ONLY) return ESP_ERR_NOT_SUPPORTED;
    memset(&fr, 0, sizeof fr);
    fr.ext = m->extd;
    fr.rtr = m->rtr;
    fr.id = m->identifier & (fr.ext ? TWAI_EXTD_ID_MASK : TWAI_STD_ID_MASK);
    fr.dlc = m->data_length_code;
    if (!fr.rtr) memcpy(fr.data, m->data, m->data_length_code);
    vhal_api_cost();
    if (s_tw.linked) vhal_link_can_tx("TWAI", fr.id, fr.ext, fr.rtr, fr.dlc, fr.data);
    vhal_isr_enter();
    if (!s_tw.linked && s_tw.g.mode == TWAI_MODE_NORMAL) {
        tec_add(8);                                   /* không dây: không ai ACK */
        if (m->ss) {
            s_tw.tx_failed++;
            tw_raise(TWAI_ALERT_TX_FAILED);
        }
    } else {
        if (s_tw.tec > 0) s_tw.tec--;
        tw_raise(TWAI_ALERT_TX_SUCCESS | TWAI_ALERT_TX_IDLE);
    }
    if (m->self) twai_push(&fr);                      /* tự nhận (self reception) */
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_receive(twai_message_t *m, TickType_t ticks)
{
    TickType_t t0 = xTaskGetTickCount();
    if (m == NULL) return ESP_ERR_INVALID_ARG;
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    for (;;) {
        vhal_isr_enter();
        if (s_tw.rx_count > 0) {
            *m = s_tw.rxq[s_tw.rx_head];
            s_tw.rx_head = (s_tw.rx_head + 1) % TWAI_RXQ_MAX;
            s_tw.rx_count--;
            vhal_isr_exit();
            return ESP_OK;
        }
        vhal_isr_exit();
        if (ticks == 0 || (ticks != portMAX_DELAY && xTaskGetTickCount() - t0 >= ticks)) return ESP_ERR_TIMEOUT;
        vTaskDelay(1);
    }
}

esp_err_t twai_read_alerts(uint32_t *alerts, TickType_t ticks)
{
    TickType_t t0 = xTaskGetTickCount();
    if (alerts == NULL) return ESP_ERR_INVALID_ARG;
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    for (;;) {
        vhal_isr_enter();
        if (s_tw.alerts) {
            *alerts = s_tw.alerts;
            s_tw.alerts = 0;
            vhal_isr_exit();
            return ESP_OK;
        }
        vhal_isr_exit();
        if (ticks == 0 || (ticks != portMAX_DELAY && xTaskGetTickCount() - t0 >= ticks)) {
            *alerts = 0;
            return ESP_ERR_TIMEOUT;
        }
        vTaskDelay(1);
    }
}

esp_err_t twai_reconfigure_alerts(uint32_t en, uint32_t *cur)
{
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    vhal_isr_enter();
    if (cur) *cur = s_tw.alerts;
    s_tw.alerts_enabled = en;
    s_tw.alerts &= en;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_initiate_recovery(void)
{
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    vhal_isr_enter();
    s_tw.tec = s_tw.rec = 0;
    tw_raise(TWAI_ALERT_BUS_RECOVERED);
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_get_status_info(twai_status_info_t *st)
{
    if (st == NULL) return ESP_ERR_INVALID_ARG;
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    vhal_isr_enter();
    memset(st, 0, sizeof *st);
    st->state = s_tw.running ? TWAI_STATE_RUNNING : TWAI_STATE_STOPPED;
    st->msgs_to_rx = s_tw.rx_count;
    st->tx_error_counter = s_tw.tec;
    st->rx_error_counter = s_tw.rec;
    st->tx_failed_count = s_tw.tx_failed;
    st->rx_missed_count = s_tw.rx_missed;
    st->bus_error_count = s_tw.bus_errors;
    vhal_isr_exit();
    return ESP_OK;
}

esp_err_t twai_clear_transmit_queue(void) { return s_tw.installed ? ESP_OK : ESP_ERR_INVALID_STATE; }

esp_err_t twai_clear_receive_queue(void)
{
    if (!s_tw.installed) return ESP_ERR_INVALID_STATE;
    vhal_isr_enter();
    s_tw.rx_count = 0;
    vhal_isr_exit();
    return ESP_OK;
}
