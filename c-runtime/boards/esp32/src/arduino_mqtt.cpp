/* arduino_mqtt.cpp — PubSubClient (API knolleary) do vhal viết: MQTT 3.1.1 trên Client (G4b, PROJECT_SPEC 28). */
#include "PubSubClient.h"

bool PubSubClient::setBufferSize(uint16_t size)
{
    if (size < 16) return false;
    delete[] buf_;
    buf_ = nullptr;
    bufsize_ = size;
    return ensure_buf();
}

bool PubSubClient::ensure_buf()
{
    if (buf_ == nullptr) buf_ = new uint8_t[bufsize_];
    return buf_ != nullptr;
}

size_t PubSubClient::put_str(size_t pos, const char *s)
{
    size_t n = s ? strlen(s) : 0;
    if (pos + 2 + n > bufsize_) return 0;
    buf_[pos] = (uint8_t)(n >> 8);
    buf_[pos + 1] = (uint8_t)n;
    memcpy(buf_ + pos + 2, s, n);
    return pos + 2 + n;
}

/* buf_[5..5+len) là thân gói; ghi header + độ dài biến thiên ngay trước rồi gửi */
bool PubSubClient::send_packet(uint8_t header, size_t len)
{
    uint8_t lb[4];
    int nl = 0;
    size_t x = len, start;
    do {
        uint8_t d = x % 128;
        x /= 128;
        if (x) d |= 0x80;
        lb[nl++] = d;
    } while (x && nl < 4);
    start = 5 - 1 - (size_t)nl;
    buf_[start] = header;
    memcpy(buf_ + start + 1, lb, (size_t)nl);
    size_t total = 1 + (size_t)nl + len;
    if (client_->write(buf_ + start, total) != total) return false;
    last_out_ = millis();
    return true;
}

bool PubSubClient::read_byte(uint8_t *b, unsigned long timeout_ms)
{
    unsigned long t0 = millis();
    while (!client_->available()) {
        if (!client_->connected() || millis() - t0 >= timeout_ms) return false;
        delay(1);
    }
    *b = (uint8_t)client_->read();
    return true;
}

/* -> độ dài thân (đặt vào buf_[0..]), -1 nếu lỗi */
int PubSubClient::read_packet(uint8_t *type)
{
    uint8_t h, d;
    size_t len = 0, mul = 1, i;
    unsigned long to = (unsigned long)sock_timeout_ * 1000ul;
    if (!read_byte(&h, to)) return -1;
    do {
        if (!read_byte(&d, to)) return -1;
        len += (d & 0x7F) * mul;
        mul *= 128;
    } while ((d & 0x80) && mul <= 128ul * 128 * 128);
    for (i = 0; i < len; i++) {
        uint8_t c;
        if (!read_byte(&c, to)) return -1;
        if (i < bufsize_) buf_[i] = c;
    }
    *type = h;
    last_in_ = millis();
    return (int)(len > bufsize_ ? bufsize_ : len);
}

bool PubSubClient::connect(const char *id, const char *user, const char *pass, const char *willTopic, uint8_t willQos,
                           bool willRetain, const char *willMessage, bool cleanSession)
{
    if (client_ == nullptr || !ensure_buf()) return false;
    if (connected()) return true;
    if (!client_->connect(host_, port_)) {
        state_ = MQTT_CONNECT_FAILED;
        return false;
    }
    size_t p = 5;
    static const uint8_t proto[] = {0x00, 0x04, 'M', 'Q', 'T', 'T', MQTT_VERSION_3_1_1};
    memcpy(buf_ + p, proto, sizeof proto);
    p += sizeof proto;
    uint8_t flags = cleanSession ? 0x02 : 0;
    if (willTopic) flags |= 0x04 | (uint8_t)((willQos & 3) << 3) | (willRetain ? 0x20 : 0);
    if (user) flags |= 0x80;
    if (user && pass) flags |= 0x40;
    buf_[p++] = flags;
    buf_[p++] = (uint8_t)(keepalive_ >> 8);
    buf_[p++] = (uint8_t)keepalive_;
    p = put_str(p, id);
    if (p && willTopic) {
        p = put_str(p, willTopic);
        if (p) p = put_str(p, willMessage ? willMessage : "");
    }
    if (p && user) p = put_str(p, user);
    if (p && user && pass) p = put_str(p, pass);
    if (!p || !send_packet(0x10, p - 5)) {
        client_->stop();
        state_ = MQTT_CONNECT_FAILED;
        return false;
    }
    uint8_t t;
    int n = read_packet(&t);
    if (n < 2 || (t & 0xF0) != 0x20) {
        client_->stop();
        state_ = MQTT_CONNECTION_TIMEOUT;
        return false;
    }
    if (buf_[1] != 0) {
        client_->stop();
        state_ = buf_[1];
        return false;
    }
    ping_out_ = false;
    last_in_ = last_out_ = millis();
    state_ = MQTT_CONNECTED;
    return true;
}

void PubSubClient::disconnect()
{
    if (client_ && ensure_buf() && client_->connected()) {
        uint8_t d[2] = {0xE0, 0x00};
        client_->write(d, 2);
    }
    if (client_) client_->stop();
    state_ = MQTT_DISCONNECTED;
}

bool PubSubClient::publish(const char *topic, const uint8_t *payload, unsigned int len, bool retained)
{
    if (!connected() || !ensure_buf()) return false;
    size_t p = put_str(5, topic);
    if (!p || p + len > bufsize_) return false;
    memcpy(buf_ + p, payload, len);
    return send_packet(0x30 | (retained ? 1 : 0), p + len - 5);
}

static size_t s_pub_len, s_pub_pos;
bool PubSubClient::beginPublish(const char *topic, unsigned int len, bool retained)
{
    if (!connected() || !ensure_buf()) return false;
    size_t p = put_str(5, topic);
    if (!p || p + len > bufsize_) return false;
    s_pub_len = p + len;
    s_pub_pos = p;
    buf_[0] = (uint8_t)(0x30 | (retained ? 1 : 0));
    return true;
}

size_t PubSubClient::write(uint8_t c) { return write(&c, 1); }

size_t PubSubClient::write(const uint8_t *b, size_t n)
{
    if (buf_ == nullptr || s_pub_pos + n > s_pub_len) return 0;
    memcpy(buf_ + s_pub_pos, b, n);
    s_pub_pos += n;
    return n;
}

int PubSubClient::endPublish()
{
    bool ok = buf_ != nullptr && s_pub_pos == s_pub_len && send_packet(buf_[0], s_pub_len - 5);
    s_pub_len = s_pub_pos = 0;
    return ok ? 1 : 0;
}

bool PubSubClient::subscribe(const char *topic, uint8_t qos)
{
    if (!connected() || !ensure_buf() || qos > 1) return false;
    uint16_t id = next_id_++;
    if (next_id_ == 0) next_id_ = 1;
    buf_[5] = (uint8_t)(id >> 8);
    buf_[6] = (uint8_t)id;
    size_t p = put_str(7, topic);
    if (!p || p + 1 > bufsize_) return false;
    buf_[p++] = qos;
    return send_packet(0x82, p - 5);
}

bool PubSubClient::unsubscribe(const char *topic)
{
    if (!connected() || !ensure_buf()) return false;
    uint16_t id = next_id_++;
    buf_[5] = (uint8_t)(id >> 8);
    buf_[6] = (uint8_t)id;
    size_t p = put_str(7, topic);
    return p && send_packet(0xA2, p - 5);
}

bool PubSubClient::loop()
{
    if (!connected()) return false;
    unsigned long now = millis(), ka = (unsigned long)keepalive_ * 1000ul;
    if (ka && (now - last_in_ > ka || now - last_out_ > ka)) {
        if (ping_out_) {
            state_ = MQTT_CONNECTION_TIMEOUT;
            client_->stop();
            return false;
        }
        uint8_t d[2] = {0xC0, 0x00};
        client_->write(d, 2);
        last_out_ = last_in_ = now;
        ping_out_ = true;
    }
    while (client_->available()) {
        uint8_t t;
        int n = read_packet(&t);
        if (n < 0) break;
        uint8_t kind = t & 0xF0;
        if (kind == 0x30 && n >= 2) {                     /* PUBLISH */
            size_t tl = ((size_t)buf_[0] << 8) | buf_[1];
            int qos = (t >> 1) & 3;
            size_t off = 2 + tl + (qos ? 2 : 0);
            if (off <= (size_t)n) {
                char topic[128];
                size_t k = tl < sizeof topic - 1 ? tl : sizeof topic - 1;
                memcpy(topic, buf_ + 2, k);
                topic[k] = '\0';
                if (qos == 1) {
                    uint8_t ack[4] = {0x40, 0x02, buf_[2 + tl], buf_[3 + tl]};
                    client_->write(ack, 4);
                }
                if (cb_) cb_(topic, buf_ + off, (unsigned int)((size_t)n - off));
            }
        } else if (kind == 0xD0) {                        /* PINGRESP */
            ping_out_ = false;
        } else if (kind == 0xC0) {                        /* PINGREQ từ broker */
            uint8_t d[2] = {0xD0, 0x00};
            client_->write(d, 2);
        }
    }
    return connected();
}

bool PubSubClient::connected()
{
    if (client_ == nullptr) return false;
    bool c = client_->connected() != 0;
    if (!c && state_ == MQTT_CONNECTED) {
        state_ = MQTT_CONNECTION_LOST;
        client_->stop();
    }
    return c && state_ == MQTT_CONNECTED;
}
