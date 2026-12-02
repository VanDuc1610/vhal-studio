/*
 * stm32_bus.c — G3 (PROJECT_SPEC 25.3): I2C slave và bxCAN của STM32 qua dây sang board khác.
 *
 * I2C slave: master ở board khác gửi giao dịch (i2c_req) tới địa chỉ OwnAddress1 của node này. Luồng nhận gọi
 * slave_fn trong khóa ngắt (như ngắt EV của I2C): AddrCallback (chế độ Listen), byte vào bộ đệm đã đặt bằng
 * Slave_Receive_IT / Seq_Receive_IT, byte trả lấy từ Slave_Transmit_IT / Seq_Transmit_IT, rồi STOP
 * (SlaveRx/TxCplt, ListenCplt). Slave chưa bật (không Listen, không IT đặt sẵn) -> NACK như chip.
 *
 * bxCAN: bitrate tính từ thanh ghi như chip (PCLK1 / (Prescaler × (1 + BS1 + BS2))); bộ lọc 28 bank (32/16 bit,
 * mask/list) áp dụng thật; FIFO 3 khung/FIFO (tràn: FOV, khóa hay ghi đè theo ReceiveFifoLocked); 3 mailbox
 * gửi, xong sau thời gian khung; lỗi ACK (không ai nhận) tăng TEC 8 tới error passive (128) như chip.
 */
#include "stm32f4xx_hal.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stddef.h>
#include <stdio.h>
#include <string.h>

CAN_TypeDef vhal_stm32_can[2];

/* ======================================================================= */
/* I2C slave                                                                */
/* ======================================================================= */
__weak void HAL_I2C_SlaveTxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_SlaveRxCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_AddrCallback(I2C_HandleTypeDef *hi2c, uint8_t TransferDirection, uint16_t AddrMatchCode)
{
    UNUSED(hi2c); UNUSED(TransferDirection); UNUSED(AddrMatchCode);
}
__weak void HAL_I2C_ListenCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
__weak void HAL_I2C_AbortCpltCallback(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }
void HAL_I2C_ErrorCallback(I2C_HandleTypeDef *hi2c);

static const char *const k_i2c_port[3] = {"I2C1", "I2C2", "I2C3"};

typedef struct {
    I2C_HandleTypeDef *h;
    int registered, cfg_sent, listen;
    uint8_t *rx;
    uint16_t rx_size, rx_got;
    int rx_armed, rx_block;
    volatile int rx_done;
    uint8_t *tx;
    uint16_t tx_size, tx_pos;
    int tx_armed, tx_block;
    volatile int tx_done;
} i2cs_t;
static i2cs_t s_i2cs[3];

static int i2c_idx(const I2C_HandleTypeDef *h)
{
    ptrdiff_t i;
    if (h == NULL || h->Instance == NULL) return -1;
    i = h->Instance - vhal_stm32_i2c;
    return (i >= 0 && i < 3) ? (int)i : -1;
}

const char *vhal_stm32_i2c_port(const I2C_HandleTypeDef *h)
{
    int i = i2c_idx(h);
    return i < 0 ? NULL : k_i2c_port[i];
}

static uint32_t i2c_hz(const I2C_HandleTypeDef *h)
{
#if defined(VHAL_STM32L4)
    UNUSED(h);
    return 100000u;                              /* L4: tốc độ nằm trong TIMINGR, không tách được đơn giản */
#else
    return h->Init.ClockSpeed ? h->Init.ClockSpeed : 100000u;
#endif
}

static int own7(const I2C_HandleTypeDef *h) { return (int)((h->Init.OwnAddress1 >> 1) & 0x7Fu); }

/* HAL_I2C_Init gọi: bus có dây -> phát i2c_cfg (chưa nghe) */
void vhal_stm32_i2c_init_link(I2C_HandleTypeDef *h)
{
    int i = i2c_idx(h);
    if (i < 0 || !vhal_link_i2c_has(k_i2c_port[i])) return;
    s_i2cs[i].h = h;
    s_i2cs[i].cfg_sent = 0;
    s_i2cs[i].listen = 0;
    s_i2cs[i].rx_armed = s_i2cs[i].tx_armed = 0;
    h->State = HAL_I2C_STATE_READY;
    vhal_link_i2c_cfg(k_i2c_port[i], NULL, NULL, i2c_hz(h), -1);
}

static int slave_fn(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx);

/* Bật slave lần đầu: đăng ký với lõi + phát i2c_cfg có địa chỉ */
static i2cs_t *slave_enable(I2C_HandleTypeDef *h)
{
    int i = i2c_idx(h);
    i2cs_t *st;
    if (i < 0) return NULL;
    st = &s_i2cs[i];
    st->h = h;
    if (!vhal_link_i2c_has(k_i2c_port[i])) {
        char key[32];
        snprintf(key, sizeof key, "stm32:i2cslave:%d", i + 1);
        vhal_warn_once(key, "I2C%d dang lam slave (0x%02X) nhung bus I2C%d khong co day sang board khac: "
                       "khong master nao goi duoc", i + 1, own7(h), i + 1);
        return st;
    }
    if (!st->registered) {
        vhal_link_i2c_slave(k_i2c_port[i], slave_fn, st);
        st->registered = 1;
    }
    if (!st->cfg_sent) {
        vhal_link_i2c_cfg(k_i2c_port[i], NULL, NULL, i2c_hz(h), own7(h));
        st->cfg_sent = 1;
    }
    return st;
}

static void set_state(i2cs_t *st)
{
    I2C_HandleTypeDef *h = st->h;
    if (st->listen) h->State = st->rx_armed ? HAL_I2C_STATE_BUSY_RX_LISTEN : st->tx_armed ? HAL_I2C_STATE_BUSY_TX_LISTEN
                                                                                             : HAL_I2C_STATE_LISTEN;
    else h->State = st->rx_armed ? HAL_I2C_STATE_BUSY_RX : st->tx_armed ? HAL_I2C_STATE_BUSY_TX : HAL_I2C_STATE_READY;
}

static void feed_rx(i2cs_t *st, const uint8_t *w, size_t wl)
{
    size_t k;
    for (k = 0; k < wl; k++) {
        if (!st->rx_armed || st->rx_got >= st->rx_size) continue;       /* không đặt bộ đệm: byte bị bỏ */
        st->rx[st->rx_got++] = w[k];
        st->h->XferCount = (uint16_t)(st->rx_size - st->rx_got);
        if (st->rx_got >= st->rx_size) {
            st->rx_armed = 0;
            set_state(st);
            if (st->rx_block) st->rx_done = 1;
            else HAL_I2C_SlaveRxCpltCallback(st->h);                    /* có thể đặt lại bộ đệm */
        }
    }
}

static void feed_tx(i2cs_t *st, uint8_t *r, size_t rl)
{
    size_t k;
    for (k = 0; k < rl; k++) {
        if (!st->tx_armed || st->tx_pos >= st->tx_size) {
            r[k] = 0xFFu;                                               /* bus kéo lên */
            continue;
        }
        r[k] = st->tx[st->tx_pos++];
        st->h->XferCount = (uint16_t)(st->tx_size - st->tx_pos);
        if (st->tx_pos >= st->tx_size) {
            st->tx_armed = 0;
            set_state(st);
            if (st->tx_block) st->tx_done = 1;
            else HAL_I2C_SlaveTxCpltCallback(st->h);
        }
    }
}

/* STOP: nhận dở -> lỗi AF; gửi dở (master NACK sớm) -> chế độ thường coi là xong như HAL F4 */
static void stop_cond(i2cs_t *st, int was_listen)
{
    I2C_HandleTypeDef *h = st->h;
    if (st->rx_armed && st->rx_got > 0 && st->rx_got < st->rx_size) {
        st->rx_armed = 0;
        h->ErrorCode |= HAL_I2C_ERROR_AF;
        if (st->rx_block) st->rx_done = -1;
        else HAL_I2C_ErrorCallback(h);
    }
    if (st->tx_armed && st->tx_pos > 0 && st->tx_pos < st->tx_size) {
        st->tx_armed = 0;
        if (st->tx_block) st->tx_done = 1;
        else if (!was_listen) HAL_I2C_SlaveTxCpltCallback(h);
    }
    if (was_listen) {
        st->listen = 0;
        st->rx_armed = st->tx_armed = 0;
        set_state(st);
        HAL_I2C_ListenCpltCallback(h);                                 /* thường gọi lại EnableListen_IT */
    } else {
        set_state(st);
    }
}

static int slave_fn(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx)
{
    i2cs_t *st = (i2cs_t *)ctx;
    int ack = 0;
    vhal_isr_enter();
    if (st->h != NULL && st->listen) {
        uint16_t own = (uint16_t)st->h->Init.OwnAddress1;
        ack = 1;
        if (wl > 0 || rl == 0) {
            HAL_I2C_AddrCallback(st->h, I2C_DIRECTION_TRANSMIT, own);
            feed_rx(st, w, wl);
        }
        if (rl > 0) {
            HAL_I2C_AddrCallback(st->h, I2C_DIRECTION_RECEIVE, own);
            feed_tx(st, r, rl);
        }
        stop_cond(st, 1);
    } else if (st->h != NULL && (st->rx_armed || st->tx_armed)) {
        ack = 1;
        feed_rx(st, w, wl);
        if (rl > 0) feed_tx(st, r, rl);
        stop_cond(st, 0);
    }
    vhal_isr_exit();
    return ack;
}

HAL_I2C_StateTypeDef HAL_I2C_GetState(I2C_HandleTypeDef *hi2c) { return hi2c ? hi2c->State : HAL_I2C_STATE_RESET; }

static HAL_StatusTypeDef arm_rx(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, int seq, int block)
{
    i2cs_t *st;
    if (p == NULL || n == 0 || (st = slave_enable(h)) == NULL) return HAL_ERROR;
    vhal_isr_enter();
    if (st->rx_armed) {
        vhal_isr_exit();
        return HAL_BUSY;
    }
    st->rx = p;
    st->rx_size = n;
    st->rx_got = 0;
    st->rx_armed = 1;
    st->rx_block = block;
    st->rx_done = 0;
    h->pBuffPtr = p;
    h->XferSize = h->XferCount = n;
    h->ErrorCode = HAL_I2C_ERROR_NONE;
    UNUSED(seq);
    set_state(st);
    vhal_isr_exit();
    return HAL_OK;
}

static HAL_StatusTypeDef arm_tx(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, int seq, int block)
{
    i2cs_t *st;
    if (p == NULL || n == 0 || (st = slave_enable(h)) == NULL) return HAL_ERROR;
    vhal_isr_enter();
    if (st->tx_armed) {
        vhal_isr_exit();
        return HAL_BUSY;
    }
    st->tx = p;
    st->tx_size = n;
    st->tx_pos = 0;
    st->tx_armed = 1;
    st->tx_block = block;
    st->tx_done = 0;
    h->pBuffPtr = p;
    h->XferSize = h->XferCount = n;
    h->ErrorCode = HAL_I2C_ERROR_NONE;
    UNUSED(seq);
    set_state(st);
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_I2C_Slave_Receive_IT(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n) { return arm_rx(h, p, n, 0, 0); }
HAL_StatusTypeDef HAL_I2C_Slave_Transmit_IT(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n) { return arm_tx(h, p, n, 0, 0); }
HAL_StatusTypeDef HAL_I2C_Slave_Receive_DMA(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n) { return arm_rx(h, p, n, 0, 0); }
HAL_StatusTypeDef HAL_I2C_Slave_Transmit_DMA(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n) { return arm_tx(h, p, n, 0, 0); }
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Receive_IT(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t o)
{
    if (h) h->XferOptions = o;
    return arm_rx(h, p, n, 1, 0);
}
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Transmit_IT(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t o)
{
    if (h) h->XferOptions = o;
    return arm_tx(h, p, n, 1, 0);
}
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Receive_DMA(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t o)
{
    return HAL_I2C_Slave_Seq_Receive_IT(h, p, n, o);
}
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Transmit_DMA(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t o)
{
    return HAL_I2C_Slave_Seq_Transmit_IT(h, p, n, o);
}

HAL_StatusTypeDef HAL_I2C_EnableListen_IT(I2C_HandleTypeDef *h)
{
    i2cs_t *st = slave_enable(h);
    if (st == NULL) return HAL_ERROR;
    vhal_isr_enter();
    st->listen = 1;
    set_state(st);
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_I2C_DisableListen_IT(I2C_HandleTypeDef *h)
{
    int i = i2c_idx(h);
    if (i < 0) return HAL_ERROR;
    vhal_isr_enter();
    s_i2cs[i].listen = 0;
    if (s_i2cs[i].h) set_state(&s_i2cs[i]);
    vhal_isr_exit();
    return HAL_OK;
}

/* Chặn tới khi master gửi/đọc đủ hoặc hết Timeout (ms) */
static HAL_StatusTypeDef wait_slave(I2C_HandleTypeDef *h, volatile int *done, int *armed, uint32_t timeout)
{
    uint32_t t0 = HAL_GetTick();
    while (*done == 0) {
        if (timeout != HAL_MAX_DELAY && HAL_GetTick() - t0 >= timeout) {
            vhal_isr_enter();
            *armed = 0;
            h->State = HAL_I2C_STATE_READY;
            vhal_isr_exit();
            return HAL_TIMEOUT;
        }
        HAL_Delay(1);
    }
    return *done > 0 ? HAL_OK : HAL_ERROR;
}

HAL_StatusTypeDef HAL_I2C_Slave_Receive(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t t)
{
    int i = i2c_idx(h);
    HAL_StatusTypeDef r = arm_rx(h, p, n, 0, 1);
    if (r != HAL_OK || i < 0) return r;
    return wait_slave(h, &s_i2cs[i].rx_done, &s_i2cs[i].rx_armed, t);
}

HAL_StatusTypeDef HAL_I2C_Slave_Transmit(I2C_HandleTypeDef *h, uint8_t *p, uint16_t n, uint32_t t)
{
    int i = i2c_idx(h);
    HAL_StatusTypeDef r = arm_tx(h, p, n, 0, 1);
    if (r != HAL_OK || i < 0) return r;
    return wait_slave(h, &s_i2cs[i].tx_done, &s_i2cs[i].tx_armed, t);
}

/* ======================================================================= */
/* bxCAN                                                                    */
/* ======================================================================= */
__weak void HAL_CAN_MspInit(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_MspDeInit(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_RxFifo0FullCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_RxFifo1MsgPendingCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_RxFifo1FullCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
__weak void HAL_CAN_ErrorCallback(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }
void HAL_CAN_IRQHandler(CAN_HandleTypeDef *hcan) { UNUSED(hcan); }    /* shim tự gọi callback */

static const char *const k_can_port[2] = {"CAN1", "CAN2"};
#define CAN_BANKS 28

typedef struct { CAN_RxHeaderTypeDef hdr; uint8_t data[8]; } canmsg_t;
typedef struct cans cans_t;
typedef struct { cans_t *c; int box; vhal_ptimer_t *t; vhal_can_frame_t f; int no_ack; } canbox_t;
struct cans {
    CAN_HandleTypeDef *h;
    int idx, registered, linked;
    uint32_t it, bitrate;
    canmsg_t fifo[2][3];
    int fcount[2], fhead[2];
    int tec, rec;
    uint32_t busy;                                  /* bit i = mailbox i đang gửi */
    canbox_t box[3];
};
static cans_t s_can[2];
static CAN_FilterTypeDef s_flt[CAN_BANKS];
static uint8_t s_flt_on[CAN_BANKS];
static uint32_t s_slave_start = 14;

static int can_idx(const CAN_HandleTypeDef *h)
{
    ptrdiff_t i;
    if (h == NULL || h->Instance == NULL) return -1;
    i = h->Instance - vhal_stm32_can;
    return (i >= 0 && i < 2) ? (int)i : -1;
}

static void esr_update(cans_t *c, uint32_t lec)
{
    uint32_t esr = ((uint32_t)c->tec << 16) | ((uint32_t)c->rec << 24) | (lec << 4);
    if (c->tec >= 96 || c->rec >= 96) esr |= 1u;            /* EWGF */
    if (c->tec >= 128 || c->rec >= 128) esr |= 2u;          /* EPVF */
    c->h->Instance->ESR = esr;
}

/* frame -> thanh ghi so khớp 32 bit / 16 bit của bxCAN */
static uint32_t reg32(const vhal_can_frame_t *f)
{
    return f->ext ? ((f->id << 3) | 4u | (f->rtr ? 2u : 0u)) : ((f->id << 21) | (f->rtr ? 2u : 0u));
}
static uint32_t reg16(const vhal_can_frame_t *f)
{
    uint32_t stid = f->ext ? (f->id >> 18) & 0x7FFu : f->id & 0x7FFu;
    uint32_t exid = f->ext ? (f->id >> 15) & 7u : 0u;
    return (stid << 5) | (f->rtr ? 0x10u : 0u) | (f->ext ? 8u : 0u) | exid;
}

/* 1 nếu bộ lọc của CAN này nhận khung; *fifo, *match = chỉ số bộ lọc */
static int can_accept(int idx, const vhal_can_frame_t *f, uint32_t *fifo, uint32_t *match)
{
    uint32_t b, lo = idx == 0 ? 0u : s_slave_start, hi = idx == 0 ? s_slave_start : CAN_BANKS, num = 0;
    uint32_t r32 = reg32(f), r16 = reg16(f);
    for (b = lo; b < hi; b++) {
        const CAN_FilterTypeDef *ft = &s_flt[b];
        uint32_t id32, m32, nfilt;
        int hit = 0;
        if (ft->FilterScale == CAN_FILTERSCALE_32BIT) nfilt = ft->FilterMode == CAN_FILTERMODE_IDLIST ? 2u : 1u;
        else nfilt = ft->FilterMode == CAN_FILTERMODE_IDLIST ? 4u : 2u;
        if (!s_flt_on[b]) {
            num += nfilt;
            continue;
        }
        if (ft->FilterScale == CAN_FILTERSCALE_32BIT) {
            id32 = ((ft->FilterIdHigh & 0xFFFFu) << 16) | (ft->FilterIdLow & 0xFFFFu);
            m32 = ((ft->FilterMaskIdHigh & 0xFFFFu) << 16) | (ft->FilterMaskIdLow & 0xFFFFu);
            if (ft->FilterMode == CAN_FILTERMODE_IDMASK) {
                hit = (r32 & m32 & ~1u) == (id32 & m32 & ~1u);
            } else {
                if ((r32 & ~1u) == (id32 & ~1u)) hit = 1;
                else if ((r32 & ~1u) == (m32 & ~1u)) { hit = 1; num++; }
            }
        } else {
            uint32_t a = ft->FilterIdLow & 0xFFFFu, bh = ft->FilterIdHigh & 0xFFFFu;
            uint32_t ma = ft->FilterMaskIdLow & 0xFFFFu, mb = ft->FilterMaskIdHigh & 0xFFFFu;
            if (ft->FilterMode == CAN_FILTERMODE_IDMASK) {
                if ((r16 & ma) == (a & ma)) hit = 1;
                else if ((r16 & mb) == (bh & mb)) { hit = 1; num++; }
            } else {
                uint32_t ids[4] = {a, ma, bh, mb}, k;
                for (k = 0; k < 4 && !hit; k++) if (r16 == ids[k]) { hit = 1; num += k; }
            }
        }
        if (hit) {
            *fifo = ft->FilterFIFOAssignment == CAN_FILTER_FIFO1 ? 1u : 0u;
            *match = num;
            return 1;
        }
        num += nfilt;
    }
    return 0;
}

static void can_error(cans_t *c, uint32_t code, uint32_t lec)
{
    CAN_HandleTypeDef *h = c->h;
    uint32_t set = 0;
    esr_update(c, lec);
    if ((c->it & CAN_IT_ERROR) && (c->it & CAN_IT_LAST_ERROR_CODE) && lec) set |= code;
    if ((c->it & CAN_IT_ERROR) && (c->it & CAN_IT_ERROR_WARNING) && (h->Instance->ESR & 1u)) set |= HAL_CAN_ERROR_EWG;
    if ((c->it & CAN_IT_ERROR) && (c->it & CAN_IT_ERROR_PASSIVE) && (h->Instance->ESR & 2u)) set |= HAL_CAN_ERROR_EPV;
    if (code == HAL_CAN_ERROR_RX_FOV0 || code == HAL_CAN_ERROR_RX_FOV1) set |= code;
    if (set) {
        h->ErrorCode |= set;
        HAL_CAN_ErrorCallback(h);
    }
}

/* lỗi ACK: TEC + 8, nhưng ở error passive lỗi ACK không tăng nữa (ngoại lệ của chuẩn CAN) */
static void can_no_ack(cans_t *c)
{
    if (c->tec < 128) c->tec += 8;
    can_error(c, HAL_CAN_ERROR_ACK, 3u);
}

/* Khung vào (bus hoặc loopback) — gọi trong khóa ngắt */
static void can_rx_frame(cans_t *c, const vhal_can_frame_t *f)
{
    CAN_HandleTypeDef *h = c->h;
    uint32_t fifo, match;
    int depth_before, tries;
    canmsg_t *m;
    if (h == NULL || h->State != HAL_CAN_STATE_LISTENING) return;
    if (c->rec > 0) c->rec--;
    if (!can_accept(c->idx, f, &fifo, &match)) {
        esr_update(c, 0);
        return;
    }
    if (c->fcount[fifo] >= 3) {                     /* tràn FIFO */
        if (h->Init.ReceiveFifoLocked != ENABLE) {   /* không khóa: khung mới ghi đè khung cuối */
            m = &c->fifo[fifo][(c->fhead[fifo] + 2) % 3];
            m->hdr.StdId = f->ext ? 0 : f->id;
            m->hdr.ExtId = f->ext ? f->id : 0;
            m->hdr.IDE = f->ext ? CAN_ID_EXT : CAN_ID_STD;
            m->hdr.RTR = f->rtr ? CAN_RTR_REMOTE : CAN_RTR_DATA;
            m->hdr.DLC = (uint32_t)f->dlc;
            m->hdr.FilterMatchIndex = match;
            m->hdr.Timestamp = 0;
            memcpy(m->data, f->data, 8);
        }
        if (c->it & (fifo ? CAN_IT_RX_FIFO1_OVERRUN : CAN_IT_RX_FIFO0_OVERRUN))
            can_error(c, fifo ? HAL_CAN_ERROR_RX_FOV1 : HAL_CAN_ERROR_RX_FOV0, 0);
        return;
    }
    m = &c->fifo[fifo][(c->fhead[fifo] + c->fcount[fifo]) % 3];
    m->hdr.StdId = f->ext ? 0 : f->id;
    m->hdr.ExtId = f->ext ? f->id : 0;
    m->hdr.IDE = f->ext ? CAN_ID_EXT : CAN_ID_STD;
    m->hdr.RTR = f->rtr ? CAN_RTR_REMOTE : CAN_RTR_DATA;
    m->hdr.DLC = (uint32_t)f->dlc;
    m->hdr.FilterMatchIndex = match;
    m->hdr.Timestamp = (uint32_t)(vhal_now_us() & 0xFFFFu);
    memcpy(m->data, f->data, 8);
    c->fcount[fifo]++;
    esr_update(c, 0);
    if (c->fcount[fifo] == 3 && (c->it & (fifo ? CAN_IT_RX_FIFO1_FULL : CAN_IT_RX_FIFO0_FULL))) {
        if (fifo) HAL_CAN_RxFifo1FullCallback(h);
        else HAL_CAN_RxFifo0FullCallback(h);
    }
    /* ngắt FMP còn bật chừng nào FIFO chưa rỗng: gọi lại khi callback đã đọc bớt */
    for (tries = 0; tries < 4 && c->fcount[fifo] > 0
                    && (c->it & (fifo ? CAN_IT_RX_FIFO1_MSG_PENDING : CAN_IT_RX_FIFO0_MSG_PENDING)); tries++) {
        depth_before = c->fcount[fifo];
        if (fifo) HAL_CAN_RxFifo1MsgPendingCallback(h);
        else HAL_CAN_RxFifo0MsgPendingCallback(h);
        if (c->fcount[fifo] >= depth_before) break;
    }
}

static void can_bus_in(const vhal_can_frame_t *f, const char *what, void *ctx)
{
    cans_t *c = (cans_t *)ctx;
    vhal_isr_enter();
    if (c->h != NULL && c->h->State == HAL_CAN_STATE_LISTENING) {
        if (f != NULL) {
            uint32_t mode = c->h->Init.Mode;
            if (mode != CAN_MODE_LOOPBACK && mode != CAN_MODE_SILENT_LOOPBACK) can_rx_frame(c, f);
        } else if (what != NULL && strcmp(what, "no_ack") == 0) {
            can_no_ack(c);
        }
    }
    vhal_isr_exit();
}

/* mailbox gửi xong sau thời gian khung (ngữ cảnh ngắt) */
static void box_done(void *arg)
{
    canbox_t *b = (canbox_t *)arg;
    cans_t *c = b->c;
    CAN_HandleTypeDef *h = c->h;
    uint32_t mode;
    if (h == NULL || !(c->busy & (1u << b->box))) return;
    c->busy &= ~(1u << b->box);
    mode = h->Init.Mode;
    if (mode == CAN_MODE_LOOPBACK || mode == CAN_MODE_SILENT_LOOPBACK) {
        can_rx_frame(c, &b->f);                       /* tự nhận khung của mình */
    } else if (b->no_ack) {
        can_no_ack(c);                                /* không có dây CAN: không ai ACK */
    } else if (c->tec > 0) {
        c->tec--;
        esr_update(c, 0);
    }
    if (c->it & CAN_IT_TX_MAILBOX_EMPTY) {
        if (b->box == 0) HAL_CAN_TxMailbox0CompleteCallback(h);
        else if (b->box == 1) HAL_CAN_TxMailbox1CompleteCallback(h);
        else HAL_CAN_TxMailbox2CompleteCallback(h);
    }
}

static uint32_t can_bitrate(const CAN_HandleTypeDef *h)
{
    uint32_t bs1 = ((h->Init.TimeSeg1 >> 16) & 0xFu) + 1u, bs2 = ((h->Init.TimeSeg2 >> 20) & 7u) + 1u;
    uint32_t pre = h->Init.Prescaler ? h->Init.Prescaler : 1u;
    return HAL_RCC_GetPCLK1Freq() / (pre * (1u + bs1 + bs2));
}

static const char *mode_name(uint32_t m)
{
    return m == CAN_MODE_LOOPBACK ? "loopback" : m == CAN_MODE_SILENT ? "silent"
         : m == CAN_MODE_SILENT_LOOPBACK ? "silent_loopback" : "normal";
}

HAL_StatusTypeDef HAL_CAN_Init(CAN_HandleTypeDef *hcan)
{
    int i = can_idx(hcan);
    cans_t *c;
    if (i < 0) return HAL_ERROR;
    if (hcan->Init.Prescaler == 0 || hcan->Init.Prescaler > 1024) return HAL_ERROR;
    HAL_CAN_MspInit(hcan);
    c = &s_can[i];
    vhal_isr_enter();
    c->h = hcan;
    c->idx = i;
    c->it = 0;
    c->fcount[0] = c->fcount[1] = c->fhead[0] = c->fhead[1] = 0;
    c->tec = c->rec = 0;
    c->busy = 0;
    hcan->Instance->BTR = hcan->Init.Mode | hcan->Init.SyncJumpWidth | hcan->Init.TimeSeg1 | hcan->Init.TimeSeg2
                        | (hcan->Init.Prescaler - 1u);
    hcan->Instance->ESR = 0;
    hcan->ErrorCode = HAL_CAN_ERROR_NONE;
    hcan->State = HAL_CAN_STATE_READY;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_DeInit(CAN_HandleTypeDef *hcan)
{
    if (can_idx(hcan) < 0) return HAL_ERROR;
    (void)HAL_CAN_Stop(hcan);
    HAL_CAN_MspDeInit(hcan);
    hcan->State = HAL_CAN_STATE_RESET;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_ConfigFilter(CAN_HandleTypeDef *hcan, const CAN_FilterTypeDef *f)
{
    if (can_idx(hcan) < 0 || f == NULL || f->FilterBank >= CAN_BANKS) {
        if (hcan) hcan->ErrorCode |= HAL_CAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    vhal_isr_enter();
    s_flt[f->FilterBank] = *f;
    s_flt_on[f->FilterBank] = f->FilterActivation == CAN_FILTER_ENABLE || f->FilterActivation == ENABLE;
    if (f->SlaveStartFilterBank > 0 && f->SlaveStartFilterBank <= CAN_BANKS) s_slave_start = f->SlaveStartFilterBank;
    vhal_isr_exit();
    vhal_warn_cancel("stm32:can:nofilter:1");
    vhal_warn_cancel("stm32:can:nofilter:2");
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_Start(CAN_HandleTypeDef *hcan)
{
    int i = can_idx(hcan), any = 0;
    uint32_t b, lo, hi;
    cans_t *c;
    if (i < 0) return HAL_ERROR;
    if (hcan->State != HAL_CAN_STATE_READY) {
        hcan->ErrorCode |= HAL_CAN_ERROR_NOT_READY;
        return HAL_ERROR;
    }
    c = &s_can[i];
    c->bitrate = can_bitrate(hcan);
    if (!c->registered) {
        vhal_link_can_handler(k_can_port[i], can_bus_in, c);
        c->registered = 1;
    }
    c->linked = vhal_link_can_cfg(k_can_port[i], NULL, NULL, c->bitrate, mode_name(hcan->Init.Mode));
    hcan->State = HAL_CAN_STATE_LISTENING;
    hcan->ErrorCode = HAL_CAN_ERROR_NONE;
    lo = i == 0 ? 0u : s_slave_start;
    hi = i == 0 ? s_slave_start : CAN_BANKS;
    for (b = lo; b < hi; b++) any |= s_flt_on[b];
    if (!any) {
        char key[32];
        snprintf(key, sizeof key, "stm32:can:nofilter:%d", i + 1);
        vhal_warn_deferred(key, "CAN%d chua bat bo loc nao (HAL_CAN_ConfigFilter): bxCAN se khong nhan khung nao", i + 1);
    }
    if (!c->linked && hcan->Init.Mode == CAN_MODE_NORMAL) {
        char key[32];
        snprintf(key, sizeof key, "stm32:can:nolink:%d", i + 1);
        vhal_warn_deferred(key, "CAN%d khong co transceiver/day CAN sang board khac: khung gui di khong ai nhan (loi ACK)",
                           i + 1);
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_Stop(CAN_HandleTypeDef *hcan)
{
    int i = can_idx(hcan), k;
    if (i < 0) return HAL_ERROR;
    vhal_isr_enter();
    for (k = 0; k < 3; k++) if (s_can[i].box[k].t) vhal_ptimer_stop(s_can[i].box[k].t);
    s_can[i].busy = 0;
    hcan->State = HAL_CAN_STATE_READY;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_RequestSleep(CAN_HandleTypeDef *hcan) { return can_idx(hcan) < 0 ? HAL_ERROR : HAL_OK; }
HAL_StatusTypeDef HAL_CAN_WakeUp(CAN_HandleTypeDef *hcan) { return can_idx(hcan) < 0 ? HAL_ERROR : HAL_OK; }

HAL_StatusTypeDef HAL_CAN_AddTxMessage(CAN_HandleTypeDef *hcan, const CAN_TxHeaderTypeDef *hd, const uint8_t aData[],
                                       uint32_t *pTxMailbox)
{
    int i = can_idx(hcan), box;
    cans_t *c;
    canbox_t *b;
    uint32_t mode, bits;
    if (i < 0 || hd == NULL) return HAL_ERROR;
    if (hcan->State != HAL_CAN_STATE_LISTENING) {
        hcan->ErrorCode |= HAL_CAN_ERROR_NOT_STARTED;
        return HAL_ERROR;
    }
    if (hd->DLC > 8 || (hd->IDE == CAN_ID_STD && hd->StdId > 0x7FFu) || (hd->IDE == CAN_ID_EXT && hd->ExtId > 0x1FFFFFFFu)) {
        hcan->ErrorCode |= HAL_CAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    c = &s_can[i];
    vhal_isr_enter();
    for (box = 0; box < 3 && (c->busy & (1u << box)); box++) { }
    if (box == 3) {
        vhal_isr_exit();
        hcan->ErrorCode |= HAL_CAN_ERROR_PARAM;                 /* HAL thật: hết mailbox trống */
        return HAL_ERROR;
    }
    b = &c->box[box];
    b->c = c;
    b->box = box;
    memset(&b->f, 0, sizeof b->f);
    b->f.ext = hd->IDE == CAN_ID_EXT;
    b->f.id = b->f.ext ? hd->ExtId : hd->StdId;
    b->f.rtr = hd->RTR == CAN_RTR_REMOTE;
    b->f.dlc = (int)hd->DLC;
    if (!b->f.rtr && aData != NULL) memcpy(b->f.data, aData, hd->DLC);
    mode = hcan->Init.Mode;
    b->no_ack = 0;
    if (mode == CAN_MODE_NORMAL) {
        if (c->linked) vhal_link_can_tx(k_can_port[i], b->f.id, b->f.ext, b->f.rtr, b->f.dlc, b->f.data);
        else b->no_ack = 1;
    }
    c->busy |= 1u << box;
    if (pTxMailbox) *pTxMailbox = 1u << box;
    if (b->t == NULL) b->t = vhal_ptimer_create(box_done, b, 1);
    bits = (b->f.ext ? 67u : 47u) + 8u * (b->f.rtr ? 0u : hd->DLC);
    vhal_ptimer_start(b->t, c->bitrate ? ((uint64_t)bits * 1000000u + c->bitrate - 1u) / c->bitrate : 100u, 0);
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_AbortTxRequest(CAN_HandleTypeDef *hcan, uint32_t boxes)
{
    int i = can_idx(hcan), k;
    if (i < 0) return HAL_ERROR;
    vhal_isr_enter();
    for (k = 0; k < 3; k++) {
        if ((boxes & (1u << k)) && (s_can[i].busy & (1u << k))) {
            if (s_can[i].box[k].t) vhal_ptimer_stop(s_can[i].box[k].t);
            s_can[i].busy &= ~(1u << k);
        }
    }
    vhal_isr_exit();
    return HAL_OK;
}

uint32_t HAL_CAN_GetTxMailboxesFreeLevel(const CAN_HandleTypeDef *hcan)
{
    int i = can_idx(hcan), k;
    uint32_t n = 0;
    if (i < 0) return 0;
    for (k = 0; k < 3; k++) if (!(s_can[i].busy & (1u << k))) n++;
    return n;
}

uint32_t HAL_CAN_IsTxMessagePending(const CAN_HandleTypeDef *hcan, uint32_t boxes)
{
    int i = can_idx(hcan);
    return i < 0 ? 0u : (s_can[i].busy & boxes) ? 1u : 0u;
}

HAL_StatusTypeDef HAL_CAN_GetRxMessage(CAN_HandleTypeDef *hcan, uint32_t fifo, CAN_RxHeaderTypeDef *hd, uint8_t aData[])
{
    int i = can_idx(hcan);
    cans_t *c;
    canmsg_t *m;
    if (i < 0 || fifo > 1 || hd == NULL) return HAL_ERROR;
    c = &s_can[i];
    vhal_isr_enter();
    if (c->fcount[fifo] == 0) {
        vhal_isr_exit();
        hcan->ErrorCode |= HAL_CAN_ERROR_PARAM;
        return HAL_ERROR;
    }
    m = &c->fifo[fifo][c->fhead[fifo]];
    *hd = m->hdr;
    if (aData != NULL) memcpy(aData, m->data, m->hdr.DLC > 8 ? 8 : m->hdr.DLC);
    c->fhead[fifo] = (c->fhead[fifo] + 1) % 3;
    c->fcount[fifo]--;
    vhal_isr_exit();
    return HAL_OK;
}

uint32_t HAL_CAN_GetRxFifoFillLevel(const CAN_HandleTypeDef *hcan, uint32_t fifo)
{
    int i = can_idx(hcan);
    return (i < 0 || fifo > 1) ? 0u : (uint32_t)s_can[i].fcount[fifo];
}

HAL_StatusTypeDef HAL_CAN_ActivateNotification(CAN_HandleTypeDef *hcan, uint32_t its)
{
    int i = can_idx(hcan);
    if (i < 0) return HAL_ERROR;
    vhal_isr_enter();
    s_can[i].it |= its;
    hcan->Instance->IER = s_can[i].it;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_CAN_DeactivateNotification(CAN_HandleTypeDef *hcan, uint32_t its)
{
    int i = can_idx(hcan);
    if (i < 0) return HAL_ERROR;
    vhal_isr_enter();
    s_can[i].it &= ~its;
    hcan->Instance->IER = s_can[i].it;
    vhal_isr_exit();
    return HAL_OK;
}

HAL_CAN_StateTypeDef HAL_CAN_GetState(const CAN_HandleTypeDef *hcan) { return hcan ? hcan->State : HAL_CAN_STATE_RESET; }
uint32_t HAL_CAN_GetError(const CAN_HandleTypeDef *hcan) { return hcan ? hcan->ErrorCode : 0u; }
HAL_StatusTypeDef HAL_CAN_ResetError(CAN_HandleTypeDef *hcan)
{
    if (hcan == NULL) return HAL_ERROR;
    hcan->ErrorCode = HAL_CAN_ERROR_NONE;
    return HAL_OK;
}
