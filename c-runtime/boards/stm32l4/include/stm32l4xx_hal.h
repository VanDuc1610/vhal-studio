/*
 * stm32l4xx_hal.h — Shim HAL STM32L4 (NUCLEO-L476RG) chạy trên VHAL (PROJECT_SPEC 15.2).
 *
 * Dùng chung shim STM32 với dòng F4 (boards/stm32f4): phần API HAL khác nhau giữa hai dòng (RCC/PWR với MSI,
 * I2C khởi tạo bằng Init.Timing, ADC, DMA theo kênh, UART AdvancedInit...) nằm sau VHAL_STM32L4 trong
 * stm32f4xx_hal.h. Code sinh từ STM32CubeMX/CubeIDE cho L476 biên dịch và chạy được, không cần sửa.
 */
#ifndef STM32L4XX_HAL_H
#define STM32L4XX_HAL_H

#ifndef STM32L476xx
#define STM32L476xx
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32L4XX_HAL_H */
