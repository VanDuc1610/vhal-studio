/*
 * 04_int16 — Arduino Mega 2560 (giai đoạn M3, PROJECT_SPEC 38.3 / 38.4)
 *
 * Trên AVR, int chỉ có 16 bit (-32768..32767). Phép nhân dưới đây tràn số:
 * Uno thật in -5536, còn Mô phỏng nhanh (máy tính, int 32 bit) in 60000.
 * "Kiểm AVR" (avr-gcc thật) báo cảnh báo avr_int16 đúng dòng có phép nhân.
 * Sửa: dùng long (32 bit): long ok = 300L * 200;
 */

void setup() {
  Serial.begin(9600);
  int x = 300 * 200;                 // tràn int 16 bit trên AVR
  long ok = 300L * 200;              // đúng: 60000
  Serial.print(F("int x = "));
  Serial.println(x);
  Serial.print(F("long ok = "));
  Serial.println(ok);
  Serial.print(F("sizeof(int) tren chip that = 2, tren mo phong = "));
  Serial.println((int)sizeof(int));
}

void loop() {
}
