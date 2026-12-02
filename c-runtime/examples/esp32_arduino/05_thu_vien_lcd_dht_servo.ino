// 05_thu_vien_lcd_dht_servo.ino — ESP32 · Arduino, thư viện phổ biến (giai đoạn E1.3)
//
//  - DHT22 (GPIO15)              : thư viện "DHT sensor library" — DHT.h
//  - LCD 1602 I2C @0x27          : LiquidCrystal_I2C
//  - OLED SSD1306 @0x3C          : Adafruit_SSD1306 + Adafruit_GFX
//  - LED 7 đoạn TM1637 (16/17)   : TM1637Display — hiện độ ẩm
//  - HC-SR04 (TRIG 12, ECHO 39)  : pulseIn()
//  - Servo (GPIO33)              : ESP32Servo — góc theo khoảng cách 0..40 cm
#include <Wire.h>
#include <DHT.h>
#include <LiquidCrystal_I2C.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <TM1637Display.h>
#include <ESP32Servo.h>

const int TRIG = 12, ECHO = 39;

DHT dht(15, DHT22);
LiquidCrystal_I2C lcd(0x27, 16, 2);
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
TM1637Display seg(16, 17);
Servo servo;

void setup() {
  Serial.begin(115200);
  Wire.begin();
  dht.begin();
  lcd.init();
  lcd.backlight();
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  oled.setTextColor(SSD1306_WHITE);
  seg.setBrightness(5);
  servo.attach(33, 500, 2500);
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  Serial.println("05_thu_vien: DHT22 + LCD + OLED + TM1637 + HC-SR04 + servo");
}

float distanceCm() {
  digitalWrite(TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  unsigned long us = pulseIn(ECHO, HIGH, 30000);
  return us ? us * 0.0343f / 2 : -1;
}

void loop() {
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  float d = distanceCm();

  lcd.setCursor(0, 0);
  lcd.print("T:");
  lcd.print(t, 1);
  lcd.print((char)223);              // dấu độ trong bảng font HD44780
  lcd.print("C H:");
  lcd.print((int)(h + 0.5f));
  lcd.print("%   ");
  lcd.setCursor(0, 1);
  if (d >= 0) {
    lcd.print("D:");
    lcd.print(d, 1);
    lcd.print("cm        ");
  } else {
    lcd.print("D: khong co vat ");
  }

  oled.clearDisplay();
  oled.setTextSize(2);
  oled.setCursor(0, 0);
  oled.print(t, 1);
  oled.print(" C");
  oled.setTextSize(1);
  oled.setCursor(0, 24);
  oled.print("Do am: ");
  oled.print((int)(h + 0.5f));
  oled.print(" %");
  oled.drawRect(0, 40, 128, 16, SSD1306_WHITE);
  oled.fillRect(2, 42, d < 0 ? 124 : (int)(min(d, 40.0f) * 124 / 40), 12, SSD1306_WHITE);
  oled.display();

  seg.showNumberDec((int)(h + 0.5f));
  servo.write(d < 0 ? 180 : (int)(min(d, 40.0f) * 180 / 40));

  Serial.printf("T=%.1fC H=%.0f%% D=%.1fcm\n", t, h, d);
  delay(500);
}
