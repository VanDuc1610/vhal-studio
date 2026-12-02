// Lời giải tham chiếu — Lab 03 (Raspberry Pi Pico / Pico 2 · Arduino)
// ADC0 = A0 = GP26 (analogRead mặc định 10 bit, 0..1023), LED0 = LED_BUILTIN = GP25 (mọi chân có PWM), UART = Serial (USB).

const int LED_PIN = LED_BUILTIN;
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
