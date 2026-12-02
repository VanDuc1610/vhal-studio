/**
  ******************************************************************************
  * 02_button_exti.c — STM32F4DISCOVERY (STM32F407VG) · STM32 HAL (giai đoạn M1, PROJECT_SPEC 36.4)
  *
  *  - Nút USER B1 ở PA0 kích mức CAO (board có điện trở kéo xuống): GPIO_MODE_IT_RISING, ngắt EXTI0.
  *  - 4 LED PD12..PD15 quay vòng mỗi 200 ms; mỗi lần nhấn nút đảo chiều quay, in "DIR=+1" / "DIR=-1".
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

UART_HandleTypeDef huart2;

static const uint16_t k_led[4] = {GPIO_PIN_12, GPIO_PIN_13, GPIO_PIN_14, GPIO_PIN_15};
static volatile int s_dir = 1;
static volatile int s_pressed;

static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin == GPIO_PIN_0) {
    s_dir = -s_dir;
    s_pressed = 1;
  }
}

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();
  printf("02_button_exti: nhan USER (PA0) de dao chieu\r\n");

  int i = 0;
  while (1)
  {
    if (s_pressed) {
      s_pressed = 0;
      printf("DIR=%s1\r\n", s_dir > 0 ? "+" : "-");
    }
    HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOD, k_led[i], GPIO_PIN_SET);
    HAL_Delay(200);
    i = (i + 4 + s_dir) % 4;
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();
  g.Pin = GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOD, &g);
  g.Pin = GPIO_PIN_0;
  g.Mode = GPIO_MODE_IT_RISING;          /* kích mức cao: nhấn = cạnh lên */
  g.Pull = GPIO_NOPULL;                  /* board đã có R kéo xuống */
  HAL_GPIO_Init(GPIOA, &g);
  HAL_NVIC_SetPriority(EXTI0_IRQn, 2, 0);
  HAL_NVIC_EnableIRQ(EXTI0_IRQn);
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
