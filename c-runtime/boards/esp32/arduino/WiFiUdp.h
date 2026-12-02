/* WiFiUdp.h — UDP trên mạng Wi-Fi ảo (G4b). */
#pragma once
#include "Arduino.h"
#include "Udp.h"

class WiFiUDP : public UDP {
public:
    uint8_t begin(uint16_t port) override;
    uint8_t begin(IPAddress ip, uint16_t port) { (void)ip; return begin(port); }
    void stop() override;
    int beginPacket(IPAddress ip, uint16_t port) override;
    int beginPacket(const char *host, uint16_t port) override;
    int beginPacket();
    int endPacket() override;
    size_t write(uint8_t c) override { return write(&c, 1); }
    size_t write(const uint8_t *buffer, size_t size) override;
    using Print::write;
    int parsePacket() override;
    int available() override { return (int)(rlen_ - rpos_); }
    int read() override { return rpos_ < rlen_ ? rbuf_[rpos_++] : -1; }
    int read(unsigned char *buffer, size_t len) override;
    int read(char *buffer, size_t len) override { return read((unsigned char *)buffer, len); }
    int peek() override { return rpos_ < rlen_ ? rbuf_[rpos_] : -1; }
    void flush() override { rpos_ = rlen_; }
    IPAddress remoteIP() override { IPAddress a; a.fromString(rip_); return a; }
    uint16_t remotePort() override { return (uint16_t)rport_; }
private:
    int sock_ = -1;
    char host_[64] = "";
    int port_ = 0;
    uint8_t tbuf_[1472];
    size_t tlen_ = 0;
    uint8_t rbuf_[1472];
    size_t rlen_ = 0, rpos_ = 0;
    char rip_[48] = "";
    int rport_ = 0;
};

typedef WiFiUDP WiFiUdp;
