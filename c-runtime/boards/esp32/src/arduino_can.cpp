/*
 * arduino_can.cpp — thư viện Arduino "CAN" (sandeepmistry) trên TWAI ảo (G3, PROJECT_SPEC 25.3).
 * endPacket trả 0 khi không ai nhận khung (lỗi ACK), như thư viện thật (ECC 0xD9).
 */
#include "CAN.h"
#include "driver/twai.h"
#include "vhal_port.h"

#include <string.h>

ESP32SJA1000Class CAN;

int ESP32SJA1000Class::begin(long baudRate)
{
    twai_general_config_t g = TWAI_GENERAL_CONFIG_DEFAULT(tx_pin_, rx_pin_, TWAI_MODE_NORMAL);
    twai_timing_config_t t = TWAI_TIMING_CONFIG_500KBITS();
    twai_filter_config_t f = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    if (baudRate <= 0 || baudRate > 1000000L) return 0;
    if (begun_) end();
    g.rx_queue_len = 32;
    t.quanta_resolution_hz = (uint32_t)baudRate * 20u;      /* 1 + 15 + 4 = 20 tq/bit */
    t.tseg_1 = 15;
    t.tseg_2 = 4;
    if (twai_driver_install(&g, &t, &f) != ESP_OK) return 0;
    if (twai_start() != ESP_OK) {
        twai_driver_uninstall();
        return 0;
    }
    begun_ = true;
    vhal_twai_set_rx_hook(on_receive_ ? rx_hook : nullptr, this);
    return 1;
}

void ESP32SJA1000Class::end()
{
    if (!begun_) return;
    vhal_twai_set_rx_hook(nullptr, nullptr);
    twai_stop();
    twai_driver_uninstall();
    begun_ = false;
}

int ESP32SJA1000Class::beginPacket(int id, int dlc, bool rtr)
{
    if (id < 0 || id > 0x7FF || dlc > 8) return 0;
    tx_ = true;
    tx_ext_ = false;
    tx_id_ = id;
    tx_dlc_ = dlc;
    tx_rtr_ = rtr;
    tx_len_ = 0;
    return 1;
}

int ESP32SJA1000Class::beginExtendedPacket(long id, int dlc, bool rtr)
{
    if (id < 0 || id > 0x1FFFFFFFL || dlc > 8) return 0;
    tx_ = true;
    tx_ext_ = true;
    tx_id_ = id;
    tx_dlc_ = dlc;
    tx_rtr_ = rtr;
    tx_len_ = 0;
    return 1;
}

size_t ESP32SJA1000Class::write(uint8_t byte) { return write(&byte, 1); }

size_t ESP32SJA1000Class::write(const uint8_t *buffer, size_t size)
{
    size_t n = 0;
    if (!tx_) return 0;
    while (n < size && tx_len_ < 8) tx_data_[tx_len_++] = buffer[n++];
    return n;
}

int ESP32SJA1000Class::endPacket()
{
    twai_message_t m;
    twai_status_info_t before, after;
    if (!tx_ || !begun_) return 0;
    tx_ = false;
    memset(&m, 0, sizeof m);
    m.extd = tx_ext_ ? 1u : 0u;
    m.rtr = tx_rtr_ ? 1u : 0u;
    m.self = loopback_ ? 1u : 0u;
    m.identifier = (uint32_t)tx_id_;
    m.data_length_code = (uint8_t)(tx_dlc_ >= 0 ? tx_dlc_ : tx_len_);
    memcpy(m.data, tx_data_, sizeof m.data);
    twai_get_status_info(&before);
    if (twai_transmit(&m, 0) != ESP_OK) return 0;
    /* Thư viện thật chờ tới khi khung gửi xong hoặc lỗi ACK. Qua dây, lỗi ACK do bridge báo lại sau vài ms:
     * chờ tối đa 20 ms. */
    for (int i = 0; i < (vhal_link_can_has("TWAI") ? 20 : 1); i++) {
        twai_get_status_info(&after);
        if (after.bus_error_count != before.bus_error_count) return 0;    /* lỗi ACK: không ai nhận */
        if (vhal_link_can_has("TWAI")) delay(1);
    }
    return 1;
}

/* Lấy một khung từ hàng đợi TWAI vào gói nhận; trả kích thước gói (0 nếu không có). */
int ESP32SJA1000Class::take(bool from_isr)
{
    twai_message_t m;
    (void)from_isr;
    if (!begun_ || twai_receive(&m, 0) != ESP_OK) return 0;
    rx_id_ = (long)m.identifier;
    rx_ext_ = m.extd != 0;
    rx_rtr_ = m.rtr != 0;
    rx_dlc_ = m.data_length_code;
    rx_len_ = rx_rtr_ ? 0 : (rx_dlc_ > 8 ? 8 : rx_dlc_);
    rx_pos_ = 0;
    memcpy(rx_data_, m.data, sizeof rx_data_);
    return rx_dlc_ > 0 || rx_rtr_ ? rx_dlc_ : 0;
}

int ESP32SJA1000Class::parsePacket()
{
    int n = take(false);
    if (n == 0 && rx_id_ < 0) return 0;
    return n;
}

void ESP32SJA1000Class::rx_hook(void *ctx)
{
    ESP32SJA1000Class *self = static_cast<ESP32SJA1000Class *>(ctx);
    void (*cb)(int) = self->on_receive_;
    int n = self->take(true);
    if (cb) cb(n);
}

void ESP32SJA1000Class::onReceive(void (*callback)(int))
{
    on_receive_ = callback;
    if (begun_) vhal_twai_set_rx_hook(callback ? rx_hook : nullptr, this);
}

int ESP32SJA1000Class::filter(int id, int mask)
{
    uint32_t code = ((uint32_t)id & 0x7FFu) << 21, m = ~(((uint32_t)mask & 0x7FFu) << 21);
    vhal_twai_set_filter(code, m, true);
    return 1;
}

int ESP32SJA1000Class::filterExtended(long id, long mask)
{
    uint32_t code = ((uint32_t)id & 0x1FFFFFFFu) << 3, m = ~(((uint32_t)mask & 0x1FFFFFFFu) << 3);
    vhal_twai_set_filter(code, m, true);
    return 1;
}

int ESP32SJA1000Class::observe() { return 1; }

int ESP32SJA1000Class::loopback()
{
    loopback_ = true;
    return 1;
}
