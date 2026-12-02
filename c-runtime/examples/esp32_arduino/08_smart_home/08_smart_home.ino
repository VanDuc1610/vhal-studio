/*
 * 08_smart_home — ESP32 · Arduino (giai đoạn F5, PROJECT_SPEC 20.5)
 *
 *  - PIR HC-SR501 GPIO27: HIGH khi có người
 *  - Quang trở (LDR) GPIO34, cảm biến gas MQ-2 GPIO35 (ADC 12 bit)
 *  - Relay đèn GPIO26: module kích mức THẤP (LOW = đóng)
 *  - Còi GPIO32: tone 2 kHz khi gas cao
 *  - LCD 2004 I2C @0x27 (LiquidCrystal_I2C) + DS1307 @0x68 (RTClib), SDA 21 / SCL 22
 *
 *  Luật: có người VÀ tối (< 100 lux) -> đèn bật 5 s (gặp lại thì kéo dài).
 *        Gas > 1000 ppm -> còi + "CANH BAO GAS".
 *  lux = (4000 - adc) * 1000 / 3700,  ppm = 200 + (adc - 400) * 9800 / 3400  (PROJECT_SPEC 20.2)
 */
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <RTClib.h>

const int PIR_PIN = 27, LDR_PIN = 34, GAS_PIN = 35, RELAY_PIN = 26, BUZZER_PIN = 32;
const unsigned long LIGHT_MS = 5000;
const int DARK_LUX = 100, GAS_PPM = 1000;

LiquidCrystal_I2C lcd(0x27, 20, 4);
RTC_DS1307 rtc;

unsigned long lightUntil = 0;
int light = -1, gasAlarm = -1;

int toLux(int adc) { return constrain((4000 - adc) * 1000 / 3700, 0, 1000); }
int toPpm(int adc) { return constrain(200 + (adc - 400) * 9800 / 3400, 200, 10000); }

void relay(bool on) { digitalWrite(RELAY_PIN, on ? LOW : HIGH); }   // kích mức thấp

void printRow(int row, const String &s)
{
  String t = s;
  while (t.length() < 20) t += ' ';
  lcd.setCursor(0, row);
  lcd.print(t.substring(0, 20));
}

void setup()
{
  Serial.begin(115200);
  pinMode(PIR_PIN, INPUT);
  pinMode(RELAY_PIN, OUTPUT);
  relay(false);
  lcd.init();
  lcd.backlight();
  if (!rtc.begin()) Serial.println("Khong thay DS1307");
  if (!rtc.isrunning()) rtc.adjust(DateTime(2026, 1, 1, 0, 0, 0));
  Serial.println("08_smart_home: PIR 27, LDR 34, MQ-2 35, relay 26, LCD 2004 + DS1307");
}

void loop()
{
  int lux = toLux(analogRead(LDR_PIN));
  int ppm = toPpm(analogRead(GAS_PIN));
  bool person = digitalRead(PIR_PIN) == HIGH;
  unsigned long now = millis();
  bool alarm = ppm > GAS_PPM;

  if (person && lux < DARK_LUX) lightUntil = now + LIGHT_MS;
  bool on = (long)(lightUntil - now) > 0;
  if (on != light) {
    relay(on);
    Serial.printf("DEN %s (lux=%d, nguoi=%d)\n", on ? "BAT" : "TAT", lux, person);
    light = on;
  }
  if (alarm != gasAlarm) {
    if (alarm) tone(BUZZER_PIN, 2000); else noTone(BUZZER_PIN);
    Serial.printf("GAS %d ppm: %s\n", ppm, alarm ? "CANH BAO" : "binh thuong");
    gasAlarm = alarm;
  }

  DateTime t = rtc.now();
  char buf[24];
  snprintf(buf, sizeof buf, "%02d:%02d:%02d  %02d/%02d", t.hour(), t.minute(), t.second(), t.day(), t.month());
  printRow(0, buf);
  printRow(1, "Anh sang: " + String(lux) + " lux");
  printRow(2, String("Den: ") + (on ? "BAT" : "TAT"));
  printRow(3, alarm ? String("CANH BAO GAS") : "Gas: " + String(ppm) + " ppm");
  delay(200);
}
