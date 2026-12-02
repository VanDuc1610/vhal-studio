// 04_multi_file_sketch.ino — ESP32 · Arduino, dự án nhiều file (giai đoạn E1)
//
//  - File chính: setup()/loop(). Hàm ở file .ino khác (commands.ino) dùng được ngay,
//    không cần khai báo trước: công cụ tự sinh prototype như Arduino IDE.
//  - Lớp Blinker ở blinker.h / blinker.cpp (C++ thường, tự #include <Arduino.h>).
//  - Đấu dây trong vhal.json: LED0 = GPIO2 (LED_BUILTIN), LED1 = GPIO27, nút = GPIO0 (BOOT).
#include "blinker.h"
#include "config.h"

Blinker heartbeat(HEART_PIN, HEART_MS);
bool ledOn = false;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  pinMode(BTN_PIN, INPUT_PULLUP);
  heartbeat.begin();
  Serial.println("04_multi_file_sketch: nhan BOOT de dao LED, go 'ping' / 'led'");
}

void loop() {
  if (buttonPressed()) {            // định nghĩa ở commands.ino
    ledOn = !ledOn;
    digitalWrite(LED_PIN, ledOn ? HIGH : LOW);
    Serial.printf("BOOT -> LED %s\n", ledOn ? "ON" : "OFF");
  }
  heartbeat.update();
  handleSerial();                   // định nghĩa ở commands.ino
  delay(5);
}
