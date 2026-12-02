/**
  ******************************************************************************
  * 06_servo_rgb.c — NUCLEO-F446RE / F401RE · STM32 HAL (giai đoạn E1.2)
  *
  *  - Servo SG90 trên PA11 = TIM1_CH4 (AF1): xung 50 Hz, 500..2500 µs theo biến trở ADC0 (PA0)
  *  - LED RGB: R = PC8 (TIM3_CH3), G = PC9 (TIM3_CH4), B = PA15 (TIM2_CH1), chung cathode
  *  - Nhấn B1 (PC13): đổi màu đỏ -> xanh lá -> xanh dương -> cam -> tắt
  *  Chạy ở HSI 16 MHz: PSC = 15 -> timer đếm 1 MHz (1 tick = 1 µs).
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

ADC_HandleTypeDef hadc1;
TIM_HandleTypeDef htim1, htim2, htim3;
UART_HandleTypeDef huart2;

static const uint8_t k_colors[5][3] = { {255, 0, 0}, {0, 255, 0}, {0, 0, 255}, {255, 64, 0}, {0, 0, 0} };
static const char *k_names[5] = { "do", "xanh la", "xanh duong", "cam", "tat" };

static void MX_GPIO_Init(void);
static void MX_ADC1_Init(void);
static void MX_TIM_Init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t period, const uint32_t *channels, int n);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim)
{
  GPIO_InitTypeDef g = {0};
  g.Mode = GPIO_MODE_AF_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  if (htim->Instance == TIM1) { g.Pin = GPIO_PIN_11; g.Alternate = GPIO_AF1_TIM1; HAL_GPIO_Init(GPIOA, &g); }
  if (htim->Instance == TIM2) { g.Pin = GPIO_PIN_15; g.Alternate = GPIO_AF1_TIM2; HAL_GPIO_Init(GPIOA, &g); }
  if (htim->Instance == TIM3) { g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Alternate = GPIO_AF2_TIM3; HAL_GPIO_Init(GPIOC, &g); }
}

static void rgb_set(const uint8_t c[3])
{
  __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_3, c[0]);
  __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_4, c[1]);
  __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, c[2]);
}

int main(void)
{
  static const uint32_t ch1[] = { TIM_CHANNEL_4 }, ch2[] = { TIM_CHANNEL_1 }, ch3[] = { TIM_CHANNEL_3, TIM_CHANNEL_4 };
  int color = 0, last_btn = 1;
  uint32_t last_us = 0;
  HAL_Init();
  MX_GPIO_Init();
  MX_ADC1_Init();
  MX_USART2_UART_Init();
  MX_TIM_Init(&htim1, TIM1, 19999, ch1, 1);   /* 1 MHz / 20000 = 50 Hz cho servo */
  MX_TIM_Init(&htim2, TIM2, 254, ch2, 1);     /* RGB: duty = CCR / 255 */
  MX_TIM_Init(&htim3, TIM3, 254, ch3, 2);
  rgb_set(k_colors[color]);
  printf("06_servo_rgb: van bien tro ADC0 = goc servo, nhan B1 doi mau LED RGB\r\n");

  while (1)
  {
    uint32_t adc, us;
    int btn;
    HAL_ADC_Start(&hadc1);
    HAL_ADC_PollForConversion(&hadc1, 10);
    adc = HAL_ADC_GetValue(&hadc1);
    us = 500 + adc * 2000 / 4095;                 /* 0..180° */
    __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_4, us);
    if (us / 50 != last_us / 50)
    {
      printf("Servo %lu us = %lu do\r\n", (unsigned long)us, (unsigned long)((us - 500) * 180 / 2000));
      last_us = us;
    }
    btn = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13);   /* B1: nhấn = 0 */
    if (!btn && last_btn)
    {
      color = (color + 1) % 5;
      rgb_set(k_colors[color]);
      printf("RGB: %s\r\n", k_names[color]);
    }
    last_btn = btn;
    HAL_Delay(20);
  }
}

static void MX_TIM_Init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t period, const uint32_t *channels, int n)
{
  TIM_OC_InitTypeDef oc = {0};
  h->Instance = inst;
  h->Init.Prescaler = 15;
  h->Init.CounterMode = TIM_COUNTERMODE_UP;
  h->Init.Period = period;
  h->Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  if (HAL_TIM_PWM_Init(h) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 0;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  for (int i = 0; i < n; i++)
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, channels[i]) != HAL_OK) Error_Handler();
  HAL_TIM_MspPostInit(h);
  for (int i = 0; i < n; i++) HAL_TIM_PWM_Start(h, channels[i]);
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  g.Pin = GPIO_PIN_13;
  g.Mode = GPIO_MODE_INPUT;
  g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOC, &g);
}

static void MX_ADC1_Init(void)
{
  ADC_ChannelConfTypeDef s = {0};
  hadc1.Instance = ADC1;
  hadc1.Init.Resolution = ADC_RESOLUTION_12B;
  hadc1.Init.DataAlign = ADC_DATAALIGN_RIGHT;
  hadc1.Init.NbrOfConversion = 1;
  if (HAL_ADC_Init(&hadc1) != HAL_OK) Error_Handler();
  s.Channel = ADC_CHANNEL_0;
  s.Rank = 1;
  s.SamplingTime = ADC_SAMPLETIME_84CYCLES;
  if (HAL_ADC_ConfigChannel(&hadc1, &s) != HAL_OK) Error_Handler();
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
