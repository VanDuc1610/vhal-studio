// Code mẫu — Lab 03 (ESP32-C3 · Arduino)
// ADC0 = GPIO0, LED0 = GPIO3 (LEDC 8 bit), UART = Serial.
const int LED_PIN = 3;   // LED0 (LED_BUILTIN trên ESP32-C3 là LED RGB)

const int POT_PIN = 0;

/* TODO: Bộ đệm dòng lệnh UART. */

void setup() {
  Serial.begin(115200);
  ledcAttach(LED_PIN, 5000, 8);      // 5 kHz, 8 bit (0..255)
}

void loop() {
  /* TODO: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
}
