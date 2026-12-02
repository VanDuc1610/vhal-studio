/*
 * 02_button_pwm_adc — Raspberry Pi Pico 2 (RP2350) · Arduino (M4, PROJECT_SPEC 39.3)
 *
 *  - Nút GP16 (INPUT_PULLUP, nhấn = LOW): mỗi lần nhấn đảo LED GP14.
 *  - Biến trở A0 = GP26 (analogRead 10 bit mặc định) -> độ sáng LED GP15 (analogWrite 0..255).
 *  - In "ADC=..." mỗi 300 ms.
 */
const int BTN = 16;
const int LED_TOGGLE = 14;
const int LED_PWM = 15;

bool led = false;
bool lastDown = false;
unsigned long lastPrint = 0;

void setup() {
  Serial.begin(115200);
  pinMode(BTN, INPUT_PULLUP);
  pinMode(LED_TOGGLE, OUTPUT);
  pinMode(LED_PWM, OUTPUT);
  Serial.println("02_button_pwm_adc: nut GP16 dao LED GP14, bien tro GP26 -> LED GP15");
}

void loop() {
  bool down = digitalRead(BTN) == LOW;
  if (down && !lastDown) {
    led = !led;
    digitalWrite(LED_TOGGLE, led ? HIGH : LOW);
    Serial.println(led ? "LED GP14 ON" : "LED GP14 OFF");
    delay(20);                       // chống dội đơn giản
  }
  lastDown = down;

  int raw = analogRead(A0);          // 0..1023
  analogWrite(LED_PWM, raw / 4);     // 0..255
  if (millis() - lastPrint >= 300) {
    lastPrint = millis();
    Serial.print("ADC=");
    Serial.println(raw);
  }
  delay(10);
}
