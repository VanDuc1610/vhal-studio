/*
 * 02_button_pwm_adc — Arduino Mega 2560 (giai đoạn M3, PROJECT_SPEC 38.3)
 *
 *  - Nút D2 (INPUT_PULLUP, nhấn = LOW): mỗi lần nhấn đảo LED D12.
 *  - Biến trở A0 (0..1023) -> độ sáng LED D10 (analogWrite 0..255, chân PWM).
 *  - In "ADC=..." mỗi 300 ms.
 */
const int BTN = 2;
const int LED_TOGGLE = 12;
const int LED_PWM = 10;

bool led = false;
bool lastDown = false;
unsigned long lastPrint = 0;

void setup() {
  Serial.begin(9600);
  pinMode(BTN, INPUT_PULLUP);
  pinMode(LED_TOGGLE, OUTPUT);
  pinMode(LED_PWM, OUTPUT);
  Serial.println(F("02_button_pwm_adc: nut D2 dao LED D12, bien tro A0 -> LED D10"));
}

void loop() {
  bool down = digitalRead(BTN) == LOW;
  if (down && !lastDown) {
    led = !led;
    digitalWrite(LED_TOGGLE, led ? HIGH : LOW);
    Serial.println(led ? F("LED D12 ON") : F("LED D12 OFF"));
    delay(20);                       // chống dội đơn giản
  }
  lastDown = down;

  int raw = analogRead(A0);          // 10 bit: 0..1023
  analogWrite(LED_PWM, raw / 4);     // 0..255
  if (millis() - lastPrint >= 300) {
    lastPrint = millis();
    Serial.print(F("ADC="));
    Serial.println(raw);
  }
  delay(5);
}
