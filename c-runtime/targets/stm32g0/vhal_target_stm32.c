/*
 * vhal_target_stm32.c — phần "board" cho firmware THẬT của NUCLEO-G071RB (M5, PROJECT_SPEC 40.4), thay cho
 * các file CubeMX sinh ra mà sinh viên thường không nộp: stm32g0xx_it.c, stm32g0xx_hal_msp.c, syscalls.c.
 * G0: Cortex-M0+, USART kiểu mới có FIFO (ISR TXE_TXFNF/RXNE_RXFNE), EXTI tách cờ cạnh lên/xuống
 * (RPR1/FPR1), IRQ gộp EXTI0_1 / EXTI2_3 / EXTI4_15. Console = USART2 PA2/PA3 (ST-LINK VCP).
 *
 * Mọi định nghĩa ở đây đều __weak: main.c của sinh viên tự viết thì bản của sinh viên thắng.
 */
#include "main.h"
#include <errno.h>
#include <sys/stat.h>

#define WEAK __attribute__((weak))

WEAK void vhal_ws2812_show(const uint8_t *grb, int n) { (void)grb; (void)n; }

extern UART_HandleTypeDef huart1 WEAK, huart2 WEAK;
extern TIM_HandleTypeDef  htim1 WEAK, htim2 WEAK, htim3 WEAK;
extern ADC_HandleTypeDef  hadc1 WEAK;
extern I2C_HandleTypeDef  hi2c1 WEAK;

/* ---------------- printf -> USART2 (ST-LINK VCP) ---------------- */
extern int __io_putchar(int ch) WEAK;

static int usart2_ready(void)
{
  return (RCC->APBENR1 & RCC_APBENR1_USART2EN) && (USART2->CR1 & USART_CR1_UE) && (USART2->CR1 & USART_CR1_TE);
}

WEAK int _write(int fd, char *p, int len)
{
  (void)fd;
  if (__io_putchar) {
    for (int i = 0; i < len; i++) __io_putchar(p[i]);
    return len;
  }
  if (!usart2_ready()) return len;
  for (int i = 0; i < len; i++) {
    while (!(USART2->ISR & USART_ISR_TXE_TXFNF)) { }
    USART2->TDR = (uint8_t)p[i];
  }
  while (!(USART2->ISR & USART_ISR_TC)) { }
  return len;
}

WEAK int _read(int fd, char *p, int len)
{
  (void)fd;
  if (len <= 0 || !usart2_ready()) return 0;
  while (!(USART2->ISR & USART_ISR_RXNE_RXFNE)) { }
  p[0] = (char)USART2->RDR;
  return 1;
}

WEAK int _close(int fd) { (void)fd; return -1; }
WEAK int _fstat(int fd, struct stat *st) { (void)fd; st->st_mode = S_IFCHR; return 0; }
WEAK int _isatty(int fd) { (void)fd; return 1; }
WEAK int _lseek(int fd, int off, int dir) { (void)fd; (void)off; (void)dir; return 0; }
WEAK int _getpid(void) { return 1; }
WEAK int _kill(int pid, int sig) { (void)pid; (void)sig; errno = EINVAL; return -1; }
WEAK void _exit(int status) { (void)status; for (;;) { } }

WEAK void *_sbrk(ptrdiff_t incr)
{
  extern uint8_t _end, _estack;
  extern uint32_t _Min_Stack_Size;
  static uint8_t *heap_end;
  const uint8_t *limit = &_estack - (uint32_t)&_Min_Stack_Size;
  if (!heap_end) heap_end = &_end;
  if (heap_end + incr > limit) { errno = ENOMEM; return (void *)-1; }
  uint8_t *prev = heap_end;
  heap_end += incr;
  return prev;
}

/* ---------------- Ngắt (thay stm32g0xx_it.c) ---------------- */
WEAK void NMI_Handler(void) { for (;;) { } }
WEAK void HardFault_Handler(void) { for (;;) { } }
WEAK void SVC_Handler(void) { }
WEAK void PendSV_Handler(void) { }
WEAK void SysTick_Handler(void) { HAL_IncTick(); }

static void exti_range(uint32_t first, uint32_t last)
{
  for (uint32_t i = first; i <= last; i++)
    if ((EXTI->RPR1 | EXTI->FPR1) & (1UL << i)) HAL_GPIO_EXTI_IRQHandler((uint16_t)(1UL << i));
}
WEAK void EXTI0_1_IRQHandler(void) { exti_range(0, 1); }
WEAK void EXTI2_3_IRQHandler(void) { exti_range(2, 3); }
WEAK void EXTI4_15_IRQHandler(void) { exti_range(4, 15); }

WEAK void TIM1_BRK_UP_TRG_COM_IRQHandler(void) { if (&htim1) HAL_TIM_IRQHandler(&htim1); }
WEAK void TIM2_IRQHandler(void) { if (&htim2) HAL_TIM_IRQHandler(&htim2); }
WEAK void TIM3_IRQHandler(void) { if (&htim3) HAL_TIM_IRQHandler(&htim3); }
WEAK void USART1_IRQHandler(void) { if (&huart1) HAL_UART_IRQHandler(&huart1); }
WEAK void USART2_IRQHandler(void) { if (&huart2) HAL_UART_IRQHandler(&huart2); }
WEAK void ADC1_COMP_IRQHandler(void) { if (&hadc1) HAL_ADC_IRQHandler(&hadc1); }
WEAK void I2C1_IRQHandler(void)
{
  if (!&hi2c1) return;
  if (hi2c1.Instance->ISR & (I2C_FLAG_BERR | I2C_FLAG_ARLO | I2C_FLAG_OVR)) HAL_I2C_ER_IRQHandler(&hi2c1);
  else HAL_I2C_EV_IRQHandler(&hi2c1);
}

/* ---------------- MSP mặc định (thay stm32g0xx_hal_msp.c) — chân theo NUCLEO-G071RB ---------------- */
static void af_pin(GPIO_TypeDef *port, uint32_t pins, uint32_t mode, uint32_t pull, uint32_t af)
{
  GPIO_InitTypeDef g = {0};
  g.Pin = pins;
  g.Mode = mode;
  g.Pull = pull;
  g.Speed = GPIO_SPEED_FREQ_VERY_HIGH;
  g.Alternate = af;
  HAL_GPIO_Init(port, &g);
}

WEAK void HAL_MspInit(void)
{
  __HAL_RCC_SYSCFG_CLK_ENABLE();
  __HAL_RCC_PWR_CLK_ENABLE();
}

WEAK void HAL_UART_MspInit(UART_HandleTypeDef *h)
{
  if (h->Instance == USART2) {
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    af_pin(GPIOA, GPIO_PIN_2 | GPIO_PIN_3, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF1_USART2);
    HAL_NVIC_SetPriority(USART2_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
  } else if (h->Instance == USART1) {          /* D1/D0 của header Arduino: PC4/PC5 */
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    af_pin(GPIOC, GPIO_PIN_4 | GPIO_PIN_5, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF1_USART1);
    HAL_NVIC_SetPriority(USART1_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
  }
}

static void tim_clock(TIM_TypeDef *t)
{
  if (t == TIM1) __HAL_RCC_TIM1_CLK_ENABLE();
  else if (t == TIM2) __HAL_RCC_TIM2_CLK_ENABLE();
  else if (t == TIM3) __HAL_RCC_TIM3_CLK_ENABLE();
}

static void tim_nvic(TIM_TypeDef *t)
{
  IRQn_Type irq = t == TIM1 ? TIM1_BRK_UP_TRG_COM_IRQn : t == TIM2 ? TIM2_IRQn : t == TIM3 ? TIM3_IRQn
                : (IRQn_Type)-100;
  if ((int)irq >= 0) {
    HAL_NVIC_SetPriority(irq, 0, 0);
    HAL_NVIC_EnableIRQ(irq);
  }
}

WEAK void HAL_TIM_Base_MspInit(TIM_HandleTypeDef *h) { tim_clock(h->Instance); tim_nvic(h->Instance); }
WEAK void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *h) { tim_clock(h->Instance); }

/* Chân PWM mặc định: TIM2_CH1 -> PA5 (LD4), TIM3_CH1 -> PB4 (D5). Chỉ khi kênh 1 đang ở chế độ PWM. */
WEAK void HAL_TIM_MspPostInit(TIM_HandleTypeDef *h)
{
  uint32_t oc1m = (h->Instance->CCMR1 & TIM_CCMR1_OC1M) >> TIM_CCMR1_OC1M_Pos;
  if (oc1m != 6U && oc1m != 7U) return;
  if (h->Instance == TIM2) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    af_pin(GPIOA, GPIO_PIN_5, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF2_TIM2);
  } else if (h->Instance == TIM3) {
    __HAL_RCC_GPIOB_CLK_ENABLE();
    af_pin(GPIOB, GPIO_PIN_4, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF1_TIM3);
  }
}

WEAK void HAL_ADC_MspInit(ADC_HandleTypeDef *h)
{
  if (h->Instance == ADC1) {
    __HAL_RCC_ADC_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0 | GPIO_PIN_1;
    g.Mode = GPIO_MODE_ANALOG;
    HAL_GPIO_Init(GPIOA, &g);
  }
}

WEAK void HAL_I2C_MspInit(I2C_HandleTypeDef *h)
{
  if (h->Instance == I2C1) {
    __HAL_RCC_GPIOB_CLK_ENABLE();
    af_pin(GPIOB, GPIO_PIN_8 | GPIO_PIN_9, GPIO_MODE_AF_OD, GPIO_PULLUP, GPIO_AF6_I2C1);
    __HAL_RCC_I2C1_CLK_ENABLE();
  }
}
