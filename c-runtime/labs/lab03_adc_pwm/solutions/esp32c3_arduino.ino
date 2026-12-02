// Lời giải tham chiếu — Lab 03 (ESP32-C3 · Arduino)
// ADC0 = GPIO0, LED0 = GPIO3 (LEDC 8 bit), UART = Serial.
const int LED_PIN = 3;   // LED0 (LED_BUILTIN trên ESP32-C3 là LED RGB)

const int POT_PIN = 0;

/* BEGIN SOLUTION: Bộ đệm dòng lệnh UART. */
String line;
/* END SOLUTION */

void setup() {
  Serial.begin(115200);
  ledcAttach(LED_PIN, 5000, 8);      // 5 kHz, 8 bit (0..255)
}

void loop() {
  /* BEGIN SOLUTION: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
  int raw = analogRead(POT_PIN);         // 0..4095
  ledcWrite(LED_PIN, raw >> 4);      // -> 0..255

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
