/*
 * 04_timer_i2c_thermo.c — NUCLEO-F446RE / F411RE (STM32 HAL): nhiệt kế
 *
 *  - TIM2 ngắt update 2 Hz (HAL_TIM_PeriodElapsedCallback): nháy LD2 (PA5)
 *  - I2C1 (PB8 SCL / PB9 SDA): LM75 @0x48 đọc nhiệt độ; OLED SSD1306 @0x3C vẽ thanh
 *  - TM1637 (CLK PA4 / DIO PB0, open-drain): hiện "25.5"
 *  - Buzzer PB4 = TIM3_CH1 (AF2) PWM 2 kHz khi > 30 °C
 *  Kéo thanh "Nhiệt độ" trên board ảo để thử.
 */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;   /* ngắt 2 Hz */
TIM_HandleTypeDef htim3;   /* PWM buzzer */

#define LM75_ADDR    (0x48 << 1)   /* HAL dùng địa chỉ 8 bit */
#define SSD1306_ADDR (0x3C << 1)

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_TIM3_Init(void);

/* ---- Ngắt TIM2 --------------------------------------------------------- */
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
  if (htim->Instance == TIM2) HAL_GPIO_TogglePin(LD2_GPIO_Port, LD2_Pin);
}

/* ---- TM1637 (bit-bang, open-drain: SET = thả dây) ----------------------- */
#define TM_CLK(v) HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
#define TM_DIO(v) HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
static void tm_start(void) { TM_DIO(0); }
static void tm_stop(void)  { TM_CLK(0); TM_DIO(0); TM_CLK(1); TM_DIO(1); }
static void tm_byte(uint8_t b)
{
  for (int i = 0; i < 8; i++) { TM_CLK(0); TM_DIO(b & 1); TM_CLK(1); b >>= 1; }
  TM_CLK(0); TM_DIO(1); TM_CLK(1);        /* nhịp ACK: TM1637 kéo DIO xuống */
  (void)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_0);
  TM_CLK(0);
}
static void tm_show(const uint8_t seg[4])
{
  tm_start(); tm_byte(0x40); tm_stop();                           /* tự tăng địa chỉ */
  tm_start(); tm_byte(0xC0); for (int i = 0; i < 4; i++) tm_byte(seg[i]); tm_stop();
  tm_start(); tm_byte(0x88 | 4); tm_stop();                       /* bật, độ sáng 4 */
}
static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

/* ---- SSD1306 ------------------------------------------------------------ */
static void oled_cmds(const uint8_t *c, uint16_t n)
{
  HAL_I2C_Mem_Write(&hi2c1, SSD1306_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, (uint8_t *)c, n, 100);
}
static void oled_init(void)
{
  static const uint8_t init[] = { 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
                                  0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1,
                                  0xDB, 0x40, 0xA4, 0xA6, 0xAF };
  oled_cmds(init, sizeof init);
}
/* Thanh nhiệt độ: page 4..5, độ dài 0..128 cột */
static void oled_bar(int len)
{
  static uint8_t buf[1024];
  static const uint8_t win[] = { 0x21, 0, 127, 0x22, 0, 7 };
  memset(buf, 0, sizeof buf);
  for (int x = 0; x < 128; x++) {
    buf[0 * 128 + x] = (x == 0 || x == 127) ? 0xFF : 0x01;        /* khung */
    buf[7 * 128 + x] = (x == 0 || x == 127) ? 0xFF : 0x80;
    for (int p = 1; p < 7; p++) buf[p * 128 + x] = (x == 0 || x == 127) ? 0xFF : 0x00;
    if (x < len) { buf[4 * 128 + x] = 0xFF; buf[5 * 128 + x] = 0xFF; }
  }
  oled_cmds(win, sizeof win);
  HAL_I2C_Mem_Write(&hi2c1, SSD1306_ADDR, 0x40, I2C_MEMADD_SIZE_8BIT, buf, sizeof buf, 100);
}

/* Nhiệt độ × 10, hoặc -9999 nếu LM75 không trả lời */
static int lm75_read_x10(void)
{
  uint8_t b[2];
  if (HAL_I2C_Mem_Read(&hi2c1, LM75_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, b, 2, 100) != HAL_OK) return -9999;
  int16_t raw = (int16_t)((b[0] << 8) | b[1]);
  return (raw / 32) * 10 / 8;
}

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_TIM3_Init();
  HAL_TIM_Base_Start_IT(&htim2);
  HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
  oled_init();
  printf("Nhiet ke NUCLEO: keo thanh nhiet do (canh bao > 30.0 C)\r\n");

  int last = -10000;
  while (1)
  {
    int t = lm75_read_x10();
    if (t != last) {
      int v = t < 0 ? -t : t;
      uint8_t seg[4] = { t < 0 ? 0x40 : 0, v >= 100 ? DIGITS[(v / 100) % 10] : 0,
                         (uint8_t)(DIGITS[(v / 10) % 10] | 0x80), DIGITS[v % 10] };
      last = t;
      tm_show(seg);
      oled_bar(t < 0 ? 0 : (t > 500 ? 126 : t * 126 / 500));
      /* buzzer: duty 50 % khi nóng, 0 % khi bình thường */
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, t > 300 ? (htim3.Init.Period + 1) / 2 : 0);
      printf("T = %d.%d C%s\r\n", t / 10, v % 10, t > 300 ? "  -> BAO DONG" : "");
    }
    HAL_Delay(100);
  }
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 400000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

/* TIM2: f_TIM / (PSC+1) = 10 kHz, ARR 4999 -> ngắt mỗi 0,5 s */
static void MX_TIM2_Init(void)
{
  uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
  uint32_t ftim = (pclk1 == HAL_RCC_GetHCLKFreq()) ? pclk1 : 2U * pclk1;
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = ftim / 10000U - 1U;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 4999;
  if (HAL_TIM_Base_Init(&htim2) != HAL_OK) Error_Handler();
}

/* TIM3: 1 MHz / 500 = 2 kHz cho buzzer */
static void MX_TIM3_Init(void)
{
  TIM_OC_InitTypeDef oc = {0};
  uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
  uint32_t ftim = (pclk1 == HAL_RCC_GetHCLKFreq()) ? pclk1 : 2U * pclk1;
  htim3.Instance = TIM3;
  htim3.Init.Prescaler = ftim / 1000000U - 1U;
  htim3.Init.Period = 499;
  if (HAL_TIM_PWM_Init(&htim3) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 0;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  if (HAL_TIM_PWM_ConfigChannel(&htim3, &oc, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  HAL_GPIO_WritePin(LD2_GPIO_Port, LD2_Pin, GPIO_PIN_RESET);
  g.Pin = LD2_Pin; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(LD2_GPIO_Port, &g);

  /* TM1637: open-drain, mức đầu = thả (1) */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, GPIO_PIN_SET);
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_OUTPUT_OD; g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0;
  HAL_GPIO_Init(GPIOB, &g);

  /* PB4 = TIM3_CH1 (AF2) cho buzzer — CubeMX đặt đoạn này trong HAL_TIM_MspPostInit */
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF2_TIM3;
  HAL_GPIO_Init(GPIOB, &g);

  /* PB8/PB9 = I2C1 (AF4, open-drain) — CubeMX đặt trong HAL_I2C_MspInit */
  g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP; g.Alternate = GPIO_AF4_I2C1;
  HAL_GPIO_Init(GPIOB, &g);
}

void Error_Handler(void)
{
  __disable_irq();
  while (1)
  {
  }
}
