/* avr/interrupt.h — M3: sei()/cli(). ISR() và vector ngắt KHÔNG có trong Mô phỏng nhanh (38.1). */
#ifndef VHAL_AVR_INTERRUPT_H
#define VHAL_AVR_INTERRUPT_H
#include "Arduino.h"
#define sei() interrupts()
#define cli() noInterrupts()
#endif
