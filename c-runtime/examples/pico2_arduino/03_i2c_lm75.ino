/*
 * 03_i2c_lm75 — Raspberry Pi Pico 2 (RP2350) · Arduino (M4, PROJECT_SPEC 39.3)
 *
 *  - Wire = I2C0 trên GP4 (SDA) / GP5 (SCL).
 *  - Đọc nhiệt độ LM75 @0x48 mỗi giây (kéo thanh nhiệt độ trên UI để đổi).
 */
#include <Wire.h>

const uint8_t LM75_ADDR = 0x48;

void setup() {
  Serial.begin(115200);
  Wire.setSDA(4);
  Wire.setSCL(5);
  Wire.begin();
  Serial.println("03_i2c_lm75: LM75 @0x48 tren Wire (GP4/GP5)");
}

void loop() {
  Wire.beginTransmission(LM75_ADDR);
  Wire.write(0);
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom(LM75_ADDR, (uint8_t)2) != 2) {
    Serial.println("LM75 khong tra loi (NACK)");
  } else {
    int16_t raw = (int16_t)((Wire.read() << 8) | Wire.read()) >> 7;   // 0,5 °C mỗi bước
    Serial.print("LM75: ");
    Serial.print(raw / 2);
    Serial.println((raw & 1) ? ".5 C" : ".0 C");
  }
  delay(1000);
}
