/* Adafruit_NeoPixel.h — bản tương thích API thư viện "Adafruit NeoPixel" cho VHAL (PROJECT_SPEC 35.4).
 * show() gửi khung GRB qua vhal_ws2812_show(): Mô phỏng nhanh phát {"type":"ws2812"}; trên QEMU agent ESP32
 * cung cấp cùng hàm. Thư viện gốc (bit-bang/RMT) chưa tải về - cần người dùng đồng ý.
 * Chỉ hỗ trợ dải 3 màu (NEO_GRB/NEO_RGB/...), 800 kHz; dải RGBW bị coi như 3 màu. */
#pragma once
#include <stdint.h>
#include <string.h>

#ifdef __cplusplus
extern "C" {
#endif
void vhal_ws2812_show(const uint8_t *grb, int n);
#ifdef __cplusplus
}
#endif

typedef uint16_t neoPixelType;

/* (offset W << 6) | (R << 4) | (G << 2) | B, như thư viện gốc */
#define NEO_RGB ((0 << 6) | (0 << 4) | (1 << 2) | (2))
#define NEO_RBG ((0 << 6) | (0 << 4) | (2 << 2) | (1))
#define NEO_GRB ((1 << 6) | (1 << 4) | (0 << 2) | (2))
#define NEO_GBR ((2 << 6) | (2 << 4) | (0 << 2) | (1))
#define NEO_BRG ((1 << 6) | (1 << 4) | (2 << 2) | (0))
#define NEO_BGR ((2 << 6) | (2 << 4) | (1 << 2) | (0))
#define NEO_KHZ800 0x0000
#define NEO_KHZ400 0x0100

class Adafruit_NeoPixel {
 public:
  Adafruit_NeoPixel(uint16_t n, int16_t pin = 6, neoPixelType type = NEO_GRB + NEO_KHZ800)
      : _n(0), _pin(pin), _bright(0), _r(1), _g(0), _b(2), _begun(false) {
    updateType(type);
    updateLength(n);
  }
  Adafruit_NeoPixel() : _n(0), _pin(-1), _bright(0), _r(1), _g(0), _b(2), _begun(false) { memset(_px, 0, sizeof _px); }
  ~Adafruit_NeoPixel() {}

  void begin(void) { _begun = true; }
  void show(void) {
    uint8_t grb[MAXN * 3];
    for (uint16_t i = 0; i < _n; i++) {
      grb[3 * i] = _px[3 * i + _g];
      grb[3 * i + 1] = _px[3 * i + _r];
      grb[3 * i + 2] = _px[3 * i + _b];
    }
    vhal_ws2812_show(grb, _n);
  }
  void setPin(int16_t p) { _pin = p; }
  void setPixelColor(uint16_t n, uint8_t r, uint8_t g, uint8_t b) {
    if (n >= _n) return;
    if (_bright) {
      r = (uint8_t)((r * _bright) >> 8);
      g = (uint8_t)((g * _bright) >> 8);
      b = (uint8_t)((b * _bright) >> 8);
    }
    uint8_t *p = &_px[3 * n];
    p[_r] = r;
    p[_g] = g;
    p[_b] = b;
  }
  void setPixelColor(uint16_t n, uint8_t r, uint8_t g, uint8_t b, uint8_t w) { (void)w; setPixelColor(n, r, g, b); }
  void setPixelColor(uint16_t n, uint32_t c) {
    setPixelColor(n, (uint8_t)(c >> 16), (uint8_t)(c >> 8), (uint8_t)c);
  }
  void fill(uint32_t c = 0, uint16_t first = 0, uint16_t count = 0) {
    uint16_t end;
    if (first >= _n) return;
    end = (count == 0 || first + count > _n) ? _n : (uint16_t)(first + count);
    for (uint16_t i = first; i < end; i++) setPixelColor(i, c);
  }
  void setBrightness(uint8_t b) {
    /* như thư viện gốc: lưu b+1 (0 = tối đa), áp khi setPixelColor */
    _bright = (uint8_t)(b + 1);
  }
  void clear(void) { memset(_px, 0, sizeof _px); }
  void updateLength(uint16_t n) {
    _n = n > MAXN ? MAXN : n;
    memset(_px, 0, sizeof _px);
  }
  void updateType(neoPixelType t) {
    _r = (uint8_t)((t >> 4) & 3);
    _g = (uint8_t)((t >> 2) & 3);
    _b = (uint8_t)(t & 3);
  }
  bool canShow(void) { return true; }
  uint8_t *getPixels(void) const { return (uint8_t *)_px; }
  uint8_t getBrightness(void) const { return (uint8_t)(_bright - 1); }
  int16_t getPin(void) const { return _pin; }
  uint16_t numPixels(void) const { return _n; }
  uint32_t getPixelColor(uint16_t n) const {
    if (n >= _n) return 0;
    const uint8_t *p = &_px[3 * n];
    uint32_t r = p[_r], g = p[_g], b = p[_b];
    if (_bright) {   /* xấp xỉ như thư viện gốc: khôi phục giá trị trước khi giảm sáng */
      r = (r << 8) / _bright;
      g = (g << 8) / _bright;
      b = (b << 8) / _bright;
    }
    return (r << 16) | (g << 8) | b;
  }
  static uint32_t Color(uint8_t r, uint8_t g, uint8_t b) { return ((uint32_t)r << 16) | ((uint32_t)g << 8) | b; }
  static uint32_t Color(uint8_t r, uint8_t g, uint8_t b, uint8_t w) {
    return ((uint32_t)w << 24) | ((uint32_t)r << 16) | ((uint32_t)g << 8) | b;
  }
  static uint32_t ColorHSV(uint16_t hue, uint8_t sat = 255, uint8_t val = 255) {
    uint8_t r, g, b;
    hue = (uint16_t)((hue * 1530L + 32768) / 65536);
    if (hue < 510) {
      b = 0;
      if (hue < 255) { r = 255; g = (uint8_t)hue; } else { r = (uint8_t)(510 - hue); g = 255; }
    } else if (hue < 1020) {
      r = 0;
      if (hue < 765) { g = 255; b = (uint8_t)(hue - 510); } else { g = (uint8_t)(1020 - hue); b = 255; }
    } else if (hue < 1530) {
      g = 0;
      if (hue < 1275) { r = (uint8_t)(hue - 1020); b = 255; } else { r = 255; b = (uint8_t)(1530 - hue); }
    } else {
      r = 255; g = b = 0;
    }
    uint32_t v1 = 1 + val;
    uint16_t s1 = (uint16_t)(1 + sat);
    uint8_t s2 = (uint8_t)(255 - sat);
    return ((((((r * s1) >> 8) + s2) * v1) & 0xff00) << 8) | (((((g * s1) >> 8) + s2) * v1) & 0xff00)
           | (((((b * s1) >> 8) + s2) * v1) >> 8);
  }
  static uint32_t gamma32(uint32_t x) { return x; }

 private:
  enum { MAXN = 64 };
  uint16_t _n;
  int16_t _pin;
  uint8_t _bright;
  uint8_t _r, _g, _b;
  bool _begun;
  uint8_t _px[MAXN * 3];
};
