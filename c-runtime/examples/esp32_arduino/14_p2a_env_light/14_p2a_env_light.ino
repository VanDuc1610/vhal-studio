// 14_p2a_env_light — ESP32 DevKit · Arduino (giai đoạn P2a, PROJECT_SPEC 32.5)
//
//  - I2C (SDA GPIO21, SCL GPIO22):
//      BME280 @0x76: chip id + hiệu chỉnh, mỗi giây đo một lần ở forced mode (oversampling x1)
//      BH1750 @0x23: đo liên tục độ phân giải cao (120 ms)
//  - In: T=25.00C H=50.0% P=1013.25hPa L=100lx
//  - LED GPIO2 sáng khi tối (lux < 50); còi GPIO23 tone 2 kHz khi nhiệt độ > 35 °C
//  Đọc thẳng thanh ghi qua Wire, công thức bù lấy nguyên từ datasheet BME280 (mục 4.2.3).
#include <Wire.h>

const uint8_t BME280_ADDR = 0x76;
const uint8_t BH1750_ADDR = 0x23;
const int LED_PIN = 2;
const int BUZZER_PIN = 23;

uint16_t dig_T1, dig_P1;
int16_t dig_T2, dig_T3, dig_P2, dig_P3, dig_P4, dig_P5, dig_P6, dig_P7, dig_P8, dig_P9, dig_H2, dig_H4, dig_H5;
uint8_t dig_H1, dig_H3;
int8_t dig_H6;
int32_t t_fine;
bool okBme = false, okBh = false;

bool bmeWrite(uint8_t reg, uint8_t v) {
  Wire.beginTransmission(BME280_ADDR);
  Wire.write(reg);
  Wire.write(v);
  return Wire.endTransmission() == 0;
}

bool bmeRead(uint8_t reg, uint8_t *buf, uint8_t n) {
  Wire.beginTransmission(BME280_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;   // 2 = NACK địa chỉ
  if (Wire.requestFrom(BME280_ADDR, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

bool bmeInit() {
  uint8_t id = 0, c[26], h[7];
  if (!bmeRead(0xD0, &id, 1)) { Serial.printf("BME280: khong tra loi (NACK) o 0x%02X\n", BME280_ADDR); return false; }
  if (id != 0x60) { Serial.printf("BME280: chip id 0x%02X (can 0x60)\n", id); return false; }
  bmeRead(0x88, c, 26);
  bmeRead(0xE1, h, 7);
  dig_T1 = c[1] << 8 | c[0]; dig_T2 = c[3] << 8 | c[2]; dig_T3 = c[5] << 8 | c[4];
  dig_P1 = c[7] << 8 | c[6]; dig_P2 = c[9] << 8 | c[8]; dig_P3 = c[11] << 8 | c[10];
  dig_P4 = c[13] << 8 | c[12]; dig_P5 = c[15] << 8 | c[14]; dig_P6 = c[17] << 8 | c[16];
  dig_P7 = c[19] << 8 | c[18]; dig_P8 = c[21] << 8 | c[20]; dig_P9 = c[23] << 8 | c[22];
  dig_H1 = c[25];
  dig_H2 = h[1] << 8 | h[0]; dig_H3 = h[2];
  dig_H4 = (h[3] << 4) | (h[4] & 0x0F); dig_H5 = (h[5] << 4) | (h[4] >> 4); dig_H6 = (int8_t)h[6];
  Serial.println("BME280 OK (chip id 0x60)");
  return true;
}

int32_t compT(int32_t adc_T) {
  int32_t var1 = ((((adc_T >> 3) - ((int32_t)dig_T1 << 1))) * (int32_t)dig_T2) >> 11;
  int32_t var2 = (((((adc_T >> 4) - (int32_t)dig_T1) * ((adc_T >> 4) - (int32_t)dig_T1)) >> 12) * (int32_t)dig_T3) >> 14;
  t_fine = var1 + var2;
  return (t_fine * 5 + 128) >> 8;
}

uint32_t compP(int32_t adc_P) {
  int64_t var1 = (int64_t)t_fine - 128000, var2, p;
  var2 = var1 * var1 * (int64_t)dig_P6;
  var2 = var2 + ((var1 * (int64_t)dig_P5) << 17);
  var2 = var2 + (((int64_t)dig_P4) << 35);
  var1 = ((var1 * var1 * (int64_t)dig_P3) >> 8) + ((var1 * (int64_t)dig_P2) << 12);
  var1 = (((((int64_t)1) << 47) + var1) * (int64_t)dig_P1) >> 33;
  if (var1 == 0) return 0;
  p = 1048576 - adc_P;
  p = (((p << 31) - var2) * 3125) / var1;
  var1 = (((int64_t)dig_P9) * (p >> 13) * (p >> 13)) >> 25;
  var2 = (((int64_t)dig_P8) * p) >> 19;
  p = ((p + var1 + var2) >> 8) + (((int64_t)dig_P7) << 4);
  return (uint32_t)p;
}

uint32_t compH(int32_t adc_H) {
  int32_t v = t_fine - (int32_t)76800;
  v = (((((adc_H << 14) - (((int32_t)dig_H4) << 20) - (((int32_t)dig_H5) * v)) + (int32_t)16384) >> 15)
       * (((((((v * (int32_t)dig_H6) >> 10) * (((v * (int32_t)dig_H3) >> 11) + (int32_t)32768)) >> 10)
            + (int32_t)2097152) * (int32_t)dig_H2 + 8192) >> 14));
  v = v - (((((v >> 15) * (v >> 15)) >> 7) * (int32_t)dig_H1) >> 4);
  v = v < 0 ? 0 : v;
  v = v > 419430400 ? 419430400 : v;
  return (uint32_t)(v >> 12);
}

bool bmeMeasure(int32_t &t100, uint32_t &pPa, uint32_t &h1024) {
  uint8_t st = 0, d[8];
  unsigned long t0 = millis();
  bmeWrite(0xF2, 0x01);       // ctrl_hum: osrs_h x1
  bmeWrite(0xF4, 0x25);       // ctrl_meas: osrs_t x1, osrs_p x1, forced
  delay(1);
  do {
    if (!bmeRead(0xF3, &st, 1)) return false;
  } while ((st & 0x08) && millis() - t0 < 100);
  if (!bmeRead(0xF7, d, 8)) return false;
  t100 = compT((int32_t)(((uint32_t)d[3] << 12) | ((uint32_t)d[4] << 4) | (d[5] >> 4)));
  pPa = compP((int32_t)(((uint32_t)d[0] << 12) | ((uint32_t)d[1] << 4) | (d[2] >> 4))) / 256;
  h1024 = compH((int32_t)(((uint32_t)d[6] << 8) | d[7]));
  return true;
}

bool bhCmd(uint8_t op) {
  Wire.beginTransmission(BH1750_ADDR);
  Wire.write(op);
  return Wire.endTransmission() == 0;
}

bool bhStart() {
  if (!bhCmd(0x01)) { Serial.printf("BH1750: khong tra loi (NACK) o 0x%02X\n", BH1750_ADDR); return false; }
  bhCmd(0x10);                // đo liên tục, độ phân giải cao
  delay(180);                 // lần đo đầu: 120 ms (điển hình), tối đa 180 ms
  return true;
}

uint32_t bhLux() {
  if (Wire.requestFrom(BH1750_ADDR, (uint8_t)2) != 2) return 0;
  uint16_t raw = Wire.read() << 8;
  raw |= Wire.read();
  return (uint32_t)raw * 10 / 12;   // lux = đếm / 1,2
}

int lastDark = -1, lastHot = -1;

void setup() {
  Serial.begin(115200);
  pinMode(LED_PIN, OUTPUT);
  Wire.begin(21, 22);
  Serial.println("14_p2a_env_light: BME280 + BH1750 tren I2C");
  okBme = bmeInit();
  okBh = bhStart();
}

void loop() {
  int32_t t100 = 0;
  uint32_t p = 0, h = 0, lux = 0;
  if (okBme && !bmeMeasure(t100, p, h)) Serial.println("BME280: loi doc");
  if (okBh) lux = bhLux();
  Serial.printf("T=%ld.%02ldC H=%lu.%lu%% P=%lu.%02luhPa L=%lulx\n", (long)(t100 / 100), (long)(abs(t100) % 100),
                (unsigned long)(h / 1024), (unsigned long)((h % 1024) * 10 / 1024),
                (unsigned long)(p / 100), (unsigned long)(p % 100), (unsigned long)lux);
  int dark = lux < 50;
  if (dark != lastDark) {
    lastDark = dark;
    digitalWrite(LED_PIN, dark ? HIGH : LOW);
    Serial.println(dark ? "TROI TOI -> BAT DEN" : "TROI SANG -> TAT DEN");
  }
  int hot = t100 > 3500;
  if (hot != lastHot) {
    lastHot = hot;
    if (hot) tone(BUZZER_PIN, 2000); else noTone(BUZZER_PIN);
    Serial.println(hot ? "NONG > 35C -> COI" : "NHIET DO BINH THUONG");
  }
  delay(1000);
}
