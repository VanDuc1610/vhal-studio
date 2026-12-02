// Lời giải tham chiếu — Lab 04 (ESP32 · Arduino)
// LED0..LED7 = GPIO 2, 4, 5, 18, 19, 23, 25, 26. UART = Serial.

const int LED_PINS[8] = {2, 4, 5, 18, 19, 23, 25, 26};

/* BEGIN SOLUTION: Trạng thái LED, bộ đệm dòng và hàm xử lý lệnh. */
bool ledOn[8];
String line;

void handle(String cmd) {
  if (cmd == "status") {
    String s = "LEDS=";
    for (int i = 0; i < 8; i++) s += ledOn[i] ? '1' : '0';
    Serial.println(s);
    return;
  }
  int sp = cmd.indexOf(' ');
  if (sp > 0) {
    String verb = cmd.substring(0, sp);
    String arg = cmd.substring(sp + 1);
    bool numeric = arg.length() == 1 && arg[0] >= '0' && arg[0] <= '7';
    if (numeric) {
      int n = arg[0] - '0';
      if (verb == "on")          ledOn[n] = true;
      else if (verb == "off")    ledOn[n] = false;
      else if (verb == "toggle") ledOn[n] = !ledOn[n];
      else { Serial.println("ERR"); return; }
      digitalWrite(LED_PINS[n], ledOn[n] ? HIGH : LOW);
      Serial.println("OK");
      return;
    }
  }
  Serial.println("ERR");
}
/* END SOLUTION */

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < 8; i++) {
    pinMode(LED_PINS[i], OUTPUT);
    digitalWrite(LED_PINS[i], LOW);
  }
}

void loop() {
  /* BEGIN SOLUTION: Gom ký tự Serial thành dòng (bỏ '\r'), xử lý khi gặp '\n'. */
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (line.length() > 0) handle(line);
      line = "";
    } else {
      line += c;
    }
  }
  delay(5);
  /* END SOLUTION */
}
