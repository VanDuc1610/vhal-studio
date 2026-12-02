/* util/delay.h — M3 */
#ifndef VHAL_UTIL_DELAY_H
#define VHAL_UTIL_DELAY_H
#include "Arduino.h"
#define _delay_ms(ms) delay((uint32_t)(ms))
#define _delay_us(us) delayMicroseconds((uint32_t)(us))
#endif
