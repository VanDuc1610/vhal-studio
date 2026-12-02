/*
 * 01_blink_rgb — ESP32-S3-DevKitC-1 · Arduino (giai đoạn M2, PROJECT_SPEC 37.3)
 *
 *  - LED RGB WS2812 trên board (GPIO48, RGB_BUILTIN) đổi đỏ -> xanh lá -> xanh dương mỗi 500 ms bằng rgbLedWrite().
 *  - LED thường ở GPIO2 (slot LED 0) nháy cùng nhịp. In "RGB=r,g,b".
 */
const int LED_PIN = 2;
const uint8_t COLORS[3][3] = {{64, 0, 0}, {0, 64, 0}, {0, 0, 64}};

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  Serial.println("01_blink_rgb: ESP32-S3-DevKitC-1");
}

void loop() {
  static int i = 0;
  const uint8_t *c = COLORS[i];
  rgbLedWrite(RGB_BUILTIN, c[0], c[1], c[2]);
  digitalWrite(LED_PIN, i % 2 == 0 ? HIGH : LOW);
  Serial.printf("RGB=%d,%d,%d\n", c[0], c[1], c[2]);
  i = (i + 1) % 3;
  delay(500);
}
