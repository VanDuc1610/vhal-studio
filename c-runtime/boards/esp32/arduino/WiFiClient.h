/* WiFiClient.h — TCP client trên mạng Wi-Fi ảo (G4b, PROJECT_SPEC 28.3). */
#pragma once
#include "Arduino.h"
#include "Client.h"
#include "IPAddress.h"

class WiFiClient : public Client {
public:
    WiFiClient() { }
    explicit WiFiClient(int sock) : sock_(sock) { }
    WiFiClient(const WiFiClient &o) : Client(), sock_(o.sock_) { }
    WiFiClient &operator=(const WiFiClient &o) { sock_ = o.sock_; return *this; }
    int connect(IPAddress ip, uint16_t port) override;
    int connect(const char *host, uint16_t port) override;
    int connect(const char *host, uint16_t port, int32_t timeout_ms);
    size_t write(uint8_t c) override { return write(&c, 1); }
    size_t write(const uint8_t *buf, size_t size) override;
    using Print::write;
    int available() override;
    int read() override;
    int read(uint8_t *buf, size_t size) override;
    int peek() override;
    void flush() override { }
    void stop() override;
    uint8_t connected() override;
    operator bool() override { return sock_ > 0 && connected(); }
    bool operator==(const WiFiClient &o) const { return sock_ == o.sock_; }
    IPAddress remoteIP();
    uint16_t remotePort();
    IPAddress localIP();
    int fd() const { return sock_; }
    void setNoDelay(bool) { }
    int setTimeout(uint32_t seconds) { timeout_ms_ = seconds * 1000u; Stream::setTimeout(seconds * 1000u); return 0; }
private:
    int sock_ = -1;
    uint32_t timeout_ms_ = 3000;
};
