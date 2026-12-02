/**
  ******************************************************************************
  * 14_p2a_env_light — Blue Pill STM32F103C8T6 · STM32 HAL (P2a, chuyển sang F103 ở M1 - PROJECT_SPEC 36.4)
  *
  *  - I2C1 (PB6 SCL / PB7 SDA, chân mặc định của F103):
  *      BME280 @0x76: đọc chip id + hiệu chỉnh, mỗi giây đo một lần ở forced mode (oversampling x1)
  *      BH1750 @0x23: đo liên tục độ phân giải cao (120 ms)
  *  - In: T=25.00C H=50.0% P=1013.25hPa L=100lx
  *  - LED PC13 (kích mức thấp) sáng khi tối (lux < 50); còi PA2 (TIM2_CH3, không remap) 2 kHz khi > 35 °C
  *  - Serial USART1 PA9/PA10 (Blue Pill không có ST-LINK VCP); chạy HSI 8 MHz
  *  Công thức bù lấy nguyên từ datasheet BME280 (mục 4.2.3, bản số nguyên 32/64 bit).
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

#define BME280_ADDR (0x76 << 1)
#define BH1750_ADDR (0x23 << 1)

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart1;

static uint16_t dig_T1, dig_P1;
static int16_t dig_T2, dig_T3, dig_P2, dig_P3, dig_P4, dig_P5, dig_P6, dig_P7, dig_P8, dig_P9, dig_H2, dig_H4, dig_H5;
static uint8_t dig_H1, dig_H3;
static int8_t dig_H6;
static int32_t t_fine;

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART1_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart1, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* ---- BME280 ---------------------------------------------------------------- */
static HAL_StatusTypeDef bme_write(uint8_t reg, uint8_t v)
{
  return HAL_I2C_Mem_Write(&hi2c1, BME280_ADDR, reg, I2C_MEMADD_SIZE_8BIT, &v, 1, 100);
}

static HAL_StatusTypeDef bme_read(uint8_t reg, uint8_t *buf, uint16_t n)
{
  return HAL_I2C_Mem_Read(&hi2c1, BME280_ADDR, reg, I2C_MEMADD_SIZE_8BIT, buf, n, 100);
}

static int bme_init(void)
{
  uint8_t id = 0, c[26], h[7];
  if (bme_read(0xD0, &id, 1) != HAL_OK) { printf("BME280: khong tra loi (NACK) o 0x%02X\r\n", BME280_ADDR >> 1); return 0; }
  if (id != 0x60) { printf("BME280: chip id 0x%02X (can 0x60)\r\n", id); return 0; }
  bme_read(0x88, c, 26);
  bme_read(0xE1, h, 7);
  dig_T1 = (uint16_t)(c[1] << 8 | c[0]); dig_T2 = (int16_t)(c[3] << 8 | c[2]); dig_T3 = (int16_t)(c[5] << 8 | c[4]);
  dig_P1 = (uint16_t)(c[7] << 8 | c[6]); dig_P2 = (int16_t)(c[9] << 8 | c[8]); dig_P3 = (int16_t)(c[11] << 8 | c[10]);
  dig_P4 = (int16_t)(c[13] << 8 | c[12]); dig_P5 = (int16_t)(c[15] << 8 | c[14]); dig_P6 = (int16_t)(c[17] << 8 | c[16]);
  dig_P7 = (int16_t)(c[19] << 8 | c[18]); dig_P8 = (int16_t)(c[21] << 8 | c[20]); dig_P9 = (int16_t)(c[23] << 8 | c[22]);
  dig_H1 = c[25];
  dig_H2 = (int16_t)(h[1] << 8 | h[0]); dig_H3 = h[2];
  dig_H4 = (int16_t)((h[3] << 4) | (h[4] & 0x0F)); dig_H5 = (int16_t)((h[5] << 4) | (h[4] >> 4)); dig_H6 = (int8_t)h[6];
  printf("BME280 OK (chip id 0x60)\r\n");
  return 1;
}

static int32_t comp_T(int32_t adc_T)
{
  int32_t var1 = ((((adc_T >> 3) - ((int32_t)dig_T1 << 1))) * (int32_t)dig_T2) >> 11;
  int32_t var2 = (((((adc_T >> 4) - (int32_t)dig_T1) * ((adc_T >> 4) - (int32_t)dig_T1)) >> 12) * (int32_t)dig_T3) >> 14;
  t_fine = var1 + var2;
  return (t_fine * 5 + 128) >> 8;                       /* 0,01 °C */
}

static uint32_t comp_P(int32_t adc_P)
{
  int64_t var1 = (int64_t)t_fine - 128000, var2, p;
  var2 = var1 * var1 * (int64_t)dig_P6;
  var2 = var2 + ((var1 * (int64_t)dig_P5) << 17);
  var2 = var2 + (((int64_t)dig_P4) << 35);
  var1 = ((var1 * var1 * (int64_t)dig_P3) >> 8) + ((var1 * (int64_t)dig_P2) << 12);
  var1 = (((((int64_t)1) << 47) + var1) * (int64_t)dig_P1) >> 33;
  if (var1 == 0) return 0;
  p = 1048576 - adc_P;
  p = (((p << 31) - var2) * 3125) / var1;
  var1 = (((int64_t)dig_P9) * (p >> 13) * (p >> 13)) >> 25;
  var2 = (((int64_t)dig_P8) * p) >> 19;
  p = ((p + var1 + var2) >> 8) + (((int64_t)dig_P7) << 4);
  return (uint32_t)p;                                   /* Pa × 256 */
}

static uint32_t comp_H(int32_t adc_H)
{
  int32_t v = t_fine - (int32_t)76800;
  v = (((((adc_H << 14) - (((int32_t)dig_H4) << 20) - (((int32_t)dig_H5) * v)) + (int32_t)16384) >> 15)
       * (((((((v * (int32_t)dig_H6) >> 10) * (((v * (int32_t)dig_H3) >> 11) + (int32_t)32768)) >> 10)
            + (int32_t)2097152) * (int32_t)dig_H2 + 8192) >> 14));
  v = v - (((((v >> 15) * (v >> 15)) >> 7) * (int32_t)dig_H1) >> 4);
  v = v < 0 ? 0 : v;
  v = v > 419430400 ? 419430400 : v;
  return (uint32_t)(v >> 12);                           /* %RH × 1024 */
}

/* Forced mode: ghi ctrl_hum rồi ctrl_meas (osrs x1, mode 01), chờ status.measuring = 0 */
static int bme_measure(int32_t *t100, uint32_t *p_pa, uint32_t *h1024)
{
  uint8_t st = 0, d[8];
  uint32_t t0 = HAL_GetTick();
  bme_write(0xF2, 0x01);
  bme_write(0xF4, 0x25);
  HAL_Delay(1);
  do {
    if (bme_read(0xF3, &st, 1) != HAL_OK) return 0;
  } while ((st & 0x08) && HAL_GetTick() - t0 < 100);
  if (bme_read(0xF7, d, 8) != HAL_OK) return 0;
  *t100 = comp_T((int32_t)(((uint32_t)d[3] << 12) | ((uint32_t)d[4] << 4) | (d[5] >> 4)));
  *p_pa = comp_P((int32_t)(((uint32_t)d[0] << 12) | ((uint32_t)d[1] << 4) | (d[2] >> 4))) / 256u;
  *h1024 = comp_H((int32_t)(((uint32_t)d[6] << 8) | d[7]));
  return 1;
}

/* ---- BH1750 ---------------------------------------------------------------- */
static int bh_start(void)
{
  uint8_t on = 0x01, cont_h = 0x10;
  if (HAL_I2C_Master_Transmit(&hi2c1, BH1750_ADDR, &on, 1, 100) != HAL_OK) {
    printf("BH1750: khong tra loi (NACK) o 0x%02X\r\n", BH1750_ADDR >> 1);
    return 0;
  }
  HAL_I2C_Master_Transmit(&hi2c1, BH1750_ADDR, &cont_h, 1, 100);
  HAL_Delay(180);                                       /* lần đo đầu: 120 ms (điển hình), tối đa 180 ms */
  return 1;
}

static uint32_t bh_lux(void)
{
  uint8_t b[2] = { 0, 0 };
  HAL_I2C_Master_Receive(&hi2c1, BH1750_ADDR, b, 2, 100);
  return ((uint32_t)b[0] << 8 | b[1]) * 10u / 12u;      /* lux = đếm / 1,2 */
}

int main(void)
{
  int ok_bme, ok_bh, dark = -1, hot = -1;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_USART1_UART_Init();
  printf("14_p2a_env_light: BME280 + BH1750 tren I2C1\r\n");
  ok_bme = bme_init();
  ok_bh = bh_start();

  while (1)
  {
    int32_t t100 = 0;
    uint32_t p = 0, h = 0, lux = 0;
    if (ok_bme && !bme_measure(&t100, &p, &h)) printf("BME280: loi doc\r\n");
    if (ok_bh) lux = bh_lux();
    printf("T=%ld.%02ldC H=%lu.%lu%% P=%lu.%02luhPa L=%lulx\r\n", (long)(t100 / 100), (long)((t100 < 0 ? -t100 : t100) % 100),
           (unsigned long)(h / 1024u), (unsigned long)((h % 1024u) * 10u / 1024u),
           (unsigned long)(p / 100u), (unsigned long)(p % 100u), (unsigned long)lux);
    if ((lux < 50u) != dark) {
      dark = lux < 50u;
      HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, dark ? GPIO_PIN_RESET : GPIO_PIN_SET);   /* kích mức thấp */
      printf(dark ? "TROI TOI -> BAT DEN\r\n" : "TROI SANG -> TAT DEN\r\n");
    }
    if ((t100 > 3500) != hot) {
      hot = t100 > 3500;
      __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_3, hot ? 250u : 0u);
      printf(hot ? "NONG > 35C -> COI\r\n" : "NHIET DO BINH THUONG\r\n");
    }
    HAL_Delay(1000);
  }
}

void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim)
{
  GPIO_InitTypeDef g = {0};
  if (htim->Instance == TIM2) {
    g.Pin = GPIO_PIN_2; g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &g);                      /* F1: không có số AF, TIM2_CH3 mặc định ở PA2 */
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_SET);       /* LED tắt */
  g.Pin = GPIO_PIN_13; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOC, &g);
  /* PB6/PB7 = I2C1 (F1: AF open-drain, không số AF) */
  g.Pin = GPIO_PIN_6 | GPIO_PIN_7; g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOB, &g);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.OwnAddress1 = 0;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
  hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
  hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

/* TIM2: HSI 8 MHz, PSC 7 -> 1 MHz; 500 -> 2 kHz cho còi */
static void MX_TIM2_Init(void)
{
  TIM_OC_InitTypeDef oc = {0};
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 7;
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 499;
  htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
  if (HAL_TIM_PWM_Init(&htim2) != HAL_OK) Error_Handler();
  oc.OCMode = TIM_OCMODE_PWM1;
  oc.Pulse = 0;
  oc.OCPolarity = TIM_OCPOLARITY_HIGH;
  if (HAL_TIM_PWM_ConfigChannel(&htim2, &oc, TIM_CHANNEL_3) != HAL_OK) Error_Handler();
  HAL_TIM_MspPostInit(&htim2);
  HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_3);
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
  if (HAL_UART_Init(&huart1) != HAL_OK) Error_Handler();
}

void Error_Handler(void)
{
  __disable_irq();
  while (1) {}
}
