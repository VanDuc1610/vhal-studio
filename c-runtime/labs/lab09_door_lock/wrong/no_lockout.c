/**
  * Lab 09 — Khóa cửa mật mã (NUCLEO-F446RE / F411RE · STM32 HAL). Bài sai: không khóa sau 3 lần sai.
  *
  *  Bàn phím 4x4: hàng PB0 PB1 PB2 PB10 (ra), cột PC0..PC3 (vào, kéo lên)
  *  Động cơ bước 28BYJ-48 + ULN2003: PB12..PB15 (half-step, 1024 nửa bước = 90°)
  *  74HC595: DS PA7, SHCP PA6, STCP PC4 · Encoder: CLK PA0 (EXTI0, cạnh xuống), DT PA1 · Log USART2
  */
#include "main.h"
#include <stdio.h>
#include <string.h>

UART_HandleTypeDef huart2;

#define CODE        "1234"
#define OPEN_STEPS  1024

static const uint16_t ROW[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_10 };      /* GPIOB */
static const uint16_t COL[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_3 };       /* GPIOC */
static const char KEYS[4][4] = { {'1','2','3','A'}, {'4','5','6','B'}, {'7','8','9','C'}, {'*','0','#','D'} };
static const uint16_t COIL[4] = { GPIO_PIN_12, GPIO_PIN_13, GPIO_PIN_14, GPIO_PIN_15 };  /* GPIOB */
static const uint8_t HALF[8] = { 0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9 };

static volatile int g_open_s = 3;      /* thời gian mở 1..9 s, encoder chỉnh */
static int g_phase;

static void MX_GPIO_Init(void);
static void MX_USART2_UART_Init(void);
void Error_Handler(void);

int __io_putchar(int ch)
{
  HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY);
  return ch;
}

void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin != GPIO_PIN_0) return;
  /* BEGIN SOLUTION: encoder: CLK xuống mà DT còn 1 = thuận chiều -> tăng, ngược lại giảm; giữ trong 1..9 */
  if (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_1) == GPIO_PIN_SET) { if (g_open_s < 9) g_open_s++; }
  else if (g_open_s > 1) g_open_s--;
  /* END SOLUTION */
}

static char keypad_scan(void)
{
  char k = 0;
  /* BEGIN SOLUTION: quét bàn phím: kéo từng hàng xuống 0, cột nào đọc 0 là phím đó */
  for (int r = 0; r < 4 && !k; r++) {
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_RESET);
    for (int c = 0; c < 4; c++)
      if (HAL_GPIO_ReadPin(GPIOC, COL[c]) == GPIO_PIN_RESET) { k = KEYS[r][c]; break; }
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_SET);
  }
  /* END SOLUTION */
  return k;
}

static void sr595(uint8_t v)
{
  for (int i = 7; i >= 0; i--) {
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, (v >> i) & 1 ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_6, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_6, GPIO_PIN_RESET);
  }
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_4, GPIO_PIN_SET);
  HAL_GPIO_WritePin(GPIOC, GPIO_PIN_4, GPIO_PIN_RESET);
}

/* Quay n nửa bước (âm = ngược), 2 ms / nửa bước; xong thì tắt cuộn */
static void stepper_move(int n)
{
  /* BEGIN SOLUTION: half-step theo bảng HALF, chiều theo dấu n; chờ 2 ms rồi tắt cuộn */
  int dir = n > 0 ? 1 : -1;
  for (int i = 0; i < (n > 0 ? n : -n); i++) {
    g_phase = (g_phase + dir + 8) % 8;
    for (int k = 0; k < 4; k++)
      HAL_GPIO_WritePin(GPIOB, COIL[k], (HALF[g_phase] >> k) & 1 ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_Delay(2);
  }
  for (int k = 0; k < 4; k++) HAL_GPIO_WritePin(GPIOB, COIL[k], GPIO_PIN_RESET);
  /* END SOLUTION */
}

int main(void)
{
  char entered[8] = {0}, key_prev = 0;
  int n = 0, wrong = 0, shown = -1;
  HAL_Init();
  MX_GPIO_Init();
  MX_USART2_UART_Init();
  HAL_NVIC_SetPriority(EXTI0_IRQn, 0, 0);
  HAL_NVIC_EnableIRQ(EXTI0_IRQn);
  sr595(0);
  printf("Lab09 khoa cua: nhap ma + #\r\n");

  while (1)
  {
    char k = keypad_scan();
    if (g_open_s != shown) { shown = g_open_s; printf("T=%d\r\n", shown); }
    if (k && k != key_prev) {
      if (k >= '0' && k <= '9' && n < 4) entered[n++] = k;
      else if (k == '*') n = 0;
      else if (k == '#') {
        entered[n] = 0;
        /* BEGIN SOLUTION: đúng mã thì mở 90°, chờ g_open_s giây rồi đóng; sai thì nháy 8 LED 3 lần; sai 3 lần liền thì khóa 10 s */
        if (strcmp(entered, CODE) == 0) {
          wrong = 0;
          printf("OPEN\r\n");
          stepper_move(OPEN_STEPS);
          printf("OPENED\r\n");
          HAL_Delay((uint32_t)g_open_s * 1000u);
          printf("CLOSE\r\n");
          stepper_move(-OPEN_STEPS);
          printf("CLOSED\r\n");
        } else {
          wrong++;
          printf("SAI %d\r\n", wrong);
          for (int i = 0; i < 3; i++) { sr595(0xFF); HAL_Delay(200); sr595(0); HAL_Delay(200); }
          if (0) {                           /* SAI: quên khóa sau 3 lần sai */
            printf("KHOA 10s\r\n");
            sr595(0xFF);
            HAL_Delay(10000);
            sr595(0);
            wrong = 0;
            printf("MO KHOA\r\n");
          }
        }
        /* END SOLUTION */
        n = 0;
      }
    }
    key_prev = k;
    HAL_Delay(5);
  }
}

static void MX_GPIO_Init(void)
{
  GPIO_InitTypeDef g = {0};
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  __HAL_RCC_GPIOC_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10, GPIO_PIN_SET);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10 | GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
  g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_6 | GPIO_PIN_7;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_4;
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP;
  HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_1;
  HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_IT_FALLING;
  HAL_GPIO_Init(GPIOA, &g);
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
