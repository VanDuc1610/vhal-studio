/* multi/04_can_bus — board "nucleo_2": NUCLEO-L476RG trên bus CAN 500 kbit/s (G3, PROJECT_SPEC 25.3)
 *
 * Transceiver SN65HVD230 ở CAN1 TX PA12 / RX PA11. Bộ lọc danh sách 16 bit chỉ nhận id 0x100 (nhiệt độ của
 * main); vòng lặp hỏi FIFO0 (không dùng ngắt) rồi quay servo PA0 (TIM2_CH1, 50 Hz) theo nhiệt độ:
 * 20 °C -> 0°, 40 °C -> 180°. Serial Monitor: USART2.
 * Bitrate: PCLK1 4 MHz (MSI khi khởi động) / (Prescaler 1 × (1 + BS1 5 + BS2 2)) = 500 kbit/s.
 */
#include <stdio.h>
#include "stm32l4xx_hal.h"

CAN_HandleTypeDef hcan1;
UART_HandleTypeDef huart2;
TIM_HandleTypeDef htim2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

static void can_init(void)
{
    CAN_FilterTypeDef f = {0};
    hcan1.Instance = CAN1;
    hcan1.Init.Prescaler = 1;
    hcan1.Init.Mode = CAN_MODE_NORMAL;
    hcan1.Init.SyncJumpWidth = CAN_SJW_1TQ;
    hcan1.Init.TimeSeg1 = CAN_BS1_5TQ;
    hcan1.Init.TimeSeg2 = CAN_BS2_2TQ;
    hcan1.Init.TimeTriggeredMode = DISABLE;
    hcan1.Init.AutoBusOff = ENABLE;
    hcan1.Init.AutoWakeUp = DISABLE;
    hcan1.Init.AutoRetransmission = ENABLE;
    hcan1.Init.ReceiveFifoLocked = DISABLE;
    hcan1.Init.TransmitFifoPriority = DISABLE;
    HAL_CAN_Init(&hcan1);
    f.FilterBank = 0;                                    /* danh sách 16 bit: 4 id, cả 4 = 0x100 */
    f.FilterMode = CAN_FILTERMODE_IDLIST;
    f.FilterScale = CAN_FILTERSCALE_16BIT;
    f.FilterIdLow = 0x100 << 5;
    f.FilterIdHigh = 0x100 << 5;
    f.FilterMaskIdLow = 0x100 << 5;
    f.FilterMaskIdHigh = 0x100 << 5;
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation = ENABLE;
    HAL_CAN_ConfigFilter(&hcan1, &f);
    HAL_CAN_Start(&hcan1);
}

static void servo_init(void)
{
    TIM_OC_InitTypeDef oc = {0};
    htim2.Instance = TIM2;
    htim2.Init.Prescaler = 3;                            /* 4 MHz / 4 = 1 MHz */
    htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim2.Init.Period = 19999;                           /* 20 ms */
    htim2.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    HAL_TIM_PWM_Init(&htim2);
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 500;
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    HAL_TIM_PWM_ConfigChannel(&htim2, &oc, TIM_CHANNEL_1);
    HAL_TIM_PWM_Start(&htim2, TIM_CHANNEL_1);
}

int main(void)
{
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_CAN1_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_11 | GPIO_PIN_12;                   /* CAN1 RX/TX (AF9) -> SN65HVD230 */
    g.Mode = GPIO_MODE_AF_PP; g.Pull = GPIO_NOPULL; g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
    g.Alternate = GPIO_AF9_CAN1;
    HAL_GPIO_Init(GPIOA, &g);
    g.Pin = GPIO_PIN_0; g.Alternate = GPIO_AF1_TIM2;     /* servo */
    HAL_GPIO_Init(GPIOA, &g);

    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    HAL_UART_Init(&huart2);
    servo_init();
    can_init();
    printf("nucleo_2 (L476): CAN1 nhan 0x100 -> servo PA0\r\n");

    int shown = -10000;
    for (;;) {
        while (HAL_CAN_GetRxFifoFillLevel(&hcan1, CAN_RX_FIFO0) > 0) {
            CAN_RxHeaderTypeDef h;
            uint8_t d[8];
            if (HAL_CAN_GetRxMessage(&hcan1, CAN_RX_FIFO0, &h, d) != HAL_OK || h.DLC < 2) continue;
            int t10 = (int16_t)((d[0] << 8) | d[1]);
            int angle = t10 <= 200 ? 0 : t10 >= 400 ? 180 : (t10 - 200) * 180 / 200;
            __HAL_TIM_SET_COMPARE(&htim2, TIM_CHANNEL_1, 500 + angle * 2000 / 180);
            if (t10 != shown) {
                shown = t10;
                printf("nhan T=%d.%d -> servo %d do\r\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, angle);
            }
        }
        HAL_Delay(5);
    }
}
