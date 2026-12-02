// 06_wifi_mqtt / sensor — ESP32 · Arduino (giai đoạn G4b, PROJECT_SPEC 28): vào Wi-Fi, publish nhiệt độ MQTT
//
//  - Wi-Fi "PhongLab" (khai báo trong system.json -> wifi), broker MQTT có sẵn ở broker.local:1883
//  - DHT22 GPIO15: publish "lab/temp" mỗi 2 giây
#include <WiFi.h>
#include <PubSubClient.h>
#include <DHT.h>

const char *SSID = "PhongLab", *PASS = "12345678";
WiFiClient net;
PubSubClient mqtt(net);
DHT dht(15, DHT22);
unsigned long last = 0;

void reconnect() {
  while (!mqtt.connected()) {
    if (mqtt.connect("sensor")) Serial.println("MQTT da ket noi");
    else { Serial.printf("MQTT loi %d, thu lai\n", mqtt.state()); delay(1000); }
  }
}

void setup() {
  Serial.begin(115200);
  dht.begin();
  WiFi.begin(SSID, PASS);
  Serial.print("Dang vao Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    if (WiFi.status() == WL_CONNECT_FAILED) { Serial.println("\nSai mat khau Wi-Fi"); delay(2000); }
    if (WiFi.status() == WL_NO_SSID_AVAIL) { Serial.println("\nKhong thay Wi-Fi"); delay(2000); }
    Serial.print(".");
    delay(200);
  }
  Serial.print("\nIP: ");
  Serial.println(WiFi.localIP());
  mqtt.setServer("broker.local", 1883);
}

void loop() {
  reconnect();
  mqtt.loop();
  if (millis() - last >= 2000) {
    last = millis();
    float t = dht.readTemperature();
    if (!isnan(t)) {
      char buf[16];
      snprintf(buf, sizeof buf, "%.1f", t);
      mqtt.publish("lab/temp", buf);
      Serial.printf("Gui lab/temp = %s\n", buf);
    }
  }
  delay(10);
}
