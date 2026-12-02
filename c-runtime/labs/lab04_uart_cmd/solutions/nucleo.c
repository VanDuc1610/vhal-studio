/* Lời giải tham chiếu — Lab 04 (NUCLEO-F446RE / F411RE / F401RE, STM32 HAL)
 * LED0..LED7 = PA5 (LD2), PA6, PA7, PB6, PC7, PA9, PA8, PB10. UART = USART2. */
#include "main.h"
#include <stdio.h>
#include <string.h>

UART_HandleTypeDef huart2;

static GPIO_TypeDef *const LED_PORT[8] = { GPIOA, GPIOA, GPIOA, GPIOB, GPIOC, GPIOA, GPIOA, GPIOB };
static const uint16_t LED_PIN[8] = { GPIO_PIN_5, GPIO_PIN_6, GPIO_PIN_7, GPIO_PIN_6,
                                     GPIO_PIN_7, GPIO_PIN_9, GPIO_PIN_8, GPIO_PIN_10 };

static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);

/* BEGIN SOLUTION: Xử lý một dòng lệnh: on/off/toggle N, status; sai -> ERR. */
static void handle(const char *line)
{
  char cmd[16], extra;
  int n;
  if (strcmp(line, "status") == 0) {
    char s[9];
    for (n = 0; n < 8; n++) {
      s[n] = HAL_GPIO_ReadPin(LED_PORT[n], LED_PIN[n]) == GPIO_PIN_SET ? '1' : '0';
    }
    s[8] = '\0';
    printf("LEDS=%s\r\n", s);
    return;
  }
  if (sscanf(line, "%15s %d %c", cmd, &n, &extra) == 2 && n >= 0 && n < 8) {
    if (strcmp(cmd, "on") == 0)     { HAL_GPIO_WritePin(LED_PORT[n], LED_PIN[n], GPIO_PIN_SET);   printf("OK\r\n"); return; }
    if (strcmp(cmd, "off") == 0)    { HAL_GPIO_WritePin(LED_PORT[n], LED_PIN[n], GPIO_PIN_RESET); printf("OK\r\n"); return; }
    if (strcmp(cmd, "toggle") == 0) { HAL_GPIO_TogglePin(LED_PORT[n], LED_PIN[n]);                printf("OK\r\n"); return; }
  }
  printf("ERR\r\n");
}
/* END SOLUTION */

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();

  /* BEGIN SOLUTION: Nhận từng byte USART2, gom thành dòng, xử lý khi gặp '\n'. */
  char line[64];
  size_t len = 0;
  uint8_t ch;
  while (1)
  {
    while (HAL_UART_Receive(&huart2, &ch, 1, 0) == HAL_OK) {
      if (ch == '\r') continue;
      if (ch == '\n') {
        line[len] = '\0';
        if (len > 0) handle(line);
        len = 0;
      } else if (len < sizeof line - 1) {
        line[len++] = (char)ch;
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
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();

  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  for (int i = 0; i < 8; i++) {
    HAL_GPIO_WritePin(LED_PORT[i], LED_PIN[i], GPIO_PIN_RESET);   /* mức đầu: tắt */
    GPIO_InitStruct.Pin = LED_PIN[i];
    HAL_GPIO_Init(LED_PORT[i], &GPIO_InitStruct);
  }
}

void Error_Handler(void)
{
  __disable_irq();
  while (1)
  {
  }
}
