/* DHT.h — bản tương thích API thư viện "DHT sensor library" (Adafruit) cho Mô phỏng nhanh (E1.3).
 * Đọc thẳng giá trị cảm biến ảo (thanh trượt DHT trên UI) nên chấm bài được ở đồng hồ ảo.
 * Firmware thật (QEMU) dùng thư viện gốc, đọc dạng sóng mức chân (PROJECT_SPEC 13.7). */
#pragma once
#include "Arduino.h"

#define DHT11 11
#define DHT12 12
#define DHT21 21
#define DHT22 22
#define AM2301 21

class DHT {
 public:
  DHT(uint8_t pin, uint8_t type, uint8_t count = 6);
  void begin(uint8_t usec = 55);
  float readTemperature(bool S = false, bool force = false);
  float convertCtoF(float c) { return c * 1.8f + 32.0f; }
  float convertFtoC(float f) { return (f - 32.0f) * 0.55555f; }
  float computeHeatIndex(bool isFahrenheit = true);
  float computeHeatIndex(float temperature, float percentHumidity, bool isFahrenheit = true);
  float readHumidity(bool force = false);
  bool read(bool force = false);

 private:
  uint8_t _pin, _type;
  bool _ok;
  float _t, _h;
  uint32_t _last;
  bool _begun;
};
