// Code mẫu — Lab 03 (ESP32 · Arduino)
// ADC0 = GPIO34, LED0 = LED_BUILTIN = GPIO2 (LEDC 8 bit), UART = Serial.

const int POT_PIN = 34;

/* TODO: Bộ đệm dòng lệnh UART. */

void setup() {
  Serial.begin(115200);
  ledcAttach(LED_BUILTIN, 5000, 8);      // 5 kHz, 8 bit (0..255)
}

void loop() {
  /* TODO: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
}
