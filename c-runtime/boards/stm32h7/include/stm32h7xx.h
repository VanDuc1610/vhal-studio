/* stm32h7xx.h — CMSIS tối thiểu cho code kiểu thanh ghi trên STM32H743 + shim HAL.
 * Bố cục GPIO giống F4 (MODER/OTYPER/.../AFR); RCC bật clock GPIO nằm ở AHB4ENR. Shim có cổng A..H. */
#ifndef STM32H7XX_H
#define STM32H7XX_H
#include "stm32h7xx_hal.h"
#include "stm32f4xx.h"            /* tên bit GPIO/SysTick dùng chung */

#define RCC_AHB4ENR_GPIOAEN (1UL << 0)
#define RCC_AHB4ENR_GPIOBEN (1UL << 1)
#define RCC_AHB4ENR_GPIOCEN (1UL << 2)
#define RCC_AHB4ENR_GPIODEN (1UL << 3)
#define RCC_AHB4ENR_GPIOEEN (1UL << 4)
#define RCC_AHB4ENR_GPIOFEN (1UL << 5)
#define RCC_AHB4ENR_GPIOGEN (1UL << 6)
#define RCC_AHB4ENR_GPIOHEN (1UL << 7)

#endif /* STM32H7XX_H */
