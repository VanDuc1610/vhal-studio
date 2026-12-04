/*
 * arduino_periph.cpp — Giai đoạn C cho Arduino-ESP32: timer phần cứng
 * (esp32-hal-timer, API core 2.x và 3.x) và thư viện Wire (I2C).
 */
#include "Arduino.h"
#include "Wire.h"
#include "SPI.h"
#include "vhal_port.h"

/* ======================================================================= */
/* Timer phần cứng                                                           */
/* ======================================================================= */

struct vhal_hw_timer {
    uint32_t freq;                /* tần số đếm (Hz) */
    bool counting;
    uint64_t cnt_base, t_base;    /* bộ đếm = cnt_base + (now - t_base) * freq / 1e6 */
    uint64_t alarm;
    bool autoreload;
    uint64_t reload_limit, fired; /* core 3.x: số lần nạp lại (0 = vô hạn) */
    bool alarm_on;
    void (*fn)(void);
    void (*fn_arg)(void *);
    void *arg;
    vhal_ptimer_t *pt;
};

static uint64_t ticks_to_us(const hw_timer_t *t, uint64_t ticks)
{
    return (ticks / t->freq) * 1000000u + (ticks % t->freq) * 1000000u / t->freq;
}

static uint64_t us_to_ticks(const hw_timer_t *t, uint64_t us)
{
    return (us / 1000000u) * t->freq + (us % 1000000u) * t->freq / 1000000u;
}

static uint64_t hw_count(const hw_timer_t *t)
{
    return t->counting ? t->cnt_base + us_to_ticks(t, vhal_now_us() - t->t_base) : t->cnt_base;
}

static void hw_schedule(hw_timer_t *t)
{
    uint64_t first;
    vhal_ptimer_stop(t->pt);
    if (!t->counting || !t->alarm_on || t->alarm == 0 || (t->fn == NULL && t->fn_arg == NULL)) return;
    if (t->alarm <= t->cnt_base) return;
    first = t->t_base + ticks_to_us(t, t->alarm - t->cnt_base);
    if (t->autoreload) vhal_ptimer_start_abs(t->pt, first, ticks_to_us(t, t->alarm), 1);
    else vhal_ptimer_start_abs(t->pt, first, 0, 0);
}

static void hw_fire(void *arg)
{
    hw_timer_t *t = (hw_timer_t *)arg;
    t->t_base += ticks_to_us(t, t->alarm - t->cnt_base);
    t->cnt_base = t->autoreload ? 0 : t->alarm;
    t->fired++;
    if (t->fn) t->fn();
    else if (t->fn_arg) t->fn_arg(t->arg);
    if (t->autoreload && t->reload_limit > 0 && t->fired >= t->reload_limit) {
        t->alarm_on = false;
        vhal_ptimer_stop(t->pt);
    }
}

static hw_timer_t *hw_new(uint32_t freq)
{
    hw_timer_t *t = (hw_timer_t *)calloc(1, sizeof *t);
    if (t == NULL || freq == 0) {
        free(t);
        return NULL;
    }
    t->freq = freq;
    t->counting = true;
    t->t_base = vhal_now_us();
    t->pt = vhal_ptimer_create(hw_fire, t, 1);      /* ISR thật */
    return t;
}

hw_timer_t *timerBegin(uint32_t frequency) { return hw_new(frequency); }

hw_timer_t *timerBegin(uint8_t num, uint16_t divider, bool countUp)
{
    (void)num;
    if (!countUp) vhal_warn_once("arduino:timerdown", "timerBegin: chi mo phong dem len (countUp = true)");
    return hw_new(80000000u / (divider ? divider : 1u));   /* APB 80 MHz */
}

void timerEnd(hw_timer_t *t)
{
    if (t == NULL) return;
    vhal_ptimer_delete(t->pt);
    free(t);
}

void timerStart(hw_timer_t *t)
{
    if (t == NULL || t->counting) return;
    t->counting = true;
    t->t_base = vhal_now_us();
    hw_schedule(t);
}

void timerStop(hw_timer_t *t)
{
    if (t == NULL || !t->counting) return;
    t->cnt_base = hw_count(t);
    t->counting = false;
    vhal_ptimer_stop(t->pt);
}

void timerRestart(hw_timer_t *t) { timerWrite(t, 0); }

void timerWrite(hw_timer_t *t, uint64_t val)
{
    if (t == NULL) return;
    t->cnt_base = val;
    t->t_base = vhal_now_us();
    hw_schedule(t);
}

uint64_t timerRead(hw_timer_t *t) { return t ? hw_count(t) : 0; }
uint64_t timerReadMicros(hw_timer_t *t) { return t ? ticks_to_us(t, hw_count(t)) : 0; }
uint64_t timerReadMillis(hw_timer_t *t) { return timerReadMicros(t) / 1000u; }
uint64_t timerReadMilis(hw_timer_t *t) { return timerReadMillis(t); }
double timerReadSeconds(hw_timer_t *t) { return t ? (double)hw_count(t) / (double)t->freq : 0.0; }
uint32_t timerGetFrequency(hw_timer_t *t) { return t ? t->freq : 0; }

void timerAttachInterrupt(hw_timer_t *t, void (*fn)(void))
{
    if (t == NULL) return;
    t->fn = fn;
    t->fn_arg = NULL;
    hw_schedule(t);
}

void timerAttachInterrupt(hw_timer_t *t, void (*fn)(void), bool edge)
{
    (void)edge;
    timerAttachInterrupt(t, fn);
}

void timerAttachInterruptArg(hw_timer_t *t, void (*fn)(void *), void *arg)
{
    if (t == NULL) return;
    t->fn = NULL;
    t->fn_arg = fn;
    t->arg = arg;
    hw_schedule(t);
}

void timerDetachInterrupt(hw_timer_t *t)
{
    if (t == NULL) return;
    t->fn = NULL;
    t->fn_arg = NULL;
    vhal_ptimer_stop(t->pt);
}

void timerAlarm(hw_timer_t *t, uint64_t alarm_value, bool autoreload, uint64_t reload_count)
{
    if (t == NULL) return;
    t->alarm = alarm_value;
    t->autoreload = autoreload;
    t->reload_limit = reload_count;
    t->fired = 0;
    t->alarm_on = true;
    if (autoreload && hw_count(t) >= alarm_value) timerWrite(t, 0);
    else hw_schedule(t);
}

void timerAlarmWrite(hw_timer_t *t, uint64_t alarm_value, bool autoreload)
{
    if (t == NULL) return;
    t->alarm = alarm_value;
    t->autoreload = autoreload;
    t->reload_limit = 0;
    if (t->alarm_on) hw_schedule(t);
}

void timerAlarmEnable(hw_timer_t *t)
{
    if (t == NULL) return;
    t->alarm_on = true;
    hw_schedule(t);
}

void timerAlarmDisable(hw_timer_t *t)
{
    if (t == NULL) return;
    t->alarm_on = false;
    vhal_ptimer_stop(t->pt);
}

bool timerAlarmEnabled(hw_timer_t *t) { return t != NULL && t->alarm_on; }

/* ======================================================================= */
/* Wire                                                                      */
/* ======================================================================= */

TwoWire Wire(0);
TwoWire Wire1(1);

#if defined(VHAL_RP2)
static int wire_default(int num, int sda)
{
    if (num == 1) return sda ? 26 : 27;                  /* M4: Wire1 = I2C1 GP26/GP27 (arduino-pico) */
    return sda ? ESP32_WIRE_DEFAULT_SDA : ESP32_WIRE_DEFAULT_SCL;
}
#endif

bool TwoWire::begin(int sda, int scl, uint32_t frequency)
{
#if defined(VHAL_RP2)
    if (sda < 0) sda = sda_;                             /* M4: Wire.setSDA()/setSCL() trước begin() */
    if (scl < 0) scl = scl_;
    if (sda < 0) sda = wire_default(num_, 1);
    if (scl < 0) scl = wire_default(num_, 0);
#endif
    sda_ = sda >= 0 ? sda : ESP32_WIRE_DEFAULT_SDA;     /* mặc định của Wire: SDA 21, SCL 22 */
    scl_ = scl >= 0 ? scl : ESP32_WIRE_DEFAULT_SCL;
    if (frequency) clock_ = frequency;
    begun_ = true;
    slave_ = false;
    esp32_i2c_cfg(num_, sda_, scl_, clock_, -1);         /* G3: bus có dây -> i2c_cfg (master) */
    return true;
}

/* G3: slave. Callback onReceive/onRequest chạy trên luồng nhận như task I2C slave của arduino-esp32. */
bool TwoWire::begin(uint8_t slaveAddr, int sda, int scl, uint32_t frequency)
{
#if defined(VHAL_RP2)
    if (sda < 0) sda = sda_ >= 0 ? sda_ : wire_default(num_, 1);
    if (scl < 0) scl = scl_ >= 0 ? scl_ : wire_default(num_, 0);
#endif
    sda_ = sda >= 0 ? sda : ESP32_WIRE_DEFAULT_SDA;
    scl_ = scl >= 0 ? scl : ESP32_WIRE_DEFAULT_SCL;
    if (frequency) clock_ = frequency;
    begun_ = true;
    slave_ = true;
    slave_addr_ = (uint8_t)(slaveAddr & 0x7Fu);
    stx_len_ = 0;
    esp32_i2c_cfg(num_, sda_, scl_, clock_, slave_addr_);
    if (vhal_link_i2c_has(esp32_i2c_port(num_))) {
        vhal_link_i2c_slave(esp32_i2c_port(num_), slave_cb, this);
    } else {
        char key[40];
        snprintf(key, sizeof key, "arduino:wireslave:%d", (int)num_);
        vhal_warn_once(key, "Wire slave 0x%02X tren SDA=GPIO%d SCL=GPIO%d nhung bus khong co day sang board khac: "
                       "khong master nao goi duoc", slave_addr_, sda_, scl_);
    }
    return true;
}

size_t TwoWire::slaveWrite(const uint8_t *data, size_t n)
{
    size_t i;
    for (i = 0; i < n && stx_len_ < sizeof stx_; i++) stx_[stx_len_++] = data[i];
    return i;
}

int TwoWire::slave_cb(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx)
{
    TwoWire *self = static_cast<TwoWire *>(ctx);
    size_t i;
    if (!self->slave_ || !self->begun_) return 0;
    if (wl > 0) {
        if (wl > sizeof self->rx_) wl = sizeof self->rx_;
        memcpy(self->rx_, w, wl);
        self->rx_pos_ = 0;
        self->rx_len_ = wl;
        if (self->on_recv_) self->on_recv_((int)wl);
    }
    if (rl > 0) {
        if (self->on_req_) {
            self->stx_len_ = 0;
            self->on_req_();
        }
        for (i = 0; i < rl && i < self->stx_len_; i++) r[i] = self->stx_[i];
        self->stx_len_ = 0;
    }
    return 1;
}

bool TwoWire::pins_ok()
{
    int lok;
    return route(&lok);
}

/* 1 nếu bus dùng được: thiết bị ảo (vhal.json) hoặc dây G3 sang board khác */
bool TwoWire::route(int *local_ok)
{
    *local_ok = 0;
    if (!begun_) {
        vhal_warn_once("arduino:wirebegin", "Wire chua begin(): goi Wire.begin() trong setup()");
        return false;
    }
    if (vhal_link_i2c_has(esp32_i2c_port(num_))) {
        *local_ok = sda_ == ESP32_I2C_SDA_GPIO && scl_ == ESP32_I2C_SCL_GPIO;
        return true;
    }
    if (sda_ == ESP32_I2C_SDA_GPIO && scl_ == ESP32_I2C_SCL_GPIO) {
        *local_ok = 1;
        return true;
    }
    if (ESP32_I2C_SDA_GPIO < 0)
        vhal_warn_once("arduino:wirepins", "Khong co thiet bi I2C ao nao duoc dau (vhal.json: i2c = false)");
    else
        vhal_warn_once("arduino:wirepins", "Wire tren SDA=GPIO%d SCL=GPIO%d nhung thiet bi I2C ao noi SDA=GPIO%d "
                       "SCL=GPIO%d -> moi giao dich se NACK (goi Wire.begin(%d, %d))", sda_, scl_,
                       ESP32_I2C_SDA_GPIO, ESP32_I2C_SCL_GPIO, ESP32_I2C_SDA_GPIO, ESP32_I2C_SCL_GPIO);
    return false;
}

void TwoWire::beginTransmission(uint8_t address)
{
    tx_addr_ = address;
    tx_len_ = 0;
    transmitting_ = true;
}

size_t TwoWire::write(uint8_t data)
{
    if (slave_ && !transmitting_) return slaveWrite(&data, 1);     /* slave: byte trả cho master */
    if (!transmitting_ || tx_len_ >= sizeof tx_) return 0;
    tx_[tx_len_++] = data;
    return 1;
}

size_t TwoWire::write(const uint8_t *data, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {
        if (!write(data[i])) break;
    }
    return i;
}

/* 0 = thành công, 2 = NACK địa chỉ (như Arduino), 4 = lỗi khác. */
uint8_t TwoWire::endTransmission(bool sendStop)
{
    int r, lok;
    if (!transmitting_) return 4;
    transmitting_ = false;
    if (!route(&lok)) return 2;
    if (!sendStop) {
        /* Repeated START: giữ lại để ghép với requestFrom tiếp theo (thanh ghi + đọc). Thiết bị qua dây (G3):
         * như arduino-esp32 v2+, chưa gửi gì — giao dịch đi cùng requestFrom. */
        if (lok && vhal_wiring_i2c_dev(tx_addr_) != NULL && vhal_i2c_write(tx_addr_, NULL, 0) != 0) return 2;
        if (!(lok && vhal_wiring_i2c_dev(tx_addr_) != NULL) && !vhal_link_i2c_has(esp32_i2c_port(num_))
            && vhal_i2c_write(tx_addr_, NULL, 0) != 0) return 2;
        pending_ = true;
        pending_addr_ = tx_addr_;
        memcpy(pending_buf_, tx_, tx_len_);
        pending_len_ = tx_len_;
        return 0;
    }
    r = vhal_i2c_bus_xfer(esp32_i2c_port(num_), lok, tx_addr_, tx_, tx_len_, NULL, 0);
    return r == 0 ? 0 : 2;
}

size_t TwoWire::request(uint8_t address, size_t quantity, bool sendStop)
{
    int r, lok;
    const char *port = esp32_i2c_port(num_);
    (void)sendStop;
    rx_pos_ = rx_len_ = 0;
    if (quantity > sizeof rx_) quantity = sizeof rx_;
    if (!route(&lok)) {
        pending_ = false;
        return 0;
    }
    if (pending_ && pending_addr_ == address) {
        r = vhal_i2c_bus_xfer(port, lok, address, pending_buf_, pending_len_, rx_, quantity);
    } else {
        if (pending_) vhal_i2c_bus_xfer(port, lok, pending_addr_, pending_buf_, pending_len_, NULL, 0);
        r = vhal_i2c_bus_xfer(port, lok, address, NULL, 0, rx_, quantity);
    }
    pending_ = false;
    if (r != 0) return 0;
    rx_len_ = quantity;
    return quantity;
}

/* SPI (E1.3): đối tượng toàn cục như core thật; chưa có thiết bị SPI ảo */
SPIClass SPI;                    /* P4.0: bus mặc định theo họ chip (SPI.h) */
volatile uint32_t vhal_esp32_port_regs[4];
