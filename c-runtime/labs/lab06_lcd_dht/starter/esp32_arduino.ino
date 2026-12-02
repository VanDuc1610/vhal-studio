// Lab 06 — Code mẫu (ESP32 · Arduino, thư viện DHT + LiquidCrystal_I2C).
// LCD 1602 @0x27 (SDA 21 / SCL 22), DHT22 trên GPIO15, LED0 = GPIO2.
#include <Wire.h>
#include <DHT.h>
#include <LiquidCrystal_I2C.h>

DHT dht(15, DHT22);
LiquidCrystal_I2C lcd(0x27, 16, 2);

void lcdLine(int row, const char *s) {
  lcd.setCursor(0, row);
  for (int i = 0; i < 16; i++) lcd.write(*s ? *s++ : ' ');
}

void setup() {
  pinMode(2, OUTPUT);
  Wire.begin();
  dht.begin();
  lcd.init();
  lcd.backlight();
}

void loop() {
  /* TODO: đọc dht.readTemperature() / readHumidity(), hiện 2 dòng LCD, LED0 khi > 30,0 °C */
  delay(300);
}
