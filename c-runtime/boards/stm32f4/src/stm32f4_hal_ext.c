/*
 * stm32f4_hal_ext.c — Phần HAL thêm ở giai đoạn E1.1 để project CubeMX thật chạy được:
 * UART ngắt/DMA, ADC ngắt/DMA (quét nhiều kênh), I2C/SPI ngắt/DMA, DMA, các HAL_*_IRQHandler.
 *
 * Nguyên tắc: dữ liệu đi ngay (không mô phỏng stream DMA), nhưng callback hoàn tất chạy SAU khi
 * hàm trả về, trễ đúng thời gian truyền và ở ngữ cảnh ngắt (vhal_ptimer isr = 1) như chip thật.
 * Các HAL_*_IRQHandler để trống: shim tự gọi callback, file stm32f4xx_it.c của CubeMX vẫn link được.
 */
#include "stm32f4xx_hal.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stddef.h>
#include <stdio.h>
#include <string.h>

DMA_Stream_TypeDef vhal_stm32_dma[16];
SPI_TypeDef vhal_stm32_spi[4];

/* ---- callback mặc định (weak) ----------------------------------------- */
__weak void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart) { UNUSED(huart); }
__weak void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart) { UNUSED(huart); }
__weak void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart) { UNUSED(huart); }
__weak void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size) { UNUSED(huart); UNUSED(Size); }
__weak void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc) { UNUSED(hadc); }
__weak void HAL_ADC_ConvHalfCpltCallback(ADC_HandleTypeDef *hadc) { UNUSED(hadc); }
__weak void HAL_I2C_MasterTxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_MasterRxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_MemTxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_MemRxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_ErrorCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_SPI_MspInit(SPI_HandleTypeDef *hspi) { UNUSED(hspi); }
__weak void HAL_SPI_TxCpltCallback(SPI_HandleTypeDef *hspi) { UNUSED(hspi); }
__weak void HAL_SPI_TxRxCpltCallback(SPI_HandleTypeDef *hspi) { UNUSED(hspi); }
__weak void HAL_SPI_RxCpltCallback(SPI_HandleTypeDef *hspi) { UNUSED(hspi); }

/* ---- IRQ handler: để trống (shim tự phát callback) ---------------------- */
void HAL_UART_IRQHandler(UART_HandleTypeDef *huart) { UNUSED(huart); }
void HAL_ADC_IRQHandler(ADC_HandleTypeDef *hadc) { UNUSED(hadc); }
void HAL_I2C_EV_IRQHandler(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
void HAL_I2C_ER_IRQHandler(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
void HAL_SPI_IRQHandler(SPI_HandleTypeDef *hspi) { UNUSED(hspi); }
void HAL_DMA_IRQHandler(DMA_HandleTypeDef *hdma) { UNUSED(hdma); }

HAL_StatusTypeDef HAL_DMA_Init(DMA_HandleTypeDef *hdma)
{
    if (hdma == NULL) return HAL_ERROR;
    hdma->State = 1;   /* READY */
    hdma->ErrorCode = 0;
    return HAL_OK;
}
HAL_StatusTypeDef HAL_DMA_DeInit(DMA_HandleTypeDef *hdma) { return hdma ? HAL_OK : HAL_ERROR; }

/* ---- callback hoãn: chạy ở ngữ cảnh ngắt sau delay_us -------------------- */
enum { CB_UART_TX, CB_I2C_MTX, CB_I2C_MRX, CB_I2C_MEMTX, CB_I2C_MEMRX, CB_I2C_ERR, CB_SPI_TX, CB_SPI_TXRX, CB_SPI_RX };
typedef struct { vhal_ptimer_t *t; int kind; void *h; volatile int busy; } deferred_t;
static deferred_t s_def[8];

static void deferred_fire(void *arg)
{
    deferred_t *d = (deferred_t *)arg;
    void *h = d->h;
    int kind = d->kind;
    d->busy = 0;
    switch (kind) {
    case CB_UART_TX:   ((UART_HandleTypeDef *)h)->gState = HAL_UART_STATE_READY; HAL_UART_TxCpltCallback(h); break;
    case CB_I2C_MTX:   HAL_I2C_MasterTxCpltCallback(h); break;
    case CB_I2C_MRX:   HAL_I2C_MasterRxCpltCallback(h); break;
    case CB_I2C_MEMTX: HAL_I2C_MemTxCpltCallback(h); break;
    case CB_I2C_MEMRX: HAL_I2C_MemRxCpltCallback(h); break;
    case CB_I2C_ERR:   HAL_I2C_ErrorCallback(h); break;
    case CB_SPI_TX:    HAL_SPI_TxCpltCallback(h); break;
    case CB_SPI_TXRX:  HAL_SPI_TxRxCpltCallback(h); break;
    case CB_SPI_RX:    HAL_SPI_RxCpltCallback(h); break;
    default: break;
    }
}

static void defer(int kind, void *h, uint64_t delay_us)
{
    int i;
    vhal_isr_enter();
    for (i = 0; i < 8 && s_def[i].busy; i++) { }
    if (i == 8) {                      /* hết ô (rất hiếm): gọi ngay */
        vhal_isr_exit();
        vhal_warn_once("stm32:defer", "Qua nhieu giao dich IT/DMA dong thoi: callback duoc goi ngay");
        vhal_isr_enter();
        s_def[0].kind = kind; s_def[0].h = h;
        deferred_fire(&s_def[0]);
        vhal_isr_exit();
        return;
    }
    if (s_def[i].t == NULL) s_def[i].t = vhal_ptimer_create(deferred_fire, &s_def[i], 1);
    s_def[i].kind = kind;
    s_def[i].h = h;
    s_def[i].busy = 1;
    vhal_ptimer_start(s_def[i].t, delay_us ? delay_us : 1u, 0);
    vhal_isr_exit();
}

/* µs để truyền n byte (khung 10 bit) ở baud; mặc định 115200 */
static uint64_t uart_us(const UART_HandleTypeDef *h, uint32_t n)
{
    uint32_t baud = (h && h->Init.BaudRate) ? h->Init.BaudRate : 115200u;
    return ((uint64_t)n * 10u * 1000000u + baud - 1u) / baud;
}

/* ---- UART ngắt / DMA --------------------------------------------------- */
HAL_StatusTypeDef HAL_UART_Transmit_IT(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size)
{
    if (huart == NULL || pData == NULL || Size == 0) return HAL_ERROR;
    if (huart->gState == HAL_UART_STATE_BUSY_TX) return HAL_BUSY;
    huart->gState = HAL_UART_STATE_BUSY_TX;
    vhal_stm32_uart_put(huart->Instance, pData, Size);
    defer(CB_UART_TX, huart, uart_us(huart, Size));
    return HAL_OK;
}

HAL_StatusTypeDef HAL_UART_Transmit_DMA(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size)
{
    return HAL_UART_Transmit_IT(huart, pData, Size);
}

/* Một yêu cầu nhận đang chờ cho mỗi UART (USART1..6). Luồng timer 1 ms (ngữ cảnh ngắt) rút byte. */
typedef struct {
    UART_HandleTypeDef *h;
    uint8_t *buf;
    uint16_t size, got;
    uint8_t idle_mode, circular, got_this_tick;
} uart_rx_t;
static uart_rx_t s_urx[6];
static vhal_ptimer_t *s_urx_timer;

static int uart_slot(const UART_HandleTypeDef *h)
{
    ptrdiff_t i = h->Instance - vhal_stm32_usart;
    return (i >= 0 && i < 6) ? (int)i : -1;
}

static void uart_rx_poll(void *arg)
{
    int i, any_armed = 0;
    (void)arg;
    for (i = 0; i < 6; i++) {
        uart_rx_t *r = &s_urx[i];
        UART_HandleTypeDef *h = r->h;
        int c, got_now = 0;
        if (h == NULL) continue;
        while (r->got < r->size && (c = vhal_stm32_uart_getc(h->Instance)) >= 0) {
            r->buf[r->got++] = (uint8_t)c;
            got_now = 1;
        }
        h->RxXferCount = (uint16_t)(r->size - r->got);
        if (r->got >= r->size) {
            uint16_t n = r->got;
            if (r->circular) {
                r->got = 0;
            } else {
                r->h = NULL;
                h->RxState = HAL_UART_STATE_READY;
            }
            if (r->idle_mode) HAL_UARTEx_RxEventCallback(h, n);
            else HAL_UART_RxCpltCallback(h);
        } else if (r->idle_mode && r->got > 0 && !got_now && r->got_this_tick) {
            uint16_t n = r->got;             /* đường dây rảnh 1 nhịp sau khi có dữ liệu: IDLE */
            if (r->circular) {
                r->got = 0;
            } else {
                r->h = NULL;
                h->RxState = HAL_UART_STATE_READY;
            }
            HAL_UARTEx_RxEventCallback(h, n);
        }
        r->got_this_tick = (uint8_t)got_now;
        if (r->h) any_armed = 1;
    }
    if (!any_armed) vhal_ptimer_stop(s_urx_timer);
}

static HAL_StatusTypeDef uart_arm(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size, int idle, int dma)
{
    int i;
    uart_rx_t *r;
    if (huart == NULL || pData == NULL || Size == 0 || (i = uart_slot(huart)) < 0) return HAL_ERROR;
    vhal_isr_enter();
    r = &s_urx[i];
    if (r->h != NULL) {
        vhal_isr_exit();
        return HAL_BUSY;
    }
    r->buf = pData;
    r->size = Size;
    r->got = 0;
    r->idle_mode = (uint8_t)idle;
    r->circular = (uint8_t)(dma && huart->hdmarx && huart->hdmarx->Init.Mode == DMA_CIRCULAR);
    r->got_this_tick = 0;
    r->h = huart;
    huart->pRxBuffPtr = pData;
    huart->RxXferSize = Size;
    huart->RxXferCount = Size;
    huart->RxState = HAL_UART_STATE_BUSY_RX;
    if (s_urx_timer == NULL) s_urx_timer = vhal_ptimer_create(uart_rx_poll, NULL, 1);
    if (!vhal_ptimer_running(s_urx_timer)) vhal_ptimer_start(s_urx_timer, 1000u, 1);
    vhal_isr_exit();
    if (!vhal_stm32_is_serial(huart->Instance) && !vhal_stm32_uart_linked(huart->Instance)) {
        char key[32];
        snprintf(key, sizeof key, "stm32:uartrx:%d", i + 1);
        vhal_warn_once(key, "UART %d khong noi Serial Monitor (xem dau day Serial): khong bao gio nhan duoc byte", i + 1);
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_UART_Receive_IT(UART_HandleTypeDef *h, uint8_t *p, uint16_t n)  { return uart_arm(h, p, n, 0, 0); }
HAL_StatusTypeDef HAL_UART_Receive_DMA(UART_HandleTypeDef *h, uint8_t *p, uint16_t n) { return uart_arm(h, p, n, 0, 1); }
HAL_StatusTypeDef HAL_UARTEx_ReceiveToIdle_IT(UART_HandleTypeDef *h, uint8_t *p, uint16_t n)  { return uart_arm(h, p, n, 1, 0); }
HAL_StatusTypeDef HAL_UARTEx_ReceiveToIdle_DMA(UART_HandleTypeDef *h, uint8_t *p, uint16_t n) { return uart_arm(h, p, n, 1, 1); }

HAL_StatusTypeDef HAL_UART_AbortReceive(UART_HandleTypeDef *huart)
{
    int i;
    if (huart == NULL || (i = uart_slot(huart)) < 0) return HAL_ERROR;
    vhal_isr_enter();
    s_urx[i].h = NULL;
    huart->RxState = HAL_UART_STATE_READY;
    vhal_isr_exit();
    return HAL_OK;
}
HAL_StatusTypeDef HAL_UART_DMAStop(UART_HandleTypeDef *huart) { return HAL_UART_AbortReceive(huart); }

/* ---- ADC ngắt / DMA ---------------------------------------------------- */
typedef struct { ADC_HandleTypeDef *h; uint32_t *data; uint32_t len; vhal_ptimer_t *t; int dma; } adc_job_t;
static adc_job_t s_adc[3];

static uint32_t adc_convert(ADC_HandleTypeDef *hadc, uint32_t ch)
{
    uint32_t saved = hadc->vhal_channel, v;
    hadc->vhal_channel = ch;
    v = HAL_ADC_GetValue(hadc);
    hadc->vhal_channel = saved;
    return v;
}

static void adc_fire(void *arg)
{
    adc_job_t *j = (adc_job_t *)arg;
    ADC_HandleTypeDef *h = j->h;
    if (h == NULL) return;
    if (j->dma) {
        uint32_t n = h->Init.ScanConvMode == ENABLE && h->Init.NbrOfConversion ? h->Init.NbrOfConversion : 1u, i;
        int half = h->DMA_Handle == NULL || h->DMA_Handle->Init.MemDataAlignment != DMA_MDATAALIGN_WORD;
        if (n > 16) n = 16;
        for (i = 0; i < j->len; i++) {
            uint32_t ch = h->vhal_rank[i % n];
            uint32_t v = adc_convert(h, ch == 0xFFFFFFFFU ? 0u : ch);
            if (half) ((uint16_t *)j->data)[i] = (uint16_t)v;
            else j->data[i] = v;
        }
        HAL_ADC_ConvHalfCpltCallback(h);
    } else {
        (void)HAL_ADC_GetValue(h);             /* cập nhật DR như chuyển đổi thật */
    }
    HAL_ADC_ConvCpltCallback(h);
}

static HAL_StatusTypeDef adc_start(ADC_HandleTypeDef *hadc, uint32_t *data, uint32_t len, int dma)
{
    ptrdiff_t i;
    adc_job_t *j;
    int repeat;
    if (hadc == NULL || hadc->Instance == NULL) return HAL_ERROR;
    i = hadc->Instance - vhal_stm32_adc;
    if (i < 0 || i >= 3) return HAL_ERROR;
    j = &s_adc[i];
    vhal_isr_enter();
    j->h = hadc;
    j->data = data;
    j->len = len;
    j->dma = dma;
    if (j->t == NULL) j->t = vhal_ptimer_create(adc_fire, j, 1);
    repeat = hadc->Init.ContinuousConvMode == ENABLE
          || (dma && hadc->DMA_Handle && hadc->DMA_Handle->Init.Mode == DMA_CIRCULAR);
    /* chuyển đổi thật mất vài µs; liên tục thì làm tươi mỗi 1 ms (callback mỗi µs vô nghĩa) */
    vhal_ptimer_start(j->t, repeat ? 1000u : 20u, repeat);
    vhal_isr_exit();
    return HAL_OK;
}

static HAL_StatusTypeDef adc_stop(ADC_HandleTypeDef *hadc)
{
    ptrdiff_t i;
    if (hadc == NULL || hadc->Instance == NULL) return HAL_ERROR;
    i = hadc->Instance - vhal_stm32_adc;
    if (i < 0 || i >= 3) return HAL_ERROR;
    vhal_isr_enter();
    if (s_adc[i].t) vhal_ptimer_stop(s_adc[i].t);
    s_adc[i].h = NULL;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_ADC_Start_IT(ADC_HandleTypeDef *hadc) { return adc_start(hadc, NULL, 0, 0); }
HAL_StatusTypeDef HAL_ADC_Stop_IT(ADC_HandleTypeDef *hadc)  { return adc_stop(hadc); }
HAL_StatusTypeDef HAL_ADC_Start_DMA(ADC_HandleTypeDef *hadc, uint32_t *pData, uint32_t Length)
{
    if (pData == NULL || Length == 0) return HAL_ERROR;
    return adc_start(hadc, pData, Length, 1);
}
HAL_StatusTypeDef HAL_ADC_Stop_DMA(ADC_HandleTypeDef *hadc) { return adc_stop(hadc); }

/* ---- I2C ngắt / DMA: giao dịch chạy ngay, callback sau thời gian truyền (400 kHz ~ 25 µs/byte) ---- */
static uint64_t i2c_us(uint32_t n) { return 25u * (n + 1u); }

HAL_StatusTypeDef HAL_I2C_Master_Transmit_IT(I2C_HandleTypeDef *hi2c, uint16_t a, uint8_t *p, uint16_t n)
{
    HAL_StatusTypeDef r = HAL_I2C_Master_Transmit(hi2c, a, p, n, HAL_MAX_DELAY);
    defer(r == HAL_OK ? CB_I2C_MTX : CB_I2C_ERR, hi2c, i2c_us(n));
    return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_Master_Transmit_DMA(I2C_HandleTypeDef *hi2c, uint16_t a, uint8_t *p, uint16_t n)
{
    return HAL_I2C_Master_Transmit_IT(hi2c, a, p, n);
}
HAL_StatusTypeDef HAL_I2C_Master_Receive_IT(I2C_HandleTypeDef *hi2c, uint16_t a, uint8_t *p, uint16_t n)
{
    HAL_StatusTypeDef r = HAL_I2C_Master_Receive(hi2c, a, p, n, HAL_MAX_DELAY);
    defer(r == HAL_OK ? CB_I2C_MRX : CB_I2C_ERR, hi2c, i2c_us(n));
    return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_Mem_Write_DMA(I2C_HandleTypeDef *hi2c, uint16_t a, uint16_t m, uint16_t ms, uint8_t *p, uint16_t n)
{
    HAL_StatusTypeDef r = HAL_I2C_Mem_Write(hi2c, a, m, ms, p, n, HAL_MAX_DELAY);
    defer(r == HAL_OK ? CB_I2C_MEMTX : CB_I2C_ERR, hi2c, i2c_us(n + 2u));
    return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_Mem_Read_DMA(I2C_HandleTypeDef *hi2c, uint16_t a, uint16_t m, uint16_t ms, uint8_t *p, uint16_t n)
{
    HAL_StatusTypeDef r = HAL_I2C_Mem_Read(hi2c, a, m, ms, p, n, HAL_MAX_DELAY);
    defer(r == HAL_OK ? CB_I2C_MEMRX : CB_I2C_ERR, hi2c, i2c_us(n + 3u));
    return HAL_OK;
}

/* ---- SPI (P4.0, PROJECT_SPEC 42.4): byte tới thiết bị ảo đang được chọn bằng CS (GPIO) ---- */
static int spi_bus_of(const SPI_HandleTypeDef *hspi)
{
    return (int)(hspi->Instance - vhal_stm32_spi) + 1;          /* SPI1 = 1 ... SPI4 = 4 */
}

static uint32_t spi_hz(const SPI_HandleTypeDef *hspi)
{
    int bus = spi_bus_of(hspi);
    uint32_t pclk = (bus == 1 || bus == 4) ? HAL_RCC_GetPCLK2Freq() : HAL_RCC_GetPCLK1Freq();
#if defined(VHAL_STM32G0)
    pclk = HAL_RCC_GetPCLK1Freq();                                /* G0: một APB */
#endif
    return pclk >> (((hspi->Init.BaudRatePrescaler >> 3) & 7u) + 1u);
}

static HAL_StatusTypeDef spi_do(SPI_HandleTypeDef *hspi, const uint8_t *tx, uint8_t *rx, uint16_t Size)
{
    uint8_t tb[256], rb[256];
    int mode, w16;
    size_t nbytes, off = 0;
    if (hspi == NULL || Size == 0 || hspi->Instance == NULL) return HAL_ERROR;
    if (hspi->State == 0) return HAL_ERROR;                        /* chưa HAL_SPI_Init */
    if (hspi->Init.Mode != SPI_MODE_MASTER) {
        vhal_warn_once("spi_slave", "[spi_slave] SPI che do slave chua mo phong o P4.0 - khong truyen");
        if (rx) memset(rx, 0xFF, Size);
        vhal_api_cost();
        return HAL_OK;
    }
    if (hspi->Init.NSS == SPI_NSS_HARD_OUTPUT)
        vhal_warn_once("spi_nss_hard", "[spi_nss_hard] NSS phan cung chua mo phong: hay dung SPI_NSS_SOFT va keo CS bang "
                       "HAL_GPIO_WritePin - thiet bi khong duoc chon");
    mode = (hspi->Init.CLKPolarity == SPI_POLARITY_HIGH ? 2 : 0) | (hspi->Init.CLKPhase == SPI_PHASE_2EDGE ? 1 : 0);
    w16 = hspi->Init.DataSize == SPI_DATASIZE_16BIT;
    nbytes = (size_t)Size * (w16 ? 2u : 1u);
    while (off < nbytes) {                                         /* khối 256 byte: thiết bị không phân biệt */
        size_t k, n = nbytes - off > sizeof tb ? sizeof tb : nbytes - off;
        for (k = 0; k < n; k++) {
            size_t j = off + k;
            /* 16 bit: khung MSB trước -> byte cao của halfword (little-endian trong RAM) đi trước */
            size_t src = w16 ? (j ^ 1u) : j;
            tb[k] = tx ? tx[src] : 0xFFu;
        }
        vhal_spi_xfer(spi_bus_of(hspi), tb, rb, n, mode, hspi->Init.FirstBit == SPI_FIRSTBIT_LSB, spi_hz(hspi));
        if (rx) for (k = 0; k < n; k++) rx[w16 ? ((off + k) ^ 1u) : off + k] = rb[k];
        off += n;
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_SPI_Init(SPI_HandleTypeDef *hspi)
{
    if (hspi == NULL) return HAL_ERROR;
    HAL_SPI_MspInit(hspi);
    hspi->ErrorCode = 0;
    hspi->State = 1;
    return HAL_OK;
}
HAL_StatusTypeDef HAL_SPI_DeInit(SPI_HandleTypeDef *hspi)
{
    if (hspi == NULL) return HAL_ERROR;
    hspi->State = 0;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_SPI_Transmit(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size, uint32_t Timeout)
{
    UNUSED(Timeout);
    if (pData == NULL) return HAL_ERROR;
    return spi_do(hspi, pData, NULL, Size);
}
HAL_StatusTypeDef HAL_SPI_Receive(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size, uint32_t Timeout)
{
    UNUSED(Timeout);
    if (pData == NULL) return HAL_ERROR;
    return spi_do(hspi, NULL, pData, Size);                         /* master nhận: gửi 0xFF giả */
}
HAL_StatusTypeDef HAL_SPI_TransmitReceive(SPI_HandleTypeDef *hspi, const uint8_t *tx, uint8_t *rx, uint16_t Size, uint32_t Timeout)
{
    UNUSED(Timeout);
    if (tx == NULL || rx == NULL) return HAL_ERROR;
    return spi_do(hspi, tx, rx, Size);
}
HAL_StatusTypeDef HAL_SPI_Transmit_IT(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size)
{
    HAL_StatusTypeDef r = HAL_SPI_Transmit(hspi, pData, Size, HAL_MAX_DELAY);
    if (r == HAL_OK) defer(CB_SPI_TX, hspi, 1u + Size / 2u);
    return r;
}
HAL_StatusTypeDef HAL_SPI_Receive_IT(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size)
{
    HAL_StatusTypeDef r = HAL_SPI_Receive(hspi, pData, Size, HAL_MAX_DELAY);
    if (r == HAL_OK) defer(CB_SPI_RX, hspi, 1u + Size / 2u);
    return r;
}
HAL_StatusTypeDef HAL_SPI_Receive_DMA(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size)
{
    return HAL_SPI_Receive_IT(hspi, pData, Size);
}
HAL_StatusTypeDef HAL_SPI_TransmitReceive_IT(SPI_HandleTypeDef *hspi, const uint8_t *tx, uint8_t *rx, uint16_t Size)
{
    return HAL_SPI_TransmitReceive_DMA(hspi, tx, rx, Size);
}
HAL_StatusTypeDef HAL_SPI_Transmit_DMA(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size)
{
    return HAL_SPI_Transmit_IT(hspi, pData, Size);
}
HAL_StatusTypeDef HAL_SPI_TransmitReceive_DMA(SPI_HandleTypeDef *hspi, const uint8_t *tx, uint8_t *rx, uint16_t Size)
{
    HAL_StatusTypeDef r = HAL_SPI_TransmitReceive(hspi, tx, rx, Size, HAL_MAX_DELAY);
    if (r == HAL_OK) defer(CB_SPI_TXRX, hspi, 1u + Size / 2u);
    return r;
}
