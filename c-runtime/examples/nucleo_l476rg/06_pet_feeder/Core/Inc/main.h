/* main.h — dự án mẫu 06_pet_feeder (NUCLEO-L476RG, STM32CubeIDE). */
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32l4xx_hal.h"

void Error_Handler(void);

#define B1_Pin        GPIO_PIN_13
#define B1_GPIO_Port  GPIOC
#define PUMP_Pin      GPIO_PIN_1
#define PUMP_GPIO_Port GPIOA

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
