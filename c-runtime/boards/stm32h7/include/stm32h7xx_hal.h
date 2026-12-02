/*
 * stm32h7xx_hal.h — Shim HAL STM32H7 (NUCLEO-H743ZI2) chạy trên VHAL (PROJECT_SPEC 41.4).
 *
 * Dùng chung shim STM32 (boards/stm32f4): H7 đi nhánh L4 cộng phần riêng sau VHAL_STM32H7 (RCC PLL1/D1CPRE/
 * HPRE/DxPPRE, PWR LDO + VOS0..3, ADC 16 bit, cache/MPU chỉ API, FDCAN1/2 khung classic).
 */
#ifndef STM32H7XX_HAL_H
#define STM32H7XX_HAL_H

#if !defined(STM32H743xx)
#define STM32H743xx
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32H7XX_HAL_H */
