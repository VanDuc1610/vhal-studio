// Code mẫu — Lab 02 (ESP32-C3 · Arduino)
// BTN0 = nút BOOT = GPIO9 (INPUT_PULLUP: nhấn đọc ra LOW), LED0 = GPIO3.
const int LED_PIN = 3;   // LED0 (LED_BUILTIN trên ESP32-C3 là LED RGB)

const int BTN_PIN = 9;

/* TODO: Biến trạng thái cho chống dội. */

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  digitalWrite(LED_PIN, LOW);
}

void loop() {
  /* TODO: Mỗi lần nhấn (chống dội ~20 ms) đảo LED và in "LED0 ON"/"LED0 OFF". */
}
