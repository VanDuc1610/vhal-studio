// multi/01_two_boards — board "esp32_1": ESP32 · Arduino, cửa servo (G1, PROJECT_SPEC 23.7)
//
//  - Nút ở GPIO4 (kéo lên trong, nhấn = LOW): mỗi lần nhấn, servo đổi 0° <-> 90°
//  - Servo ở GPIO18 (ESP32Servo, 500–2500 µs)
//  - Serial 115200: in góc mỗi lần đổi
//  Chạy song song với board "main" (F446) trong cùng dự án; hai board chưa nối dây với nhau (G2).
#include <ESP32Servo.h>

const int BUTTON = 4, SERVO_PIN = 18;
Servo door;
int angle = 0;
bool lastDown = false;

void setup() {
  Serial.begin(115200);
  pinMode(BUTTON, INPUT_PULLUP);
  door.attach(SERVO_PIN, 500, 2500);
  door.write(angle);
  Serial.println("esp32_1 (ESP32): nut GPIO4 -> servo GPIO18 0/90 do");
}

void loop() {
  bool down = digitalRead(BUTTON) == LOW;
  if (down && !lastDown) {                 // cạnh nhấn
    angle = angle == 0 ? 90 : 0;
    door.write(angle);
    Serial.print("SERVO ");
    Serial.println(angle);
  }
  lastDown = down;
  delay(20);                               // chống dội đơn giản
}
