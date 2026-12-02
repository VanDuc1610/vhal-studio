/*
 * 01_blink_serial — Arduino Mega 2560 (giai đoạn M3, PROJECT_SPEC 38.3)
 *
 *  - LED "L" trên board (D13 = LED_BUILTIN) nháy mỗi 500 ms.
 *  - In "millis=..." ra Serial (UART0, D0/D1) mỗi lần đổi trạng thái.
 */

void setup() {
  Serial.begin(9600);
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.println(F("01_blink_serial: LED L nhay 500 ms"));
}

void loop() {
  digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
  Serial.print(F("millis="));
  Serial.println(millis());
  delay(500);
}
