/*
 * main.h — bản cho FIRMWARE THẬT (arm-none-eabi-gcc + HAL chính hãng của ST), M6 (PROJECT_SPEC 41).
 * Cùng nhãn chân với main.h của shim (boards/stm32h7/include/main.h), nên một main.c
 * CubeMX build được cả hai đường: native (shim) và ELF chạy trên Renode.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32h7xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);
void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);   /* CubeMX: định nghĩa trong *_hal_msp.c */

/* Nhãn chân mặc định của Nucleo-144 (MB1364) trong CubeMX */
#define B1_Pin             GPIO_PIN_13
#define B1_GPIO_Port       GPIOC
#define B1_EXTI_IRQn       EXTI15_10_IRQn
#define LD1_Pin            GPIO_PIN_0
#define LD1_GPIO_Port      GPIOB
#define LD2_Pin            GPIO_PIN_1
#define LD2_GPIO_Port      GPIOE
#define LD3_Pin            GPIO_PIN_14
#define LD3_GPIO_Port      GPIOB
#define STLINK_TX_Pin      GPIO_PIN_8
#define STLINK_TX_GPIO_Port GPIOD
#define STLINK_RX_Pin      GPIO_PIN_9
#define STLINK_RX_GPIO_Port GPIOD
/* Tên khác mà CubeMX dùng cho Nucleo-H7 */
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

/* P3 (35.4): dải WS2812 qua API VHAL. Renode chưa mô phỏng WS2812: hàm rỗng (UI làm mờ dải). */
void vhal_ws2812_show(const uint8_t *grb, int n);

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
