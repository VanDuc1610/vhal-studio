// Lab 06 — Lời giải tham chiếu (ESP32 · Arduino, thư viện DHT + LiquidCrystal_I2C).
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
  /* BEGIN SOLUTION: đọc dht.readTemperature() / readHumidity(), hiện 2 dòng LCD, LED0 khi > 30,0 °C */
  float t = dht.readTemperature(false, true);   // force: đọc mỗi vòng (yêu cầu >= 2 lần/giây)
  float h = dht.readHumidity();
  if (!isnan(t) && !isnan(h)) {
    long t10 = lroundf(t * 10), at = labs(t10);
    char l0[24];
    snprintf(l0, sizeof l0, "T:%s%ld.%ldC H:%ld%%", t10 < 0 ? "-" : "", at / 10, at % 10, lroundf(h));
    lcdLine(0, l0);
    lcdLine(1, t10 > 300 ? "NONG!" : t10 < 100 ? "LANH!" : "OK");
    digitalWrite(2, t10 > 300 ? HIGH : LOW);
  }
  /* END SOLUTION */
  delay(300);
}
