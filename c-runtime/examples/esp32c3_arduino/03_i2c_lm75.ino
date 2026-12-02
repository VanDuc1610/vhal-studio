/*
 * 03_i2c_lm75 — ESP32-C3-DevKitM-1 · Arduino (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - I2C0 SDA GPIO4 / SCL GPIO5: LM75 @0x48, in "T=25.0" mỗi 500 ms.
 *  - > 30 °C: LED RGB trên board đỏ, ngược lại xanh lá.
 */
#include <Wire.h>

void setup() {
  Serial.begin(115200);
  Wire.begin(4, 5);
  Serial.println("03_i2c_lm75: LM75 @0x48");
}

void loop() {
  Wire.beginTransmission(0x48);
  Wire.write(0x00);
  if (Wire.endTransmission(false) == 0 && Wire.requestFrom(0x48, 2) == 2) {
    int16_t raw = (int16_t)((Wire.read() << 8) | Wire.read()) >> 5;
    int t10 = raw * 10 / 8;
    Serial.printf("T=%d.%d\n", t10 / 10, abs(t10) % 10);
    if (t10 > 300) rgbLedWrite(RGB_BUILTIN, 64, 0, 0);
    else rgbLedWrite(RGB_BUILTIN, 0, 64, 0);
  } else {
    Serial.println("LM75 khong tra loi");
  }
  delay(500);
}
