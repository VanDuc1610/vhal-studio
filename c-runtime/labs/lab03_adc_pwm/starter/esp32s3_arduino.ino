// Code mẫu — Lab 03 (ESP32-S3 · Arduino)
// ADC0 = GPIO1, LED0 = GPIO2 (LEDC 8 bit), UART = Serial.
const int LED_PIN = 2;   // LED0 (LED_BUILTIN trên ESP32-S3 là LED RGB)

const int POT_PIN = 1;

/* TODO: Bộ đệm dòng lệnh UART. */

void setup() {
  Serial.begin(115200);
  ledcAttach(LED_PIN, 5000, 8);      // 5 kHz, 8 bit (0..255)
}

void loop() {
  /* TODO: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
}
