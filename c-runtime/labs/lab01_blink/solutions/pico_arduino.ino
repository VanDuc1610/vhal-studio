// Lời giải tham chiếu — Lab 01 (Raspberry Pi Pico / Pico 2 · Arduino). LED0 = LED_BUILTIN = GP25.

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
}

void loop() {
  /* BEGIN SOLUTION: Nháy LED_BUILTIN: sáng 500 ms, tắt 500 ms. */
  digitalWrite(LED_BUILTIN, HIGH);
  delay(500);
  digitalWrite(LED_BUILTIN, LOW);
  delay(500);
  /* END SOLUTION */
}
