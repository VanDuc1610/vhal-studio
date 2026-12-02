/*
 * 07_avr_mega_uno / uno — Arduino Uno R3 (giai đoạn M3, PROJECT_SPEC 38)
 *
 * Serial (UART0: D0 RX / D1 TX) nối với Serial1 của Mega (đèn RX/TX trên board nháy khi có byte).
 * "PING n" -> trả "PONG n"; "LED" -> đảo LED L (D13) và trả "LED ON"/"LED OFF".
 */
String line;
bool led = false;

void setup() {
  Serial.begin(9600);
  pinMode(LED_BUILTIN, OUTPUT);
}

void loop() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (line.startsWith("PING ")) {
        Serial.print(F("PONG "));
        Serial.println(line.substring(5));
      } else if (line == "LED") {
        led = !led;
        digitalWrite(LED_BUILTIN, led ? HIGH : LOW);
        Serial.println(led ? F("LED ON") : F("LED OFF"));
      }
      line = "";
    } else {
      line += c;
    }
  }
}
