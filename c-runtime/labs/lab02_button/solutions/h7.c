/* Lời giải tham chiếu — Lab 02 (NUCLEO-H743ZI2, STM32 HAL)
 * BTN0 = B1 = PC13 (kích mức cao trên MB1364: nhấn đọc ra GPIO_PIN_SET), LED0 = LD1 = PB0,
 * UART = USART3 (ST-LINK VCP; printf ra USART3). */
#include "main.h"
#include <stdio.h>

UART_HandleTypeDef huart3;

static void MX_GPIO_Init(void);
static void MX_USART3_UART_Init(void);

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_USART3_UART_Init();

  /* BEGIN SOLUTION: Mỗi lần nhấn B1 (chống dội ~20 ms) đảo LD1 và in "LED0 ON"/"LED0 OFF". */
  uint8_t led = 0, stable = 0, last_raw = 0;
  uint32_t changed_at = 0;
  while (1)
  {
    uint8_t raw = (HAL_GPIO_ReadPin(B1_GPIO_Port, B1_Pin) == GPIO_PIN_SET);
    uint32_t now = HAL_GetTick();
    if (raw != last_raw) {
      last_raw = raw;
      changed_at = now;
    }
    if (raw != stable && now - changed_at >= 20U) {
      stable = raw;
      if (stable) {
        led = !led;
        HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, led ? GPIO_PIN_SET : GPIO_PIN_RESET);
        printf("LED0 %s\r\n", led ? "ON" : "OFF");
      }
    }
    HAL_Delay(5);
  }
  /* END SOLUTION */
}

static void MX_USART3_UART_Init(void)
{
  huart3.Instance = USART3;
  huart3.Init.BaudRate = 115200;
  huart3.Init.WordLength = UART_WORDLENGTH_8B;
  huart3.Init.StopBits = UART_STOPBITS_1;
  huart3.Init.Parity = UART_PARITY_NONE;
  huart3.Init.Mode = UART_MODE_TX_RX;
  huart3.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart3.Init.OverSampling = UART_OVERSAMPLING_16;
  huart3.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  huart3.Init.ClockPrescaler = UART_PRESCALER_DIV1;
  huart3.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&huart3) != HAL_OK) Error_Handler();
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  HAL_GPIO_WritePin(LD1_GPIO_Port, LD1_Pin, GPIO_PIN_RESET);

  GPIO_InitStruct.Pin = B1_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(B1_GPIO_Port, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = LD1_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LD1_GPIO_Port, &GPIO_InitStruct);
}

void Error_Handler(void)
{
  __disable_irq();
  while (1)
  {
  }
}
