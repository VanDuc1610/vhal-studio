/**
  ******************************************************************************
  * 15_p2b_measure — NUCLEO-F446RE · STM32 HAL (giai đoạn P2b, PROJECT_SPEC 33.5)
  *
  *  - I2C1 (PB8 SCL / PB9 SDA):
  *      ADS1115 @0x49 (ADDR -> VDD; 0x48 đã có LM75 trên nhiều bo): đo A0 so với GND, single-shot, PGA ±4,096 V
  *      INA219  @0x40: shunt 0,1 Ω, calibration 4096 -> 0,1 mA/LSB, công suất 2 mW/LSB
  *  - In mỗi giây: A0=1234mV BUS=5000mV I=0.0mA P=0mW
  *  - LED PA5 sáng khi dòng > 500 mA (quá tải)
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

#define ADS1115_ADDR (0x49 << 1)
#define INA219_ADDR  (0x40 << 1)

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

static HAL_StatusTypeDef reg16_write(uint16_t dev, uint8_t reg, uint16_t v)
{
  uint8_t b[2] = { (uint8_t)(v >> 8), (uint8_t)v };
  return HAL_I2C_Mem_Write(&hi2c1, dev, reg, I2C_MEMADD_SIZE_8BIT, b, 2, 100);
}

static HAL_StatusTypeDef reg16_read(uint16_t dev, uint8_t reg, uint16_t *v)
{
  uint8_t b[2] = { 0, 0 };
  HAL_StatusTypeDef st = HAL_I2C_Mem_Read(&hi2c1, dev, reg, I2C_MEMADD_SIZE_8BIT, b, 2, 100);
  *v = (uint16_t)((b[0] << 8) | b[1]);
  return st;
}

/* ADS1115: OS=1 (bắt đầu), MUX=100 (AIN0-GND), PGA=001 (±4,096 V), MODE=1 (single-shot), DR=100 (128 SPS) */
static int ads_read_a0_mv(int *mv)
{
  uint16_t cfg = 0, raw = 0;
  uint32_t t0 = HAL_GetTick();
  if (reg16_write(ADS1115_ADDR, 0x01, 0xC383) != HAL_OK) return 0;
  do {                                                  /* chờ OS = 1 (đo xong, khoảng 8 ms ở 128 SPS) */
    if (reg16_read(ADS1115_ADDR, 0x01, &cfg) != HAL_OK) return 0;
  } while (!(cfg & 0x8000) && HAL_GetTick() - t0 < 50);
  if (reg16_read(ADS1115_ADDR, 0x00, &raw) != HAL_OK) return 0;
  *mv = (int)(int16_t)raw / 8;                          /* 4096 mV / 32768 = 0,125 mV/LSB */
  return 1;
}

int main(void)
{
  int ok_ads, ok_ina, over = -1;
  uint16_t id = 0;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_USART2_UART_Init();
  printf("15_p2b_measure: ADS1115 + INA219 tren I2C1\r\n");
  ok_ads = reg16_read(ADS1115_ADDR, 0x01, &id) == HAL_OK;
  if (!ok_ads) printf("ADS1115: khong tra loi (NACK) o 0x%02X\r\n", ADS1115_ADDR >> 1);
  ok_ina = reg16_write(INA219_ADDR, 0x05, 4096) == HAL_OK;     /* calibration: 0,1 mA/LSB với shunt 0,1 Ω */
  if (!ok_ina) printf("INA219: khong tra loi (NACK) o 0x%02X\r\n", INA219_ADDR >> 1);

  while (1)
  {
    int a0 = 0, cur10 = 0, pw = 0, bus = 0;
    uint16_t r;
    if (ok_ads && !ads_read_a0_mv(&a0)) printf("ADS1115: loi doc\r\n");
    if (ok_ina) {
      reg16_read(INA219_ADDR, 0x02, &r); bus = (r >> 3) * 4;      /* 4 mV/LSB */
      reg16_read(INA219_ADDR, 0x04, &r); cur10 = (int16_t)r;      /* 0,1 mA/LSB */
      reg16_read(INA219_ADDR, 0x03, &r); pw = r * 2;              /* 2 mW/LSB */
    }
    printf("A0=%dmV BUS=%dmV I=%d.%dmA P=%dmW\r\n", a0, bus, cur10 / 10, (cur10 < 0 ? -cur10 : cur10) % 10, pw);
    if ((cur10 > 5000) != over) {
      over = cur10 > 5000;
      HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, over ? GPIO_PIN_SET : GPIO_PIN_RESET);
      printf(over ? "QUA TAI > 500mA -> BAT DEN\r\n" : "DONG BINH THUONG\r\n");
    }
    HAL_Delay(1000);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  g.Pin = GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP; g.Alternate = GPIO_AF4_I2C1;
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
