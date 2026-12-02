/*
 * esp32_net.c — Wi-Fi STA + socket TCP/UDP qua mạng ảo của bridge (G4b, PROJECT_SPEC 28.3).
 *
 * - WiFi.begin / esp_wifi_connect phát wifi_cfg; bridge trả wifi_state (connected + IP, hoặc no_ssid/wrong_pass).
 * - ESP-IDF: sự kiện WIFI_EVENT / IP_EVENT gọi handler đã đăng ký trên một task sự kiện riêng (như esp_event).
 * - Socket: id do firmware cấp (1..), id do bridge cấp cho kết nối accept (>= 1000). Bộ đệm nhận TCP 8 KB,
 *   UDP 8 gói. Hàm chặn chờ theo đồng hồ vhal (đồng hồ ảo đúng).
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vhal_port.h"
#include "vhal_net.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"

#define NS_MAX     24
#define NS_RX      8192
#define NS_UDPQ    8
#define NS_UDPLEN  1472
#define NS_ACCQ    8

typedef struct { uint8_t data[NS_UDPLEN]; int len, port; char ip[48]; } udp_pkt_t;
typedef struct {
    int id, used, udp, state, err;
    char msg[160], rip[48];
    int rport;
    uint8_t rx[NS_RX];
    size_t rh, rn;
    int closed_by_peer;
    udp_pkt_t *uq;            /* NS_UDPQ gói (cấp phát khi là UDP) */
    int uh, un;
    struct { int id, port; char ip[48]; } acc[NS_ACCQ];
    int an;
} vsock_t;

static vhal_mutex_t *s_mx;
static vsock_t s_sock[NS_MAX];
static int s_next = 1;
static int s_wl = VNET_WL_IDLE;
static char s_ssid[33], s_ip[16], s_gw[16], s_mask[16], s_dns[16];
static int s_rssi, s_ch, s_reason, s_inited;

const esp_event_base_t WIFI_EVENT = "WIFI_EVENT";
const esp_event_base_t IP_EVENT = "IP_EVENT";

static void lk(void)
{
    if (s_mx == NULL) s_mx = vhal_mutex_create();
    vhal_mutex_lock(s_mx);
}
static void ulk(void) { vhal_mutex_unlock(s_mx); }

/* ---- esp_event: handler + task sự kiện ---- */
#define EV_MAX 16
#define EVQ    16
typedef struct { esp_event_base_t base; int32_t id; esp_event_handler_t fn; void *arg; int used; } ev_handler_t;
typedef struct { esp_event_base_t base; int32_t id; uint8_t data[64]; size_t len; } ev_item_t;
static ev_handler_t s_evh[EV_MAX];
static ev_item_t s_evq[EVQ];
static int s_evqh, s_evqn, s_ev_task;

static void ev_task(void *arg)
{
    (void)arg;
    for (;;) {
        ev_item_t it;
        ev_handler_t hs[EV_MAX];
        int have = 0, i;
        lk();
        if (s_evqn > 0) {
            it = s_evq[s_evqh];
            s_evqh = (s_evqh + 1) % EVQ;
            s_evqn--;
            have = 1;
            memcpy(hs, s_evh, sizeof hs);
        }
        ulk();
        if (!have) {
            vhal_sleep_ms(1);
            continue;
        }
        for (i = 0; i < EV_MAX; i++)
            if (hs[i].used && strcmp(hs[i].base, it.base) == 0 && (hs[i].id == ESP_EVENT_ANY_ID || hs[i].id == it.id))
                hs[i].fn(hs[i].arg, it.base, it.id, it.len ? it.data : NULL);
    }
}

esp_err_t esp_event_post(esp_event_base_t base, int32_t id, const void *data, size_t size, uint32_t ticks)
{
    int start = 0;
    (void)ticks;
    if (size > 64) return ESP_ERR_INVALID_SIZE;
    lk();
    if (s_evqn < EVQ) {
        ev_item_t *it = &s_evq[(s_evqh + s_evqn) % EVQ];
        it->base = base;
        it->id = id;
        it->len = size;
        if (size) memcpy(it->data, data, size);
        s_evqn++;
    }
    if (!s_ev_task) {
        s_ev_task = 1;
        start = 1;
    }
    ulk();
    if (start) vhal_thread_start(ev_task, NULL);
    return ESP_OK;
}

esp_err_t esp_event_loop_create_default(void) { return ESP_OK; }

esp_err_t esp_event_handler_instance_register(esp_event_base_t base, int32_t id, esp_event_handler_t h, void *arg,
                                              esp_event_handler_instance_t *inst)
{
    int i;
    if (h == NULL || base == NULL) return ESP_ERR_INVALID_ARG;
    lk();
    for (i = 0; i < EV_MAX && s_evh[i].used; i++) {}
    if (i < EV_MAX) {
        s_evh[i].base = base;
        s_evh[i].id = id;
        s_evh[i].fn = h;
        s_evh[i].arg = arg;
        s_evh[i].used = 1;
    }
    ulk();
    if (inst) *inst = i < EV_MAX ? (esp_event_handler_instance_t)&s_evh[i] : NULL;
    return i < EV_MAX ? ESP_OK : ESP_ERR_NO_MEM;
}

esp_err_t esp_event_handler_register(esp_event_base_t base, int32_t id, esp_event_handler_t h, void *arg)
{
    return esp_event_handler_instance_register(base, id, h, arg, NULL);
}

esp_err_t esp_event_handler_unregister(esp_event_base_t base, int32_t id, esp_event_handler_t h)
{
    int i;
    lk();
    for (i = 0; i < EV_MAX; i++)
        if (s_evh[i].used && s_evh[i].fn == h && s_evh[i].id == id && strcmp(s_evh[i].base, base) == 0) s_evh[i].used = 0;
    ulk();
    return ESP_OK;
}

esp_err_t esp_event_handler_instance_unregister(esp_event_base_t base, int32_t id, esp_event_handler_instance_t inst)
{
    (void)base;
    (void)id;
    lk();
    if (inst) ((ev_handler_t *)inst)->used = 0;
    ulk();
    return ESP_OK;
}

/* ---- esp_netif ---- */
struct esp_netif_obj { int dummy; };
static struct esp_netif_obj s_netif_sta, s_netif_ap;
esp_err_t esp_netif_init(void) { return ESP_OK; }
esp_netif_t *esp_netif_create_default_wifi_sta(void) { return &s_netif_sta; }
esp_netif_t *esp_netif_create_default_wifi_ap(void) { return &s_netif_ap; }

uint32_t vnet_ip4(const char *d)
{
    unsigned a, b, c, e;
    if (d == NULL || sscanf(d, "%u.%u.%u.%u", &a, &b, &c, &e) != 4) return 0;
    return (uint32_t)(a & 0xFF) | ((uint32_t)(b & 0xFF) << 8) | ((uint32_t)(c & 0xFF) << 16) | ((uint32_t)(e & 0xFF) << 24);
}

esp_err_t esp_netif_get_ip_info(esp_netif_t *netif, esp_netif_ip_info_t *info)
{
    (void)netif;
    if (info == NULL) return ESP_ERR_INVALID_ARG;
    lk();
    info->ip.addr = vnet_ip4(s_ip);
    info->gw.addr = vnet_ip4(s_gw);
    info->netmask.addr = vnet_ip4(s_mask);
    ulk();
    return ESP_OK;
}

/* ---- tin từ bridge ---- */
static vsock_t *find(int id)
{
    int i;
    for (i = 0; i < NS_MAX; i++) if (s_sock[i].used && s_sock[i].id == id) return &s_sock[i];
    return NULL;
}

static vsock_t *alloc(int id, int udp)
{
    int i;
    for (i = 0; i < NS_MAX; i++) {
        if (!s_sock[i].used) {
            vsock_t *s = &s_sock[i];
            udp_pkt_t *uq = s->uq;
            memset(s, 0, sizeof *s);
            s->used = 1;
            s->id = id;
            s->udp = udp;
            if (udp) {
                s->uq = uq ? uq : (udp_pkt_t *)calloc(NS_UDPQ, sizeof(udp_pkt_t));
            } else {
                free(uq);
            }
            return s;
        }
    }
    return NULL;
}

static int ev_err(const char *ev)
{
    if (strcmp(ev, "refused") == 0) return VNET_E_REFUSED;
    if (strcmp(ev, "timeout") == 0) return VNET_E_TIMEOUT;
    if (strcmp(ev, "dns_fail") == 0) return VNET_E_DNS;
    if (strcmp(ev, "reset") == 0) return VNET_E_RESET;
    if (strcmp(ev, "blocked") == 0) return VNET_E_BLOCKED;
    if (strcmp(ev, "in_use") == 0) return VNET_E_INUSE;
    return VNET_E_OK;
}

static void post_wifi(int connected, int reason)
{
    if (connected) {
        wifi_event_sta_connected_t c;
        ip_event_got_ip_t g;
        memset(&c, 0, sizeof c);
        memset(&g, 0, sizeof g);
        lk();
        c.ssid_len = (uint8_t)strlen(s_ssid);
        memcpy(c.ssid, s_ssid, c.ssid_len > 32 ? 32 : c.ssid_len);
        c.channel = (uint8_t)s_ch;
        g.ip_info.ip.addr = vnet_ip4(s_ip);
        g.ip_info.gw.addr = vnet_ip4(s_gw);
        g.ip_info.netmask.addr = vnet_ip4(s_mask);
        g.esp_netif = &s_netif_sta;
        g.ip_changed = true;
        ulk();
        esp_event_post(WIFI_EVENT, WIFI_EVENT_STA_CONNECTED, &c, sizeof c, 0);
        esp_event_post(IP_EVENT, IP_EVENT_STA_GOT_IP, &g, sizeof g, 0);
    } else {
        wifi_event_sta_disconnected_t d;
        memset(&d, 0, sizeof d);
        lk();
        d.ssid_len = (uint8_t)strlen(s_ssid);
        memcpy(d.ssid, s_ssid, d.ssid_len > 32 ? 32 : d.ssid_len);
        ulk();
        d.reason = (uint8_t)reason;
        esp_event_post(WIFI_EVENT, WIFI_EVENT_STA_DISCONNECTED, &d, sizeof d, 0);
    }
}

static void on_net(const vhal_net_in_t *in, void *ctx)
{
    vsock_t *s;
    (void)ctx;
    if (strcmp(in->type, "wifi_state") == 0) {
        int ok = strcmp(in->state, "connected") == 0, was;
        lk();
        was = s_wl;
        if (ok) {
            s_wl = VNET_WL_CONNECTED;
            snprintf(s_ip, sizeof s_ip, "%s", in->ip);
            snprintf(s_gw, sizeof s_gw, "%s", in->gw);
            snprintf(s_mask, sizeof s_mask, "%s", in->mask);
            snprintf(s_dns, sizeof s_dns, "%s", in->dns);
            s_rssi = in->rssi;
            if (in->channel) s_ch = in->channel;
        } else {
            s_wl = strcmp(in->state, "no_ssid") == 0 ? VNET_WL_NO_SSID
                 : strcmp(in->state, "wrong_pass") == 0 ? VNET_WL_WRONG_PASS : VNET_WL_DISCONNECTED;
            s_ip[0] = s_gw[0] = s_mask[0] = s_dns[0] = '\0';
            s_reason = in->reason ? in->reason : (s_wl == VNET_WL_NO_SSID ? 201 : s_wl == VNET_WL_WRONG_PASS ? 15 : 8);
        }
        ulk();
        if (ok && was != VNET_WL_CONNECTED) post_wifi(1, 0);
        else if (!ok && was != VNET_WL_IDLE) post_wifi(0, s_reason);
        return;
    }
    lk();
    s = find(in->sock);
    if (strcmp(in->type, "net_event") == 0 && s) {
        if (strcmp(in->ev, "connected") == 0) {
            s->state = VNET_CONNECTED;
        } else if (strcmp(in->ev, "listening") == 0) {
            s->state = VNET_LISTENING;
        } else if (strcmp(in->ev, "closed") == 0) {
            s->closed_by_peer = 1;
            if (s->state == VNET_CONNECTING) { s->state = VNET_FAILED; s->err = VNET_E_REFUSED; }
        } else {
            s->err = ev_err(in->ev);
            if (s->err == VNET_E_RESET) s->closed_by_peer = 1;
            s->state = s->state == VNET_LISTENING && s->err == VNET_E_OK ? s->state : VNET_FAILED;
        }
        snprintf(s->msg, sizeof s->msg, "%s", in->msg);
    } else if (strcmp(in->type, "net_accept") == 0 && s && s->an < NS_ACCQ) {
        vsock_t *n = alloc(in->newsock, 0);
        if (n) {
            n->state = VNET_CONNECTED;
            snprintf(n->rip, sizeof n->rip, "%s", in->ip);
            n->rport = in->port;
            s->acc[s->an].id = in->newsock;
            s->acc[s->an].port = in->port;
            snprintf(s->acc[s->an].ip, sizeof s->acc[0].ip, "%s", in->ip);
            s->an++;
        }
    } else if (strcmp(in->type, "net_recv") == 0 && s) {
        if (s->udp) {
            if (s->uq && s->un < NS_UDPQ) {
                udp_pkt_t *pk = &s->uq[(s->uh + s->un) % NS_UDPQ];
                pk->len = (int)(in->len > NS_UDPLEN ? NS_UDPLEN : in->len);
                memcpy(pk->data, in->data, (size_t)pk->len);
                pk->port = in->port;
                snprintf(pk->ip, sizeof pk->ip, "%s", in->ip);
                s->un++;
            }
        } else {
            size_t i;
            for (i = 0; i < in->len; i++) {
                if (s->rn >= NS_RX) {
                    vhal_warn_once("net:rxfull", "socket %d: bo dem nhan 8 KB day (code doc khong kip) -> ket noi bi reset "
                                   "nhu TCP that", s->id);
                    s->err = VNET_E_RESET;
                    s->closed_by_peer = 1;
                    break;
                }
                s->rx[(s->rh + s->rn) % NS_RX] = in->data[i];
                s->rn++;
            }
        }
    }
    ulk();
}

static void ensure_init(void)
{
    int first;
    lk();
    first = !s_inited;
    s_inited = 1;
    ulk();
    if (first) vhal_net_handler(on_net, NULL);
}

/* ---- Wi-Fi ---- */
static void hash8(const char *p, char out[12])
{
    uint32_t h = 2166136261u;
    for (; p && *p; p++) h = (h ^ (uint8_t)*p) * 16777619u;
    snprintf(out, 12, "%08lx", (unsigned long)h);
}

void vnet_wifi_begin(const char *ssid, const char *pass, int channel)
{
    char hp[12];
    ensure_init();
    hash8(pass ? pass : "", hp);
    lk();
    snprintf(s_ssid, sizeof s_ssid, "%s", ssid ? ssid : "");
    s_wl = VNET_WL_CONNECTING;
    s_ch = channel ? channel : vhal_wifi_channel();
    ulk();
    vhal_wifi_cfg("sta", ssid ? ssid : "", hp, channel);
}

void vnet_wifi_off(void)
{
    int was;
    lk();
    was = s_wl;
    s_wl = VNET_WL_IDLE;
    s_ip[0] = '\0';
    ulk();
    if (was != VNET_WL_IDLE) vhal_wifi_cfg("off", NULL, NULL, 0);
}

int vnet_wifi_status(void) { int r; lk(); r = s_wl; ulk(); return r; }
const char *vnet_wifi_ssid(void) { return s_ssid; }

void vnet_wifi_info(char ip[16], char gw[16], char mask[16], char dns[16], int *rssi, int *channel)
{
    lk();
    if (ip) memcpy(ip, s_ip, 16);
    if (gw) memcpy(gw, s_gw, 16);
    if (mask) memcpy(mask, s_mask, 16);
    if (dns) memcpy(dns, s_dns, 16);
    if (rssi) *rssi = s_wl == VNET_WL_CONNECTED ? s_rssi : 0;
    if (channel) *channel = s_ch;
    ulk();
}

/* IDF: esp_wifi_set_config + esp_wifi_connect */
static wifi_config_t s_sta_cfg;

esp_err_t esp_wifi_set_config(wifi_interface_t interface, wifi_config_t *conf)
{
    if (conf == NULL) return ESP_ERR_INVALID_ARG;
    if (interface == WIFI_IF_AP) {
        vhal_warn_once("wifi:softap", "ESP32 lam AP (softAP) chua co trong mo phong: AP nay khong xuat hien cho board khac");
        return ESP_OK;
    }
    lk();
    s_sta_cfg = *conf;
    ulk();
    return ESP_OK;
}

esp_err_t esp_wifi_connect(void)
{
    char ssid[33], pass[65];
    if (!vhal_wifi_started()) return ESP_ERR_WIFI_NOT_STARTED;
    lk();
    memcpy(ssid, s_sta_cfg.sta.ssid, 32);
    ssid[32] = '\0';
    memcpy(pass, s_sta_cfg.sta.password, 64);
    pass[64] = '\0';
    ulk();
    vnet_wifi_begin(ssid, pass, s_sta_cfg.sta.channel);
    return ESP_OK;
}

esp_err_t esp_wifi_disconnect(void)
{
    int was = vnet_wifi_status();
    vnet_wifi_off();
    if (was == VNET_WL_CONNECTED) post_wifi(0, WIFI_REASON_ASSOC_LEAVE);
    return ESP_OK;
}

esp_err_t esp_wifi_sta_get_ap_info(wifi_ap_record_t *ap)
{
    if (ap == NULL) return ESP_ERR_INVALID_ARG;
    if (vnet_wifi_status() != VNET_WL_CONNECTED) return ESP_ERR_WIFI_BASE + 15;   /* ESP_ERR_WIFI_NOT_CONNECT */
    memset(ap, 0, sizeof *ap);
    lk();
    snprintf((char *)ap->ssid, sizeof ap->ssid, "%s", s_ssid);
    ap->primary = (uint8_t)s_ch;
    ap->rssi = (int8_t)s_rssi;
    ap->authmode = WIFI_AUTH_WPA2_PSK;
    ulk();
    return ESP_OK;
}

void vhal_esp32_wifi_started(void)
{
    ensure_init();
    esp_event_post(WIFI_EVENT, WIFI_EVENT_STA_START, NULL, 0, 0);
}

/* ---- socket ---- */
static int wait_for(int (*cond)(vsock_t *), int id, uint32_t timeout_ms)
{
    uint64_t end = vhal_now_us() + (uint64_t)timeout_ms * 1000u;
    for (;;) {
        vsock_t *s;
        int r;
        lk();
        s = find(id);
        r = s == NULL ? -1 : cond(s);
        ulk();
        if (r != 0) return r;
        if (vhal_now_us() >= end) return 0;
        vhal_sleep_ms(1);
    }
}

int vnet_socket(int udp)
{
    vsock_t *s;
    int id;
    ensure_init();
    lk();
    id = s_next++;
    if (s_next >= 1000) s_next = 1;
    s = alloc(id, udp);
    ulk();
    if (s == NULL) return -1;
    vhal_net_open(id, udp ? "udp" : "tcp");
    return id;
}

int vnet_connect_start(int id, const char *host, int port)
{
    vsock_t *s;
    lk();
    s = find(id);
    if (s) {
        s->state = VNET_CONNECTING;
        s->err = VNET_E_OK;
        snprintf(s->rip, sizeof s->rip, "%s", host);
        s->rport = port;
    }
    ulk();
    if (s == NULL) return VNET_E_INVAL;
    if (vnet_wifi_status() != VNET_WL_CONNECTED) {
        lk();
        s->state = VNET_FAILED;
        s->err = VNET_E_NOWIFI;
        snprintf(s->msg, sizeof s->msg, "chua vao Wi-Fi");
        ulk();
        return VNET_E_NOWIFI;
    }
    vhal_net_connect(id, host, port);
    return VNET_E_OK;
}

static int c_done(vsock_t *s) { return s->state != VNET_CONNECTING; }

int vnet_connect(int id, const char *host, int port, uint32_t timeout_ms)
{
    int r = vnet_connect_start(id, host, port), st;
    if (r != VNET_E_OK) return r;
    if (wait_for(c_done, id, timeout_ms) == 0) {
        vnet_close(id);
        return VNET_E_TIMEOUT;
    }
    lk();
    {
        vsock_t *s = find(id);
        st = s ? (s->state == VNET_CONNECTED ? VNET_E_OK : (s->err ? s->err : VNET_E_REFUSED)) : VNET_E_INVAL;
    }
    ulk();
    return st;
}

static int l_done(vsock_t *s) { return s->state == VNET_LISTENING || s->state == VNET_FAILED; }

int vnet_listen(int id, int port)
{
    vsock_t *s;
    lk();
    s = find(id);
    if (s) s->state = VNET_NEW;
    ulk();
    if (s == NULL) return VNET_E_INVAL;
    vhal_net_listen(id, port);
    if (wait_for(l_done, id, 1000) == 0) {
        lk();
        s = find(id);
        if (s) s->state = VNET_LISTENING;        /* bridge chưa trả lời: coi như đang nghe */
        ulk();
    }
    lk();
    s = find(id);
    port = s && s->state == VNET_LISTENING ? VNET_E_OK : VNET_E_INUSE;
    ulk();
    return port;
}

int vnet_bind(int id, int port)
{
    vsock_t *s;
    lk();
    s = find(id);
    if (s) s->state = VNET_BOUND;
    ulk();
    if (s == NULL) return VNET_E_INVAL;
    vhal_net_bind(id, port);
    return VNET_E_OK;
}

static int a_ready(vsock_t *s) { return s->an > 0 || s->state == VNET_FAILED || s->state == VNET_CLOSED; }

int vnet_accept(int id, uint32_t timeout_ms, char ip[48], int *port)
{
    int nid = -1;
    vsock_t *s;
    if (timeout_ms && wait_for(a_ready, id, timeout_ms) <= 0) return -1;
    lk();
    s = find(id);
    if (s && s->an > 0) {
        nid = s->acc[0].id;
        if (ip) snprintf(ip, 48, "%s", s->acc[0].ip);
        if (port) *port = s->acc[0].port;
        memmove(&s->acc[0], &s->acc[1], sizeof s->acc[0] * (size_t)(s->an - 1));
        s->an--;
    }
    ulk();
    return nid;
}

int vnet_pending_accept(int id)
{
    vsock_t *s;
    int n;
    lk();
    s = find(id);
    n = s ? s->an : 0;
    ulk();
    return n;
}

long vnet_send(int id, const void *d, size_t n)
{
    vsock_t *s;
    int ok;
    lk();
    s = find(id);
    ok = s && s->state == VNET_CONNECTED && !s->closed_by_peer;
    ulk();
    if (!ok) return -1;
    vhal_net_send(id, (const uint8_t *)d, n);
    return (long)n;
}

static int r_ready(vsock_t *s) { return s->rn > 0 || s->un > 0 || s->closed_by_peer || s->state == VNET_FAILED; }

long vnet_recv(int id, void *d, size_t n, uint32_t timeout_ms)
{
    vsock_t *s;
    long got = 0;
    if (timeout_ms) wait_for(r_ready, id, timeout_ms);
    lk();
    s = find(id);
    if (s == NULL) {
        ulk();
        return -1;
    }
    while ((size_t)got < n && s->rn > 0) {
        ((uint8_t *)d)[got++] = s->rx[s->rh];
        s->rh = (s->rh + 1) % NS_RX;
        s->rn--;
    }
    if (got == 0) got = s->closed_by_peer ? 0 : -1;
    ulk();
    return got;
}

long vnet_sendto(int id, const char *host, int port, const void *d, size_t n)
{
    if (vnet_wifi_status() != VNET_WL_CONNECTED) return -1;
    vhal_net_sendto(id, host, port, (const uint8_t *)d, n);
    return (long)(n > NS_UDPLEN ? NS_UDPLEN : n);
}

long vnet_recvfrom(int id, void *d, size_t n, uint32_t timeout_ms, char ip[48], int *port)
{
    vsock_t *s;
    long got = -1;
    if (timeout_ms) wait_for(r_ready, id, timeout_ms);
    lk();
    s = find(id);
    if (s && s->un > 0) {
        udp_pkt_t *pk = &s->uq[s->uh];
        got = (long)((size_t)pk->len < n ? (size_t)pk->len : n);
        memcpy(d, pk->data, (size_t)got);
        if (ip) snprintf(ip, 48, "%s", pk->ip);
        if (port) *port = pk->port;
        s->uh = (s->uh + 1) % NS_UDPQ;
        s->un--;
    }
    ulk();
    return got;
}

int vnet_available(int id)
{
    vsock_t *s;
    int n = 0;
    lk();
    s = find(id);
    if (s) n = s->udp ? (s->un ? s->uq[s->uh].len : 0) : (int)s->rn;
    ulk();
    return n;
}

int vnet_peek(int id)
{
    vsock_t *s;
    int c = -1;
    lk();
    s = find(id);
    if (s && s->rn) c = s->rx[s->rh];
    ulk();
    return c;
}

int vnet_state(int id)
{
    vsock_t *s;
    int st;
    lk();
    s = find(id);
    st = s ? (s->state == VNET_CONNECTED && s->closed_by_peer && s->rn == 0 ? VNET_CLOSED : s->state) : VNET_CLOSED;
    ulk();
    return st;
}

int vnet_error(int id)
{
    vsock_t *s;
    int e;
    lk();
    s = find(id);
    e = s ? s->err : VNET_E_INVAL;
    ulk();
    return e;
}

const char *vnet_message(int id)
{
    static char m[160];
    vsock_t *s;
    lk();
    s = find(id);
    snprintf(m, sizeof m, "%s", s ? s->msg : "");
    ulk();
    return m;
}

void vnet_remote(int id, char ip[48], int *port)
{
    vsock_t *s;
    lk();
    s = find(id);
    if (ip) snprintf(ip, 48, "%s", s ? s->rip : "");
    if (port) *port = s ? s->rport : 0;
    ulk();
}

void vnet_close(int id)
{
    vsock_t *s;
    int known;
    lk();
    s = find(id);
    known = s != NULL;
    if (s) {
        s->used = 0;
        s->state = VNET_CLOSED;
    }
    ulk();
    if (known) vhal_net_close(id);
}
