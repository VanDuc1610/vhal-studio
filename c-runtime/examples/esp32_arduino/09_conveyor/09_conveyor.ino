/*
 * 09_conveyor — ESP32 · Arduino (giai đoạn F6, PROJECT_SPEC 21.5): băng tải
 *
 *  - Động cơ DC qua L298N: IN1 25, IN2 26, ENA 27 (PWM analogWrite)
 *  - Encoder KY-040: CLK 32 (attachInterrupt, cạnh xuống), DT 33, SW 34 -> tốc độ 0..10, nhấn SW đảo chiều
 *  - Bàn phím 4x4: hàng 13 14 16 17, cột 18 19 21 22 (INPUT_PULLUP); nhập số nửa bước, '#' chạy, '*' xóa
 *  - Động cơ bước 28BYJ-48 + ULN2003: 4 5 23 15, half-step 2 ms / nửa bước
 *  - 74HC595: DS 2, SHCP 12, STCP 0 -> 8 LED tiến độ (shiftOut MSBFIRST)
 */
const int IN1 = 25, IN2 = 26, ENA = 27, CLK = 32, DT = 33, SW = 34;
const int ROW[4] = {13, 14, 16, 17}, COL[4] = {18, 19, 21, 22};
const int COIL[4] = {4, 5, 23, 15};
const int DS = 2, SHCP = 12, STCP = 0;
const char KEYS[4][4] = {{'1','2','3','A'}, {'4','5','6','B'}, {'7','8','9','C'}, {'*','0','#','D'}};
const uint8_t HALF[8] = {0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9};

volatile int speedLevel = 0;
int shown = -1, dir = 1, swPrev = HIGH, phase = 0;
long target = 0, done = 0, number = 0;
char keyPrev = 0;
unsigned long tStep = 0;
int bar = -1;

void IRAM_ATTR onClk()
{
  if (digitalRead(DT) == HIGH) { if (speedLevel < 10) speedLevel++; }   // CLK xuống trước DT: thuận chiều
  else if (speedLevel > 0) speedLevel--;
}

char scanKeypad()
{
  for (int r = 0; r < 4; r++) {
    digitalWrite(ROW[r], LOW);
    for (int c = 0; c < 4; c++) {
      if (digitalRead(COL[c]) == LOW) { digitalWrite(ROW[r], HIGH); return KEYS[r][c]; }
    }
    digitalWrite(ROW[r], HIGH);
  }
  return 0;
}

void coils(uint8_t m) { for (int i = 0; i < 4; i++) digitalWrite(COIL[i], (m >> i) & 1); }

void show595(uint8_t v)
{
  shiftOut(DS, SHCP, MSBFIRST, v);
  digitalWrite(STCP, HIGH);
  digitalWrite(STCP, LOW);
}

void motor(int level, int d)
{
  digitalWrite(IN1, level && d > 0);
  digitalWrite(IN2, level && d < 0);
  analogWrite(ENA, level * 255 / 10);
}

void setup()
{
  Serial.begin(115200);
  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(ENA, OUTPUT);
  pinMode(CLK, INPUT); pinMode(DT, INPUT); pinMode(SW, INPUT);
  for (int i = 0; i < 4; i++) {
    pinMode(ROW[i], OUTPUT); digitalWrite(ROW[i], HIGH);
    pinMode(COL[i], INPUT_PULLUP);
    pinMode(COIL[i], OUTPUT);
  }
  pinMode(DS, OUTPUT); pinMode(SHCP, OUTPUT); pinMode(STCP, OUTPUT);
  attachInterrupt(digitalPinToInterrupt(CLK), onClk, FALLING);
  show595(0);
  Serial.println("09_conveyor: encoder = toc do, SW = dao chieu, keypad: so nua buoc + #");
}

void loop()
{
  int sw = digitalRead(SW);
  if (sw == LOW && swPrev == HIGH) { dir = -dir; shown = -1; }
  swPrev = sw;
  if (speedLevel != shown) {
    shown = speedLevel;
    motor(shown, dir);
    Serial.printf("SPEED %d DIR %d\n", shown, dir);
  }
  char k = scanKeypad();
  if (k && k != keyPrev) {
    if (k >= '0' && k <= '9') number = number * 10 + (k - '0');
    else if (k == '*') number = 0;
    else if (k == '#' && number > 0) { target = number; done = 0; number = 0; Serial.printf("STEP %ld\n", target); }
  }
  keyPrev = k;
  if (done < target && millis() - tStep >= 2) {
    tStep = millis();
    phase = (phase + 1) % 8;
    coils(HALF[phase]);
    if (++done == target) { delay(2); coils(0);   // chờ bước cuối quay xong rồi mới tắt cuộn
      Serial.printf("DONE %ld\n", target); }
  }
  int lit = target ? (int)(8 * done / target) : 0;
  if (lit != bar) { bar = lit; show595(lit ? (uint8_t)(0xFF >> (8 - lit)) : 0); }
  delay(1);
}
