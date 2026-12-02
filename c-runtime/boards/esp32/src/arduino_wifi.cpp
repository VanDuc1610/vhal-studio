/* arduino_wifi.cpp — WiFi / WiFiClient / WiFiServer / WiFiUDP của Arduino-ESP32 trên esp32_wifi.c + esp32_net.c
 * (G4a/G4b, PROJECT_SPEC 27–28). */
#include <stdio.h>
#include "WiFi.h"
#include "vhal_port.h"
#include "vhal_net.h"

WiFiClass WiFi;
const IPAddress INADDR_NONE(0, 0, 0, 0);

/* ---- WiFiClass ---- */
bool WiFiClass::mode(wifi_mode_t m)
{
    static const wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    if (m == WIFI_MODE_NULL) {
        vnet_wifi_off();
        esp_wifi_stop();
        esp_wifi_set_mode(WIFI_MODE_NULL);
        return true;
    }
    if (m == WIFI_MODE_AP || m == WIFI_MODE_APSTA)
        vhal_warn_once("wifi:softap", "ESP32 lam AP (softAP) chua co trong mo phong: AP nay khong xuat hien cho board khac");
    if (esp_wifi_init(&cfg) != ESP_OK) return false;
    if (esp_wifi_set_mode(m) != ESP_OK) return false;
    return esp_wifi_start() == ESP_OK;
}

wifi_mode_t WiFiClass::getMode()
{
    wifi_mode_t m = WIFI_MODE_NULL;
    esp_wifi_get_mode(&m);
    return m;
}

static String fmt_mac(const uint8_t *m)
{
    char buf[18];
    snprintf(buf, sizeof buf, "%02X:%02X:%02X:%02X:%02X:%02X", m[0], m[1], m[2], m[3], m[4], m[5]);
    return String(buf);
}

String WiFiClass::macAddress()
{
    uint8_t m[6];
    esp_read_mac(m, ESP_MAC_WIFI_STA);
    return fmt_mac(m);
}

uint8_t *WiFiClass::macAddress(uint8_t *mac)
{
    if (mac) esp_read_mac(mac, ESP_MAC_WIFI_STA);
    return mac;
}

String WiFiClass::softAPmacAddress()
{
    uint8_t m[6];
    esp_read_mac(m, ESP_MAC_WIFI_SOFTAP);
    return fmt_mac(m);
}

int32_t WiFiClass::channel() { return vhal_wifi_channel(); }

bool WiFiClass::setChannel(uint8_t primary, wifi_second_chan_t secondary)
{
    return esp_wifi_set_channel(primary, secondary) == ESP_OK;
}

wl_status_t WiFiClass::begin(const char *ssid, const char *passphrase, int32_t ch, const uint8_t *bssid, bool connect)
{
    (void)bssid;
    if (getMode() == WIFI_MODE_NULL || getMode() == WIFI_MODE_AP) mode(WIFI_MODE_STA);
    if (ch > 0) setChannel((uint8_t)ch);
    snprintf(ssid_, sizeof ssid_, "%s", ssid ? ssid : "");
    snprintf(pass_, sizeof pass_, "%s", passphrase ? passphrase : "");
    if (connect) vnet_wifi_begin(ssid_, pass_, (int)ch);
    return status();
}

bool WiFiClass::disconnect(bool wifioff, bool eraseap)
{
    vnet_wifi_off();
    if (eraseap) ssid_[0] = pass_[0] = '\0';
    if (wifioff) mode(WIFI_MODE_NULL);
    return true;
}

bool WiFiClass::reconnect()
{
    if (!ssid_[0]) return false;
    vnet_wifi_begin(ssid_, pass_, 0);
    return true;
}

wl_status_t WiFiClass::status()
{
    if (getMode() == WIFI_MODE_NULL) return WL_NO_SHIELD;
    switch (vnet_wifi_status()) {
    case VNET_WL_CONNECTED: return WL_CONNECTED;
    case VNET_WL_NO_SSID: return WL_NO_SSID_AVAIL;
    case VNET_WL_WRONG_PASS: return WL_CONNECT_FAILED;
    case VNET_WL_CONNECTING: return WL_DISCONNECTED;
    case VNET_WL_DISCONNECTED: return WL_CONNECTION_LOST;
    default: return WL_IDLE_STATUS;
    }
}

uint8_t WiFiClass::waitForConnectResult(unsigned long timeoutLength)
{
    unsigned long t0 = millis();
    while (millis() - t0 < timeoutLength) {
        int s = vnet_wifi_status();
        if (s != VNET_WL_CONNECTING) break;
        delay(10);
    }
    return (uint8_t)status();
}

static IPAddress ip_of(int which)
{
    char ip[16], gw[16], mask[16], dns[16];
    IPAddress a;
    vnet_wifi_info(ip, gw, mask, dns, nullptr, nullptr);
    a.fromString(which == 0 ? ip : which == 1 ? gw : which == 2 ? mask : dns);
    return a;
}

IPAddress WiFiClass::localIP() { return ip_of(0); }
IPAddress WiFiClass::gatewayIP() { return ip_of(1); }
IPAddress WiFiClass::subnetMask() { return ip_of(2); }
IPAddress WiFiClass::dnsIP(uint8_t n) { (void)n; return ip_of(3); }

IPAddress WiFiClass::broadcastIP()
{
    IPAddress ip = localIP(), m = subnetMask();
    return IPAddress((uint32_t)ip | ~(uint32_t)m);
}

String WiFiClass::SSID() { return vnet_wifi_status() == VNET_WL_CONNECTED ? String(vnet_wifi_ssid()) : String(""); }

int8_t WiFiClass::RSSI()
{
    int r = 0;
    vnet_wifi_info(nullptr, nullptr, nullptr, nullptr, &r, nullptr);
    return (int8_t)r;
}

bool WiFiClass::softAP(const char *ssid, const char *pass, int channel, int hidden, int max_conn)
{
    (void)ssid; (void)pass; (void)channel; (void)hidden; (void)max_conn;
    vhal_warn_once("wifi:softap", "ESP32 lam AP (softAP) chua co trong mo phong: AP nay khong xuat hien cho board khac");
    return true;
}

bool WiFiClass::hostByName(const char *host, IPAddress &out)
{
    /* Tên .local do DNS của bridge trả; ở đây chỉ nhận IP dạng số (connect(host) gửi nguyên tên cho bridge). */
    return out.fromString(host);
}

/* ---- WiFiClient ---- */
int WiFiClient::connect(IPAddress ip, uint16_t port) { return connect(ip.toString().c_str(), port); }
int WiFiClient::connect(const char *host, uint16_t port) { return connect(host, port, (int32_t)timeout_ms_); }

int WiFiClient::connect(const char *host, uint16_t port, int32_t timeout_ms)
{
    int r;
    stop();
    sock_ = vnet_socket(0);
    if (sock_ < 0) return 0;
    r = vnet_connect(sock_, host, port, timeout_ms > 0 ? (uint32_t)timeout_ms : 3000u);
    if (r != VNET_E_OK) {
        const char *m = vnet_message(sock_);
        if (r == VNET_E_BLOCKED) vhal_warn_once("net:blocked", "%s", m[0] ? m : "Du an chua cho ra Internet");
        vnet_close(sock_);
        sock_ = -1;
        return 0;
    }
    return 1;
}

size_t WiFiClient::write(const uint8_t *buf, size_t size)
{
    long n = sock_ > 0 ? vnet_send(sock_, buf, size) : -1;
    return n < 0 ? 0 : (size_t)n;
}

int WiFiClient::available() { return sock_ > 0 ? vnet_available(sock_) : 0; }

int WiFiClient::read()
{
    uint8_t c;
    return read(&c, 1) == 1 ? c : -1;
}

int WiFiClient::read(uint8_t *buf, size_t size)
{
    long n;
    if (sock_ <= 0) return -1;
    n = vnet_recv(sock_, buf, size, 0);
    return n > 0 ? (int)n : -1;
}

int WiFiClient::peek() { return sock_ > 0 ? vnet_peek(sock_) : -1; }

void WiFiClient::stop()
{
    if (sock_ > 0) vnet_close(sock_);
    sock_ = -1;
}

uint8_t WiFiClient::connected()
{
    if (sock_ <= 0) return 0;
    if (vnet_available(sock_) > 0) return 1;      /* như core: còn dữ liệu chưa đọc thì vẫn "connected" */
    return vnet_state(sock_) == VNET_CONNECTED ? 1 : 0;
}

IPAddress WiFiClient::remoteIP()
{
    char ip[48];
    int port;
    IPAddress a;
    vnet_remote(sock_, ip, &port);
    a.fromString(ip);
    return a;
}

uint16_t WiFiClient::remotePort()
{
    int port = 0;
    vnet_remote(sock_, nullptr, &port);
    return (uint16_t)port;
}

IPAddress WiFiClient::localIP() { return WiFi.localIP(); }

/* ---- WiFiServer ---- */
void WiFiServer::begin()
{
    end();
    sock_ = vnet_socket(0);
    if (sock_ > 0 && vnet_listen(sock_, port_) != VNET_E_OK) {
        vhal_warn_once("net:inuse", "WiFiServer: cong %u da co socket khac nghe", port_);
        vnet_close(sock_);
        sock_ = -1;
    }
}

void WiFiServer::end()
{
    if (sock_ > 0) vnet_close(sock_);
    sock_ = -1;
}

bool WiFiServer::hasClient() { return sock_ > 0 && vnet_pending_accept(sock_) > 0; }

WiFiClient WiFiServer::available()
{
    int id = sock_ > 0 ? vnet_accept(sock_, 0, nullptr, nullptr) : -1;
    return id > 0 ? WiFiClient(id) : WiFiClient();
}

/* ---- WiFiUDP ---- */
uint8_t WiFiUDP::begin(uint16_t port)
{
    stop();
    sock_ = vnet_socket(1);
    if (sock_ <= 0) return 0;
    vnet_bind(sock_, port);
    return 1;
}

void WiFiUDP::stop()
{
    if (sock_ > 0) vnet_close(sock_);
    sock_ = -1;
    rlen_ = rpos_ = 0;
}

int WiFiUDP::beginPacket(IPAddress ip, uint16_t port) { return beginPacket(ip.toString().c_str(), port); }

int WiFiUDP::beginPacket(const char *host, uint16_t port)
{
    if (sock_ <= 0) {
        sock_ = vnet_socket(1);
        if (sock_ <= 0) return 0;
        vnet_bind(sock_, 0);
    }
    snprintf(host_, sizeof host_, "%s", host ? host : "");
    port_ = port;
    tlen_ = 0;
    return 1;
}

int WiFiUDP::beginPacket() { return beginPacket(rip_, (uint16_t)rport_); }

size_t WiFiUDP::write(const uint8_t *buffer, size_t size)
{
    size_t k = size > sizeof tbuf_ - tlen_ ? sizeof tbuf_ - tlen_ : size;
    memcpy(tbuf_ + tlen_, buffer, k);
    tlen_ += k;
    return k;
}

int WiFiUDP::endPacket()
{
    long n = vnet_sendto(sock_, host_, port_, tbuf_, tlen_);
    tlen_ = 0;
    return n >= 0 ? 1 : 0;
}

int WiFiUDP::parsePacket()
{
    long n;
    if (sock_ <= 0) return 0;
    n = vnet_recvfrom(sock_, rbuf_, sizeof rbuf_, 0, rip_, &rport_);
    if (n <= 0) {
        rlen_ = rpos_ = 0;
        return 0;
    }
    rlen_ = (size_t)n;
    rpos_ = 0;
    return (int)n;
}

int WiFiUDP::read(unsigned char *buffer, size_t len)
{
    size_t k = rlen_ - rpos_ < len ? rlen_ - rpos_ : len;
    memcpy(buffer, rbuf_ + rpos_, k);
    rpos_ += k;
    return (int)k;
}
