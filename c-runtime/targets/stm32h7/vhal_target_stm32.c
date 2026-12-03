/*
 * vhal_target_stm32.c — phần "board" cho firmware THẬT, thay cho các file CubeMX sinh ra mà sinh viên
 * thường không nộp: stm32h7xx_it.c, stm32h7xx_hal_msp.c, syscalls.c.
 * Bản STM32H7 (M6, PROJECT_SPEC 41): NUCLEO-H743ZI2. Console = USART3 PD8/PD9 (ST-LINK VCP).
 *
 * Mọi định nghĩa ở đây đều __weak: nếu main.c của sinh viên tự viết (VD SysTick_Handler,
 * HAL_UART_MspInit, _write) thì bản của sinh viên thắng. File này được link TRƯỚC startup,
 * nên bản weak ở đây thắng alias weak Default_Handler của startup.
 */
#include "main.h"
#include <errno.h>
#include <sys/stat.h>

#define WEAK __attribute__((weak))

/* P3 (35.4): Renode chưa có WS2812 - bỏ khung (features không có "ws2812"). */
WEAK void vhal_ws2812_show(const uint8_t *grb, int n) { (void)grb; (void)n; }

/* ---------------- Handle do main.c định nghĩa (tham chiếu weak) ---------------- */
extern UART_HandleTypeDef huart1 WEAK, huart2 WEAK, huart3 WEAK;
extern FDCAN_HandleTypeDef hfdcan1 WEAK, hfdcan2 WEAK;
extern TIM_HandleTypeDef  htim1 WEAK, htim2 WEAK, htim3 WEAK, htim4 WEAK, htim5 WEAK;
extern ADC_HandleTypeDef  hadc1 WEAK;
extern I2C_HandleTypeDef  hi2c1 WEAK;

/* ---------------- printf -> USART3 (ST-LINK VCP) ---------------- */
extern int __io_putchar(int ch) WEAK;

static int console_ready(void)
{
  return (RCC->APB1LENR & RCC_APB1LENR_USART3EN) && (USART3->CR1 & USART_CR1_UE) && (USART3->CR1 & USART_CR1_TE);
}

WEAK int _write(int fd, char *p, int len)
{
  (void)fd;
  if (__io_putchar) {
    for (int i = 0; i < len; i++) __io_putchar(p[i]);
    return len;
  }
  if (!console_ready()) return len;          /* chưa init UART: bỏ, giống board thật */
  for (int i = 0; i < len; i++) {
    while (!(USART3->ISR & USART_ISR_TXE_TXFNF)) { }
    USART3->TDR = (uint8_t)p[i];
  }
  while (!(USART3->ISR & USART_ISR_TC)) { }
  return len;
}

WEAK int _read(int fd, char *p, int len)
{
  (void)fd;
  if (len <= 0 || !console_ready()) return 0;
  while (!(USART3->ISR & USART_ISR_RXNE_RXFNE)) { }
  p[0] = (char)USART3->RDR;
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

/* ---------------- Ngắt (thay stm32h7xx_it.c) ---------------- */
WEAK void NMI_Handler(void) { for (;;) { } }
WEAK void HardFault_Handler(void) { for (;;) { } }
WEAK void MemManage_Handler(void) { for (;;) { } }
WEAK void BusFault_Handler(void) { for (;;) { } }
WEAK void UsageFault_Handler(void) { for (;;) { } }
WEAK void SVC_Handler(void) { }
WEAK void DebugMon_Handler(void) { }
WEAK void PendSV_Handler(void) { }
WEAK void SysTick_Handler(void) { HAL_IncTick(); }

WEAK void EXTI0_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_0); }
WEAK void EXTI1_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_1); }
WEAK void EXTI2_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_2); }
WEAK void EXTI3_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_3); }
WEAK void EXTI4_IRQHandler(void) { HAL_GPIO_EXTI_IRQHandler(GPIO_PIN_4); }

static void exti_range(uint32_t first, uint32_t last)
{
  for (uint32_t i = first; i <= last; i++)
    if (__HAL_GPIO_EXTI_GET_IT(1UL << i)) HAL_GPIO_EXTI_IRQHandler((uint16_t)(1UL << i));
}
WEAK void EXTI9_5_IRQHandler(void) { exti_range(5, 9); }
WEAK void EXTI15_10_IRQHandler(void) { exti_range(10, 15); }

WEAK void TIM1_UP_IRQHandler(void) { if (&htim1) HAL_TIM_IRQHandler(&htim1); }
WEAK void TIM2_IRQHandler(void) { if (&htim2) HAL_TIM_IRQHandler(&htim2); }
WEAK void TIM3_IRQHandler(void) { if (&htim3) HAL_TIM_IRQHandler(&htim3); }
WEAK void TIM4_IRQHandler(void) { if (&htim4) HAL_TIM_IRQHandler(&htim4); }
WEAK void TIM5_IRQHandler(void) { if (&htim5) HAL_TIM_IRQHandler(&htim5); }
WEAK void USART1_IRQHandler(void) { if (&huart1) HAL_UART_IRQHandler(&huart1); }
WEAK void USART2_IRQHandler(void) { if (&huart2) HAL_UART_IRQHandler(&huart2); }
WEAK void USART3_IRQHandler(void) { if (&huart3) HAL_UART_IRQHandler(&huart3); }
WEAK void FDCAN1_IT0_IRQHandler(void) { if (&hfdcan1) HAL_FDCAN_IRQHandler(&hfdcan1); }
WEAK void FDCAN1_IT1_IRQHandler(void) { if (&hfdcan1) HAL_FDCAN_IRQHandler(&hfdcan1); }
WEAK void FDCAN2_IT0_IRQHandler(void) { if (&hfdcan2) HAL_FDCAN_IRQHandler(&hfdcan2); }
WEAK void FDCAN2_IT1_IRQHandler(void) { if (&hfdcan2) HAL_FDCAN_IRQHandler(&hfdcan2); }
WEAK void ADC_IRQHandler(void) { if (&hadc1) HAL_ADC_IRQHandler(&hadc1); }
WEAK void I2C1_EV_IRQHandler(void) { if (&hi2c1) HAL_I2C_EV_IRQHandler(&hi2c1); }
WEAK void I2C1_ER_IRQHandler(void) { if (&hi2c1) HAL_I2C_ER_IRQHandler(&hi2c1); }

/* ---------------- MSP mặc định (thay stm32h7xx_hal_msp.c) — chân theo NUCLEO-H743ZI2 ---------------- */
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
}

WEAK void HAL_UART_MspInit(UART_HandleTypeDef *h)
{
  if (h->Instance == USART3) {
    __HAL_RCC_USART3_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    af_pin(GPIOD, GPIO_PIN_8 | GPIO_PIN_9, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF7_USART3);
    HAL_NVIC_SetPriority(USART3_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART3_IRQn);
  } else if (h->Instance == USART2) {
    __HAL_RCC_USART2_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    af_pin(GPIOD, GPIO_PIN_5 | GPIO_PIN_6, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF7_USART2);
    HAL_NVIC_SetPriority(USART2_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
  } else if (h->Instance == USART1) {
    __HAL_RCC_USART1_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    af_pin(GPIOB, GPIO_PIN_6 | GPIO_PIN_7, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF7_USART1);
    HAL_NVIC_SetPriority(USART1_IRQn, 0, 0);
    HAL_NVIC_EnableIRQ(USART1_IRQn);
  }
}

static void tim_clock(TIM_TypeDef *t)
{
  if (t == TIM1) __HAL_RCC_TIM1_CLK_ENABLE();
  else if (t == TIM2) __HAL_RCC_TIM2_CLK_ENABLE();
  else if (t == TIM3) __HAL_RCC_TIM3_CLK_ENABLE();
  else if (t == TIM4) __HAL_RCC_TIM4_CLK_ENABLE();
  else if (t == TIM5) __HAL_RCC_TIM5_CLK_ENABLE();
}

static void tim_nvic(TIM_TypeDef *t)
{
  IRQn_Type irq = t == TIM1 ? TIM1_UP_IRQn : t == TIM2 ? TIM2_IRQn : t == TIM3 ? TIM3_IRQn
                : t == TIM4 ? TIM4_IRQn : t == TIM5 ? TIM5_IRQn : (IRQn_Type)-100;
  if ((int)irq >= 0) {
    HAL_NVIC_SetPriority(irq, 0, 0);
    HAL_NVIC_EnableIRQ(irq);
  }
}

WEAK void HAL_TIM_Base_MspInit(TIM_HandleTypeDef *h) { tim_clock(h->Instance); tim_nvic(h->Instance); }
WEAK void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *h) { tim_clock(h->Instance); }

/* Chân PWM mặc định: TIM2_CH1 -> PA5 (buzzer D13), TIM3_CH1 -> PA6 (servo D12). Chỉ cấu hình khi
   kênh 1 đang ở chế độ PWM, để không cướp chân mà sinh viên dùng làm GPIO. */
WEAK void HAL_TIM_MspPostInit(TIM_HandleTypeDef *h)
{
  uint32_t oc1m = (h->Instance->CCMR1 & TIM_CCMR1_OC1M) >> TIM_CCMR1_OC1M_Pos;
  if (oc1m != 6U && oc1m != 7U) return;
  if (h->Instance == TIM2) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    af_pin(GPIOA, GPIO_PIN_5, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF1_TIM2);
  } else if (h->Instance == TIM3) {
    __HAL_RCC_GPIOA_CLK_ENABLE();
    af_pin(GPIOA, GPIO_PIN_6, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF2_TIM3);
  }
}

WEAK void HAL_ADC_MspInit(ADC_HandleTypeDef *h)
{
  if (h->Instance == ADC1 || h->Instance == ADC2) {
    __HAL_RCC_ADC_CONFIG(RCC_ADCCLKSOURCE_CLKP);    /* H7: ADC cần chọn nguồn clock (D3CCIPR) */
    __HAL_RCC_ADC12_CLK_ENABLE();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Mode = GPIO_MODE_ANALOG;
    g.Pin = GPIO_PIN_3;
    HAL_GPIO_Init(GPIOA, &g);
    g.Pin = GPIO_PIN_0;
    HAL_GPIO_Init(GPIOC, &g);
  }
}

WEAK void HAL_I2C_MspInit(I2C_HandleTypeDef *h)
{
  if (h->Instance == I2C1) {
    __HAL_RCC_GPIOB_CLK_ENABLE();
    af_pin(GPIOB, GPIO_PIN_8 | GPIO_PIN_9, GPIO_MODE_AF_OD, GPIO_PULLUP, GPIO_AF4_I2C1);
    __HAL_RCC_I2C1_CLK_ENABLE();
  }
}

WEAK void HAL_FDCAN_MspInit(FDCAN_HandleTypeDef *h)
{
  if (h->Instance == FDCAN1 || h->Instance == FDCAN2) {
    __HAL_RCC_FDCAN_CLK_ENABLE();
    if (h->Instance == FDCAN1) {
      __HAL_RCC_GPIOD_CLK_ENABLE();
      af_pin(GPIOD, GPIO_PIN_0 | GPIO_PIN_1, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF9_FDCAN1);
      HAL_NVIC_SetPriority(FDCAN1_IT0_IRQn, 0, 0);
      HAL_NVIC_EnableIRQ(FDCAN1_IT0_IRQn);
    } else {
      __HAL_RCC_GPIOB_CLK_ENABLE();
      af_pin(GPIOB, GPIO_PIN_12 | GPIO_PIN_13, GPIO_MODE_AF_PP, GPIO_NOPULL, GPIO_AF9_FDCAN2);
      HAL_NVIC_SetPriority(FDCAN2_IT0_IRQn, 0, 0);
      HAL_NVIC_EnableIRQ(FDCAN2_IT0_IRQn);
    }
  }
}
