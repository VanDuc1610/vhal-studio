/* arduino_dht.cpp — DHT (Adafruit API) cho Mô phỏng nhanh: xem arduino/DHT.h. */
#include "DHT.h"
#include "vhal_port.h"
#include "vhal_wiring.h"

#include <math.h>

#define MIN_INTERVAL 2000u      /* như thư viện gốc: đọc dày hơn 2 s thì trả kết quả cũ */

DHT::DHT(uint8_t pin, uint8_t type, uint8_t count)
    : _pin(pin), _type(type), _ok(false), _t(NAN), _h(NAN), _last(0), _begun(false)
{
  (void)count;
}

void DHT::begin(uint8_t usec)
{
  (void)usec;
  pinMode(_pin, INPUT_PULLUP);
  _last = millis() - MIN_INTERVAL;        /* lần đọc đầu tiên đọc thật */
  _begun = true;
}

bool DHT::read(bool force)
{
  uint32_t now = millis();
  const vhal_wiring_t *w = vhal_wiring();
  if (!force && _begun && (now - _last) < MIN_INTERVAL) return _ok;
  _last = now;
  if (w->dht_pin < 0 || w->dht_pin != _pin) {
    char key[32];
    snprintf(key, sizeof key, "arduino:dhtpin:%u", _pin);
    if (w->dht_pin < 0)
      vhal_warn_once(key, "DHT tren GPIO%u nhung khong co cam bien DHT nao duoc dau (vhal.json): doc ra NAN", _pin);
    else
      vhal_warn_once(key, "DHT tren GPIO%u nhung cam bien ao dau o GPIO%d: doc ra NAN", _pin, w->dht_pin);
    _ok = false;
    return false;
  }
  {
    /* làm tròn như dữ liệu cảm biến gửi (0,1 °C / 0,1 %) */
    long t = vhal_dht_temp_mc(), h = vhal_dht_hum_mpct();
    long t10 = t >= 0 ? (t + 50) / 100 : -((-t + 50) / 100);
    long h10 = (h + 50) / 100;
    _t = (float)t10 / 10.0f;
    _h = (float)h10 / 10.0f;
    if (_type == DHT11 && w->dht_type == 22) {
      /* DHT11 thật chỉ hiểu khung 5 byte kiểu DHT11: đọc khung DHT22 sẽ ra số sai */
      vhal_warn_once("arduino:dhttype", "Code khai bao DHT11 nhung cam bien dau trong vhal.json la DHT22");
    }
  }
  _ok = true;
  return true;
}

float DHT::readTemperature(bool S, bool force)
{
  if (!read(force)) return NAN;
  return S ? convertCtoF(_t) : _t;
}

float DHT::readHumidity(bool force)
{
  if (!read(force)) return NAN;
  return _h;
}

float DHT::computeHeatIndex(bool isFahrenheit)
{
  return computeHeatIndex(readTemperature(isFahrenheit), readHumidity(), isFahrenheit);
}

/* Công thức của thư viện gốc (NOAA Rothfusz) */
float DHT::computeHeatIndex(float temperature, float percentHumidity, bool isFahrenheit)
{
  float hi;
  if (!isFahrenheit) temperature = convertCtoF(temperature);
  hi = 0.5f * (temperature + 61.0f + ((temperature - 68.0f) * 1.2f) + (percentHumidity * 0.094f));
  if (hi > 79) {
    hi = -42.379f + 2.04901523f * temperature + 10.14333127f * percentHumidity +
         -0.22475541f * temperature * percentHumidity + -0.00683783f * powf(temperature, 2) +
         -0.05481717f * powf(percentHumidity, 2) + 0.00122874f * powf(temperature, 2) * percentHumidity +
         0.00085282f * temperature * powf(percentHumidity, 2) +
         -0.00000199f * powf(temperature, 2) * powf(percentHumidity, 2);
    if ((percentHumidity < 13) && (temperature >= 80.0f) && (temperature <= 112.0f))
      hi -= ((13.0f - percentHumidity) * 0.25f) * sqrtf((17.0f - fabsf(temperature - 95.0f)) * 0.05882f);
    else if ((percentHumidity > 85.0f) && (temperature >= 80.0f) && (temperature <= 87.0f))
      hi += ((percentHumidity - 85.0f) * 0.1f) * ((87.0f - temperature) * 0.2f);
  }
  return isFahrenheit ? hi : convertFtoC(hi);
}
