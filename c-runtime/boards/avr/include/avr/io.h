/*
 * avr/io.h — M3 (PROJECT_SPEC 38.3): thanh ghi cổng AVR cho Mô phỏng nhanh.
 * PORTx / DDRx / PINx là đối tượng C++ proxy: ghi/đọc đổi chân thật qua bảng cổng<->chân của board
 * (sinh từ variants/{standard,mega}/pins_arduino.h của core arduino:avr 1.8.7). PINx = mask đảo chân như chip thật.
 * Thanh ghi khác (TCCR*, TIMSK*, OCR*, ADMUX, UCSR*...) KHÔNG định nghĩa: Mô phỏng nhanh báo lỗi có cấu trúc
 * (avr_reg_unsupported) thay vì chạy sai âm thầm.
 */
#ifndef VHAL_AVR_IO_H
#define VHAL_AVR_IO_H
#include <stdint.h>
#include "avr/sfr_defs.h"

#ifdef __cplusplus
extern "C" {
#endif
uint8_t vhal_avr_port_get(int port, int kind);           /* kind 0 = PORT, 1 = DDR, 2 = PIN; port 0 = A, 1 = B ... */
void    vhal_avr_port_set(int port, int kind, uint8_t value);
#ifdef __cplusplus
}

class VhalAvrReg {
public:
    constexpr VhalAvrReg(int port, int kind) : port_(port), kind_(kind) { }
    operator uint8_t() const { return vhal_avr_port_get(port_, kind_); }
    const VhalAvrReg &operator=(uint8_t v) const { vhal_avr_port_set(port_, kind_, v); return *this; }
    const VhalAvrReg &operator=(const VhalAvrReg &o) const { return *this = (uint8_t)o; }
    const VhalAvrReg &operator|=(uint8_t v) const { return *this = (uint8_t)(get_() | v); }
    const VhalAvrReg &operator&=(uint8_t v) const { return *this = (uint8_t)(get_() & v); }
    const VhalAvrReg &operator^=(uint8_t v) const { return *this = (uint8_t)(get_() ^ v); }
    const VhalAvrReg &operator<<=(int n) const { return *this = (uint8_t)(get_() << n); }
    const VhalAvrReg &operator>>=(int n) const { return *this = (uint8_t)(get_() >> n); }
private:
    /* PINx |= m: trên chip thật chỉ bit 1 được ghi (đảo chân); đọc-sửa-ghi chỉ áp cho PORT/DDR */
    uint8_t get_() const { return kind_ == 2 ? 0 : vhal_avr_port_get(port_, kind_); }
    int port_, kind_;
};

#define VHAL_AVR_PORT(L, n) \
    static const VhalAvrReg PORT##L(n, 0); static const VhalAvrReg DDR##L(n, 1); static const VhalAvrReg PIN##L(n, 2);
VHAL_AVR_PORT(B, 1)
VHAL_AVR_PORT(C, 2)
VHAL_AVR_PORT(D, 3)
#if defined(VHAL_AVR_MEGA)
VHAL_AVR_PORT(A, 0)
VHAL_AVR_PORT(E, 4)
VHAL_AVR_PORT(F, 5)
VHAL_AVR_PORT(G, 6)
VHAL_AVR_PORT(H, 7)
VHAL_AVR_PORT(J, 8)
VHAL_AVR_PORT(K, 9)
VHAL_AVR_PORT(L, 10)
#endif
#undef VHAL_AVR_PORT
#endif /* __cplusplus */

/* tên bit dùng kèm _BV() trong bài học: PB5, DDD2, PORTD3, PIND2 ... */
#define PA0 0
#define PA1 1
#define PA2 2
#define PA3 3
#define PA4 4
#define PA5 5
#define PA6 6
#define PA7 7
#define PB0 0
#define PB1 1
#define PB2 2
#define PB3 3
#define PB4 4
#define PB5 5
#define PB6 6
#define PB7 7
#define PC0 0
#define PC1 1
#define PC2 2
#define PC3 3
#define PC4 4
#define PC5 5
#define PC6 6
#define PC7 7
#define PD0 0
#define PD1 1
#define PD2 2
#define PD3 3
#define PD4 4
#define PD5 5
#define PD6 6
#define PD7 7
#define PE0 0
#define PE1 1
#define PE2 2
#define PE3 3
#define PE4 4
#define PE5 5
#define PE6 6
#define PE7 7
#define PF0 0
#define PF1 1
#define PF2 2
#define PF3 3
#define PF4 4
#define PF5 5
#define PF6 6
#define PF7 7
#define PG0 0
#define PG1 1
#define PG2 2
#define PG3 3
#define PG4 4
#define PG5 5
#define PG6 6
#define PG7 7
#define PH0 0
#define PH1 1
#define PH2 2
#define PH3 3
#define PH4 4
#define PH5 5
#define PH6 6
#define PH7 7
#define PJ0 0
#define PJ1 1
#define PJ2 2
#define PJ3 3
#define PJ4 4
#define PJ5 5
#define PJ6 6
#define PJ7 7
#define PK0 0
#define PK1 1
#define PK2 2
#define PK3 3
#define PK4 4
#define PK5 5
#define PK6 6
#define PK7 7
#define PL0 0
#define PL1 1
#define PL2 2
#define PL3 3
#define PL4 4
#define PL5 5
#define PL6 6
#define PL7 7
#define DDA0 0
#define PORTA0 0
#define PINA0 0
#define DDA1 1
#define PORTA1 1
#define PINA1 1
#define DDA2 2
#define PORTA2 2
#define PINA2 2
#define DDA3 3
#define PORTA3 3
#define PINA3 3
#define DDA4 4
#define PORTA4 4
#define PINA4 4
#define DDA5 5
#define PORTA5 5
#define PINA5 5
#define DDA6 6
#define PORTA6 6
#define PINA6 6
#define DDA7 7
#define PORTA7 7
#define PINA7 7
#define DDB0 0
#define PORTB0 0
#define PINB0 0
#define DDB1 1
#define PORTB1 1
#define PINB1 1
#define DDB2 2
#define PORTB2 2
#define PINB2 2
#define DDB3 3
#define PORTB3 3
#define PINB3 3
#define DDB4 4
#define PORTB4 4
#define PINB4 4
#define DDB5 5
#define PORTB5 5
#define PINB5 5
#define DDB6 6
#define PORTB6 6
#define PINB6 6
#define DDB7 7
#define PORTB7 7
#define PINB7 7
#define DDC0 0
#define PORTC0 0
#define PINC0 0
#define DDC1 1
#define PORTC1 1
#define PINC1 1
#define DDC2 2
#define PORTC2 2
#define PINC2 2
#define DDC3 3
#define PORTC3 3
#define PINC3 3
#define DDC4 4
#define PORTC4 4
#define PINC4 4
#define DDC5 5
#define PORTC5 5
#define PINC5 5
#define DDC6 6
#define PORTC6 6
#define PINC6 6
#define DDC7 7
#define PORTC7 7
#define PINC7 7
#define DDD0 0
#define PORTD0 0
#define PIND0 0
#define DDD1 1
#define PORTD1 1
#define PIND1 1
#define DDD2 2
#define PORTD2 2
#define PIND2 2
#define DDD3 3
#define PORTD3 3
#define PIND3 3
#define DDD4 4
#define PORTD4 4
#define PIND4 4
#define DDD5 5
#define PORTD5 5
#define PIND5 5
#define DDD6 6
#define PORTD6 6
#define PIND6 6
#define DDD7 7
#define PORTD7 7
#define PIND7 7
#define DDE0 0
#define PORTE0 0
#define PINE0 0
#define DDE1 1
#define PORTE1 1
#define PINE1 1
#define DDE2 2
#define PORTE2 2
#define PINE2 2
#define DDE3 3
#define PORTE3 3
#define PINE3 3
#define DDE4 4
#define PORTE4 4
#define PINE4 4
#define DDE5 5
#define PORTE5 5
#define PINE5 5
#define DDE6 6
#define PORTE6 6
#define PINE6 6
#define DDE7 7
#define PORTE7 7
#define PINE7 7
#define DDF0 0
#define PORTF0 0
#define PINF0 0
#define DDF1 1
#define PORTF1 1
#define PINF1 1
#define DDF2 2
#define PORTF2 2
#define PINF2 2
#define DDF3 3
#define PORTF3 3
#define PINF3 3
#define DDF4 4
#define PORTF4 4
#define PINF4 4
#define DDF5 5
#define PORTF5 5
#define PINF5 5
#define DDF6 6
#define PORTF6 6
#define PINF6 6
#define DDF7 7
#define PORTF7 7
#define PINF7 7
#define DDG0 0
#define PORTG0 0
#define PING0 0
#define DDG1 1
#define PORTG1 1
#define PING1 1
#define DDG2 2
#define PORTG2 2
#define PING2 2
#define DDG3 3
#define PORTG3 3
#define PING3 3
#define DDG4 4
#define PORTG4 4
#define PING4 4
#define DDG5 5
#define PORTG5 5
#define PING5 5
#define DDG6 6
#define PORTG6 6
#define PING6 6
#define DDG7 7
#define PORTG7 7
#define PING7 7
#define DDH0 0
#define PORTH0 0
#define PINH0 0
#define DDH1 1
#define PORTH1 1
#define PINH1 1
#define DDH2 2
#define PORTH2 2
#define PINH2 2
#define DDH3 3
#define PORTH3 3
#define PINH3 3
#define DDH4 4
#define PORTH4 4
#define PINH4 4
#define DDH5 5
#define PORTH5 5
#define PINH5 5
#define DDH6 6
#define PORTH6 6
#define PINH6 6
#define DDH7 7
#define PORTH7 7
#define PINH7 7
#define DDJ0 0
#define PORTJ0 0
#define PINJ0 0
#define DDJ1 1
#define PORTJ1 1
#define PINJ1 1
#define DDJ2 2
#define PORTJ2 2
#define PINJ2 2
#define DDJ3 3
#define PORTJ3 3
#define PINJ3 3
#define DDJ4 4
#define PORTJ4 4
#define PINJ4 4
#define DDJ5 5
#define PORTJ5 5
#define PINJ5 5
#define DDJ6 6
#define PORTJ6 6
#define PINJ6 6
#define DDJ7 7
#define PORTJ7 7
#define PINJ7 7
#define DDK0 0
#define PORTK0 0
#define PINK0 0
#define DDK1 1
#define PORTK1 1
#define PINK1 1
#define DDK2 2
#define PORTK2 2
#define PINK2 2
#define DDK3 3
#define PORTK3 3
#define PINK3 3
#define DDK4 4
#define PORTK4 4
#define PINK4 4
#define DDK5 5
#define PORTK5 5
#define PINK5 5
#define DDK6 6
#define PORTK6 6
#define PINK6 6
#define DDK7 7
#define PORTK7 7
#define PINK7 7
#define DDL0 0
#define PORTL0 0
#define PINL0 0
#define DDL1 1
#define PORTL1 1
#define PINL1 1
#define DDL2 2
#define PORTL2 2
#define PINL2 2
#define DDL3 3
#define PORTL3 3
#define PINL3 3
#define DDL4 4
#define PORTL4 4
#define PINL4 4
#define DDL5 5
#define PORTL5 5
#define PINL5 5
#define DDL6 6
#define PORTL6 6
#define PINL6 6
#define DDL7 7
#define PORTL7 7
#define PINL7 7
#endif
