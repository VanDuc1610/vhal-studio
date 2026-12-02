// 11_h1_battery.ino — ESP32 · Arduino (giai đoạn H1, PROJECT_SPEC 26.7): trạm nhiệt độ chạy pin
//
//  - DHT22 (GPIO15)               : đọc nhiệt độ, độ ẩm mỗi 2 giây
//  - OLED SSD1306 @0x3C (21/22)   : hiện số đo
//  - Relay 1 kênh (GPIO26)        : kích mức thấp, bật quạt khi > 30 °C
//  - Nguồn: 4×AA cắm vào chân 5V của DevKit (vhal.json -> power)
//  Mở "Báo cáo khả thi": pin dùng được bao lâu, relay 5 V kích bằng chân 3,3 V,
//  và 4×AA mới (6,4 V) cấp thẳng vào đường 5V làm relay quá áp.
#include <Wire.h>
#include <DHT.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

const int RELAY = 26;            // relay kích mức thấp: LOW = đóng
DHT dht(15, DHT22);
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
bool fan = false;

void setup() {
  Serial.begin(115200);
  pinMode(RELAY, OUTPUT);
  digitalWrite(RELAY, HIGH);     // tắt quạt
  Wire.begin();
  dht.begin();
  oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  oled.setTextColor(SSD1306_WHITE);
  Serial.println("11_h1_battery: DHT22 + OLED + relay, nguon 4xAA vao chan 5V");
}

void loop() {
  float t = dht.readTemperature(), h = dht.readHumidity();
  if (!isnan(t)) {
    bool want = fan ? t > 29.0 : t > 30.0;     // trễ 1 °C để relay không đóng/ngắt liên tục
    if (want != fan) {
      fan = want;
      digitalWrite(RELAY, fan ? LOW : HIGH);
      Serial.println(fan ? "Quat: BAT" : "Quat: TAT");
    }
    oled.clearDisplay();
    oled.setTextSize(2);
    oled.setCursor(0, 0);
    oled.printf("%.1f C", t);
    oled.setCursor(0, 24);
    oled.printf("%.0f %%", h);
    oled.setTextSize(1);
    oled.setCursor(0, 52);
    oled.print(fan ? "Quat: BAT" : "Quat: TAT");
    oled.display();
    Serial.printf("T=%.1f H=%.0f quat=%d\n", t, h, fan);
  }
  delay(2000);
}
