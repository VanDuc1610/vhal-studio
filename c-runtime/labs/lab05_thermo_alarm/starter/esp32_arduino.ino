// Code mẫu — Lab 05 (ESP32 · Arduino core 3.x)
// LED0 = LED_BUILTIN · LM75 qua Wire (SDA 21 / SCL 22) · TM1637 CLK 16 / DIO 17 · buzzer GPIO32
#include <Wire.h>

const uint8_t TM_CLK = 16, TM_DIO = 17, BUZZER = 32;
const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

/* TODO: ISR timer phần cứng đảo LED mỗi 500 ms. */

// ---- TM1637: thả chân = INPUT (module kéo lên), kéo xuống = OUTPUT + LOW ----
void tmBit() { delayMicroseconds(50); }
void tmStart() { pinMode(TM_DIO, OUTPUT); tmBit(); }
void tmStop() { pinMode(TM_DIO, OUTPUT); tmBit(); pinMode(TM_CLK, INPUT); tmBit(); pinMode(TM_DIO, INPUT); tmBit(); }
void tmByte(uint8_t b) {
  for (int i = 0; i < 8; i++) {
    pinMode(TM_CLK, OUTPUT); tmBit();
    pinMode(TM_DIO, (b & 1) ? INPUT : OUTPUT); tmBit();
    pinMode(TM_CLK, INPUT); tmBit();
    b >>= 1;
  }
  pinMode(TM_CLK, OUTPUT); pinMode(TM_DIO, INPUT); tmBit();
  pinMode(TM_CLK, INPUT); tmBit();
  if (digitalRead(TM_DIO) == LOW) pinMode(TM_DIO, OUTPUT);   // ACK
  tmBit();
  pinMode(TM_CLK, OUTPUT); tmBit();
}
void tmShow(const uint8_t seg[4]) {
  tmStart(); tmByte(0x40); tmStop();
  tmStart(); tmByte(0xC0); for (int i = 0; i < 4; i++) tmByte(seg[i]); tmStop();
  tmStart(); tmByte(0x88 | 4); tmStop();
}

/* TODO: Đọc LM75 -> nhiệt độ × 10 (số âm bù 2). */

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  pinMode(TM_CLK, INPUT); pinMode(TM_DIO, INPUT);
  digitalWrite(TM_CLK, LOW); digitalWrite(TM_DIO, LOW);
  Wire.begin();
  /* TODO: Timer 1 MHz, báo động mỗi 500 ms, tự nạp lại. */
}

int lastT = -100000;

void loop() {
  /* TODO: Mỗi 100 ms: đọc nhiệt độ, hiện " 25.5", buzzer 2 kHz khi > 30,0 °C. */
}
