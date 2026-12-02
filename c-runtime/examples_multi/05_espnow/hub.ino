// 05_espnow / hub — ESP32 · Arduino (giai đoạn G4a, PROJECT_SPEC 27): trung tâm nhận ESP-NOW
//
//  - Nhận lệnh unicast 'C' từ tay cầm  -> đảo LED GPIO2
//  - Nhận broadcast 'P' (biến trở)     -> servo GPIO18 quay theo
//  - Nhận broadcast 'T' (nhiệt độ)     -> hiện lên OLED @0x3C (21/22)
//  In MAC của mình lên Serial: chép MAC này vào HUB_MAC của tay cầm (hoặc chép từ bảng thuộc tính board).
#include <WiFi.h>
#include <esp_now.h>
#include <ESP32Servo.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

Servo servo;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);

volatile bool gotCmd = false, gotPot = false, gotTemp = false;
volatile uint8_t cmdNo = 0;
volatile uint16_t potVal = 0;
volatile float tempC = 0;
bool led = false;

// Chạy ở "Wi-Fi task": chỉ chép dữ liệu, xử lý trong loop()
void onRecv(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
  const uint8_t *m = info->src_addr;
  Serial.printf("Nhan %d byte tu %02X:%02X:%02X:%02X:%02X:%02X (RSSI %d)\n", len, m[0], m[1], m[2], m[3], m[4], m[5],
                info->rx_ctrl->rssi);
  if (len == 2 && data[0] == 'C') { cmdNo = data[1]; gotCmd = true; }
  else if (len == 3 && data[0] == 'P') { potVal = data[1] | (data[2] << 8); gotPot = true; }
  else if (len == 5 && data[0] == 'T') { float t; memcpy(&t, data + 1, 4); tempC = t; gotTemp = true; }
}

void setup() {
  Serial.begin(115200);
  pinMode(2, OUTPUT);
  servo.attach(18, 500, 2500);
  Wire.begin();
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  oled.setTextColor(SSD1306_WHITE);
  WiFi.mode(WIFI_STA);
  Serial.print("MAC hub: ");
  Serial.println(WiFi.macAddress());
  if (esp_now_init() != ESP_OK) {
    Serial.println("Loi esp_now_init");
    return;
  }
  esp_now_register_recv_cb(onRecv);
  Serial.println("hub san sang, kenh " + String(WiFi.channel()));
}

void loop() {
  if (gotCmd) {
    gotCmd = false;
    led = !led;
    digitalWrite(2, led ? HIGH : LOW);
    Serial.printf("LENH %u -> LED %s\n", cmdNo, led ? "BAT" : "TAT");
  }
  if (gotPot) {
    gotPot = false;
    servo.write(map(potVal, 0, 4095, 0, 180));
  }
  if (gotTemp) {
    gotTemp = false;
    oled.clearDisplay();
    oled.setTextSize(2);
    oled.setCursor(0, 0);
    oled.printf("T=%.1f C", tempC);
    oled.display();
    Serial.printf("Nhiet do tu sensor: %.1f C\n", tempC);
  }
  delay(10);
}
