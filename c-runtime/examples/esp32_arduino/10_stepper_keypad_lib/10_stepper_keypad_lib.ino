/*
 * 10_stepper_keypad_lib — ESP32 · Arduino (giai đoạn F6, PROJECT_SPEC 21.5)
 * Dùng thư viện THẬT: Stepper (arduino-libraries) + Keypad (Mark Stanley / Alexander Brevig).
 *
 *  - Bàn phím 4x4: hàng 13 14 16 17, cột 18 19 21 22
 *  - 28BYJ-48 + ULN2003: IN1 4, IN2 5, IN3 23, IN4 15 (thư viện Stepper nhận thứ tự IN1, IN3, IN2, IN4)
 *  Phím 1..9: quay số đó × 45° (256 bước full-step); 'A' quay ngược 90°; '0' về vị trí 0.
 */
#include <Stepper.h>
#include <Keypad.h>

const byte ROWS = 4, COLS = 4;
char keys[ROWS][COLS] = {{'1','2','3','A'}, {'4','5','6','B'}, {'7','8','9','C'}, {'*','0','#','D'}};
byte rowPins[ROWS] = {13, 14, 16, 17};
byte colPins[COLS] = {18, 19, 21, 22};
Keypad keypad = Keypad(makeKeymap(keys), rowPins, colPins, ROWS, COLS);

const int STEPS_PER_REV = 2048;                   // 28BYJ-48 full-step
Stepper stepper(STEPS_PER_REV, 4, 23, 5, 15);     // IN1, IN3, IN2, IN4
long position = 0;                                // bước full-step kể từ lúc bật

void setup()
{
  Serial.begin(115200);
  stepper.setSpeed(12);                           // vòng/phút
  Serial.println("10_stepper_keypad_lib: 1..9 = n x 45 do, A = -90 do, 0 = ve 0");
}

void loop()
{
  char k = keypad.getKey();
  if (!k) return;
  long move = 0;
  if (k >= '1' && k <= '9') move = (k - '0') * 256L;
  else if (k == 'A') move = -512;
  else if (k == '0') move = -position;
  if (move) {
    Serial.printf("KEY %c -> %ld buoc\n", k, move);
    stepper.step(move);
    position += move;
    Serial.printf("POS %ld (%.1f do)\n", position, position * 360.0 / STEPS_PER_REV);
  }
}
