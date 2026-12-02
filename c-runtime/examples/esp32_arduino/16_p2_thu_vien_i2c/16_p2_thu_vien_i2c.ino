// 16_p2_thu_vien_i2c — ESP32 DevKit · Arduino (giai đoạn P2a/P2b, PROJECT_SPEC 32–33)
//
// Cùng 4 module I2C như ví dụ 14 và 15, nhưng dùng THƯ VIỆN có sẵn thay vì đọc thanh ghi bằng tay:
//   Adafruit_BME280 (0x76), BH1750 của claws (0x23), Adafruit_ADS1X15 (0x49), Adafruit_INA219 (0x40).
// Mô phỏng có mô hình thanh ghi thật, nên thư viện chạy y như trên mạch: begin() đọc chip id/hiệu chỉnh,
// BH1750 lần đọc đầu ra 0 nếu chưa đủ 120 ms đo, INA219 tự ghi calibration 32 V / 2 A.
#include <Wire.h>
#include <Adafruit_BME280.h>
#include <BH1750.h>
#include <Adafruit_ADS1X15.h>
#include <Adafruit_INA219.h>

Adafruit_BME280 bme;
BH1750 light;
Adafruit_ADS1115 ads;
Adafruit_INA219 ina(0x40);

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22);
  Serial.printf("BME %d\n", bme.begin(0x76));                                   // 1 = tìm thấy (chip id 0x60)
  Serial.printf("BH %d\n", light.begin(BH1750::CONTINUOUS_HIGH_RES_MODE, 0x23));
  Serial.printf("ADS %d\n", ads.begin(0x49));
  ads.setGain(GAIN_ONE);                                                          // ±4,096 V
  Serial.printf("INA %d\n", ina.begin());
}

void loop() {
  float t = bme.readTemperature(), h = bme.readHumidity(), p = bme.readPressure();
  float lx = light.readLightLevel();
  int16_t a0 = ads.readADC_SingleEnded(0);
  float v0 = ads.computeVolts(a0);
  float bus = ina.getBusVoltage_V(), ma = ina.getCurrent_mA();
  Serial.printf("LIB T=%.2f H=%.1f P=%.1f L=%.1f A0=%.3fV BUS=%.2fV I=%.1fmA\n", t, h, p, lx, v0, bus, ma);
  delay(1000);
}
