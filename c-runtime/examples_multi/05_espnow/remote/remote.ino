// 05_espnow / remote — ESP32 · Arduino (giai đoạn G4a): tay cầm gửi ESP-NOW
//
//  - Nút GPIO13 (kéo lên, nhấn = LOW): gửi lệnh unicast 'C' tới hub
//  - Biến trở GPIO34: mỗi 500 ms broadcast 'P' + giá trị 0..4095
//  - Callback gửi in OK/FAIL như chip thật (FAIL khi hub tắt, khác kênh, sai MAC)
#include <WiFi.h>
#include <esp_now.h>

// MAC của hub: chép từ Serial của hub hoặc từ bảng thuộc tính board "hub"
uint8_t HUB_MAC[] = {0x24, 0x0A, 0xC4, 0x65, 0xAC, 0xF0};
uint8_t BCAST[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
const int BTN = 13, POT = 34;
uint8_t cmdNo = 0;

void onSent(const uint8_t *mac, esp_now_send_status_t st) {
  if (memcmp(mac, BCAST, 6) == 0) return;          // broadcast luôn "thành công"
  Serial.printf("Gui toi %02X:%02X:%02X:%02X:%02X:%02X: %s\n", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5],
                st == ESP_NOW_SEND_SUCCESS ? "OK" : "FAIL");
}

void addPeer(const uint8_t *mac) {
  esp_now_peer_info_t p = {};
  memcpy(p.peer_addr, mac, 6);
  p.channel = 0;                                   // kênh hiện tại
  p.encrypt = false;
  if (esp_now_add_peer(&p) != ESP_OK) Serial.println("Loi add_peer");
}

void setup() {
  Serial.begin(115200);
  pinMode(BTN, INPUT_PULLUP);
  WiFi.mode(WIFI_STA);
  Serial.print("MAC remote: ");
  Serial.println(WiFi.macAddress());
  if (esp_now_init() != ESP_OK) {
    Serial.println("Loi esp_now_init");
    return;
  }
  esp_now_register_send_cb(onSent);
  addPeer(HUB_MAC);
  addPeer(BCAST);
}

int lastBtn = HIGH;
unsigned long lastPot = 0;

void loop() {
  int b = digitalRead(BTN);
  if (b == LOW && lastBtn == HIGH) {
    uint8_t msg[2] = {'C', ++cmdNo};
    esp_err_t r = esp_now_send(HUB_MAC, msg, sizeof msg);
    Serial.printf("Nhan nut -> gui lenh %u (%s)\n", cmdNo, r == ESP_OK ? "da xep hang" : esp_err_to_name(r));
  }
  lastBtn = b;
  if (millis() - lastPot >= 500) {
    lastPot = millis();
    uint16_t v = analogRead(POT);
    uint8_t msg[3] = {'P', (uint8_t)(v & 0xFF), (uint8_t)(v >> 8)};
    esp_now_send(BCAST, msg, sizeof msg);
  }
  delay(10);
}
