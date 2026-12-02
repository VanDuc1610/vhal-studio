/* IPAddress.h — Arduino (G4b, PROJECT_SPEC 28). */
#pragma once
#include "Arduino.h"

class IPAddress : public Printable {
public:
    IPAddress() : b_{0, 0, 0, 0} { }
    IPAddress(uint8_t a, uint8_t b, uint8_t c, uint8_t d) : b_{a, b, c, d} { }
    IPAddress(uint32_t v) : b_{(uint8_t)v, (uint8_t)(v >> 8), (uint8_t)(v >> 16), (uint8_t)(v >> 24)} { }
    IPAddress(const uint8_t *p) : b_{p[0], p[1], p[2], p[3]} { }
    bool fromString(const char *s)
    {
        unsigned a, b, c, d;
        if (s == nullptr || sscanf(s, "%u.%u.%u.%u", &a, &b, &c, &d) != 4 || a > 255 || b > 255 || c > 255 || d > 255) return false;
        b_[0] = (uint8_t)a; b_[1] = (uint8_t)b; b_[2] = (uint8_t)c; b_[3] = (uint8_t)d;
        return true;
    }
    bool fromString(const String &s) { return fromString(s.c_str()); }
    operator uint32_t() const { return (uint32_t)b_[0] | ((uint32_t)b_[1] << 8) | ((uint32_t)b_[2] << 16) | ((uint32_t)b_[3] << 24); }
    bool operator==(const IPAddress &o) const { return memcmp(b_, o.b_, 4) == 0; }
    bool operator!=(const IPAddress &o) const { return !(*this == o); }
    uint8_t operator[](int i) const { return b_[i & 3]; }
    uint8_t &operator[](int i) { return b_[i & 3]; }
    String toString() const
    {
        char buf[16];
        snprintf(buf, sizeof buf, "%u.%u.%u.%u", b_[0], b_[1], b_[2], b_[3]);
        return String(buf);
    }
    size_t printTo(Print &p) const override { return p.print(toString()); }
private:
    uint8_t b_[4];
};

extern const IPAddress INADDR_NONE;
