/* multi/04_can_bus — board "main": NUCLEO-F446RE trên bus CAN 500 kbit/s (G3, PROJECT_SPEC 25.3)
 *
 * Mỗi board một transceiver SN65HVD230 (main: CAN1 TX PA12 / RX PA11). Bus: CANH ↔ CANH, CANL ↔ CANL
 * main — nucleo_2 — esp32_1, cùng dây GND.
 *
 * main đọc DHT22 ở PA0 mỗi giây, gửi nhiệt độ ×10 (int16, byte cao trước) trong khung id 0x100 mỗi 100 ms.
 * Bộ lọc chỉ nhận id 0x700 (heartbeat của ESP32) vào FIFO0, đọc trong ngắt và đếm lên Serial (USART2).
 * Bitrate: PCLK1 16 MHz (HSI) / (Prescaler 2 × (1 + BS1 13 + BS2 2)) = 500 kbit/s.
 */
#include <stdio.h>
#include <string.h>
#include "stm32f4xx_hal.h"

CAN_HandleTypeDef hcan1;
UART_HandleTypeDef huart2;
static TIM_HandleTypeDef htim2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

static volatile int heartbeats, last_hb_value;

void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan)
{
    CAN_RxHeaderTypeDef h;
    uint8_t d[8];
    if (HAL_CAN_GetRxMessage(hcan, CAN_RX_FIFO0, &h, d) == HAL_OK && h.IDE == CAN_ID_STD && h.StdId == 0x700) {
        heartbeats++;
        last_hb_value = h.DLC ? d[0] : -1;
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

static void can_init(void)
{
    CAN_FilterTypeDef f = {0};
    hcan1.Instance = CAN1;
    hcan1.Init.Prescaler = 2;
    hcan1.Init.Mode = CAN_MODE_NORMAL;
    hcan1.Init.SyncJumpWidth = CAN_SJW_1TQ;
    hcan1.Init.TimeSeg1 = CAN_BS1_13TQ;
    hcan1.Init.TimeSeg2 = CAN_BS2_2TQ;
    hcan1.Init.TimeTriggeredMode = DISABLE;
    hcan1.Init.AutoBusOff = ENABLE;
    hcan1.Init.AutoWakeUp = DISABLE;
    hcan1.Init.AutoRetransmission = ENABLE;
    hcan1.Init.ReceiveFifoLocked = DISABLE;
    hcan1.Init.TransmitFifoPriority = DISABLE;
    HAL_CAN_Init(&hcan1);
    f.FilterBank = 0;                                    /* mask 32 bit: chỉ id chuẩn 0x700 */
    f.FilterMode = CAN_FILTERMODE_IDMASK;
    f.FilterScale = CAN_FILTERSCALE_32BIT;
    f.FilterIdHigh = 0x700 << 5;
    f.FilterIdLow = 0;
    f.FilterMaskIdHigh = 0x7FF << 5;
    f.FilterMaskIdLow = 0x0004;                          /* IDE phải = 0 (khung chuẩn) */
    f.FilterFIFOAssignment = CAN_RX_FIFO0;
    f.FilterActivation = ENABLE;
    f.SlaveStartFilterBank = 14;
    HAL_CAN_ConfigFilter(&hcan1, &f);
    HAL_CAN_Start(&hcan1);
    HAL_CAN_ActivateNotification(&hcan1, CAN_IT_RX_FIFO0_MSG_PENDING);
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

    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    HAL_UART_Init(&huart2);
    htim2.Instance = TIM2; htim2.Init.Prescaler = 15;    /* HSI 16 MHz / 16 = 1 MHz */
    htim2.Init.Period = 0xFFFFFFFF;
    HAL_TIM_Base_Init(&htim2);
    HAL_TIM_Base_Start(&htim2);
    can_init();
    printf("main (F446): DHT22 PA0 -> CAN1 0x100 (500 kbit/s)\r\n");

    int t10 = 0, have = 0, sent_t10 = -10000, shown_hb = 0;
    uint32_t next_dht = HAL_GetTick(), next_tx = HAL_GetTick();
    for (;;) {
        uint32_t now = HAL_GetTick();
        if ((int32_t)(now - next_dht) >= 0) {
            next_dht += 1000;
            if (read_dht22(&t10)) have = 1;
            else printf("DHT loi\r\n");
        }
        if (have && (int32_t)(now - next_tx) >= 0) {
            CAN_TxHeaderTypeDef h = {0};
            uint8_t d[2] = { (uint8_t)((t10 >> 8) & 0xFF), (uint8_t)(t10 & 0xFF) };
            uint32_t box;
            next_tx += 100;
            h.StdId = 0x100; h.IDE = CAN_ID_STD; h.RTR = CAN_RTR_DATA; h.DLC = 2;
            if (HAL_CAN_GetTxMailboxesFreeLevel(&hcan1) > 0 && HAL_CAN_AddTxMessage(&hcan1, &h, d, &box) == HAL_OK
                && t10 != sent_t10) {
                sent_t10 = t10;
                printf("gui 0x100 T=%d.%d\r\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
            }
        }
        if (heartbeats != shown_hb) {
            shown_hb = heartbeats;
            printf("heartbeat %d tu esp32_1 (gia tri %d)\r\n", shown_hb, last_hb_value);
        }
        HAL_Delay(5);
    }
}
