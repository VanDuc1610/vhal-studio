/* PubSubClient.h — client MQTT 3.1.1 do vhal viết, cùng API với PubSubClient (knolleary) (G4b, PROJECT_SPEC 28).
 * Chạy trên mọi Client (WiFiClient). QoS 0 khi publish, subscribe QoS 0/1, keep-alive, will, retain. */
#pragma once
#include "Arduino.h"
#include "Client.h"
#include "IPAddress.h"
#include <functional>

#define MQTT_VERSION_3_1_1 4
#define MQTT_MAX_PACKET_SIZE 256
#define MQTT_KEEPALIVE 15
#define MQTT_SOCKET_TIMEOUT 15

#define MQTT_CONNECTION_TIMEOUT     -4
#define MQTT_CONNECTION_LOST        -3
#define MQTT_CONNECT_FAILED         -2
#define MQTT_DISCONNECTED           -1
#define MQTT_CONNECTED               0
#define MQTT_CONNECT_BAD_PROTOCOL    1
#define MQTT_CONNECT_BAD_CLIENT_ID   2
#define MQTT_CONNECT_UNAVAILABLE     3
#define MQTT_CONNECT_BAD_CREDENTIALS 4
#define MQTT_CONNECT_UNAUTHORIZED    5

#define MQTT_CALLBACK_SIGNATURE std::function<void(char *, uint8_t *, unsigned int)> callback

class PubSubClient : public Print {
public:
    PubSubClient() { }
    explicit PubSubClient(Client &c) : client_(&c) { }
    PubSubClient(IPAddress ip, uint16_t port, Client &c) : client_(&c) { setServer(ip, port); }
    PubSubClient(const char *host, uint16_t port, Client &c) : client_(&c) { setServer(host, port); }
    PubSubClient(const char *host, uint16_t port, MQTT_CALLBACK_SIGNATURE, Client &c) : client_(&c), cb_(callback)
    {
        setServer(host, port);
    }
    ~PubSubClient() { delete[] buf_; }

    PubSubClient &setServer(IPAddress ip, uint16_t port) { return setServer(ip.toString().c_str(), port); }
    PubSubClient &setServer(const uint8_t *ip, uint16_t port) { return setServer(IPAddress(ip), port); }
    PubSubClient &setServer(const char *host, uint16_t port)
    {
        snprintf(host_, sizeof host_, "%s", host ? host : "");
        port_ = port;
        return *this;
    }
    PubSubClient &setCallback(MQTT_CALLBACK_SIGNATURE) { cb_ = callback; return *this; }
    PubSubClient &setClient(Client &c) { client_ = &c; return *this; }
    PubSubClient &setKeepAlive(uint16_t s) { keepalive_ = s; return *this; }
    PubSubClient &setSocketTimeout(uint16_t s) { sock_timeout_ = s; return *this; }
    bool setBufferSize(uint16_t size);
    uint16_t getBufferSize() { return bufsize_; }

    bool connect(const char *id) { return connect(id, nullptr, nullptr, nullptr, 0, false, nullptr, true); }
    bool connect(const char *id, const char *user, const char *pass)
    {
        return connect(id, user, pass, nullptr, 0, false, nullptr, true);
    }
    bool connect(const char *id, const char *willTopic, uint8_t willQos, bool willRetain, const char *willMessage)
    {
        return connect(id, nullptr, nullptr, willTopic, willQos, willRetain, willMessage, true);
    }
    bool connect(const char *id, const char *user, const char *pass, const char *willTopic, uint8_t willQos,
                 bool willRetain, const char *willMessage)
    {
        return connect(id, user, pass, willTopic, willQos, willRetain, willMessage, true);
    }
    bool connect(const char *id, const char *user, const char *pass, const char *willTopic, uint8_t willQos,
                 bool willRetain, const char *willMessage, bool cleanSession);
    void disconnect();
    bool publish(const char *topic, const char *payload) { return publish(topic, payload, false); }
    bool publish(const char *topic, const char *payload, bool retained)
    {
        return publish(topic, (const uint8_t *)payload, payload ? (unsigned int)strlen(payload) : 0, retained);
    }
    bool publish(const char *topic, const uint8_t *payload, unsigned int len) { return publish(topic, payload, len, false); }
    bool publish(const char *topic, const uint8_t *payload, unsigned int len, bool retained);
    bool publish_P(const char *topic, const char *payload, bool retained) { return publish(topic, payload, retained); }
    bool beginPublish(const char *topic, unsigned int len, bool retained);
    int endPublish();
    size_t write(uint8_t c) override;
    size_t write(const uint8_t *buf, size_t n) override;
    using Print::write;
    bool subscribe(const char *topic) { return subscribe(topic, 0); }
    bool subscribe(const char *topic, uint8_t qos);
    bool unsubscribe(const char *topic);
    bool loop();
    bool connected();
    int state() { return state_; }

private:
    bool ensure_buf();
    bool send_packet(uint8_t header, size_t len);
    int read_packet(uint8_t *type);
    bool read_byte(uint8_t *b, unsigned long timeout_ms);
    size_t put_str(size_t pos, const char *s);
    Client *client_ = nullptr;
    char host_[64] = "";
    uint16_t port_ = 1883;
    std::function<void(char *, uint8_t *, unsigned int)> cb_;
    uint8_t *buf_ = nullptr;
    uint16_t bufsize_ = MQTT_MAX_PACKET_SIZE;
    uint16_t keepalive_ = MQTT_KEEPALIVE, sock_timeout_ = MQTT_SOCKET_TIMEOUT;
    uint16_t next_id_ = 1;
    unsigned long last_out_ = 0, last_in_ = 0;
    bool ping_out_ = false;
    int state_ = MQTT_DISCONNECTED;
};
