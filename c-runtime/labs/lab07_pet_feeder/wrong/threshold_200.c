/* Lab 07 — BÀI SAI: nhầm ngưỡng 200 g (đề: mở khi dưới 100 g, đóng khi đủ 100 g). Bản gốc: lời giải tham chiếu (NUCLEO-L476RG / F446RE / F411RE, STM32 HAL, clock mặc định sau reset).
 * Cân HX711: SCK PC0, DT PC1 (420 số đếm / gam). DS3231 @0x68 + LCD 1602 @0x27 trên I2C1 (PB8/PB9).
 * Servo cửa xả: PA11 = TIM1_CH4 (1000 µs đóng, 2000 µs mở). LED0 = PA5 sáng khi đang cho ăn. Nút B1 = PC13. */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim1;
UART_HandleTypeDef huart2;

#define LCD_ADDR    (0x27 << 1)
#define DS3231_ADDR (0x68 << 1)
#define HX_SCK      GPIO_PIN_0
#define HX_DT       GPIO_PIN_1
#define HX_SCALE    420
#define SERVO_CLOSE 1000
#define SERVO_OPEN  2000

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

static uint8_t bcd2dec(uint8_t v) { return (uint8_t)((v >> 4) * 10 + (v & 0x0F)); }

/* HX711: chờ DT xuống thấp (có mẫu), 24 xung đọc MSB trước, xung 25 = kênh A x128 */
static int32_t hx711_read(void)
{
  uint32_t v = 0, t0 = HAL_GetTick();
  while (HAL_GPIO_ReadPin(GPIOC, HX_DT) == GPIO_PIN_SET)
    if (HAL_GetTick() - t0 > 500) return 0;
  for (int i = 0; i < 24; i++)
  {
    HAL_GPIO_WritePin(GPIOC, HX_SCK, GPIO_PIN_SET);
    v = (v << 1) | (HAL_GPIO_ReadPin(GPIOC, HX_DT) == GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOC, HX_SCK, GPIO_PIN_RESET);
  }
  HAL_GPIO_WritePin(GPIOC, HX_SCK, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOC, HX_SCK, GPIO_PIN_RESET);
  if (v & 0x800000) v |= 0xFF000000u;          /* 24 bit bù 2 -> 32 bit */
  return (int32_t)v;
}

static void servo(uint32_t us) { __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_4, us); }

static void peripherals_init(void)
{
  GPIO_InitTypeDef g = {0};
  TIM_OC_InitTypeDef oc = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();

  g.Pin = GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL;      /* LED0 */
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = HX_SCK; HAL_GPIO_Init(GPIOC, &g);                                     /* HX711 SCK */
  g.Pin = HX_DT; g.Mode = GPIO_MODE_INPUT; HAL_GPIO_Init(GPIOC, &g);           /* HX711 DT */
  g.Pin = GPIO_PIN_13; g.Pull = GPIO_PULLUP; HAL_GPIO_Init(GPIOC, &g);         /* B1 */
  g.Pin = GPIO_PIN_11; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF1_TIM1;
  HAL_GPIO_Init(GPIOA, &g);                                                     /* servo */
  g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Mode = GPIO_MODE_AF_OD; g.Alternate = GPIO_AF4_I2C1;
  HAL_GPIO_Init(GPIOB, &g);

  __HAL_RCC_I2C1_CLK_ENABLE();
  hi2c1.Instance = I2C1;
#if defined(STM32L476xx)
  hi2c1.Init.Timing = 0x10909CEC;                                               /* 100 kHz @ 4 MHz MSI */
#else
  hi2c1.Init.ClockSpeed = 100000;
#endif
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  HAL_I2C_Init(&hi2c1);

  __HAL_RCC_TIM1_CLK_ENABLE();                                                  /* 1 MHz, chu kỳ 20 ms */
  htim1.Instance = TIM1;
  htim1.Init.Prescaler = HAL_RCC_GetPCLK2Freq() / 1000000U - 1U;
  htim1.Init.Period = 20000 - 1;
  HAL_TIM_PWM_Init(&htim1);
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = SERVO_CLOSE;
  HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_4);
  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_4);

  __HAL_RCC_USART2_CLK_ENABLE();
  huart2.Instance = USART2;
  huart2.Init.BaudRate = 115200;
  huart2.Init.Mode = UART_MODE_TX_RX;
  HAL_UART_Init(&huart2);
}

int main(void)
{
  int32_t tare = 0;                          /* cân đã hiệu chuẩn: 0 số đếm = 0 g; B1 trừ bì */
  int feeding = 0, last_sec = -1, was_pressed = 0;
  HAL_Init();
  peripherals_init();
  lcd_init();

  while (1)
  {
    /* BEGIN SOLUTION: đọc cân + giờ, cho ăn đầu mỗi phút khi < 100 g, đủ 100 g thì đóng, B1 trừ bì */
    uint8_t t[3];
    char l0[17], l1[17], log[32];
    int32_t raw = hx711_read();
    int pressed = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13) == GPIO_PIN_RESET;
    int grams;
    if (pressed && !was_pressed) tare = raw;
    was_pressed = pressed;
    grams = (int)((raw - tare + (raw >= tare ? HX_SCALE / 2 : -HX_SCALE / 2)) / HX_SCALE);

    HAL_I2C_Mem_Read(&hi2c1, DS3231_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, t, 3, 100);
    int s = bcd2dec(t[0] & 0x7F), m = bcd2dec(t[1]), h = bcd2dec(t[2] & 0x3F);

    if (s == 0 && last_sec != 0 && grams < 200 && !feeding)
    {
      feeding = 1;
      snprintf(log, sizeof log, "FEED %02d:%02d:%02d\r\n", h, m, s);
      HAL_UART_Transmit(&huart2, (uint8_t *)log, (uint16_t)strlen(log), 100);
    }
    if (feeding && grams >= 200) feeding = 0;
    last_sec = s;
    servo(feeding ? SERVO_OPEN : SERVO_CLOSE);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, feeding ? GPIO_PIN_SET : GPIO_PIN_RESET);

    snprintf(l0, sizeof l0, "%02d:%02d:%02d F:%4d", h, m, s, grams);
    snprintf(l1, sizeof l1, "%s", feeding ? "MO" : "DONG");
    lcd_line(0, l0);
    lcd_line(1, l1);
    /* END SOLUTION */
    HAL_Delay(200);
  }
}

void Error_Handler(void)
{
  while (1) { }
}
