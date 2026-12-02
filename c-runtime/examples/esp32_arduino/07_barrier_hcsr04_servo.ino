// 07_barrier_hcsr04_servo.ino — ESP32 · Arduino: barie tự động (giai đoạn F4, PROJECT_SPEC 19.7)
//
//  Dựng trên bàn làm việc 3D: tấm đế fomex, ESP32, HC-SR04, servo, nút; một THANH gắn vào trục (horn)
//  của servo làm cần barie — khi chạy, cần quay theo servo.
//
//  - HC-SR04 (TRIG GPIO12, ECHO GPIO39)  : có vật gần hơn 20 cm -> mở barie
//  - Servo (GPIO33)                       : 1500 µs = đóng (cần nằm ngang, 90°), 2500 µs = mở (180°)
//  - Nút (GPIO0, BOOT, kích mức thấp)     : nhấn -> mở cưỡng bức 3 giây
//  - Serial 115200                        : in khoảng cách và trạng thái khi đổi
//  (Chân trùng đấu dây mặc định của board esp32_arduino, nên chạy được ngay không cần sửa đấu dây.)
#include <ESP32Servo.h>

const int TRIG = 12, ECHO = 39, SERVO_PIN = 33, BUTTON = 0;
const int US_CLOSED = 1500, US_OPEN = 2500;
const float OPEN_BELOW_CM = 20.0f;
const unsigned long FORCE_MS = 3000;

Servo gate;
bool isOpen = false;
unsigned long forceUntil = 0;

float distanceCm() {
  digitalWrite(TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  unsigned long us = pulseIn(ECHO, HIGH, 30000);   // không có vật: ECHO 38 ms -> hết giờ -> 0
  return us ? us * 0.0343f / 2 : -1;
}

void setGate(bool open, float cm) {
  if (open == isOpen) return;
  isOpen = open;
  gate.writeMicroseconds(open ? US_OPEN : US_CLOSED);
  Serial.print(open ? "MO barie" : "DONG barie");
  Serial.print("  khoang cach=");
  if (cm < 0) Serial.println("khong co vat");
  else { Serial.print(cm, 1); Serial.println(" cm"); }
}

void setup() {
  Serial.begin(115200);
  pinMode(TRIG, OUTPUT);
  pinMode(ECHO, INPUT);
  pinMode(BUTTON, INPUT_PULLUP);
  gate.attach(SERVO_PIN, 500, 2500);
  gate.writeMicroseconds(US_CLOSED);
  Serial.println("07_barrier: HC-SR04 + servo + nut (mo khi < 20 cm)");
}

void loop() {
  float cm = distanceCm();
  if (digitalRead(BUTTON) == LOW) forceUntil = millis() + FORCE_MS;
  bool near = cm >= 0 && cm < OPEN_BELOW_CM;
  setGate(near || millis() < forceUntil, cm);
  delay(100);
}
