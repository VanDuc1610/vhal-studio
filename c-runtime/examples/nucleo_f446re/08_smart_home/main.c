/**
  ******************************************************************************
  * 08_smart_home — NUCLEO-F446RE · STM32 HAL (giai đoạn F5, PROJECT_SPEC 20.5)
  *
  *  - PIR HC-SR501 PA10 (D2): HIGH khi có người
  *  - Quang trở (LDR) PA0 (A0, ADC1_IN0), cảm biến gas MQ-2 PA1 (A1, ADC1_IN1)
  *  - Relay đèn PB5 (D4): module kích mức THẤP (ghi 0 = đóng)
  *  - Còi PB4 = TIM3_CH1 PWM 2 kHz khi gas cao
  *  - LCD 2004 qua PCF8574 @0x27 + DS1307 @0x68 trên I2C1 (PB8 SCL / PB9 SDA)
  *  - Serial (USART2): in khi trạng thái đổi
  *
  *  Luật: có người VÀ tối (< 100 lux) -> đèn bật 5 s (gặp lại thì kéo dài).
  *        Gas > 1000 ppm -> còi + "CANH BAO GAS".
  *  Đổi ADC ra đơn vị theo danh mục linh kiện (PROJECT_SPEC 20.2):
  *        lux = (4000 - adc) * 1000 / 3700,  ppm = 200 + (adc - 400) * 9800 / 3400
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
ADC_HandleTypeDef hadc1;
TIM_HandleTypeDef htim3;
UART_HandleTypeDef huart2;

#define LCD_ADDR      (0x27 << 1)
#define RTC_ADDR      (0x68 << 1)
#define PIR_PORT      GPIOA
#define PIR_PIN       GPIO_PIN_10
#define RELAY_PORT    GPIOB
#define RELAY_PIN     GPIO_PIN_5
#define LIGHT_MS      5000u
#define DARK_LUX      100
#define GAS_PPM       1000

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_ADC1_Init(void);
static void MX_TIM3_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* ---- LCD 2004 qua PCF8574: P0 RS, P2 EN, P3 đèn nền, P4..P7 = D4..D7 ---- */
static void lcd_send(uint8_t v, uint8_t rs)
{
  uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
  uint8_t buf[4] = { hi | 0x04, hi, lo | 0x04, lo };
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, buf, 4, 100);
}
static void lcd_cmd(uint8_t c)  { lcd_send(c, 0); }
static void lcd_data(uint8_t d) { lcd_send(d, 1); }

static void lcd_nibble(uint8_t n)
{
  uint8_t b[2] = { (uint8_t)((n << 4) | 0x08 | 0x04), (uint8_t)((n << 4) | 0x08) };
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, b, 2, 100);
}

static void lcd_init(void)
{
  HAL_Delay(50);
  lcd_nibble(0x3); HAL_Delay(5);
  lcd_nibble(0x3); HAL_Delay(1);
  lcd_nibble(0x3); HAL_Delay(1);
  lcd_nibble(0x2);
  lcd_cmd(0x28);                   /* 4 bit, 2 "dòng" HD44780 (2004 = 2 dòng 40 ký tự gập đôi) */
  lcd_cmd(0x0C);
  lcd_cmd(0x06);
  lcd_cmd(0x01);
  HAL_Delay(2);
}

/* LCD 2004: hàng 0..3 bắt đầu ở 0x00, 0x40, 0x14, 0x54 */
static void lcd_print_at(uint8_t row, const char *s)
{
  static const uint8_t base[4] = { 0x00, 0x40, 0x14, 0x54 };
  lcd_cmd((uint8_t)(0x80 | base[row & 3]));
  for (int i = 0; i < 20; i++) lcd_data(*s ? (uint8_t)*s++ : ' ');
}

/* ---- DS1307: đọc 7 thanh ghi thời gian (BCD) --------------------------- */
static uint8_t unbcd(uint8_t b) { return (uint8_t)((b >> 4) * 10 + (b & 0x0F)); }

static int rtc_read(int *h, int *m, int *s, int *dd, int *mo)
{
  uint8_t r[7];
  if (HAL_I2C_Mem_Read(&hi2c1, RTC_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, r, 7, 100) != HAL_OK) return -1;
  *s = unbcd(r[0] & 0x7F);
  *m = unbcd(r[1] & 0x7F);
  *h = unbcd(r[2] & 0x3F);
  *dd = unbcd(r[4] & 0x3F);
  *mo = unbcd(r[5] & 0x1F);
  return 0;
}

/* ---- ADC ---------------------------------------------------------------- */
static uint32_t read_adc(uint32_t channel)
{
  ADC_ChannelConfTypeDef c = {0};
  uint32_t v = 0;
  c.Channel = channel;
  c.Rank = 1;
  c.SamplingTime = ADC_SAMPLETIME_84CYCLES;
  HAL_ADC_ConfigChannel(&hadc1, &c);
  HAL_ADC_Start(&hadc1);
  if (HAL_ADC_PollForConversion(&hadc1, 10) == HAL_OK) v = HAL_ADC_GetValue(&hadc1);
  HAL_ADC_Stop(&hadc1);
  return v;
}

static int to_lux(uint32_t adc)
{
  int v = (4000 - (int)adc) * 1000 / 3700;
  return v < 0 ? 0 : v > 1000 ? 1000 : v;
}

static int to_ppm(uint32_t adc)
{
  int v = 200 + ((int)adc - 400) * 9800 / 3400;
  return v < 200 ? 200 : v > 10000 ? 10000 : v;
}

static void relay(int on)
{
  HAL_GPIO_WritePin(RELAY_PORT, RELAY_PIN, on ? GPIO_PIN_RESET : GPIO_PIN_SET);   /* kích mức thấp */
}

int main(void)
{
  char l[32];
  uint32_t light_until = 0;
  int light = -1, gas_alarm = -1;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_ADC1_Init();
  MX_TIM3_Init();
  MX_USART2_UART_Init();
  HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
  relay(0);
  lcd_init();
  printf("08_smart_home: PIR PA10, LDR PA0, MQ-2 PA1, relay PB5, LCD 2004 + DS1307\r\n");

  while (1)
  {
    int h, m, s, dd, mo;
    int lux = to_lux(read_adc(ADC_CHANNEL_0));
    int ppm = to_ppm(read_adc(ADC_CHANNEL_1));
    int person = HAL_GPIO_ReadPin(PIR_PORT, PIR_PIN) == GPIO_PIN_SET;
    uint32_t now = HAL_GetTick();
    int on, alarm = ppm > GAS_PPM;

    if (person && lux < DARK_LUX) light_until = now + LIGHT_MS;
    on = (int32_t)(light_until - now) > 0;
    if (on != light) {
      relay(on);
      printf("DEN %s (lux=%d, nguoi=%d)\r\n", on ? "BAT" : "TAT", lux, person);
      light = on;
    }
    if (alarm != gas_alarm) {
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, alarm ? (htim3.Init.Period + 1) / 2 : 0);
      printf("GAS %d ppm: %s\r\n", ppm, alarm ? "CANH BAO" : "binh thuong");
      gas_alarm = alarm;
    }

    if (rtc_read(&h, &m, &s, &dd, &mo) == 0)
      snprintf(l, sizeof l, "%02d:%02d:%02d  %02d/%02d", h, m, s, dd, mo);
    else
      snprintf(l, sizeof l, "RTC loi");
    lcd_print_at(0, l);
    snprintf(l, sizeof l, "Anh sang: %d lux", lux);
    lcd_print_at(1, l);
    snprintf(l, sizeof l, "Den: %s", on ? "BAT" : "TAT");
    lcd_print_at(2, l);
    if (alarm) lcd_print_at(3, "CANH BAO GAS");
    else { snprintf(l, sizeof l, "Gas: %d ppm", ppm); lcd_print_at(3, l); }
    HAL_Delay(200);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  HAL_GPIO_WritePin(RELAY_PORT, RELAY_PIN, GPIO_PIN_SET);       /* relay mở lúc khởi động */
  g.Pin = RELAY_PIN; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(RELAY_PORT, &g);

  g.Pin = PIR_PIN; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLDOWN;
  HAL_GPIO_Init(PIR_PORT, &g);

  g.Pin = GPIO_PIN_0 | GPIO_PIN_1; g.Mode = GPIO_MODE_ANALOG; g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOA, &g);

  /* PB4 = TIM3_CH1 (AF2) cho còi */
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF2_TIM3;
  HAL_GPIO_Init(GPIOB, &g);

  /* PB8/PB9 = I2C1 (AF4, open-drain) */
  g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP; g.Alternate = GPIO_AF4_I2C1;
  HAL_GPIO_Init(GPIOB, &g);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

static void MX_ADC1_Init(void)
{
  hadc1.Instance = ADC1;
  hadc1.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;
  hadc1.Init.Resolution = ADC_RESOLUTION_12B;
  hadc1.Init.ScanConvMode = DISABLE;
  hadc1.Init.ContinuousConvMode = DISABLE;
  hadc1.Init.DiscontinuousConvMode = DISABLE;
  hadc1.Init.ExternalTrigConvEdge = ADC_EXTERNALTRIGCONVEDGE_NONE;
  hadc1.Init.ExternalTrigConv = ADC_SOFTWARE_START;
  hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  hadc1.Init.NbrOfConversion = 1;
  hadc1.Init.DMAContinuousRequests = DISABLE;
  hadc1.Init.EOCSelection = ADC_EOC_SINGLE_CONV;
  if (HAL_ADC_Init(&hadc1) != HAL_OK) Error_Handler();
}

/* TIM3: 1 MHz / 500 = 2 kHz cho còi */
static void MX_TIM3_Init(void)
{
  TIM_OC_InitTypeDef oc = {0};
  uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
  uint32_t ftim = (pclk1 == HAL_RCC_GetHCLKFreq()) ? pclk1 : 2U * pclk1;
  htim3.Instance = TIM3;
  htim3.Init.Prescaler = ftim / 1000000U - 1U;
  htim3.Init.Period = 499;
  if (HAL_TIM_PWM_Init(&htim3) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 0;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  if (HAL_TIM_PWM_ConfigChannel(&htim3, &oc, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
}

static void MX_USART2_UART_Init(void)
{
  huart2.Instance = USART2;
  huart2.Init.BaudRate = 115200;
  huart2.Init.WordLength = UART_WORDLENGTH_8B;
  huart2.Init.StopBits = UART_STOPBITS_1;
  huart2.Init.Parity = UART_PARITY_NONE;
  huart2.Init.Mode = UART_MODE_TX_RX;
  huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart2.Init.OverSampling = UART_OVERSAMPLING_16;
  if (HAL_UART_Init(&huart2) != HAL_OK) Error_Handler();
}

void Error_Handler(void)
{
  __disable_irq();
  while (1) {}
}
