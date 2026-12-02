/* hardware/vreg.h — shim Pico SDK (VHAL Studio M4): mọi API khai báo trong rp2_sdk.h */
#ifndef VHAL_RP2_HARDWARE_VREG_H
#define VHAL_RP2_HARDWARE_VREG_H
#include "rp2_sdk.h"
#endif
#ifndef VHAL_RP2_VREG_X
#define VHAL_RP2_VREG_X
enum vreg_voltage { VREG_VOLTAGE_1_10 = 11, VREG_VOLTAGE_1_15 = 12, VREG_VOLTAGE_1_20 = 13, VREG_VOLTAGE_1_30 = 15, VREG_VOLTAGE_DEFAULT = 11 };
static inline void vreg_set_voltage(enum vreg_voltage v) { (void)v; }
#endif
