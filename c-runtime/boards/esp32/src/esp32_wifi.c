/*
 * esp32_wifi.c — Wi-Fi tối thiểu + ESP-NOW (G4a, PROJECT_SPEC 27.2) cho ESP-IDF và Arduino.
 *
 * Như chip thật:
 *   - esp_now_init cần Wi-Fi đã start (IDF esp_wifi_start, Arduino WiFi.mode(WIFI_STA));
 *   - gửi tới MAC chưa add_peer (kể cả FF:FF:FF:FF:FF:FF) -> ESP_ERR_ESPNOW_NOT_FOUND;
 *   - peer có channel khác kênh hiện tại -> ESP_ERR_ESPNOW_CHAN; > 250 byte -> ESP_ERR_ESPNOW_ARG;
 *   - tối đa 20 peer, 6 peer mã hóa; broadcast không mã hóa được.
 * Kết quả gửi (espnow_sent) và gói nhận (espnow_rx) do bridge quyết định; callback người dùng chạy trên
 * một luồng riêng ("Wi-Fi task"), không chạy trên luồng đọc stdin.
 */
#include <stdio.h>
#include <string.h>
#include "vhal_port.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "esp_mac.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "nvs_flash.h"

#define EN_QUEUE   64
#define EN_PENDING 64

typedef struct { int kind; uint8_t a[6], b[6]; uint8_t data[ESP_NOW_MAX_DATA_LEN]; int len, rssi, ok; } en_event_t;
typedef struct { uint8_t mac[6]; uint8_t lmk[16]; int enc, channel, used; } en_peer_t;

static vhal_mutex_t *s_mx;
static int s_wifi_init, s_wifi_started, s_channel = 1, s_on, s_task;
static wifi_mode_t s_mode = WIFI_MODE_NULL;
static en_peer_t s_peers[ESP_NOW_MAX_TOTAL_PEER_NUM];
static uint8_t s_pmk[16] = {'p', 'm', 'k', '1', '2', '3', '4', '5', '6', '7', '8', '9', '0', '1', '2', '3'};
static esp_now_recv_cb_t s_recv;
static vhal_esp_now_recv_legacy_t s_recv_legacy;
static esp_now_send_cb_t s_sent;
static vhal_esp_now_send_txinfo_t s_sent_txinfo;
static en_event_t s_q[EN_QUEUE];
static int s_qh, s_qn;
static struct { long id; uint8_t mac[6]; } s_pend[EN_PENDING];
static int s_pend_i;


static void lk(void)
{
    if (s_mx == NULL) s_mx = vhal_mutex_create();
    vhal_mutex_lock(s_mx);
}
static void ulk(void) { vhal_mutex_unlock(s_mx); }

static uint32_t fnv(const uint8_t *d, size_t n)
{
    uint32_t h = 2166136261u;
    size_t i;
    for (i = 0; i < n; i++) h = (h ^ d[i]) * 16777619u;
    return h;
}

static int is_bcast(const uint8_t *m)
{
    static const uint8_t ff[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    return memcmp(m, ff, 6) == 0;
}

static en_peer_t *find_peer(const uint8_t *mac)
{
    int i;
    for (i = 0; i < ESP_NOW_MAX_TOTAL_PEER_NUM; i++)
        if (s_peers[i].used && memcmp(s_peers[i].mac, mac, 6) == 0) return &s_peers[i];
    return NULL;
}

/* gọi khi đang giữ khóa */
static void emit_cfg(void)
{
    vhal_espnow_peer_t p[ESP_NOW_MAX_TOTAL_PEER_NUM];
    char pmk[12];
    int i, n = 0;
    for (i = 0; i < ESP_NOW_MAX_TOTAL_PEER_NUM; i++) {
        if (!s_peers[i].used) continue;
        memcpy(p[n].mac, s_peers[i].mac, 6);
        p[n].enc = s_peers[i].enc;
        p[n].lmk_hash = fnv(s_peers[i].lmk, 16);
        p[n].channel = s_peers[i].channel;
        n++;
    }
    snprintf(pmk, sizeof pmk, "%08lx", (unsigned long)fnv(s_pmk, 16));
    vhal_espnow_cfg(s_on, s_channel, p, n, pmk);
}

/* ---- "Wi-Fi task": gọi callback người dùng ---- */
static void wifi_task(void *arg)
{
    (void)arg;
    for (;;) {
        en_event_t ev;
        int have = 0;
        esp_now_recv_cb_t rcb;
        vhal_esp_now_recv_legacy_t rcb2;
        esp_now_send_cb_t scb;
        vhal_esp_now_send_txinfo_t scb2;
        lk();
        if (s_qn > 0) {
            ev = s_q[s_qh];
            s_qh = (s_qh + 1) % EN_QUEUE;
            s_qn--;
            have = 1;
        }
        rcb = s_recv;
        rcb2 = s_recv_legacy;
        scb = s_sent;
        scb2 = s_sent_txinfo;
        ulk();
        if (!have) {
            vhal_sleep_ms(1);
            continue;
        }
        if (ev.kind == 0) {                        /* nhận */
            wifi_pkt_rx_ctrl_t ctrl;
            esp_now_recv_info_t info;
            memset(&ctrl, 0, sizeof ctrl);
            ctrl.rssi = ev.rssi;
            ctrl.channel = (unsigned)s_channel & 0xFu;
            ctrl.sig_len = (unsigned)ev.len;
            info.src_addr = ev.a;
            info.des_addr = ev.b;
            info.rx_ctrl = &ctrl;
            if (rcb) rcb(&info, ev.data, ev.len);
            else if (rcb2) rcb2(ev.a, ev.data, ev.len);
        } else {                                   /* kết quả gửi */
            esp_now_send_status_t st = ev.ok ? ESP_NOW_SEND_SUCCESS : ESP_NOW_SEND_FAIL;
            if (scb) scb(ev.a, st);
            else if (scb2) {
                uint8_t me[6];
                wifi_tx_info_t ti;
                vhal_wifi_mac(me);
                memset(&ti, 0, sizeof ti);
                ti.des_addr = ev.a;
                ti.src_addr = me;
                ti.ifidx = WIFI_IF_STA;
                scb2(&ti, st);
            }
        }
    }
}

static void push(const en_event_t *ev)
{
    lk();
    if (s_qn < EN_QUEUE) {
        s_q[(s_qh + s_qn) % EN_QUEUE] = *ev;
        s_qn++;
    }
    ulk();
}

static void on_rx(const uint8_t src[6], const uint8_t dst[6], const uint8_t *data, size_t len, int rssi, void *ctx)
{
    en_event_t ev;
    int on;
    (void)ctx;
    lk();
    on = s_on;
    ulk();
    if (!on) return;
    memset(&ev, 0, sizeof ev);
    ev.kind = 0;
    memcpy(ev.a, src, 6);
    memcpy(ev.b, dst, 6);
    ev.len = (int)(len > ESP_NOW_MAX_DATA_LEN ? ESP_NOW_MAX_DATA_LEN : len);
    memcpy(ev.data, data, (size_t)ev.len);
    ev.rssi = rssi;
    push(&ev);
}

static void on_sent(long id, int ok, void *ctx)
{
    en_event_t ev;
    int i, found = 0;
    (void)ctx;
    memset(&ev, 0, sizeof ev);
    ev.kind = 1;
    ev.ok = ok;
    lk();
    for (i = 0; i < EN_PENDING; i++)
        if (s_pend[i].id == id) {
            memcpy(ev.a, s_pend[i].mac, 6);
            s_pend[i].id = 0;
            found = 1;
            break;
        }
    ulk();
    if (found) push(&ev);
}

/* ---- Wi-Fi ---- */
int vhal_wifi_channel(void) { return s_channel; }
int vhal_wifi_started(void) { return s_wifi_started; }

esp_err_t esp_wifi_init(const wifi_init_config_t *config)
{
    (void)config;
    lk();
    s_wifi_init = 1;
    ulk();
    return ESP_OK;
}

esp_err_t esp_wifi_deinit(void)
{
    lk();
    s_wifi_init = s_wifi_started = 0;
    ulk();
    return ESP_OK;
}

esp_err_t esp_wifi_set_mode(wifi_mode_t mode)
{
    if (mode >= WIFI_MODE_MAX) return ESP_ERR_INVALID_ARG;
    lk();
    s_mode = mode;
    ulk();
    return s_wifi_init ? ESP_OK : ESP_ERR_WIFI_NOT_INIT;
}

esp_err_t esp_wifi_get_mode(wifi_mode_t *mode)
{
    if (mode == NULL) return ESP_ERR_INVALID_ARG;
    *mode = s_mode;
    return s_wifi_init ? ESP_OK : ESP_ERR_WIFI_NOT_INIT;
}

void vhal_esp32_wifi_started(void);      /* esp32_net.c: phát WIFI_EVENT_STA_START */

esp_err_t esp_wifi_start(void)
{
    int was;
    if (!s_wifi_init) return ESP_ERR_WIFI_NOT_INIT;
    lk();
    was = s_wifi_started;
    s_wifi_started = 1;
    ulk();
    if (!was && (s_mode == WIFI_MODE_STA || s_mode == WIFI_MODE_APSTA)) vhal_esp32_wifi_started();
    return ESP_OK;
}

esp_err_t esp_wifi_stop(void)
{
    lk();
    s_wifi_started = 0;
    ulk();
    return ESP_OK;
}

esp_err_t esp_wifi_set_storage(wifi_storage_t storage) { (void)storage; return ESP_OK; }
esp_err_t esp_wifi_set_ps(wifi_ps_type_t type) { (void)type; return ESP_OK; }
esp_err_t esp_wifi_set_protocol(wifi_interface_t ifx, uint8_t bm) { (void)ifx; (void)bm; return ESP_OK; }
esp_err_t esp_wifi_set_promiscuous(bool en) { (void)en; return ESP_OK; }
esp_err_t esp_wifi_set_max_tx_power(int8_t power) { (void)power; return ESP_OK; }
esp_err_t esp_wifi_config_espnow_rate(wifi_interface_t ifx, wifi_phy_rate_t rate) { (void)ifx; (void)rate; return ESP_OK; }

esp_err_t esp_wifi_set_channel(uint8_t primary, wifi_second_chan_t second)
{
    (void)second;
    if (primary < 1 || primary > 14) return ESP_ERR_INVALID_ARG;
    if (!s_wifi_init) return ESP_ERR_WIFI_NOT_INIT;
    lk();
    if (s_channel != primary) {
        s_channel = primary;
        if (s_on) emit_cfg();
    }
    ulk();
    return ESP_OK;
}

esp_err_t esp_wifi_get_channel(uint8_t *primary, wifi_second_chan_t *second)
{
    if (primary) *primary = (uint8_t)s_channel;
    if (second) *second = WIFI_SECOND_CHAN_NONE;
    return ESP_OK;
}

esp_err_t esp_wifi_get_mac(wifi_interface_t ifx, uint8_t mac[6])
{
    if (mac == NULL) return ESP_ERR_INVALID_ARG;
    return esp_read_mac(mac, ifx == WIFI_IF_AP ? ESP_MAC_WIFI_SOFTAP : ESP_MAC_WIFI_STA);
}

esp_err_t esp_wifi_set_mac(wifi_interface_t ifx, const uint8_t mac[6])
{
    (void)ifx;
    (void)mac;
    vhal_warn_once("wifi:setmac", "esp_wifi_set_mac: mo phong giu MAC co dinh cua board (xem bang thuoc tinh)");
    return ESP_ERR_NOT_SUPPORTED;
}

/* esp_wifi_set_config / connect / disconnect: esp32_net.c (G4b) */

esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t type)
{
    if (mac == NULL) return ESP_ERR_INVALID_ARG;
    vhal_wifi_mac(mac);
    mac[5] = (uint8_t)(mac[5] + (int)type);    /* AP +1, BT +2, Ethernet +3 như chip */
    return ESP_OK;
}

esp_err_t esp_efuse_mac_get_default(uint8_t *mac) { return esp_read_mac(mac, ESP_MAC_WIFI_STA); }
esp_err_t esp_base_mac_addr_get(uint8_t *mac) { return esp_read_mac(mac, ESP_MAC_WIFI_STA); }

esp_err_t nvs_flash_init(void) { return ESP_OK; }
esp_err_t nvs_flash_erase(void) { return ESP_OK; }
esp_err_t nvs_flash_deinit(void) { return ESP_OK; }

/* esp_netif / esp_event: esp32_net.c (G4b) */

/* ---- ESP-NOW ---- */
esp_err_t esp_now_init(void)
{
    int start = 0;
    if (!s_wifi_started) {
        vhal_warn_once("espnow:nowifi", "esp_now_init truoc khi bat Wi-Fi: goi WiFi.mode(WIFI_STA) (Arduino) hoac "
                       "esp_wifi_init + esp_wifi_set_mode + esp_wifi_start (ESP-IDF) truoc");
        return ESP_ERR_WIFI_NOT_INIT;
    }
    lk();
    s_on = 1;
    if (!s_task) {
        s_task = 1;
        start = 1;
    }
    vhal_espnow_handler(on_rx, on_sent, NULL);
    emit_cfg();
    ulk();
    if (start) vhal_thread_start(wifi_task, NULL);
    return ESP_OK;
}

esp_err_t esp_now_deinit(void)
{
    lk();
    s_on = 0;
    memset(s_peers, 0, sizeof s_peers);
    s_recv = NULL;
    s_recv_legacy = NULL;
    s_sent = NULL;
    s_sent_txinfo = NULL;
    emit_cfg();
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_get_version(uint32_t *version)
{
    if (version == NULL) return ESP_ERR_ESPNOW_ARG;
    *version = 1;
    return ESP_OK;
}

esp_err_t esp_now_register_recv_cb(esp_now_recv_cb_t cb)
{
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    lk();
    s_recv = cb;
    s_recv_legacy = NULL;
    ulk();
    return ESP_OK;
}

esp_err_t vhal_esp_now_register_recv_legacy(vhal_esp_now_recv_legacy_t cb)
{
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    lk();
    s_recv_legacy = cb;
    s_recv = NULL;
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_unregister_recv_cb(void)
{
    lk();
    s_recv = NULL;
    s_recv_legacy = NULL;
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_register_send_cb(esp_now_send_cb_t cb)
{
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    lk();
    s_sent = cb;
    s_sent_txinfo = NULL;
    ulk();
    return ESP_OK;
}

esp_err_t vhal_esp_now_register_send_txinfo(vhal_esp_now_send_txinfo_t cb)
{
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    lk();
    s_sent_txinfo = cb;
    s_sent = NULL;
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_unregister_send_cb(void)
{
    lk();
    s_sent = NULL;
    s_sent_txinfo = NULL;
    ulk();
    return ESP_OK;
}

static esp_err_t check_peer(const esp_now_peer_info_t *peer)
{
    if (peer == NULL) return ESP_ERR_ESPNOW_ARG;
    if (peer->channel > 14) return ESP_ERR_ESPNOW_CHAN;
    if (peer->encrypt && is_bcast(peer->peer_addr)) return ESP_ERR_ESPNOW_ARG;   /* broadcast không mã hóa được */
    if (peer->peer_addr[0] & 1u && !is_bcast(peer->peer_addr)) return ESP_ERR_ESPNOW_ARG;   /* multicast */
    return ESP_OK;
}

esp_err_t esp_now_add_peer(const esp_now_peer_info_t *peer)
{
    int i, enc = 0, slot = -1;
    esp_err_t e;
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    e = check_peer(peer);
    if (e != ESP_OK) return e;
    lk();
    if (find_peer(peer->peer_addr)) {
        ulk();
        return ESP_ERR_ESPNOW_EXIST;
    }
    for (i = 0; i < ESP_NOW_MAX_TOTAL_PEER_NUM; i++) {
        if (s_peers[i].used && s_peers[i].enc) enc++;
        if (!s_peers[i].used && slot < 0) slot = i;
    }
    if (slot < 0 || (peer->encrypt && enc >= ESP_NOW_MAX_ENCRYPT_PEER_NUM)) {
        ulk();
        return ESP_ERR_ESPNOW_FULL;
    }
    memcpy(s_peers[slot].mac, peer->peer_addr, 6);
    memcpy(s_peers[slot].lmk, peer->lmk, 16);
    s_peers[slot].enc = peer->encrypt ? 1 : 0;
    s_peers[slot].channel = peer->channel;
    s_peers[slot].used = 1;
    emit_cfg();
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_del_peer(const uint8_t *peer_addr)
{
    en_peer_t *p;
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    if (peer_addr == NULL) return ESP_ERR_ESPNOW_ARG;
    lk();
    p = find_peer(peer_addr);
    if (p) {
        memset(p, 0, sizeof *p);
        emit_cfg();
    }
    ulk();
    return p ? ESP_OK : ESP_ERR_ESPNOW_NOT_FOUND;
}

esp_err_t esp_now_mod_peer(const esp_now_peer_info_t *peer)
{
    en_peer_t *p;
    esp_err_t e;
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    e = check_peer(peer);
    if (e != ESP_OK) return e;
    lk();
    p = find_peer(peer->peer_addr);
    if (p) {
        memcpy(p->lmk, peer->lmk, 16);
        p->enc = peer->encrypt ? 1 : 0;
        p->channel = peer->channel;
        emit_cfg();
    }
    ulk();
    return p ? ESP_OK : ESP_ERR_ESPNOW_NOT_FOUND;
}

esp_err_t esp_now_get_peer(const uint8_t *peer_addr, esp_now_peer_info_t *peer)
{
    en_peer_t *p;
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    if (peer_addr == NULL || peer == NULL) return ESP_ERR_ESPNOW_ARG;
    lk();
    p = find_peer(peer_addr);
    if (p) {
        memset(peer, 0, sizeof *peer);
        memcpy(peer->peer_addr, p->mac, 6);
        memcpy(peer->lmk, p->lmk, 16);
        peer->encrypt = p->enc != 0;
        peer->channel = (uint8_t)p->channel;
        peer->ifidx = WIFI_IF_STA;
    }
    ulk();
    return p ? ESP_OK : ESP_ERR_ESPNOW_NOT_FOUND;
}

esp_err_t esp_now_fetch_peer(bool from_head, esp_now_peer_info_t *peer)
{
    static int cursor;
    int i;
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    if (peer == NULL) return ESP_ERR_ESPNOW_ARG;
    if (from_head) cursor = 0;
    for (i = cursor; i < ESP_NOW_MAX_TOTAL_PEER_NUM; i++) {
        if (s_peers[i].used && !is_bcast(s_peers[i].mac)) {
            cursor = i + 1;
            return esp_now_get_peer(s_peers[i].mac, peer);
        }
    }
    return ESP_ERR_ESPNOW_NOT_FOUND;
}

bool esp_now_is_peer_exist(const uint8_t *peer_addr)
{
    bool r;
    if (peer_addr == NULL) return false;
    lk();
    r = find_peer(peer_addr) != NULL;
    ulk();
    return r;
}

esp_err_t esp_now_get_peer_num(esp_now_peer_num_t *num)
{
    int i;
    if (num == NULL) return ESP_ERR_ESPNOW_ARG;
    num->total_num = num->encrypt_num = 0;
    lk();
    for (i = 0; i < ESP_NOW_MAX_TOTAL_PEER_NUM; i++)
        if (s_peers[i].used) {
            num->total_num++;
            if (s_peers[i].enc) num->encrypt_num++;
        }
    ulk();
    return ESP_OK;
}

esp_err_t esp_now_set_pmk(const uint8_t *pmk)
{
    if (pmk == NULL) return ESP_ERR_ESPNOW_ARG;
    lk();
    memcpy(s_pmk, pmk, 16);
    if (s_on) emit_cfg();
    ulk();
    return ESP_OK;
}

static esp_err_t send_one(const en_peer_t *p, const uint8_t *data, size_t len)
{
    long id;
    if (p->channel && p->channel != s_channel) return ESP_ERR_ESPNOW_CHAN;
    id = vhal_espnow_tx(p->mac, data, len, p->enc);
    s_pend[s_pend_i].id = id;
    memcpy(s_pend[s_pend_i].mac, p->mac, 6);
    s_pend_i = (s_pend_i + 1) % EN_PENDING;
    return ESP_OK;
}

esp_err_t esp_now_send(const uint8_t *peer_addr, const uint8_t *data, size_t len)
{
    esp_err_t r = ESP_OK;
    vhal_api_cost();
    if (!s_on) return ESP_ERR_ESPNOW_NOT_INIT;
    if (data == NULL || len == 0 || len > ESP_NOW_MAX_DATA_LEN) return ESP_ERR_ESPNOW_ARG;
    lk();
    if (peer_addr == NULL) {                  /* NULL = gửi tới mọi peer unicast đã thêm */
        int i, any = 0;
        for (i = 0; i < ESP_NOW_MAX_TOTAL_PEER_NUM && r == ESP_OK; i++)
            if (s_peers[i].used && !is_bcast(s_peers[i].mac)) {
                r = send_one(&s_peers[i], data, len);
                any = 1;
            }
        if (!any) r = ESP_ERR_ESPNOW_NOT_FOUND;
    } else {
        en_peer_t *p = find_peer(peer_addr);
        if (p == NULL) {
            char m[18];
            vhal_mac_format(peer_addr, m);
            vhal_warn_once("espnow:nopeer", "esp_now_send toi %s chua add_peer (ke ca dia chi broadcast FF:FF:FF:FF:FF:FF "
                           "cung phai esp_now_add_peer truoc)", m);
            r = ESP_ERR_ESPNOW_NOT_FOUND;
        } else {
            r = send_one(p, data, len);
        }
    }
    ulk();
    return r;
}
