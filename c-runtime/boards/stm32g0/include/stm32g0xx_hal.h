/*
 * stm32g0xx_hal.h — Shim HAL STM32G0 (NUCLEO-G071RB) chạy trên VHAL (PROJECT_SPEC 40.3).
 *
 * Dùng chung shim STM32 (boards/stm32f4): G0 đi nhánh L4 (USART/I2C kiểu mới, LPUART1, ADC) cộng phần riêng sau
 * VHAL_STM32G0 trong stm32f4xx_hal.h (RCC HSIDIV, EXTI callback cạnh lên/xuống, ADC lấy mẫu chung, AF G0).
 */
#ifndef STM32G0XX_HAL_H
#define STM32G0XX_HAL_H

#ifndef STM32G071xx
#define STM32G071xx
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32G0XX_HAL_H */
