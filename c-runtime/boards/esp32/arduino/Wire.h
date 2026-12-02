/*
 * Wire.h — Thư viện I2C Arduino-ESP32 trên bus ảo. Thiết bị ảo nằm trên
 * SDA = GPIO21, SCL = GPIO22 (mặc định của Wire.begin()): OLED SSD1306 @0x3C,
 * cảm biến nhiệt độ LM75 @0x48. Địa chỉ là 7 bit.
 */
#ifndef TwoWire_h
#define TwoWire_h
#include "Arduino.h"

#define I2C_BUFFER_LENGTH 128

class TwoWire : public Stream {
public:
    explicit TwoWire(uint8_t bus_num) : num_(bus_num) { }
    bool begin() { return begin(-1, -1, 0); }
    bool begin(int sda, int scl, uint32_t frequency = 0);
    /* Slave (G3, PROJECT_SPEC 25.3): Wire.begin(0x42) — master ở board khác gọi qua dây SDA/SCL */
    bool begin(uint8_t slaveAddr, int sda, int scl, uint32_t frequency);
    bool begin(uint8_t slaveAddr) { return begin(slaveAddr, -1, -1, 0); }
    bool begin(int slaveAddr) { return begin(static_cast<uint8_t>(slaveAddr), -1, -1, 0); }
    void onReceive(void (*cb)(int)) { on_recv_ = cb; }
    void onRequest(void (*cb)(void)) { on_req_ = cb; }
    size_t slaveWrite(const uint8_t *data, size_t n);
    bool end() { begun_ = false; return true; }
    bool setPins(int sda, int scl) { sda_ = sda; scl_ = scl; return true; }
    bool setSDA(int sda) { sda_ = sda; return true; }      /* arduino-pico (M4) */
    bool setSCL(int scl) { scl_ = scl; return true; }
    bool setClock(uint32_t frequency) { clock_ = frequency; return true; }
    uint32_t getClock() { return clock_; }
    uint8_t busNum() const { return num_; }
    void setTimeOut(uint16_t timeOutMillis) { (void)timeOutMillis; }

    void beginTransmission(uint8_t address);
    void beginTransmission(int address) { beginTransmission((uint8_t)address); }
    uint8_t endTransmission(bool sendStop);
    uint8_t endTransmission() { return endTransmission(true); }

    /* Mọi tổ hợp kiểu tham số (int, uint8_t, size_t...) đều khớp, không mơ hồ overload. */
    template <typename A, typename Q>
    uint8_t requestFrom(A address, Q quantity) { return (uint8_t)request((uint8_t)address, (size_t)quantity, true); }
    template <typename A, typename Q, typename S>
    uint8_t requestFrom(A address, Q quantity, S sendStop) { return (uint8_t)request((uint8_t)address, (size_t)quantity, sendStop != 0); }

    size_t write(uint8_t data) override;
    size_t write(const uint8_t *data, size_t quantity) override;
    inline size_t write(unsigned long n) { return write((uint8_t)n); }
    inline size_t write(long n) { return write((uint8_t)n); }
    inline size_t write(unsigned int n) { return write((uint8_t)n); }
    inline size_t write(int n) { return write((uint8_t)n); }
    using Print::write;

    int available() override { return (int)(rx_len_ - rx_pos_); }
    int read() override { return rx_pos_ < rx_len_ ? rx_[rx_pos_++] : -1; }
    int peek() override { return rx_pos_ < rx_len_ ? rx_[rx_pos_] : -1; }
    void flush() override { rx_pos_ = rx_len_ = 0; tx_len_ = 0; }

private:
    size_t request(uint8_t address, size_t quantity, bool sendStop);
    bool pins_ok();
    bool route(int *local_ok);
    static int slave_cb(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx);
    bool slave_ = false;
    uint8_t slave_addr_ = 0;
    void (*on_recv_)(int) = nullptr;
    void (*on_req_)(void) = nullptr;
    uint8_t stx_[I2C_BUFFER_LENGTH];
    size_t stx_len_ = 0;
    uint8_t num_;
    int sda_ = -1, scl_ = -1;
    uint32_t clock_ = 100000;
    bool begun_ = false;
    bool transmitting_ = false;
    uint8_t tx_addr_ = 0;
    uint8_t tx_[I2C_BUFFER_LENGTH];
    size_t tx_len_ = 0;
    bool pending_ = false;          /* endTransmission(false): chờ repeated START */
    uint8_t pending_addr_ = 0;
    uint8_t pending_buf_[I2C_BUFFER_LENGTH];
    size_t pending_len_ = 0;
    uint8_t rx_[I2C_BUFFER_LENGTH];
    size_t rx_len_ = 0, rx_pos_ = 0;
};

extern TwoWire Wire;
extern TwoWire Wire1;

#endif
