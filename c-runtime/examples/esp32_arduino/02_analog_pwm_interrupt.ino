// 02_analog_pwm_interrupt.ino — ESP32 · Arduino (core 3.x)
//
//  - Biến trở GPIO34 (analogRead, 12 bit) -> độ sáng LED_BUILTIN qua LEDC (ledcAttach/ledcWrite)
//  - Nút GPIO13 (INPUT_PULLUP) với attachInterrupt(FALLING): đếm số lần nhấn trong ISR
//  - Dùng noInterrupts()/interrupts() khi đọc biến dùng chung với ISR

const int POT_PIN = 34;
const int PWM_PIN = LED_BUILTIN;
const int BTN_PIN = 13;

volatile uint32_t pressCount = 0;
uint32_t shownCount = 0;
int shownAdc = -1000;

void IRAM_ATTR onPress() {
  pressCount++;
}

void setup() {
  Serial.begin(115200);
  ledcAttach(PWM_PIN, 5000, 8);                 // 5 kHz, 8 bit (0..255)
  pinMode(BTN_PIN, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(BTN_PIN), onPress, FALLING);
  Serial.printf("ADC luc khoi dong: %d\n", analogRead(POT_PIN));
  Serial.println("Keo bien tro GPIO34, nhan nut GPIO13");
}

void loop() {
  int raw = analogRead(POT_PIN);                // 0..4095
  ledcWrite(PWM_PIN, raw >> 4);                 // -> 0..255

  if (abs(raw - shownAdc) > 100) {
    shownAdc = raw;
    Serial.printf("ADC=%4d  (%ld%%)\n", raw, map(raw, 0, 4095, 0, 100));
  }

  noInterrupts();
  uint32_t count = pressCount;
  interrupts();
  if (count != shownCount) {
    shownCount = count;
    Serial.print("Ngat GPIO13: ");
    Serial.println(count);
  }
  delay(20);
}
