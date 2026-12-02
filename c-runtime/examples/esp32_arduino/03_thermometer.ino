// 03_thermometer.ino — ESP32 · Arduino (core 3.x): nhiệt kế
//
//  - Timer phần cứng (timerBegin/timerAlarm) 2 Hz: nháy LED_BUILTIN trong ISR
//  - Wire (SDA 21 / SCL 22): LM75 @0x48 đọc nhiệt độ; OLED SSD1306 @0x3C vẽ thanh
//  - TM1637 (CLK 16 / DIO 17): hiện "25.5"
//  - Buzzer GPIO32: tone(2000) khi > 30 °C
//  Kéo thanh "Nhiệt độ" trên board ảo để thử.
#include <Wire.h>

const uint8_t TM_CLK = 16, TM_DIO = 17, BUZZER = 32;
const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

hw_timer_t *blinkTimer = nullptr;
volatile bool ledOn = false;

void IRAM_ATTR onBlink() {
  ledOn = !ledOn;
  digitalWrite(LED_BUILTIN, ledOn ? HIGH : LOW);
}

// ---- TM1637: "thả" chân = INPUT (module có điện trở kéo lên), kéo = OUTPUT + LOW ----
void tmBit() { delayMicroseconds(50); }
void tmStart() { pinMode(TM_DIO, OUTPUT); tmBit(); }
void tmStop() {
  pinMode(TM_DIO, OUTPUT); tmBit();
  pinMode(TM_CLK, INPUT); tmBit();
  pinMode(TM_DIO, INPUT); tmBit();
}
bool tmByte(uint8_t b) {
  for (int i = 0; i < 8; i++) {
    pinMode(TM_CLK, OUTPUT); tmBit();
    pinMode(TM_DIO, (b & 1) ? INPUT : OUTPUT); tmBit();
    pinMode(TM_CLK, INPUT); tmBit();
    b >>= 1;
  }
  pinMode(TM_CLK, OUTPUT); pinMode(TM_DIO, INPUT); tmBit();
  pinMode(TM_CLK, INPUT); tmBit();
  bool ack = digitalRead(TM_DIO) == LOW;
  if (ack) pinMode(TM_DIO, OUTPUT);
  tmBit();
  pinMode(TM_CLK, OUTPUT); tmBit();
  return ack;
}
void tmShow(const uint8_t seg[4]) {
  tmStart(); tmByte(0x40); tmStop();
  tmStart(); tmByte(0xC0); for (int i = 0; i < 4; i++) tmByte(seg[i]); tmStop();
  tmStart(); tmByte(0x88 | 4); tmStop();
}

// ---- SSD1306 qua Wire ----
void oledCmd(uint8_t c) {
  Wire.beginTransmission(0x3C);
  Wire.write(0x00);
  Wire.write(c);
  Wire.endTransmission();
}
void oledInit() {
  const uint8_t init[] = { 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
                           0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1,
                           0xDB, 0x40, 0xA4, 0xA6, 0xAF };
  for (uint8_t c : init) oledCmd(c);                 // như Adafruit: mỗi lệnh 1 giao dịch
}
void oledBar(int len) {
  oledCmd(0x21); oledCmd(0); oledCmd(127);
  oledCmd(0x22); oledCmd(0); oledCmd(7);
  for (int page = 0; page < 8; page++) {
    for (int x = 0; x < 128; x += 16) {              // Wire: tối đa ~128 byte / giao dịch
      Wire.beginTransmission(0x3C);
      Wire.write(0x40);
      for (int k = 0; k < 16; k++) {
        int col = x + k;
        uint8_t b = (col == 0 || col == 127) ? 0xFF : (page == 0 ? 0x01 : page == 7 ? 0x80 : 0x00);
        if ((page == 4 || page == 5) && col < len) b = 0xFF;
        Wire.write(b);
      }
      Wire.endTransmission();
    }
  }
}

// Nhiệt độ × 10, hoặc -9999 nếu LM75 không trả lời
int readTempX10() {
  Wire.beginTransmission(0x48);
  Wire.write(0x00);
  if (Wire.endTransmission(false) != 0) return -9999;   // repeated START
  if (Wire.requestFrom(0x48, 2) != 2) return -9999;
  int16_t raw = (int16_t)((Wire.read() << 8) | Wire.read());
  return (raw / 32) * 10 / 8;
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(TM_CLK, INPUT); pinMode(TM_DIO, INPUT);
  digitalWrite(TM_CLK, LOW); digitalWrite(TM_DIO, LOW);
  Wire.begin();
  oledInit();
  blinkTimer = timerBegin(1000000);                  // đếm 1 MHz
  timerAttachInterrupt(blinkTimer, &onBlink);
  timerAlarm(blinkTimer, 250000, true, 0);           // mỗi 250 ms, lặp mãi
  Serial.println("Nhiet ke ESP32: keo thanh nhiet do (canh bao > 30.0 C)");
}

int lastT = -10000;

void loop() {
  int t = readTempX10();
  if (t != lastT) {
    lastT = t;
    int v = abs(t);
    uint8_t seg[4] = { (uint8_t)(t < 0 ? 0x40 : 0), (uint8_t)(v >= 100 ? DIGITS[(v / 100) % 10] : 0),
                       (uint8_t)(DIGITS[(v / 10) % 10] | 0x80), DIGITS[v % 10] };
    tmShow(seg);
    oledBar(t < 0 ? 0 : (t > 500 ? 126 : t * 126 / 500));
    if (t > 300) tone(BUZZER, 2000);
    else noTone(BUZZER);
    Serial.printf("T = %d.%d C%s\n", t / 10, v % 10, t > 300 ? "  -> BAO DONG" : "");
  }
  delay(100);
}
