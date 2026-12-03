/* stm32h5xx.h — CMSIS tối thiểu cho code kiểu thanh ghi trên STM32H563 + shim HAL.
 * Bố cục GPIO giống F4 (MODER/OTYPER/.../AFR); RCC bật clock GPIO nằm ở AHB2ENR. Shim có cổng A..H. */
#ifndef STM32H5XX_H
#define STM32H5XX_H
#include "stm32h5xx_hal.h"
#include "stm32f4xx.h"            /* tên bit GPIO/SysTick dùng chung */

#define RCC_AHB2ENR_GPIOAEN (1UL << 0)
#define RCC_AHB2ENR_GPIOBEN (1UL << 1)
#define RCC_AHB2ENR_GPIOCEN (1UL << 2)
#define RCC_AHB2ENR_GPIODEN (1UL << 3)
#define RCC_AHB2ENR_GPIOEEN (1UL << 4)
#define RCC_AHB2ENR_GPIOFEN (1UL << 5)
#define RCC_AHB2ENR_GPIOGEN (1UL << 6)
#define RCC_AHB2ENR_GPIOHEN (1UL << 7)

#endif /* STM32H5XX_H */
