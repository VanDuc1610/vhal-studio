// 05_espnow / sensor — ESP32 · Arduino (giai đoạn G4a): trạm nhiệt độ broadcast ESP-NOW mỗi giây
#include <WiFi.h>
#include <esp_now.h>
#include <DHT.h>

DHT dht(15, DHT22);
uint8_t BCAST[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

void setup() {
  Serial.begin(115200);
  dht.begin();
  WiFi.mode(WIFI_STA);
  Serial.print("MAC sensor: ");
  Serial.println(WiFi.macAddress());
  if (esp_now_init() != ESP_OK) {
    Serial.println("Loi esp_now_init");
    return;
  }
  esp_now_peer_info_t p = {};
  memcpy(p.peer_addr, BCAST, 6);
  esp_now_add_peer(&p);
}

void loop() {
  float t = dht.readTemperature();
  if (!isnan(t)) {
    uint8_t msg[5] = {'T'};
    memcpy(msg + 1, &t, 4);
    esp_now_send(BCAST, msg, sizeof msg);
    Serial.printf("Gui T=%.1f C\n", t);
  }
  delay(1000);
}
