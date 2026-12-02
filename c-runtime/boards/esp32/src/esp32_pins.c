/*
 * esp32_pins.c — Ánh xạ GPIO của ESP32 DevKit sang board ảo VHAL.
 */
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdio.h>
#include <string.h>

/* LED / nút / ADC theo đấu dây: vhal_wiring.h */

#define BUZZER_ACTIVE_HZ 2000u   /* GPIO mức cao = buzzer chủ động */

typedef struct {
    uint8_t configured, input, output, pullup, pulldown, level, pwm;
    uint32_t pwm_hz;
    int isr_type;
    void (*isr)(void *);
    void *isr_arg;
} pin_t;

static pin_t s_pin[ESP32_GPIO_COUNT];
static vhal_mutex_t *s_mtx;
static int s_inited;

static int led_index(int g) { return vhal_wiring_led(g); }
static int btn_index(int g) { return vhal_wiring_btn(g); }
static int adc_index(int g) { return vhal_wiring_adc(g); }

const char *esp32_pin_name(int g, char *buf)
{
#if defined(VHAL_RP2)
    snprintf(buf, 8, "GP%d", g);
#elif defined(VHAL_AVR)
    if (g >= AVR_A0 && g < AVR_A0 + AVR_NUM_ANALOG) snprintf(buf, 8, "A%d", g - AVR_A0);
    else snprintf(buf, 8, "D%d", g);
#else
    snprintf(buf, 8, "GPIO%d", g);
#endif
    return buf;
}

int esp32_pin_exists(int g)
{
#if defined(VHAL_RP2)               /* M4: GP23 (SMPS), GP24 (VBUS), GP29 (VSYS/3) nội bộ; GP25 = LED */
    return g >= 0 && g < ESP32_GPIO_COUNT && g != 23 && g != 24 && g != 29;
#elif defined(VHAL_AVR)             /* M3: mọi chân 0..COUNT-1 (Nano A6/A7 chỉ analog: kiểm ở pin_config) */
    return g >= 0 && g < ESP32_GPIO_COUNT;
#elif defined(VHAL_ESP32_S3)          /* M2: 22..25 không có; 26..32 flash, 33..37 PSRAM octal (bản R8) */
    return g >= 0 && g < ESP32_GPIO_COUNT && !(g >= 22 && g <= 37);
#elif defined(VHAL_ESP32_C3)        /* 11..17 nối flash SPI */
    return g >= 0 && g < ESP32_GPIO_COUNT && !(g >= 11 && g <= 17);
#else
    return g >= 0 && g < ESP32_GPIO_COUNT && g != 20 && g != 24 && !(g >= 28 && g <= 31);
#endif
}

static int active_low(int g)
{
    const pin_t *p = &s_pin[g];
    int b = btn_index(g);
    if (b >= 0 && vhal_wiring()->btn_low[b] >= 0) return vhal_wiring()->btn_low[b];   /* đấu dây ghi rõ */
    if (p->configured && p->pullup && !p->pulldown) return 1;
    if (p->configured && p->pulldown && !p->pullup) return 0;
    return 0;
}

static void warn_pin(int g, const char *what, const char *msg)
{
    char key[64];
    esp32_pin_name(g, key);
    if ((strcmp(what, "unmapped") == 0 || strcmp(what, "noisr") == 0) && vhal_link_pin_known(key)) return;   /* G2: chân có dây sang board khác (mức + ngắt từ dây) */
    snprintf(key, sizeof key, "esp32:%s:%d", what, g);
    {
        char nm[8];
        vhal_warn_once(key, "%s %s", esp32_pin_name(g, nm), msg);
    }
}

static void pin_edge(int g, int level);

static void button_hook(uint8_t id, uint8_t pressed, void *ctx)
{
    int g;
    (void)ctx;
    if (id >= vhal_wiring()->nbtn) return;
    g = vhal_wiring()->btn[id];
    pin_edge(g, pressed ^ active_low(g));
}

/* F6 (21.3): chân do mô hình lái (encoder) đổi mức -> attachInterrupt / gpio_isr như nút */
static void pin_hook(int g, int level, void *ctx)
{
    (void)ctx;
    if (g >= 0 && g < ESP32_GPIO_COUNT) pin_edge(g, level);
}

static void pin_edge(int g, int level)
{
    int t;
    const pin_t *p = &s_pin[g];
    if (p->isr == NULL || p->isr_type == ESP32_EDGE_NONE) return;
    t = p->isr_type;
    if ((t == ESP32_EDGE_RISING && level) || (t == ESP32_EDGE_FALLING && !level) || t == ESP32_EDGE_ANY
        || (t == ESP32_LEVEL_HIGH && level) || (t == ESP32_LEVEL_LOW && !level)) {
        vhal_isr_enter();
        p->isr(p->isr_arg);
        vhal_isr_exit();
    }
}

void esp32_pins_init(void)
{
    if (s_inited) return;
    s_mtx = vhal_mutex_create();
    vhal_set_button_hook(button_hook, NULL);
    vhal_set_pin_hook(pin_hook, NULL);
    s_inited = 1;
}

void esp32_isr_lock(void)   { esp32_pins_init(); vhal_isr_enter(); }
void esp32_isr_unlock(void) { vhal_isr_exit(); }

static int check(int g)
{
    esp32_pins_init();
    if (!esp32_pin_exists(g)) {
        char key[32];
        snprintf(key, sizeof key, "esp32:nopin:%d", g);
        {
            char nm[8];
            vhal_warn_once(key, "%s khong ton tai tren board nay", esp32_pin_name(g, nm));
        }
        return 0;
    }
    return 1;
}

static int periph_pin(int g) { return vhal_wiring_used(g); }

static int mapped(int g) { return led_index(g) >= 0 || btn_index(g) >= 0 || adc_index(g) >= 0 || periph_pin(g); }

/* Dây open-drain có kéo lên trên module: chân không lái (input) = 1. */
static int line_level(int g) { return s_pin[g].output ? s_pin[g].level : 1; }

static void periph_changed(int g)
{
    vhal_periph_pin_out(g, s_pin[g].output && !s_pin[g].pwm, s_pin[g].level);   /* DHT / TRIG / RGB số */
    if (g == ESP32_TM_CLK_GPIO || g == ESP32_TM_DIO_GPIO) {
        vhal_tm1637_lines(line_level(ESP32_TM_CLK_GPIO), line_level(ESP32_TM_DIO_GPIO));
    } else if (g == ESP32_BUZZER_GPIO && !s_pin[g].pwm) {
        vhal_tone(s_pin[g].output && s_pin[g].level ? BUZZER_ACTIVE_HZ : 0u);
    }
}

static void drive(int g)
{
    int led = led_index(g);
    if (led >= 0 && !s_pin[g].pwm && s_pin[g].output) vhal_gpio_write((uint8_t)led, s_pin[g].level);
}

void esp32_pin_config(int g, int input, int output, int pullup, int pulldown)
{
    pin_t *p;
    if (!check(g)) return;
#if defined(VHAL_AVR_NANO)
    if (g >= AVR_A0 + 6 && (input || output)) {             /* M3: Nano A6/A7 chỉ nối ADC, không có mạch số */
        warn_pin(g, "adconly", "chi doc duoc bang analogRead (A6/A7 cua Nano khong co chuc nang so)");
        return;
    }
#endif
    if (output && g >= 34 && ESP32_GPIO_COUNT == 40) {     /* chỉ ESP32 gốc có chân chỉ vào */
        warn_pin(g, "inonly", "chi la chan INPUT (34..39 khong co output)");
        output = 0;
    }
    {
        char key[64];
        snprintf(key, sizeof key, "esp32:notout:%d", g);
        vhal_warn_cancel(key);
    }
    vhal_mutex_lock(s_mtx);
    p = &s_pin[g];
    p->configured = 1;
    p->input = (uint8_t)(input != 0);
    p->output = (uint8_t)(output != 0);
    p->pullup = (uint8_t)(pullup != 0);
    p->pulldown = (uint8_t)(pulldown != 0);
    vhal_periph_pin_pull(g, pullup && !pulldown);        /* P3: DS18B20 cần kéo lên */
    if (!mapped(g) && (input || output)) {
        warn_pin(g, "unmapped", "khong noi voi linh kien ao nao (doc ra 0, ghi bi bo qua)");
    }
    if (p->output) drive(g);
    periph_changed(g);
    vhal_mutex_unlock(s_mtx);
    {   /* H2: gpio_cfg (đo khi chạy) */
        char name[12];
        esp32_pin_name(g, name);
        vhal_cfg_gpio(name, output ? "out" : input ? (s_pin[g].isr_type != ESP32_EDGE_NONE ? "exti" : "in") : "analog",
                      pullup ? "up" : pulldown ? "down" : "none", NULL, NULL);
    }
}

void esp32_pin_reset(int g)
{
    if (!check(g)) return;
    vhal_mutex_lock(s_mtx);
    memset(&s_pin[g], 0, sizeof s_pin[g]);
    periph_changed(g);
    vhal_mutex_unlock(s_mtx);
}

void esp32_pin_write(int g, int level)
{
    pin_t *p;
    if (!check(g)) return;
    vhal_mutex_lock(s_mtx);
    p = &s_pin[g];
    p->level = (uint8_t)(level != 0);
    if (!p->output) {
        if (g == ESP32_TM_CLK_GPIO || g == ESP32_TM_DIO_GPIO) {
            /* Thư viện TM1637 giả lập open-drain: pinMode(INPUT) = thả, digitalWrite(LOW)
             * khi đang INPUT chỉ đặt latch — hợp lệ, không cảnh báo. */
        } else if (mapped(g) && !p->configured) {
            /* digitalWrite trước pinMode / gpio_set_level trước gpio_config là cách
             * đặt mức đầu hợp lệ: mức được giữ và xuất ra khi cấu hình OUTPUT.
             * Chỉ cảnh báo nếu tới lúc chạy (delay/millis) vẫn chưa cấu hình. */
            char key[64], nm[8];
            snprintf(key, sizeof key, "esp32:notout:%d", g);
            vhal_warn_deferred(key, "%s chua duoc cau hinh OUTPUT nen lenh ghi khong co tac dung", esp32_pin_name(g, nm));
        } else if (mapped(g)) {
            warn_pin(g, "notout", "chua duoc cau hinh OUTPUT nen lenh ghi khong co tac dung");
        } else {
            warn_pin(g, "unmapped", "khong noi voi linh kien ao nao (doc ra 0, ghi bi bo qua)");
        }
    } else {
        drive(g);
    }
    periph_changed(g);
    vhal_mutex_unlock(s_mtx);
}

int esp32_pin_read(int g)
{
    const pin_t *p;
    int b, a;
    if (!check(g)) return 0;
    p = &s_pin[g];
    if (g == ESP32_TM_DIO_GPIO) return vhal_tm1637_dio_read();   /* mức thật trên dây (ACK) */
    if (g == ESP32_TM_CLK_GPIO) return line_level(g);
    {
        int lv;   /* DHT / ECHO: mức do mô hình thiết bị lái (khi MCU không kéo dây xuống) */
        if (!(p->output && p->level == 0) && vhal_periph_pin_in(g, &lv)) {
            vhal_api_cost();
            return lv;
        }
    }
    if (p->configured && p->output && !p->input) {
        warn_pin(g, "outread", "dang o GPIO_MODE_OUTPUT nen gpio_get_level luon tra 0 "
                               "(dung GPIO_MODE_INPUT_OUTPUT neu can doc lai)");
        return 0;
    }
    if (p->output) return p->level;
    b = btn_index(g);
    if (b >= 0) return vhal_button_read((uint8_t)b) ^ active_low(g);
    a = adc_index(g);
    if (a >= 0) return vhal_adc_read((uint8_t)a) >= 2048u;
    if (led_index(g) >= 0) return 0;
    warn_pin(g, "unmapped", "khong noi voi linh kien ao nao (doc ra 0, ghi bi bo qua)");
    return 0;
}

int esp32_adc1_channel_gpio(int ch)
{
#if defined(VHAL_ESP32_S3)                          /* M2: ADC1_CH0..9 = GPIO1..10 */
    return (ch >= 0 && ch < 10) ? ch + 1 : -1;
#elif defined(VHAL_ESP32_C3)                        /* ADC1_CH0..4 = GPIO0..4 */
    return (ch >= 0 && ch < 5) ? ch : -1;
#else
    static const int map[8] = { 36, 37, 38, 39, 32, 33, 34, 35 };
    return (ch >= 0 && ch < 8) ? map[ch] : -1;
#endif
}

int esp32_pin_adc_raw12(int g)
{
    static uint8_t reported[ESP32_GPIO_COUNT];   /* H2: gpio_cfg analog một lần mỗi chân */
    int a;
    if (!check(g)) return 0;
    if (!reported[g]) {
        char name[12];
        reported[g] = 1;
        esp32_pin_name(g, name);
        vhal_cfg_gpio(name, "analog", "none", NULL, NULL);
    }
    a = adc_index(g);
    if (a < 0) {
        {
            const vhal_wiring_t *w = vhal_wiring();
            char msg[96], a0[8], a1[8];
            if (w->nadc >= 1) esp32_pin_name(w->adc[0], a0);
            if (w->nadc >= 2) esp32_pin_name(w->adc[1], a1);
            if (w->nadc == 2) snprintf(msg, sizeof msg, "khong noi bien tro ao (dang noi: %s = ADC0, %s = ADC1); doc ra 0", a0, a1);
            else if (w->nadc == 1) snprintf(msg, sizeof msg, "khong noi bien tro ao (dang noi: %s = ADC0); doc ra 0", a0);
            else snprintf(msg, sizeof msg, "khong noi bien tro ao (khong co bien tro nao duoc dau); doc ra 0");
            warn_pin(g, "noadc", msg);
        }
        return 0;
    }
    return (int)vhal_adc_read((uint8_t)a);
}

void esp32_pin_pwm(int g, uint32_t duty, uint32_t max_duty)
{
    int led;
    uint64_t d;
    if (!check(g)) return;
    if (max_duty == 0) max_duty = 1;
    if (duty > max_duty) duty = max_duty;
    if (g == ESP32_BUZZER_GPIO) {           /* buzzer thụ động: kêu khi 0 < duty < 100 % */
        uint32_t hz = s_pin[g].pwm_hz;
        vhal_mutex_lock(s_mtx);
        s_pin[g].pwm = 1;
        vhal_mutex_unlock(s_mtx);
        vhal_tone(duty > 0 && duty < max_duty ? hz : 0u);
        return;
    }
    led = led_index(g);
    d = ((uint64_t)duty * 255u + max_duty / 2u) / max_duty;
    if (led < 0 && vhal_wiring_servo(g) < 0 && vhal_wiring_rgb(g) < 0 && vhal_wiring_f6_out(g) < 0) {   /* F6: ENA motor */
        warn_pin(g, "nopwm", "khong noi LED / servo / LED RGB ao nao: PWM bi bo qua");
        return;
    }
    vhal_mutex_lock(s_mtx);
    s_pin[g].pwm = 1;
    if (led >= 0) vhal_pwm_write((uint8_t)led, (uint8_t)(d > 255u ? 255u : d));
    vhal_mutex_unlock(s_mtx);
    {
        /* servo / LED RGB: độ rộng xung = duty / max × chu kỳ LEDC */
        uint32_t hz = s_pin[g].pwm_hz ? s_pin[g].pwm_hz : 50u;
        uint64_t us = ((uint64_t)duty * 1000000u + (uint64_t)max_duty * hz / 2u) / ((uint64_t)max_duty * hz);
        vhal_periph_pwm(g, (uint32_t)us, (uint32_t)(d > 255u ? 255u : d));
    }
}

void esp32_pin_pwm_detach(int g)
{
    int led;
    if (!check(g)) return;
    led = led_index(g);
    vhal_mutex_lock(s_mtx);
    if (g == ESP32_BUZZER_GPIO && s_pin[g].pwm) {
        s_pin[g].pwm = 0;
        vhal_tone(0);
        periph_changed(g);
    }
    if (s_pin[g].pwm && led >= 0) {
        s_pin[g].pwm = 0;
        vhal_pwm_write((uint8_t)led, 0);
        drive(g);
    }
    if (s_pin[g].pwm) {
        s_pin[g].pwm = 0;
        vhal_periph_pwm(g, 0u, 0u);
    }
    vhal_mutex_unlock(s_mtx);
}

void esp32_pin_pwm_freq(int g, uint32_t hz)
{
    if (!check(g)) return;
    vhal_mutex_lock(s_mtx);
    s_pin[g].pwm_hz = hz;
    vhal_mutex_unlock(s_mtx);
    {   /* H2: pwm_cfg (LEDC) */
        char name[12];
        esp32_pin_name(g, name);
#if defined(VHAL_RP2)
        char slice[8];                                    /* M4: slice (n>>1)&7, kênh A=0 / B=1 */
        snprintf(slice, sizeof slice, "PWM%d", (g >> 1) & 7);
        vhal_cfg_pwm(name, slice, g & 1, (double)hz);
#elif defined(VHAL_AVR)
        vhal_cfg_pwm(name, "TIMER", 0, (double)hz);       /* M3: Timer0/1/2 (Mega 0..5) của AVR */
#else
        vhal_cfg_pwm(name, "LEDC", 0, (double)hz);
#endif
    }
}

void esp32_pin_set_isr(int g, int type, void (*fn)(void *), void *arg)
{
    if (!check(g)) return;
    if (fn != NULL && type != ESP32_EDGE_NONE && btn_index(g) < 0 && vhal_wiring_f6_in(g) < 0      /* F6: encoder */
        && g != vhal_wiring()->mcp_inta && g != vhal_wiring()->mcp_intb) {                      /* P2c: INTA/INTB */
        warn_pin(g, "noisr", "khong noi nut nhan ao: ngat se khong bao gio xay ra");
    }
    vhal_mutex_lock(s_mtx);
    s_pin[g].isr_type = type;
    s_pin[g].isr = fn;
    s_pin[g].isr_arg = arg;
    vhal_mutex_unlock(s_mtx);
    if (fn != NULL && type != ESP32_EDGE_NONE) {   /* H2: gpio_cfg exti */
        char name[12];
        esp32_pin_name(g, name);
        vhal_cfg_gpio(name, "exti", s_pin[g].pullup ? "up" : s_pin[g].pulldown ? "down" : "none",
                      type == ESP32_EDGE_RISING ? "rising" : type == ESP32_EDGE_FALLING ? "falling" : "both", NULL);
    }
}
