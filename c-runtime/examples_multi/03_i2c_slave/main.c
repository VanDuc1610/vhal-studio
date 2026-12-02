/* multi/03_i2c_slave — board "main": NUCLEO-F446RE làm I2C master (G3, PROJECT_SPEC 25.3)
 *
 * Dây giữa hai board (system.json → links):
 *   w1  main PB9 (I2C1 SDA) ↔ esp32_1 GPIO21 (SDA)
 *   w2  main PB8 (I2C1 SCL) ↔ esp32_1 GPIO22 (SCL)
 *   w3  GND ↔ GND
 *
 * Trên cùng bus I2C1: LCD 1602 của main (@0x27, linh kiện local) và ESP32 làm slave @0x42.
 * Mỗi 200 ms main đọc 2 byte từ 0x42 (giá trị biến trở của ESP32, 0..4095) và hiện lên LCD.
 * Nhấn nút USER (PC13) → main ghi lệnh 0x01 tới 0x42 → ESP32 đảo LED. Serial Monitor: USART2.
 */
#include <stdio.h>
#include <string.h>
#include "stm32f4xx_hal.h"

#define SLAVE_ADDR 0x42

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

static volatile int btn_pressed;
void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
    if (pin == GPIO_PIN_13) btn_pressed = 1;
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
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_8 | GPIO_PIN_9;                   /* I2C1 SCL/SDA (AF4, open-drain) */
    g.Mode = GPIO_MODE_AF_OD; g.Pull = GPIO_PULLUP; g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    g.Alternate = GPIO_AF4_I2C1;
    HAL_GPIO_Init(GPIOB, &g);
    g.Pin = GPIO_PIN_13; g.Mode = GPIO_MODE_IT_FALLING; g.Pull = GPIO_NOPULL; g.Alternate = 0;
    HAL_GPIO_Init(GPIOC, &g);                          /* nút USER */
    HAL_NVIC_SetPriority(EXTI15_10_IRQn, 2, 0);
    HAL_NVIC_EnableIRQ(EXTI15_10_IRQn);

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
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    HAL_I2C_Init(&hi2c1);

    lcd_init();
    lcd_print(0, "I2C master F446");
    printf("main (F446): I2C1 PB8/PB9 -> LCD @0x27 + ESP32 slave @0x42\r\n");

    int last = -1, err_shown = 0, cmds = 0;
    uint32_t next = HAL_GetTick();
    for (;;) {
        if ((int32_t)(HAL_GetTick() - next) >= 0) {
            uint8_t b[2];
            next += 200;
            if (HAL_I2C_Master_Receive(&hi2c1, SLAVE_ADDR << 1, b, 2, 20) == HAL_OK) {
                int v = (b[0] << 8) | b[1];
                err_shown = 0;
                if (v != last) {
                    char line[17];
                    last = v;
                    snprintf(line, sizeof line, "POT: %4d", v);
                    lcd_print(1, line);
                    printf("doc 0x42: %d\r\n", v);
                }
            } else if (!err_shown) {
                err_shown = 1;
                last = -1;
                lcd_print(1, "Slave 0x42 loi");
                printf("I2C loi: 0x42 khong tra loi (NACK)\r\n");
            }
        }
        if (btn_pressed) {
            uint8_t cmd = 0x01;
            btn_pressed = 0;
            if (HAL_I2C_Master_Transmit(&hi2c1, SLAVE_ADDR << 1, &cmd, 1, 20) == HAL_OK)
                printf("gui lenh LED %d\r\n", ++cmds);
            else
                printf("I2C loi khi gui lenh\r\n");
        }
        HAL_Delay(10);
    }
}
