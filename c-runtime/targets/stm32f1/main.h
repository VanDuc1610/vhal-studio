/*
 * main.h — bản cho FIRMWARE THẬT của Blue Pill (F5: arm-none-eabi-gcc + HAL chính hãng của ST).
 * Cùng nhãn chân với main.h của shim (boards/stm32f1/include/main.h), nên một main.c CubeMX build được cả
 * hai đường: native (shim) và ELF chạy trên Renode.
 */
#ifndef __MAIN_H
#define __MAIN_H

#include "stm32f1xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

void Error_Handler(void);
void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);   /* CubeMX: định nghĩa trong *_hal_msp.c */

/* LED trên board ở PC13, kích mức THẤP */
#define LED_Pin        GPIO_PIN_13
#define LED_GPIO_Port  GPIOC

/* P3 (35.4): dải WS2812 qua API VHAL. Renode chưa mô phỏng WS2812: hàm rỗng (UI làm mờ dải). */
void vhal_ws2812_show(const uint8_t *grb, int n);

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
