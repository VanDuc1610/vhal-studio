/**
  ******************************************************************************
  * 05_lcd_dht_sr04.c — NUCLEO-F446RE / F401RE · STM32 HAL (giai đoạn E1.2)
  *
  *  - LCD 1602 qua mạch I2C PCF8574 @0x27 trên I2C1 (PB8 SCL / PB9 SDA): driver kiểu "i2c-lcd"
  *  - DHT22 trên PC10: bit-bang, delay_us bằng bộ đếm TIM2 (1 MHz)
  *  - HC-SR04: TRIG PB12, ECHO PB13 (đo độ rộng xung bằng TIM2)
  *  - Serial (USART2): in cùng nội dung với LCD
  *  Chạy ở HSI 16 MHz (không gọi SystemClock_Config) nên TIM2 PSC = 15 -> 1 tick = 1 µs.
  *  Dùng TIM2 (có trên cả F446 lẫn F401; F401 không có TIM6/TIM7).
  *  Kéo thanh DHT / khoảng cách trên board ảo để thấy LCD đổi.
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

I2C_HandleTypeDef hi2c1;
TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart2;

#define LCD_ADDR      (0x27 << 1)       /* HAL dùng địa chỉ 8 bit */
#define DHT_PORT      GPIOC
#define DHT_PIN       GPIO_PIN_10
#define TRIG_PORT     GPIOB
#define TRIG_PIN      GPIO_PIN_12
#define ECHO_PORT     GPIOB
#define ECHO_PIN      GPIO_PIN_13

static void MX_GPIO_Init(void);
static void MX_I2C1_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

/* ---- µs bằng TIM2 ------------------------------------------------------ */
static void delay_us(uint16_t us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (__HAL_TIM_GET_COUNTER(&htim2) < us) {}
}

/* Chờ chân về mức `level`, tối đa `timeout_us`; trả số µs đã chờ, hoặc -1 nếu hết giờ. */
static int wait_level(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState level, uint16_t timeout_us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (HAL_GPIO_ReadPin(port, pin) != level)
  {
    if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
  }
  return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

/* ---- LCD 1602 qua PCF8574: P0 RS, P2 EN, P3 đèn nền, P4..P7 = D4..D7 ---- */
static void lcd_send(uint8_t v, uint8_t rs)
{
  uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
  uint8_t buf[4] = { hi | 0x04, hi, lo | 0x04, lo };   /* EN lên rồi xuống: chốt dữ liệu */
  HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, buf, 4, 100);
}
static void lcd_cmd(uint8_t c)  { lcd_send(c, 0); }
static void lcd_data(uint8_t d) { lcd_send(d, 1); }

static void lcd_nibble(uint8_t n)            /* lúc khởi động LCD còn ở chế độ 8 bit */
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
  lcd_nibble(0x2);                 /* chuyển sang 4 bit */
  lcd_cmd(0x28);                   /* 4 bit, 2 dòng, font 5x8 */
  lcd_cmd(0x0C);                   /* bật hiển thị, tắt con trỏ */
  lcd_cmd(0x06);                   /* tăng địa chỉ sau mỗi ký tự */
  lcd_cmd(0x01);                   /* xóa */
  HAL_Delay(2);
  /* ký tự tự định nghĩa 0: dấu độ nhỏ (CGRAM) */
  {
    static const uint8_t deg[8] = { 0x06, 0x09, 0x09, 0x06, 0x00, 0x00, 0x00, 0x00 };
    lcd_cmd(0x40);
    for (int i = 0; i < 8; i++) lcd_data(deg[i]);
  }
}

static void lcd_print_at(uint8_t row, const char *s)
{
  lcd_cmd(row ? 0xC0 : 0x80);
  for (int i = 0; i < 16; i++) lcd_data(*s ? (uint8_t)*s++ : ' ');
}

/* ---- DHT22 ------------------------------------------------------------- */
static void dht_mode(uint32_t mode)
{
  GPIO_InitTypeDef g = {0};
  g.Pin = DHT_PIN;
  g.Mode = mode;
  g.Pull = GPIO_PULLUP;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(DHT_PORT, &g);
}

/* Trả 0 nếu đọc được (nhiệt độ x10 °C, độ ẩm x10 %), -1 nếu lỗi. */
static int dht22_read(int *t10, int *h10)
{
  uint8_t d[5] = {0};
  dht_mode(GPIO_MODE_OUTPUT_PP);
  HAL_GPIO_WritePin(DHT_PORT, DHT_PIN, GPIO_PIN_RESET);
  HAL_Delay(2);                                     /* tín hiệu bắt đầu >= 1 ms */
  HAL_GPIO_WritePin(DHT_PORT, DHT_PIN, GPIO_PIN_SET);
  dht_mode(GPIO_MODE_INPUT);                        /* nhả dây, cảm biến trả lời */
  if (wait_level(DHT_PORT, DHT_PIN, GPIO_PIN_RESET, 100) < 0) return -1;
  if (wait_level(DHT_PORT, DHT_PIN, GPIO_PIN_SET, 100) < 0) return -1;
  if (wait_level(DHT_PORT, DHT_PIN, GPIO_PIN_RESET, 100) < 0) return -1;
  for (int i = 0; i < 40; i++)
  {
    int high;
    if (wait_level(DHT_PORT, DHT_PIN, GPIO_PIN_SET, 80) < 0) return -1;
    high = wait_level(DHT_PORT, DHT_PIN, GPIO_PIN_RESET, 100);
    if (high < 0) return -1;
    d[i / 8] = (uint8_t)((d[i / 8] << 1) | (high > 40 ? 1 : 0));   /* 26 µs = 0, 70 µs = 1 */
  }
  if ((uint8_t)(d[0] + d[1] + d[2] + d[3]) != d[4]) return -1;
  *h10 = (d[0] << 8) | d[1];
  *t10 = ((d[2] & 0x7F) << 8) | d[3];
  if (d[2] & 0x80) *t10 = -*t10;
  return 0;
}

/* ---- HC-SR04: khoảng cách mm, -1 nếu không có vật ----------------------- */
static int sr04_read_mm(void)
{
  int width;
  HAL_GPIO_WritePin(TRIG_PORT, TRIG_PIN, GPIO_PIN_SET);
  delay_us(10);
  HAL_GPIO_WritePin(TRIG_PORT, TRIG_PIN, GPIO_PIN_RESET);
  if (wait_level(ECHO_PORT, ECHO_PIN, GPIO_PIN_SET, 2000) < 0) return -1;
  width = wait_level(ECHO_PORT, ECHO_PIN, GPIO_PIN_RESET, 30000);
  if (width < 0) return -1;                         /* > 30 ms: không có vật */
  return width * 343 / 2000;                        /* mm = µs * 0.343 / 2 */
}

int main(void)
{
  char l0[40], l1[40];
  HAL_Init();
  MX_GPIO_Init();
  MX_I2C1_Init();
  MX_TIM2_Init();
  MX_USART2_UART_Init();
  HAL_TIM_Base_Start(&htim2);
  lcd_init();
  printf("05_lcd_dht_sr04: DHT22 PC10, HC-SR04 PB12/PB13, LCD 0x27\r\n");

  while (1)
  {
    int t10, h10, mm = sr04_read_mm();
    if (dht22_read(&t10, &h10) == 0)
    {
      /* "T:30.5°C H:65%": ký tự 0 (CGRAM, dấu độ) không đặt được giữa chuỗi C -> in từng phần */
      int len = snprintf(l0, sizeof l0, "T:%d.%d", t10 / 10, (t10 < 0 ? -t10 : t10) % 10), col;
      lcd_cmd(0x80);
      for (col = 0; col < len; col++) lcd_data((uint8_t)l0[col]);
      lcd_data(0x00);
      col++;
      len = snprintf(l0, sizeof l0, "C H:%d%%", (h10 + 5) / 10);
      for (int i = 0; i < len && col < 16; i++, col++) lcd_data((uint8_t)l0[i]);
      for (; col < 16; col++) lcd_data(' ');
      printf("T=%d.%dC H=%d%% ", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, (h10 + 5) / 10);
    }
    else
    {
      lcd_print_at(0, "DHT loi");
      printf("DHT loi ");
    }
    if (mm >= 0) snprintf(l1, sizeof l1, "D:%d.%dcm", mm / 10, mm % 10);
    else snprintf(l1, sizeof l1, "D: khong co vat");
    lcd_print_at(1, l1);
    printf("%s\r\n", l1);
    HAL_Delay(500);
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
  dht_mode(GPIO_MODE_INPUT);
}

static void MX_I2C1_Init(void)
{
  hi2c1.Instance = I2C1;
  hi2c1.Init.ClockSpeed = 100000;
  hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
  hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
  if (HAL_I2C_Init(&hi2c1) != HAL_OK) Error_Handler();
}

static void MX_TIM2_Init(void)
{
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 15;                      /* 16 MHz / 16 = 1 MHz */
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
