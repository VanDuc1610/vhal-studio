/*
 * Arduino.h — Arduino-ESP32 core (tập con) trên board ảo VHAL. C++17.
 *
 * Hỗ trợ: pinMode/digitalWrite/digitalRead, analogRead(+Resolution/MilliVolts),
 * analogWrite, LEDC (API core 2.x: ledcSetup/ledcAttachPin và core 3.x: ledcAttach),
 * attachInterrupt, delay/millis/micros, Serial (Print/Stream), String, map,
 * constrain, random, FreeRTOS (xTaskCreate...) và các driver ESP-IDF.
 * Khác Arduino IDE: phải khai báo hàm trước khi dùng (không tự sinh prototype).
 */
#ifndef Arduino_h
#define Arduino_h

#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdio.h>

#include "vhal.h"
#include "esp32_pins.h"
#include "esp_attr.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "esp_rom_sys.h"
#include "binary.h"

#ifdef __cplusplus
#include <algorithm>
#include <cmath>
#include <string>
#endif

#define HIGH 0x1
#define LOW  0x0
#define INPUT             0x01
#define OUTPUT            0x03
#define PULLUP            0x04
#define INPUT_PULLUP      0x05
#define PULLDOWN          0x08
#define INPUT_PULLDOWN    0x09
#define OPEN_DRAIN        0x10
#define OUTPUT_OPEN_DRAIN 0x13
#define ANALOG            0xC0
#define RISING    0x01
#define FALLING   0x02
#define CHANGE    0x03
#define ONLOW     0x04
#define ONHIGH    0x05

#if defined(VHAL_ESP32_S3) || defined(VHAL_ESP32_C3)
/* M2 (37.3): như core Arduino-ESP32 3.x - LED trên board là WS2812; LED_BUILTIN = SOC_GPIO_PIN_COUNT + chân,
 * digitalWrite(LED_BUILTIN/RGB_BUILTIN, HIGH) = trắng, LOW = tắt. */
#if defined(VHAL_ESP32_S3)
#define VHAL_RGB_GPIO 48
#else
#define VHAL_RGB_GPIO 8
#endif
#define SOC_GPIO_PIN_COUNT ESP32_GPIO_COUNT
#define LED_BUILTIN (SOC_GPIO_PIN_COUNT + VHAL_RGB_GPIO)
#define RGB_BUILTIN LED_BUILTIN
#define RGB_BRIGHTNESS 64
#define BUILTIN_LED LED_BUILTIN
#elif defined(VHAL_AVR)
#define LED_BUILTIN 13
#define BUILTIN_LED LED_BUILTIN
#elif defined(VHAL_RP2)
#define LED_BUILTIN 25
#define BUILTIN_LED LED_BUILTIN
#define PIN_LED LED_BUILTIN
#else
#define LED_BUILTIN 2
#define BUILTIN_LED LED_BUILTIN
#endif
#if defined(VHAL_RP2)
/* M4 (39.3): kiểu arduino-pico — chân số = GP n, A0..A2 = GP26..28, A3 = GP29 (VSYS/3) */
#define F_CPU (VHAL_RP2_SYS_MHZ * 1000000L)
#if defined(VHAL_RP2350)
#define VHAL_RP2_SYS_MHZ 150
#else
#define VHAL_RP2_SYS_MHZ 133
#endif
#define NUM_DIGITAL_PINS 30
#define NUM_ANALOG_INPUTS 4
static const uint8_t A0 = 26, A1 = 27, A2 = 28, A3 = 29;
static const uint8_t SDA = 4, SCL = 5, PIN_WIRE0_SDA = 4, PIN_WIRE0_SCL = 5, PIN_WIRE1_SDA = 26, PIN_WIRE1_SCL = 27;
static const uint8_t SS = 17, MOSI = 19, MISO = 16, SCK = 18;
static const uint8_t PIN_SERIAL1_TX = 0, PIN_SERIAL1_RX = 1, PIN_SERIAL2_TX = 8, PIN_SERIAL2_RX = 9;
#define NOT_AN_INTERRUPT -1
#define digitalPinToInterrupt(p) ((p) < 30 ? (p) : NOT_AN_INTERRUPT)
#define digitalPinHasPWM(p) ((p) < 30)
#define analogInputToDigitalPin(p) ((p) < 4 ? (p) + 26 : -1)
#elif defined(VHAL_AVR)
/* M3 (38.3): Arduino AVR — chân analog là số chân Arduino (Uno/Nano A0 = 14, Mega A0 = 54) */
#define F_CPU 16000000L
#define NUM_DIGITAL_PINS ESP32_GPIO_COUNT
#define NUM_ANALOG_INPUTS AVR_NUM_ANALOG
static const uint8_t A0 = AVR_A0 + 0, A1 = AVR_A0 + 1, A2 = AVR_A0 + 2, A3 = AVR_A0 + 3, A4 = AVR_A0 + 4,
                     A5 = AVR_A0 + 5;
#if AVR_NUM_ANALOG > 6
static const uint8_t A6 = AVR_A0 + 6, A7 = AVR_A0 + 7;
#endif
#if AVR_NUM_ANALOG > 8
static const uint8_t A8 = AVR_A0 + 8, A9 = AVR_A0 + 9, A10 = AVR_A0 + 10, A11 = AVR_A0 + 11, A12 = AVR_A0 + 12,
                     A13 = AVR_A0 + 13, A14 = AVR_A0 + 14, A15 = AVR_A0 + 15;
#endif
static const uint8_t SDA = AVR_A0 == 54 ? 20 : AVR_A0 + 4, SCL = AVR_A0 == 54 ? 21 : AVR_A0 + 5;
static const uint8_t SS = AVR_A0 == 54 ? 53 : 10, MOSI = AVR_A0 == 54 ? 51 : 11, MISO = AVR_A0 == 54 ? 50 : 12,
                     SCK = AVR_A0 == 54 ? 52 : 13;
#define NOT_AN_INTERRUPT -1
#define analogInputToDigitalPin(p) ((p) < AVR_NUM_ANALOG ? (p) + AVR_A0 : -1)
#if AVR_A0 == 54
#define digitalPinToInterrupt(p) ((p) == 2 ? 0 : ((p) == 3 ? 1 : ((p) >= 18 && (p) <= 21 ? 23 - (p) : NOT_AN_INTERRUPT)))
#else
#define digitalPinToInterrupt(p) ((p) == 2 ? 0 : ((p) == 3 ? 1 : NOT_AN_INTERRUPT))
#endif
#define digitalPinHasPWM(p) vhal_avr_has_pwm(p)
/* analogReference: DEFAULT 5 V, INTERNAL 1,1 V (328P), INTERNAL1V1 / INTERNAL2V56 (2560), EXTERNAL (cảnh báo, giữ 5 V) */
#define DEFAULT 1
#define EXTERNAL 0
#if AVR_A0 == 54
#define INTERNAL1V1 2
#define INTERNAL2V56 3
#define INTERNAL INTERNAL1V1
#else
#define INTERNAL 3
#endif
#elif defined(VHAL_ESP32_S3)
#define A0 1
#define A3 4
#define A4 5
#define A5 6
#elif defined(VHAL_ESP32_C3)
#define A0 0
#define A3 3
#define A4 4
#define A5 5
#else
#define A0 36
#define A3 39
#define A4 32
#define A5 33
#endif
#if !defined(VHAL_AVR) && !defined(VHAL_RP2)
#define A6 34
#define A7 35
#define digitalPinToInterrupt(p) (p)
#endif

#define PI         3.1415926535897932384626433832795
#define HALF_PI    1.5707963267948966192313216916398
#define TWO_PI     6.283185307179586476925286766559
#define DEG_TO_RAD 0.017453292519943295769236907684886
#define RAD_TO_DEG 57.295779513082320876798154814105
#define EULER      2.718281828459045235360287471352

/* Cấu hình khung UART như arduino-esp32 (bit 0-1 chẵn lẻ, 2-3 số bit dữ liệu, 4-5 bit dừng) */
#define SERIAL_5N1 0x8000010
#define SERIAL_6N1 0x8000014
#define SERIAL_7N1 0x8000018
#define SERIAL_8N1 0x800001c
#define SERIAL_5N2 0x8000030
#define SERIAL_6N2 0x8000034
#define SERIAL_7N2 0x8000038
#define SERIAL_8N2 0x800003c
#define SERIAL_7E1 0x800001a
#define SERIAL_8E1 0x800001e
#define SERIAL_7O1 0x800001b
#define SERIAL_8O1 0x800001f
#define SERIAL_8E2 0x800003e
#define SERIAL_8O2 0x800003f
#define DEC 10
#define HEX 16
#define OCT 8
#define BIN 2

typedef bool boolean;
typedef uint8_t byte;
typedef uint16_t word;

#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))
#define radians(deg) ((deg) * DEG_TO_RAD)
#define degrees(rad) ((rad) * RAD_TO_DEG)
#define sq(x) ((x) * (x))
#define lowByte(w)  ((uint8_t)((w) & 0xff))
#define highByte(w) ((uint8_t)((w) >> 8))
#define bitRead(value, bit)  (((value) >> (bit)) & 0x01)
#define bitSet(value, bit)   ((value) |= (1UL << (bit)))
#define bitClear(value, bit) ((value) &= ~(1UL << (bit)))
#define bitWrite(value, bit, bitvalue) ((bitvalue) ? bitSet(value, bit) : bitClear(value, bit))
#define bit(b) (1UL << (b))
/* Thanh ghi cổng (SPI mềm của thư viện): giả lập bằng bộ nhớ, không nối thiết bị ảo nào */
extern volatile uint32_t vhal_esp32_port_regs[4];
#define digitalPinToPort(pin) (((uint32_t)(pin) > 31) ? 1u : 0u)
#define digitalPinToBitMask(pin) (1UL << (((uint32_t)(pin)) & 31u))
#define portOutputRegister(port) (&vhal_esp32_port_regs[(port) & 1u])
#define portInputRegister(port) (&vhal_esp32_port_regs[2u + ((port) & 1u)])
#ifdef __cplusplus
class __FlashStringHelper;
#define F(string_literal) (reinterpret_cast<const __FlashStringHelper *>(string_literal))
#define FPSTR(p) (reinterpret_cast<const __FlashStringHelper *>(p))
#else
#define F(string_literal) (string_literal)
#endif
#define PROGMEM
#define ARDUINO_ISR_ATTR
/* pgmspace (ESP32: flash ánh xạ vào bộ nhớ, đọc thẳng) — thư viện Adafruit dùng */
#define PGM_P const char *
#define PSTR(s) (s)
#define pgm_read_byte(addr)  (*(const uint8_t *)(addr))
#define pgm_read_word(addr)  (*(const uint16_t *)(addr))
#define pgm_read_dword(addr) (*(const uint32_t *)(addr))
#define pgm_read_float(addr) (*(const float *)(addr))
#define pgm_read_ptr(addr)   (*(void *const *)(addr))
#define pgm_read_byte_near(addr) pgm_read_byte(addr)
#define pgm_read_word_near(addr) pgm_read_word(addr)
#define memcpy_P memcpy
#define strlen_P strlen
#define strcpy_P strcpy
#define strncpy_P strncpy
#define strcmp_P strcmp
#define sprintf_P sprintf
#define snprintf_P snprintf
#ifndef LSBFIRST
#define LSBFIRST 0
#define MSBFIRST 1
#endif
#define _BV(b) (1UL << (b))
/* Phiên bản core: shim theo API core 3.x (ledcAttach theo chân), vẫn nhận API 2.x (ledcSetup) */
#define ESP_ARDUINO_VERSION_VAL(major, minor, patch) (((major) << 16) | ((minor) << 8) | (patch))
#define ESP_ARDUINO_VERSION_MAJOR 3
#define ESP_ARDUINO_VERSION_MINOR 3
#define ESP_ARDUINO_VERSION_PATCH 0
#define ESP_ARDUINO_VERSION ESP_ARDUINO_VERSION_VAL(3, 3, 0)

#ifdef __cplusplus
using std::abs;
using std::max;
using std::min;
using std::isinf;
using std::isnan;
using ::round;

extern "C" {
#endif
void pinMode(uint8_t pin, uint8_t mode);
#if defined(VHAL_AVR)
void analogReference(uint8_t mode);
int vhal_avr_has_pwm(uint8_t pin);
#endif
#if defined(VHAL_RP2)
void analogWriteFreq(uint32_t freq);       /* arduino-pico: mặc định 1 kHz */
void analogWriteRange(uint32_t range);     /* mặc định 255 */
#endif
void digitalWrite(uint8_t pin, uint8_t val);
/* M2 (37.3): LED RGB WS2812 (core 3.x). pin = chân GPIO hoặc RGB_BUILTIN; r, g, b 0..255. */
void rgbLedWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue);
void neopixelWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue);
int digitalRead(uint8_t pin);
uint16_t analogRead(uint8_t pin);
uint32_t analogReadMilliVolts(uint8_t pin);
void analogReadResolution(uint8_t bits);
void analogWrite(uint8_t pin, int value);
void analogWriteResolution(uint8_t bits);
bool setCpuFrequencyMhz(uint32_t cpu_freq_mhz);                                /* 80 / 160 / 240 */
uint32_t getCpuFrequencyMhz(void);
uint32_t getApbFrequency(void);
uint32_t ledcSetup(uint8_t channel, uint32_t freq, uint8_t resolution_bits);    /* core 2.x */
void ledcAttachPin(uint8_t pin, uint8_t channel);                               /* core 2.x */
void ledcDetachPin(uint8_t pin);                                                /* core 2.x */
bool ledcAttach(uint8_t pin, uint32_t freq, uint8_t resolution);                /* core 3.x */
bool ledcAttachChannel(uint8_t pin, uint32_t freq, uint8_t resolution, uint8_t channel);
bool ledcDetach(uint8_t pin);
bool ledcWrite(uint8_t pin_or_channel, uint32_t duty);  /* 3.x: theo chân; 2.x: theo kênh đã ledcAttachPin */
uint32_t ledcRead(uint8_t pin_or_channel);
uint32_t ledcWriteTone(uint8_t pin_or_channel, uint32_t freq);                 /* 50 % duty; 0 = tắt */
uint32_t ledcChangeFrequency(uint8_t pin, uint32_t freq, uint8_t resolution);  /* core 3.x */
void tone(uint8_t pin, unsigned int frequency, unsigned long duration = 0);    /* buzzer GPIO32 */
void noTone(uint8_t pin);
void attachInterrupt(uint8_t pin, void (*isr)(void), int mode);
void attachInterruptArg(uint8_t pin, void (*isr)(void *), void *arg, int mode);
void detachInterrupt(uint8_t pin);
void noInterrupts(void);
void interrupts(void);
void delay(uint32_t ms);
void delayMicroseconds(uint32_t us);
unsigned long millis(void);
unsigned long micros(void);
/* Độ rộng xung (µs) ở mức state trên chân; 0 nếu hết giờ. ECHO của HC-SR04 ảo đo chính xác (13.6). */
unsigned long pulseIn(uint8_t pin, uint8_t state, unsigned long timeout = 1000000UL);
unsigned long pulseInLong(uint8_t pin, uint8_t state, unsigned long timeout = 1000000UL);
/* F6 (21.3): như core Arduino — dịch 8 bit ra / vào bằng digitalWrite / digitalRead (74HC595, 74HC165) */
void shiftOut(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder, uint8_t val);
uint8_t shiftIn(uint8_t dataPin, uint8_t clockPin, uint8_t bitOrder);
void yield(void);
void randomSeed(unsigned long seed);
#ifdef __cplusplus
}

/* ---- Timer phần cứng (esp32-hal-timer): API core 3.x và core 2.x ------- */
typedef struct vhal_hw_timer hw_timer_t;
hw_timer_t *timerBegin(uint32_t frequency);                                   /* 3.x: tần số đếm (Hz) */
hw_timer_t *timerBegin(uint8_t num, uint16_t divider, bool countUp);          /* 2.x: 80 MHz / divider */
void timerEnd(hw_timer_t *timer);
void timerStart(hw_timer_t *timer);
void timerStop(hw_timer_t *timer);
void timerRestart(hw_timer_t *timer);
void timerWrite(hw_timer_t *timer, uint64_t val);
uint64_t timerRead(hw_timer_t *timer);
uint64_t timerReadMicros(hw_timer_t *timer);
uint64_t timerReadMillis(hw_timer_t *timer);
uint64_t timerReadMilis(hw_timer_t *timer);                                   /* tên gốc (sai chính tả) của core */
double timerReadSeconds(hw_timer_t *timer);
uint32_t timerGetFrequency(hw_timer_t *timer);
void timerAttachInterrupt(hw_timer_t *timer, void (*userFunc)(void));         /* 3.x */
void timerAttachInterrupt(hw_timer_t *timer, void (*userFunc)(void), bool edge); /* 2.x */
void timerAttachInterruptArg(hw_timer_t *timer, void (*userFunc)(void *), void *arg);
void timerDetachInterrupt(hw_timer_t *timer);
void timerAlarm(hw_timer_t *timer, uint64_t alarm_value, bool autoreload, uint64_t reload_count); /* 3.x */
void timerAlarmWrite(hw_timer_t *timer, uint64_t alarm_value, bool autoreload);                  /* 2.x */
void timerAlarmEnable(hw_timer_t *timer);
void timerAlarmDisable(hw_timer_t *timer);
bool timerAlarmEnabled(hw_timer_t *timer);

long random(long howbig);
long random(long howsmall, long howbig);
long map(long x, long in_min, long in_max, long out_min, long out_max);

/* ---- String ------------------------------------------------------------ */
class String {
public:
    String(const char *cstr = "");
    String(const String &s) = default;
    String(String &&s) = default;
    String(const std::string &s) : s_(s) { }
    explicit String(char c);
    explicit String(unsigned char v, unsigned char base = 10);
    explicit String(int v, unsigned char base = 10);
    explicit String(unsigned int v, unsigned char base = 10);
    explicit String(long v, unsigned char base = 10);
    explicit String(unsigned long v, unsigned char base = 10);
    explicit String(long long v, unsigned char base = 10);
    explicit String(unsigned long long v, unsigned char base = 10);
    explicit String(float v, unsigned int decimals = 2);
    explicit String(double v, unsigned int decimals = 2);
    String &operator=(const String &) = default;
    String &operator=(String &&) = default;
    String &operator=(const char *c) { s_ = c ? c : ""; return *this; }

    unsigned int length() const { return (unsigned int)s_.size(); }
    bool isEmpty() const { return s_.empty(); }
    const char *c_str() const { return s_.c_str(); }
    bool reserve(unsigned int n) { s_.reserve(n); return true; }
    char charAt(unsigned int i) const { return i < s_.size() ? s_[i] : 0; }
    void setCharAt(unsigned int i, char c) { if (i < s_.size()) s_[i] = c; }
    char operator[](unsigned int i) const { return charAt(i); }
    char &operator[](unsigned int i) { return s_[i]; }

    bool concat(const String &s) { s_ += s.s_; return true; }
    bool concat(const char *c) { if (c) s_ += c; return true; }
    bool concat(char c) { s_ += c; return true; }
    template <typename T> bool concat(T v) { s_ += String(v).s_; return true; }
    template <typename T> String &operator+=(const T &v) { concat(v); return *this; }

    int compareTo(const String &s) const { return s_.compare(s.s_); }
    bool equals(const String &s) const { return s_ == s.s_; }
    bool equals(const char *c) const { return s_ == (c ? c : ""); }
    bool equalsIgnoreCase(const String &s) const;
    bool startsWith(const String &p) const { return s_.compare(0, p.s_.size(), p.s_) == 0; }
    bool startsWith(const String &p, unsigned int off) const { return off <= s_.size() && s_.compare(off, p.s_.size(), p.s_) == 0; }
    bool endsWith(const String &p) const { return s_.size() >= p.s_.size() && s_.compare(s_.size() - p.s_.size(), p.s_.size(), p.s_) == 0; }

    int indexOf(char c, unsigned int from = 0) const { size_t r = s_.find(c, from); return r == std::string::npos ? -1 : (int)r; }
    int indexOf(const String &s, unsigned int from = 0) const { size_t r = s_.find(s.s_, from); return r == std::string::npos ? -1 : (int)r; }
    int lastIndexOf(char c) const { size_t r = s_.rfind(c); return r == std::string::npos ? -1 : (int)r; }
    int lastIndexOf(const String &s) const { size_t r = s_.rfind(s.s_); return r == std::string::npos ? -1 : (int)r; }
    String substring(unsigned int begin) const { return begin >= s_.size() ? String() : String(s_.substr(begin)); }
    String substring(unsigned int begin, unsigned int end) const;

    void replace(char find, char repl) { std::replace(s_.begin(), s_.end(), find, repl); }
    void replace(const String &find, const String &repl);
    void remove(unsigned int index) { if (index < s_.size()) s_.erase(index); }
    void remove(unsigned int index, unsigned int count) { if (index < s_.size()) s_.erase(index, count); }
    void toLowerCase();
    void toUpperCase();
    void trim();

    long toInt() const { return strtol(s_.c_str(), nullptr, 10); }
    float toFloat() const { return (float)strtod(s_.c_str(), nullptr); }
    double toDouble() const { return strtod(s_.c_str(), nullptr); }

    friend bool operator==(const String &a, const String &b) { return a.s_ == b.s_; }
    friend bool operator==(const String &a, const char *b) { return a.equals(b); }
    friend bool operator==(const char *a, const String &b) { return b.equals(a); }
    friend bool operator!=(const String &a, const String &b) { return !(a == b); }
    friend bool operator!=(const String &a, const char *b) { return !(a == b); }
    friend bool operator!=(const char *a, const String &b) { return !(a == b); }
    friend bool operator<(const String &a, const String &b) { return a.s_ < b.s_; }
    friend bool operator>(const String &a, const String &b) { return a.s_ > b.s_; }

    friend String operator+(const String &a, const String &b) { return String(a.s_ + b.s_); }
    friend String operator+(const String &a, const char *b) { return String(a.s_ + (b ? b : "")); }
    friend String operator+(const char *a, const String &b) { return String(std::string(a ? a : "") + b.s_); }
    friend String operator+(const String &a, char b) { return String(a.s_ + b); }
    friend String operator+(const String &a, int b) { return a + String(b); }
    friend String operator+(const String &a, unsigned int b) { return a + String(b); }
    friend String operator+(const String &a, long b) { return a + String(b); }
    friend String operator+(const String &a, unsigned long b) { return a + String(b); }
    friend String operator+(const String &a, float b) { return a + String(b); }
    friend String operator+(const String &a, double b) { return a + String(b); }

private:
    std::string s_;
};

/* ---- Print / Stream / HardwareSerial ----------------------------------- */
#pragma push_macro("printf")
#undef printf
class Print;
class Printable {                 /* G4b: IPAddress… in được bằng Serial.print */
public:
    virtual ~Printable() { }
    virtual size_t printTo(Print &p) const = 0;
};
class Print {
public:
    virtual ~Print() { }
    virtual size_t write(uint8_t c) = 0;
    virtual size_t write(const uint8_t *buffer, size_t size);
    size_t write(const char *str) { return str ? write((const uint8_t *)str, strlen(str)) : 0; }
    size_t write(const char *buffer, size_t size) { return write((const uint8_t *)buffer, size); }

    size_t print(const char *s) { return write(s); }
    size_t print(const __FlashStringHelper *s) { return write((const char *)s); }
    size_t print(const String &s) { return write(s.c_str()); }
    size_t print(char c) { return write((uint8_t)c); }
    size_t print(unsigned char v, int base = DEC) { return printNumber((unsigned long long)v, base); }
    size_t print(int v, int base = DEC) { return printSigned((long long)v, base); }
    size_t print(unsigned int v, int base = DEC) { return printNumber((unsigned long long)v, base); }
    size_t print(long v, int base = DEC) { return printSigned((long long)v, base); }
    size_t print(unsigned long v, int base = DEC) { return printNumber((unsigned long long)v, base); }
    size_t print(long long v, int base = DEC) { return printSigned(v, base); }
    size_t print(unsigned long long v, int base = DEC) { return printNumber(v, base); }
    size_t print(double v, int digits = 2) { return printFloat(v, digits); }
    size_t print(const Printable &x) { return x.printTo(*this); }

    size_t println() { return write("\r\n"); }
    template <typename T> size_t println(const T &v) { size_t n = print(v); return n + println(); }
    template <typename T> size_t println(const T &v, int fmt) { size_t n = print(v, fmt); return n + println(); }

    size_t printf(const char *fmt, ...) VHAL_PRINTF_LIKE(2, 3);
    size_t vhal_printf(const char *fmt, ...) VHAL_PRINTF_LIKE(2, 3);   /* đích của macro printf trong vhal_prelude.h */
    virtual void flush() { }

private:
    size_t printNumber(unsigned long long n, int base);
    size_t printSigned(long long n, int base);
    size_t printFloat(double v, int digits);
};
#pragma pop_macro("printf")

class Stream : public Print {
public:
    virtual int available() = 0;
    virtual int read() = 0;
    virtual int peek() = 0;
    void setTimeout(unsigned long ms) { timeout_ = ms; }
    unsigned long getTimeout() const { return timeout_; }
    String readString();
    String readStringUntil(char terminator);
    size_t readBytes(char *buffer, size_t length);
    size_t readBytes(uint8_t *buffer, size_t length) { return readBytes((char *)buffer, length); }
    size_t readBytesUntil(char terminator, char *buffer, size_t length);
    long parseInt();
    float parseFloat();
protected:
    int timedRead();
    int timedPeek();
    unsigned long timeout_ = 1000;
};

class HardwareSerial : public Stream {
public:
    explicit HardwareSerial(int num) : num_(num) { }
    void begin(unsigned long baud, uint32_t config = SERIAL_8N1, int8_t rxPin = -1, int8_t txPin = -1,
               bool invert = false, unsigned long timeout_ms = 20000UL);
    void end() { }
    int available() override;
    int read() override;
    int peek() override;
    int availableForWrite() { return 128; }
    void flush() override { }
    size_t write(uint8_t c) override;
    size_t write(const uint8_t *buffer, size_t size) override;
    using Print::write;
    operator bool() const { return true; }
    bool setTX(int pin) { tx_pin_ = pin; return true; }     /* arduino-pico (M4): đổi chân trước begin() */
    bool setRX(int pin) { rx_pin_ = pin; return true; }
    bool setPinout(int tx, int rx) { tx_pin_ = tx; rx_pin_ = rx; return true; }
private:
    int tx_pin_ = -1, rx_pin_ = -1;
    bool mapped() const;
    int getc_();
    int num_;
    int peeked_ = -1;
    bool linked_ = false;      /* G2: UART1/UART2 có dây sang board khác */
    char port_[8] = "";
};

extern HardwareSerial Serial;
extern HardwareSerial Serial1;
extern HardwareSerial Serial2;
#if defined(VHAL_AVR_MEGA)
extern HardwareSerial Serial3;
#endif

void setup(void);
void loop(void);
#if defined(VHAL_RP2)
/* M4 (39.1): setup1()/loop1() của core1 KHÔNG chạy trong Mô phỏng nhanh (cảnh báo khi build).
 * Đối tượng rp2040 của arduino-pico (một phần): */
class VhalRP2040 {
public:
    uint32_t f_cpu();
    uint32_t getCycleCount();
    uint64_t getCycleCount64();
    int getFreeHeap() { return 200 * 1024; }
    void reboot() { }
    void idleOtherCore() { }
    void resumeOtherCore() { }
};
extern VhalRP2040 rp2040;
#endif
#endif /* __cplusplus */

/* <cstdio> (bị <string> kéo vào) đã #undef printf/puts/putchar: đặt lại chuyển
 * hướng sang UART ảo như vhal_prelude.h (Serial.printf -> Print::vhal_printf). */
#undef printf
#undef puts
#undef putchar
#define printf  vhal_printf
#define puts    vhal_puts
#define putchar vhal_putchar

#if defined(VHAL_AVR) && defined(__cplusplus)
/* M3: core AVR thật include sẵn avr/io.h (PORTx/DDRx/PINx) và avr/interrupt.h (sei/cli) */
#include "avr/io.h"
#include "avr/interrupt.h"
#endif

#endif /* Arduino_h */
