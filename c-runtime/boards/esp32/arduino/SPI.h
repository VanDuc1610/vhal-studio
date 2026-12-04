/* SPI.h — shim Arduino SPI (ESP32 / S3 / C3, AVR, RP2040 Arduino). P4.0 (PROJECT_SPEC 42.4): byte đi tới thiết bị
 * SPI ảo đang được chọn bằng chân CS (digitalWrite), qua vhal_spi_xfer. Không thiết bị nào được chọn thì đọc 0xFF.
 * Số bus theo wiring: ESP32 FSPI = 1, HSPI = 2, VSPI = 3 (đối tượng SPI mặc định: VSPI trên ESP32, FSPI trên S3/C3);
 * AVR và RP2 = 0. */
#pragma once
#include "Arduino.h"
#include "vhal.h"
#include "vhal_port.h"

#if defined(VHAL_AVR)
/* AVR: SPI_MODEx là giá trị thanh ghi SPCR (CPOL bit 3, CPHA bit 2) */
#define SPI_MODE0 0x00
#define SPI_MODE1 0x04
#define SPI_MODE2 0x08
#define SPI_MODE3 0x0C
#define SPI_CLOCK_DIV4   0x00
#define SPI_CLOCK_DIV16  0x01
#define SPI_CLOCK_DIV64  0x02
#define SPI_CLOCK_DIV128 0x03
#define SPI_CLOCK_DIV2   0x04
#define SPI_CLOCK_DIV8   0x05
#define SPI_CLOCK_DIV32  0x06
#define VHAL_SPI_MODE_OF(m) (((m) >> 2) & 3)
#define VHAL_SPI_DEFAULT_BUS 0
#else
#define SPI_MODE0 0x00
#define SPI_MODE1 0x01
#define SPI_MODE2 0x02
#define SPI_MODE3 0x03
#define SPI_CLOCK_DIV2  0x00101001
#define SPI_CLOCK_DIV4  0x00241001
#define SPI_CLOCK_DIV8  0x004c1001
#define SPI_CLOCK_DIV16 0x009c1001
#define VHAL_SPI_MODE_OF(m) ((m) & 3)
#if defined(VHAL_RP2)
#define VHAL_SPI_DEFAULT_BUS 0
#elif defined(VHAL_ESP32_S3) || defined(VHAL_ESP32_C3)
#define VHAL_SPI_DEFAULT_BUS 1
#else
#define VHAL_SPI_DEFAULT_BUS 3
#endif
#endif
#define SPI_LSBFIRST 0
#define SPI_MSBFIRST 1
#ifndef FSPI
#define FSPI 1
#define HSPI 2
#define VSPI 3
#endif

class SPISettings {
 public:
  SPISettings() : _clock(4000000), _bitOrder(MSBFIRST), _dataMode(SPI_MODE0) {}
  SPISettings(uint32_t clock, uint8_t bitOrder, uint8_t dataMode)
      : _clock(clock), _bitOrder(bitOrder), _dataMode(dataMode) {}
  uint32_t _clock;
  uint8_t _bitOrder;
  uint8_t _dataMode;
};

class SPIClass {
 public:
  explicit SPIClass(uint8_t bus = VHAL_SPI_DEFAULT_BUS) : _bus(bus), _hz(4000000u), _mode(0), _lsb(0) {}
  bool begin(int8_t sck = -1, int8_t miso = -1, int8_t mosi = -1, int8_t ss = -1) {
    (void)sck; (void)miso; (void)mosi; (void)ss;     /* chân do wiring (vhal.json) quyết định */
    return true;
  }
  void end() {}
  void beginTransaction(SPISettings s) {
    _hz = real_hz(s._clock);
    _mode = VHAL_SPI_MODE_OF(s._dataMode);
    _lsb = s._bitOrder == LSBFIRST;
  }
  void endTransaction() {}
  void setFrequency(uint32_t f) { _hz = real_hz(f); }
  void setDataMode(uint8_t m) { _mode = VHAL_SPI_MODE_OF(m); }
  void setBitOrder(uint8_t o) { _lsb = o == LSBFIRST; }
  void setClockDivider(uint32_t d) {
#if defined(VHAL_AVR)
    static const uint8_t div[8] = { 4, 16, 64, 128, 2, 8, 32, 64 };
    _hz = (uint32_t)(F_CPU / div[d & 7]);
#else
    _hz = d == SPI_CLOCK_DIV2 ? 8000000u : d == SPI_CLOCK_DIV4 ? 4000000u : d == SPI_CLOCK_DIV8 ? 2000000u : 1000000u;
#endif
  }
  void setHwCs(bool use) {
    if (use) vhal_warn_once("spi_nss_hard", "[spi_nss_hard] setHwCs (CS phan cung) chua mo phong: keo CS bang digitalWrite "
                            "- thiet bi khong duoc chon");
  }
  uint8_t transfer(uint8_t data) { uint8_t r = 0xFF; xfer(&data, &r, 1); return r; }
  uint16_t transfer16(uint16_t data) {
    uint8_t t[2], r[2];
    t[0] = (uint8_t)(_lsb ? data : data >> 8);
    t[1] = (uint8_t)(_lsb ? data >> 8 : data);
    xfer(t, r, 2);
    return _lsb ? (uint16_t)(r[0] | (r[1] << 8)) : (uint16_t)((r[0] << 8) | r[1]);
  }
  uint32_t transfer32(uint32_t data) {
    uint32_t hi = transfer16((uint16_t)(_lsb ? data : data >> 16));
    uint32_t lo = transfer16((uint16_t)(_lsb ? data >> 16 : data));
    return _lsb ? (hi | (lo << 16)) : ((hi << 16) | lo);
  }
  void transfer(void *data, uint32_t size) { xfer((const uint8_t *)data, (uint8_t *)data, size); }
  void transferBytes(const uint8_t *out, uint8_t *in, uint32_t size) { xfer(out, in, size); }
  void writeBytes(const uint8_t *data, uint32_t size) { xfer(data, NULL, size); }
  void write(uint8_t data) { xfer(&data, NULL, 1); }
  void write16(uint16_t data) { (void)transfer16(data); }
  void write32(uint32_t data) { (void)transfer32(data); }
  void writePixels(const void *data, uint32_t size) { xfer((const uint8_t *)data, NULL, size); }
  int8_t pinSS() {
#if defined(VHAL_AVR)
    return 10;
#else
    return 5;
#endif
  }

 private:
  static uint32_t real_hz(uint32_t want) {
#if defined(VHAL_AVR)
    uint32_t div = 2;                                   /* AVR: F_CPU / 2^k, lớn nhất mà không vượt `want` */
    while (div < 128 && (uint32_t)(F_CPU / div) > want) div <<= 1;
    return (uint32_t)(F_CPU / div);
#else
    return want ? want : 1000000u;
#endif
  }
  void xfer(const uint8_t *tx, uint8_t *rx, uint32_t n) {
    uint8_t tb[64], rb[64];
    uint32_t off = 0;
    while (off < n) {
      uint32_t k, m = n - off > sizeof tb ? (uint32_t)sizeof tb : n - off;
      for (k = 0; k < m; k++) tb[k] = tx ? tx[off + k] : 0xFF;
      if (_lsb) {          /* nền SPI nhận byte theo thứ tự dây: LSB first -> thiết bị bỏ qua và cảnh báo */
        vhal_spi_xfer(_bus, tb, rb, m, _mode, 1, _hz);
      } else {
        vhal_spi_xfer(_bus, tb, rb, m, _mode, 0, _hz);
      }
      if (rx) memcpy(rx + off, rb, m);
      off += m;
    }
  }
  uint8_t _bus;
  uint32_t _hz;
  uint8_t _mode, _lsb;
};

extern SPIClass SPI;
