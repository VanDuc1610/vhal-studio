/* SPI.h — shim Arduino-ESP32 (E1.3). Chưa có thiết bị SPI ảo: dữ liệu gửi bị bỏ, nhận về 0xFF
 * (MISO kéo lên). Đủ để thư viện (Adafruit BusIO, GFX...) biên dịch và chạy với thiết bị I2C. */
#pragma once
#include "Arduino.h"
#include "vhal_port.h"

#define SPI_MODE0 0x00
#define SPI_LSBFIRST 0
#define SPI_MSBFIRST 1
#define SPI_MODE1 0x01
#define SPI_MODE2 0x02
#define SPI_MODE3 0x03
#define SPI_CLOCK_DIV2  0x00101001
#define SPI_CLOCK_DIV4  0x00241001
#define SPI_CLOCK_DIV8  0x004c1001
#define SPI_CLOCK_DIV16 0x009c1001

class SPISettings {
 public:
  SPISettings() : _clock(1000000), _bitOrder(MSBFIRST), _dataMode(SPI_MODE0) {}
  SPISettings(uint32_t clock, uint8_t bitOrder, uint8_t dataMode)
      : _clock(clock), _bitOrder(bitOrder), _dataMode(dataMode) {}
  uint32_t _clock;
  uint8_t _bitOrder;
  uint8_t _dataMode;
};

class SPIClass {
 public:
  explicit SPIClass(uint8_t bus = 0) : _bus(bus) {}
  bool begin(int8_t sck = -1, int8_t miso = -1, int8_t mosi = -1, int8_t ss = -1) {
    (void)sck; (void)miso; (void)mosi; (void)ss;
    warn();
    return true;
  }
  void end() {}
  void beginTransaction(SPISettings s) { (void)s; }
  void endTransaction() {}
  void setFrequency(uint32_t f) { (void)f; }
  void setDataMode(uint8_t m) { (void)m; }
  void setBitOrder(uint8_t o) { (void)o; }
  void setClockDivider(uint32_t d) { (void)d; }
  void setHwCs(bool use) { (void)use; }
  uint8_t transfer(uint8_t data) { (void)data; return 0xFF; }
  uint16_t transfer16(uint16_t data) { (void)data; return 0xFFFF; }
  uint32_t transfer32(uint32_t data) { (void)data; return 0xFFFFFFFFu; }
  void transfer(void *data, uint32_t size) { memset(data, 0xFF, size); }
  void transferBytes(const uint8_t *out, uint8_t *in, uint32_t size) { (void)out; if (in) memset(in, 0xFF, size); }
  void writeBytes(const uint8_t *data, uint32_t size) { (void)data; (void)size; }
  void write(uint8_t data) { (void)data; }
  void write16(uint16_t data) { (void)data; }
  void write32(uint32_t data) { (void)data; }
  void writePixels(const void *data, uint32_t size) { (void)data; (void)size; }
  int8_t pinSS() { return 5; }

 private:
  static void warn() {
    vhal_warn_once("arduino:spi", "SPI chua co thiet bi ao nao: du lieu gui di bi bo qua, doc vao luon la 0xFF");
  }
  uint8_t _bus;
};

extern SPIClass SPI;
