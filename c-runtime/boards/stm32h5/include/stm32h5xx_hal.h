/*
 * stm32h5xx_hal.h — Shim HAL STM32H5 (NUCLEO-H563ZI) chạy trên VHAL (PROJECT_SPEC 41.4, 41.10).
 *
 * Dùng chung shim STM32 (boards/stm32f4): H5 đi nhánh L4 cộng phần riêng sau VHAL_STM32H5 (RCC HSI/HSIDIV, PLL1,
 * HPRE/PPRE1/2/3, PWR VOS0..3, EXTI tách cạnh lên/xuống, ADC 12 bit, ICACHE chỉ API, FDCAN1/2 khung classic).
 */
#ifndef STM32H5XX_HAL_H
#define STM32H5XX_HAL_H

#if !defined(STM32H563xx)
#define STM32H563xx
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32H5XX_HAL_H */
