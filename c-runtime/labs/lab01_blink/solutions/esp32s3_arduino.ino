// Lời giải tham chiếu — Lab 01 (ESP32-S3 · Arduino). LED0 = GPIO2.
const int LED_PIN = 2;   // LED0 (LED_BUILTIN trên ESP32-S3 là LED RGB)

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
