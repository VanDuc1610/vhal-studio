// Lời giải tham chiếu — Lab 03 (Arduino AVR: Uno / Nano / Mega)
// ADC0 = A0 (10 bit, 0..1023), UART = Serial.
// LED0 phải ở chân PWM: Uno/Nano D10 (D13 không có PWM, D9 dành cho servo), Mega D13 (Timer0/Timer1).

#if defined(ARDUINO_AVR_MEGA2560)
const int LED_PIN = 13;
#else
const int LED_PIN = 10;
#endif
const int POT_PIN = A0;

/* BEGIN SOLUTION: Bộ đệm dòng lệnh UART. */
String line;
/* END SOLUTION */

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  /* BEGIN SOLUTION: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
  int raw = analogRead(POT_PIN);         // 0..1023
  analogWrite(LED_PIN, raw >> 2);        // -> 0..255

  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (line == "adc") {
        Serial.print("ADC0=");
        Serial.println(raw);
      }
      line = "";
    } else {
      line += c;
    }
  }
  delay(10);
  /* END SOLUTION */
}
