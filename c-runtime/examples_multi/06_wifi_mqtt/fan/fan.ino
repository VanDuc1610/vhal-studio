// 06_wifi_mqtt / fan — ESP32 · Arduino (giai đoạn G4b): quạt điều khiển qua MQTT
//
//  - subscribe "lab/temp": chế độ tự động bật relay khi > 30 °C
//  - subscribe "lab/fan/cmd": "ON" / "OFF" / "AUTO" (publish từ tab Mạng của UI, giả lập app điện thoại)
//  - UDP cổng 4210: in gói "hello" do display broadcast
#include <WiFi.h>
#include <WiFiUdp.h>
#include <PubSubClient.h>

const char *SSID = "PhongLab", *PASS = "12345678";
const int RELAY = 26;                  // relay kích mức thấp
WiFiClient net;
PubSubClient mqtt(net);
WiFiUDP udp;
bool fan = false, autoMode = true;
float lastT = 0;

void setFan(bool on, const char *why) {
  if (on == fan) return;
  fan = on;
  digitalWrite(RELAY, fan ? LOW : HIGH);
  Serial.printf("Quat %s (%s)\n", fan ? "BAT" : "TAT", why);
  mqtt.publish("lab/fan/state", fan ? "ON" : "OFF", true);
}

void onMsg(char *topic, uint8_t *payload, unsigned int len) {
  char msg[32];
  unsigned int n = len < sizeof msg - 1 ? len : sizeof msg - 1;
  memcpy(msg, payload, n);
  msg[n] = '\0';
  if (strcmp(topic, "lab/temp") == 0) {
    lastT = atof(msg);
    if (autoMode) setFan(lastT > 30.0, "tu dong");
  } else if (strcmp(topic, "lab/fan/cmd") == 0) {
    Serial.printf("Lenh: %s\n", msg);
    if (strcmp(msg, "ON") == 0) { autoMode = false; setFan(true, "lenh"); }
    else if (strcmp(msg, "OFF") == 0) { autoMode = false; setFan(false, "lenh"); }
    else if (strcmp(msg, "AUTO") == 0) { autoMode = true; setFan(lastT > 30.0, "tu dong"); }
  }
}

void reconnect() {
  while (!mqtt.connected()) {
    if (mqtt.connect("fan")) {
      mqtt.subscribe("lab/temp");
      mqtt.subscribe("lab/fan/cmd");
      Serial.println("MQTT da ket noi, da subscribe");
    } else {
      delay(1000);
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(RELAY, OUTPUT);
  digitalWrite(RELAY, HIGH);
  WiFi.begin(SSID, PASS);
  while (WiFi.status() != WL_CONNECTED) delay(200);
  Serial.print("IP: ");
  Serial.println(WiFi.localIP());
  mqtt.setServer("broker.local", 1883);
  mqtt.setCallback(onMsg);
  udp.begin(4210);
}

void loop() {
  reconnect();
  mqtt.loop();
  int n = udp.parsePacket();
  if (n > 0) {
    char buf[64];
    int k = udp.read(buf, sizeof buf - 1);
    buf[k > 0 ? k : 0] = '\0';
    Serial.printf("UDP tu %s: %s\n", udp.remoteIP().toString().c_str(), buf);
  }
  delay(10);
}
