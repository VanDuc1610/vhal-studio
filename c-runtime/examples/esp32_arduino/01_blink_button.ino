// 01_blink_button.ino — ESP32 · Arduino
//
//  - Nút BOOT (GPIO0, INPUT_PULLUP -> nhấn = LOW): đảo LED_BUILTIN (GPIO2), có chống dội
//  - GPIO4: nhịp tim 500 ms
//  - Serial: gõ "ping", "led" hoặc "millis"
//
// Lưu ý: khác Arduino IDE, hãy khai báo hàm trước khi dùng (prototype).

const int LED_PIN   = LED_BUILTIN;   // GPIO2
const int HEART_PIN = 4;
const int BTN_PIN   = 0;             // BOOT
const unsigned long DEBOUNCE_MS = 30;

bool ledOn = false;
bool beat = false;
int lastReading = HIGH;
int stableState = HIGH;
unsigned long lastChange = 0;
unsigned long lastBeat = 0;
String line;

void handleCommand(String cmd);

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  pinMode(HEART_PIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  Serial.println("01_blink_button (Arduino): nhan BOOT de dao LED, go 'ping' / 'led' / 'millis'");
}

void loop() {
  int reading = digitalRead(BTN_PIN);
  if (reading != lastReading) {
    lastChange = millis();
    lastReading = reading;
  }
  if (millis() - lastChange > DEBOUNCE_MS && reading != stableState) {
    stableState = reading;
    if (stableState == LOW) {               // vừa nhấn
      ledOn = !ledOn;
      digitalWrite(LED_PIN, ledOn ? HIGH : LOW);
      Serial.print("BOOT -> LED ");
      Serial.println(ledOn ? "ON" : "OFF");
    }
  }

  if (millis() - lastBeat >= 500) {
    lastBeat += 500;
    beat = !beat;
    digitalWrite(HEART_PIN, beat);
  }

  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (line.length() > 0) handleCommand(line);
      line = "";
    } else {
      line += c;
    }
  }
  delay(5);
}

void handleCommand(String cmd) {
  cmd.trim();
  if (cmd == "ping") {
    Serial.println("pong");
  } else if (cmd == "led") {
    Serial.println(String("LED dang ") + (ledOn ? "ON" : "OFF"));
  } else if (cmd == "millis") {
    Serial.printf("millis() = %lu\n", millis());
  } else {
    Serial.println("Lenh: ping | led | millis");
  }
}
