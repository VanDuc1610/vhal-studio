/* multi/01_two_boards — board "main": NUCLEO-F446RE, trạm nhiệt độ (G1, PROJECT_SPEC 23.7)
 *
 * Dự án có HAI board chạy song song, mỗi board có code và đấu dây riêng (system.json):
 *   - main    (thư mục gốc)  : F446 đọc DHT22 ở PA0, hiện nhiệt độ/độ ẩm lên LCD 1602 (PCF8574 @0x27, I2C1 PB8/PB9)
 *   - esp32_1 (thư mục esp32_1/): ESP32 nhấn nút thì servo quay 0° <-> 90°
 * G1 chưa có dây giữa hai board: hai board không nói chuyện với nhau (UART giữa board là G2).
 * Serial (USART2) in số đo mỗi giây.
 */
#include <stdio.h>
#include "stm32f4xx_hal.h"

static I2C_HandleTypeDef hi2c1;
static TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

/* Đếm µs bằng TIM2 (1 MHz) để đọc DHT22 */
static int wait_level(GPIO_PinState level, uint16_t timeout_us)
{
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0) != level)
        if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
    return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

static int read_dht22(int *t10, int *h10)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &g);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_RESET);
    HAL_Delay(2);                                   /* xung bắt đầu >= 1 ms */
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
    *h10 = (b[0] << 8) | b[1];
    *t10 = ((b[2] & 0x7F) << 8) | b[3];
    if (b[2] & 0x80) *t10 = -*t10;
    return 1;
}

/* LCD 1602 qua PCF8574: P0=RS, P2=EN, P3=đèn nền, P4..P7=D4..D7 */
static void lcd_raw(uint8_t *b, int n) { HAL_I2C_Master_Transmit(&hi2c1, 0x27 << 1, b, n, 100); }
static void lcd_send(uint8_t v, uint8_t rs)
{
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t s[4] = { (uint8_t)(hi | 0x04), hi, (uint8_t)(lo | 0x04), lo };
    lcd_raw(s, 4);
}
static void lcd_nibble(uint8_t n)
{
    uint8_t b[2] = { (uint8_t)((n << 4) | 0x0C), (uint8_t)((n << 4) | 0x08) };
    lcd_raw(b, 2);
}
static void lcd_init(void)
{
    HAL_Delay(20);
    lcd_nibble(0x3); HAL_Delay(5); lcd_nibble(0x3); HAL_Delay(1); lcd_nibble(0x3); lcd_nibble(0x2);
    lcd_send(0x28, 0); lcd_send(0x0C, 0); lcd_send(0x06, 0);
    lcd_send(0x01, 0); HAL_Delay(2);
}
static void lcd_print(int row, const char *s)
{
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

int main(void)
{
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();

    /* Khởi tạo ĐỦ trường như CubeMX: HAL thật (Firmware thật / Renode) coi AddressingMode = 0 là địa chỉ 10 bit
     * nên LCD @0x27 không bao giờ nhận được; Mô phỏng nhanh bỏ qua trường này. */
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    HAL_UART_Init(&huart2);
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    HAL_I2C_Init(&hi2c1);
    htim2.Instance = TIM2; htim2.Init.Prescaler = 15;     /* HSI 16 MHz / 16 = 1 MHz */
    htim2.Init.Period = 0xFFFFFFFF;
    HAL_TIM_Base_Init(&htim2);
    HAL_TIM_Base_Start(&htim2);

    lcd_init();
    lcd_print(0, "Tram nhiet do");
    printf("main (F446): DHT22 PA0 + LCD 1602\r\n");

    for (;;) {
        int t10, h10;
        char l0[24], l1[24];
        if (read_dht22(&t10, &h10)) {
            snprintf(l0, sizeof l0, "TEMP: %d.%d C", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
            snprintf(l1, sizeof l1, "HUM : %d.%d %%", h10 / 10, h10 % 10);
            lcd_print(0, l0);
            lcd_print(1, l1);
            printf("%s  %s\r\n", l0, l1);
        } else {
            lcd_print(1, "DHT loi");
        }
        HAL_Delay(1000);
    }
}
