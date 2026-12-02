// Lời giải tham chiếu — Lab 01 (Arduino AVR: Uno / Nano / Mega). LED0 = LED_BUILTIN = D13 (LED "L").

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
