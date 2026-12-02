/*
 * stm32f1xx_hal.h — Shim HAL STM32F1 (Blue Pill STM32F103C8T6) chạy trên VHAL (PROJECT_SPEC 20.4).
 *
 * Dùng chung shim STM32 với dòng F4/L4 (boards/stm32f4): phần API HAL khác của F1 (RCC PLLMUL/HSEPredivValue,
 * ADC không có Resolution, GPIO không có Alternate mà dùng AFIO remap, IRQn) nằm sau VHAL_STM32F1 trong
 * stm32f4xx_hal.h. Code sinh từ STM32CubeMX/CubeIDE cho F103 biên dịch và chạy được, không cần sửa.
 * Chưa có: ghi thanh ghi GPIO kiểu F1 (CRL/CRH) — dùng HAL_GPIO_Init.
 */
#ifndef STM32F1XX_HAL_H
#define STM32F1XX_HAL_H

#ifndef STM32F103xB
#define STM32F103xB
#endif
#include "stm32f4xx_hal.h"

#endif /* STM32F1XX_HAL_H */
