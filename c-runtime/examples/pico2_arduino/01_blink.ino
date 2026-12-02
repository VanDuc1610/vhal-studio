/*
 * 01_blink — Raspberry Pi Pico 2 (RP2350) · Arduino (kiểu arduino-pico; giai đoạn M4, PROJECT_SPEC 39.3)
 *
 *  - LED_BUILTIN (GP25) nháy 500 ms.
 *  - In "tick N" ra Serial (USB) — hiện trên Serial Monitor.
 */
unsigned long n = 0;

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.println("01_blink: LED GP25 nhay 500 ms");
}

void loop() {
  digitalWrite(LED_BUILTIN, HIGH);
  delay(500);
  digitalWrite(LED_BUILTIN, LOW);
  delay(500);
  Serial.print("tick ");
  Serial.println(n++);
}
