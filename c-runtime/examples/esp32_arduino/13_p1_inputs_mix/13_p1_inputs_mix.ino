// 13_p1_inputs_mix — ESP32 DevKit · Arduino (giai đoạn P1, PROJECT_SPEC 31.5)
//
//  - Joystick KY-023: VRx GPIO34, VRy GPIO35 (ADC1), SW GPIO25 (INPUT_PULLUP, nhấn = LOW)
//      -> 2 servo pan GPIO18 / tilt GPIO19; nhấn SW thì cả hai về giữa (90°)
//  - Công tắc hành trình GPIO27 (INPUT_PULLUP, chạm = LOW) -> dừng động cơ DC (L298N IN1 GPIO16, IN2 GPIO17)
//  - Cảm biến Hall A3144 GPIO26 (attachInterrupt cạnh xuống) -> đếm vòng, in vòng/phút mỗi giây
//  - Cảm biến rung SW-420 GPIO14 (rung = HIGH) hoặc cảm biến nghiêng SW-520D GPIO13 (INPUT_PULLUP, nghiêng = HIGH)
//      -> còi GPIO23 tone 2 kHz
#include <ESP32Servo.h>

const int JOY_X = 34;        // VRx
const int JOY_Y = 35;        // VRy
const int JOY_SW = 25;       // SW joystick
const int SERVO_PAN = 18;
const int SERVO_TILT = 19;
const int LIMIT_PIN = 27;    // công tắc hành trình
const int HALL_PIN = 26;     // Hall A3144
const int VIB_PIN = 14;      // SW-420
const int TILT_PIN = 13;     // SW-520D
const int MOTOR_IN1 = 16;
const int MOTOR_IN2 = 17;
const int BUZZER_PIN = 23;

Servo pan, tilt;
volatile unsigned long hallCount = 0;

void IRAM_ATTR onHall() { hallCount++; }

void setup() {
  Serial.begin(115200);
  pinMode(JOY_SW, INPUT_PULLUP);
  pinMode(LIMIT_PIN, INPUT_PULLUP);
  pinMode(TILT_PIN, INPUT_PULLUP);
  pinMode(VIB_PIN, INPUT);
  pinMode(HALL_PIN, INPUT_PULLUP);
  pinMode(MOTOR_IN1, OUTPUT);
  pinMode(MOTOR_IN2, OUTPUT);
  pan.attach(SERVO_PAN, 500, 2500);
  tilt.attach(SERVO_TILT, 500, 2500);
  attachInterrupt(digitalPinToInterrupt(HALL_PIN), onHall, FALLING);
  Serial.println("13_p1_inputs_mix: joystick = pan/tilt, SW = ve giua, hanh trinh = dung motor, Hall = rpm, rung/nghieng = coi");
}

int lastPan = -1, lastTilt = -1, lastRun = -1, lastAlarm = -1;
unsigned long tRpm = 0, hallPrev = 0;

void loop() {
  int p = map(analogRead(JOY_X), 0, 4095, 0, 180);
  int t = map(analogRead(JOY_Y), 0, 4095, 0, 180);
  bool sw = digitalRead(JOY_SW) == LOW;
  bool hit = digitalRead(LIMIT_PIN) == LOW;
  bool vib = digitalRead(VIB_PIN) == HIGH;
  bool tlt = digitalRead(TILT_PIN) == HIGH;
  int alarm = vib || tlt;
  if (sw) { p = 90; t = 90; }
  if (p != lastPan || t != lastTilt) {
    lastPan = p; lastTilt = t;
    pan.write(p);
    tilt.write(t);
    Serial.printf("PAN %d TILT %d%s\n", p, t, sw ? " (SW)" : "");
  }
  int run = !hit;
  if (run != lastRun) {
    lastRun = run;
    digitalWrite(MOTOR_IN1, run ? HIGH : LOW);
    digitalWrite(MOTOR_IN2, LOW);
    Serial.println(run ? "MOTOR RUN" : "LIMIT -> MOTOR STOP");
  }
  if (alarm != lastAlarm) {
    lastAlarm = alarm;
    if (alarm) tone(BUZZER_PIN, 2000); else noTone(BUZZER_PIN);
    Serial.printf("ALARM %d (rung %d, nghieng %d)\n", alarm, vib, tlt);
  }
  if (millis() - tRpm >= 1000) {
    unsigned long n = hallCount;
    tRpm = millis();
    if (n != hallPrev) Serial.printf("HALL %lu RPM %lu\n", n, (n - hallPrev) * 60);
    hallPrev = n;
  }
  delay(20);
}
