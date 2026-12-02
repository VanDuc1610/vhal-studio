/**
  ******************************************************************************
  * 18_p3_onewire_neopixel — Blue Pill STM32F103C8T6 · STM32 HAL (P3, chuyển sang F103 ở M1 - PROJECT_SPEC 36.4)
  *
  *  - 2 cảm biến DS18B20 trên một dây 1-Wire ở PB12 (open-drain, module có điện trở kéo lên 4,7 kΩ).
  *    Bit-bang bằng TIM2 1 MHz: Search ROM tìm mọi cảm biến, xếp theo số sê-ri, Convert T 12 bit
  *    (chờ tới khi khe đọc trả 1), đọc scratchpad của từng ROM, kiểm CRC8.
  *  - Dải 8 LED WS2812 ở PB13 qua vhal_ws2812_show(): số LED sáng theo nhiệt độ cảm biến 0
  *    (20 °C -> 0 LED, mỗi 2,5 °C thêm 1 LED; 5 LED đầu xanh lá, 3 LED cuối đỏ).
  *    Renode chưa mô phỏng WS2812: dải chỉ có ở Mô phỏng nhanh.
  *  - In mỗi giây: "T0=25.00 T1=25.00 LED=2".
  *
  *  Chạy ở HSI 8 MHz (không gọi SystemClock_Config) nên TIM2 PSC = 7 -> 1 tick = 1 µs.
  *  Serial USART1 PA9/PA10. Renode: chỉ có DS18B20 (WS2812 không hỗ trợ, như P3).
  ******************************************************************************
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart1;

#define OW_PORT  GPIOB
#define OW_PIN   GPIO_PIN_12
#define NLED     8
#define MAXS     4

static void MX_GPIO_Init(void);
static void MX_TIM2_Init(void);
static void MX_USART1_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart1, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

static void delay_us(uint16_t us)
{
  __HAL_TIM_SET_COUNTER(&htim2, 0);
  while (__HAL_TIM_GET_COUNTER(&htim2) < us) {}
}

/* ---- 1-Wire: open-drain, ghi 0 = kéo dây xuống, ghi 1 = nhả (điện trở kéo lên) ---- */
static void ow_low(void)     { HAL_GPIO_WritePin(OW_PORT, OW_PIN, GPIO_PIN_RESET); }
static void ow_release(void) { HAL_GPIO_WritePin(OW_PORT, OW_PIN, GPIO_PIN_SET); }
static int ow_read_line(void) { return HAL_GPIO_ReadPin(OW_PORT, OW_PIN) == GPIO_PIN_SET; }

static int ow_reset(void)          /* 1 = có cảm biến trả presence */
{
  int presence;
  ow_low();
  delay_us(480);
  ow_release();
  delay_us(70);
  presence = !ow_read_line();
  delay_us(410);
  return presence;
}

static void ow_write_bit(int b)
{
  ow_low();
  if (b) { delay_us(6); ow_release(); delay_us(64); }
  else   { delay_us(60); ow_release(); delay_us(10); }
}

static int ow_read_bit(void)
{
  int b;
  ow_low();
  delay_us(3);
  ow_release();
  delay_us(10);
  b = ow_read_line();
  delay_us(53);
  return b;
}

static void ow_write(uint8_t v)
{
  for (int i = 0; i < 8; i++) ow_write_bit((v >> i) & 1);     /* LSB trước */
}

static uint8_t ow_read(void)
{
  uint8_t v = 0;
  for (int i = 0; i < 8; i++) v |= (uint8_t)(ow_read_bit() << i);
  return v;
}

static uint8_t crc8(const uint8_t *d, int n)
{
  uint8_t c = 0;
  while (n--)
  {
    uint8_t b = *d++;
    for (int k = 0; k < 8; k++)
    {
      uint8_t mix = (c ^ b) & 1;
      c >>= 1;
      if (mix) c ^= 0x8C;
      b >>= 1;
    }
  }
  return c;
}

/* Search ROM (thuật toán Maxim AN187): mỗi bit đọc bit + bù, rồi ghi hướng đi. */
static int ow_search_all(uint8_t roms[][8], int max)
{
  uint8_t rom[8] = {0};
  int last_disc = 0, n = 0, done = 0;
  while (!done && n < max)
  {
    int last_zero = 0;
    if (!ow_reset()) break;
    ow_write(0xF0);
    for (int bit = 1; bit <= 64; bit++)
    {
      int b = ow_read_bit(), cb = ow_read_bit(), dir;
      uint8_t *byte = &rom[(bit - 1) / 8], mask = (uint8_t)(1u << ((bit - 1) % 8));
      if (b && cb) return n;                          /* không còn ai trả lời */
      if (b != cb) dir = b;
      else
      {
        dir = bit < last_disc ? (*byte & mask) != 0 : bit == last_disc;
        if (!dir) last_zero = bit;
      }
      if (dir) *byte |= mask; else *byte &= (uint8_t)~mask;
      ow_write_bit(dir);
    }
    if (crc8(rom, 7) == rom[7]) memcpy(roms[n++], rom, 8);
    last_disc = last_zero;
    if (last_disc == 0) done = 1;
  }
  return n;
}

static void sort_by_serial(uint8_t roms[][8], int n)
{
  for (int i = 1; i < n; i++)
    for (int j = i; j > 0; j--)
    {
      int k = 6;
      while (k > 1 && roms[j][k] == roms[j - 1][k]) k--;
      if (roms[j][k] >= roms[j - 1][k]) break;
      uint8_t t[8];
      memcpy(t, roms[j], 8); memcpy(roms[j], roms[j - 1], 8); memcpy(roms[j - 1], t, 8);
    }
}

static int ds_read(const uint8_t rom[8], int16_t *raw)
{
  uint8_t sp[9];
  if (!ow_reset()) return -1;
  ow_write(0x55);                                    /* Match ROM */
  for (int i = 0; i < 8; i++) ow_write(rom[i]);
  ow_write(0xBE);                                    /* Read Scratchpad */
  for (int i = 0; i < 9; i++) sp[i] = ow_read();
  if (crc8(sp, 8) != sp[8]) return -2;
  *raw = (int16_t)(sp[0] | (sp[1] << 8));
  return 0;
}

static void show_bar(int16_t raw0)
{
  uint8_t grb[NLED * 3];
  int lit = (raw0 - 20 * 16) / 40;                   /* 2,5 °C = 40 / 16 */
  if (lit < 0) lit = 0;
  if (lit > NLED) lit = NLED;
  memset(grb, 0, sizeof grb);
  for (int i = 0; i < lit; i++)
  {
    if (i < 5) grb[3 * i] = 0xFF;                    /* G */
    else grb[3 * i + 1] = 0xFF;                      /* R */
  }
  vhal_ws2812_show(grb, NLED);                       /* dây WS2812 nhận G, R, B */
}

static void print_c(int id, int16_t raw)
{
  int32_t c100 = (int32_t)raw * 100 / 16;            /* 0,0625 °C -> 1/100 °C */
  int32_t a = c100 < 0 ? -c100 : c100;
  printf("T%d=%s%ld.%02ld ", id, c100 < 0 ? "-" : "", (long)(a / 100), (long)(a % 100));
}

int main(void)
{
  uint8_t roms[MAXS][8];
  int n;
  HAL_Init();
  MX_GPIO_Init();
  MX_TIM2_Init();
  MX_USART1_UART_Init();
  HAL_TIM_Base_Start(&htim2);
  show_bar(0);
  n = ow_search_all(roms, MAXS);
  sort_by_serial(roms, n);
  printf("18_p3_onewire_neopixel: %d DS18B20 tren PB12\r\n", n);
  for (int i = 0; i < n; i++)
  {
    printf("ROM%d=", i);
    for (int k = 0; k < 8; k++) printf("%02x", roms[i][k]);
    printf("\r\n");
  }

  while (1)
  {
    int16_t raw0 = 20 * 16;
    if (ow_reset())
    {
      ow_write(0xCC);                                /* Skip ROM: mọi cảm biến cùng chuyển đổi */
      ow_write(0x44);                                /* Convert T, 12 bit: tối đa 750 ms */
      uint32_t t0 = HAL_GetTick();
      while (!ow_read_bit() && HAL_GetTick() - t0 < 1000) {}
      for (int i = 0; i < n; i++)
      {
        int16_t raw;
        if (ds_read(roms[i], &raw) == 0)
        {
          print_c(i, raw);
          if (i == 0) raw0 = raw;
        }
        else printf("T%d=loi ", i);
      }
      show_bar(raw0);
      printf("LED=%d\r\n", (raw0 - 20 * 16) / 40 < 0 ? 0 : (raw0 - 20 * 16) / 40 > NLED ? NLED : (raw0 - 20 * 16) / 40);
    }
    else printf("khong co DS18B20 (thieu dien tro keo len?)\r\n");
    HAL_Delay(250);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOB_CLK_ENABLE();
  HAL_GPIO_WritePin(OW_PORT, OW_PIN, GPIO_PIN_SET);
  g.Pin = OW_PIN;
  g.Mode = GPIO_MODE_OUTPUT_OD;                      /* 1-Wire: open-drain, kéo lên ở module */
  g.Pull = GPIO_NOPULL;
  g.Speed = GPIO_SPEED_FREQ_HIGH;
  HAL_GPIO_Init(OW_PORT, &g);
}

static void MX_TIM2_Init(void)
{
  htim2.Instance = TIM2;
  htim2.Init.Prescaler = 7;                          /* 8 MHz / 8 = 1 MHz */
  htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
  htim2.Init.Period = 0xFFFF;
  if (HAL_TIM_Base_Init(&htim2) != HAL_OK) Error_Handler();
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
