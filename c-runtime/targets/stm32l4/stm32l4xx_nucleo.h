/*
 * stm32l4xx_nucleo.h — BSP tối thiểu của NUCLEO-L476RG (LED2 = PA5, nút USER = PC13 kích mức thấp).
 * (Bản firmware thật: chép từ boards/stm32l4/include, chỉ dùng HAL nên chạy được với HAL của ST.)
 * CubeIDE thêm #include file này vào main.h khi bật "BSP"; các hàm dưới đây chỉ là HAL GPIO.
 */
#ifndef STM32L4XX_NUCLEO_H
#define STM32L4XX_NUCLEO_H

#include "stm32l4xx_hal.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef enum { LED2 = 0, LED_GREEN = LED2 } Led_TypeDef;
typedef enum { BUTTON_USER = 0, BUTTON_KEY = BUTTON_USER } Button_TypeDef;
typedef enum { BUTTON_MODE_GPIO = 0, BUTTON_MODE_EXTI = 1 } ButtonMode_TypeDef;

#define LED2_PIN               GPIO_PIN_5
#define LED2_GPIO_PORT         GPIOA
#define USER_BUTTON_PIN        GPIO_PIN_13
#define USER_BUTTON_GPIO_PORT  GPIOC
#define USER_BUTTON_EXTI_IRQn  EXTI15_10_IRQn

static inline void BSP_LED_Init(Led_TypeDef led)
{
    GPIO_InitTypeDef g = { LED2_PIN, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL, GPIO_SPEED_FREQ_LOW, 0 };
    (void)led;
    __HAL_RCC_GPIOA_CLK_ENABLE();
    HAL_GPIO_Init(LED2_GPIO_PORT, &g);
    HAL_GPIO_WritePin(LED2_GPIO_PORT, LED2_PIN, GPIO_PIN_RESET);
}
static inline void BSP_LED_DeInit(Led_TypeDef led) { (void)led; HAL_GPIO_DeInit(LED2_GPIO_PORT, LED2_PIN); }
static inline void BSP_LED_On(Led_TypeDef led)     { (void)led; HAL_GPIO_WritePin(LED2_GPIO_PORT, LED2_PIN, GPIO_PIN_SET); }
static inline void BSP_LED_Off(Led_TypeDef led)    { (void)led; HAL_GPIO_WritePin(LED2_GPIO_PORT, LED2_PIN, GPIO_PIN_RESET); }
static inline void BSP_LED_Toggle(Led_TypeDef led) { (void)led; HAL_GPIO_TogglePin(LED2_GPIO_PORT, LED2_PIN); }

static inline void BSP_PB_Init(Button_TypeDef b, ButtonMode_TypeDef mode)
{
    GPIO_InitTypeDef g = { USER_BUTTON_PIN, mode == BUTTON_MODE_EXTI ? GPIO_MODE_IT_FALLING : GPIO_MODE_INPUT,
                           GPIO_PULLUP, GPIO_SPEED_FREQ_LOW, 0 };
    (void)b;
    __HAL_RCC_GPIOC_CLK_ENABLE();
    HAL_GPIO_Init(USER_BUTTON_GPIO_PORT, &g);
    if (mode == BUTTON_MODE_EXTI) {
        HAL_NVIC_SetPriority(USER_BUTTON_EXTI_IRQn, 0x0F, 0);
        HAL_NVIC_EnableIRQ(USER_BUTTON_EXTI_IRQn);
    }
}
static inline uint32_t BSP_PB_GetState(Button_TypeDef b)
{
    (void)b;
    return (uint32_t)HAL_GPIO_ReadPin(USER_BUTTON_GPIO_PORT, USER_BUTTON_PIN);
}

#ifdef __cplusplus
}
#endif

#endif /* STM32L4XX_NUCLEO_H */
