/**
  ******************************************************************************
  * 13_p1_inputs_mix — NUCLEO-F446RE · STM32 HAL (giai đoạn P1, PROJECT_SPEC 31.5)
  *
  *  - Joystick KY-023: VRx PA0 (ADC1_IN0), VRy PA1 (ADC1_IN1), SW PB0 (vào, pull-up; nhấn = 0)
  *      -> 2 servo pan PA6 (TIM3_CH1) / tilt PA7 (TIM3_CH2), 50 Hz; nhấn SW thì cả hai về giữa (90°)
  *  - Công tắc hành trình PC0 (pull-up, chạm = 0) -> dừng động cơ DC (L298N IN1 PB4, IN2 PB5, ENA jumper)
  *  - Cảm biến Hall A3144 PA10 (ngắt EXTI cạnh xuống) -> đếm vòng, in vòng/phút mỗi giây
  *  - Cảm biến rung SW-420 PC1 (rung = 1) hoặc cảm biến nghiêng SW-520D PC2 (pull-up, nghiêng = 1)
  *      -> còi PB10 (TIM2_CH3) 2 kHz
  *  - Serial USART2 115200: in khi đổi
  *  Chạy ở HSI 16 MHz: PSC = 15 -> timer đếm 1 MHz (1 tick = 1 µs).
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

ADC_HandleTypeDef hadc1;
TIM_HandleTypeDef htim2, htim3;
UART_HandleTypeDef huart2;

static volatile uint32_t g_hall;     /* số xung Hall (1 nam châm / vòng) */

static void MX_GPIO_Init(void);
static void MX_ADC1_Init(void);
static void MX_TIM_Init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t period, const uint32_t *ch, int n);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin == GPIO_PIN_10) g_hall++;
}

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim)
{
  GPIO_InitTypeDef g = {0};
  g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  if (htim->Instance == TIM3) { g.Pin = GPIO_PIN_6 | GPIO_PIN_7; g.Alternate = GPIO_AF2_TIM3; HAL_GPIO_Init(GPIOA, &g); }
  if (htim->Instance == TIM2) { g.Pin = GPIO_PIN_10; g.Alternate = GPIO_AF1_TIM2; HAL_GPIO_Init(GPIOB, &g); }
}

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

/* 0..4095 -> 0..180° -> 500..2500 µs */
static int to_deg(uint32_t adc) { return (int)(adc * 180u / 4095u); }
static uint32_t deg_us(int deg) { return 500u + (uint32_t)deg * 2000u / 180u; }

static void motor(int run)
{
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_4, run ? GPIO_PIN_SET : GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5, GPIO_PIN_RESET);
}

int main(void)
{
  static const uint32_t ch3[] = { TIM_CHANNEL_1, TIM_CHANNEL_2 }, ch2[] = { TIM_CHANNEL_3 };
  int pan = -1, tilt = -1, run = -1, alarm = -1;
  uint32_t t_rpm = 0, hall_prev = 0;
  HAL_Init();
  MX_GPIO_Init();
  MX_ADC1_Init();
  MX_TIM_Init(&htim3, TIM3, 19999, ch3, 2);   /* 1 MHz / 20000 = 50 Hz cho 2 servo */
  MX_TIM_Init(&htim2, TIM2, 499, ch2, 1);     /* 1 MHz / 500 = 2 kHz cho còi */
  MX_USART2_UART_Init();
  HAL_NVIC_SetPriority(EXTI15_10_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(EXTI15_10_IRQn);
  printf("13_p1_inputs_mix: joystick = pan/tilt, SW = ve giua, hanh trinh = dung motor, Hall = rpm, rung/nghieng = coi\r\n");

  while (1)
  {
    int p = to_deg(read_adc(ADC_CHANNEL_0));
    int t = to_deg(read_adc(ADC_CHANNEL_1));
    int sw = HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_0) == GPIO_PIN_RESET;      /* nhấn = 0 */
    int hit = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_0) == GPIO_PIN_RESET;     /* chạm = 0 (NO–COM, pull-up) */
    int vib = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_1) == GPIO_PIN_SET;       /* rung = 1 */
    int tlt = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_2) == GPIO_PIN_SET;       /* nghiêng = 1 */
    int a = vib || tlt;
    if (sw) { p = 90; t = 90; }
    if (p != pan || t != tilt) {
      pan = p; tilt = t;
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, deg_us(pan));
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_2, deg_us(tilt));
      printf("PAN %d TILT %d%s\r\n", pan, tilt, sw ? " (SW)" : "");
    }
    if (!hit != run) {
      run = !hit;
      motor(run);
      printf(run ? "MOTOR RUN\r\n" : "LIMIT -> MOTOR STOP\r\n");
    }
    if (a != alarm) {
      alarm = a;
      __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_3, alarm ? 250u : 0u);
      printf("ALARM %d (rung %d, nghieng %d)\r\n", alarm, vib, tlt);
    }
    if (HAL_GetTick() - t_rpm >= 1000u) {
      uint32_t n = g_hall;
      t_rpm = HAL_GetTick();
      if (n != hall_prev) printf("HALL %lu RPM %lu\r\n", (unsigned long)n, (unsigned long)((n - hall_prev) * 60u));
      hall_prev = n;
    }
    HAL_Delay(20);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  g.Pin = GPIO_PIN_4 | GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP;          /* SW joystick */
  HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_2; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP;   /* hành trình, nghiêng */
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_1; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_NOPULL;           /* SW-420: module tự lái DO */
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_10; g.Mode = GPIO_MODE_IT_FALLING; g.Pull = GPIO_PULLUP;     /* Hall: có nam châm = 0 */
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1; g.Mode = GPIO_MODE_ANALOG; g.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOA, &g);
}

static void MX_ADC1_Init(void)
{
  __HAL_RCC_ADC1_CLK_ENABLE();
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

static void MX_TIM_Init(TIM_HandleTypeDef *h, TIM_TypeDef *inst, uint32_t period, const uint32_t *ch, int n)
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
    if (HAL_TIM_PWM_ConfigChannel(h, &oc, ch[i]) != HAL_OK) Error_Handler();
  HAL_TIM_MspPostInit(h);
  for (int i = 0; i < n; i++) HAL_TIM_PWM_Start(h, ch[i]);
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
