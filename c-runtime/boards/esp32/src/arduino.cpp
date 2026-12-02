/*
 * arduino.cpp — cài đặt Arduino-ESP32 core (tập con) + main() -> setup()/loop().
 */
#include "Arduino.h"
#include "vhal_port.h"
#include "vhal_wiring.h"

#include <stdarg.h>
#include <ctype.h>

/* ---- Digital / analog --------------------------------------------------- */

#if defined(VHAL_RP2)
static uint8_t s_adc_bits = 10;          /* M4: arduino-pico mặc định analogRead 10 bit */
static uint32_t s_aw_freq = 1000;        /* analogWriteFreq mặc định 1 kHz */
static uint32_t s_aw_range = 255;        /* analogWriteRange mặc định 255 */
#else
static uint8_t s_adc_bits = 12;
#endif
static uint8_t s_aw_bits = 8;

extern "C" void pinMode(uint8_t pin, uint8_t mode)
{
    if (mode == ANALOG) {                    /* chân analog: không đổi trạng thái số */
        esp32_pin_config(pin, 0, 0, 0, 0);
        return;
    }
    esp32_pin_config(pin, (mode & INPUT) != 0, (mode & OUTPUT) == OUTPUT, (mode & PULLUP) != 0, (mode & PULLDOWN) != 0);
}

/* M2 (37.3): LED RGB WS2812 trên board / ở chân bus ws2812 của wiring (P3) */
extern "C" void rgbLedWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue)
{
    int g = pin >= ESP32_GPIO_COUNT ? pin - ESP32_GPIO_COUNT : pin;
    uint8_t grb[3] = { green, red, blue };
    if (g != vhal_wiring()->ws_pin) {
        vhal_warn_once("rgbled_pin", "rgbLedWrite(%d): chan nay khong noi LED WS2812 (vhal.json ws2812.pin)", (int)pin);
        return;
    }
    vhal_ws2812_show(grb, 1);
}

extern "C" void neopixelWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue) { rgbLedWrite(pin, red, green, blue); }

extern "C" void digitalWrite(uint8_t pin, uint8_t val)
{
    if (pin >= ESP32_GPIO_COUNT) {                          /* RGB_BUILTIN: trắng / tắt như core 3.x */
        uint8_t v = val != LOW ? 64 : 0;
        rgbLedWrite(pin, v, v, v);
        return;
    }
    esp32_pin_write(pin, val != LOW);
}
extern "C" int digitalRead(uint8_t pin) { return esp32_pin_read(pin) ? HIGH : LOW; }

extern "C" void analogReadResolution(uint8_t bits) { if (bits >= 9 && bits <= 16) s_adc_bits = bits; }

#if defined(VHAL_AVR)
/* M3 (38.2): ADC 10 bit. Đầu vào /ws giữ thang 0..4095 = 0..logic_v (5 V):
 * mV = round(val*5000/4095), analogRead = clamp(round(mV*1023/ref_mV), 0, 1023). */
static uint32_t s_ref_mv = 5000;

extern "C" void analogReference(uint8_t mode)
{
#if AVR_A0 == 54
    s_ref_mv = mode == INTERNAL1V1 ? 1100u : mode == INTERNAL2V56 ? 2560u : 5000u;
#else
    s_ref_mv = mode == INTERNAL ? 1100u : 5000u;
#endif
    if (mode == EXTERNAL) {
        vhal_warn_once("avr_aref_external", "analogReference(EXTERNAL): mo phong khong co chan AREF ngoai, giu tham chieu 5 V");
        s_ref_mv = 5000u;
    }
}

extern "C" int vhal_avr_has_pwm(uint8_t p)
{
#if AVR_A0 == 54
    return (p >= 2 && p <= 13) || (p >= 44 && p <= 46);
#else
    return p == 3 || p == 5 || p == 6 || p == 9 || p == 10 || p == 11;
#endif
}

extern "C" uint16_t analogRead(uint8_t pin)
{
    uint32_t mv, v;
    if (pin < AVR_NUM_ANALOG) pin = (uint8_t)(pin + AVR_A0);        /* analogRead(0) = A0 như core AVR */
    mv = ((uint32_t)esp32_pin_adc_raw12(pin) * 5000u + 2047u) / 4095u;
    v = (mv * 1023u + s_ref_mv / 2u) / s_ref_mv;
    return (uint16_t)(v > 1023u ? 1023u : v);
}
#else
extern "C" uint16_t analogRead(uint8_t pin)
{
    int raw = esp32_pin_adc_raw12(pin);
    return (uint16_t)(s_adc_bits >= 12 ? raw << (s_adc_bits - 12) : raw >> (12 - s_adc_bits));
}
#endif

extern "C" uint32_t analogReadMilliVolts(uint8_t pin)
{
    return (uint32_t)esp32_pin_adc_raw12(pin) * 3300u / 4095u;
}

#if defined(VHAL_RP2)
extern "C" void analogWriteResolution(uint8_t bits) { if (bits >= 1 && bits <= 16) { s_aw_bits = bits; s_aw_range = (1u << bits) - 1u; } }
extern "C" void analogWriteRange(uint32_t range) { if (range >= 15 && range <= 65535) s_aw_range = range; }
extern "C" void analogWriteFreq(uint32_t freq)
{
    if (freq < 100) freq = 100;
    if (freq > 1000000) freq = 1000000;
    s_aw_freq = freq;
}
#else
extern "C" void analogWriteResolution(uint8_t bits) { if (bits >= 1 && bits <= 16) s_aw_bits = bits; }
#endif

extern "C" void analogWrite(uint8_t pin, int value)
{
    uint32_t max = (1u << s_aw_bits) - 1u;
    if (value < 0) value = 0;
#if defined(VHAL_AVR)
    /* core AVR: pinMode(OUTPUT); 0 / 255 là LOW / HIGH; chân không PWM: >= 128 -> HIGH */
    pinMode(pin, OUTPUT);
    if (!vhal_avr_has_pwm(pin) || value == 0 || value >= 255) {
        if (vhal_avr_has_pwm(pin)) esp32_pin_pwm(pin, value >= 255 ? 255u : 0u, 255u);
        else digitalWrite(pin, value >= 128 ? HIGH : LOW);
        return;
    }
    {
        static uint8_t freq_set[ESP32_GPIO_COUNT];
        if (!freq_set[pin]) {            /* H2: 980 Hz trên D5/D6 (Timer0, Uno/Nano), 490 Hz còn lại */
            freq_set[pin] = 1;
            esp32_pin_pwm_freq(pin, (AVR_A0 != 54 && (pin == 5 || pin == 6)) || (AVR_A0 == 54 && (pin == 4 || pin == 13))
                                        ? 980u : 490u);
        }
    }
    if (value > 255) value = 255;
    max = 255u;
#elif defined(VHAL_RP2)
    /* M4: arduino-pico — pinMode(OUTPUT) ngầm, mọi GP có PWM, thang analogWriteRange, tần số analogWriteFreq */
    pinMode(pin, OUTPUT);
    esp32_pin_pwm_freq(pin, s_aw_freq);
    max = s_aw_range;
    if ((uint32_t)value > max) value = (int)max;
#endif
    esp32_pin_pwm(pin, (uint32_t)value, max);       /* 255 = sáng hẳn, như Arduino */
}

/* ---- Clock CPU (H2) ------------------------------------------------------ */

#if defined(VHAL_RP2)
static uint32_t s_cpu_mhz = VHAL_RP2_SYS_MHZ;
#else
static uint32_t s_cpu_mhz = 240;
#endif

extern "C" bool setCpuFrequencyMhz(uint32_t mhz)
{
    if (mhz != 80 && mhz != 160 && mhz != 240) {
        vhal_warn_once("arduino:cpufreq", "setCpuFrequencyMhz(%lu): ESP32 chi chay 80, 160 hoac 240 MHz",
                       (unsigned long)mhz);
        return false;
    }
    s_cpu_mhz = mhz;
    vhal_cfg_clock(mhz * 1000000u, mhz * 1000000u, 80000000u, 80000000u);
    return true;
}

extern "C" uint32_t getCpuFrequencyMhz(void) { return s_cpu_mhz; }
extern "C" uint32_t getApbFrequency(void) { return 80000000u; }

/* ---- LEDC (core 2.x theo kênh, core 3.x theo chân) --------------------- */

static struct { uint8_t bits; uint32_t freq; int pin; uint32_t duty; bool setup; } s_ch[16];
static struct { uint8_t bits; uint32_t duty; bool attached; } s_pin_ledc[ESP32_GPIO_COUNT];

extern "C" uint32_t ledcSetup(uint8_t ch, uint32_t freq, uint8_t bits)
{
    if (ch >= 16 || bits < 1 || bits > 20) return 0;
    s_ch[ch].bits = bits;
    s_ch[ch].freq = freq;
    s_ch[ch].setup = true;
    s_ch[ch].pin = -1;
    return freq;
}

extern "C" void ledcAttachPin(uint8_t pin, uint8_t ch)
{
    if (ch >= 16) return;
    if (!s_ch[ch].setup) ledcSetup(ch, 5000, 8);
    s_ch[ch].pin = pin;
    esp32_pin_pwm_freq(pin, s_ch[ch].freq);
    esp32_pin_pwm(pin, s_ch[ch].duty, 1u << s_ch[ch].bits);
}

extern "C" void ledcDetachPin(uint8_t pin)
{
    for (auto &c : s_ch) if (c.pin == pin) c.pin = -1;
    esp32_pin_pwm_detach(pin);
}

extern "C" bool ledcAttach(uint8_t pin, uint32_t freq, uint8_t bits)
{
    if (pin >= ESP32_GPIO_COUNT || bits < 1 || bits > 20) return false;
    s_pin_ledc[pin].bits = bits;
    s_pin_ledc[pin].attached = true;
    s_pin_ledc[pin].duty = 0;
    esp32_pin_pwm_freq(pin, freq);
    esp32_pin_pwm(pin, 0, 1u << bits);
    return true;
}

extern "C" bool ledcAttachChannel(uint8_t pin, uint32_t freq, uint8_t bits, uint8_t ch)
{
    (void)ch;
    return ledcAttach(pin, freq, bits);
}

extern "C" bool ledcDetach(uint8_t pin)
{
    if (pin >= ESP32_GPIO_COUNT) return false;
    s_pin_ledc[pin].attached = false;
    esp32_pin_pwm_detach(pin);
    return true;
}

extern "C" bool ledcWrite(uint8_t x, uint32_t duty)
{
    if (x < ESP32_GPIO_COUNT && s_pin_ledc[x].attached) {               /* core 3.x */
        s_pin_ledc[x].duty = duty;
        esp32_pin_pwm(x, duty, 1u << s_pin_ledc[x].bits);
        return true;
    }
    if (x < 16 && s_ch[x].setup) {                                      /* core 2.x */
        s_ch[x].duty = duty;
        if (s_ch[x].pin >= 0) esp32_pin_pwm(s_ch[x].pin, duty, 1u << s_ch[x].bits);
        return true;
    }
    vhal_warn_once("arduino:ledc", "ledcWrite(%u, ...) truoc khi ledcAttach(pin, freq, bits) (core 3.x) "
                                   "hoac ledcSetup + ledcAttachPin (core 2.x)", (unsigned)x);
    return false;
}

extern "C" uint32_t ledcRead(uint8_t x)
{
    if (x < ESP32_GPIO_COUNT && s_pin_ledc[x].attached) return s_pin_ledc[x].duty;
    return x < 16 ? s_ch[x].duty : 0;
}

/* ---- Âm thanh: ledcWriteTone / tone (buzzer thụ động trên GPIO32) -------- */

extern "C" uint32_t ledcWriteTone(uint8_t x, uint32_t freq)
{
    if (x < ESP32_GPIO_COUNT && s_pin_ledc[x].attached) {               /* core 3.x */
        esp32_pin_pwm_freq(x, freq);
        return ledcWrite(x, freq ? (1u << s_pin_ledc[x].bits) / 2u : 0u) ? freq : 0;
    }
    if (x < 16 && s_ch[x].setup) {                                      /* core 2.x */
        s_ch[x].freq = freq;
        if (s_ch[x].pin >= 0) esp32_pin_pwm_freq(s_ch[x].pin, freq);
        return ledcWrite(x, freq ? (1u << s_ch[x].bits) / 2u : 0u) ? freq : 0;
    }
    vhal_warn_once("arduino:ledctone", "ledcWriteTone(%u, ...) truoc khi ledcAttach", (unsigned)x);
    return 0;
}

extern "C" uint32_t ledcChangeFrequency(uint8_t pin, uint32_t freq, uint8_t bits)
{
    if (pin >= ESP32_GPIO_COUNT || !s_pin_ledc[pin].attached) return 0;
    s_pin_ledc[pin].bits = bits;
    esp32_pin_pwm_freq(pin, freq);
    ledcWrite(pin, s_pin_ledc[pin].duty);
    return freq;
}

static vhal_ptimer_t *s_tone_timer;
static uint8_t s_tone_pin;

static void tone_stop_cb(void *arg) { (void)arg; noTone(s_tone_pin); }

extern "C" void tone(uint8_t pin, unsigned int frequency, unsigned long duration)
{
    if (pin >= ESP32_GPIO_COUNT) return;
    if (!s_pin_ledc[pin].attached) ledcAttach(pin, frequency ? frequency : 1000u, 10);
    ledcWriteTone(pin, frequency);
    s_tone_pin = pin;
    if (s_tone_timer == NULL) s_tone_timer = vhal_ptimer_create(tone_stop_cb, NULL, 2);
    if (duration > 0) vhal_ptimer_start_abs(s_tone_timer, vhal_now_us() + (uint64_t)duration * 1000u, 0, 0);
    else vhal_ptimer_stop(s_tone_timer);
}

extern "C" void noTone(uint8_t pin)
{
    if (pin < ESP32_GPIO_COUNT && s_pin_ledc[pin].attached) ledcDetach(pin);
}

/* ---- Ngắt -------------------------------------------------------------- */

static void (*s_isr_plain[ESP32_GPIO_COUNT])(void);

static void plain_trampoline(void *arg)
{
    int pin = (int)(intptr_t)arg;
    if (pin >= 0 && pin < ESP32_GPIO_COUNT && s_isr_plain[pin]) s_isr_plain[pin]();
}

#if defined(VHAL_AVR)
/* M3: attachInterrupt của AVR nhận SỐ NGẮT (digitalPinToInterrupt(pin)), không phải số chân */
static int avr_int_pin(uint8_t n)
{
#if AVR_A0 == 54
    static const int8_t map_[6] = { 2, 3, 21, 20, 19, 18 };
    return n < 6 ? map_[n] : -1;
#else
    return n == 0 ? 2 : n == 1 ? 3 : -1;
#endif
}
#endif

extern "C" void attachInterrupt(uint8_t pin, void (*isr)(void), int mode)
{
#if defined(VHAL_AVR)
    {
        int p = avr_int_pin(pin);
        if (p < 0) {
            vhal_warn_once("avr_noint", "attachInterrupt(%d): so ngat khong hop le (dung digitalPinToInterrupt(2) / (3))", (int)pin);
            return;
        }
        pin = (uint8_t)p;
    }
#endif
    if (pin >= ESP32_GPIO_COUNT) return;
    s_isr_plain[pin] = isr;
    esp32_pin_set_isr(pin, mode, isr ? plain_trampoline : nullptr, (void *)(intptr_t)pin);
}

extern "C" void attachInterruptArg(uint8_t pin, void (*isr)(void *), void *arg, int mode)
{
    esp32_pin_set_isr(pin, mode, isr, arg);
}

extern "C" void detachInterrupt(uint8_t pin)
{
#if defined(VHAL_AVR)
    {
        int p = avr_int_pin(pin);
        if (p < 0) return;
        pin = (uint8_t)p;
    }
#endif
    if (pin < ESP32_GPIO_COUNT) s_isr_plain[pin] = nullptr;
    esp32_pin_set_isr(pin, ESP32_EDGE_NONE, nullptr, nullptr);
}

extern "C" void noInterrupts(void) { esp32_isr_lock(); }
extern "C" void interrupts(void)   { esp32_isr_unlock(); }

/* ---- Thời gian / tiện ích ---------------------------------------------- */

extern "C" void delay(uint32_t ms) { vhal_delay_ms(ms); }
extern "C" void delayMicroseconds(uint32_t us) { esp_rom_delay_us(us); }
extern "C" unsigned long millis(void) { vhal_warn_flush(); return (unsigned long)vhal_millis(); }
#if defined(VHAL_AVR)
extern "C" unsigned long micros(void) { vhal_warn_flush(); return (unsigned long)(vhal_micros64() & ~3ull); }   /* bước 4 µs như AVR 16 MHz */
#else
extern "C" unsigned long micros(void) { vhal_warn_flush(); return (unsigned long)vhal_micros64(); }
#endif

/* pulseIn như core Arduino-ESP32: chờ hết xung đang dở, chờ xung mới bắt đầu, đo tới khi kết thúc.
 * ECHO của HC-SR04 ảo: mô hình biết chính xác mốc xung (tất định cả ở đồng hồ ảo). */
extern "C" unsigned long pulseInLong(uint8_t pin, uint8_t state, unsigned long timeout)
{
    long r = vhal_periph_pulse_in(pin, state ? 1 : 0, (uint32_t)timeout);
    uint64_t t0, start;
    if (r >= 0) return (unsigned long)r;
    t0 = vhal_micros64();
    while (digitalRead(pin) == (state ? HIGH : LOW)) if (vhal_micros64() - t0 >= timeout) return 0;
    while (digitalRead(pin) != (state ? HIGH : LOW)) if (vhal_micros64() - t0 >= timeout) return 0;
    start = vhal_micros64();
    while (digitalRead(pin) == (state ? HIGH : LOW)) if (vhal_micros64() - t0 >= timeout) return 0;
    return (unsigned long)(vhal_micros64() - start);
}

extern "C" unsigned long pulseIn(uint8_t pin, uint8_t state, unsigned long timeout)
{
    return pulseInLong(pin, state, timeout);
}
extern "C" void shiftOut(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder, uint8_t val)
{
    for (int i = 0; i < 8; i++) {
        int bit = bitOrder == LSBFIRST ? (val >> i) & 1 : (val >> (7 - i)) & 1;
        digitalWrite(dataPin, bit ? HIGH : LOW);
        digitalWrite(clockPin, HIGH);
        digitalWrite(clockPin, LOW);
    }
}

extern "C" uint8_t shiftIn(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder)
{
    uint8_t v = 0;
    for (int i = 0; i < 8; i++) {
        digitalWrite(clockPin, HIGH);
        if (bitOrder == LSBFIRST) v |= (uint8_t)(digitalRead(dataPin) << i);
        else v |= (uint8_t)(digitalRead(dataPin) << (7 - i));
        digitalWrite(clockPin, LOW);
    }
    return v;
}

extern "C" void yield(void) { vhal_sleep_ms(0); }
extern "C" void randomSeed(unsigned long seed) { if (seed) srand((unsigned)seed); }

long random(long howbig) { return howbig <= 0 ? 0 : (long)(((unsigned long)rand() * 32768ul + (unsigned long)rand()) % (unsigned long)howbig); }
long random(long lo, long hi) { return lo >= hi ? lo : lo + random(hi - lo); }
long map(long x, long in_min, long in_max, long out_min, long out_max)
{
    if (in_max == in_min) return out_min;
    return (x - in_min) * (out_max - out_min) / (in_max - in_min) + out_min;
}

/* ---- String ------------------------------------------------------------ */

static std::string num_to_str(unsigned long long v, unsigned base, bool neg)
{
    char buf[72];
    int i = 70;
    if (base < 2 || base > 36) base = 10;
    buf[71] = 0;
    if (v == 0) buf[i--] = '0';
    while (v > 0) {
        unsigned d = (unsigned)(v % base);
        buf[i--] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
        v /= base;
    }
    if (neg) buf[i--] = '-';
    return std::string(&buf[i + 1]);
}

static std::string float_to_str(double v, unsigned decimals)
{
    char buf[64];
    if (std::isnan(v)) return "nan";
    if (std::isinf(v)) return v < 0 ? "-inf" : "inf";
    snprintf(buf, sizeof buf, "%.*f", (int)(decimals > 10 ? 10 : decimals), v);
    return buf;
}

String::String(const char *c) : s_(c ? c : "") { }
String::String(char c) : s_(1, c) { }
String::String(unsigned char v, unsigned char b) : s_(num_to_str(v, b, false)) { }
String::String(int v, unsigned char b) : s_(b == 10 ? num_to_str(v < 0 ? 0ull - (unsigned long long)v : (unsigned long long)v, 10, v < 0)
                                                     : num_to_str((unsigned int)v, b, false)) { }
String::String(unsigned int v, unsigned char b) : s_(num_to_str(v, b, false)) { }
String::String(long v, unsigned char b) : s_(b == 10 ? num_to_str(v < 0 ? 0ull - (unsigned long long)v : (unsigned long long)v, 10, v < 0)
                                                      : num_to_str((unsigned long)v, b, false)) { }
String::String(unsigned long v, unsigned char b) : s_(num_to_str(v, b, false)) { }
String::String(long long v, unsigned char b) : s_(b == 10 ? num_to_str(v < 0 ? 0ull - (unsigned long long)v : (unsigned long long)v, 10, v < 0)
                                                           : num_to_str((unsigned long long)v, b, false)) { }
String::String(unsigned long long v, unsigned char b) : s_(num_to_str(v, b, false)) { }
String::String(float v, unsigned int d) : s_(float_to_str(v, d)) { }
String::String(double v, unsigned int d) : s_(float_to_str(v, d)) { }

bool String::equalsIgnoreCase(const String &o) const
{
    if (s_.size() != o.s_.size()) return false;
    for (size_t i = 0; i < s_.size(); i++) {
        if (tolower((unsigned char)s_[i]) != tolower((unsigned char)o.s_[i])) return false;
    }
    return true;
}

String String::substring(unsigned int begin, unsigned int end) const
{
    if (begin > end) std::swap(begin, end);
    if (begin >= s_.size()) return String();
    if (end > s_.size()) end = (unsigned int)s_.size();
    return String(s_.substr(begin, end - begin));
}

void String::replace(const String &find, const String &repl)
{
    if (find.s_.empty()) return;
    size_t pos = 0;
    while ((pos = s_.find(find.s_, pos)) != std::string::npos) {
        s_.replace(pos, find.s_.size(), repl.s_);
        pos += repl.s_.size();
    }
}

void String::toLowerCase() { for (auto &c : s_) c = (char)tolower((unsigned char)c); }
void String::toUpperCase() { for (auto &c : s_) c = (char)toupper((unsigned char)c); }

void String::trim()
{
    size_t b = 0, e = s_.size();
    while (b < e && isspace((unsigned char)s_[b])) b++;
    while (e > b && isspace((unsigned char)s_[e - 1])) e--;
    s_ = s_.substr(b, e - b);
}

/* ---- Print ------------------------------------------------------------- */
#pragma push_macro("printf")
#undef printf

size_t Print::write(const uint8_t *buffer, size_t size)
{
    size_t n = 0;
    while (size--) n += write(*buffer++);
    return n;
}

size_t Print::printNumber(unsigned long long n, int base)
{
    return write(num_to_str(n, (unsigned)base, false).c_str());
}

size_t Print::printSigned(long long n, int base)
{
    if (base == 10 && n < 0) return write(num_to_str(0ull - (unsigned long long)n, 10, true).c_str());
    return printNumber((unsigned long long)n, base);
}

size_t Print::printFloat(double v, int digits)
{
    return write(float_to_str(v, digits < 0 ? 0u : (unsigned)digits).c_str());
}

static size_t vprint(Print *p, const char *fmt, va_list ap)
{
    char stackbuf[256];
    va_list ap2;
    va_copy(ap2, ap);
    int n = vsnprintf(stackbuf, sizeof stackbuf, fmt, ap);
    size_t r = 0;
    if (n < 0) { va_end(ap2); return 0; }
    if ((size_t)n < sizeof stackbuf) {
        r = p->write((const uint8_t *)stackbuf, (size_t)n);
    } else {
        std::string big((size_t)n + 1, '\0');
        vsnprintf(&big[0], big.size(), fmt, ap2);
        r = p->write((const uint8_t *)big.data(), (size_t)n);
    }
    va_end(ap2);
    return r;
}

size_t Print::printf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    size_t r = vprint(this, fmt, ap);
    va_end(ap);
    return r;
}

size_t Print::vhal_printf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    size_t r = vprint(this, fmt, ap);
    va_end(ap);
    return r;
}
#pragma pop_macro("printf")

/* ---- Stream ------------------------------------------------------------ */

int Stream::timedRead()
{
    unsigned long start = millis();
    do {
        int c = read();
        if (c >= 0) return c;
        vhal_sleep_ms(1);
    } while (millis() - start < timeout_);
    return -1;
}

int Stream::timedPeek()
{
    unsigned long start = millis();
    do {
        int c = peek();
        if (c >= 0) return c;
        vhal_sleep_ms(1);
    } while (millis() - start < timeout_);
    return -1;
}

String Stream::readString()
{
    String r;
    int c;
    while ((c = timedRead()) >= 0) r += (char)c;
    return r;
}

String Stream::readStringUntil(char terminator)
{
    String r;
    int c;
    while ((c = timedRead()) >= 0 && c != terminator) r += (char)c;
    return r;
}

size_t Stream::readBytes(char *buffer, size_t length)
{
    size_t n = 0;
    while (n < length) {
        int c = timedRead();
        if (c < 0) break;
        buffer[n++] = (char)c;
    }
    return n;
}

size_t Stream::readBytesUntil(char terminator, char *buffer, size_t length)
{
    size_t n = 0;
    while (n < length) {
        int c = timedRead();
        if (c < 0 || c == terminator) break;
        buffer[n++] = (char)c;
    }
    return n;
}

long Stream::parseInt()
{
    int c;
    long v = 0;
    bool neg = false, any = false;
    while ((c = timedPeek()) >= 0 && !(isdigit(c) || c == '-')) read();
    while ((c = timedPeek()) >= 0) {
        if (c == '-' && !any) neg = true;
        else if (isdigit(c)) { v = v * 10 + (c - '0'); any = true; }
        else break;
        read();
    }
    return neg ? -v : v;
}

float Stream::parseFloat()
{
    String s;
    int c;
    while ((c = timedPeek()) >= 0 && !(isdigit(c) || c == '-' || c == '.')) read();
    while ((c = timedPeek()) >= 0 && (isdigit(c) || c == '-' || c == '.')) { s += (char)c; read(); }
    return s.toFloat();
}

/* ---- HardwareSerial ---------------------------------------------------- */

bool HardwareSerial::mapped() const
{
    if (num_ != 0) {
        if (!linked_) {
            char key[32];
            snprintf(key, sizeof key, "arduino:serial%d", num_);
#if defined(VHAL_RP2)
            vhal_warn_once(key, "Serial%d (%s) khong noi Serial Monitor (chi Serial = USB) va khong co day sang board khac",
                           num_, port_);
#else
            vhal_warn_once(key, "Serial%d khong noi Serial Monitor (chi Serial = UART0) va khong co day sang board khac", num_);
#endif
        }
        return false;
    }
    return true;
}

void HardwareSerial::begin(unsigned long baud, uint32_t config, int8_t rx, int8_t tx, bool inv, unsigned long t)
{
    (void)inv; (void)t;
    if (num_ == 0) {   /* H2: Serial (UART0, Serial Monitor) cũng báo baud để đo khi chạy */
        unsigned par = config & 3u, stop = (config >> 4) & 3u;
        char frame[4];
        frame[0] = (char)('5' + ((config >> 2) & 3u));
        frame[1] = par == 2 ? 'E' : par == 3 ? 'O' : 'N';
        frame[2] = stop == 3 ? '2' : '1';
        frame[3] = '\0';
#if defined(VHAL_RP2)
        (void)frame;   /* M4 (39.3): Serial = USB CDC: chỉ console, không chân, không dây */
#elif defined(VHAL_AVR)
        vhal_cfg_uart("UART0", "D1", "D0", (uint32_t)baud, frame);
        /* M3: trên Uno/Nano/Mega, Serial (UART0) cũng ra thẳng chân D0/D1: có dây sang board khác thì gửi/nhận
         * qua dây (vẫn hiện trên Serial Monitor như chip USB-UART thấy TX) */
        snprintf(port_, sizeof port_, "UART0");
        linked_ = vhal_link_uart_cfg(port_, "D1", "D0", (uint32_t)baud, frame) != 0;
#else
        vhal_cfg_uart("UART0", "GPIO1", "GPIO3", (uint32_t)baud, frame);
#endif
    }
    if (num_ != 0) {
        /* G2 (24.3): chân mặc định của arduino-esp32: UART1 RX9/TX10, UART2 RX16/TX17 */
#if defined(VHAL_AVR)
        /* M3: Mega Serial1 TX18/RX19, Serial2 TX16/RX17, Serial3 TX14/RX15 (chân cố định) */
        static const int8_t def_rx[4] = { 0, 19, 17, 15 }, def_tx[4] = { 1, 18, 16, 14 };
        int n = num_ < 4 ? num_ : 3;
        rx = -1; tx = -1;
#elif defined(VHAL_RP2)
        /* M4: Serial1 = UART0 GP0/GP1, Serial2 = UART1 GP8/GP9 (arduino-pico); setTX/setRX trước begin() */
        static const int8_t def_rx[3] = { -1, 1, 9 }, def_tx[3] = { -1, 0, 8 };
        int n = num_ < 3 ? num_ : 2;
        if (rx < 0) rx = (int8_t)rx_pin_;
        if (tx < 0) tx = (int8_t)tx_pin_;
#else
        static const int8_t def_rx[3] = { 3, 9, 16 }, def_tx[3] = { 1, 10, 17 };
        int n = num_ < 3 ? num_ : 2;
#endif
        char txn[12], rxn[12], frame[4];
        unsigned par = config & 3u, stop = (config >> 4) & 3u;
        if (rx < 0) rx = def_rx[n];
        if (tx < 0) tx = def_tx[n];
        esp32_pin_name(tx, txn);
        esp32_pin_name(rx, rxn);
#if defined(VHAL_RP2)
        snprintf(port_, sizeof port_, "UART%d", num_ - 1);   /* Serial1 -> UART0, Serial2 -> UART1 */
#else
        snprintf(port_, sizeof port_, "UART%d", num_);
#endif
        frame[0] = (char)('5' + ((config >> 2) & 3u));
        frame[1] = par == 2 ? 'E' : par == 3 ? 'O' : 'N';
        frame[2] = stop == 3 ? '2' : '1';
        frame[3] = '\0';
        linked_ = vhal_link_uart_cfg(port_, txn, rxn, (uint32_t)baud, frame) != 0;
    }
    (void)mapped();
}

int HardwareSerial::getc_()
{
    if (num_ == 0 && linked_ && vhal_link_uart_avail(port_) > 0) return vhal_link_uart_getc(port_);   /* M3: D0 */
    if (num_ == 0) return vhal_uart_read();
    return linked_ ? vhal_link_uart_getc(port_) : -1;
}

int HardwareSerial::available()
{
    int n;
    if (num_ == 0) n = vhal_uart_available() + (linked_ ? (int)vhal_link_uart_avail(port_) : 0);
    else if (linked_) n = (int)vhal_link_uart_avail(port_);
    else { (void)mapped(); return 0; }
    return n + (peeked_ >= 0 ? 1 : 0);
}

int HardwareSerial::read()
{
    if (!mapped() && !linked_) return -1;
    if (peeked_ >= 0) { int c = peeked_; peeked_ = -1; return c; }
    return getc_();
}

int HardwareSerial::peek()
{
    if (!mapped() && !linked_) return -1;
    if (peeked_ < 0) peeked_ = getc_();
    return peeked_;
}

size_t HardwareSerial::write(uint8_t c)
{
    if (linked_ && num_ == 0) { vhal_link_uart_tx(port_, &c, 1); vhal_putchar(c); return 1; }   /* M3: D1 + USB */
    if (linked_) vhal_link_uart_tx(port_, &c, 1);
    else if (mapped()) vhal_putchar(c);
    return 1;
}

size_t HardwareSerial::write(const uint8_t *buffer, size_t size)
{
    if (buffer == nullptr || size == 0) return 0;
    if (linked_) {
        vhal_link_uart_tx(port_, buffer, size);
        if (num_ == 0)                                    /* M3: UART0 AVR có dây: Serial Monitor vẫn thấy */
            for (size_t i = 0; i < size; i++) vhal_putchar(buffer[i]);
    } else if (mapped()) {
        for (size_t i = 0; i < size; i++) vhal_putchar(buffer[i]);   /* gom theo dòng như UART thật */
    }
    return size;
}

HardwareSerial Serial(0);
HardwareSerial Serial1(1);
HardwareSerial Serial2(2);
#if defined(VHAL_AVR_MEGA)
HardwareSerial Serial3(3);
#endif
#if defined(VHAL_RP2)
VhalRP2040 rp2040;
uint32_t VhalRP2040::f_cpu() { return s_cpu_mhz * 1000000u; }
uint64_t VhalRP2040::getCycleCount64() { return vhal_micros64() * (uint64_t)s_cpu_mhz; }
uint32_t VhalRP2040::getCycleCount() { return (uint32_t)getCycleCount64(); }
#endif

/* ---- main --------------------------------------------------------------- */
#ifndef VHAL_NO_MAIN
int main(void)
{
    vhal_init();
    esp32_pins_init();
#if defined(VHAL_AVR)
    vhal_cfg_clock(16000000u, 16000000u, 16000000u, 16000000u);     /* H2: AVR 16 MHz cố định */
#elif defined(VHAL_RP2)
    vhal_cfg_clock(VHAL_RP2_SYS_MHZ * 1000000u, VHAL_RP2_SYS_MHZ * 1000000u,
                   VHAL_RP2_SYS_MHZ * 1000000u, VHAL_RP2_SYS_MHZ * 1000000u);   /* M4: arduino-pico 133 / 150 MHz */
    /* setup1()/loop1() (core1) không được gọi; project.plan cảnh báo lúc build (rp2_core1_unsupported) */
#else
    vhal_cfg_clock(240000000u, 240000000u, 80000000u, 80000000u);   /* H2: Arduino-ESP32 khởi động 240 MHz */
#endif
    setup();
    for (;;) {
        loop();
        vhal_sleep_ms(0);   /* nhường CPU như task loop của Arduino-ESP32 */
    }
}
#endif
