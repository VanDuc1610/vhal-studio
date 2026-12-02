/**
  ******************************************************************************
  * 17_p2c_expanders — NUCLEO-F446RE · STM32 HAL (giai đoạn P2c, PROJECT_SPEC 34.8)
  *
  *  - I2C1 (PB8 SCL / PB9 SDA):
  *      MCP23017 @0x20: GPA0..7 = 8 nút (kích mức thấp, bật pull-up GPPU), GPB0..7 = 8 LED
  *                      ngắt khi đổi mức trên GPA -> INTA (mức thấp khi có ngắt) nối PA0 (EXTI0, cạnh xuống)
  *      PCA9685  @0x40: 50 Hz (PRE_SCALE 121, ghi khi SLEEP), servo ở CH0 và CH1
  *  - Nhấn nút n: in "BTN<n>=1", LED n sáng; nhả: "BTN<n>=0", LED tắt.
  *  - Mỗi giây hai servo đổi chỗ 1000 µs <-> 2000 µs, in "SERVO 1000 2000".
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

#define MCP_ADDR (0x20 << 1)
#define PCA_ADDR (0x40 << 1)
/* MCP23017, IOCON.BANK = 0 */
#define IODIRA 0x00
#define IODIRB 0x01
#define GPINTENA 0x04
#define INTCONA 0x08
#define IOCON 0x0A
#define GPPUA 0x0C
#define GPIOA_REG 0x12
#define OLATB 0x15
/* PCA9685 */
#define MODE1 0x00
#define LED0_ON_L 0x06
#define PRE_SCALE 0xFE

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;
static volatile int s_int;

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin == GPIO_PIN_0) s_int = 1;           /* INTA xuống thấp: có nút đổi trạng thái */
}

static HAL_StatusTypeDef wr(uint16_t dev, uint8_t reg, const uint8_t *b, uint16_t n)
{
  return HAL_I2C_Mem_Write(&hi2c1, dev, reg, I2C_MEMADD_SIZE_8BIT, (uint8_t *)b, n, 100);
}

static HAL_StatusTypeDef wr1(uint16_t dev, uint8_t reg, uint8_t v) { return wr(dev, reg, &v, 1); }

static uint8_t rd1(uint16_t dev, uint8_t reg)
{
  uint8_t v = 0;
  HAL_I2C_Mem_Read(&hi2c1, dev, reg, I2C_MEMADD_SIZE_8BIT, &v, 1, 100);
  return v;
}

/* độ rộng xung µs -> số đếm 12 bit ở PRE_SCALE 121 (chu kỳ 4096 × 122 / 25 MHz ≈ 19 988 µs) */
static void servo_us(int ch, int us)
{
  int cnt = (us * 25 + 61) / 122;
  uint8_t b[4] = { 0, 0, (uint8_t)cnt, (uint8_t)(cnt >> 8) };
  wr(PCA_ADDR, (uint8_t)(LED0_ON_L + 4 * ch), b, 4);
}

int main(void)
{
  int ok_mcp, ok_pca, swap = 0;
  uint8_t prev = 0xFF;
  uint32_t t_servo;
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_USART2_UART_Init();
  HAL_NVIC_SetPriority(EXTI0_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(EXTI0_IRQn);
  printf("17_p2c_expanders: MCP23017 (8 nut + 8 LED) + PCA9685 (2 servo)\r\n");

  ok_mcp = wr1(MCP_ADDR, IOCON, 0x00) == HAL_OK;       /* INTA đẩy-kéo, tích cực mức thấp */
  if (ok_mcp) {
    wr1(MCP_ADDR, IODIRA, 0xFF);                       /* GPA: vào */
    wr1(MCP_ADDR, GPPUA, 0xFF);                        /* pull-up 100 kΩ trong chip: nút nhả = 1 */
    wr1(MCP_ADDR, INTCONA, 0x00);                      /* ngắt khi đổi so với giá trị trước */
    wr1(MCP_ADDR, GPINTENA, 0xFF);
    wr1(MCP_ADDR, IODIRB, 0x00);                       /* GPB: ra */
    wr1(MCP_ADDR, OLATB, 0x00);
    prev = rd1(MCP_ADDR, GPIOA_REG);                   /* đọc để xóa ngắt cũ */
    printf("MCP23017 OK\r\n");
  } else {
    printf("MCP23017: khong tra loi (NACK) o 0x%02X\r\n", MCP_ADDR >> 1);
  }
  ok_pca = wr1(PCA_ADDR, MODE1, 0x10) == HAL_OK;       /* SLEEP: mới ghi được PRE_SCALE */
  if (ok_pca) {
    wr1(PCA_ADDR, PRE_SCALE, 121);                     /* 25 MHz / (4096 × 122) ≈ 50 Hz */
    wr1(PCA_ADDR, MODE1, 0x20);                        /* thức dậy, tự tăng địa chỉ (AI) */
    HAL_Delay(1);                                      /* dao động nội ổn định 500 µs */
    servo_us(0, 1000);
    servo_us(1, 2000);
    printf("PCA9685 OK\r\nSERVO 1000 2000\r\n");
  } else {
    printf("PCA9685: khong tra loi (NACK) o 0x%02X\r\n", PCA_ADDR >> 1);
  }
  t_servo = HAL_GetTick();

  while (1)
  {
    if (s_int && ok_mcp) {
      uint8_t now, ch;
      int k;
      s_int = 0;
      now = rd1(MCP_ADDR, GPIOA_REG);                  /* đọc GPIO xóa cờ ngắt, INTA lên lại */
      ch = (uint8_t)(now ^ prev);
      for (k = 0; k < 8; k++)
        if (ch & (1u << k)) printf("BTN%d=%d\r\n", k, (now >> k) & 1 ? 0 : 1);
      wr1(MCP_ADDR, OLATB, (uint8_t)~now);             /* nút nhấn (0) -> LED cùng số sáng */
      prev = now;
    }
    if (ok_pca && HAL_GetTick() - t_servo >= 1000) {
      t_servo += 1000;
      swap = !swap;
      servo_us(0, swap ? 2000 : 1000);
      servo_us(1, swap ? 1000 : 2000);
      printf("SERVO %d %d\r\n", swap ? 2000 : 1000, swap ? 1000 : 2000);
    }
    HAL_Delay(1);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_IT_FALLING; g.Pull = GPIO_PULLUP;   /* INTA */
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_8 | GPIO_PIN_9; g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP;
  g.Speed = GPIO_SPEED_FREQ_LOW; g.Alternate = GPIO_AF4_I2C1;
  HAL_GPIO_Init(GPIOB, &g);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 400000;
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
