/*
 * stm32_fdcan.c — M5 (PROJECT_SPEC 40.3): FDCAN của STM32G4 qua bus CAN của VHAL (khung classic).
 *
 * Bitrate danh định = clock nhân (PCLK1 | HSE 24 MHz | PLLQ, PROJECT_SPEC 40.8) / (ClockDivider × NominalPrescaler × (1 + NominalTimeSeg1 + NominalTimeSeg2)).
 * Bộ lọc: tối đa 28 chuẩn + 8 mở rộng (MASK / DUAL / RANGE; TO_RXFIFO0/1 / REJECT), khung không khớp theo
 * HAL_FDCAN_ConfigGlobalFilter (mặc định sau Init: nhận vào FIFO0 như chip reset). Rx FIFO 3 khung (đầy: mất khung).
 * Tx: gửi ngay khi bus có dây (vhal_link_can_tx), TxBufferComplete gọi ngay; INTERNAL/EXTERNAL_LOOPBACK tự nhận.
 * Khung FD (DLC > 8 hoặc BRS) -> cảnh báo [fdcan_fd_unsupported], trả HAL_OK nhưng không gửi.
 */
#include "stm32f4xx_hal.h"

#if defined(VHAL_HAS_FDCAN)
#include "vhal.h"
#include "vhal_port.h"

#include <stdio.h>
#include <string.h>

FDCAN_GlobalTypeDef vhal_stm32_fdcan[3];

__weak void HAL_FDCAN_MspInit(FDCAN_HandleTypeDef *h) { UNUSED(h); }
__weak void HAL_FDCAN_MspDeInit(FDCAN_HandleTypeDef *h) { UNUSED(h); }
__weak void HAL_FDCAN_RxFifo0Callback(FDCAN_HandleTypeDef *h, uint32_t its) { UNUSED(h); UNUSED(its); }
__weak void HAL_FDCAN_RxFifo1Callback(FDCAN_HandleTypeDef *h, uint32_t its) { UNUSED(h); UNUSED(its); }
__weak void HAL_FDCAN_TxBufferCompleteCallback(FDCAN_HandleTypeDef *h, uint32_t b) { UNUSED(h); UNUSED(b); }
__weak void HAL_FDCAN_ErrorStatusCallback(FDCAN_HandleTypeDef *h, uint32_t its) { UNUSED(h); UNUSED(its); }
void HAL_FDCAN_IRQHandler(FDCAN_HandleTypeDef *h) { UNUSED(h); }      /* shim tự gọi callback */

static const char *const k_port[3] = {"FDCAN1", "FDCAN2", "FDCAN3"};
#define NSTD 28
#define NEXT 8
#define FIFO_N 3

typedef struct { FDCAN_RxHeaderTypeDef hdr; uint8_t data[8]; } fmsg_t;
typedef struct {
    FDCAN_HandleTypeDef *h;
    int idx, registered, linked, started;
    uint32_t it, bitrate, nm_std, nm_ext, rej_rtr_std, rej_rtr_ext;
    FDCAN_FilterTypeDef std[NSTD], ext[NEXT];
    uint8_t std_on[NSTD], ext_on[NEXT];
    fmsg_t fifo[2][FIFO_N];
    int fcount[2], fhead[2];
} fd_t;
static fd_t s_fd[3];

static int fd_idx(const FDCAN_HandleTypeDef *h)
{
    ptrdiff_t i;
    if (h == NULL || h->Instance == NULL) return -1;
    i = h->Instance - vhal_stm32_fdcan;
#if defined(STM32G474xx)
    return (i >= 0 && i < 3) ? (int)i : -1;
#elif defined(VHAL_STM32HX)
    return (i >= 0 && i < 2) ? (int)i : -1;     /* M6: H743/H563 FDCAN1/2 */
#else
    return i == 0 ? 0 : -1;
#endif
}

static int dlc_bytes(uint32_t dlc)
{
    static const int t[16] = {0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64};
    return t[(dlc >> VHAL_FDCAN_DLC_SHIFT) & 0xFu];
}

/* 1 nếu khớp bộ lọc f; *cfg = FilterConfig */
static int flt_match(const FDCAN_FilterTypeDef *f, uint32_t id)
{
    switch (f->FilterType) {
    case FDCAN_FILTER_MASK:  return (id & f->FilterID2) == (f->FilterID1 & f->FilterID2);
    case FDCAN_FILTER_DUAL:  return id == f->FilterID1 || id == f->FilterID2;
    default:                 return id >= f->FilterID1 && id <= f->FilterID2;     /* RANGE */
    }
}

/* trả về fifo 0/1, hoặc -1 nếu bị loại; *fidx = chỉ số bộ lọc khớp (0x7F nếu không khớp) */
static int accept(fd_t *d, const vhal_can_frame_t *f, uint32_t *fidx)
{
    int i, n = f->ext ? NEXT : NSTD;
    const FDCAN_FilterTypeDef *tab = f->ext ? d->ext : d->std;
    const uint8_t *on = f->ext ? d->ext_on : d->std_on;
    if (f->rtr && (f->ext ? d->rej_rtr_ext : d->rej_rtr_std)) return -1;
    for (i = 0; i < n; i++) {
        if (!on[i] || !flt_match(&tab[i], f->id)) continue;
        *fidx = (uint32_t)i;
        switch (tab[i].FilterConfig) {
        case FDCAN_FILTER_TO_RXFIFO0: case FDCAN_FILTER_TO_RXFIFO0_HP: return 0;
        case FDCAN_FILTER_TO_RXFIFO1: case FDCAN_FILTER_TO_RXFIFO1_HP: return 1;
        case FDCAN_FILTER_REJECT: return -1;
        default: continue;                                  /* DISABLE / HP: xét bộ lọc sau */
        }
    }
    *fidx = 0x7Fu;
    {
        uint32_t nm = f->ext ? d->nm_ext : d->nm_std;
        return nm == FDCAN_ACCEPT_IN_RX_FIFO0 ? 0 : nm == FDCAN_ACCEPT_IN_RX_FIFO1 ? 1 : -1;
    }
}

static void rx_frame(fd_t *d, const vhal_can_frame_t *f)
{
    uint32_t fidx = 0;
    int fifo = accept(d, f, &fidx), slot;
    fmsg_t *m;
    uint32_t its;
    if (fifo < 0) return;
    if (d->fcount[fifo] >= FIFO_N) {                         /* chế độ blocking (mặc định): mất khung mới */
        its = fifo ? FDCAN_IT_RX_FIFO1_MESSAGE_LOST : FDCAN_IT_RX_FIFO0_MESSAGE_LOST;
        if (d->it & its) {
            if (fifo) HAL_FDCAN_RxFifo1Callback(d->h, its);
            else HAL_FDCAN_RxFifo0Callback(d->h, its);
        }
        return;
    }
    slot = (d->fhead[fifo] + d->fcount[fifo]) % FIFO_N;
    m = &d->fifo[fifo][slot];
    memset(m, 0, sizeof *m);
    m->hdr.Identifier = f->id;
    m->hdr.IdType = f->ext ? FDCAN_EXTENDED_ID : FDCAN_STANDARD_ID;
    m->hdr.RxFrameType = f->rtr ? FDCAN_REMOTE_FRAME : FDCAN_DATA_FRAME;
    m->hdr.DataLength = (uint32_t)(f->dlc > 8 ? 8 : f->dlc) << VHAL_FDCAN_DLC_SHIFT;
    m->hdr.FilterIndex = fidx;
    m->hdr.IsFilterMatchingFrame = fidx == 0x7Fu ? 1u : 0u;
    m->hdr.RxTimestamp = (uint32_t)(vhal_millis() & 0xFFFFu);
    if (!f->rtr) memcpy(m->data, f->data, (size_t)dlc_bytes(m->hdr.DataLength));
    d->fcount[fifo]++;
    its = 0;
    if (d->it & (fifo ? FDCAN_IT_RX_FIFO1_NEW_MESSAGE : FDCAN_IT_RX_FIFO0_NEW_MESSAGE))
        its |= fifo ? FDCAN_IT_RX_FIFO1_NEW_MESSAGE : FDCAN_IT_RX_FIFO0_NEW_MESSAGE;
    if (d->fcount[fifo] == FIFO_N && (d->it & (fifo ? FDCAN_IT_RX_FIFO1_FULL : FDCAN_IT_RX_FIFO0_FULL)))
        its |= fifo ? FDCAN_IT_RX_FIFO1_FULL : FDCAN_IT_RX_FIFO0_FULL;
    if (its) {
        if (fifo) HAL_FDCAN_RxFifo1Callback(d->h, its);
        else HAL_FDCAN_RxFifo0Callback(d->h, its);
    }
}

static void bus_in(const vhal_can_frame_t *f, const char *what, void *ctx)
{
    fd_t *d = (fd_t *)ctx;
    UNUSED(what);
    vhal_isr_enter();
    if (d->h != NULL && d->started && f != NULL) {
        uint32_t mode = d->h->Init.Mode;
        if (mode != FDCAN_MODE_INTERNAL_LOOPBACK) rx_frame(d, f);
    }
    vhal_isr_exit();
}

static uint32_t bitrate_of(const FDCAN_HandleTypeDef *h)
{
    static const uint32_t cdiv[16] = {1, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30};
    uint32_t pre = h->Init.NominalPrescaler ? h->Init.NominalPrescaler : 1u;
    uint32_t tq = 1u + h->Init.NominalTimeSeg1 + h->Init.NominalTimeSeg2;
#if defined(VHAL_STM32H7)
    /* M6 (41.9): H7 FDCANSEL = HSE (8 MHz MCO ST-LINK, mặc định reset) | PLL1Q | PLL2Q */
    uint32_t k = vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_PLL ? vhal_stm32_pllq_hz
               : vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_PLL2 ? vhal_stm32_pll2q_hz
               : vhal_stm32_hse_on ? 8000000u : 0u;              /* HSE tắt -> [fdcan_clock_off] */
#elif defined(VHAL_STM32H5)
    /* M6 (41.10): H5 FDCANSEL = HSE (8 MHz MCO ST-LINK, mặc định reset) | PLL1Q | PLL2Q */
    uint32_t k = vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_PLL1Q ? vhal_stm32_pllq_hz
               : vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_PLL2Q ? vhal_stm32_pll2q_hz
               : vhal_stm32_hse_on ? 8000000u : 0u;              /* HSE tắt -> [fdcan_clock_off] */
#else
    uint32_t k = vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_HSE ? 24000000u
               : vhal_stm32_fdcan_clksel == RCC_FDCANCLKSOURCE_PLL ? vhal_stm32_pllq_hz : HAL_RCC_GetPCLK1Freq();
#endif
    return k / cdiv[h->Init.ClockDivider & 0xFu] / (pre * tq);
}

static const char *mode_name(uint32_t m)
{
    return m == FDCAN_MODE_INTERNAL_LOOPBACK || m == FDCAN_MODE_EXTERNAL_LOOPBACK ? "loopback"
         : m == FDCAN_MODE_BUS_MONITORING ? "silent" : "normal";
}

HAL_StatusTypeDef HAL_FDCAN_Init(FDCAN_HandleTypeDef *h)
{
    int i = fd_idx(h);
    fd_t *d;
    if (i < 0) return HAL_ERROR;
    if (h->Init.NominalPrescaler == 0 || h->Init.NominalPrescaler > 512 || h->Init.NominalTimeSeg1 == 0
        || h->Init.NominalTimeSeg2 == 0) {
        h->ErrorCode |= HAL_FDCAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    if (h->Init.FrameFormat != FDCAN_FRAME_CLASSIC)
        vhal_warn_once("stm32:fdcan:fd", "%s: FrameFormat CAN FD chi mo phong khung classic (DLC <= 8, khong BRS) "
                       "[fdcan_fd_unsupported]", k_port[i]);
    HAL_FDCAN_MspInit(h);
    d = &s_fd[i];
    vhal_isr_enter();
    {
        int reg = d->registered;
        memset(d, 0, sizeof *d);
        d->registered = reg;
    }
    d->h = h;
    d->idx = i;
    d->nm_std = d->nm_ext = FDCAN_ACCEPT_IN_RX_FIFO0;
    h->Instance->NBTP = ((h->Init.NominalPrescaler - 1u) << 16) | ((h->Init.NominalTimeSeg1 - 1u) << 8)
                      | (h->Init.NominalTimeSeg2 - 1u);
    h->Instance->ECR = 0;
    h->ErrorCode = HAL_FDCAN_ERROR_NONE;
    h->State = HAL_FDCAN_STATE_READY;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_DeInit(FDCAN_HandleTypeDef *h)
{
    if (fd_idx(h) < 0) return HAL_ERROR;
    (void)HAL_FDCAN_Stop(h);
    HAL_FDCAN_MspDeInit(h);
    h->State = HAL_FDCAN_STATE_RESET;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_ConfigFilter(FDCAN_HandleTypeDef *h, const FDCAN_FilterTypeDef *f)
{
    int i = fd_idx(h);
    fd_t *d;
    uint32_t max;
    if (i < 0 || f == NULL) return HAL_ERROR;
    d = &s_fd[i];
    max = f->IdType == FDCAN_EXTENDED_ID ? NEXT : NSTD;
    if (f->FilterIndex >= max) {
        h->ErrorCode |= HAL_FDCAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    vhal_isr_enter();
    if (f->IdType == FDCAN_EXTENDED_ID) {
        d->ext[f->FilterIndex] = *f;
        d->ext_on[f->FilterIndex] = f->FilterConfig != FDCAN_FILTER_DISABLE;
    } else {
        d->std[f->FilterIndex] = *f;
        d->std_on[f->FilterIndex] = f->FilterConfig != FDCAN_FILTER_DISABLE;
    }
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_ConfigGlobalFilter(FDCAN_HandleTypeDef *h, uint32_t nms, uint32_t nme, uint32_t rrs,
                                               uint32_t rre)
{
    int i = fd_idx(h);
    if (i < 0) return HAL_ERROR;
    s_fd[i].nm_std = nms;
    s_fd[i].nm_ext = nme;
    s_fd[i].rej_rtr_std = rrs;
    s_fd[i].rej_rtr_ext = rre;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_ConfigTxDelayCompensation(FDCAN_HandleTypeDef *h, uint32_t o, uint32_t f)
{
    UNUSED(o); UNUSED(f);
    return fd_idx(h) < 0 ? HAL_ERROR : HAL_OK;
}
HAL_StatusTypeDef HAL_FDCAN_EnableTxDelayCompensation(FDCAN_HandleTypeDef *h) { return fd_idx(h) < 0 ? HAL_ERROR : HAL_OK; }

HAL_StatusTypeDef HAL_FDCAN_Start(FDCAN_HandleTypeDef *h)
{
    int i = fd_idx(h);
    fd_t *d;
    if (i < 0) return HAL_ERROR;
    if (h->State != HAL_FDCAN_STATE_READY) {
        h->ErrorCode |= HAL_FDCAN_ERROR_NOT_READY;
        return HAL_ERROR;
    }
    d = &s_fd[i];
    d->bitrate = bitrate_of(h);
    if (d->bitrate == 0) {
        vhal_warn_once("stm32:fdcan:clockoff", "%s: nguon clock nhan FDCAN chua chay (PLL chua bat hoac DIVQ tat): "
                       "khung se khong duoc gui [fdcan_clock_off]", k_port[i]);
    }
    if (!d->registered) {
        vhal_link_can_handler(k_port[i], bus_in, d);
        d->registered = 1;
    }
    d->linked = vhal_link_can_cfg(k_port[i], NULL, NULL, d->bitrate, mode_name(h->Init.Mode));
    d->started = 1;
    h->State = HAL_FDCAN_STATE_BUSY;
    if (!d->linked && h->Init.Mode == FDCAN_MODE_NORMAL) {
        char key[40];
        snprintf(key, sizeof key, "stm32:fdcan:nolink:%d", i + 1);
        vhal_warn_deferred(key, "%s khong co transceiver/day CAN sang board khac: khung gui di khong ai nhan",
                           k_port[i]);
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_Stop(FDCAN_HandleTypeDef *h)
{
    int i = fd_idx(h);
    if (i < 0) return HAL_ERROR;
    s_fd[i].started = 0;
    h->State = HAL_FDCAN_STATE_READY;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_AddMessageToTxFifoQ(FDCAN_HandleTypeDef *h, const FDCAN_TxHeaderTypeDef *hd,
                                                const uint8_t *data)
{
    int i = fd_idx(h), n;
    fd_t *d;
    vhal_can_frame_t f;
    if (i < 0 || hd == NULL) return HAL_ERROR;
    d = &s_fd[i];
    if (!d->started) {
        h->ErrorCode |= HAL_FDCAN_ERROR_NOT_STARTED;
        return HAL_ERROR;
    }
    if (d->bitrate == 0) return HAL_OK;          /* [fdcan_clock_off]: không lên bus */
    n = dlc_bytes(hd->DataLength);
    if (n > 8 || hd->FDFormat == FDCAN_FD_CAN || hd->BitRateSwitch == FDCAN_BRS_ON) {
        vhal_warn_once("stm32:fdcan:fdframe", "%s: khung CAN FD (%d byte%s) chua mo phong, khong gui "
                       "[fdcan_fd_unsupported]", k_port[i], n, hd->BitRateSwitch == FDCAN_BRS_ON ? ", BRS" : "");
        return HAL_OK;
    }
    if ((hd->IdType == FDCAN_STANDARD_ID && hd->Identifier > 0x7FFu) || hd->Identifier > 0x1FFFFFFFu) {
        h->ErrorCode |= HAL_FDCAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    memset(&f, 0, sizeof f);
    f.id = hd->Identifier;
    f.ext = hd->IdType == FDCAN_EXTENDED_ID;
    f.rtr = hd->TxFrameType == FDCAN_REMOTE_FRAME;
    f.dlc = n;
    if (!f.rtr && data != NULL) memcpy(f.data, data, (size_t)n);
    vhal_isr_enter();
    if (h->Init.Mode == FDCAN_MODE_INTERNAL_LOOPBACK || h->Init.Mode == FDCAN_MODE_EXTERNAL_LOOPBACK) {
        rx_frame(d, &f);
    }
    if (h->Init.Mode != FDCAN_MODE_INTERNAL_LOOPBACK && h->Init.Mode != FDCAN_MODE_BUS_MONITORING && d->linked)
        vhal_link_can_tx(k_port[i], f.id, f.ext, f.rtr, f.dlc, f.data);
    h->LatestTxFifoQRequest = FDCAN_TX_BUFFER0;
    if (d->it & FDCAN_IT_TX_COMPLETE) HAL_FDCAN_TxBufferCompleteCallback(h, FDCAN_TX_BUFFER0);
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_GetRxMessage(FDCAN_HandleTypeDef *h, uint32_t loc, FDCAN_RxHeaderTypeDef *hd, uint8_t *data)
{
    int i = fd_idx(h), fifo;
    fd_t *d;
    fmsg_t *m;
    if (i < 0) return HAL_ERROR;
    if (loc != FDCAN_RX_FIFO0 && loc != FDCAN_RX_FIFO1) {
        h->ErrorCode |= HAL_FDCAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    d = &s_fd[i];
    fifo = loc == FDCAN_RX_FIFO1;
    vhal_isr_enter();
    if (d->fcount[fifo] == 0) {
        vhal_isr_exit();
        h->ErrorCode |= HAL_FDCAN_ERROR_FIFO_EMPTY;
        return HAL_ERROR;
    }
    m = &d->fifo[fifo][d->fhead[fifo]];
    if (hd) *hd = m->hdr;
    if (data) memcpy(data, m->data, (size_t)dlc_bytes(m->hdr.DataLength));
    d->fhead[fifo] = (d->fhead[fifo] + 1) % FIFO_N;
    d->fcount[fifo]--;
    vhal_isr_exit();
    return HAL_OK;
}

uint32_t HAL_FDCAN_GetRxFifoFillLevel(const FDCAN_HandleTypeDef *h, uint32_t fifo)
{
    int i = fd_idx(h);
    return i < 0 ? 0u : (uint32_t)s_fd[i].fcount[fifo == FDCAN_RX_FIFO1];
}
uint32_t HAL_FDCAN_GetTxFifoFreeLevel(const FDCAN_HandleTypeDef *h) { return fd_idx(h) < 0 ? 0u : 3u; }
uint32_t HAL_FDCAN_GetLatestTxFifoQRequestBuffer(const FDCAN_HandleTypeDef *h) { return h ? h->LatestTxFifoQRequest : 0u; }

HAL_StatusTypeDef HAL_FDCAN_GetErrorCounters(const FDCAN_HandleTypeDef *h, FDCAN_ErrorCountersTypeDef *c)
{
    if (fd_idx(h) < 0 || c == NULL) return HAL_ERROR;
    memset(c, 0, sizeof *c);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_GetProtocolStatus(const FDCAN_HandleTypeDef *h, FDCAN_ProtocolStatusTypeDef *p)
{
    if (fd_idx(h) < 0 || p == NULL) return HAL_ERROR;
    memset(p, 0, sizeof *p);
    p->LastErrorCode = 7u;               /* NO_CHANGE */
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_ActivateNotification(FDCAN_HandleTypeDef *h, uint32_t its, uint32_t buf)
{
    int i = fd_idx(h);
    UNUSED(buf);
    if (i < 0) return HAL_ERROR;
    s_fd[i].it |= its;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_FDCAN_DeactivateNotification(FDCAN_HandleTypeDef *h, uint32_t its)
{
    int i = fd_idx(h);
    if (i < 0) return HAL_ERROR;
    s_fd[i].it &= ~its;
    return HAL_OK;
}

HAL_FDCAN_StateTypeDef HAL_FDCAN_GetState(const FDCAN_HandleTypeDef *h) { return h ? h->State : HAL_FDCAN_STATE_RESET; }
uint32_t HAL_FDCAN_GetError(const FDCAN_HandleTypeDef *h) { return h ? h->ErrorCode : 0u; }
#endif /* VHAL_STM32G4 */
