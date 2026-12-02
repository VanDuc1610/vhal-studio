/* 06_pet_feeder — máy cho thú cưng ăn (NUCLEO-L476RG, dự án STM32CubeIDE).
 * Cân thức ăn HX711 #1: SCK PC0 / DT PC1; cân nước HX711 #2: SCK PC2 / DT PC3.
 * DS3231 @0x68 + LCD 1602 @0x27 trên I2C1 (PB6 SCL / PB7 SDA). Servo cửa xả: PA0 = TIM2_CH1 (50 Hz).
 * Bơm nước: PA1. Nút B1 (PC13): trừ bì cả hai cân. Log mỗi giây qua USART1 (PA9/PA10).
 * Mỗi 10 giây (theo DS3231): thức ăn < 100 g thì mở cửa xả tới khi đủ; nước < 100 g thì bơm tới khi đủ. */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart1;

#define LCD_ADDR    (0x27 << 1)
#define DS3231_ADDR (0x68 << 1)
#define SCALE_FOOD  420
#define SCALE_WATER 438

void SystemClock_Config(void);
static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART1_UART_Init(void);

/* USER CODE BEGIN 0 */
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

static int32_t hx711_read(uint16_t sck, uint16_t dt)
{
  uint32_t v = 0, t0 = HAL_GetTick();
  while (HAL_GPIO_ReadPin(GPIOC, dt) == GPIO_PIN_SET)
    if (HAL_GetTick() - t0 > 500) return 0;
  for (int i = 0; i < 24; i++)
  {
    HAL_GPIO_WritePin(GPIOC, sck, GPIO_PIN_SET);
    v = (v << 1) | (HAL_GPIO_ReadPin(GPIOC, dt) == GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOC, sck, GPIO_PIN_RESET);
  }
  HAL_GPIO_WritePin(GPIOC, sck, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOC, sck, GPIO_PIN_RESET);
  if (v & 0x800000) v |= 0xFF000000u;
  return (int32_t)v;
}
/* USER CODE END 0 */

int main(void)
{
  HAL_Init();
  SystemClock_Config();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_USART1_UART_Init();

  /* USER CODE BEGIN 2 */
  int32_t tare_food = 0, tare_water = 0;
  int feeding = 0, watering = 0, last_trigger = -1, last_log = -1;
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);
  __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, 1000);
  lcd_init();
  /* USER CODE END 2 */

  while (1)
  {
    /* USER CODE BEGIN 3 */
    uint8_t t[3];
    char l0[32], l1[32], msg[48];   /* lcd_line chỉ lấy 16 ký tự đầu */
    int32_t raw_f = hx711_read(GPIO_PIN_0, GPIO_PIN_1), raw_w = hx711_read(GPIO_PIN_2, GPIO_PIN_3);
    if (HAL_GPIO_ReadPin(B1_GPIO_Port, B1_Pin) == GPIO_PIN_RESET)
    {
      tare_food = raw_f;
      tare_water = raw_w;
      lcd_line(0, "Tru bi...");
      while (HAL_GPIO_ReadPin(B1_GPIO_Port, B1_Pin) == GPIO_PIN_RESET) HAL_Delay(10);
    }
    int food = (int)((raw_f - tare_food) / SCALE_FOOD), water = (int)((raw_w - tare_water) / SCALE_WATER);

    HAL_I2C_Mem_Read(&hi2c1, DS3231_ADDR, 0x00, I2C_MEMADD_SIZE_8BIT, t, 3, 100);
    int s = bcd2dec(t[0] & 0x7F), m = bcd2dec(t[1]), h = bcd2dec(t[2] & 0x3F);
    if (s % 10 == 0 && s != last_trigger)
    {
      last_trigger = s;
      if (food < 100) feeding = 1;
      if (water < 100) watering = 1;
    }
    if (feeding && food >= 100) feeding = 0;
    if (watering && water >= 100) watering = 0;
    __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, feeding ? 1500 : 1000);
    HAL_GPIO_WritePin(PUMP_GPIO_Port, PUMP_Pin, watering ? GPIO_PIN_SET : GPIO_PIN_RESET);

    snprintf(l0, sizeof l0, "%02d:%02d:%02d F:%4d", h, m, s, food);
    snprintf(l1, sizeof l1, "PMP:%s  W:%4d", watering ? "ON " : "OFF", water);
    lcd_line(0, l0);
    lcd_line(1, l1);
    if (s != last_log)
    {
      last_log = s;
      snprintf(msg, sizeof msg, "%02d:%02d:%02d F:%d,W:%d\r\n", h, m, s, food, water);
      HAL_UART_Transmit(&huart1, (uint8_t *)msg, (uint16_t)strlen(msg), 100);
    }
    HAL_Delay(100);
    /* USER CODE END 3 */
  }
}

void SystemClock_Config(void)
{
  RCC_OscInitTypeDef RCC_OscInitStruct = {0};
  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};
  if (HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1) != HAL_OK) Error_Handler();
  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_MSI;
  RCC_OscInitStruct.MSIState = RCC_MSI_ON;
  RCC_OscInitStruct.MSICalibrationValue = 0;
  RCC_OscInitStruct.MSIClockRange = RCC_MSIRANGE_6;
  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_MSI;
  RCC_OscInitStruct.PLL.PLLM = 1;
  RCC_OscInitStruct.PLL.PLLN = 40;
  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV7;
  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;
  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV2;
  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) Error_Handler();
  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV1;
  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_4) != HAL_OK) Error_Handler();
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.Timing = 0x10D19CE4;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.OwnAddress2 = 0;
  hi2c1.Init.OwnAddress2Masks = I2C_OA2_NOMASK;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
  if (HAL_I2CEx_ConfigAnalogFilter(&hi2c1, I2C_ANALOGFILTER_ENABLE) != HAL_OK) Error_Handler();
  if (HAL_I2CEx_ConfigDigitalFilter(&hi2c1, 0) != HAL_OK) Error_Handler();
}

static void MX_TIM2_Init(void)
{
  TIM_OC_InitTypeDef sConfigOC = {0};
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 79;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 19999;
  htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  htim2.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;
  if (HAL_TIM_PWM_Init(&htim2) != HAL_OK) Error_Handler();
  sConfigOC.OCMode = TIM_OCMODE_PWM1;
  sConfigOC.Pulse = 1000;
  sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;
  sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;
  if (HAL_TIM_PWM_ConfigChannel(&htim2, &sConfigOC, TIM_CHANNEL_1) != HAL_OK) Error_Handler();
}

static void MX_USART1_UART_Init(void)
{
  huart1.Instance = USART1;
  huart1.Init.BaudRate = 115200;
  huart1.Init.WordLength = UART_WORDLENGTH_8B;
  huart1.Init.StopBits = UART_STOPBITS_1;
  huart1.Init.Parity = UART_PARITY_NONE;
  huart1.Init.Mode = UART_MODE_TX_RX;
  huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
  huart1.Init.OverSampling = UART_OVERSAMPLING_16;
  huart1.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;
  huart1.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;
  if (HAL_UART_Init(&huart1) != HAL_OK) Error_Handler();
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef GPIO_InitStruct = {0};
  __HAL_RCC_GPIOC_CLK_ENABLE();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();

  GPIO_InitStruct.Pin = GPIO_PIN_9 | GPIO_PIN_10;                /* USART1 */
  GPIO_InitStruct.Mode = GPIO_MODE_AF_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
  GPIO_InitStruct.Alternate = GPIO_AF7_USART1;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = GPIO_PIN_0;                              /* servo TIM2_CH1 */
  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
  GPIO_InitStruct.Alternate = GPIO_AF1_TIM2;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = GPIO_PIN_6 | GPIO_PIN_7;                 /* I2C1 */
  GPIO_InitStruct.Mode = GPIO_MODE_AF_OD;
  GPIO_InitStruct.Alternate = GPIO_AF4_I2C1;
  HAL_GPIO_Init(GPIOB, &GPIO_InitStruct);

  HAL_GPIO_WritePin(GPIOA, PUMP_Pin, GPIO_PIN_RESET);           /* bơm */
  GPIO_InitStruct.Pin = PUMP_Pin;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Alternate = 0;
  HAL_GPIO_Init(GPIOA, &GPIO_InitStruct);

  GPIO_InitStruct.Pin = B1_Pin;                                  /* B1 */
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  GPIO_InitStruct.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(B1_GPIO_Port, &GPIO_InitStruct);

  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_0 | GPIO_PIN_2, GPIO_PIN_RESET);   /* HX711 SCK */
  GPIO_InitStruct.Pin = GPIO_PIN_0 | GPIO_PIN_2;
  GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
  GPIO_InitStruct.Pull = GPIO_NOPULL;
  HAL_GPIO_Init(GPIOC, &GPIO_InitStruct);
  GPIO_InitStruct.Pin = GPIO_PIN_1 | GPIO_PIN_3;                 /* HX711 DT */
  GPIO_InitStruct.Mode = GPIO_MODE_INPUT;
  HAL_GPIO_Init(GPIOC, &GPIO_InitStruct);
}

void Error_Handler(void)
{
  __disable_irq();
  while (1)
  {
  }
}
