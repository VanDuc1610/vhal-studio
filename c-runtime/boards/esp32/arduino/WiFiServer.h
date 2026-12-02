/* WiFiServer.h — TCP server trên mạng Wi-Fi ảo (G4b). */
#pragma once
#include "Arduino.h"
#include "Server.h"
#include "WiFiClient.h"

class WiFiServer : public Server {
public:
    explicit WiFiServer(uint16_t port = 80, uint8_t max_clients = 4) : port_(port) { (void)max_clients; }
    void begin() override;
    void begin(uint16_t port) { port_ = port; begin(); }
    void end();
    void close() { end(); }
    void stop() { end(); }
    WiFiClient available();
    WiFiClient accept() { return available(); }
    bool hasClient();
    void setNoDelay(bool) { }
    size_t write(uint8_t) override { return 0; }
    using Print::write;
    operator bool() { return sock_ > 0; }
private:
    uint16_t port_;
    int sock_ = -1;
};
