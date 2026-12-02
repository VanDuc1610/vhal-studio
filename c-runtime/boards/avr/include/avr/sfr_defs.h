/* avr/sfr_defs.h — tiện ích bit (M3) */
#ifndef VHAL_AVR_SFR_DEFS_H
#define VHAL_AVR_SFR_DEFS_H
#ifndef _BV
#define _BV(bit) (1u << (bit))
#endif
#define bit_is_set(sfr, bit) ((uint8_t)(sfr) & _BV(bit))
#define bit_is_clear(sfr, bit) (!((uint8_t)(sfr) & _BV(bit)))
#define loop_until_bit_is_set(sfr, bit) do { } while (bit_is_clear(sfr, bit))
#define loop_until_bit_is_clear(sfr, bit) do { } while (bit_is_set(sfr, bit))
#endif
