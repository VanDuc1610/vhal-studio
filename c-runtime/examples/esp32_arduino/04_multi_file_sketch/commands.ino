// commands.ino — được gộp sau file chính (luật Arduino IDE), dùng chung biến toàn cục.

String line;

bool buttonPressed() {
  static int last = HIGH, stable = HIGH;
  static unsigned long changed = 0;
  int r = digitalRead(BTN_PIN);
  if (r != last) {
    last = r;
    changed = millis();
  }
  if (millis() - changed > DEBOUNCE_MS && r != stable) {
    stable = r;
    return stable == LOW;           // vừa nhấn
  }
  return false;
}

void handleSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length() > 0) runCommand(line);
      line = "";
    } else {
      line += c;
    }
  }
}

void runCommand(String cmd) {
  cmd.trim();
  if (cmd == "ping") Serial.println("pong");
  else if (cmd == "led") Serial.println(String("LED dang ") + (ledOn ? "ON" : "OFF"));
  else Serial.println("Lenh: ping | led");
}
