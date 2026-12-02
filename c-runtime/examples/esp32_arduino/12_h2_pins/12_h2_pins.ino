/*
 * 12_h2_pins — ESP32 (Arduino): ví dụ CỐ Ý SAI chân để thử công cụ "Cấu hình" (H2).
 *
 * Mở Công cụ ▾ > Cấu hình để xem:
 *  1. LED_PIN = 34: GPIO34–39 chỉ vào, pinMode(OUTPUT) không có tác dụng -> func_unavailable.
 *  2. POT_PIN = 4 là ADC2: khi Wi-Fi bật, ESP32 dành ADC2 cho Wi-Fi -> analogRead lỗi (esp32_adc2_wifi).
 *     Đổi sang chân ADC1 (GPIO32–39) là hết.
 * Code vẫn biên dịch và chạy: lệch chỉ là cảnh báo.
 */
#include <WiFi.h>

#define LED_PIN 34   // sai: GPIO34 chỉ vào
#define POT_PIN 4    // sai khi dùng Wi-Fi: GPIO4 = ADC2_CH0

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  WiFi.mode(WIFI_STA);
  WiFi.begin("VHAL-WiFi", "12345678");
  Serial.println("12_h2_pins: mo Cong cu > Cau hinh de xem 2 cho sai chan");
}

void loop() {
  int v = analogRead(POT_PIN);
  digitalWrite(LED_PIN, v > 2000 ? HIGH : LOW);
  Serial.println(v);
  delay(500);
}
