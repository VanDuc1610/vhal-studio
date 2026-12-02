/*
 * stm32g4xx_hal.h — Shim HAL STM32G4 (NUCLEO-G431RB / NUCLEO-G474RE) chạy trên VHAL (PROJECT_SPEC 40.3).
 *
 * Dùng chung shim STM32 (boards/stm32f4): G4 đi nhánh L4 cộng phần riêng sau VHAL_STM32G4 (RCC không MSI,
 * PLLM tới 16, boost > 150 MHz, LPUART1 = VCP, FDCAN khung classic). Chip lấy từ define của board
 * (STM32G431xx / STM32G474xx); thiếu define thì coi như G474.
 */
#ifndef STM32G4XX_HAL_H
#define STM32G4XX_HAL_H

#if !defined(STM32G431xx) && !defined(STM32G474xx)
#define STM32G474xx
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32G4XX_HAL_H */
