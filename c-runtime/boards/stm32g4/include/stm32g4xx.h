/* stm32g4xx.h — CMSIS tối thiểu cho code kiểu thanh ghi trên STM32G431/G474 + shim HAL.
 * Bố cục GPIO giống F4 (MODER/OTYPER/.../AFR); RCC bật clock GPIO nằm ở AHB2ENR. Chưa có GPIOx->BRR. */
#ifndef STM32G4XX_H
#define STM32G4XX_H
#include "stm32g4xx_hal.h"
#include "stm32f4xx.h"            /* tên bit GPIO/SysTick dùng chung */

#define RCC_AHB2ENR_GPIOAEN (1UL << 0)
#define RCC_AHB2ENR_GPIOBEN (1UL << 1)
#define RCC_AHB2ENR_GPIOCEN (1UL << 2)
#define RCC_AHB2ENR_GPIODEN (1UL << 3)
#define RCC_AHB2ENR_GPIOEEN (1UL << 4)
#define RCC_AHB2ENR_GPIOFEN (1UL << 5)
#define RCC_AHB2ENR_GPIOGEN (1UL << 6)
#define RCC_AHB2ENR_GPIOHEN (1UL << 7)
#define RCC_APB1ENR1_TIM2EN   (1UL << 0)
#define RCC_APB1ENR1_TIM3EN   (1UL << 1)
#define RCC_APB1ENR1_USART2EN (1UL << 17)
#define RCC_APB1ENR1_I2C1EN   (1UL << 21)
#define RCC_APB2ENR_USART1EN_L4 (1UL << 14)

#endif /* STM32G4XX_H */
