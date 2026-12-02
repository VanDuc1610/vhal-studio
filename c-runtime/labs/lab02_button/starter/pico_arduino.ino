// Code mẫu — Lab 02 (Raspberry Pi Pico / Pico 2 · Arduino)
// BTN0 = GP16 (INPUT_PULLUP: nút nối GP16 với GND, nhấn đọc ra LOW), LED0 = LED_BUILTIN = GP25.

const int BTN_PIN = 16;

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
