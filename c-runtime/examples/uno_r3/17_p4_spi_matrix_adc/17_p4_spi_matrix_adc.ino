// 17_p4_spi_matrix_adc — Arduino Uno R3 · Arduino SPI.h (giai đoạn P4.0, PROJECT_SPEC 42.6)
//
//  - SPI phần cứng ATmega328P: SCK D13, MISO D12, MOSI D11; mode 0, MSB trước, 16 MHz / 16 = 1 MHz.
//  - MCP3008 (CS D9, VDD = Vref = 5 V): đọc kênh 0 và 1 mỗi 100 ms, khung 3 byte 0x01, 0x80 | ch << 4, 0x00.
//  - MAX7219 (CS D10, 1 module 8×8): thanh mức k = code0 × 9 / 1024 cột sáng từ trái; độ sáng = code1 >> 6.
//  - In khi kênh 0 đổi: "CH0=512 (2.50V)".
#include <SPI.h>

#define CS_MAX7219 10
#define CS_MCP3008 9
#define VREF_MV    5000

SPISettings spiCfg(1000000, MSBFIRST, SPI_MODE0);
int last0 = -1, lastK = -1, lastI = -1;

void max7219Write(uint8_t reg, uint8_t val) {
  SPI.beginTransaction(spiCfg);
  digitalWrite(CS_MAX7219, LOW);
  SPI.transfer(reg);
  SPI.transfer(val);
  digitalWrite(CS_MAX7219, HIGH);         // cạnh lên: MAX7219 chốt 16 bit
  SPI.endTransaction();
}

uint16_t mcp3008Read(uint8_t ch) {
  SPI.beginTransaction(spiCfg);
  digitalWrite(CS_MCP3008, LOW);
  SPI.transfer(0x01);                     // start bit
  uint8_t hi = SPI.transfer(0x80 | (ch << 4));   // SGL = 1, kênh
  uint8_t lo = SPI.transfer(0x00);
  digitalWrite(CS_MCP3008, HIGH);
  SPI.endTransaction();
  return ((hi & 0x03) << 8) | lo;
}

void setup() {
  Serial.begin(115200);
  pinMode(CS_MAX7219, OUTPUT);
  pinMode(CS_MCP3008, OUTPUT);
  digitalWrite(CS_MAX7219, HIGH);
  digitalWrite(CS_MCP3008, HIGH);
  SPI.begin();
  max7219Write(0x0F, 0x00);               // display test tắt
  max7219Write(0x0B, 0x07);               // scan limit: 8 hàng
  max7219Write(0x09, 0x00);               // không giải mã
  max7219Write(0x0A, 0x00);               // độ sáng thấp nhất
  for (uint8_t r = 1; r <= 8; r++) max7219Write(r, 0x00);
  max7219Write(0x0C, 0x01);               // thoát shutdown
  Serial.println("17_p4_spi_matrix_adc: MAX7219 CS D10, MCP3008 CS D9 tren SPI");
}

void loop() {
  uint16_t c0 = mcp3008Read(0);
  uint16_t c1 = mcp3008Read(1);
  int k = (int)((c0 * 9UL) / 1024UL);     // 9UL: int của AVR chỉ 16 bit
  int inten = c1 >> 6;
  if (k != lastK) {
    uint8_t row = (uint8_t)((0xFF00u >> k) & 0xFF);   // bit D7 = cột trái
    for (uint8_t r = 1; r <= 8; r++) max7219Write(r, row);
    lastK = k;
  }
  if (inten != lastI) {
    max7219Write(0x0A, inten);
    lastI = inten;
  }
  if (c0 != last0) {
    uint32_t mv = (uint32_t)c0 * VREF_MV / 1024;
    char buf[32];
    snprintf(buf, sizeof buf, "CH0=%u (%lu.%02luV)", c0, (unsigned long)(mv / 1000), (unsigned long)(mv % 1000 / 10));
    Serial.println(buf);
    last0 = c0;
  }
  delay(100);
}
