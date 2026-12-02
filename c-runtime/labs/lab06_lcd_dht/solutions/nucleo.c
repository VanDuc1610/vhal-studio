/* Lab 06 — Lời giải tham chiếu (NUCLEO-F446RE / F411RE, STM32 HAL, HSI 16 MHz).
 * LCD 1602 @0x27 trên I2C1 (PB8/PB9), DHT22 trên PC10 (bit-bang, TIM2 đếm 1 µs), LED0 = PA5 (LD2). */
#include "main.h"
#include <stdio.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;

#define LCD_ADDR (0x27 << 1)
#define DHT_PORT GPIOC
#define DHT_PIN  GPIO_PIN_10

static void lcd_send(uint8_t v, uint8_t rs)
{
  uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
  uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, b, 4, 100);
}

static void lcd_init(void)
{
  uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
  HAL_Delay(50);
  for (int i = 0; i < 3; i++) { HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n3, 2, 100); HAL_Delay(5); }
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n2, 2, 100);
  lcd_send(0x28, 0);
  lcd_send(0x0C, 0);
  lcd_send(0x06, 0);
  lcd_send(0x01, 0);
  HAL_Delay(2);
}

static void lcd_line(int row, const char *s)
{
  lcd_send(row ? 0xC0 : 0x80, 0);
  for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

static int wait_level(GPIO_PinState level, uint16_t timeout_us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (HAL_GPIO_ReadPin(DHT_PORT, DHT_PIN) != level)
    if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
  return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

static void dht_mode(uint32_t mode)
{
  GPIO_InitTypeDef g = {0};
  g.Pin = DHT_PIN;
  g.Mode = mode;
  g.Pull = GPIO_PULLUP;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(DHT_PORT, &g);
}

static int dht22_read(int *t10, int *h10)
{
  /* BEGIN SOLUTION: tín hiệu bắt đầu (kéo thấp >= 1 ms), chờ trả lời, đọc 40 bit, kiểm checksum */
  uint8_t d[5] = {0};
  dht_mode(GPIO_MODE_OUTPUT_PP);
  HAL_GPIO_WritePin(DHT_PORT, DHT_PIN, GPIO_PIN_RESET);
  HAL_Delay(2);
  HAL_GPIO_WritePin(DHT_PORT, DHT_PIN, GPIO_PIN_SET);
  dht_mode(GPIO_MODE_INPUT);
  if (wait_level(GPIO_PIN_RESET, 100) < 0 || wait_level(GPIO_PIN_SET, 100) < 0 || wait_level(GPIO_PIN_RESET, 100) < 0)
    return -1;
  for (int i = 0; i < 40; i++)
  {
    int high;
    if (wait_level(GPIO_PIN_SET, 80) < 0) return -1;
    if ((high = wait_level(GPIO_PIN_RESET, 100)) < 0) return -1;
    d[i / 8] = (uint8_t)((d[i / 8] << 1) | (high > 40));
  }
  if ((uint8_t)(d[0] + d[1] + d[2] + d[3]) != d[4]) return -1;
  *h10 = (d[0] << 8) | d[1];
  *t10 = ((d[2] & 0x7F) << 8) | d[3];
  if (d[2] & 0x80) *t10 = -*t10;
  return 0;
  /* END SOLUTION */
}

int main(void)
{
  GPIO_InitTypeDef g = {0};
  char l0[40];
  HAL_Init();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  g.Pin = GPIO_PIN_5;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  HAL_GPIO_Init(GPIOA, &g);
  dht_mode(GPIO_MODE_INPUT);
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  HAL_I2C_Init(&hi2c1);
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 15;
  htim2.Init.Period = 0xFFFF;
  HAL_TIM_Base_Init(&htim2);
  HAL_TIM_Base_Start(&htim2);
  lcd_init();

  while (1)
  {
    int t10, h10;
    if (dht22_read(&t10, &h10) == 0)
    {
      /* BEGIN SOLUTION: hiện 2 dòng LCD theo yêu cầu, LED0 khi > 30,0 °C */
      int at = t10 < 0 ? -t10 : t10;
      snprintf(l0, sizeof l0, "T:%s%d.%dC H:%d%%", t10 < 0 ? "-" : "", at / 10, at % 10, (h10 + 5) / 10);
      lcd_line(0, l0);
      lcd_line(1, t10 > 300 ? "NONG!" : t10 < 100 ? "LANH!" : "OK");
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, t10 > 300 ? GPIO_PIN_SET : GPIO_PIN_RESET);
      /* END SOLUTION */
    }
    HAL_Delay(300);
  }
}
