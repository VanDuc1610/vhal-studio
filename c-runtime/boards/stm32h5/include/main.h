/*
 * main.h — Tương đương main.h mà STM32CubeMX sinh cho NUCLEO-H563ZI (cấu hình mặc định của board),
 * để main.c một file dán vào chạy ngay. Dự án CubeMX có Core/Inc/main.h riêng thì dùng file của dự án.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32h5xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);

/* Nhãn chân mặc định của NUCLEO-H563ZI (MB1404, UM3115) trong CubeMX */
#define B1_Pin             GPIO_PIN_13
#define B1_GPIO_Port       GPIOC
#define B1_EXTI_IRQn       EXTI13_IRQn
#define LD1_Pin            GPIO_PIN_0
#define LD1_GPIO_Port      GPIOB
#define LD2_Pin            GPIO_PIN_4
#define LD2_GPIO_Port      GPIOF
#define LD3_Pin            GPIO_PIN_4
#define LD3_GPIO_Port      GPIOG
#define STLINK_TX_Pin      GPIO_PIN_8
#define STLINK_TX_GPIO_Port GPIOD
#define STLINK_RX_Pin      GPIO_PIN_9
#define STLINK_RX_GPIO_Port GPIOD
/* Tên khác mà CubeMX dùng cho Nucleo-H5 */
#define LED_GREEN_Pin      LD1_Pin
#define LED_GREEN_GPIO_Port LD1_GPIO_Port
#define LED_YELLOW_Pin     LD2_Pin
#define LED_YELLOW_GPIO_Port LD2_GPIO_Port
#define LED_RED_Pin        LD3_Pin
#define LED_RED_GPIO_Port  LD3_GPIO_Port
#define USER_BUTTON_Pin    B1_Pin
#define USER_BUTTON_GPIO_Port B1_GPIO_Port
#define TMS_Pin            GPIO_PIN_13
#define TMS_GPIO_Port      GPIOA
#define TCK_Pin            GPIO_PIN_14
#define TCK_GPIO_Port      GPIOA

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
