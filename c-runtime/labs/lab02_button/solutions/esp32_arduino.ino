// Lời giải tham chiếu — Lab 02 (ESP32 · Arduino)
// BTN0 = nút BOOT = GPIO0 (INPUT_PULLUP: nhấn đọc ra LOW), LED0 = LED_BUILTIN = GPIO2.

const int BTN_PIN = 0;

/* BEGIN SOLUTION: Biến trạng thái cho chống dội. */
bool led = false, stableDown = false, lastDown = false;
unsigned long changedAt = 0;
/* END SOLUTION */

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  digitalWrite(LED_BUILTIN, LOW);
}

void loop() {
  /* BEGIN SOLUTION: Mỗi lần nhấn (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
  bool down = digitalRead(BTN_PIN) == LOW;
  unsigned long now = millis();
  if (down != lastDown) {
    lastDown = down;
    changedAt = now;
  }
  if (down != stableDown && now - changedAt >= 20) {
    stableDown = down;
    if (stableDown) {
      led = !led;
      digitalWrite(LED_BUILTIN, led ? HIGH : LOW);
      Serial.println(led ? "LED0 ON" : "LED0 OFF");
    }
  }
  delay(5);
  /* END SOLUTION */
}
