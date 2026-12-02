// Code mẫu — Lab 03 (Raspberry Pi Pico / Pico 2 · Arduino)
// ADC0 = A0 = GP26 (analogRead mặc định 10 bit, 0..1023), LED0 = LED_BUILTIN = GP25 (mọi chân có PWM), UART = Serial (USB).

const int LED_PIN = LED_BUILTIN;
const int POT_PIN = A0;

/* TODO: Bộ đệm dòng lệnh UART. */

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
}

void loop() {
  /* TODO: PWM LED theo biến trở; lệnh UART "adc" -> in "ADC0=<giá trị>". */
}
