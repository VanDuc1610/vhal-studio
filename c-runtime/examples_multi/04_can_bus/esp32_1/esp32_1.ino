// multi/04_can_bus — board "esp32_1": ESP32 · Arduino trên bus CAN 500 kbit/s (G3, PROJECT_SPEC 25.3)
//
//  - thư viện CAN (sandeepmistry), transceiver SN65HVD230: CRX GPIO4, CTX GPIO5
//  - nhận mọi khung, in nhiệt độ khi khung 0x100 đổi giá trị
//  - mỗi giây gửi heartbeat id 0x700 (1 byte đếm)
#include <CAN.h>

int shownT10 = -10000;
uint8_t beat = 0;
unsigned long nextBeat = 0;

void setup() {
  Serial.begin(115200);
  CAN.setPins(4, 5);
  if (!CAN.begin(500E3)) {
    Serial.println("CAN begin loi");
    while (true) delay(1000);
  }
  Serial.println("esp32_1 (ESP32): CAN 500 kbit/s, RX GPIO4 / TX GPIO5");
}

void loop() {
  int n;
  while ((n = CAN.parsePacket()) > 0) {
    if (CAN.packetId() == 0x100 && n >= 2) {
      int hi = CAN.read();
      int lo = CAN.read();
      int t10 = (int16_t)((hi << 8) | lo);
      if (t10 != shownT10) {
        shownT10 = t10;
        Serial.print("CAN 0x100 T=");
        Serial.print(t10 / 10);
        Serial.print(".");
        Serial.println(abs(t10) % 10);
      }
    }
  }
  if (millis() >= nextBeat) {
    nextBeat = millis() + 1000;
    CAN.beginPacket(0x700);
    CAN.write(++beat);
    if (!CAN.endPacket()) Serial.println("CAN gui loi: khong board nao nhan (loi ACK)");
  }
  delay(5);
}
