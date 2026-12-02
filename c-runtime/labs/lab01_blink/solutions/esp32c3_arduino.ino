// Lời giải tham chiếu — Lab 01 (ESP32-C3 · Arduino). LED0 = GPIO3.
const int LED_PIN = 3;   // LED0 (LED_BUILTIN trên ESP32-C3 là LED RGB)

void setup() {
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  /* BEGIN SOLUTION: Nháy LED_PIN: sáng 500 ms, tắt 500 ms. */
  digitalWrite(LED_PIN, HIGH);
  delay(500);
  digitalWrite(LED_PIN, LOW);
  delay(500);
  /* END SOLUTION */
}
