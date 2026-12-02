/*
 * avr_io.cpp — M3 (38.3): PORTx/DDRx/PINx -> chân Arduino, EEPROM. Bảng sinh từ core arduino:avr 1.8.7
 * (scratchpad gen_avr_shim.py).
 */
#include "Arduino.h"
#include "avr/io.h"

/* [cổng A..L (không có I)][bit] -> số chân Arduino, -1 = không đưa ra header */
#if defined(VHAL_AVR_MEGA)
static const int8_t PORT_PIN[11][8] = {
    /* PA */ {22, 23, 24, 25, 26, 27, 28, 29},
    /* PB */ {53, 52, 51, 50, 10, 11, 12, 13},
    /* PC */ {37, 36, 35, 34, 33, 32, 31, 30},
    /* PD */ {21, 20, 19, 18, -1, -1, -1, 38},
    /* PE */ { 0,  1, -1,  5,  2,  3, -1, -1},
    /* PF */ {54, 55, 56, 57, 58, 59, 60, 61},
    /* PG */ {41, 40, 39, -1, -1,  4, -1, -1},
    /* PH */ {17, 16, -1,  6,  7,  8,  9, -1},
    /* PJ */ {15, 14, -1, -1, -1, -1, -1, -1},
    /* PK */ {62, 63, 64, 65, 66, 67, 68, 69},
    /* PL */ {49, 48, 47, 46, 45, 44, 43, 42}
};
#else
static const int8_t PORT_PIN[11][8] = {
    /* PA */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PB */ { 8,  9, 10, 11, 12, 13, -1, -1},
    /* PC */ {14, 15, 16, 17, 18, 19, -1, -1},
    /* PD */ { 0,  1,  2,  3,  4,  5,  6,  7},
    /* PE */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PF */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PG */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PH */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PJ */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PK */ {-1, -1, -1, -1, -1, -1, -1, -1},
    /* PL */ {-1, -1, -1, -1, -1, -1, -1, -1}
};
#endif

static uint8_t s_port[11], s_ddr[11];

static void apply_pin(int port, int bit)
{
    int pin = PORT_PIN[port][bit];
    int out = (s_ddr[port] >> bit) & 1, hi = (s_port[port] >> bit) & 1;
    if (pin < 0) return;
    if (out) {
        pinMode((uint8_t)pin, OUTPUT);
        digitalWrite((uint8_t)pin, hi ? HIGH : LOW);
    } else {
        pinMode((uint8_t)pin, hi ? INPUT_PULLUP : INPUT);     /* PORT = 1 khi DDR = 0: bật pull-up */
    }
}

extern "C" uint8_t vhal_avr_port_get(int port, int kind)
{
    if (port < 0 || port >= 11) return 0;
    if (kind == 0) return s_port[port];
    if (kind == 1) return s_ddr[port];
    {
        uint8_t v = 0;
        for (int b = 0; b < 8; b++) {
            int pin = PORT_PIN[port][b];
            if (pin >= 0 && digitalRead((uint8_t)pin) == HIGH) v |= (uint8_t)(1u << b);
        }
        return v;
    }
}

extern "C" void vhal_avr_port_set(int port, int kind, uint8_t v)
{
    uint8_t changed;
    if (port < 0 || port >= 11) return;
    if (kind == 2) {                      /* ghi 1 vào PINx: đảo bit PORTx */
        changed = v;
        s_port[port] ^= v;
    } else if (kind == 0) {
        changed = (uint8_t)(s_port[port] ^ v);
        s_port[port] = v;
    } else {
        changed = (uint8_t)(s_ddr[port] ^ v);
        s_ddr[port] = v;
    }
    for (int b = 0; b < 8; b++)
        if ((changed >> b) & 1u) apply_pin(port, b);
}

#if defined(VHAL_AVR_MEGA)
static uint8_t s_eeprom[4096];
#else
static uint8_t s_eeprom[1024];
#endif
static int s_eeprom_init;

extern "C" uint8_t *vhal_eeprom_mem(void)
{
    if (!s_eeprom_init) { memset(s_eeprom, 0xFF, sizeof s_eeprom); s_eeprom_init = 1; }
    return s_eeprom;
}
