/*
 * stm32g4_fdcan.h — M5 (PROJECT_SPEC 40.3): FDCAN của STM32G4 trong shim HAL (chỉ include từ stm32f4xx_hal.h).
 *
 * Mô phỏng: khung CAN classic (DLC ≤ 8, không BRS) qua bus CAN của VHAL (mục 25, cùng đường dây với bxCAN),
 * bộ lọc chuẩn/mở rộng (MASK, DUAL, RANGE) + bộ lọc toàn cục, Rx FIFO0/FIFO1 (3 khung), Tx FIFO 3 khung,
 * chế độ INTERNAL/EXTERNAL_LOOPBACK, callback RxFifo0/1 + TxBufferComplete. Khung FD (> 8 byte hoặc BRS):
 * cảnh báo [fdcan_fd_unsupported] và không gửi. Hằng số khớp stm32g4xx_hal_fdcan.h của ST.
 */
#ifndef STM32G4_FDCAN_H
#define STM32G4_FDCAN_H

typedef struct { __IO uint32_t CCCR, NBTP, ECR, PSR, IR, IE; } FDCAN_GlobalTypeDef;
extern FDCAN_GlobalTypeDef vhal_stm32_fdcan[3];
#define FDCAN1 (&vhal_stm32_fdcan[0])
#if defined(STM32G474xx)
#define FDCAN2 (&vhal_stm32_fdcan[1])
#define FDCAN3 (&vhal_stm32_fdcan[2])
#elif defined(VHAL_STM32HX)
#define FDCAN2 (&vhal_stm32_fdcan[1])        /* M6: H743/H563 FDCAN1/2 (message RAM chung, shim bỏ qua cấu hình RAM) */
#endif
/* DataLength = DLC (không dịch bit) cho G4 và H7: STM32CubeH7 >= 1.11 đổi FDCAN_DLC_BYTES_x từ (n << 16) về n,
   giống G4 (đối chiếu stm32h7xx_hal_fdcan.h trong C:/vhal-tools/stm32). */
#define VHAL_FDCAN_DLC_SHIFT 0U

typedef struct {
    uint32_t ClockDivider, FrameFormat, Mode;
    FunctionalState AutoRetransmission, TransmitPause, ProtocolException;
    uint32_t NominalPrescaler, NominalSyncJumpWidth, NominalTimeSeg1, NominalTimeSeg2,
             DataPrescaler, DataSyncJumpWidth, DataTimeSeg1, DataTimeSeg2,
             StdFiltersNbr, ExtFiltersNbr, TxFifoQueueMode;
#if defined(VHAL_STM32H7)
    uint32_t MessageRAMOffset, RxFifo0ElmtsNbr, RxFifo0ElmtSize, RxFifo1ElmtsNbr, RxFifo1ElmtSize, RxBuffersNbr,
             RxBufferSize, TxEventsNbr, TxBuffersNbr, TxFifoQueueElmtsNbr, TxElmtSize;
#endif
} FDCAN_InitTypeDef;
typedef struct { uint32_t IdType, FilterIndex, FilterType, FilterConfig, FilterID1, FilterID2; } FDCAN_FilterTypeDef;
typedef struct {
    uint32_t Identifier, IdType, TxFrameType, DataLength, ErrorStateIndicator, BitRateSwitch, FDFormat,
             TxEventFifoControl, MessageMarker;
} FDCAN_TxHeaderTypeDef;
typedef struct {
    uint32_t Identifier, IdType, RxFrameType, DataLength, ErrorStateIndicator, BitRateSwitch, FDFormat,
             RxTimestamp, FilterIndex, IsFilterMatchingFrame;
} FDCAN_RxHeaderTypeDef;
typedef struct { uint32_t TxErrorCnt, RxErrorCnt, RxErrorPassive, ErrorLogging; } FDCAN_ErrorCountersTypeDef;
typedef struct {
    uint32_t LastErrorCode, DataLastErrorCode, Activity, ErrorPassive, Warning, BusOff, RxESIflag, RxBRSflag,
             RxFDFflag, ProtocolException, TDCvalue;
} FDCAN_ProtocolStatusTypeDef;
typedef enum {
    HAL_FDCAN_STATE_RESET = 0x00U, HAL_FDCAN_STATE_READY = 0x01U, HAL_FDCAN_STATE_BUSY = 0x02U,
    HAL_FDCAN_STATE_ERROR = 0x03U
} HAL_FDCAN_StateTypeDef;
typedef struct __FDCAN_HandleTypeDef {
    FDCAN_GlobalTypeDef *Instance;
    FDCAN_InitTypeDef Init;
    __IO HAL_FDCAN_StateTypeDef State;
    uint32_t LatestTxFifoQRequest;
    __IO uint32_t ErrorCode;
} FDCAN_HandleTypeDef;

#define FDCAN_CLOCK_DIV1  0x00000000U
#define FDCAN_CLOCK_DIV2  0x00000001U
#define FDCAN_CLOCK_DIV4  0x00000002U
#define FDCAN_FRAME_CLASSIC   0x00000000U
#define FDCAN_FRAME_FD_NO_BRS 0x00000100U
#define FDCAN_FRAME_FD_BRS    0x00000300U
#define FDCAN_MODE_NORMAL               0x00000000U
#define FDCAN_MODE_RESTRICTED_OPERATION 0x00000001U
#define FDCAN_MODE_BUS_MONITORING       0x00000002U
#define FDCAN_MODE_INTERNAL_LOOPBACK    0x00000003U
#define FDCAN_MODE_EXTERNAL_LOOPBACK    0x00000004U
#define FDCAN_TX_FIFO_OPERATION  0x00000000U
#define FDCAN_TX_QUEUE_OPERATION 0x01000000U
#define FDCAN_STANDARD_ID 0x00000000U
#define FDCAN_EXTENDED_ID 0x40000000U
#define FDCAN_DATA_FRAME   0x00000000U
#define FDCAN_REMOTE_FRAME 0x20000000U
#define FDCAN_DLC_BYTES_0  (0x0U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_1  (0x1U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_2  (0x2U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_3  (0x3U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_4  (0x4U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_5  (0x5U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_6  (0x6U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_7  (0x7U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_8  (0x8U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_12 (0x9U << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_16 (0xAU << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_20 (0xBU << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_24 (0xCU << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_32 (0xDU << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_48 (0xEU << VHAL_FDCAN_DLC_SHIFT)
#define FDCAN_DLC_BYTES_64 (0xFU << VHAL_FDCAN_DLC_SHIFT)
#if defined(VHAL_STM32H7)
#define FDCAN_DATA_BYTES_8  0x00000004U
#define FDCAN_DATA_BYTES_12 0x00000005U
#define FDCAN_DATA_BYTES_16 0x00000006U
#define FDCAN_DATA_BYTES_20 0x00000007U
#define FDCAN_DATA_BYTES_24 0x00000008U
#define FDCAN_DATA_BYTES_32 0x0000000AU
#define FDCAN_DATA_BYTES_48 0x0000000EU
#define FDCAN_DATA_BYTES_64 0x00000012U
#define FDCAN_RX_BUFFER0    0x00000000U
#endif
#define FDCAN_ESI_ACTIVE  0x00000000U
#define FDCAN_ESI_PASSIVE 0x80000000U
#define FDCAN_BRS_OFF 0x00000000U
#define FDCAN_BRS_ON  0x00100000U
#define FDCAN_CLASSIC_CAN 0x00000000U
#define FDCAN_FD_CAN      0x00200000U
#define FDCAN_NO_TX_EVENTS    0x00000000U
#define FDCAN_STORE_TX_EVENTS 0x00800000U
#define FDCAN_FILTER_RANGE         0x00000000U
#define FDCAN_FILTER_DUAL          0x00000001U
#define FDCAN_FILTER_MASK          0x00000002U
#define FDCAN_FILTER_RANGE_NO_EIDM 0x00000003U
#define FDCAN_FILTER_DISABLE       0x00000000U
#define FDCAN_FILTER_TO_RXFIFO0    0x00000001U
#define FDCAN_FILTER_TO_RXFIFO1    0x00000002U
#define FDCAN_FILTER_REJECT        0x00000003U
#define FDCAN_FILTER_HP            0x00000004U
#define FDCAN_FILTER_TO_RXFIFO0_HP 0x00000005U
#define FDCAN_FILTER_TO_RXFIFO1_HP 0x00000006U
#define FDCAN_TX_BUFFER0 0x00000001U
#define FDCAN_TX_BUFFER1 0x00000002U
#define FDCAN_TX_BUFFER2 0x00000004U
#define FDCAN_RX_FIFO0 0x00000040U
#define FDCAN_RX_FIFO1 0x00000041U
#define FDCAN_ACCEPT_IN_RX_FIFO0 0x00000000U
#define FDCAN_ACCEPT_IN_RX_FIFO1 0x00000001U
#define FDCAN_REJECT             0x00000002U
#define FDCAN_FILTER_REMOTE 0x00000000U
#define FDCAN_REJECT_REMOTE 0x00000001U
#define FDCAN_INTERRUPT_LINE0 0x00000001U
#define FDCAN_INTERRUPT_LINE1 0x00000002U
#define FDCAN_IT_RX_FIFO0_NEW_MESSAGE 0x00000001U
#define FDCAN_IT_RX_FIFO0_FULL        0x00000002U
#define FDCAN_IT_RX_FIFO0_MESSAGE_LOST 0x00000004U
#define FDCAN_IT_RX_FIFO1_NEW_MESSAGE 0x00000008U
#define FDCAN_IT_RX_FIFO1_FULL        0x00000010U
#define FDCAN_IT_RX_FIFO1_MESSAGE_LOST 0x00000020U
#define FDCAN_IT_TX_COMPLETE          0x00000200U
#define FDCAN_IT_TX_FIFO_EMPTY        0x00000800U
#define FDCAN_IT_ERROR_PASSIVE        0x00020000U
#define FDCAN_IT_ERROR_WARNING        0x00040000U
#define FDCAN_IT_BUS_OFF              0x00080000U
#define FDCAN_IT_LIST_RX_FIFO0        (FDCAN_IT_RX_FIFO0_NEW_MESSAGE | FDCAN_IT_RX_FIFO0_FULL | FDCAN_IT_RX_FIFO0_MESSAGE_LOST)
#define FDCAN_IT_LIST_RX_FIFO1        (FDCAN_IT_RX_FIFO1_NEW_MESSAGE | FDCAN_IT_RX_FIFO1_FULL | FDCAN_IT_RX_FIFO1_MESSAGE_LOST)
#define HAL_FDCAN_ERROR_NONE          0x00000000U
#define HAL_FDCAN_ERROR_TIMEOUT       0x00000001U
#define HAL_FDCAN_ERROR_NOT_INITIALIZED 0x00000002U
#define HAL_FDCAN_ERROR_NOT_READY     0x00000004U
#define HAL_FDCAN_ERROR_NOT_STARTED   0x00000008U
#define HAL_FDCAN_ERROR_NOT_SUPPORTED 0x00000010U
#define HAL_FDCAN_ERROR_PARAM         0x00000020U
#define HAL_FDCAN_ERROR_FIFO_EMPTY    0x00000100U
#define HAL_FDCAN_ERROR_FIFO_FULL     0x00000200U

HAL_StatusTypeDef HAL_FDCAN_Init(FDCAN_HandleTypeDef *hfdcan);
HAL_StatusTypeDef HAL_FDCAN_DeInit(FDCAN_HandleTypeDef *hfdcan);
void HAL_FDCAN_MspInit(FDCAN_HandleTypeDef *hfdcan);      /* weak */
void HAL_FDCAN_MspDeInit(FDCAN_HandleTypeDef *hfdcan);    /* weak */
HAL_StatusTypeDef HAL_FDCAN_ConfigFilter(FDCAN_HandleTypeDef *hfdcan, const FDCAN_FilterTypeDef *sFilterConfig);
HAL_StatusTypeDef HAL_FDCAN_ConfigGlobalFilter(FDCAN_HandleTypeDef *hfdcan, uint32_t NonMatchingStd,
                                               uint32_t NonMatchingExt, uint32_t RejectRemoteStd,
                                               uint32_t RejectRemoteExt);
HAL_StatusTypeDef HAL_FDCAN_ConfigTxDelayCompensation(FDCAN_HandleTypeDef *hfdcan, uint32_t TdcOffset, uint32_t TdcFilter);
HAL_StatusTypeDef HAL_FDCAN_EnableTxDelayCompensation(FDCAN_HandleTypeDef *hfdcan);
HAL_StatusTypeDef HAL_FDCAN_Start(FDCAN_HandleTypeDef *hfdcan);
HAL_StatusTypeDef HAL_FDCAN_Stop(FDCAN_HandleTypeDef *hfdcan);
HAL_StatusTypeDef HAL_FDCAN_AddMessageToTxFifoQ(FDCAN_HandleTypeDef *hfdcan, const FDCAN_TxHeaderTypeDef *pTxHeader,
                                                const uint8_t *pTxData);
HAL_StatusTypeDef HAL_FDCAN_GetRxMessage(FDCAN_HandleTypeDef *hfdcan, uint32_t RxLocation,
                                         FDCAN_RxHeaderTypeDef *pRxHeader, uint8_t *pRxData);
uint32_t HAL_FDCAN_GetRxFifoFillLevel(const FDCAN_HandleTypeDef *hfdcan, uint32_t RxFifo);
uint32_t HAL_FDCAN_GetTxFifoFreeLevel(const FDCAN_HandleTypeDef *hfdcan);
uint32_t HAL_FDCAN_GetLatestTxFifoQRequestBuffer(const FDCAN_HandleTypeDef *hfdcan);
HAL_StatusTypeDef HAL_FDCAN_GetErrorCounters(const FDCAN_HandleTypeDef *hfdcan, FDCAN_ErrorCountersTypeDef *ErrorCounters);
HAL_StatusTypeDef HAL_FDCAN_GetProtocolStatus(const FDCAN_HandleTypeDef *hfdcan, FDCAN_ProtocolStatusTypeDef *ProtocolStatus);
HAL_StatusTypeDef HAL_FDCAN_ActivateNotification(FDCAN_HandleTypeDef *hfdcan, uint32_t ActiveITs, uint32_t BufferIndexes);
HAL_StatusTypeDef HAL_FDCAN_DeactivateNotification(FDCAN_HandleTypeDef *hfdcan, uint32_t InactiveITs);
HAL_FDCAN_StateTypeDef HAL_FDCAN_GetState(const FDCAN_HandleTypeDef *hfdcan);
uint32_t HAL_FDCAN_GetError(const FDCAN_HandleTypeDef *hfdcan);
void HAL_FDCAN_IRQHandler(FDCAN_HandleTypeDef *hfdcan);
void HAL_FDCAN_RxFifo0Callback(FDCAN_HandleTypeDef *hfdcan, uint32_t RxFifo0ITs);            /* weak */
void HAL_FDCAN_RxFifo1Callback(FDCAN_HandleTypeDef *hfdcan, uint32_t RxFifo1ITs);            /* weak */
void HAL_FDCAN_TxBufferCompleteCallback(FDCAN_HandleTypeDef *hfdcan, uint32_t BufferIndexes); /* weak */
void HAL_FDCAN_ErrorStatusCallback(FDCAN_HandleTypeDef *hfdcan, uint32_t ErrorStatusITs);    /* weak */

#endif /* STM32G4_FDCAN_H */
