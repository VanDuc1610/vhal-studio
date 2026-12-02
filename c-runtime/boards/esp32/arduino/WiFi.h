/* WiFi.h — Arduino-ESP32 (core 3.x): ESP-NOW (G4a) + vào Wi-Fi ảo, TCP/UDP (G4b, PROJECT_SPEC 28). */
#pragma once
#include "Arduino.h"
#include "esp_wifi.h"
#include "esp_mac.h"
#include "IPAddress.h"
#include "WiFiClient.h"
#include "WiFiServer.h"
#include "WiFiUdp.h"

#define WIFI_OFF    WIFI_MODE_NULL
#define WIFI_STA    WIFI_MODE_STA
#define WIFI_AP     WIFI_MODE_AP
#define WIFI_AP_STA WIFI_MODE_APSTA

typedef enum {
    WL_NO_SHIELD = 255, WL_IDLE_STATUS = 0, WL_NO_SSID_AVAIL = 1, WL_SCAN_COMPLETED = 2, WL_CONNECTED = 3,
    WL_CONNECT_FAILED = 4, WL_CONNECTION_LOST = 5, WL_DISCONNECTED = 6
} wl_status_t;

class WiFiClass {
public:
    bool mode(wifi_mode_t m);
    wifi_mode_t getMode();
    String macAddress();
    uint8_t *macAddress(uint8_t *mac);
    String softAPmacAddress();
    int32_t channel();
    bool setChannel(uint8_t primary, wifi_second_chan_t secondary = WIFI_SECOND_CHAN_NONE);
    wl_status_t begin(const char *ssid, const char *passphrase = nullptr, int32_t channel = 0, const uint8_t *bssid = nullptr,
                      bool connect = true);
    wl_status_t begin(const String &ssid, const String &pass) { return begin(ssid.c_str(), pass.c_str()); }
    bool disconnect(bool wifioff = false, bool eraseap = false);
    bool reconnect();
    bool setAutoReconnect(bool on) { auto_ = on; return true; }
    bool getAutoReconnect() { return auto_; }
    wl_status_t status();
    bool isConnected() { return status() == WL_CONNECTED; }
    uint8_t waitForConnectResult(unsigned long timeoutLength = 60000);
    IPAddress localIP();
    IPAddress gatewayIP();
    IPAddress subnetMask();
    IPAddress dnsIP(uint8_t n = 0);
    IPAddress broadcastIP();
    String SSID();
    int8_t RSSI();
    bool setHostname(const char *name) { snprintf(host_, sizeof host_, "%s", name ? name : ""); return true; }
    const char *getHostname() { return host_; }
    bool setSleep(bool enabled) { (void)enabled; return true; }
    bool setTxPower(int power) { (void)power; return true; }
    bool softAP(const char *ssid, const char *pass = nullptr, int channel = 1, int hidden = 0, int max_conn = 4);
    bool hostByName(const char *host, IPAddress &out);
private:
    bool auto_ = true;
    char host_[32] = "esp32";
    char ssid_[40] = "", pass_[72] = "";
};

extern WiFiClass WiFi;
