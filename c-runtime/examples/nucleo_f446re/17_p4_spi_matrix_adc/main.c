/**
  ******************************************************************************
  * 17_p4_spi_matrix_adc — NUCLEO-F446RE · STM32 HAL (giai đoạn P4.0, PROJECT_SPEC 42.6)
  *
  *  - SPI1 master, mode 0, MSB trước: SCK PA5, MISO PA6, MOSI PA7. Chạy ở HSI 16 MHz,
  *    prescaler 16 -> SCK 1 MHz (MCP3008 ở 3,3 V chịu tối đa ≈ 1,94 MHz).
  *  - MCP3008 (CS PB5, Vref 3,3 V): đọc kênh 0 và kênh 1 mỗi 100 ms, khung 3 byte
  *    0x01, 0x80 | ch << 4, 0x00 -> giá trị = ((r[1] & 3) << 8) | r[2].
  *  - MAX7219 (CS PB6, 1 module 8×8): thanh mức k = code0 × 9 / 1024 cột sáng từ trái, mọi hàng;
  *    độ sáng = code1 >> 6 (0..15).
  *  - In khi kênh 0 đổi: "CH0=512 (1.65V)".
  *
  *  CS do firmware kéo bằng GPIO: thấp = chọn chip. MAX7219 chốt 16 bit ở cạnh lên CS.
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>

SPI_HandleTypeDef hspi1;
UART_HandleTypeDef huart2;

#define CS_PORT     GPIOB
#define CS_MAX7219  GPIO_PIN_6
#define CS_MCP3008  GPIO_PIN_5
#define VREF_MV     3300

static void MX_GPIO_Init(void);
static void MX_SPI1_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* ---- MAX7219: một từ 16 bit = địa chỉ thanh ghi + dữ liệu ---- */
static void max7219_write(uint8_t reg, uint8_t val)
{
  uint8_t b[2] = { reg, val };
  HAL_GPIO_WritePin(CS_PORT, CS_MAX7219, GPIO_PIN_RESET);
  HAL_SPI_Transmit(&hspi1, b, 2, 10);
  HAL_GPIO_WritePin(CS_PORT, CS_MAX7219, GPIO_PIN_SET);   /* cạnh lên: chốt */
}

static void max7219_init(void)
{
  max7219_write(0x0F, 0x00);                           /* display test tắt */
  max7219_write(0x0B, 0x07);                           /* scan limit: 8 hàng */
  max7219_write(0x09, 0x00);                           /* không giải mã Code B */
  max7219_write(0x0A, 0x00);                           /* độ sáng thấp nhất */
  for (uint8_t r = 1; r <= 8; r++) max7219_write(r, 0x00);
  max7219_write(0x0C, 0x01);                           /* thoát shutdown */
}

/* ---- MCP3008: đơn cực, kênh ch ---- */
static uint16_t mcp3008_read(uint8_t ch)
{
  uint8_t tx[3] = { 0x01, (uint8_t)(0x80 | (ch << 4)), 0x00 };
  uint8_t rx[3] = { 0 };
  HAL_GPIO_WritePin(CS_PORT, CS_MCP3008, GPIO_PIN_RESET);
  HAL_SPI_TransmitReceive(&hspi1, tx, rx, 3, 10);
  HAL_GPIO_WritePin(CS_PORT, CS_MCP3008, GPIO_PIN_SET);
  return (uint16_t)(((rx[1] & 0x03) << 8) | rx[2]);
}

int main(void)
{
  int last0 = -1, last_k = -1, last_i = -1;
  HAL_Init();
  MX_GPIO_Init();
  MX_SPI1_Init();
  MX_USART2_UART_Init();
  max7219_init();
  printf("17_p4_spi_matrix_adc: MAX7219 CS PB6, MCP3008 CS PB5 tren SPI1\r\n");

  while (1)
  {
    uint16_t c0 = mcp3008_read(0);
    uint16_t c1 = mcp3008_read(1);
    int k = (int)((c0 * 9u) / 1024u);                  /* 0..8 cột */
    int inten = c1 >> 6;                               /* 0..15 */
    if (k != last_k)
    {
      uint8_t row = (uint8_t)((0xFF00u >> k) & 0xFF);  /* bit D7 = cột trái */
      for (uint8_t r = 1; r <= 8; r++) max7219_write(r, row);
      last_k = k;
    }
    if (inten != last_i)
    {
      max7219_write(0x0A, (uint8_t)inten);
      last_i = inten;
    }
    if (c0 != last0)
    {
      uint32_t mv = (uint32_t)c0 * VREF_MV / 1024u;
      printf("CH0=%u (%lu.%02luV)\r\n", (unsigned)c0, (unsigned long)(mv / 1000), (unsigned long)(mv % 1000 / 10));
      last0 = c0;
    }
    HAL_Delay(100);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  HAL_GPIO_WritePin(CS_PORT, CS_MAX7219 | CS_MCP3008, GPIO_PIN_SET);   /* CS nghỉ ở mức cao */
  g.Pin = CS_MAX7219 | CS_MCP3008;
  g.Mode = GPIO_MODE_OUTPUT_PP;
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(CS_PORT, &g);
  g.Pin = GPIO_PIN_5 | GPIO_PIN_6 | GPIO_PIN_7;        /* SPI1 SCK/MISO/MOSI */
  g.Mode = GPIO_MODE_AF_PP;
  g.Alternate = GPIO_AF5_SPI1;
  HAL_GPIO_Init(GPIOA, &g);
}

static void MX_SPI1_Init(void)
{
  __HAL_RCC_SPI1_CLK_ENABLE();
  hspi1.Instance = SPI1;
  hspi1.Init.Mode = SPI_MODE_MASTER;
  hspi1.Init.Direction = SPI_DIRECTION_2LINES;
  hspi1.Init.DataSize = SPI_DATASIZE_8BIT;
  hspi1.Init.CLKPolarity = SPI_POLARITY_LOW;
  hspi1.Init.CLKPhase = SPI_PHASE_1EDGE;
  hspi1.Init.NSS = SPI_NSS_SOFT;
  hspi1.Init.BaudRatePrescaler = SPI_BAUDRATEPRESCALER_16;   /* 16 MHz / 16 = 1 MHz */
  hspi1.Init.FirstBit = SPI_FIRSTBIT_MSB;
  hspi1.Init.TIMode = SPI_TIMODE_DISABLE;
  hspi1.Init.CRCCalculation = SPI_CRCCALCULATION_DISABLE;
  hspi1.Init.CRCPolynomial = 10;
  if (HAL_SPI_Init(&hspi1) != HAL_OK) Error_Handler();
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
