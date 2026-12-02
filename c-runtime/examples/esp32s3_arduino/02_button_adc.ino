/*
 * 02_button_adc — ESP32-S3-DevKitC-1 · Arduino (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - Nút BOOT (GPIO0, kích mức thấp): mỗi lần nhấn đảo LED GPIO2, in "LED0 ON" / "LED0 OFF".
 *  - Biến trở GPIO1 (ADC1_CH0): in "ADC=xxxx" mỗi 300 ms (12 bit).
 */
const int LED_PIN = 2;
const int BTN_PIN = 0;
const int POT_PIN = 1;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  analogReadResolution(12);
  Serial.println("02_button_adc: ESP32-S3-DevKitC-1");
}

void loop() {
  static bool led = false, last = true;
  static unsigned long t = 0;
  bool now = digitalRead(BTN_PIN);
  if (last && !now) {
    led = !led;
    digitalWrite(LED_PIN, led ? HIGH : LOW);
    Serial.println(led ? "LED0 ON" : "LED0 OFF");
  }
  last = now;
  if (millis() - t >= 300) {
    t = millis();
    Serial.printf("ADC=%d\n", analogRead(POT_PIN));
  }
  delay(10);
}
