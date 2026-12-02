/* multi/02_uart_link — board "main": NUCLEO-F446RE, trạm nhiệt độ nối dây sang ESP32 (G2, PROJECT_SPEC 24.3)
 *
 * Dây giữa hai board (system.json → links):
 *   w1  main PA9  (USART1 TX) → esp32_1 GPIO16 (UART2 RX)
 *   w2  esp32_1 GPIO17 (UART2 TX) → main PA10 (USART1 RX)
 *   w3  GND ↔ GND (mốc chung)
 *   w4  main PB0 (ngõ ra "báo động") → esp32_1 GPIO27 (attachInterrupt)
 *
 * main đọc DHT22 ở PA0, mỗi giây gửi "T=25.0\n" qua USART1 115200 8N1; PB0 = 1 khi > 30 °C.
 * ESP32 trả "ACK n\n" → main đảo LED PA5. Serial Monitor là USART2 (printf).
 */
#include <stdio.h>
#include <string.h>
#include "stm32f4xx_hal.h"

static TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart1, huart2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

/* ---- Nhận dòng "ACK n" trên USART1 bằng ngắt, xử lý ở vòng lặp chính ---- */
static uint8_t rx_byte;
static char rx_line[32], ack_line[32];
static volatile int rx_len, ack_ready;

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1) {
        char c = (char)rx_byte;
        if (c == '\n') {
            rx_line[rx_len] = '\0';
            if (!ack_ready) { strcpy(ack_line, rx_line); ack_ready = 1; }
            rx_len = 0;
        } else if (c != '\r' && rx_len < (int)sizeof rx_line - 1) {
            rx_line[rx_len++] = c;
        }
        HAL_UART_Receive_IT(&huart1, &rx_byte, 1);
    }
}

/* ---- DHT22 ở PA0, đếm µs bằng TIM2 (1 MHz) ---- */
static int wait_level(GPIO_PinState level, uint16_t timeout_us)
{
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0) != level)
        if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
    return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

static int read_dht22(int *t10)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &g);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_RESET);
    HAL_Delay(2);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_SET);
    g.Mode = GPIO_MODE_INPUT;
    HAL_GPIO_Init(GPIOA, &g);
    if (wait_level(GPIO_PIN_RESET, 100) < 0 || wait_level(GPIO_PIN_SET, 100) < 0
        || wait_level(GPIO_PIN_RESET, 100) < 0) return 0;
    uint8_t b[5] = {0};
    for (int i = 0; i < 40; i++) {
        if (wait_level(GPIO_PIN_SET, 80) < 0) return 0;
        int high = wait_level(GPIO_PIN_RESET, 100);
        if (high < 0) return 0;
        b[i / 8] = (uint8_t)((b[i / 8] << 1) | (high > 40));
    }
    if ((uint8_t)(b[0] + b[1] + b[2] + b[3]) != b[4]) return 0;
    *t10 = ((b[2] & 0x7F) << 8) | b[3];
    if (b[2] & 0x80) *t10 = -*t10;
    return 1;
}

static void uart_init(UART_HandleTypeDef *h, USART_TypeDef *inst)
{
    h->Instance = inst;
    h->Init.BaudRate = 115200;
    h->Init.WordLength = UART_WORDLENGTH_8B;
    h->Init.StopBits = UART_STOPBITS_1;
    h->Init.Parity = UART_PARITY_NONE;
    h->Init.Mode = UART_MODE_TX_RX;
    h->Init.HwFlowCtl = UART_HWCONTROL_NONE;
    h->Init.OverSampling = UART_OVERSAMPLING_16;
    HAL_UART_Init(h);
}

int main(void)
{
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_9 | GPIO_PIN_10;                  /* USART1 TX/RX (AF7) */
    g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_PULLUP; g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    g.Alternate = GPIO_AF7_USART1;
    HAL_GPIO_Init(GPIOA, &g);
    g.Pin = GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Alternate = 0;
    HAL_GPIO_Init(GPIOA, &g);                          /* LED ACK */
    g.Pin = GPIO_PIN_0;
    HAL_GPIO_Init(GPIOB, &g);                          /* PB0 báo động → ESP32 GPIO27 */

    uart_init(&huart2, USART2);
    uart_init(&huart1, USART1);
    htim2.Instance = TIM2; htim2.Init.Prescaler = 15;     /* HSI 16 MHz / 16 = 1 MHz */
    htim2.Init.Period = 0xFFFFFFFF;
    HAL_TIM_Base_Init(&htim2);
    HAL_TIM_Base_Start(&htim2);
    HAL_UART_Receive_IT(&huart1, &rx_byte, 1);

    printf("main (F446): DHT22 PA0 -> USART1 PA9/PA10 -> ESP32\r\n");

    uint32_t next = HAL_GetTick();
    for (;;) {
        if ((int32_t)(HAL_GetTick() - next) >= 0) {
            int t10;
            next += 1000;
            if (read_dht22(&t10)) {
                char msg[24];
                int n = snprintf(msg, sizeof msg, "T=%d.%d\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
                HAL_UART_Transmit(&huart1, (uint8_t *)msg, (uint16_t)n, 100);
                HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, t10 > 300 ? GPIO_PIN_SET : GPIO_PIN_RESET);
                printf("gui %s", msg);
            } else {
                printf("DHT loi\r\n");
            }
        }
        if (ack_ready) {
            if (strncmp(ack_line, "ACK", 3) == 0) {
                HAL_GPIO_TogglePin(GPIOA, GPIO_PIN_5);
                printf("nhan %s -> LED %d\r\n", ack_line, (int)HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_5));
            }
            ack_ready = 0;
        }
        HAL_Delay(10);
    }
}
