/**
  ******************************************************************************
  * 10_h1_power_demo — NUCLEO-F446RE · STM32 HAL (giai đoạn H1, PROJECT_SPEC 26.7)
  *
  *  Ví dụ kiểm điện: mạch chạy đúng logic, nhưng 2 servo + HC-SR04 + LCD cùng ăn 5V của
  *  USB (ST-LINK, ~300 mA) thì nguồn không đủ. Mở "Báo cáo khả thi" hoặc tab Nguồn để xem.
  *
  *  - 2 servo SG90: PA11 (TIM1_CH4) và PA9 (TIM1_CH2), tự quay qua lại 0° <-> 180° mỗi 1,5 s
  *  - HC-SR04: TRIG PB12, ECHO PA8 (PA8 là chân FT, chịu được 5 V của ECHO)
  *  - LCD 1602 I2C @0x27 trên I2C1 (PB8 SCL / PB9 SDA): hiện khoảng cách và góc servo
  *  - Nhấn B1 (PC13): tạm dừng / chạy tiếp hai servo
  *  Chạy ở HSI 16 MHz: TIM1 PSC = 15 -> 1 tick = 1 µs; TIM2 làm bộ đếm µs cho HC-SR04.
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim1, htim2;
UART_HandleTypeDef huart2;

#define LCD_ADDR      (0x27 << 1)
#define TRIG_PORT     GPIOB
#define TRIG_PIN      GPIO_PIN_12
#define ECHO_PORT     GPIOA
#define ECHO_PIN      GPIO_PIN_8

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM1_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

static void delay_us(uint16_t us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (__HAL_TIM_GET_COUNTER(&htim2) < us) {}
}

static int wait_level(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState level, uint16_t timeout_us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (HAL_GPIO_ReadPin(port, pin) != level)
  {
    if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
  }
  return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

/* ---- LCD 1602 qua PCF8574 ---- */
static void lcd_send(uint8_t v, uint8_t rs)
{
  uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
  uint8_t buf[4] = { hi | 0x04, hi, lo | 0x04, lo };
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, buf, 4, 100);
}
static void lcd_cmd(uint8_t c)  { lcd_send(c, 0); }
static void lcd_data(uint8_t d) { lcd_send(d, 1); }

static void lcd_nibble(uint8_t n)
{
  uint8_t b[2] = { (uint8_t)((n << 4) | 0x08 | 0x04), (uint8_t)((n << 4) | 0x08) };
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, b, 2, 100);
}

static void lcd_init(void)
{
  HAL_Delay(50);
  lcd_nibble(0x3); HAL_Delay(5);
  lcd_nibble(0x3); HAL_Delay(1);
  lcd_nibble(0x3); HAL_Delay(1);
  lcd_nibble(0x2);
  lcd_cmd(0x28);
  lcd_cmd(0x0C);
  lcd_cmd(0x06);
  lcd_cmd(0x01);
  HAL_Delay(2);
}

static void lcd_print_at(uint8_t row, const char *s)
{
  lcd_cmd(row ? 0xC0 : 0x80);
  for (int i = 0; i < 16; i++) lcd_data(*s ? (uint8_t)*s++ : ' ');
}

static int sr04_read_mm(void)
{
  int width;
  HAL_GPIO_WritePin(TRIG_PORT, TRIG_PIN, GPIO_PIN_SET);
  delay_us(10);
  HAL_GPIO_WritePin(TRIG_PORT, TRIG_PIN, GPIO_PIN_RESET);
  if (wait_level(ECHO_PORT, ECHO_PIN, GPIO_PIN_SET, 2000) < 0) return -1;
  width = wait_level(ECHO_PORT, ECHO_PIN, GPIO_PIN_RESET, 30000);
  if (width < 0) return -1;
  return width * 343 / 2000;
}

static void servos_set(uint32_t us)
{
  __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_4, us);   /* PA11: servo 0 */
  __HAL_TIM_SET_COMPARE(&htim1, TIM_CHANNEL_2, us);   /* PA9 : servo 1 */
}

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim)
{
  GPIO_InitTypeDef g = {0};
  if (htim->Instance != TIM1) return;
  g.Pin = GPIO_PIN_9 | GPIO_PIN_11;
  g.Mode = GPIO_MODE_AF_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_LOW;
  g.Alternate = GPIO_AF1_TIM1;
  HAL_GPIO_Init(GPIOA, &g);
}

int main(void)
{
  char l0[24], l1[24];
  int running = 1, last_btn = 1, high = 0;
  uint32_t t_swap;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM1_Init();
  MX_TIM2_Init();
  MX_USART2_UART_Init();
  HAL_TIM_Base_Start(&htim2);
  lcd_init();
  servos_set(500);
  printf("10_h1_power_demo: 2 servo + HC-SR04 + LCD tren 5V cua USB. Mo Bao cao kha thi de xem nguon.\r\n");
  t_swap = HAL_GetTick();

  while (1)
  {
    int btn = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13);       /* B1: nhấn = 0 */
    int mm;
    if (!btn && last_btn)
    {
      running = !running;
      printf(running ? "Servo: chay\r\n" : "Servo: tam dung\r\n");
    }
    last_btn = btn;
    if (running && HAL_GetTick() - t_swap >= 1500)
    {
      high = !high;
      servos_set(high ? 2500 : 500);
      t_swap = HAL_GetTick();
      printf("Servo -> %s\r\n", high ? "180 do" : "0 do");
    }
    mm = sr04_read_mm();
    if (mm >= 0) snprintf(l0, sizeof l0, "D:%d.%dcm", mm / 10, mm % 10);
    else snprintf(l0, sizeof l0, "D: khong co vat");
    snprintf(l1, sizeof l1, "Servo:%s %s", high ? "180" : "0", running ? "" : "(dung)");
    lcd_print_at(0, l0);
    lcd_print_at(1, l1);
    HAL_Delay(100);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  HAL_GPIO_WritePin(TRIG_PORT, TRIG_PIN, GPIO_PIN_RESET);
  g.Pin = TRIG_PIN;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(TRIG_PORT, &g);
  g.Pin = ECHO_PIN;
  g.Mode = GPIO_MODE_INPUT;
  HAL_GPIO_Init(ECHO_PORT, &g);
  g.Pin = GPIO_PIN_13;
  HAL_GPIO_Init(GPIOC, &g);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

static void MX_TIM1_Init(void)
{
  TIM_OC_InitTypeDef oc = {0};
  htim1.Instance = TIM1;
  htim1.Init.Prescaler = 15;                      /* 16 MHz / 16 = 1 MHz */
  htim1.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim1.Init.Period = 19999;                      /* 50 Hz */
  htim1.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  if (HAL_TIM_PWM_Init(&htim1) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 500;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  if (HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_2) != HAL_OK) Error_Handler();
  if (HAL_TIM_PWM_ConfigChannel(&htim1, &oc, TIM_CHANNEL_4) != HAL_OK) Error_Handler();
  HAL_TIM_MspPostInit(&htim1);
  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_2);
  HAL_TIM_PWM_Start(&htim1, TIM_CHANNEL_4);
}

static void MX_TIM2_Init(void)
{
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 15;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 0xFFFF;
  if (HAL_TIM_Base_Init(&htim2) != HAL_OK) Error_Handler();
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
