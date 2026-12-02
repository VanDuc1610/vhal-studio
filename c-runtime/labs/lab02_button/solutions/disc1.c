/* Lời giải tham chiếu — Lab 02 (STM32F4DISCOVERY / STM32F407VG, STM32 HAL)
 * BTN0 = B1 USER = PA0 (kích mức CAO: nhấn đọc ra GPIO_PIN_SET, board có điện trở kéo xuống),
 * LED0 = LD4 = PD12, UART = USART2 (printf đã được chuyển ra USART2). */
#include "main.h"
#include <stdio.h>

UART_HandleTypeDef huart2;

static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();

  /* BEGIN SOLUTION: Mỗi lần nhấn USER (chống dội ~20 ms) đảo LD4 và in "LED0 ON"/"LED0 OFF". */
  uint8_t led = 0, stable = 0, last_raw = 0;
  uint32_t changed_at = 0;
  while (1)
  {
    uint8_t raw = (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0) == GPIO_PIN_SET);
    uint32_t now = HAL_GetTick();
    if (raw != last_raw) {
      last_raw = raw;
      changed_at = now;
    }
    if (raw != stable && now - changed_at >= 20U) {
      stable = raw;
      if (stable) {
        led = !led;
        HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12, led ? GPIO_PIN_SET : GPIO_PIN_RESET);
        printf("LED0 %s\r\n", led ? "ON" : "OFF");
      }
    }
    HAL_Delay(5);
  }
  /* END SOLUTION */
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

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();

  HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12, GPIO_PIN_RESET);

  GPIO_InitStruct.Pin = GPIO_PIN_0;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = GPIO_PIN_12;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOD, &GPIO_InitStruct);
}

void Error_Handler(void)
{
  __disable_irq();
  while (1)
  {
  }
}
