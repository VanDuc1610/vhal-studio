/*
 * main.h — bản cho FIRMWARE THẬT (giai đoạn D: arm-none-eabi-gcc + HAL chính hãng của ST).
 * Cùng nhãn chân với main.h của shim (boards/stm32g4/include/main.h), nên một main.c
 * CubeMX build được cả hai đường: native (shim) và ELF chạy trên Renode.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32g4xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);
void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);   /* CubeMX: định nghĩa trong *_hal_msp.c */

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
/* Tên khác mà CubeMX dùng cho Nucleo-G0/G4 */
#define LED_GREEN_Pin      LD2_Pin
#define LED_GREEN_GPIO_Port LD2_GPIO_Port
#define USER_BUTTON_Pin    B1_Pin
#define USER_BUTTON_GPIO_Port B1_GPIO_Port
#define LPUART1_TX_Pin    USART_TX_Pin
#define LPUART1_TX_GPIO_Port USART_TX_GPIO_Port
#define LPUART1_RX_Pin    USART_RX_Pin
#define LPUART1_RX_GPIO_Port USART_RX_GPIO_Port
#define TMS_Pin            GPIO_PIN_13
#define TMS_GPIO_Port      GPIOA
#define TCK_Pin            GPIO_PIN_14
#define TCK_GPIO_Port      GPIOA
#define SWO_Pin            GPIO_PIN_3
#define SWO_GPIO_Port      GPIOB

/* P3 (35.4): dải WS2812 qua API VHAL. Renode chưa mô phỏng WS2812: hàm rỗng (UI làm mờ dải). */
void vhal_ws2812_show(const uint8_t *grb, int n);

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
