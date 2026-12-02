/* Lời giải tham chiếu — Lab 05 (NUCLEO-F446RE / F411RE / F401RE, STM32 HAL)
 * LED0 = LD2 = PA5 · LM75 trên I2C1 (PB8/PB9) · TM1637 CLK PA4 / DIO PB0 · buzzer PB4 = TIM3_CH1 */
#include "main.h"

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;   /* ngắt 500 ms */
TIM_HandleTypeDef htim3;   /* PWM buzzer 2 kHz */

static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_TIM3_Init(void);

/* BEGIN SOLUTION: Ngắt update TIM2 (500 ms) đảo LD2. */
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim)
{
  if (htim->Instance == TIM2) HAL_GPIO_TogglePin(LD2_GPIO_Port, LD2_Pin);
}
/* END SOLUTION */

/* ---- TM1637 (bit-bang open-drain: SET = thả dây) ---- */
#define TM_CLK(v) HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
#define TM_DIO(v) HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
static void tm_start(void) { TM_DIO(0); }
static void tm_stop(void)  { TM_CLK(0); TM_DIO(0); TM_CLK(1); TM_DIO(1); }
static void tm_byte(uint8_t b)
{
  for (int i = 0; i < 8; i++) { TM_CLK(0); TM_DIO(b & 1); TM_CLK(1); b >>= 1; }
  TM_CLK(0); TM_DIO(1); TM_CLK(1);                 /* nhịp ACK */
  TM_CLK(0);
}
static void tm_show(const uint8_t seg[4])
{
  tm_start(); tm_byte(0x40); tm_stop();
  tm_start(); tm_byte(0xC0); for (int i = 0; i < 4; i++) tm_byte(seg[i]); tm_stop();
  tm_start(); tm_byte(0x88 | 4); tm_stop();
}

/* BEGIN SOLUTION: Đọc LM75 -> nhiệt độ × 10 (xử lý số âm bù 2). */
static int lm75_read_x10(void)
{
  uint8_t b[2];
  if (HAL_I2C_Mem_Read(&hi2c1, 0x48 << 1, 0x00, I2C_MEMADD_SIZE_8BIT, b, 2, 100) != HAL_OK) return 0;
  int16_t raw = (int16_t)((b[0] << 8) | b[1]);
  return (raw / 32) * 10 / 8;
}
/* END SOLUTION */

int main(void)
{
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_TIM3_Init();

  /* BEGIN SOLUTION: Bật ngắt TIM2 + PWM TIM3; mỗi 100 ms đọc nhiệt độ, hiện " 25.5", báo động > 30,0 °C. */
  HAL_TIM_Base_Start_IT(&htim2);
  HAL_TIM_PWM_Start(&htim3, TIM_CHANNEL_1);
  int last = -100000;
  while (1)
  {
    int t = lm75_read_x10();
    if (t != last) {
      int v = t < 0 ? -t : t;
      uint8_t seg[4];
      seg[3] = DIGITS[v % 10];
      seg[2] = (uint8_t)(DIGITS[(v / 10) % 10] | 0x80);
      seg[1] = v >= 100 ? DIGITS[(v / 100) % 10] : (t < 0 ? 0x40 : 0);
      seg[0] = (v >= 100 && t < 0) ? 0x40 : 0;
      last = t;
      tm_show(seg);
      __HAL_TIM_SET_COMPARE(&htim3, TIM_CHANNEL_1, t > 300 ? (htim3.Init.Period + 1) / 2 : 0);
    }
    HAL_Delay(100);
  }
  /* END SOLUTION */
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

/* TIM2: f_TIM / (PSC+1) = 10 kHz, ARR = 4999 -> ngắt mỗi 500 ms */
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

/* TIM3: 1 MHz / 500 = 2 kHz */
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

  /* TM1637: open-drain, mức đầu = thả */
  HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, GPIO_PIN_SET);
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_OUTPUT_OD; g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0;
  HAL_GPIO_Init(GPIOB, &g);

  /* PB4 = TIM3_CH1 (AF2) buzzer; PB8/PB9 = I2C1 (AF4) */
  g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Alternate = GPIO_AF2_TIM3;
  HAL_GPIO_Init(GPIOB, &g);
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
