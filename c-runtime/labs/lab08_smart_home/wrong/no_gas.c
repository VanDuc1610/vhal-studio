/**
  * Lab 08 — Nhà thông minh (NUCLEO-F446RE / F411RE · STM32 HAL). Bài sai: không cảnh báo gas.
  *
  *  PIR PA10 (HIGH = có người) · LDR PA0 (ADC1_IN0) · MQ-2 PA1 (ADC1_IN1)
  *  Relay đèn PB5 (kích mức THẤP) · Còi PB4 = TIM3_CH1 2 kHz
  *  LCD 2004 @0x27 + DS1307 @0x68 trên I2C1 (PB8 SCL / PB9 SDA) · Log USART2
  *  lux = (4000 - adc) * 1000 / 3700 (kẹp 0..1000) · ppm = 200 + (adc - 400) * 9800 / 3400 (kẹp 200..10000)
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
ADC_HandleTypeDef hadc1;
TIM_HandleTypeDef htim3;
UART_HandleTypeDef huart2;

#define LCD_ADDR  (0x27 << 1)
#define RTC_ADDR  (0x68 << 1)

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

/* ---- LCD 2004 qua PCF8574 (cho sẵn) ---- */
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
  lcd_cmd(0x28);
  lcd_cmd(0x0C);
  lcd_cmd(0x06);
  lcd_cmd(0x01);
  HAL_Delay(2);
}

/* In chuỗi lên hàng `row` (0..3) của LCD 2004, đệm khoảng trắng đủ 20 ký tự. */
static void lcd_print_at(uint8_t row, const char *s)
{
  /* BEGIN SOLUTION: địa chỉ DDRAM đầu mỗi hàng của LCD 2004 (0x00, 0x40, 0x14, 0x54) */
  static const uint8_t base[4] = { 0x00, 0x40, 0x14, 0x54 };
  lcd_cmd((uint8_t)(0x80 | base[row & 3]));
  /* END SOLUTION */
  for (int i = 0; i < 20; i++) lcd_data(*s ? (uint8_t)*s++ : ' ');
}

/* ---- ADC ---- */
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

static uint8_t unbcd(uint8_t b) { return (uint8_t)((b >> 4) * 10 + (b & 0x0F)); }

int main(void)
{
  char l[32];
  uint32_t until = 0;
  int light = -1, gas = -1;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_ADC1_Init();
  MX_TIM3_Init();
  MX_USART2_UART_Init();
  HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
  lcd_init();

  while (1)
  {
    uint8_t r[7];
    int lux, ppm, person, on, alarm;
    uint32_t now = HAL_GetTick();
    /* BEGIN SOLUTION: đọc LDR, MQ-2, PIR và đổi ADC ra lux / ppm */
    lux = ((int)4000 - (int)read_adc(ADC_CHANNEL_0)) * 1000 / 3700;
    if (lux < 0) lux = 0;
    if (lux > 1000) lux = 1000;
    ppm = 200 + ((int)read_adc(ADC_CHANNEL_1) - 400) * 9800 / 3400;
    if (ppm < 200) ppm = 200;
    if (ppm > 10000) ppm = 10000;
    person = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10) == GPIO_PIN_SET;
    /* END SOLUTION */

    /* BEGIN SOLUTION: có người VÀ tối (< 100 lux) -> đèn sáng 5 s kể từ lần phát hiện cuối; relay kích mức thấp */
    if (person && lux < 100) until = now + 5000;
    on = (int32_t)(until - now) > 0;
    if (on != light) {
      HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5, on ? GPIO_PIN_RESET : GPIO_PIN_SET);
      printf("DEN %s\r\n", on ? "BAT" : "TAT");
      light = on;
    }
    /* END SOLUTION */

    /* BEGIN SOLUTION: gas > 1000 ppm -> còi 2 kHz */
    alarm = 0;                             /* SAI: không cảnh báo gas */
    if (alarm != gas) {
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, alarm ? (htim3.Init.Period + 1) / 2 : 0);
      if (alarm) printf("GAS %d ppm\r\n", ppm);
      gas = alarm;
    }
    /* END SOLUTION */

    /* BEGIN SOLUTION: LCD hàng 0 giờ DS1307 "HH:MM:SS  DD/MM", hàng 1 độ sáng, hàng 2 đèn, hàng 3 gas */
    if (HAL_I2C_Mem_Read(&hi2c1, RTC_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, r, 7, 100) == HAL_OK)
      snprintf(l, sizeof l, "%02d:%02d:%02d  %02d/%02d", unbcd(r[2] & 0x3F), unbcd(r[1] & 0x7F),
               unbcd(r[0] & 0x7F), unbcd(r[4] & 0x3F), unbcd(r[5] & 0x1F));
    else
      snprintf(l, sizeof l, "RTC loi");
    lcd_print_at(0, l);
    snprintf(l, sizeof l, "Anh sang: %d lux", lux);
    lcd_print_at(1, l);
    lcd_print_at(2, on ? "Den: BAT" : "Den: TAT");
    if (alarm) lcd_print_at(3, "CANH BAO GAS");
    else { snprintf(l, sizeof l, "Gas: %d ppm", ppm); lcd_print_at(3, l); }
    /* END SOLUTION */
    HAL_Delay(200);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5, GPIO_PIN_SET);           /* relay mở lúc khởi động */
  g.Pin = GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_10; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLDOWN;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1; g.Mode = GPIO_MODE_ANALOG; g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF2_TIM3;
  HAL_GPIO_Init(GPIOB, &g);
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
