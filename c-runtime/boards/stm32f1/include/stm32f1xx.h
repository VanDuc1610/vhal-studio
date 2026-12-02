/* stm32f1xx.h — CMSIS tối thiểu cho STM32F103 + shim HAL. GPIOx->ODR / IDR / BSRR dùng được;
 * cấu hình chân bằng CRL/CRH chưa mô phỏng (dùng HAL_GPIO_Init). */
#ifndef STM32F1XX_H
#define STM32F1XX_H
#include "stm32f1xx_hal.h"
#include "stm32f4xx.h"            /* tên bit GPIO/SysTick dùng chung */

#define RCC_APB2ENR_AFIOEN   (1UL << 0)
#define RCC_APB2ENR_IOPAEN   (1UL << 2)
#define RCC_APB2ENR_IOPBEN   (1UL << 3)
#define RCC_APB2ENR_IOPCEN   (1UL << 4)
#define RCC_APB2ENR_IOPDEN   (1UL << 5)
#define RCC_APB2ENR_ADC1EN   (1UL << 9)
#define RCC_APB2ENR_TIM1EN   (1UL << 11)
#define RCC_APB2ENR_USART1EN_F1 (1UL << 14)

#endif /* STM32F1XX_H */
