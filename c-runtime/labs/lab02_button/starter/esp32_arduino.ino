// Code mẫu — Lab 02 (ESP32 · Arduino)
// BTN0 = nút BOOT = GPIO0 (INPUT_PULLUP: nhấn đọc ra LOW), LED0 = LED_BUILTIN = GPIO2.

const int BTN_PIN = 0;

/* TODO: Biến trạng thái cho chống dội. */

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  digitalWrite(LED_BUILTIN, LOW);
}

void loop() {
  /* TODO: Mỗi lần nhấn (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
}
