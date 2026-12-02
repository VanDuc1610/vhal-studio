/**
  ******************************************************************************
  * 09_conveyor — NUCLEO-F446RE · STM32 HAL (giai đoạn F6, PROJECT_SPEC 21.5): băng tải
  *
  *  - Động cơ DC qua L298N: IN1 PB4, IN2 PB5, ENA PA8 = TIM1_CH1 PWM 1 kHz
  *  - Encoder KY-040: CLK PA0 (ngắt EXTI0, cạnh xuống), DT PA1, SW PA4 -> chỉnh tốc độ 0..10, nhấn SW đảo chiều
  *  - Bàn phím 4x4: hàng PB0 PB1 PB2 PB10 (ra), cột PC0..PC3 (vào, kéo lên); nhập số nửa bước, '#' chạy, '*' xóa
  *  - Động cơ bước 28BYJ-48 + ULN2003: PB12..PB15, half-step 2 ms / nửa bước
  *  - 74HC595: DS PA7, SHCP PA6, STCP PC4 -> 8 LED tiến độ của stepper
  *  - Serial USART2: in khi đổi
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

TIM_HandleTypeDef htim1;
UART_HandleTypeDef huart2;

static volatile int g_speed;         /* 0..10, encoder chỉnh trong ngắt */
static const uint16_t ROW[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_10 };      /* GPIOB */
static const uint16_t COL[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_3 };       /* GPIOC */
static const char KEYS[4][4] = { {'1','2','3','A'}, {'4','5','6','B'}, {'7','8','9','C'}, {'*','0','#','D'} };
static const uint16_t COIL[4] = { GPIO_PIN_12, GPIO_PIN_13, GPIO_PIN_14, GPIO_PIN_15 };  /* GPIOB */
static const uint8_t HALF[8] = { 0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9 };

static void MX_GPIO_Init(void);
static void MX_TIM1_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* Encoder: CLK xuống mà DT còn 1 = thuận chiều kim đồng hồ */
void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin != GPIO_PIN_0) return;
  if (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_1) == GPIO_PIN_SET) { if (g_speed < 10) g_speed++; }
  else if (g_speed > 0) g_speed--;
}

static char keypad_scan(void)
{
  char k = 0;
  for (int r = 0; r < 4 && !k; r++) {
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_RESET);
    for (int c = 0; c < 4; c++)
      if (HAL_GPIO_ReadPin(GPIOC, COL[c]) == GPIO_PIN_RESET) { k = KEYS[r][c]; break; }
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_SET);
  }
  return k;
}

static void coils(uint8_t m)
{
  for (int i = 0; i < 4; i++) HAL_GPIO_WritePin(GPIOB, COIL[i], (m >> i) & 1 ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

static void sr595(uint8_t v)
{
  for (int i = 7; i >= 0; i--) {                         /* MSB trước: bit 7 ra Q7 */
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, (v >> i) & 1 ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_6, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_6, GPIO_PIN_RESET);
  }
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_4, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_4, GPIO_PIN_RESET);
}

static void motor(int speed, int dir)
{
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_4, speed && dir > 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5, speed && dir < 0 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_1, (uint32_t)speed * (htim1.Init.Period + 1) / 10);
}

int main(void)
{
  int speed = -1, dir = 1, sw_prev = 1, phase = 0;
  long target = 0, done = 0, number = 0;
  char key_prev = 0;
  uint32_t t_step = 0;
  uint8_t bar = 0xFF;
  HAL_Init();
  MX_GPIO_Init();
  MX_TIM1_Init();
  MX_USART2_UART_Init();
  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_1);
  HAL_NVIC_SetPriority(EXTI0_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(EXTI0_IRQn);
  sr595(0);
  printf("09_conveyor: encoder = toc do, SW = dao chieu, keypad: so nua buoc + #\r\n");

  while (1)
  {
    int sw = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_4) == GPIO_PIN_SET;
    char k = keypad_scan();
    uint8_t lit;
    if (!sw && sw_prev) { dir = -dir; speed = -1; }    /* nhấn SW (mức 0): đảo chiều */
    sw_prev = sw;
    if (g_speed != speed) {
      speed = g_speed;
      motor(speed, dir);
      printf("SPEED %d DIR %d\r\n", speed, dir);
    }
    if (k && k != key_prev) {
      if (k >= '0' && k <= '9') number = number * 10 + (k - '0');
      else if (k == '*') number = 0;
      else if (k == '#' && number > 0) {
        target = number; done = 0; number = 0;
        printf("STEP %ld\r\n", target);
      }
    }
    key_prev = k;
    if (done < target && HAL_GetTick() - t_step >= 2) {
      t_step = HAL_GetTick();
      phase = (phase + 1) % 8;
      coils(HALF[phase]);
      if (++done == target) { HAL_Delay(2); coils(0);   /* chờ bước cuối quay xong rồi mới tắt cuộn */ printf("DONE %ld\r\n", target); }
    }
    lit = target ? (uint8_t)(0xFFu >> (8 - (int)(8 * done / target))) : 0;
    if (8 * done / (target ? target : 1) == 0) lit = 0;
    if (lit != bar) { bar = lit; sr595(lit); }
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10, GPIO_PIN_SET);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10 | GPIO_PIN_4 | GPIO_PIN_5
        | GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
  g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_6 | GPIO_PIN_7;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_4;
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_1 | GPIO_PIN_4;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_IT_FALLING;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_8; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF1_TIM1;
  HAL_GPIO_Init(GPIOA, &g);
}

/* TIM1 (APB2): 1 MHz / 1000 = PWM 1 kHz cho ENA */
static void MX_TIM1_Init(void)
{
  TIM_OC_InitTypeDef oc = {0};
  uint32_t pclk2 = HAL_RCC_GetPCLK2Freq();
  uint32_t ftim = (pclk2 == HAL_RCC_GetHCLKFreq()) ? pclk2 : 2U * pclk2;
  htim1.Instance = TIM1;
  htim1.Init.Prescaler = ftim / 1000000U - 1U;
  htim1.Init.Period = 999;
  if (HAL_TIM_PWM_Init(&htim1) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 0;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  if (HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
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
