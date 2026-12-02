/*
 * 03_i2c_lcd_lm75 — Arduino Mega 2560 (giai đoạn M3, PROJECT_SPEC 38.3)
 *
 *  - I2C cố định của chip: D20 SDA / D21 SCL.
 *  - LM75 @0x48: in "T=25.0" mỗi 500 ms; LCD 1602 I2C @0x27 hiện nhiệt độ.
 */
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

LiquidCrystal_I2C lcd(0x27, 16, 2);

void setup() {
  Serial.begin(9600);
  Wire.begin();
  lcd.init();
  lcd.backlight();
  lcd.print("Nhiet do LM75");
  Serial.println(F("03_i2c_lcd_lm75: LM75 @0x48, LCD @0x27"));
}

void loop() {
  Wire.beginTransmission(0x48);
  Wire.write(0x00);
  if (Wire.endTransmission(false) == 0 && Wire.requestFrom(0x48, 2) == 2) {
    int16_t raw = (int16_t)((Wire.read() << 8) | Wire.read()) >> 5;   // 0,125 °C / bit
    int t10 = raw * 10 / 8;
    Serial.print(F("T="));
    Serial.print(t10 / 10);
    Serial.print('.');
    Serial.println(abs(t10) % 10);
    lcd.setCursor(0, 1);
    lcd.print(t10 / 10);
    lcd.print('.');
    lcd.print(abs(t10) % 10);
    lcd.print(" C   ");
  } else {
    Serial.println(F("LM75 khong tra loi"));
  }
  delay(500);
}
