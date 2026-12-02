/*
 * 07_avr_mega_uno / mega — Arduino Mega 2560 (giai đoạn M3, PROJECT_SPEC 38)
 *
 * Serial  (UART0, USB)  : Serial Monitor.
 * Serial1 (D18 TX, D19 RX) nối sang Uno D0 (RX) / D1 (TX), chung GND.
 * Mỗi giây gửi "PING n" cho Uno; nhấn nút D2 gửi "LED" (Uno đảo LED L).
 * Uno trả lời "PONG n" -> in ra Serial Monitor của Mega.
 */
const int BTN = 2;
unsigned long last = 0;
int n = 0;
bool lastDown = false;
String line;

void setup() {
  Serial.begin(9600);
  Serial1.begin(9600);
  pinMode(BTN, INPUT_PULLUP);
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.println(F("mega: Serial1 -> Uno"));
}

void loop() {
  if (millis() - last >= 1000) {
    last = millis();
    Serial1.print(F("PING "));
    Serial1.println(++n);
  }
  bool down = digitalRead(BTN) == LOW;
  if (down && !lastDown) {
    Serial1.println(F("LED"));
    Serial.println(F("gui LED"));
  }
  lastDown = down;
  while (Serial1.available() > 0) {
    char c = (char)Serial1.read();
    if (c == '\r') continue;
    if (c == '\n') {
      Serial.print(F("uno: "));
      Serial.println(line);
      digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
      line = "";
    } else {
      line += c;
    }
  }
  delay(5);
}
