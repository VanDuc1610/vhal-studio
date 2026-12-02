// 17_p2c_expanders — ESP32 DevKit · Arduino (giai đoạn P2c, PROJECT_SPEC 34.8)
//
// I2C (SDA 21, SCL 22), đọc/ghi thanh ghi trực tiếp bằng Wire:
//   MCP23017 @0x20: GPA0..7 = 8 nút (kích mức thấp, bật pull-up GPPU), GPB0..7 = 8 LED.
//                   Ngắt khi đổi mức trên GPA -> INTA (mức thấp khi có ngắt) nối GPIO4 (attachInterrupt FALLING).
//   PCA9685  @0x40: 50 Hz (PRE_SCALE 121, chỉ ghi được khi SLEEP), servo ở CH0 và CH1.
// Nhấn nút n: in "BTN<n>=1", LED n sáng; nhả: "BTN<n>=0".
// Mỗi giây hai servo đổi chỗ 1000 µs <-> 2000 µs, in "SERVO 1000 2000".
#include <Wire.h>

const uint8_t MCP = 0x20;
const uint8_t PCA = 0x40;
const int INTA_PIN = 4;

volatile bool g_int = false;
uint8_t g_prev = 0xFF;
bool g_mcp = false;
bool g_pca = false;
bool g_swap = false;
unsigned long g_tServo = 0;

void IRAM_ATTR onInta() { g_int = true; }

bool wr(uint8_t dev, uint8_t reg, const uint8_t *b, int n) {
  Wire.beginTransmission(dev);
  Wire.write(reg);
  Wire.write(b, n);
  return Wire.endTransmission() == 0;
}

bool wr1(uint8_t dev, uint8_t reg, uint8_t v) { return wr(dev, reg, &v, 1); }

uint8_t rd1(uint8_t dev, uint8_t reg) {
  Wire.beginTransmission(dev);
  Wire.write(reg);
  Wire.endTransmission(false);
  Wire.requestFrom(dev, (uint8_t)1);
  return Wire.available() ? Wire.read() : 0;
}

// độ rộng xung µs -> số đếm 12 bit ở PRE_SCALE 121 (chu kỳ ≈ 19 988 µs)
void servoUs(int ch, int us) {
  int cnt = (us * 25 + 61) / 122;
  uint8_t b[4] = {0, 0, (uint8_t)cnt, (uint8_t)(cnt >> 8)};
  wr(PCA, 0x06 + 4 * ch, b, 4);
}

void setup() {
  Serial.begin(115200);
  Wire.begin(21, 22);
  pinMode(INTA_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(INTA_PIN), onInta, FALLING);
  Serial.println("17_p2c_expanders: MCP23017 (8 nut + 8 LED) + PCA9685 (2 servo)");

  g_mcp = wr1(MCP, 0x0A, 0x00);          // IOCON: INTA đẩy-kéo, tích cực mức thấp
  if (g_mcp) {
    wr1(MCP, 0x00, 0xFF);                // IODIRA: vào
    wr1(MCP, 0x0C, 0xFF);                // GPPUA: pull-up, nút nhả = 1
    wr1(MCP, 0x08, 0x00);                // INTCONA: ngắt khi đổi so với giá trị trước
    wr1(MCP, 0x04, 0xFF);                // GPINTENA
    wr1(MCP, 0x01, 0x00);                // IODIRB: ra
    wr1(MCP, 0x15, 0x00);                // OLATB
    g_prev = rd1(MCP, 0x12);             // đọc GPIOA để xóa ngắt cũ
    Serial.println("MCP23017 OK");
  } else {
    Serial.printf("MCP23017: khong tra loi (NACK) o 0x%02X\n", MCP);
  }
  g_pca = wr1(PCA, 0x00, 0x10);          // MODE1 = SLEEP: mới ghi được PRE_SCALE
  if (g_pca) {
    wr1(PCA, 0xFE, 121);                 // 25 MHz / (4096 × 122) ≈ 50 Hz
    wr1(PCA, 0x00, 0x20);                // thức dậy, AI
    delay(1);
    servoUs(0, 1000);
    servoUs(1, 2000);
    Serial.println("PCA9685 OK");
    Serial.println("SERVO 1000 2000");
  } else {
    Serial.printf("PCA9685: khong tra loi (NACK) o 0x%02X\n", PCA);
  }
  g_tServo = millis();
}

void loop() {
  if (g_int && g_mcp) {
    g_int = false;
    uint8_t now = rd1(MCP, 0x12);        // đọc GPIOA: xóa cờ ngắt, INTA lên lại
    uint8_t ch = now ^ g_prev;
    for (int k = 0; k < 8; k++)
      if (ch & (1 << k)) Serial.printf("BTN%d=%d\n", k, (now >> k) & 1 ? 0 : 1);
    wr1(MCP, 0x15, (uint8_t)~now);       // nút nhấn (0) -> LED cùng số sáng
    g_prev = now;
  }
  if (g_pca && millis() - g_tServo >= 1000) {
    g_tServo += 1000;
    g_swap = !g_swap;
    servoUs(0, g_swap ? 2000 : 1000);
    servoUs(1, g_swap ? 1000 : 2000);
    Serial.printf("SERVO %d %d\n", g_swap ? 2000 : 1000, g_swap ? 1000 : 2000);
  }
  delay(1);
}
