// Code mẫu — Lab 02 (ESP32-S3 · Arduino)
// BTN0 = nút BOOT = GPIO0 (INPUT_PULLUP: nhấn đọc ra LOW), LED0 = GPIO2.
const int LED_PIN = 2;   // LED0 (LED_BUILTIN trên ESP32-S3 là LED RGB)

const int BTN_PIN = 0;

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
