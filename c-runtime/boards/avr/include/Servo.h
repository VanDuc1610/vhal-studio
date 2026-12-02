/*
 * Servo.h — M3 (38.3): thư viện Servo của Arduino AVR cho Mô phỏng nhanh (tối đa 12 servo).
 * Xung đi qua đường PWM 50 Hz của shim (servo ảo theo vhal.json wiring.servo).
 */
#ifndef VHAL_SERVO_H
#define VHAL_SERVO_H
#include "Arduino.h"
#define MIN_PULSE_WIDTH 544
#define MAX_PULSE_WIDTH 2400
#define DEFAULT_PULSE_WIDTH 1500
#define MAX_SERVOS 12
#define INVALID_SERVO 255

class Servo {
public:
    uint8_t attach(int pin) { return attach(pin, MIN_PULSE_WIDTH, MAX_PULSE_WIDTH); }
    uint8_t attach(int pin, int mn, int mx) {
        if (count_() >= MAX_SERVOS && pin_ < 0) return INVALID_SERVO;
        if (pin_ < 0) count_()++;
        pin_ = pin; min_ = mn; max_ = mx;
        pinMode((uint8_t)pin, OUTPUT);
        esp32_pin_pwm_freq(pin, 50u);
        writeMicroseconds(us_);
        return (uint8_t)(count_() - 1);
    }
    void detach() { if (pin_ >= 0) { esp32_pin_pwm_detach(pin_); count_()--; } pin_ = -1; }
    void write(int v) {
        if (v < MIN_PULSE_WIDTH) { v = v < 0 ? 0 : (v > 180 ? 180 : v); v = (int)map(v, 0, 180, min_, max_); }
        writeMicroseconds(v);
    }
    void writeMicroseconds(int v) {
        us_ = v < min_ ? min_ : (v > max_ ? max_ : v);
        if (pin_ >= 0) esp32_pin_pwm(pin_, (uint32_t)us_, 20000u);   /* 50 Hz: duty/20000 x 20 ms = us */
    }
    int read() { return (int)map(us_, min_, max_, 0, 180); }
    int readMicroseconds() { return us_; }
    bool attached() { return pin_ >= 0; }
private:
    static int &count_() { static int n = 0; return n; }
    int pin_ = -1, min_ = MIN_PULSE_WIDTH, max_ = MAX_PULSE_WIDTH, us_ = DEFAULT_PULSE_WIDTH;
};
#endif
