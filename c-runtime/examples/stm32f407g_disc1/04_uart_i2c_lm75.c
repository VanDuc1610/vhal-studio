/**
  ******************************************************************************
  * 04_uart_i2c_lm75.c — STM32F4DISCOVERY (STM32F407VG) · STM32 HAL (giai đoạn M1, PROJECT_SPEC 36.4)
  *
  *  - I2C1 (PB8 SCL / PB9 SDA): LM75 @0x48, đọc nhiệt độ mỗi 500 ms, in "T=25.0".
  *    Bus này trên board còn có chip âm thanh CS43L22 @0x4A (không mô phỏng) - địa chỉ khác nên không đụng nhau.
  *  - > 30 °C: LED LD5 đỏ (PD14) sáng, ngược lại LD4 xanh lá (PD12) sáng.
  *  - Gõ "t" + Enter trên Serial để in ngay.
  *  Kéo thanh "Nhiệt độ" (LM75) trên board ảo để thử.
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;

#define LM75_ADDR (0x48 << 1)

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* Nhiệt độ × 10, hoặc -9999 nếu LM75 không trả lời */
static int lm75_read_x10(void)
{
  uint8_t b[2];
  if (HAL_I2C_Mem_Read(&hi2c1, LM75_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, b, 2, 100) != HAL_OK) return -9999;
  int16_t raw = (int16_t)((b[0] << 8) | b[1]) >> 5;      /* 11 bit, 0,125 °C */
  return raw * 10 / 8;
}

static void show(int t10)
{
  if (t10 == -9999) {
    printf("LM75 khong tra loi\r\n");
    return;
  }
  printf("T=%d.%d\r\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
  HAL_GPIO_WritePin(GPIOD, GPIO_PIN_14, t10 > 300 ? GPIO_PIN_SET : GPIO_PIN_RESET);
  HAL_GPIO_WritePin(GPIOD, GPIO_PIN_12, t10 > 300 ? GPIO_PIN_RESET : GPIO_PIN_SET);
}

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_USART2_UART_Init();
  printf("04_uart_i2c_lm75: LM75 @0x48 tren I2C1 PB8/PB9\r\n");

  uint32_t last = 0;
  uint8_t ch;
  while (1)
  {
    if (HAL_UART_Receive(&huart2, &ch, 1, 10) == HAL_OK && (ch == 't' || ch == 'T')) show(lm75_read_x10());
    if (HAL_GetTick() - last >= 500) {
      last = HAL_GetTick();
      show(lm75_read_x10());
    }
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOD_CLK_ENABLE();
  g.Pin = GPIO_PIN_12 | GPIO_PIN_14;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOD, &g);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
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
