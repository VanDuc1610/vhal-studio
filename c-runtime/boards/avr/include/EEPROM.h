/*
 * EEPROM.h — M3 (38.3): EEPROM của AVR (1 KB 328P, 4 KB 2560), giữ trong một lần chạy, đầu vào 0xFF.
 * API như thư viện EEPROM của core arduino:avr (read/write/update/get/put/operator[]/length).
 */
#ifndef VHAL_EEPROM_H
#define VHAL_EEPROM_H
#include <stdint.h>
#include <string.h>
#if defined(VHAL_AVR_MEGA)
#define VHAL_EEPROM_SIZE 4096
#else
#define VHAL_EEPROM_SIZE 1024
#endif
extern "C" uint8_t *vhal_eeprom_mem(void);

struct EERef {
    explicit EERef(int i) : index(i) { }
    operator uint8_t() const { return vhal_eeprom_mem()[index]; }
    EERef &operator=(uint8_t v) { vhal_eeprom_mem()[index] = v; return *this; }
    EERef &operator=(const EERef &r) { return *this = (uint8_t)r; }
    EERef &update(uint8_t v) { if ((uint8_t)*this != v) *this = v; return *this; }
    EERef &operator+=(uint8_t v) { return *this = (uint8_t)(*this + v); }
    EERef &operator-=(uint8_t v) { return *this = (uint8_t)(*this - v); }
    EERef &operator++() { return *this += 1; }
    EERef &operator--() { return *this -= 1; }
    int index;
};

class EEPROMClass {
public:
    uint8_t read(int idx) { return ok(idx) ? vhal_eeprom_mem()[idx] : 0; }
    void write(int idx, uint8_t v) { if (ok(idx)) vhal_eeprom_mem()[idx] = v; }
    void update(int idx, uint8_t v) { write(idx, v); }
    EERef operator[](int idx) { return EERef(ok(idx) ? idx : 0); }
    uint16_t length() { return VHAL_EEPROM_SIZE; }
    template <typename T> T &get(int idx, T &t) {
        if (idx >= 0 && idx + (int)sizeof(T) <= VHAL_EEPROM_SIZE) memcpy(&t, vhal_eeprom_mem() + idx, sizeof(T));
        return t;
    }
    template <typename T> const T &put(int idx, const T &t) {
        if (idx >= 0 && idx + (int)sizeof(T) <= VHAL_EEPROM_SIZE) memcpy(vhal_eeprom_mem() + idx, &t, sizeof(T));
        return t;
    }
    /* tương thích code viết cho ESP32 (EEPROM.begin/commit): không làm gì trên AVR */
    bool begin(size_t) { return true; }
    bool commit() { return true; }
private:
    static bool ok(int idx) { return idx >= 0 && idx < VHAL_EEPROM_SIZE; }
};
static EEPROMClass EEPROM;
#endif
