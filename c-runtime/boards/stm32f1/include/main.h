/*
 * main.h — Tương đương main.h mà STM32CubeMX sinh cho Blue Pill (STM32F103C8T6), để main.c một file dán vào
 * chạy ngay. Dự án CubeMX có Core/Inc/main.h riêng thì dùng file của dự án.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32f1xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);

/* Nhãn chân hay đặt trong CubeMX cho Blue Pill: LED trên board ở PC13, kích mức THẤP */
#define LED_Pin        GPIO_PIN_13
#define LED_GPIO_Port  GPIOC

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
