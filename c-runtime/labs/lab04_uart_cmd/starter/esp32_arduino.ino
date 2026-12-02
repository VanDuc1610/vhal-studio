// Code mẫu — Lab 04 (ESP32 · Arduino)
// LED0..LED7 = GPIO 2, 4, 5, 18, 19, 23, 25, 26. UART = Serial.

const int LED_PINS[8] = {2, 4, 5, 18, 19, 23, 25, 26};

/* TODO: Trạng thái LED, bộ đệm dòng và hàm xử lý lệnh. */

void setup() {
  Serial.begin(115200);
  for (int i = 0; i < 8; i++) {
    pinMode(LED_PINS[i], OUTPUT);
    digitalWrite(LED_PINS[i], LOW);
  }
}

void loop() {
  /* TODO: Gom ký tự Serial thành dòng (bỏ '\r'), xử lý khi gặp '\n'. */
}
