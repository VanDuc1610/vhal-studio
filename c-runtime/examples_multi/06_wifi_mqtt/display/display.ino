// 06_wifi_mqtt / display — ESP32 · Arduino (giai đoạn G4b): LCD + web server + UDP broadcast
//
//  - subscribe "lab/temp" và "lab/fan/state" -> LCD 1602 @0x27 (21/22)
//  - WiFiServer cổng 80: trang HTML nhỏ (thử bằng board khác hoặc test: GET http://display.local/)
//  - UDP broadcast "hello from display" tới 192.168.4.255:4210 mỗi 5 giây
#include <WiFi.h>
#include <WiFiUdp.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>

const char *SSID = "PhongLab", *PASS = "12345678";
WiFiClient net;
PubSubClient mqtt(net);
WiFiServer web(80);
WiFiUDP udp;
LiquidCrystal_I2C lcd(0x27, 16, 2);
char temp[16] = "--", fanState[8] = "?";
unsigned long lastHello = 0;

void show() {
  lcd.setCursor(0, 0);
  lcd.printf("T: %-6s C     ", temp);
  lcd.setCursor(0, 1);
  lcd.printf("Quat: %-4s      ", fanState);
}

void onMsg(char *topic, uint8_t *payload, unsigned int len) {
  char *dst = strcmp(topic, "lab/temp") == 0 ? temp : fanState;
  size_t cap = dst == temp ? sizeof temp : sizeof fanState;
  unsigned int n = len < cap - 1 ? len : cap - 1;
  memcpy(dst, payload, n);
  dst[n] = '\0';
  show();
}

void setup() {
  Serial.begin(115200);
  Wire.begin();
  lcd.init();
  lcd.backlight();
  lcd.print("Dang vao Wi-Fi");
  WiFi.begin(SSID, PASS);
  while (WiFi.status() != WL_CONNECTED) delay(200);
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());
  mqtt.setServer("broker.local", 1883);
  mqtt.setCallback(onMsg);
  web.begin();
  udp.begin(4211);
  lcd.clear();
  show();
}

void serveWeb() {
  WiFiClient c = web.available();
  if (!c) return;
  String req = c.readStringUntil('\n');
  Serial.print("HTTP: ");
  Serial.println(req);
  while (c.connected() && c.available()) {
    String line = c.readStringUntil('\n');
    if (line.length() <= 1) break;
  }
  String body = String("<html><body><h1>Phong Lab</h1><p>Nhiet do: ") + temp + " C</p><p>Quat: " + fanState +
                "</p></body></html>";
  c.print("HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\nContent-Length: ");
  c.print(body.length());
  c.print("\r\n\r\n");
  c.print(body);
  c.stop();
}

void loop() {
  if (!mqtt.connected() && mqtt.connect("display")) {
    mqtt.subscribe("lab/temp");
    mqtt.subscribe("lab/fan/state");
  }
  mqtt.loop();
  serveWeb();
  if (millis() - lastHello >= 5000) {
    lastHello = millis();
    udp.beginPacket(WiFi.broadcastIP(), 4210);
    udp.print("hello from display");
    udp.endPacket();
  }
  delay(10);
}
