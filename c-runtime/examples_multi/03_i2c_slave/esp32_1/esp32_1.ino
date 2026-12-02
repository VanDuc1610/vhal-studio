// multi/03_i2c_slave — board "esp32_1": ESP32 · Arduino làm I2C slave @0x42 (G3, PROJECT_SPEC 25.3)
//
//  - Wire.begin(0x42): SDA GPIO21 / SCL GPIO22 nối bus I2C1 của main (F446)
//  - master đọc 2 byte -> onRequest trả giá trị biến trở GPIO34 (0..4095, byte cao trước)
//  - master ghi 0x01  -> onReceive đảo LED GPIO2
#include <Wire.h>

const uint8_t SLAVE_ADDR = 0x42;
const int POT_PIN = 34, LED_PIN = 2;

volatile uint16_t potValue = 0;
volatile bool ledOn = false;
volatile int commands = 0;
int shownCommands = 0;

void onRequest() {
  uint16_t v = potValue;
  Wire.write((uint8_t)(v >> 8));
  Wire.write((uint8_t)(v & 0xFF));
}

void onReceive(int n) {
  while (Wire.available()) {
    if (Wire.read() == 0x01) {
      ledOn = !ledOn;
      commands++;
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  Wire.onReceive(onReceive);
  Wire.onRequest(onRequest);
  Wire.begin(SLAVE_ADDR);
  Serial.println("esp32_1 (ESP32): I2C slave 0x42, bien tro GPIO34, LED GPIO2");
}

void loop() {
  potValue = analogRead(POT_PIN);
  digitalWrite(LED_PIN, ledOn ? HIGH : LOW);
  if (commands != shownCommands) {
    shownCommands = commands;
    Serial.print("LENH LED ");
    Serial.print(shownCommands);
    Serial.println(ledOn ? " -> BAT" : " -> TAT");
  }
  delay(20);
}
