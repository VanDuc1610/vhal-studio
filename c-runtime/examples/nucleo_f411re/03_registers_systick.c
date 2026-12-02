/*
 * 03_registers_systick.c — NUCLEO-F411RE: lập trình THANH GHI, không dùng HAL
 *
 *  - RCC->AHB1ENR bật clock GPIOA, GPIOC (thử xóa dòng này: LED sẽ không sáng!)
 *  - PA5 (LD2) output qua MODER; nháy bằng ngắt SysTick 1 ms tự đếm
 *  - PC13 (B1) đọc trực tiếp IDR (active-low): mỗi lần nhấn đảo PA6 bằng BSRR
 *  - delay_ms() kiểu bare-metal: chờ biến đếm do ISR tăng
 */
#include "stm32f4xx.h"

static volatile uint32_t ms_ticks;

void SysTick_Handler(void)
{
    ms_ticks++;
}

static void delay_ms(uint32_t ms)
{
    uint32_t start = ms_ticks;
    while (ms_ticks - start < ms) {
    }
}

int main(void)
{
    uint32_t last_blink = 0, pressed = 0;

    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOCEN;

    /* PA5, PA6: output push-pull (MODER = 01) */
    GPIOA->MODER = (GPIOA->MODER & ~(GPIO_MODER_MODER5 | GPIO_MODER_MODER6))
                 | GPIO_MODER_MODER5_0 | GPIO_MODER_MODER6_0;
    GPIOA->OTYPER &= ~(GPIO_OTYPER_OT_5 | GPIO_OTYPER_OT_6);
    /* PC13: input (MODER = 00), không pull (board có điện trở kéo lên sẵn) */
    GPIOC->MODER &= ~GPIO_MODER_MODER13;
    GPIOC->PUPDR &= ~GPIO_PUPDR_PUPDR13;

    SysTick_Config(SystemCoreClock / 1000U);      /* ngắt mỗi 1 ms */

    while (1) {
        uint32_t down = (GPIOC->IDR & GPIO_IDR_IDR_13) == 0;   /* nhấn = mức 0 */
        if (down && !pressed) {
            if (GPIOA->ODR & GPIO_ODR_ODR_6) GPIOA->BSRR = GPIO_BSRR_BR_6;
            else GPIOA->BSRR = GPIO_BSRR_BS_6;
        }
        pressed = down;
        if (ms_ticks - last_blink >= 500U) {
            last_blink += 500U;
            GPIOA->ODR ^= GPIO_ODR_ODR_5;
        }
        delay_ms(10);
    }
}
