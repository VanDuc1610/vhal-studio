// 15_p2b_measure — ESP32 DevKit · Arduino (giai đoạn P2b, PROJECT_SPEC 33.5)
//
//  - I2C (SDA GPIO21, SCL GPIO22):
//      ADS1115 @0x49 (ADDR -> VDD): đo A0 so với GND, single-shot, PGA ±4,096 V
//      INA219  @0x40: shunt 0,1 Ω, calibration 4096 -> 0,1 mA/LSB, công suất 2 mW/LSB
//  - In mỗi giây: A0=1234mV BUS=5000mV I=0.0mA P=0mW
//  - LED GPIO2 sáng khi dòng > 500 mA (quá tải)
#include <Wire.h>

const uint8_t ADS1115_ADDR = 0x49;
const uint8_t INA219_ADDR = 0x40;
const int LED_PIN = 2;

bool okAds = false, okIna = false;
int lastOver = -1;

bool reg16Write(uint8_t dev, uint8_t reg, uint16_t v) {
  Wire.beginTransmission(dev);
  Wire.write(reg);
  Wire.write(v >> 8);
  Wire.write(v & 0xFF);
  return Wire.endTransmission() == 0;
}

bool reg16Read(uint8_t dev, uint8_t reg, uint16_t &v) {
  Wire.beginTransmission(dev);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;   // 2 = NACK địa chỉ
  if (Wire.requestFrom(dev, (uint8_t)2) != 2) return false;
  v = Wire.read() << 8;
  v |= Wire.read();
  return true;
}

// OS=1, MUX=100 (AIN0-GND), PGA=001 (±4,096 V), MODE=1 (single-shot), DR=100 (128 SPS)
bool adsReadA0(int &mv) {
  uint16_t cfg = 0, raw = 0;
  unsigned long t0 = millis();
  if (!reg16Write(ADS1115_ADDR, 0x01, 0xC383)) return false;
  do {
    if (!reg16Read(ADS1115_ADDR, 0x01, cfg)) return false;
  } while (!(cfg & 0x8000) && millis() - t0 < 50);
  if (!reg16Read(ADS1115_ADDR, 0x00, raw)) return false;
  mv = (int16_t)raw / 8;          // 4096 mV / 32768 = 0,125 mV/LSB
  return true;
}

void setup() {
  uint16_t id;
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  Wire.begin(21, 22);
  Serial.println("15_p2b_measure: ADS1115 + INA219 tren I2C");
  okAds = reg16Read(ADS1115_ADDR, 0x01, id);
  if (!okAds) Serial.printf("ADS1115: khong tra loi (NACK) o 0x%02X\n", ADS1115_ADDR);
  okIna = reg16Write(INA219_ADDR, 0x05, 4096);   // calibration
  if (!okIna) Serial.printf("INA219: khong tra loi (NACK) o 0x%02X\n", INA219_ADDR);
}

void loop() {
  int a0 = 0, cur10 = 0, pw = 0, bus = 0;
  uint16_t r = 0;
  if (okAds && !adsReadA0(a0)) Serial.println("ADS1115: loi doc");
  if (okIna) {
    reg16Read(INA219_ADDR, 0x02, r); bus = (r >> 3) * 4;
    reg16Read(INA219_ADDR, 0x04, r); cur10 = (int16_t)r;
    reg16Read(INA219_ADDR, 0x03, r); pw = r * 2;
  }
  Serial.printf("A0=%dmV BUS=%dmV I=%d.%dmA P=%dmW\n", a0, bus, cur10 / 10, abs(cur10) % 10, pw);
  int over = cur10 > 5000;
  if (over != lastOver) {
    lastOver = over;
    digitalWrite(LED_PIN, over ? HIGH : LOW);
    Serial.println(over ? "QUA TAI > 500mA -> BAT DEN" : "DONG BINH THUONG");
  }
  delay(1000);
}
