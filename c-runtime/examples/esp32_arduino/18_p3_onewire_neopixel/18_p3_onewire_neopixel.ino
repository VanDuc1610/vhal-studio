/*
 * 18_p3_onewire_neopixel — ESP32 DevKit · Arduino (giai đoạn P3, PROJECT_SPEC 35.4)
 *
 *  - 2 cảm biến DS18B20 trên một dây 1-Wire ở GPIO15 (module có điện trở kéo lên 4,7 kΩ).
 *    1-Wire viết tay: chân OUTPUT_OPEN_DRAIN, ghi LOW = kéo dây xuống, ghi HIGH = nhả (điện trở kéo lên),
 *    digitalRead đọc mức thật trên dây.
 *    Search ROM, xếp theo số sê-ri, Convert T 12 bit, đọc scratchpad từng ROM, kiểm CRC8.
 *  - Dải 8 LED WS2812 ở GPIO12 qua Adafruit_NeoPixel: số LED sáng theo nhiệt độ cảm biến 0
 *    (20 °C -> 0 LED, mỗi 2,5 °C thêm 1 LED; 5 LED đầu xanh lá, 3 LED cuối đỏ).
 *  - In mỗi lần đo: "T0=25.00 T1=25.00 LED=2".
 *
 *  Thư viện OneWire / DallasTemperature chưa được tải (cần đồng ý tải); Adafruit_NeoPixel ở đây là bản
 *  tương thích API của VHAL.
 */
#include <Adafruit_NeoPixel.h>

const int ONEWIRE_PIN = 15;
const int NEOPIXEL_PIN = 12;
const int NLED = 8;
const int MAXS = 4;

Adafruit_NeoPixel strip(NLED, NEOPIXEL_PIN, NEO_GRB + NEO_KHZ800);
uint8_t roms[MAXS][8];
int nsens = 0;

void owLow() { digitalWrite(ONEWIRE_PIN, LOW); }
void owRelease() { digitalWrite(ONEWIRE_PIN, HIGH); }

bool owReset() {
  owLow();
  delayMicroseconds(480);
  owRelease();
  delayMicroseconds(70);
  bool presence = digitalRead(ONEWIRE_PIN) == LOW;
  delayMicroseconds(410);
  return presence;
}

void owWriteBit(int b) {
  owLow();
  if (b) { delayMicroseconds(6); owRelease(); delayMicroseconds(64); }
  else { delayMicroseconds(60); owRelease(); delayMicroseconds(10); }
}

int owReadBit() {
  owLow();
  delayMicroseconds(3);
  owRelease();
  delayMicroseconds(10);
  int b = digitalRead(ONEWIRE_PIN);
  delayMicroseconds(53);
  return b;
}

void owWrite(uint8_t v) {
  for (int i = 0; i < 8; i++) owWriteBit((v >> i) & 1);
}

uint8_t owRead() {
  uint8_t v = 0;
  for (int i = 0; i < 8; i++) v |= owReadBit() << i;
  return v;
}

uint8_t crc8(const uint8_t *d, int n) {
  uint8_t c = 0;
  while (n--) {
    uint8_t b = *d++;
    for (int k = 0; k < 8; k++) {
      uint8_t mix = (c ^ b) & 1;
      c >>= 1;
      if (mix) c ^= 0x8C;
      b >>= 1;
    }
  }
  return c;
}

/* Search ROM (Maxim AN187) */
int searchAll() {
  uint8_t rom[8] = {0};
  int lastDisc = 0, n = 0;
  bool done = false;
  while (!done && n < MAXS) {
    int lastZero = 0;
    if (!owReset()) break;
    owWrite(0xF0);
    for (int bit = 1; bit <= 64; bit++) {
      int b = owReadBit(), cb = owReadBit(), dir;
      uint8_t &byte = rom[(bit - 1) / 8];
      uint8_t mask = 1 << ((bit - 1) % 8);
      if (b && cb) return n;
      if (b != cb) dir = b;
      else {
        dir = bit < lastDisc ? (byte & mask) != 0 : bit == lastDisc;
        if (!dir) lastZero = bit;
      }
      if (dir) byte |= mask; else byte &= ~mask;
      owWriteBit(dir);
    }
    if (crc8(rom, 7) == rom[7]) memcpy(roms[n++], rom, 8);
    lastDisc = lastZero;
    if (lastDisc == 0) done = true;
  }
  return n;
}

void sortBySerial() {
  for (int i = 1; i < nsens; i++)
    for (int j = i; j > 0; j--) {
      int k = 6;
      while (k > 1 && roms[j][k] == roms[j - 1][k]) k--;
      if (roms[j][k] >= roms[j - 1][k]) break;
      uint8_t t[8];
      memcpy(t, roms[j], 8); memcpy(roms[j], roms[j - 1], 8); memcpy(roms[j - 1], t, 8);
    }
}

bool dsRead(const uint8_t *rom, int16_t &raw) {
  uint8_t sp[9];
  if (!owReset()) return false;
  owWrite(0x55);                           // Match ROM
  for (int i = 0; i < 8; i++) owWrite(rom[i]);
  owWrite(0xBE);                           // Read Scratchpad
  for (int i = 0; i < 9; i++) sp[i] = owRead();
  if (crc8(sp, 8) != sp[8]) return false;
  raw = (int16_t)(sp[0] | (sp[1] << 8));
  return true;
}

int showBar(int16_t raw0) {
  int lit = (raw0 - 20 * 16) / 40;          // 2,5 °C = 40 / 16
  lit = constrain(lit, 0, NLED);
  strip.clear();
  for (int i = 0; i < lit; i++) strip.setPixelColor(i, i < 5 ? strip.Color(0, 255, 0) : strip.Color(255, 0, 0));
  strip.show();
  return lit;
}

void setup() {
  Serial.begin(115200);
  strip.begin();
  strip.show();
  digitalWrite(ONEWIRE_PIN, HIGH);
  pinMode(ONEWIRE_PIN, OUTPUT_OPEN_DRAIN);
  nsens = searchAll();
  sortBySerial();
  Serial.printf("18_p3_onewire_neopixel: %d DS18B20 tren GPIO%d\n", nsens, ONEWIRE_PIN);
  for (int i = 0; i < nsens; i++) {
    Serial.printf("ROM%d=", i);
    for (int k = 0; k < 8; k++) Serial.printf("%02x", roms[i][k]);
    Serial.println();
  }
}

void loop() {
  int16_t raw0 = 20 * 16;
  if (!owReset()) {
    Serial.println("khong co DS18B20 (thieu dien tro keo len?)");
    delay(250);
    return;
  }
  owWrite(0xCC);                           // Skip ROM: mọi cảm biến cùng chuyển đổi
  owWrite(0x44);                           // Convert T, 12 bit: tối đa 750 ms
  unsigned long t0 = millis();
  while (!owReadBit() && millis() - t0 < 1000) {}
  for (int i = 0; i < nsens; i++) {
    int16_t raw;
    if (dsRead(roms[i], raw)) {
      long c100 = (long)raw * 100 / 16;
      long a = c100 < 0 ? -c100 : c100;
      Serial.printf("T%d=%s%ld.%02ld ", i, c100 < 0 ? "-" : "", a / 100, a % 100);
      if (i == 0) raw0 = raw;
    } else {
      Serial.printf("T%d=loi ", i);
    }
  }
  Serial.printf("LED=%d\n", showBar(raw0));
  delay(250);
}
