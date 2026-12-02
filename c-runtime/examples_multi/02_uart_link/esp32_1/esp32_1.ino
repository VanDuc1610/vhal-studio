// multi/02_uart_link — board "esp32_1": ESP32 · Arduino, cửa servo nhận nhiệt độ qua dây UART (G2, PROJECT_SPEC 24.3)
//
//  - Serial2 115200 8N1, RX GPIO16 ← main PA9, TX GPIO17 → main PA10
//  - Mỗi dòng "T=xx.x": in ra Serial, servo GPIO18 quay 90° khi > 30 °C (0° khi không), trả "ACK n"
//  - GPIO27 ← main PB0 (báo động): attachInterrupt đếm cạnh lên
#include <ESP32Servo.h>

const int SERVO_PIN = 18, ALARM_PIN = 27;
Servo door;
String line;
int acks = 0, angle = -1;
volatile int alarms = 0;
int shownAlarms = 0;

void IRAM_ATTR onAlarm() { alarms++; }

void setup() {
  Serial.begin(115200);
  Serial2.begin(115200, SERIAL_8N1, 16, 17);
  door.attach(SERVO_PIN, 500, 2500);
  door.write(0);
  pinMode(ALARM_PIN, INPUT);
  attachInterrupt(digitalPinToInterrupt(ALARM_PIN), onAlarm, RISING);
  Serial.println("esp32_1 (ESP32): Serial2 GPIO16/17 <- main, servo GPIO18");
}

void loop() {
  while (Serial2.available()) {
    char c = (char)Serial2.read();
    if (c == '\n') {
      if (line.startsWith("T=")) {
        float t = line.substring(2).toFloat();
        Serial.println(line);
        int want = t > 30.0f ? 90 : 0;
        if (want != angle) {
          angle = want;
          door.write(angle);
          Serial.print("SERVO ");
          Serial.println(angle);
        }
        Serial2.print("ACK ");
        Serial2.println(++acks);
      }
      line = "";
    } else if (c != '\r') {
      line += c;
    }
  }
  if (alarms != shownAlarms) {
    shownAlarms = alarms;
    Serial.print("BAO DONG ");
    Serial.println(shownAlarms);
  }
  delay(5);
}
