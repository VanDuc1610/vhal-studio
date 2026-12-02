/*
 * CAN.h — thư viện Arduino "CAN" (sandeepmistry/arduino-CAN) cho ESP32, chạy trên TWAI ảo (G3, PROJECT_SPEC 25.3).
 * Chân mặc định như thư viện thật: RX = GPIO4, TX = GPIO5 (đổi bằng CAN.setPins(rx, tx) trước CAN.begin()).
 * Cần module transceiver CAN (SN65HVD230/TJA1050) nối TX/RX và dây CANH/CANL sang board khác.
 */
#ifndef VHAL_ARDUINO_CAN_H
#define VHAL_ARDUINO_CAN_H
#include "Arduino.h"

#define DEFAULT_CAN_RX_PIN 4
#define DEFAULT_CAN_TX_PIN 5
#define CAN_DEFAULT_MASK 0x7ff

class ESP32SJA1000Class : public Stream {
public:
    ESP32SJA1000Class() { }
    int begin(long baudRate);
    void end();
    void setPins(int rx = DEFAULT_CAN_RX_PIN, int tx = DEFAULT_CAN_TX_PIN) { rx_pin_ = rx; tx_pin_ = tx; }

    int beginPacket(int id, int dlc = -1, bool rtr = false);
    int beginExtendedPacket(long id, int dlc = -1, bool rtr = false);
    int endPacket();

    int parsePacket();
    long packetId() { return rx_id_; }
    bool packetExtended() { return rx_ext_; }
    bool packetRtr() { return rx_rtr_; }
    int packetDlc() { return rx_dlc_; }

    size_t write(uint8_t byte) override;
    size_t write(const uint8_t *buffer, size_t size) override;
    using Print::write;
    int available() override { return rx_len_ - rx_pos_; }
    int read() override { return rx_pos_ < rx_len_ ? rx_data_[rx_pos_++] : -1; }
    int peek() override { return rx_pos_ < rx_len_ ? rx_data_[rx_pos_] : -1; }
    void flush() override { }

    void onReceive(void (*callback)(int));

    int filter(int id) { return filter(id, CAN_DEFAULT_MASK); }
    int filter(int id, int mask);
    int filterExtended(long id) { return filterExtended(id, 0x1fffffff); }
    int filterExtended(long id, long mask);

    int observe();
    int loopback();
    int sleep() { return 1; }
    int wakeup() { return 1; }
    void dumpRegisters(Stream &out) { (void)out; }

private:
    static void rx_hook(void *ctx);
    int take(bool from_isr);
    int rx_pin_ = DEFAULT_CAN_RX_PIN, tx_pin_ = DEFAULT_CAN_TX_PIN;
    bool begun_ = false, loopback_ = false;
    void (*on_receive_)(int) = nullptr;
    /* gói đang gửi */
    bool tx_ = false, tx_ext_ = false, tx_rtr_ = false;
    long tx_id_ = -1;
    int tx_dlc_ = -1, tx_len_ = 0;
    uint8_t tx_data_[8] = {0};
    /* gói vừa nhận */
    long rx_id_ = -1;
    bool rx_ext_ = false, rx_rtr_ = false;
    int rx_dlc_ = 0, rx_len_ = 0, rx_pos_ = 0;
    uint8_t rx_data_[8] = {0};
};

extern ESP32SJA1000Class CAN;

#endif
