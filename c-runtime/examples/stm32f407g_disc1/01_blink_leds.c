/**
  ******************************************************************************
  * 01_blink_leds.c — STM32F4DISCOVERY (STM32F407VG) · STM32 HAL (giai đoạn M1, PROJECT_SPEC 36.4)
  *
  *  - 4 LED của board quay vòng, mỗi LED 250 ms: LD4 xanh lá (PD12) -> LD3 cam (PD13) -> LD5 đỏ (PD14)
  *    -> LD6 xanh dương (PD15).
  *  - In "LED n" qua USART2 (PA2/PA3, ST-LINK/V2-A VCP) mỗi lần đổi.
  *  - Chạy ở HSI 16 MHz (không gọi SystemClock_Config): xem ví dụ 05 để lên 168 MHz.
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

UART_HandleTypeDef huart2;

static const uint16_t k_led[4] = {GPIO_PIN_12, GPIO_PIN_13, GPIO_PIN_14, GPIO_PIN_15};

static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();
  printf("01_blink_leds: STM32F4DISCOVERY, 4 LED PD12..PD15\r\n");

  int i = 0;
  while (1)
  {
    HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOD, k_led[i], GPIO_PIN_SET);
    printf("LED %d\r\n", i);
    HAL_Delay(250);
    i = (i + 1) % 4;
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOD_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15, GPIO_PIN_RESET);
  g.Pin = GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOD, &g);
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
