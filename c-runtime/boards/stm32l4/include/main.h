/*
 * main.h — Tương đương main.h mà STM32CubeMX sinh cho NUCLEO-L476RG (cấu hình mặc định của board),
 * để main.c một file dán vào chạy ngay. Dự án CubeMX có Core/Inc/main.h riêng thì dùng file của dự án.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32l4xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);

/* Nhãn chân mặc định của Nucleo-64 trong CubeMX */
#define B1_Pin             GPIO_PIN_13
#define B1_GPIO_Port       GPIOC
#define B1_EXTI_IRQn       EXTI15_10_IRQn
#define USART_TX_Pin       GPIO_PIN_2
#define USART_TX_GPIO_Port GPIOA
#define USART_RX_Pin       GPIO_PIN_3
#define USART_RX_GPIO_Port GPIOA
#define LD2_Pin            GPIO_PIN_5
#define LD2_GPIO_Port      GPIOA
#define TMS_Pin            GPIO_PIN_13
#define TMS_GPIO_Port      GPIOA
#define TCK_Pin            GPIO_PIN_14
#define TCK_GPIO_Port      GPIOA
#define SWO_Pin            GPIO_PIN_3
#define SWO_GPIO_Port      GPIOB

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
