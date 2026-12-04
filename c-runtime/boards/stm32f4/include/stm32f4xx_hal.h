/*
 * stm32f4xx_hal.h — Shim STM32F4 HAL (tập con) chạy trên VHAL.
 *
 * Mục tiêu: code main.c sinh từ STM32CubeMX (HAL) cho NUCLEO-F446RE /
 * NUCLEO-F411RE biên dịch và chạy được trên board ảo, KHÔNG cần sửa.
 *
 * Được mô phỏng: GPIO (+ ngắt EXTI qua HAL_GPIO_EXTI_Callback), RCC (tính
 * tần số clock), USART2 (ST-LINK VCP), ADC1 kênh 0/1, PWM qua TIM, bộ đếm
 * TIM (__HAL_TIM_GET_COUNTER), HAL_Delay/HAL_GetTick.
 * Chưa mô phỏng (giai đoạn C): ngắt timer, I2C/SPI thật, DMA, ghi thanh ghi
 * trực tiếp (GPIOA->ODR ...): các khối "thanh ghi" chỉ là bộ nhớ.
 * Sơ đồ chân: c-runtime/boards/boards.json.
 */
#ifndef STM32F4XX_HAL_H
#define STM32F4XX_HAL_H

/* M1 (36.3): F401 và F411 thiếu TIM6/7/8/12–14, USART3, UART4/5, ADC2/3, CAN: dùng là lỗi biên dịch như HAL thật */
#if defined(STM32F401xE) || defined(STM32F411xE)
#define VHAL_STM32F4_LITE 1
#endif

#include <stdint.h>
#include <stddef.h>
#include "vhal.h"

/* E4 (PROJECT_SPEC 15.2): cùng shim cho STM32L476 (NUCLEO-L476RG). Chỗ API HAL của L4 khác F4 (RCC/PWR,
 * I2C Timing, ADC, DMA kênh, ...) nằm sau VHAL_STM32L4; code F4 dùng trường riêng của L4 vẫn lỗi biên dịch. */
#if defined(STM32L476xx)
#  define VHAL_STM32L4 1
#endif
/* M5 (PROJECT_SPEC 40.3): STM32G0 (G071) và STM32G4 (G431/G474) dùng nhánh L4 (USART/I2C kiểu mới, ADC, LPUART1,
 * TIM15..17) + phần riêng sau VHAL_STM32G0 / VHAL_STM32G4 (RCC HSIDIV/boost, EXTI cạnh lên/xuống, FDCAN, ...). */
#if defined(STM32G071xx)
#  define VHAL_STM32G0 1
#endif
#if defined(STM32G431xx) || defined(STM32G474xx)
#  define VHAL_STM32G4 1
#endif
#if defined(VHAL_STM32G0) || defined(VHAL_STM32G4)
#  define VHAL_STM32G 1
#  define VHAL_STM32L4 1
#endif
/* M6 (PROJECT_SPEC 41.4): STM32H743 dùng nhánh L4 (USART/I2C kiểu mới, LPUART1, TIM15..17) + phần riêng sau
 * VHAL_STM32H7: RCC (PLL1 DIVM/N/P/Q/R, D1CPRE/HPRE/D1PPRE/D2PPRE1/2/D3PPRE), PWR (LDO, VOS0..3), ADC 16 bit,
 * cache/MPU chỉ API, FDCAN1/2. Chưa có: cổng GPIOI..K, DMA stream (H7 dùng DMA stream + DMAMUX). */
#if defined(STM32H743xx)
#  define VHAL_STM32H7 1
#  define VHAL_STM32L4 1
#endif
/* M6 (PROJECT_SPEC 41.4, 41.10): STM32H563 (Cortex-M33, TrustZone tắt) dùng nhánh L4 + phần riêng sau VHAL_STM32H5:
 * RCC (HSI 64 MHz / HSIDIV, reset /2 = 32 MHz; CSI; HSE; PLL1 M/N/P/Q/R; HPRE/PPRE1/2/3), PWR VOS0..3, EXTI tách cạnh
 * lên/xuống (như G0), ADC 12 bit kiểu G4, FDCAN1/2 kiểu G4, ICACHE/DCACHE chỉ API. VHAL_STM32HX = H7 hoặc H5. */
#if defined(STM32H563xx)
#  define VHAL_STM32H5 1
#  define VHAL_STM32L4 1
#endif
#if defined(VHAL_STM32H7) || defined(VHAL_STM32H5)
#  define VHAL_STM32HX 1
#endif
#if defined(VHAL_STM32G4) || defined(VHAL_STM32HX)
#  define VHAL_HAS_FDCAN 1
#endif
#if defined(VHAL_STM32G) || defined(VHAL_STM32HX)
#  define VHAL_STM32_UART_PRESC 1     /* UART có ClockPrescaler + FIFO (G0/G4/H7/H5) */
#endif
#if defined(VHAL_STM32G0) || defined(VHAL_STM32H5)
#  define VHAL_EXTI_EDGE_CB 1         /* EXTI tách cờ cạnh: HAL_GPIO_EXTI_Rising/Falling_Callback */
#endif
/* F5 (PROJECT_SPEC 20.4): cùng shim cho STM32F103 (Blue Pill). API F1 khác (RCC PLLMUL/HSEPredivValue, ADC không có
 * Resolution, GPIO không có Alternate mà dùng AFIO remap) nằm sau VHAL_STM32F1. */
#if defined(STM32F103xB) || defined(STM32F103x6) || defined(STM32F103xE)
#  define VHAL_STM32F1 1
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* ---- Tiện ích chung ---------------------------------------------------- */
#define __IO volatile
#define __I  volatile const
#define __O  volatile
#ifndef UNUSED
#define UNUSED(X) (void)(X)
#endif
#define assert_param(expr) ((void)0U)
#ifndef __weak
#define __weak __attribute__((weak))
#endif
#define __NOP()          ((void)0)
void vhal_stm32_disable_irq(void);
void vhal_stm32_enable_irq(void);
#define __disable_irq()  vhal_stm32_disable_irq()   /* chặn mọi ISR (EXTI, TIM, SysTick) */
#define __enable_irq()   vhal_stm32_enable_irq()
#define __DSB()          ((void)0)
#define __ISB()          ((void)0)
#define __DMB()          ((void)0)
#define __WFI()          vhal_delay_ms(1)

typedef enum { RESET = 0U, SET = !RESET } FlagStatus, ITStatus;
typedef enum { DISABLE = 0U, ENABLE = !DISABLE } FunctionalState;
typedef enum { SUCCESS = 0U, ERROR = !SUCCESS } ErrorStatus;
typedef enum { HAL_OK = 0x00U, HAL_ERROR = 0x01U, HAL_BUSY = 0x02U, HAL_TIMEOUT = 0x03U } HAL_StatusTypeDef;
typedef enum { HAL_UNLOCKED = 0x00U, HAL_LOCKED = 0x01U } HAL_LockTypeDef;
#define HAL_MAX_DELAY 0xFFFFFFFFU

#define SET_BIT(REG, BIT)     ((REG) |= (BIT))
#define CLEAR_BIT(REG, BIT)   ((REG) &= ~(BIT))
#define READ_BIT(REG, BIT)    ((REG) & (BIT))
#define CLEAR_REG(REG)        ((REG) = (0x0))
#define WRITE_REG(REG, VAL)   ((REG) = (VAL))
#define READ_REG(REG)         ((REG))
#define MODIFY_REG(REG, CLEARMASK, SETMASK) WRITE_REG((REG), (((READ_REG(REG)) & (~(CLEARMASK))) | (SETMASK)))

/* ---- Khối "thanh ghi" (chỉ là bộ nhớ, ghi trực tiếp KHÔNG được mô phỏng) */
typedef struct { __IO uint32_t MODER, OTYPER, OSPEEDR, PUPDR, IDR, ODR, BSRR, LCKR, AFR[2]; } GPIO_TypeDef;
typedef struct { __IO uint32_t SR, DR, BRR, CR1, CR2, CR3, GTPR; } USART_TypeDef;
typedef struct { __IO uint32_t SR, CR1, CR2, SMPR1, SMPR2, JOFR1, JOFR2, JOFR3, JOFR4, HTR, LTR,
                 SQR1, SQR2, SQR3, JSQR, JDR1, JDR2, JDR3, JDR4, DR; } ADC_TypeDef;
typedef struct { __IO uint32_t CR1, CR2, SMCR, DIER, SR, EGR, CCMR1, CCMR2, CCER, CNT, PSC, ARR,
                 RCR, CCR1, CCR2, CCR3, CCR4, BDTR, DCR, DMAR, OR; } TIM_TypeDef;
typedef struct { __IO uint32_t CR1, CR2, OAR1, OAR2, DR, SR1, SR2, CCR, TRISE, FLTR; } I2C_TypeDef;

/* GPIO + SysTick nằm trên một trang 4 KB riêng: truy cập trực tiếp từ code người dùng
 * (GPIOA->ODR, ->BSRR, ->IDR, ->MODER, SysTick->CTRL...) được bắt từng lệnh (PROJECT_SPEC 11.5). */
typedef struct { __IO uint32_t CTRL, LOAD, VAL, CALIB; } SysTick_Type;
/* DWT->CYCCNT (đếm chu kỳ, hay dùng cho delay_us) chạy theo đồng hồ firmware × SystemCoreClock. */
typedef struct { __IO uint32_t CTRL, CYCCNT, CPICNT, EXCCNT, SLEEPCNT, LSUCNT, FOLDCNT, PCSR; } DWT_Type;
typedef struct { __IO uint32_t DHCSR, DCRSR, DCRDR, DEMCR; } CoreDebug_Type;
typedef union {
    struct { GPIO_TypeDef port[8]; SysTick_Type systick; DWT_Type dwt; CoreDebug_Type coredebug; } r;
    uint8_t page[4096];
} vhal_stm32_regs_t;
#define VHAL_STM32_REG_SPAN (offsetof(vhal_stm32_regs_t, r.coredebug) + sizeof(CoreDebug_Type))
extern vhal_stm32_regs_t vhal_stm32_regs;
typedef struct {
    __IO uint32_t CR, PLLCFGR, CFGR, CIR, AHB1RSTR, AHB2RSTR, AHB3RSTR, RESERVED0, APB1RSTR, APB2RSTR,
                  RESERVED1[2], AHB1ENR, AHB2ENR, AHB3ENR, RESERVED2, APB1ENR, APB2ENR, RESERVED3[2],
                  AHB1LPENR, AHB2LPENR, AHB3LPENR, RESERVED4, APB1LPENR, APB2LPENR, RESERVED5[2],
                  BDCR, CSR, RESERVED6[2], SSCGR, PLLI2SCFGR;
} RCC_TypeDef;
extern RCC_TypeDef vhal_stm32_rcc;
#define RCC     (&vhal_stm32_rcc)
#define SysTick (&vhal_stm32_regs.r.systick)
#define DWT       (&vhal_stm32_regs.r.dwt)
#define CoreDebug (&vhal_stm32_regs.r.coredebug)
#define DWT_CTRL_CYCCNTENA_Msk      (1UL << 0)
#define CoreDebug_DEMCR_TRCENA_Msk  (1UL << 24)
/* Bật bắt truy cập thanh ghi (startup tự gọi; unit test gọi tay). Trả về 1 nếu bắt từng
 * lệnh được (Windows/Linux x86-64), 0 nếu dùng chế độ thăm dò 1 ms. */
int vhal_stm32_regs_install(void);
extern USART_TypeDef vhal_stm32_usart[6];
extern ADC_TypeDef   vhal_stm32_adc[3];
extern TIM_TypeDef   vhal_stm32_tim[14];
extern I2C_TypeDef   vhal_stm32_i2c[3];

#define GPIOA (&vhal_stm32_regs.r.port[0])
#define GPIOB (&vhal_stm32_regs.r.port[1])
#define GPIOC (&vhal_stm32_regs.r.port[2])
#define GPIOD (&vhal_stm32_regs.r.port[3])
#define GPIOE (&vhal_stm32_regs.r.port[4])
#define GPIOF (&vhal_stm32_regs.r.port[5])
#define GPIOG (&vhal_stm32_regs.r.port[6])
#define GPIOH (&vhal_stm32_regs.r.port[7])
#define USART1 (&vhal_stm32_usart[0])
#define USART2 (&vhal_stm32_usart[1])
#define ADC1 (&vhal_stm32_adc[0])
#define TIM1  (&vhal_stm32_tim[0])
#define TIM2  (&vhal_stm32_tim[1])
#define TIM3  (&vhal_stm32_tim[2])
#if !defined(VHAL_STM32G0)                       /* G071 không có TIM4/TIM5 */
#define TIM4  (&vhal_stm32_tim[3])
#endif
#if !defined(VHAL_STM32G0) && !defined(STM32G431xx)   /* G431 không có TIM5 */
#define TIM5  (&vhal_stm32_tim[4])
#endif
#if defined(VHAL_STM32L4)
/* L476: không có USART6, TIM9..14; có LPUART1, TIM15..17 (dùng ô của USART6, TIM9..11: cùng nằm trên APB2) */
#define LPUART1 (&vhal_stm32_usart[5])
#define TIM15 (&vhal_stm32_tim[8])
#define TIM16 (&vhal_stm32_tim[9])
#define TIM17 (&vhal_stm32_tim[10])
#elif !defined(VHAL_STM32F1)
#define USART6 (&vhal_stm32_usart[5])
#define TIM9  (&vhal_stm32_tim[8])
#define TIM10 (&vhal_stm32_tim[9])
#define TIM11 (&vhal_stm32_tim[10])
#endif
/* STM32F411 KHÔNG có các ngoại vi dưới đây (header ST cũng không định nghĩa): dùng trên F411 phải lỗi biên dịch
 * như firmware thật, thay vì chạy được ở Mô phỏng nhanh rồi hỏng ở Firmware thật. */
#if defined(VHAL_STM32G0)
/* G071: USART1..4 + LPUART1, ADC1, TIM1/2/3/6/7/14/15/16/17, I2C1/2; không có CAN */
#define USART3 (&vhal_stm32_usart[2])
#define USART4 (&vhal_stm32_usart[3])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM14 (&vhal_stm32_tim[13])
#elif defined(VHAL_STM32G4)
/* G431: USART1..3, UART4, LPUART1, ADC1/2; G474 thêm UART5, ADC3..5 (shim: ADC3), TIM5, TIM20 */
#define USART3 (&vhal_stm32_usart[2])
#define UART4  (&vhal_stm32_usart[3])
#if defined(STM32G474xx)
#define UART5  (&vhal_stm32_usart[4])
#define ADC3 (&vhal_stm32_adc[2])
#endif
#define ADC2 (&vhal_stm32_adc[1])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM8  (&vhal_stm32_tim[7])
#elif defined(VHAL_STM32H5)
/* H563: USART1..3, UART4/5, LPUART1 (ô 6), ADC1/2, TIM1..8, TIM12..17, I2C1..3 (shim chưa có USART6/10/11, UART7..9/12, I2C4) */
#define USART3 (&vhal_stm32_usart[2])
#define UART4  (&vhal_stm32_usart[3])
#define UART5  (&vhal_stm32_usart[4])
#define ADC2 (&vhal_stm32_adc[1])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM8  (&vhal_stm32_tim[7])
#define TIM12 (&vhal_stm32_tim[11])
#define TIM13 (&vhal_stm32_tim[12])
#define TIM14 (&vhal_stm32_tim[13])
#elif defined(VHAL_STM32H7)
/* H743: USART1..3, UART4/5, LPUART1 (ô 6), ADC1..3, TIM1..8, TIM12..17, I2C1..3 (shim chưa có USART6/UART7/8, I2C4) */
#define USART3 (&vhal_stm32_usart[2])
#define UART4  (&vhal_stm32_usart[3])
#define UART5  (&vhal_stm32_usart[4])
#define ADC2 (&vhal_stm32_adc[1])
#define ADC3 (&vhal_stm32_adc[2])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM8  (&vhal_stm32_tim[7])
#define TIM12 (&vhal_stm32_tim[11])
#define TIM13 (&vhal_stm32_tim[12])
#define TIM14 (&vhal_stm32_tim[13])
#elif defined(VHAL_STM32L4)
#define USART3 (&vhal_stm32_usart[2])
#define UART4  (&vhal_stm32_usart[3])
#define UART5  (&vhal_stm32_usart[4])
#define ADC2 (&vhal_stm32_adc[1])
#define ADC3 (&vhal_stm32_adc[2])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM8  (&vhal_stm32_tim[7])
#elif defined(VHAL_STM32F1)
/* F103C8: USART1..3, ADC1/2, TIM1..4, I2C1/2 */
#define USART3 (&vhal_stm32_usart[2])
#define ADC2 (&vhal_stm32_adc[1])
#elif !defined(VHAL_STM32F4_LITE)
#define USART3 (&vhal_stm32_usart[2])
#define UART4  (&vhal_stm32_usart[3])
#define UART5  (&vhal_stm32_usart[4])
#define ADC2 (&vhal_stm32_adc[1])
#define ADC3 (&vhal_stm32_adc[2])
#define TIM6  (&vhal_stm32_tim[5])
#define TIM7  (&vhal_stm32_tim[6])
#define TIM8  (&vhal_stm32_tim[7])
#define TIM12 (&vhal_stm32_tim[11])
#define TIM13 (&vhal_stm32_tim[12])
#define TIM14 (&vhal_stm32_tim[13])
#endif
#define I2C1 (&vhal_stm32_i2c[0])
#define I2C2 (&vhal_stm32_i2c[1])
#if !defined(VHAL_STM32G0)
#define I2C3 (&vhal_stm32_i2c[2])
#endif
/* G3 (25.3): bxCAN. F446: CAN1 + CAN2; L476, F103: CAN1; F411 không có CAN (dùng là lỗi biên dịch như header ST). */
typedef struct { __IO uint32_t MCR, MSR, TSR, RF0R, RF1R, IER, ESR, BTR; } CAN_TypeDef;
extern CAN_TypeDef vhal_stm32_can[2];
#if !defined(VHAL_STM32F4_LITE) && !defined(VHAL_STM32G) && !defined(VHAL_STM32HX)   /* G0/G4/H7/H5 không có bxCAN */
#define CAN1 (&vhal_stm32_can[0])
#endif
#if !defined(VHAL_STM32F4_LITE) && !defined(VHAL_STM32L4) && !defined(VHAL_STM32F1)
#define CAN2 (&vhal_stm32_can[1])
#endif

/* ---- IRQ / NVIC -------------------------------------------------------- */
#if defined(VHAL_STM32G0)
typedef enum {                       /* STM32G071 (RM0444) */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, SVCall_IRQn = -5, PendSV_IRQn = -2, SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_IRQn = 1, RTC_TAMP_IRQn = 2, FLASH_IRQn = 3, RCC_IRQn = 4,
    EXTI0_1_IRQn = 5, EXTI2_3_IRQn = 6, EXTI4_15_IRQn = 7, UCPD1_2_IRQn = 8,
    DMA1_Channel1_IRQn = 9, DMA1_Channel2_3_IRQn = 10, DMA1_Ch4_7_DMAMUX1_OVR_IRQn = 11, ADC1_COMP_IRQn = 12,
    TIM1_BRK_UP_TRG_COM_IRQn = 13, TIM1_CC_IRQn = 14, TIM2_IRQn = 15, TIM3_IRQn = 16,
    TIM6_DAC_LPTIM1_IRQn = 17, TIM7_LPTIM2_IRQn = 18, TIM14_IRQn = 19, TIM15_IRQn = 20, TIM16_IRQn = 21,
    TIM17_IRQn = 22, I2C1_IRQn = 23, I2C2_IRQn = 24, SPI1_IRQn = 25, SPI2_IRQn = 26, USART1_IRQn = 27,
    USART2_IRQn = 28, USART3_4_LPUART1_IRQn = 29, CEC_IRQn = 30
} IRQn_Type;
#elif defined(VHAL_STM32G4)
typedef enum {                       /* STM32G431/G474 (RM0440) */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, MemoryManagement_IRQn = -12, BusFault_IRQn = -11,
    UsageFault_IRQn = -10, SVCall_IRQn = -5, DebugMonitor_IRQn = -4, PendSV_IRQn = -2, SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_PVM_IRQn = 1, RTC_TAMP_LSECSS_IRQn = 2, RTC_WKUP_IRQn = 3, FLASH_IRQn = 4, RCC_IRQn = 5,
    EXTI0_IRQn = 6, EXTI1_IRQn = 7, EXTI2_IRQn = 8, EXTI3_IRQn = 9, EXTI4_IRQn = 10,
    DMA1_Channel1_IRQn = 11, DMA1_Channel2_IRQn = 12, DMA1_Channel3_IRQn = 13, DMA1_Channel4_IRQn = 14,
    DMA1_Channel5_IRQn = 15, DMA1_Channel6_IRQn = 16, ADC1_2_IRQn = 18, USB_HP_IRQn = 19, USB_LP_IRQn = 20,
    FDCAN1_IT0_IRQn = 21, FDCAN1_IT1_IRQn = 22, EXTI9_5_IRQn = 23,
    TIM1_BRK_TIM15_IRQn = 24, TIM1_UP_TIM16_IRQn = 25, TIM1_TRG_COM_TIM17_IRQn = 26, TIM1_CC_IRQn = 27,
    TIM2_IRQn = 28, TIM3_IRQn = 29, TIM4_IRQn = 30, I2C1_EV_IRQn = 31, I2C1_ER_IRQn = 32,
    I2C2_EV_IRQn = 33, I2C2_ER_IRQn = 34, SPI1_IRQn = 35, SPI2_IRQn = 36, USART1_IRQn = 37,
    USART2_IRQn = 38, USART3_IRQn = 39, EXTI15_10_IRQn = 40, RTC_Alarm_IRQn = 41, USBWakeUp_IRQn = 42,
    TIM8_BRK_IRQn = 43, TIM8_UP_IRQn = 44, TIM8_TRG_COM_IRQn = 45, TIM8_CC_IRQn = 46, LPTIM1_IRQn = 49,
    SPI3_IRQn = 51, UART4_IRQn = 52, TIM6_DAC_IRQn = 54, TIM7_DAC_IRQn = 55,
    DMA2_Channel1_IRQn = 56, DMA2_Channel2_IRQn = 57, DMA2_Channel3_IRQn = 58, DMA2_Channel4_IRQn = 59,
    DMA2_Channel5_IRQn = 60, COMP1_2_3_IRQn = 64, COMP4_IRQn = 65, CRS_IRQn = 75, SAI1_IRQn = 76,
    FPU_IRQn = 81, RNG_IRQn = 90, LPUART1_IRQn = 91, I2C3_EV_IRQn = 92, I2C3_ER_IRQn = 93,
    DMAMUX_OVR_IRQn = 94, DMA2_Channel6_IRQn = 97, CORDIC_IRQn = 100, FMAC_IRQn = 101
#if defined(STM32G474xx)
    , TIM5_IRQn = 50, UART5_IRQn = 53, ADC3_IRQn = 47, ADC4_IRQn = 61, ADC5_IRQn = 62,
    FDCAN2_IT0_IRQn = 86, FDCAN2_IT1_IRQn = 87, FDCAN3_IT0_IRQn = 88, FDCAN3_IT1_IRQn = 89,
    TIM20_BRK_IRQn = 77, TIM20_UP_IRQn = 78, TIM20_TRG_COM_IRQn = 79, TIM20_CC_IRQn = 80,
    HRTIM1_Master_IRQn = 67, HRTIM1_FLT_IRQn = 74
#endif
} IRQn_Type;
#elif defined(VHAL_STM32H7)
typedef enum {                       /* STM32H743 (RM0433) */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, MemoryManagement_IRQn = -12, BusFault_IRQn = -11,
    UsageFault_IRQn = -10, SVCall_IRQn = -5, DebugMonitor_IRQn = -4, PendSV_IRQn = -2, SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_AVD_IRQn = 1, TAMP_STAMP_IRQn = 2, RTC_WKUP_IRQn = 3, FLASH_IRQn = 4, RCC_IRQn = 5,
    EXTI0_IRQn = 6, EXTI1_IRQn = 7, EXTI2_IRQn = 8, EXTI3_IRQn = 9, EXTI4_IRQn = 10,
    DMA1_Stream0_IRQn = 11, DMA1_Stream1_IRQn = 12, DMA1_Stream2_IRQn = 13, DMA1_Stream3_IRQn = 14,
    DMA1_Stream4_IRQn = 15, DMA1_Stream5_IRQn = 16, DMA1_Stream6_IRQn = 17, ADC_IRQn = 18,
    FDCAN1_IT0_IRQn = 19, FDCAN2_IT0_IRQn = 20, FDCAN1_IT1_IRQn = 21, FDCAN2_IT1_IRQn = 22, EXTI9_5_IRQn = 23,
    TIM1_BRK_IRQn = 24, TIM1_UP_IRQn = 25, TIM1_TRG_COM_IRQn = 26, TIM1_CC_IRQn = 27,
    TIM2_IRQn = 28, TIM3_IRQn = 29, TIM4_IRQn = 30, I2C1_EV_IRQn = 31, I2C1_ER_IRQn = 32,
    I2C2_EV_IRQn = 33, I2C2_ER_IRQn = 34, SPI1_IRQn = 35, SPI2_IRQn = 36, USART1_IRQn = 37,
    USART2_IRQn = 38, USART3_IRQn = 39, EXTI15_10_IRQn = 40, RTC_Alarm_IRQn = 41,
    TIM8_BRK_TIM12_IRQn = 43, TIM8_UP_TIM13_IRQn = 44, TIM8_TRG_COM_TIM14_IRQn = 45, TIM8_CC_IRQn = 46,
    DMA1_Stream7_IRQn = 47, FMC_IRQn = 48, SDMMC1_IRQn = 49, TIM5_IRQn = 50, SPI3_IRQn = 51,
    UART4_IRQn = 52, UART5_IRQn = 53, TIM6_DAC_IRQn = 54, TIM7_IRQn = 55,
    DMA2_Stream0_IRQn = 56, DMA2_Stream1_IRQn = 57, DMA2_Stream2_IRQn = 58, DMA2_Stream3_IRQn = 59,
    DMA2_Stream4_IRQn = 60, ETH_IRQn = 61, ETH_WKUP_IRQn = 62, FDCAN_CAL_IRQn = 63,
    DMA2_Stream5_IRQn = 68, DMA2_Stream6_IRQn = 69, DMA2_Stream7_IRQn = 70, USART6_IRQn = 71,
    I2C3_EV_IRQn = 72, I2C3_ER_IRQn = 73, RNG_IRQn = 80, FPU_IRQn = 81, UART7_IRQn = 82, UART8_IRQn = 83,
    SPI4_IRQn = 84, SPI5_IRQn = 85, SPI6_IRQn = 86, SAI1_IRQn = 87, QUADSPI_IRQn = 92,
    I2C4_EV_IRQn = 95, I2C4_ER_IRQn = 96, DMAMUX1_OVR_IRQn = 102, TIM15_IRQn = 116, TIM16_IRQn = 117,
    TIM17_IRQn = 118, ADC3_IRQn = 127, LPUART1_IRQn = 142
} IRQn_Type;
#elif defined(VHAL_STM32H5)
typedef enum {                       /* STM32H563 (RM0481), không TrustZone */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, MemoryManagement_IRQn = -12, BusFault_IRQn = -11,
    UsageFault_IRQn = -10, SecureFault_IRQn = -9, SVCall_IRQn = -5, DebugMonitor_IRQn = -4, PendSV_IRQn = -2,
    SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_AVD_IRQn = 1, RTC_IRQn = 2, TAMP_IRQn = 4, RAMCFG_IRQn = 5, FLASH_IRQn = 6, GTZC_IRQn = 8,
    RCC_IRQn = 9, EXTI0_IRQn = 11, EXTI1_IRQn = 12, EXTI2_IRQn = 13, EXTI3_IRQn = 14, EXTI4_IRQn = 15,
    EXTI5_IRQn = 16, EXTI6_IRQn = 17, EXTI7_IRQn = 18, EXTI8_IRQn = 19, EXTI9_IRQn = 20, EXTI10_IRQn = 21,
    EXTI11_IRQn = 22, EXTI12_IRQn = 23, EXTI13_IRQn = 24, EXTI14_IRQn = 25, EXTI15_IRQn = 26,
    GPDMA1_Channel0_IRQn = 27, GPDMA1_Channel1_IRQn = 28, GPDMA1_Channel2_IRQn = 29, GPDMA1_Channel3_IRQn = 30,
    GPDMA1_Channel4_IRQn = 31, GPDMA1_Channel5_IRQn = 32, GPDMA1_Channel6_IRQn = 33, GPDMA1_Channel7_IRQn = 34,
    IWDG_IRQn = 35, ADC1_IRQn = 37, DAC1_IRQn = 38, FDCAN1_IT0_IRQn = 39, FDCAN1_IT1_IRQn = 40,
    TIM1_BRK_IRQn = 41, TIM1_UP_IRQn = 42, TIM1_TRG_COM_IRQn = 43, TIM1_CC_IRQn = 44, TIM2_IRQn = 45,
    TIM3_IRQn = 46, TIM4_IRQn = 47, TIM5_IRQn = 48, TIM6_IRQn = 49, TIM7_IRQn = 50, I2C1_EV_IRQn = 51,
    I2C1_ER_IRQn = 52, I2C2_EV_IRQn = 53, I2C2_ER_IRQn = 54, SPI1_IRQn = 55, SPI2_IRQn = 56, SPI3_IRQn = 57,
    USART1_IRQn = 58, USART2_IRQn = 59, USART3_IRQn = 60, UART4_IRQn = 61, UART5_IRQn = 62, LPUART1_IRQn = 63,
    LPTIM1_IRQn = 64, TIM8_BRK_IRQn = 65, TIM8_UP_IRQn = 66, TIM8_TRG_COM_IRQn = 67, TIM8_CC_IRQn = 68,
    ADC2_IRQn = 69, LPTIM2_IRQn = 70, TIM15_IRQn = 71, TIM16_IRQn = 72, TIM17_IRQn = 73, USB_DRD_FS_IRQn = 74,
    CRS_IRQn = 75, UCPD1_IRQn = 76, FMC_IRQn = 77, OCTOSPI1_IRQn = 78, SDMMC1_IRQn = 79, I2C3_EV_IRQn = 80,
    I2C3_ER_IRQn = 81, SPI4_IRQn = 82, SPI5_IRQn = 83, SPI6_IRQn = 84, USART6_IRQn = 85, USART10_IRQn = 86,
    USART11_IRQn = 87, SAI1_IRQn = 88, SAI2_IRQn = 89, FPU_IRQn = 103, ICACHE_IRQn = 104, DCACHE1_IRQn = 105,
    ETH_IRQn = 106, FDCAN2_IT0_IRQn = 109, FDCAN2_IT1_IRQn = 110, RNG_IRQn = 114, TIM12_IRQn = 120,
    TIM13_IRQn = 121, TIM14_IRQn = 122
} IRQn_Type;
#elif defined(VHAL_STM32L4)
typedef enum {                       /* STM32L476 (số theo RM0351) */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, MemoryManagement_IRQn = -12, BusFault_IRQn = -11,
    UsageFault_IRQn = -10, SVCall_IRQn = -5, DebugMonitor_IRQn = -4, PendSV_IRQn = -2, SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_PVM_IRQn = 1, TAMP_STAMP_IRQn = 2, RTC_WKUP_IRQn = 3, FLASH_IRQn = 4, RCC_IRQn = 5,
    EXTI0_IRQn = 6, EXTI1_IRQn = 7, EXTI2_IRQn = 8, EXTI3_IRQn = 9, EXTI4_IRQn = 10,
    DMA1_Channel1_IRQn = 11, DMA1_Channel2_IRQn = 12, DMA1_Channel3_IRQn = 13, DMA1_Channel4_IRQn = 14,
    DMA1_Channel5_IRQn = 15, DMA1_Channel6_IRQn = 16, DMA1_Channel7_IRQn = 17, ADC1_2_IRQn = 18,
    CAN1_TX_IRQn = 19, CAN1_RX0_IRQn = 20, CAN1_RX1_IRQn = 21, CAN1_SCE_IRQn = 22, EXTI9_5_IRQn = 23,
    TIM1_BRK_TIM15_IRQn = 24, TIM1_UP_TIM16_IRQn = 25, TIM1_TRG_COM_TIM17_IRQn = 26, TIM1_CC_IRQn = 27,
    TIM2_IRQn = 28, TIM3_IRQn = 29, TIM4_IRQn = 30, I2C1_EV_IRQn = 31, I2C1_ER_IRQn = 32,
    I2C2_EV_IRQn = 33, I2C2_ER_IRQn = 34, SPI1_IRQn = 35, SPI2_IRQn = 36, USART1_IRQn = 37,
    USART2_IRQn = 38, USART3_IRQn = 39, EXTI15_10_IRQn = 40, RTC_Alarm_IRQn = 41, DFSDM1_FLT3_IRQn = 42,
    TIM8_BRK_IRQn = 43, TIM8_UP_IRQn = 44, TIM8_TRG_COM_IRQn = 45, TIM8_CC_IRQn = 46, ADC3_IRQn = 47,
    FMC_IRQn = 48, SDMMC1_IRQn = 49, TIM5_IRQn = 50, SPI3_IRQn = 51, UART4_IRQn = 52, UART5_IRQn = 53,
    TIM6_DAC_IRQn = 54, TIM7_IRQn = 55, DMA2_Channel1_IRQn = 56, DMA2_Channel2_IRQn = 57,
    DMA2_Channel3_IRQn = 58, DMA2_Channel4_IRQn = 59, DMA2_Channel5_IRQn = 60, DFSDM1_FLT0_IRQn = 61,
    DFSDM1_FLT1_IRQn = 62, DFSDM1_FLT2_IRQn = 63, COMP_IRQn = 64, LPTIM1_IRQn = 65, LPTIM2_IRQn = 66,
    OTG_FS_IRQn = 67, DMA2_Channel6_IRQn = 68, DMA2_Channel7_IRQn = 69, LPUART1_IRQn = 70,
    QUADSPI_IRQn = 71, I2C3_EV_IRQn = 72, I2C3_ER_IRQn = 73, SAI1_IRQn = 74, SAI2_IRQn = 75,
    SWPMI1_IRQn = 76, TSC_IRQn = 77, LCD_IRQn = 78, RNG_IRQn = 80, FPU_IRQn = 81
} IRQn_Type;
#elif defined(VHAL_STM32F1)
typedef enum {                       /* STM32F103 (RM0008 bảng 63) */
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, MemoryManagement_IRQn = -12, BusFault_IRQn = -11,
    UsageFault_IRQn = -10, SVCall_IRQn = -5, DebugMonitor_IRQn = -4, PendSV_IRQn = -2, SysTick_IRQn = -1,
    WWDG_IRQn = 0, PVD_IRQn = 1, TAMPER_IRQn = 2, RTC_IRQn = 3, FLASH_IRQn = 4, RCC_IRQn = 5,
    EXTI0_IRQn = 6, EXTI1_IRQn = 7, EXTI2_IRQn = 8, EXTI3_IRQn = 9, EXTI4_IRQn = 10,
    DMA1_Channel1_IRQn = 11, DMA1_Channel2_IRQn = 12, DMA1_Channel3_IRQn = 13, DMA1_Channel4_IRQn = 14,
    DMA1_Channel5_IRQn = 15, DMA1_Channel6_IRQn = 16, DMA1_Channel7_IRQn = 17, ADC1_2_IRQn = 18,
    USB_HP_CAN1_TX_IRQn = 19, USB_LP_CAN1_RX0_IRQn = 20, CAN1_RX1_IRQn = 21, CAN1_SCE_IRQn = 22,
    EXTI9_5_IRQn = 23, TIM1_BRK_IRQn = 24, TIM1_UP_IRQn = 25, TIM1_TRG_COM_IRQn = 26, TIM1_CC_IRQn = 27,
    TIM2_IRQn = 28, TIM3_IRQn = 29, TIM4_IRQn = 30, I2C1_EV_IRQn = 31, I2C1_ER_IRQn = 32,
    I2C2_EV_IRQn = 33, I2C2_ER_IRQn = 34, SPI1_IRQn = 35, SPI2_IRQn = 36, USART1_IRQn = 37,
    USART2_IRQn = 38, USART3_IRQn = 39, EXTI15_10_IRQn = 40, RTC_Alarm_IRQn = 41, USBWakeUp_IRQn = 42
} IRQn_Type;
#else
typedef enum {
    NonMaskableInt_IRQn = -14, HardFault_IRQn = -13, SVCall_IRQn = -5, PendSV_IRQn = -2, SysTick_IRQn = -1,
    EXTI0_IRQn = 6, EXTI1_IRQn = 7, EXTI2_IRQn = 8, EXTI3_IRQn = 9, EXTI4_IRQn = 10,
    ADC_IRQn = 18, EXTI9_5_IRQn = 23, TIM1_BRK_TIM9_IRQn = 24, TIM1_UP_TIM10_IRQn = 25,
    TIM1_TRG_COM_TIM11_IRQn = 26, TIM1_CC_IRQn = 27, TIM2_IRQn = 28, TIM3_IRQn = 29, TIM4_IRQn = 30,
    I2C1_EV_IRQn = 31, I2C1_ER_IRQn = 32, USART1_IRQn = 37, USART2_IRQn = 38,
    EXTI15_10_IRQn = 40, TIM5_IRQn = 50, USART6_IRQn = 71,
#if !defined(VHAL_STM32F4_LITE)
    USART3_IRQn = 39, TIM6_DAC_IRQn = 54, TIM7_IRQn = 55,
    CAN1_TX_IRQn = 19, CAN1_RX0_IRQn = 20, CAN1_RX1_IRQn = 21, CAN1_SCE_IRQn = 22,     /* G3: F446 có bxCAN */
    CAN2_TX_IRQn = 63, CAN2_RX0_IRQn = 64, CAN2_RX1_IRQn = 65, CAN2_SCE_IRQn = 66,
#endif
    /* E1.1: đủ để file stm32f4xx_it.c / MX_DMA_Init của CubeMX biên dịch */
    WWDG_IRQn = 0, RTC_WKUP_IRQn = 3, FLASH_IRQn = 4, RCC_IRQn = 5,
    DMA1_Stream0_IRQn = 11, DMA1_Stream1_IRQn = 12, DMA1_Stream2_IRQn = 13, DMA1_Stream3_IRQn = 14,
    DMA1_Stream4_IRQn = 15, DMA1_Stream5_IRQn = 16, DMA1_Stream6_IRQn = 17, DMA1_Stream7_IRQn = 47,
    I2C2_EV_IRQn = 33, I2C2_ER_IRQn = 34, SPI1_IRQn = 35, SPI2_IRQn = 36, RTC_Alarm_IRQn = 41,
    TIM8_BRK_TIM12_IRQn = 43, TIM8_UP_TIM13_IRQn = 44, TIM8_TRG_COM_TIM14_IRQn = 45, TIM8_CC_IRQn = 46,
    SPI3_IRQn = 51, UART4_IRQn = 52, UART5_IRQn = 53,
    DMA2_Stream0_IRQn = 56, DMA2_Stream1_IRQn = 57, DMA2_Stream2_IRQn = 58, DMA2_Stream3_IRQn = 59,
    DMA2_Stream4_IRQn = 60, DMA2_Stream5_IRQn = 68, DMA2_Stream6_IRQn = 69, DMA2_Stream7_IRQn = 70,
    I2C3_EV_IRQn = 72, I2C3_ER_IRQn = 73, FPU_IRQn = 81
} IRQn_Type;
#endif
#define NVIC_PRIORITYGROUP_0 0x7U
#define NVIC_PRIORITYGROUP_1 0x6U
#define NVIC_PRIORITYGROUP_2 0x5U
#define NVIC_PRIORITYGROUP_3 0x4U
#define NVIC_PRIORITYGROUP_4 0x3U
void HAL_NVIC_SetPriorityGrouping(uint32_t PriorityGroup);
void HAL_NVIC_SetPriority(IRQn_Type IRQn, uint32_t PreemptPriority, uint32_t SubPriority);
void HAL_NVIC_EnableIRQ(IRQn_Type IRQn);
void HAL_NVIC_DisableIRQ(IRQn_Type IRQn);

/* ---- HAL core ---------------------------------------------------------- */
#define TICK_INT_PRIORITY 0x0FU
extern uint32_t SystemCoreClock;
HAL_StatusTypeDef HAL_Init(void);
HAL_StatusTypeDef HAL_DeInit(void);
void HAL_MspInit(void);
void HAL_MspDeInit(void);
void HAL_Delay(uint32_t Delay);
uint32_t HAL_GetTick(void);
void HAL_IncTick(void);
void HAL_SuspendTick(void);
void HAL_ResumeTick(void);
uint32_t HAL_GetHalVersion(void);
void SystemInit(void);
void SystemCoreClockUpdate(void);

/* ---- RCC / PWR / FLASH -------------------------------------------------- */
#define __VHAL_NOP_MACRO() do { } while (0)
#define __HAL_RCC_GPIOA_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 0)))
#define __HAL_RCC_GPIOB_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 1)))
#define __HAL_RCC_GPIOC_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 2)))
#define __HAL_RCC_GPIOD_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 3)))
#define __HAL_RCC_GPIOE_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 4)))
#define __HAL_RCC_GPIOH_CLK_ENABLE()   ((void)(RCC->AHB1ENR |= (1UL << 7)))
#define __HAL_RCC_GPIOA_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOB_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOC_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOH_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_PWR_CLK_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_RCC_SYSCFG_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART1_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART2_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART3_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_UART4_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_UART5_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_USART6_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART2_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC3_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM3_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM4_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM5_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM8_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM9_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM10_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM11_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM2_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM3_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_CAN1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_CAN2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_CAN1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_CAN2_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C3_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_DMA1_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_DMA2_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_PWR_VOLTAGESCALING_CONFIG(x) ((void)(x))
#define __HAL_FLASH_INSTRUCTION_CACHE_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_FLASH_DATA_CACHE_ENABLE()        __VHAL_NOP_MACRO()
#define __HAL_FLASH_PREFETCH_BUFFER_ENABLE()   __VHAL_NOP_MACRO()

#if !defined(VHAL_STM32L4)
#define PWR_REGULATOR_VOLTAGE_SCALE1 0x0000C000U
#define PWR_REGULATOR_VOLTAGE_SCALE2 0x00008000U
#define PWR_REGULATOR_VOLTAGE_SCALE3 0x00004000U
#endif

#if defined(VHAL_STM32H7)
/* ---- RCC của STM32H7 (RM0433): HSI 64 MHz / HSIDIV, CSI 4 MHz, HSE 8 MHz (MCO ST-LINK); SYSCLK từ PLL1 qua DIVP1.
 * Shim dùng số chia trực tiếp cho PLLM/N/P/Q/R; mã chia D1CPRE/HPRE/DxPPRE giống bit thanh ghi RCC thật. ---- */
typedef struct {
    uint32_t PLLState, PLLSource, PLLM, PLLN, PLLP, PLLQ, PLLR, PLLRGE, PLLVCOSEL, PLLFRACN;
} RCC_PLLInitTypeDef;
typedef struct {
    uint32_t OscillatorType, HSEState, LSEState, HSIState, HSICalibrationValue, LSIState, HSI48State,
             CSIState, CSICalibrationValue;
    RCC_PLLInitTypeDef PLL;
} RCC_OscInitTypeDef;
typedef struct {
    uint32_t ClockType, SYSCLKSource, SYSCLKDivider, AHBCLKDivider, APB3CLKDivider, APB1CLKDivider,
             APB2CLKDivider, APB4CLKDivider;
} RCC_ClkInitTypeDef;
typedef struct { uint32_t PLL2M, PLL2N, PLL2P, PLL2Q, PLL2R, PLL2RGE, PLL2VCOSEL, PLL2FRACN; } RCC_PLL2InitTypeDef;
typedef struct { uint32_t PLL3M, PLL3N, PLL3P, PLL3Q, PLL3R, PLL3RGE, PLL3VCOSEL, PLL3FRACN; } RCC_PLL3InitTypeDef;
typedef struct {
    uint64_t PeriphClockSelection;
    RCC_PLL2InitTypeDef PLL2;
    RCC_PLL3InitTypeDef PLL3;
    uint32_t FmcClockSelection, QspiClockSelection, SdmmcClockSelection, CkperClockSelection, Sai1ClockSelection,
             Sai23ClockSelection, Spi123ClockSelection, Spi45ClockSelection, SpdifrxClockSelection,
             Dfsdm1ClockSelection, FdcanClockSelection, Swpmi1ClockSelection, Usart234578ClockSelection,
             Usart16ClockSelection, RngClockSelection, I2c123ClockSelection, UsbClockSelection, CecClockSelection,
             Lptim1ClockSelection, Lpuart1ClockSelection, I2c4ClockSelection, Lptim2ClockSelection,
             Lptim345ClockSelection, AdcClockSelection, Sai4AClockSelection, Sai4BClockSelection,
             Spi6ClockSelection, RTCClockSelection, Hrtim1ClockSelection, TIMPresSelection;
} RCC_PeriphCLKInitTypeDef;
typedef struct { uint32_t Enable, Number, BaseAddress, Size, SubRegionDisable, TypeExtField, AccessPermission,
                 DisableExec, IsShareable, IsCacheable, IsBufferable; } MPU_Region_InitTypeDef;
#define RCC_OSCILLATORTYPE_NONE  0x00000000U
#define RCC_OSCILLATORTYPE_HSE   0x00000001U
#define RCC_OSCILLATORTYPE_HSI   0x00000002U
#define RCC_OSCILLATORTYPE_LSE   0x00000004U
#define RCC_OSCILLATORTYPE_LSI   0x00000008U
#define RCC_OSCILLATORTYPE_CSI   0x00000010U
#define RCC_OSCILLATORTYPE_HSI48 0x00000020U
#define RCC_HSE_OFF    0x00000000U
#define RCC_HSE_ON     0x00010000U
#define RCC_HSE_BYPASS 0x00050000U
#define RCC_HSI_OFF    0x00000000U
#define RCC_HSI_ON     0x00000001U
#define RCC_HSI_DIV1   0x00000001U    /* HSIState = HSION | HSIDIV (bit 4:3) */
#define RCC_HSI_DIV2   0x00000009U
#define RCC_HSI_DIV4   0x00000011U
#define RCC_HSI_DIV8   0x00000019U
#define RCC_CSI_OFF    0x00000000U
#define RCC_CSI_ON     0x00000080U
#define RCC_LSE_OFF    0x00U
#define RCC_LSE_ON     0x01U
#define RCC_LSE_BYPASS 0x05U
#define RCC_LSI_OFF    0x00U
#define RCC_LSI_ON     0x01U
#define RCC_HSI48_OFF  0x00000000U
#define RCC_HSI48_ON   0x00001000U
#define RCC_HSICALIBRATION_DEFAULT 0x40U
#define RCC_CSICALIBRATION_DEFAULT 0x20U
#define RCC_PLL_NONE 0x00U
#define RCC_PLL_OFF  0x01U
#define RCC_PLL_ON   0x02U
#define RCC_PLLSOURCE_HSI  0x00000000U
#define RCC_PLLSOURCE_CSI  0x00000001U
#define RCC_PLLSOURCE_HSE  0x00000002U
#define RCC_PLLSOURCE_NONE 0x00000003U
#define RCC_PLL1VCIRANGE_0 0x00000000U   /* 1-2 MHz */
#define RCC_PLL1VCIRANGE_1 0x00000004U   /* 2-4 MHz */
#define RCC_PLL1VCIRANGE_2 0x00000008U   /* 4-8 MHz */
#define RCC_PLL1VCIRANGE_3 0x0000000CU   /* 8-16 MHz */
#define RCC_PLL1VCOWIDE    0x00000000U
#define RCC_PLL1VCOMEDIUM  0x00000002U
#define RCC_PLL2VCIRANGE_0 0x00000000U
#define RCC_PLL2VCIRANGE_1 0x00000040U
#define RCC_PLL2VCIRANGE_2 0x00000080U
#define RCC_PLL2VCIRANGE_3 0x000000C0U
#define RCC_PLL2VCOWIDE    0x00000000U
#define RCC_PLL2VCOMEDIUM  0x00000020U
#define RCC_CLOCKTYPE_SYSCLK  0x00000001U
#define RCC_CLOCKTYPE_HCLK    0x00000002U
#define RCC_CLOCKTYPE_D1PCLK1 0x00000004U   /* APB3 */
#define RCC_CLOCKTYPE_PCLK1   0x00000008U   /* APB1 */
#define RCC_CLOCKTYPE_PCLK2   0x00000010U   /* APB2 */
#define RCC_CLOCKTYPE_D3PCLK1 0x00000020U   /* APB4 */
#define RCC_SYSCLKSOURCE_HSI    0x00000000U
#define RCC_SYSCLKSOURCE_CSI    0x00000001U
#define RCC_SYSCLKSOURCE_HSE    0x00000002U
#define RCC_SYSCLKSOURCE_PLLCLK 0x00000003U
#define RCC_SYSCLK_DIV1   0x00000000U   /* D1CPRE (bit 11:8) */
#define RCC_SYSCLK_DIV2   0x00000800U
#define RCC_SYSCLK_DIV4   0x00000900U
#define RCC_SYSCLK_DIV8   0x00000A00U
#define RCC_SYSCLK_DIV16  0x00000B00U
#define RCC_SYSCLK_DIV64  0x00000C00U
#define RCC_SYSCLK_DIV128 0x00000D00U
#define RCC_SYSCLK_DIV256 0x00000E00U
#define RCC_SYSCLK_DIV512 0x00000F00U
#define RCC_HCLK_DIV1   0x00000000U     /* HPRE (bit 3:0) */
#define RCC_HCLK_DIV2   0x00000008U
#define RCC_HCLK_DIV4   0x00000009U
#define RCC_HCLK_DIV8   0x0000000AU
#define RCC_HCLK_DIV16  0x0000000BU
#define RCC_HCLK_DIV64  0x0000000CU
#define RCC_HCLK_DIV128 0x0000000DU
#define RCC_HCLK_DIV256 0x0000000EU
#define RCC_HCLK_DIV512 0x0000000FU
#define RCC_APB3_DIV1  0x00000000U      /* D1PPRE (bit 6:4) */
#define RCC_APB3_DIV2  0x00000040U
#define RCC_APB3_DIV4  0x00000050U
#define RCC_APB3_DIV8  0x00000060U
#define RCC_APB3_DIV16 0x00000070U
#define RCC_APB1_DIV1  0x00000000U      /* D2PPRE1 (bit 6:4) */
#define RCC_APB1_DIV2  0x00000040U
#define RCC_APB1_DIV4  0x00000050U
#define RCC_APB1_DIV8  0x00000060U
#define RCC_APB1_DIV16 0x00000070U
#define RCC_APB2_DIV1  0x00000000U      /* D2PPRE2 (bit 10:8) */
#define RCC_APB2_DIV2  0x00000400U
#define RCC_APB2_DIV4  0x00000500U
#define RCC_APB2_DIV8  0x00000600U
#define RCC_APB2_DIV16 0x00000700U
#define RCC_APB4_DIV1  0x00000000U      /* D3PPRE (bit 6:4) */
#define RCC_APB4_DIV2  0x00000040U
#define RCC_APB4_DIV4  0x00000050U
#define RCC_APB4_DIV8  0x00000060U
#define RCC_APB4_DIV16 0x00000070U
#define RCC_PERIPHCLK_USART16     0x00000001ULL
#define RCC_PERIPHCLK_USART234578 0x00000002ULL
#define RCC_PERIPHCLK_USART2      RCC_PERIPHCLK_USART234578
#define RCC_PERIPHCLK_USART3      RCC_PERIPHCLK_USART234578
#define RCC_PERIPHCLK_USART1      RCC_PERIPHCLK_USART16
#define RCC_PERIPHCLK_LPUART1     0x00000004ULL
#define RCC_PERIPHCLK_I2C123      0x00000008ULL
#define RCC_PERIPHCLK_I2C1        RCC_PERIPHCLK_I2C123
#define RCC_PERIPHCLK_I2C4        0x00000010ULL
#define RCC_PERIPHCLK_ADC         0x00080000ULL
#define RCC_PERIPHCLK_FDCAN       0x00008000ULL
#define RCC_PERIPHCLK_SPI123      0x00001000ULL
#define RCC_PERIPHCLK_USB         0x00040000ULL
#define RCC_PERIPHCLK_RTC         0x00400000ULL
#define RCC_PERIPHCLK_CKPER       0x00000040ULL
#define RCC_USART16CLKSOURCE_D2PCLK2     0x00000000U
#define RCC_USART234578CLKSOURCE_D2PCLK1 0x00000000U
#define RCC_USART3CLKSOURCE_D2PCLK1      0x00000000U
#define RCC_USART2CLKSOURCE_D2PCLK1      0x00000000U
#define RCC_USART1CLKSOURCE_D2PCLK2      0x00000000U
#define RCC_LPUART1CLKSOURCE_D3PCLK1     0x00000000U
#define RCC_I2C123CLKSOURCE_D2PCLK1      0x00000000U
#define RCC_I2C1CLKSOURCE_D2PCLK1        0x00000000U
#define RCC_I2C4CLKSOURCE_D3PCLK1        0x00000000U
#define RCC_SPI123CLKSOURCE_PLL          0x00000000U
#define RCC_ADCCLKSOURCE_PLL2            0x00000000U
#define RCC_ADCCLKSOURCE_PLL3            0x00010000U
#define RCC_ADCCLKSOURCE_CLKP            0x00020000U
#define RCC_USBCLKSOURCE_HSI48           0x00300000U
#define RCC_CLKPSOURCE_HSI               0x00000000U
#define RCC_RTCCLKSOURCE_LSE             0x00000100U
#define RCC_RTCCLKSOURCE_LSI             0x00000200U
#define RCC_FDCANCLKSOURCE_HSE  0x00000000U   /* FDCANSEL: 00 hse_ck (reset), 01 pll1_q_ck, 10 pll2_q_ck */
#define RCC_FDCANCLKSOURCE_PLL  0x10000000U
#define RCC_FDCANCLKSOURCE_PLL2 0x20000000U
#define RCC_PLL2_DIVP 0x00010000U
#define RCC_PLL2_DIVQ 0x00020000U
#define RCC_PLL2_DIVR 0x00040000U
#define RCC_PLL1_DIVP 0x00010000U
#define RCC_PLL1_DIVQ 0x00020000U
#define RCC_PLL1_DIVR 0x00040000U
#define RCC_LSEDRIVE_LOW 0x00000000U
#define RCC_MCODIV_1 0x00000000U
extern uint32_t vhal_stm32_fdcan_clksel;     /* nguồn clock nhân FDCAN (RCC_FDCANCLKSOURCE_*) */
extern uint32_t vhal_stm32_pllq_hz;          /* pll1_q_ck (0 = PLL1 chưa chạy hoặc DIVQ tắt) */
extern uint32_t vhal_stm32_pll2q_hz;         /* pll2_q_ck */
extern uint32_t vhal_stm32_hse_on;           /* HSE đã bật (HAL_RCC_OscConfig) */
#define __HAL_RCC_FDCAN_CONFIG(x)  ((void)(vhal_stm32_fdcan_clksel = (x)))
#define __HAL_RCC_PLLCLKOUT_ENABLE(x) ((void)(x))
#define __HAL_RCC_PLL2CLKOUT_ENABLE(x) ((void)(x))
#define __HAL_RCC_PLL_VCIRANGE(x)  ((void)(x))
#define __HAL_RCC_PLL_VCORANGE(x)  ((void)(x))
#define __HAL_RCC_SYSCFG_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOF_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOG_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOD_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOE_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOF_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOG_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM12_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM13_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM14_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM15_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM16_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM17_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_USART3_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC12_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC12_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC3_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM4_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM5_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_DMAMUX1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_D2SRAM1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_D2SRAM2_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_D2SRAM3_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_BKPRAM_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC_CONFIG(x)        ((void)(x))
#define __HAL_RCC_LSEDRIVE_CONFIG(x)   ((void)(x))
/* PWR: nguồn LDO/SMPS và VOS (H7 rev V: VOS0 = 480 MHz, VOS1 = 400, VOS2 = 300, VOS3 = 200 MHz) */
#define PWR_LDO_SUPPLY                 0x00000002U
#define PWR_DIRECT_SMPS_SUPPLY         0x00000004U
#define PWR_EXTERNAL_SOURCE_SUPPLY     0x00000001U
#define PWR_REGULATOR_VOLTAGE_SCALE0   0x00000000U
#define PWR_REGULATOR_VOLTAGE_SCALE1   0x0000C000U
#define PWR_REGULATOR_VOLTAGE_SCALE2   0x00008000U
#define PWR_REGULATOR_VOLTAGE_SCALE3   0x00004000U
#define PWR_FLAG_VOSRDY                0x00000006U
#define PWR_FLAG_ACTVOSRDY             0x00000005U
void vhal_stm32_set_vos(uint32_t scale);
#undef __HAL_PWR_VOLTAGESCALING_CONFIG
#define __HAL_PWR_VOLTAGESCALING_CONFIG(x) vhal_stm32_set_vos(x)
#define __HAL_PWR_GET_FLAG(x)          ((void)(x), 1U)
#define __HAL_RCC_GET_FLAG(x)          ((void)(x), 1U)
HAL_StatusTypeDef HAL_PWREx_ConfigSupply(uint32_t SupplySource);
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling);
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *PeriphClkInit);
uint32_t HAL_RCC_GetD3PCLK1Freq(void);
uint32_t HAL_RCC_GetPCLK3Freq_H7(void);
void HAL_PWR_EnableBkUpAccess(void);
void HAL_PWR_DisableBkUpAccess(void);
/* Cache / MPU (41.4, 41.9): chỉ API, không mô phỏng thời gian */
#define MPU_HFNMI_PRIVDEF_NONE 0x00000000U
#define MPU_HARDFAULT_NMI      0x00000002U
#define MPU_PRIVILEGED_DEFAULT 0x00000004U
#define MPU_HFNMI_PRIVDEF      0x00000006U
#define MPU_REGION_ENABLE  0x01U
#define MPU_REGION_DISABLE 0x00U
#define MPU_REGION_NUMBER0 0x00U
#define MPU_REGION_NUMBER1 0x01U
#define MPU_REGION_NUMBER2 0x02U
#define MPU_REGION_NUMBER3 0x03U
#define MPU_REGION_NUMBER4 0x04U
#define MPU_REGION_NUMBER5 0x05U
#define MPU_REGION_NUMBER6 0x06U
#define MPU_REGION_NUMBER7 0x07U
#define MPU_REGION_SIZE_32B   0x04U
#define MPU_REGION_SIZE_1KB   0x09U
#define MPU_REGION_SIZE_4KB   0x0BU
#define MPU_REGION_SIZE_32KB  0x0EU
#define MPU_REGION_SIZE_64KB  0x0FU
#define MPU_REGION_SIZE_128KB 0x10U
#define MPU_REGION_SIZE_256KB 0x11U
#define MPU_REGION_SIZE_512KB 0x12U
#define MPU_REGION_SIZE_1MB   0x13U
#define MPU_REGION_SIZE_2MB   0x14U
#define MPU_REGION_SIZE_4GB   0x1FU
#define MPU_TEX_LEVEL0 0x00U
#define MPU_TEX_LEVEL1 0x01U
#define MPU_TEX_LEVEL2 0x02U
#define MPU_REGION_NO_ACCESS   0x00U
#define MPU_REGION_PRIV_RW     0x01U
#define MPU_REGION_FULL_ACCESS 0x03U
#define MPU_REGION_PRIV_RO     0x05U
#define MPU_INSTRUCTION_ACCESS_ENABLE  0x00U
#define MPU_INSTRUCTION_ACCESS_DISABLE 0x01U
#define MPU_ACCESS_SHAREABLE      0x01U
#define MPU_ACCESS_NOT_SHAREABLE  0x00U
#define MPU_ACCESS_CACHEABLE      0x01U
#define MPU_ACCESS_NOT_CACHEABLE  0x00U
#define MPU_ACCESS_BUFFERABLE     0x01U
#define MPU_ACCESS_NOT_BUFFERABLE 0x00U
void HAL_MPU_Enable(uint32_t MPU_Control);
void HAL_MPU_Disable(void);
void HAL_MPU_ConfigRegion(MPU_Region_InitTypeDef *MPU_Init);
void SCB_EnableICache(void);
void SCB_DisableICache(void);
void SCB_InvalidateICache(void);
void SCB_EnableDCache(void);
void SCB_DisableDCache(void);
void SCB_InvalidateDCache(void);
void SCB_CleanDCache(void);
void SCB_CleanInvalidateDCache(void);
void SCB_InvalidateDCache_by_Addr(void *addr, int32_t dsize);
void SCB_CleanDCache_by_Addr(uint32_t *addr, int32_t dsize);
void SCB_CleanInvalidateDCache_by_Addr(uint32_t *addr, int32_t dsize);
#elif defined(VHAL_STM32H5)
/* ---- RCC của STM32H5 (RM0481): HSI 64 MHz / HSIDIV (reset /2 = 32 MHz), CSI 4 MHz, HSE 8 MHz (MCO ST-LINK, bypass số);
 * PLL1: VCO = src / PLL1M * PLL1N, SYSCLK = VCO / PLL1P. HCLK = SYSCLK / HPRE; PCLK1/2/3 = HCLK / PPRE1/2/3.
 * Mã chia giống bit RCC_CFGR2 thật (HAL H5 dịch PPRE2/PPRE3 khi ghi). ---- */
typedef struct {
    uint32_t PLLState, PLLSource, PLLM, PLLN, PLLP, PLLQ, PLLR, PLLRGE, PLLVCOSEL, PLLFRACN;
} RCC_PLLInitTypeDef;
typedef struct {
    uint32_t OscillatorType, HSEState, LSEState, HSIState, HSIDiv, HSICalibrationValue, LSIState, CSIState,
             CSICalibrationValue, HSI48State;
    RCC_PLLInitTypeDef PLL;
} RCC_OscInitTypeDef;
typedef struct {
    uint32_t ClockType, SYSCLKSource, AHBCLKDivider, APB1CLKDivider, APB2CLKDivider, APB3CLKDivider;
} RCC_ClkInitTypeDef;
typedef struct {
    uint32_t PLL2Source, PLL2M, PLL2N, PLL2P, PLL2Q, PLL2R, PLL2RGE, PLL2VCOSEL, PLL2FRACN, PLL2ClockOut;
} RCC_PLL2InitTypeDef;
typedef struct {
    uint32_t PLL3Source, PLL3M, PLL3N, PLL3P, PLL3Q, PLL3R, PLL3RGE, PLL3VCOSEL, PLL3FRACN, PLL3ClockOut;
} RCC_PLL3InitTypeDef;
typedef struct {
    uint64_t PeriphClockSelection;
    RCC_PLL2InitTypeDef PLL2;
    RCC_PLL3InitTypeDef PLL3;
    uint32_t Usart1ClockSelection, Usart2ClockSelection, Usart3ClockSelection, Uart4ClockSelection,
             Uart5ClockSelection, Usart6ClockSelection, Lpuart1ClockSelection, I2c1ClockSelection,
             I2c2ClockSelection, I2c3ClockSelection, I2c4ClockSelection, I3c1ClockSelection, Lptim1ClockSelection,
             Lptim2ClockSelection, AdcDacClockSelection, DacLowPowerClockSelection, FdcanClockSelection,
             UsbClockSelection, RngClockSelection, Spi1ClockSelection, Spi2ClockSelection, Spi3ClockSelection,
             OspiClockSelection, SdmmcClockSelection, RTCClockSelection, CecClockSelection, TimPresSelection,
             CkperClockSelection;
} RCC_PeriphCLKInitTypeDef;
#define RCC_OSCILLATORTYPE_NONE  0x00000000U
#define RCC_OSCILLATORTYPE_HSE   0x00000001U
#define RCC_OSCILLATORTYPE_HSI   0x00000002U
#define RCC_OSCILLATORTYPE_LSE   0x00000004U
#define RCC_OSCILLATORTYPE_LSI   0x00000008U
#define RCC_OSCILLATORTYPE_CSI   0x00000010U
#define RCC_OSCILLATORTYPE_HSI48 0x00000020U
#define RCC_HSE_OFF            0x00000000U
#define RCC_HSE_ON             0x00010000U
#define RCC_HSE_BYPASS         0x00050000U
#define RCC_HSE_BYPASS_DIGITAL 0x00150000U
#define RCC_HSI_OFF    0x00000000U
#define RCC_HSI_ON     0x00000001U
#define RCC_HSI_DIV1   0x00000000U    /* HSIDiv = HSIDIV (RCC_CR bit 4:3) */
#define RCC_HSI_DIV2   0x00000008U
#define RCC_HSI_DIV4   0x00000010U
#define RCC_HSI_DIV8   0x00000018U
#define RCC_CSI_OFF    0x00000000U
#define RCC_CSI_ON     0x00000100U
#define RCC_LSE_OFF    0x00U
#define RCC_LSE_ON     0x01U
#define RCC_LSE_BYPASS 0x05U
#define RCC_LSI_OFF    0x00U
#define RCC_LSI_ON     0x01U
#define RCC_HSI48_OFF  0x00000000U
#define RCC_HSI48_ON   0x00001000U
#define RCC_HSICALIBRATION_DEFAULT 0x40U
#define RCC_CSICALIBRATION_DEFAULT 0x20U
#define RCC_PLL_NONE 0x00U
#define RCC_PLL_OFF  0x01U
#define RCC_PLL_ON   0x02U
#define RCC_PLL1_SOURCE_NONE 0x00000000U   /* PLL1SRC (RCC_PLL1CFGR bit 1:0) */
#define RCC_PLL1_SOURCE_HSI  0x00000001U
#define RCC_PLL1_SOURCE_CSI  0x00000002U
#define RCC_PLL1_SOURCE_HSE  0x00000003U
#define RCC_PLLSOURCE_NONE   RCC_PLL1_SOURCE_NONE
#define RCC_PLLSOURCE_HSI    RCC_PLL1_SOURCE_HSI
#define RCC_PLLSOURCE_CSI    RCC_PLL1_SOURCE_CSI
#define RCC_PLLSOURCE_HSE    RCC_PLL1_SOURCE_HSE
#define RCC_PLL2_SOURCE_NONE 0x00000000U
#define RCC_PLL2_SOURCE_HSI  0x00000001U
#define RCC_PLL2_SOURCE_CSI  0x00000002U
#define RCC_PLL2_SOURCE_HSE  0x00000003U
#define RCC_PLL1_VCIRANGE_0 0x00000000U   /* 1-2 MHz */
#define RCC_PLL1_VCIRANGE_1 0x00000004U   /* 2-4 MHz */
#define RCC_PLL1_VCIRANGE_2 0x00000008U   /* 4-8 MHz */
#define RCC_PLL1_VCIRANGE_3 0x0000000CU   /* 8-16 MHz */
#define RCC_PLL1_VCORANGE_WIDE   0x00000000U
#define RCC_PLL1_VCORANGE_MEDIUM 0x00000020U
#define RCC_PLL2_VCIRANGE_0 0x00000000U
#define RCC_PLL2_VCIRANGE_1 0x00000004U
#define RCC_PLL2_VCIRANGE_2 0x00000008U
#define RCC_PLL2_VCIRANGE_3 0x0000000CU
#define RCC_PLL2_VCORANGE_WIDE   0x00000000U
#define RCC_PLL2_VCORANGE_MEDIUM 0x00000020U
#define RCC_PLL2_DIVP 0x00010000U
#define RCC_PLL2_DIVQ 0x00020000U
#define RCC_PLL2_DIVR 0x00040000U
#define RCC_PLL1_DIVP 0x00010000U
#define RCC_PLL1_DIVQ 0x00020000U
#define RCC_PLL1_DIVR 0x00040000U
#define RCC_CLOCKTYPE_SYSCLK 0x00000001U
#define RCC_CLOCKTYPE_HCLK   0x00000002U
#define RCC_CLOCKTYPE_PCLK1  0x00000004U
#define RCC_CLOCKTYPE_PCLK2  0x00000008U
#define RCC_CLOCKTYPE_PCLK3  0x00000010U
#define RCC_SYSCLKSOURCE_HSI    0x00000000U
#define RCC_SYSCLKSOURCE_CSI    0x00000001U
#define RCC_SYSCLKSOURCE_HSE    0x00000002U
#define RCC_SYSCLKSOURCE_PLLCLK 0x00000003U
#define RCC_SYSCLK_DIV1   0x00000000U   /* HPRE (bit 3:0) */
#define RCC_SYSCLK_DIV2   0x00000008U
#define RCC_SYSCLK_DIV4   0x00000009U
#define RCC_SYSCLK_DIV8   0x0000000AU
#define RCC_SYSCLK_DIV16  0x0000000BU
#define RCC_SYSCLK_DIV64  0x0000000CU
#define RCC_SYSCLK_DIV128 0x0000000DU
#define RCC_SYSCLK_DIV256 0x0000000EU
#define RCC_SYSCLK_DIV512 0x0000000FU
#define RCC_HCLK_DIV1  0x00000000U      /* PPRE1 (bit 6:4); PPRE2/3 cùng mã, HAL dịch khi ghi */
#define RCC_HCLK_DIV2  0x00000040U
#define RCC_HCLK_DIV4  0x00000050U
#define RCC_HCLK_DIV8  0x00000060U
#define RCC_HCLK_DIV16 0x00000070U
#define RCC_PERIPHCLK_USART1  0x00000001ULL
#define RCC_PERIPHCLK_USART2  0x00000002ULL
#define RCC_PERIPHCLK_USART3  0x00000004ULL
#define RCC_PERIPHCLK_LPUART1 0x00000800ULL
#define RCC_PERIPHCLK_I2C1    0x00001000ULL
#define RCC_PERIPHCLK_I2C2    0x00002000ULL
#define RCC_PERIPHCLK_I2C3    0x00004000ULL
#define RCC_PERIPHCLK_ADCDAC  0x00400000ULL
#define RCC_PERIPHCLK_FDCAN   0x02000000ULL
#define RCC_PERIPHCLK_USB     0x04000000ULL
#define RCC_PERIPHCLK_RTC     0x08000000ULL
#define RCC_PERIPHCLK_CKPER   0x40000000ULL
#define RCC_USART1CLKSOURCE_PCLK2  0x00000000U
#define RCC_USART2CLKSOURCE_PCLK1  0x00000000U
#define RCC_USART3CLKSOURCE_PCLK1  0x00000000U
#define RCC_LPUART1CLKSOURCE_PCLK3 0x00000000U
#define RCC_I2C1CLKSOURCE_PCLK1    0x00000000U
#define RCC_I2C2CLKSOURCE_PCLK1    0x00000000U
#define RCC_I2C3CLKSOURCE_PCLK3    0x00000000U
#define RCC_ADCDACCLKSOURCE_HCLK   0x00000000U
#define RCC_ADCDACCLKSOURCE_SYSCLK 0x00100000U
#define RCC_ADCDACCLKSOURCE_PLL2R  0x00200000U
#define RCC_ADCDACCLKSOURCE_HSE    0x00300000U
#define RCC_ADCDACCLKSOURCE_HSI    0x00400000U
#define RCC_ADCDACCLKSOURCE_CSI    0x00500000U
#define RCC_USBCLKSOURCE_HSI48     0x00300000U
#define RCC_RTCCLKSOURCE_LSE       0x00000100U
#define RCC_RTCCLKSOURCE_LSI       0x00000200U
/* FDCANSEL (RCC_CCIPR5 bit 9:8): 00 hse_ck (reset), 01 pll1_q_ck, 10 pll2_q_ck (RM0481; 41.10) */
#define RCC_FDCANCLKSOURCE_HSE   0x00000000U
#define RCC_FDCANCLKSOURCE_PLL1Q 0x00000100U
#define RCC_FDCANCLKSOURCE_PLL2Q 0x00000200U
#define RCC_LSEDRIVE_LOW 0x00000000U
#define RCC_MCODIV_1 0x00000000U
extern uint32_t vhal_stm32_fdcan_clksel;     /* nguồn clock nhân FDCAN (RCC_FDCANCLKSOURCE_*) */
extern uint32_t vhal_stm32_pllq_hz;          /* pll1_q_ck (0 = PLL1 chưa chạy hoặc DIVQ tắt) */
extern uint32_t vhal_stm32_pll2q_hz;         /* pll2_q_ck */
extern uint32_t vhal_stm32_hse_on;           /* HSE đã bật (HAL_RCC_OscConfig) */
#define __HAL_RCC_FDCAN_CONFIG(x)  ((void)(vhal_stm32_fdcan_clksel = (x)))
#define __HAL_RCC_PLL1_CLKOUT_ENABLE(x) ((void)(x))
#define __HAL_RCC_PLL2_CLKOUT_ENABLE(x) ((void)(x))
#define __HAL_RCC_SYSCFG_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_SBS_CLK_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOF_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOG_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOD_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOE_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOF_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOG_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM12_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM13_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM14_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM15_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM16_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM17_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_USART3_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC_CLK_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC_CLK_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM4_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM5_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPDMA1_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPDMA2_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_BKPRAM_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_ICACHE_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_ADCDAC_CONFIG(x)     ((void)(x))
#define __HAL_RCC_LSEDRIVE_CONFIG(x)   ((void)(x))
/* PWR: VOS (H563: VOS0 = 250 MHz, VOS1 = 200, VOS2 = 150, VOS3 = 100 MHz); reset VOS3 */
#define PWR_LDO_SUPPLY                 0x00000002U
#define PWR_SMPS_SUPPLY                0x00000001U
#define PWR_EXTERNAL_SOURCE_SUPPLY     0x00000004U
#define PWR_REGULATOR_VOLTAGE_SCALE0   0x00000030U
#define PWR_REGULATOR_VOLTAGE_SCALE1   0x00000020U
#define PWR_REGULATOR_VOLTAGE_SCALE2   0x00000010U
#define PWR_REGULATOR_VOLTAGE_SCALE3   0x00000000U
#define PWR_FLAG_VOSRDY                0x00000006U
#define PWR_FLAG_ACTVOSRDY             0x00000005U
void vhal_stm32_set_vos(uint32_t scale);
#undef __HAL_PWR_VOLTAGESCALING_CONFIG
#define __HAL_PWR_VOLTAGESCALING_CONFIG(x) vhal_stm32_set_vos(x)
#define __HAL_PWR_GET_FLAG(x)          ((void)(x), 1U)
#define __HAL_RCC_GET_FLAG(x)          ((void)(x), 1U)
#define FLASH_PROGRAMMING_DELAY_0      0x00000000U
#define FLASH_PROGRAMMING_DELAY_1      0x00000010U
#define FLASH_PROGRAMMING_DELAY_2      0x00000020U
#define __HAL_FLASH_SET_PROGRAM_DELAY(x) ((void)(x))
HAL_StatusTypeDef HAL_PWREx_ConfigSupply(uint32_t SupplySource);
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling);
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *PeriphClkInit);
uint32_t HAL_RCC_GetPCLK3Freq(void);
void HAL_PWR_EnableBkUpAccess(void);
void HAL_PWR_DisableBkUpAccess(void);
/* ICACHE / DCACHE (41.4, 41.9): chỉ API, không mô phỏng thời gian */
#define ICACHE_1WAY  0x00000000U
#define ICACHE_2WAYS 0x00000004U
HAL_StatusTypeDef HAL_ICACHE_Enable(void);
HAL_StatusTypeDef HAL_ICACHE_Disable(void);
HAL_StatusTypeDef HAL_ICACHE_ConfigAssociativityMode(uint32_t AssociativityMode);
HAL_StatusTypeDef HAL_ICACHE_Invalidate(void);
#elif defined(VHAL_STM32L4)
/* ---- RCC của STM32L4: MSI (mặc định 4 MHz), HSI16, HSE; SYSCLK từ PLL qua PLLR ---- */
typedef struct { uint32_t PLLState, PLLSource, PLLM, PLLN, PLLP, PLLQ, PLLR; } RCC_PLLInitTypeDef;
typedef struct {
    uint32_t OscillatorType, HSEState, LSEState, HSIState, HSICalibrationValue, LSIState,
             MSIState, MSICalibrationValue, MSIClockRange, HSI48State;
#if defined(VHAL_STM32G0)
    uint32_t HSIDiv;                 /* G0: HSISYS = HSI16 / HSIDiv */
#endif
    RCC_PLLInitTypeDef PLL;
} RCC_OscInitTypeDef;
typedef struct { uint32_t ClockType, SYSCLKSource, AHBCLKDivider, APB1CLKDivider, APB2CLKDivider; } RCC_ClkInitTypeDef;
typedef struct { uint32_t PLLSAI1Source, PLLSAI1M, PLLSAI1N, PLLSAI1P, PLLSAI1Q, PLLSAI1R, PLLSAI1ClockOut; } RCC_PLLSAI1InitTypeDef;
typedef struct { uint32_t PLLSAI2Source, PLLSAI2M, PLLSAI2N, PLLSAI2P, PLLSAI2R, PLLSAI2ClockOut; } RCC_PLLSAI2InitTypeDef;
typedef struct {
    uint32_t PeriphClockSelection;
    RCC_PLLSAI1InitTypeDef PLLSAI1;
    RCC_PLLSAI2InitTypeDef PLLSAI2;
    uint32_t Usart1ClockSelection, Usart2ClockSelection, Usart3ClockSelection, Uart4ClockSelection,
             Uart5ClockSelection, Lpuart1ClockSelection, I2c1ClockSelection, I2c2ClockSelection,
             I2c3ClockSelection, Lptim1ClockSelection, Lptim2ClockSelection, Sai1ClockSelection,
             Sai2ClockSelection, UsbClockSelection, Sdmmc1ClockSelection, RngClockSelection, AdcClockSelection,
             Swpmi1ClockSelection, Dfsdm1ClockSelection, RTCClockSelection;
#if defined(VHAL_STM32G)
    uint32_t Usart4ClockSelection, Adc12ClockSelection, Adc345ClockSelection, FdcanClockSelection,
             I2c4ClockSelection, Tim1ClockSelection, Tim15ClockSelection, I2s1ClockSelection, CecClockSelection,
             QspiClockSelection;
#endif
} RCC_PeriphCLKInitTypeDef;
#define RCC_OSCILLATORTYPE_NONE  0x00000000U
#define RCC_OSCILLATORTYPE_HSE   0x00000001U
#define RCC_OSCILLATORTYPE_HSI   0x00000002U
#define RCC_OSCILLATORTYPE_LSE   0x00000004U
#define RCC_OSCILLATORTYPE_LSI   0x00000008U
#define RCC_OSCILLATORTYPE_MSI   0x00000010U
#define RCC_OSCILLATORTYPE_HSI48 0x00000020U
#define RCC_HSE_OFF    0x00000000U
#define RCC_HSE_ON     0x00010000U
#define RCC_HSE_BYPASS 0x00050000U
#define RCC_HSI_OFF    0x00000000U
#define RCC_HSI_ON     0x00000100U
#define RCC_LSE_OFF    0x00U
#define RCC_LSE_ON     0x01U
#define RCC_LSE_BYPASS 0x05U
#define RCC_LSI_OFF    0x00U
#define RCC_LSI_ON     0x01U
#define RCC_MSI_OFF    0x00000000U
#define RCC_MSI_ON     0x00000001U
#define RCC_HSI48_OFF  0x00000000U
#define RCC_HSI48_ON   0x00000001U
#define RCC_HSICALIBRATION_DEFAULT 0x10U
#define RCC_MSICALIBRATION_DEFAULT 0x00U
#define RCC_MSIRANGE_0  0x00000000U   /* 100 kHz */
#define RCC_MSIRANGE_1  0x00000010U
#define RCC_MSIRANGE_2  0x00000020U
#define RCC_MSIRANGE_3  0x00000030U
#define RCC_MSIRANGE_4  0x00000040U
#define RCC_MSIRANGE_5  0x00000050U
#define RCC_MSIRANGE_6  0x00000060U   /* 4 MHz (mặc định) */
#define RCC_MSIRANGE_7  0x00000070U
#define RCC_MSIRANGE_8  0x00000080U
#define RCC_MSIRANGE_9  0x00000090U
#define RCC_MSIRANGE_10 0x000000A0U
#define RCC_MSIRANGE_11 0x000000B0U   /* 48 MHz */
#define RCC_PLL_NONE 0x00U
#define RCC_PLL_OFF  0x01U
#define RCC_PLL_ON   0x02U
#define RCC_PLLSOURCE_NONE 0x00000000U
#define RCC_PLLSOURCE_MSI  0x00000001U
#define RCC_PLLSOURCE_HSI  0x00000002U
#define RCC_PLLSOURCE_HSE  0x00000003U
#define RCC_PLLM_DIV1 1U
#define RCC_PLLM_DIV2 2U
#define RCC_PLLM_DIV3 3U
#define RCC_PLLM_DIV4 4U
#define RCC_PLLM_DIV5 5U
#define RCC_PLLM_DIV6 6U
#define RCC_PLLM_DIV7 7U
#define RCC_PLLM_DIV8 8U
#define RCC_PLLP_DIV7  7U
#define RCC_PLLP_DIV17 17U
#if defined(VHAL_STM32G)
/* G0/G4: PLLP chia 2..32 (G4 2..31), PLLQ/PLLR 2..8; PLLM tới 8 (G0) / 16 (G4). Shim dùng số chia trực tiếp. */
#define RCC_PLLP_DIV2  2U
#define RCC_PLLP_DIV3  3U
#define RCC_PLLP_DIV4  4U
#define RCC_PLLP_DIV5  5U
#define RCC_PLLP_DIV6  6U
#define RCC_PLLP_DIV8  8U
#define RCC_PLLP_DIV16 16U
#define RCC_PLLP_DIV31 31U
#define RCC_PLLP_DIV32 32U
#define RCC_PLLQ_DIV3 3U
#define RCC_PLLQ_DIV5 5U
#define RCC_PLLQ_DIV7 7U
#define RCC_PLLR_DIV3 3U
#define RCC_PLLR_DIV5 5U
#define RCC_PLLR_DIV7 7U
#define RCC_PLLM_DIV9  9U
#define RCC_PLLM_DIV10 10U
#define RCC_PLLM_DIV11 11U
#define RCC_PLLM_DIV12 12U
#define RCC_PLLM_DIV13 13U
#define RCC_PLLM_DIV14 14U
#define RCC_PLLM_DIV15 15U
#define RCC_PLLM_DIV16 16U
#define RCC_PLLQ_DIV2_G 2U
#endif
#if defined(VHAL_STM32G0)
#define RCC_HSI_DIV1   0x00000000U
#define RCC_HSI_DIV2   0x00000800U
#define RCC_HSI_DIV4   0x00001000U
#define RCC_HSI_DIV8   0x00001800U
#define RCC_HSI_DIV16  0x00002000U
#define RCC_HSI_DIV32  0x00002800U
#define RCC_HSI_DIV64  0x00003000U
#define RCC_HSI_DIV128 0x00003800U
#define RCC_SYSCLKSOURCE_LSI    0x00000004U
#define RCC_SYSCLKSOURCE_LSE    0x00000005U
#define SYSCFG_CFGR1_UCPD1_STROBE (1UL << 9)
#define SYSCFG_CFGR1_UCPD2_STROBE (1UL << 10)
void HAL_SYSCFG_StrobeDBattpinsConfig(uint32_t ConfigDeadBattery);
#endif
#define RCC_PLLQ_DIV2 2U
#define RCC_PLLQ_DIV4 4U
#define RCC_PLLQ_DIV6 6U
#define RCC_PLLQ_DIV8 8U
#define RCC_PLLR_DIV2 2U
#define RCC_PLLR_DIV4 4U
#define RCC_PLLR_DIV6 6U
#define RCC_PLLR_DIV8 8U
#define RCC_CLOCKTYPE_SYSCLK 0x00000001U
#define RCC_CLOCKTYPE_HCLK   0x00000002U
#define RCC_CLOCKTYPE_PCLK1  0x00000004U
#define RCC_CLOCKTYPE_PCLK2  0x00000008U
#define RCC_SYSCLKSOURCE_MSI    0x00000000U
#define RCC_SYSCLKSOURCE_HSI    0x00000001U
#define RCC_SYSCLKSOURCE_HSE    0x00000002U
#define RCC_SYSCLKSOURCE_PLLCLK 0x00000003U
#define RCC_SYSCLK_DIV1   0x00000000U
#define RCC_SYSCLK_DIV2   0x00000080U
#define RCC_SYSCLK_DIV4   0x00000090U
#define RCC_SYSCLK_DIV8   0x000000A0U
#define RCC_SYSCLK_DIV16  0x000000B0U
#define RCC_SYSCLK_DIV64  0x000000C0U
#define RCC_SYSCLK_DIV128 0x000000D0U
#define RCC_SYSCLK_DIV256 0x000000E0U
#define RCC_SYSCLK_DIV512 0x000000F0U
#define RCC_HCLK_DIV1  0x00000000U    /* PPRE ở bit 10:8 (F4: 12:10) */
#define RCC_HCLK_DIV2  0x00000400U
#define RCC_HCLK_DIV4  0x00000500U
#define RCC_HCLK_DIV8  0x00000600U
#define RCC_HCLK_DIV16 0x00000700U
#define RCC_PERIPHCLK_USART1  0x00000001U
#define RCC_PERIPHCLK_USART2  0x00000002U
#define RCC_PERIPHCLK_USART3  0x00000004U
#define RCC_PERIPHCLK_UART4   0x00000008U
#define RCC_PERIPHCLK_UART5   0x00000010U
#define RCC_PERIPHCLK_LPUART1 0x00000020U
#define RCC_PERIPHCLK_I2C1    0x00000040U
#define RCC_PERIPHCLK_I2C2    0x00000080U
#define RCC_PERIPHCLK_I2C3    0x00000100U
#define RCC_PERIPHCLK_LPTIM1  0x00000200U
#define RCC_PERIPHCLK_LPTIM2  0x00000400U
#define RCC_PERIPHCLK_SAI1    0x00000800U
#define RCC_PERIPHCLK_SAI2    0x00001000U
#define RCC_PERIPHCLK_USB     0x00002000U
#define RCC_PERIPHCLK_ADC     0x00004000U
#define RCC_PERIPHCLK_SWPMI1  0x00008000U
#define RCC_PERIPHCLK_DFSDM1  0x00010000U
#define RCC_PERIPHCLK_RTC     0x00020000U
#define RCC_PERIPHCLK_RNG     0x00040000U
#define RCC_PERIPHCLK_SDMMC1  0x00080000U
#define RCC_USART1CLKSOURCE_PCLK2  0x00000000U
#define RCC_USART1CLKSOURCE_SYSCLK 0x00000001U
#define RCC_USART1CLKSOURCE_HSI    0x00000002U
#define RCC_USART1CLKSOURCE_LSE    0x00000003U
#define RCC_USART2CLKSOURCE_PCLK1  0x00000000U
#define RCC_USART2CLKSOURCE_SYSCLK 0x00000004U
#define RCC_USART2CLKSOURCE_HSI    0x00000008U
#define RCC_USART3CLKSOURCE_PCLK1  0x00000000U
#define RCC_UART4CLKSOURCE_PCLK1   0x00000000U
#define RCC_UART5CLKSOURCE_PCLK1   0x00000000U
#define RCC_LPUART1CLKSOURCE_PCLK1 0x00000000U
#define RCC_I2C1CLKSOURCE_PCLK1    0x00000000U
#define RCC_I2C1CLKSOURCE_SYSCLK   0x00001000U
#define RCC_I2C1CLKSOURCE_HSI      0x00002000U
#define RCC_I2C2CLKSOURCE_PCLK1    0x00000000U
#define RCC_I2C3CLKSOURCE_PCLK1    0x00000000U
#define RCC_ADCCLKSOURCE_NONE      0x00000000U
#define RCC_ADCCLKSOURCE_PLLSAI1   0x10000000U
#define RCC_ADCCLKSOURCE_PLLSAI2   0x20000000U
#define RCC_ADCCLKSOURCE_SYSCLK    0x30000000U
#define RCC_RTCCLKSOURCE_LSE       0x00000100U
#define RCC_RTCCLKSOURCE_LSI       0x00000200U
#define RCC_PLLSAI1_SAI1CLK  0x00010000U
#define RCC_PLLSAI1_48M2CLK  0x00100000U
#define RCC_PLLSAI1_ADC1CLK  0x01000000U
#define RCC_LSEDRIVE_LOW        0x00000000U
#define RCC_LSEDRIVE_MEDIUMLOW  0x00000008U
#define RCC_LSEDRIVE_MEDIUMHIGH 0x00000010U
#define RCC_LSEDRIVE_HIGH       0x00000018U
#define PWR_REGULATOR_VOLTAGE_SCALE1 0x00000200U
#define PWR_REGULATOR_VOLTAGE_SCALE2 0x00000400U
#if defined(VHAL_STM32G)
#define PWR_REGULATOR_VOLTAGE_SCALE1_BOOST 0x00000000U   /* G4: > 150 MHz cần boost (RM0440 6.1.5) */
#define RCC_PERIPHCLK_USART4  0x00100000U
#define RCC_PERIPHCLK_ADC12   0x00200000U
#define RCC_PERIPHCLK_ADC345  0x00400000U
#define RCC_PERIPHCLK_FDCAN   0x00800000U
#define RCC_PERIPHCLK_TIM1    0x01000000U
#define RCC_ADC12CLKSOURCE_NONE   0x00000000U
#define RCC_ADC12CLKSOURCE_PLL    0x10000000U
#define RCC_ADC12CLKSOURCE_SYSCLK 0x20000000U
#define RCC_ADC345CLKSOURCE_SYSCLK 0x80000000U
#define RCC_ADCCLKSOURCE_PLLADC   0x10000000U
#define RCC_ADCCLKSOURCE_HSI      0x20000000U
#define RCC_FDCANCLKSOURCE_HSE    0x00000000U
#define RCC_FDCANCLKSOURCE_PLL    0x01000000U
#define RCC_FDCANCLKSOURCE_PCLK1  0x02000000U
#define RCC_USART4CLKSOURCE_PCLK1 0x00000000U
#define RCC_LPUART1CLKSOURCE_SYSCLK 0x00000400U
#define RCC_LPUART1CLKSOURCE_HSI    0x00000800U
#define RCC_TIM1CLKSOURCE_PCLK1   0x00000000U
#define __HAL_RCC_ADC12_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC12_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC345_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_FDCAN_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART4_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM14_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM20_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_CRC_CLK_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC12_CONFIG(x)  ((void)(x))
#define __HAL_RCC_ADC_CONFIG(x)    ((void)(x))
extern uint32_t vhal_stm32_fdcan_clksel;     /* M5: nguồn clock nhân FDCAN (RCC_FDCANCLKSOURCE_*) */
extern uint32_t vhal_stm32_pllq_hz;
#define __HAL_RCC_FDCAN_CONFIG(x)  ((void)(vhal_stm32_fdcan_clksel = (x)))
void HAL_PWREx_DisableUCPDDeadBattery(void);
#endif
#define __HAL_RCC_LSEDRIVE_CONFIG(x) ((void)(x))
#define __HAL_RCC_GPIOF_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOG_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOD_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_GPIOE_CLK_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_ENABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM15_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM16_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM17_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_LPUART1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC_CLK_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC_CLK_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_RCC_USART1_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM1_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM4_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM5_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM6_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_TIM7_CLK_DISABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_DMAMUX1_CLK_ENABLE() __VHAL_NOP_MACRO()
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *PeriphClkInit);
void HAL_RCCEx_EnableMSIPLLMode(void);
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling);
void HAL_PWR_EnableBkUpAccess(void);
void HAL_PWR_DisableBkUpAccess(void);
#elif defined(VHAL_STM32F1)
/* ---- RCC của STM32F1: HSI 8 MHz, HSE 8 MHz (thạch anh Blue Pill); PLL = (HSE / prediv | HSI / 2) × PLLMUL ---- */
typedef struct { uint32_t PLLState, PLLSource, PLLMUL; } RCC_PLLInitTypeDef;
typedef struct {
    uint32_t OscillatorType, HSEState, HSEPredivValue, LSEState, HSIState, HSICalibrationValue, LSIState;
    RCC_PLLInitTypeDef PLL;
} RCC_OscInitTypeDef;
typedef struct { uint32_t ClockType, SYSCLKSource, AHBCLKDivider, APB1CLKDivider, APB2CLKDivider; } RCC_ClkInitTypeDef;
typedef struct { uint32_t PeriphClockSelection, RTCClockSelection, AdcClockSelection, UsbClockSelection; } RCC_PeriphCLKInitTypeDef;
#define RCC_OSCILLATORTYPE_NONE 0x00000000U
#define RCC_OSCILLATORTYPE_HSE  0x00000001U
#define RCC_OSCILLATORTYPE_HSI  0x00000002U
#define RCC_OSCILLATORTYPE_LSE  0x00000004U
#define RCC_OSCILLATORTYPE_LSI  0x00000008U
#define RCC_HSE_OFF    0x00000000U
#define RCC_HSE_ON     0x00010000U
#define RCC_HSE_BYPASS 0x00050000U
#define RCC_HSE_PREDIV_DIV1 0x00000000U
#define RCC_HSE_PREDIV_DIV2 0x00020000U
#define RCC_HSI_OFF    0x00U
#define RCC_HSI_ON     0x01U
#define RCC_LSE_OFF    0x00U
#define RCC_LSE_ON     0x01U
#define RCC_LSE_BYPASS 0x05U
#define RCC_LSI_OFF    0x00U
#define RCC_LSI_ON     0x01U
#define RCC_HSICALIBRATION_DEFAULT 0x10U
#define RCC_PLL_NONE 0x00U
#define RCC_PLL_OFF  0x01U
#define RCC_PLL_ON   0x02U
#define RCC_PLLSOURCE_HSI_DIV2 0x00000000U
#define RCC_PLLSOURCE_HSE      0x00010000U
#define RCC_PLL_MUL2  0x00000000U
#define RCC_PLL_MUL3  0x00040000U
#define RCC_PLL_MUL4  0x00080000U
#define RCC_PLL_MUL5  0x000C0000U
#define RCC_PLL_MUL6  0x00100000U
#define RCC_PLL_MUL7  0x00140000U
#define RCC_PLL_MUL8  0x00180000U
#define RCC_PLL_MUL9  0x001C0000U
#define RCC_PLL_MUL10 0x00200000U
#define RCC_PLL_MUL11 0x00240000U
#define RCC_PLL_MUL12 0x00280000U
#define RCC_PLL_MUL13 0x002C0000U
#define RCC_PLL_MUL14 0x00300000U
#define RCC_PLL_MUL15 0x00340000U
#define RCC_PLL_MUL16 0x00380000U
#define RCC_CLOCKTYPE_SYSCLK 0x00000001U
#define RCC_CLOCKTYPE_HCLK   0x00000002U
#define RCC_CLOCKTYPE_PCLK1  0x00000004U
#define RCC_CLOCKTYPE_PCLK2  0x00000008U
#define RCC_SYSCLKSOURCE_HSI    0x00000000U
#define RCC_SYSCLKSOURCE_HSE    0x00000001U
#define RCC_SYSCLKSOURCE_PLLCLK 0x00000002U
#define RCC_SYSCLK_DIV1   0x00000000U
#define RCC_SYSCLK_DIV2   0x00000080U
#define RCC_SYSCLK_DIV4   0x00000090U
#define RCC_SYSCLK_DIV8   0x000000A0U
#define RCC_SYSCLK_DIV16  0x000000B0U
#define RCC_SYSCLK_DIV64  0x000000C0U
#define RCC_SYSCLK_DIV128 0x000000D0U
#define RCC_SYSCLK_DIV256 0x000000E0U
#define RCC_SYSCLK_DIV512 0x000000F0U
#define RCC_HCLK_DIV1  0x00000000U          /* PPRE ở bit 10:8 như L4 */
#define RCC_HCLK_DIV2  0x00000400U
#define RCC_HCLK_DIV4  0x00000500U
#define RCC_HCLK_DIV8  0x00000600U
#define RCC_HCLK_DIV16 0x00000700U
#define RCC_PERIPHCLK_RTC 0x00000001U
#define RCC_PERIPHCLK_ADC 0x00000002U
#define RCC_PERIPHCLK_USB 0x00000010U
#define RCC_ADCPCLK2_DIV2 0x00000000U
#define RCC_ADCPCLK2_DIV4 0x00004000U
#define RCC_ADCPCLK2_DIV6 0x00008000U
#define RCC_ADCPCLK2_DIV8 0x0000C000U
#define RCC_USBCLKSOURCE_PLL      0x00400000U
#define RCC_USBCLKSOURCE_PLL_DIV1_5 0x00000000U
#define RCC_RTCCLKSOURCE_NO_CLK   0x00000000U
#define RCC_RTCCLKSOURCE_LSE      0x00000100U
#define RCC_RTCCLKSOURCE_LSI      0x00000200U
#define RCC_RTCCLKSOURCE_HSE_DIV128 0x00000300U
#define __HAL_RCC_AFIO_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_AFIO_CLK_DISABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_ADC2_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_I2C2_CLK_ENABLE()  __VHAL_NOP_MACRO()
#define __HAL_RCC_USART3_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_BKP_CLK_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_RCC_USB_CLK_ENABLE()   __VHAL_NOP_MACRO()
/* AFIO remap: shim tìm kênh timer theo chân (không theo số AF) nên các lệnh remap chỉ là NOP */
#define __HAL_AFIO_REMAP_SWJ_ENABLE()      __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_SWJ_NONJTRST()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_SWJ_NOJTAG()      __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_SWJ_DISABLE()     __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_I2C1_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_I2C1_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_USART1_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_USART1_DISABLE()  __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_USART2_ENABLE()   __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_USART3_PARTIAL()  __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM1_PARTIAL()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM2_PARTIAL_1()  __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM2_PARTIAL_2()  __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM2_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM2_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM3_PARTIAL()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM3_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM3_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM4_ENABLE()     __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_TIM4_DISABLE()    __VHAL_NOP_MACRO()
#define __HAL_AFIO_REMAP_PD01_ENABLE()     __VHAL_NOP_MACRO()
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *PeriphClkInit);
#else
typedef struct { uint32_t PLLState, PLLSource, PLLM, PLLN, PLLP, PLLQ, PLLR; } RCC_PLLInitTypeDef;
typedef struct {
    uint32_t OscillatorType, HSEState, LSEState, HSIState, HSICalibrationValue, LSIState;
    RCC_PLLInitTypeDef PLL;
} RCC_OscInitTypeDef;
typedef struct { uint32_t ClockType, SYSCLKSource, AHBCLKDivider, APB1CLKDivider, APB2CLKDivider; } RCC_ClkInitTypeDef;

#define RCC_OSCILLATORTYPE_NONE 0x00000000U
#define RCC_OSCILLATORTYPE_HSE  0x00000001U
#define RCC_OSCILLATORTYPE_HSI  0x00000002U
#define RCC_OSCILLATORTYPE_LSE  0x00000004U
#define RCC_OSCILLATORTYPE_LSI  0x00000008U
#define RCC_HSE_OFF    0x00000000U
#define RCC_HSE_ON     0x00010000U
#define RCC_HSE_BYPASS 0x00050000U
#define RCC_HSI_OFF    0x00U
#define RCC_HSI_ON     0x01U
#define RCC_LSE_OFF    0x00U
#define RCC_LSE_ON     0x01U
#define RCC_LSE_BYPASS 0x05U
#define RCC_LSI_OFF    0x00U
#define RCC_LSI_ON     0x01U
#define RCC_HSICALIBRATION_DEFAULT 0x10U
#define RCC_PLL_NONE 0x00U
#define RCC_PLL_OFF  0x01U
#define RCC_PLL_ON   0x02U
#define RCC_PLLSOURCE_HSI 0x00000000U
#define RCC_PLLSOURCE_HSE 0x00400000U
#define RCC_PLLP_DIV2 0x00000002U
#define RCC_PLLP_DIV4 0x00000004U
#define RCC_PLLP_DIV6 0x00000006U
#define RCC_PLLP_DIV8 0x00000008U
#define RCC_CLOCKTYPE_SYSCLK 0x00000001U
#define RCC_CLOCKTYPE_HCLK   0x00000002U
#define RCC_CLOCKTYPE_PCLK1  0x00000004U
#define RCC_CLOCKTYPE_PCLK2  0x00000008U
#define RCC_SYSCLKSOURCE_HSI    0x00000000U
#define RCC_SYSCLKSOURCE_HSE    0x00000001U
#define RCC_SYSCLKSOURCE_PLLCLK 0x00000002U
#define RCC_SYSCLKSOURCE_PLLRCLK 0x00000003U
#define RCC_SYSCLK_DIV1   0x00000000U
#define RCC_SYSCLK_DIV2   0x00000080U
#define RCC_SYSCLK_DIV4   0x00000090U
#define RCC_SYSCLK_DIV8   0x000000A0U
#define RCC_SYSCLK_DIV16  0x000000B0U
#define RCC_SYSCLK_DIV64  0x000000C0U
#define RCC_SYSCLK_DIV128 0x000000D0U
#define RCC_SYSCLK_DIV256 0x000000E0U
#define RCC_SYSCLK_DIV512 0x000000F0U
#define RCC_HCLK_DIV1  0x00000000U
#define RCC_HCLK_DIV2  0x00001000U
#define RCC_HCLK_DIV4  0x00001400U
#define RCC_HCLK_DIV8  0x00001800U
#define RCC_HCLK_DIV16 0x00001C00U
#endif /* RCC F4 / L4 / F1 */
#define FLASH_LATENCY_0 0x00000000U
#define FLASH_LATENCY_1 0x00000001U
#define FLASH_LATENCY_2 0x00000002U
#define FLASH_LATENCY_3 0x00000003U
#define FLASH_LATENCY_4 0x00000004U
#define FLASH_LATENCY_5 0x00000005U
#define FLASH_LATENCY_6 0x00000006U
#define FLASH_LATENCY_7 0x00000007U

HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *RCC_OscInitStruct);
HAL_StatusTypeDef HAL_RCC_ClockConfig(RCC_ClkInitTypeDef *RCC_ClkInitStruct, uint32_t FLatency);
uint32_t HAL_RCC_GetSysClockFreq(void);
uint32_t HAL_RCC_GetHCLKFreq(void);
uint32_t HAL_RCC_GetPCLK1Freq(void);
uint32_t HAL_RCC_GetPCLK2Freq(void);
HAL_StatusTypeDef HAL_PWREx_EnableOverDrive(void);

/* ---- GPIO --------------------------------------------------------------- */
#define GPIO_PIN_0   ((uint16_t)0x0001)
#define GPIO_PIN_1   ((uint16_t)0x0002)
#define GPIO_PIN_2   ((uint16_t)0x0004)
#define GPIO_PIN_3   ((uint16_t)0x0008)
#define GPIO_PIN_4   ((uint16_t)0x0010)
#define GPIO_PIN_5   ((uint16_t)0x0020)
#define GPIO_PIN_6   ((uint16_t)0x0040)
#define GPIO_PIN_7   ((uint16_t)0x0080)
#define GPIO_PIN_8   ((uint16_t)0x0100)
#define GPIO_PIN_9   ((uint16_t)0x0200)
#define GPIO_PIN_10  ((uint16_t)0x0400)
#define GPIO_PIN_11  ((uint16_t)0x0800)
#define GPIO_PIN_12  ((uint16_t)0x1000)
#define GPIO_PIN_13  ((uint16_t)0x2000)
#define GPIO_PIN_14  ((uint16_t)0x4000)
#define GPIO_PIN_15  ((uint16_t)0x8000)
#define GPIO_PIN_All ((uint16_t)0xFFFF)

typedef enum { GPIO_PIN_RESET = 0, GPIO_PIN_SET } GPIO_PinState;
typedef struct { uint32_t Pin, Mode, Pull, Speed, Alternate; } GPIO_InitTypeDef;

#define GPIO_MODE_INPUT              0x00000000U
#define GPIO_MODE_OUTPUT_PP          0x00000001U
#define GPIO_MODE_OUTPUT_OD          0x00000011U
#define GPIO_MODE_AF_PP              0x00000002U
#define GPIO_MODE_AF_OD              0x00000012U
#define GPIO_MODE_ANALOG             0x00000003U
#if defined(VHAL_STM32F1)
#define GPIO_MODE_AF_INPUT           GPIO_MODE_INPUT     /* F1: vào cho ngoại vi (RX UART...) */
#endif
#if defined(VHAL_STM32L4)
#define GPIO_MODE_ANALOG_ADC_CONTROL 0x0000000BU
#endif
#define GPIO_MODE_IT_RISING          0x10110000U
#define GPIO_MODE_IT_FALLING         0x10210000U
#define GPIO_MODE_IT_RISING_FALLING  0x10310000U
#define GPIO_MODE_EVT_RISING         0x10120000U
#define GPIO_MODE_EVT_FALLING        0x10220000U
#define GPIO_MODE_EVT_RISING_FALLING 0x10320000U
#define GPIO_NOPULL   0x00000000U
#define GPIO_PULLUP   0x00000001U
#define GPIO_PULLDOWN 0x00000002U
#define GPIO_SPEED_FREQ_LOW       0x00000000U
#define GPIO_SPEED_FREQ_MEDIUM    0x00000001U
#define GPIO_SPEED_FREQ_HIGH      0x00000002U
#define GPIO_SPEED_FREQ_VERY_HIGH 0x00000003U

#if defined(VHAL_STM32G0)
/* G071 (DS12232): AF0..AF7, khác hẳn F4 */
#define GPIO_AF0_SPI1    ((uint8_t)0x00)
#define GPIO_AF0_SPI2    ((uint8_t)0x00)
#define GPIO_AF0_USART1  ((uint8_t)0x00)
#define GPIO_AF0_USART2  ((uint8_t)0x00)
#define GPIO_AF0_TIM14   ((uint8_t)0x00)
#define GPIO_AF1_TIM1    ((uint8_t)0x01)
#define GPIO_AF1_TIM3    ((uint8_t)0x01)
#define GPIO_AF1_USART1  ((uint8_t)0x01)
#define GPIO_AF1_USART2  ((uint8_t)0x01)
#define GPIO_AF1_LPUART1 ((uint8_t)0x01)
#define GPIO_AF1_SPI2    ((uint8_t)0x01)
#define GPIO_AF2_TIM1    ((uint8_t)0x02)
#define GPIO_AF2_TIM2    ((uint8_t)0x02)
#define GPIO_AF2_TIM14   ((uint8_t)0x02)
#define GPIO_AF2_TIM16   ((uint8_t)0x02)
#define GPIO_AF2_TIM17   ((uint8_t)0x02)
#define GPIO_AF4_TIM14   ((uint8_t)0x04)
#define GPIO_AF4_USART1  ((uint8_t)0x04)
#define GPIO_AF4_USART3  ((uint8_t)0x04)
#define GPIO_AF4_USART4  ((uint8_t)0x04)
#define GPIO_AF5_TIM15   ((uint8_t)0x05)
#define GPIO_AF5_TIM16   ((uint8_t)0x05)
#define GPIO_AF5_TIM17   ((uint8_t)0x05)
#define GPIO_AF6_I2C1    ((uint8_t)0x06)
#define GPIO_AF6_I2C2    ((uint8_t)0x06)
#define GPIO_AF6_LPUART1 ((uint8_t)0x06)
#define GPIO_AF5_SPI1    ((uint8_t)0x05)
#else
#define GPIO_AF1_TIM1   ((uint8_t)0x01)
#define GPIO_AF1_TIM2   ((uint8_t)0x01)
#define GPIO_AF2_TIM3   ((uint8_t)0x02)
#define GPIO_AF2_TIM4   ((uint8_t)0x02)
#define GPIO_AF2_TIM5   ((uint8_t)0x02)
#define GPIO_AF3_TIM8   ((uint8_t)0x03)
#define GPIO_AF3_TIM9   ((uint8_t)0x03)
#define GPIO_AF3_TIM10  ((uint8_t)0x03)
#define GPIO_AF3_TIM11  ((uint8_t)0x03)
#define GPIO_AF4_I2C1   ((uint8_t)0x04)
#define GPIO_AF4_I2C2   ((uint8_t)0x04)
#define GPIO_AF4_I2C3   ((uint8_t)0x04)
#define GPIO_AF5_SPI1   ((uint8_t)0x05)
#define GPIO_AF5_SPI2   ((uint8_t)0x05)
#define GPIO_AF7_USART1 ((uint8_t)0x07)
#define GPIO_AF7_USART2 ((uint8_t)0x07)
#define GPIO_AF7_USART3 ((uint8_t)0x07)
#define GPIO_AF8_UART4  ((uint8_t)0x08)
#define GPIO_AF8_UART5  ((uint8_t)0x08)
#define GPIO_AF9_CAN1   ((uint8_t)0x09)
#define GPIO_AF9_CAN2   ((uint8_t)0x09)
#if defined(VHAL_STM32L4)
#define GPIO_AF1_LPTIM1  ((uint8_t)0x01)
#define GPIO_AF3_TIM1_COMP2 ((uint8_t)0x03)
#define GPIO_AF6_SPI3    ((uint8_t)0x06)
#define GPIO_AF8_LPUART1 ((uint8_t)0x08)
#define GPIO_AF14_TIM15  ((uint8_t)0x0E)
#define GPIO_AF14_TIM16  ((uint8_t)0x0E)
#define GPIO_AF14_TIM17  ((uint8_t)0x0E)
#define GPIO_AF14_LPTIM2 ((uint8_t)0x0E)
#else
#define GPIO_AF8_USART6 ((uint8_t)0x08)
#endif
#if defined(VHAL_STM32G4)
/* G431/G474 (DS12589/DS12288): AF khác L4 */
#define GPIO_AF1_TIM15   ((uint8_t)0x01)
#define GPIO_AF1_TIM16   ((uint8_t)0x01)
#define GPIO_AF1_TIM17   ((uint8_t)0x01)
#define GPIO_AF2_TIM1    ((uint8_t)0x02)
#define GPIO_AF2_TIM20   ((uint8_t)0x02)
#define GPIO_AF3_TIM20   ((uint8_t)0x03)
#define GPIO_AF4_TIM8    ((uint8_t)0x04)
#define GPIO_AF6_TIM1    ((uint8_t)0x06)
#define GPIO_AF9_TIM15   ((uint8_t)0x09)
#define GPIO_AF9_FDCAN1  ((uint8_t)0x09)
#define GPIO_AF9_FDCAN2  ((uint8_t)0x09)
#define GPIO_AF10_TIM4   ((uint8_t)0x0A)
#define GPIO_AF10_TIM17  ((uint8_t)0x0A)
#define GPIO_AF11_TIM1   ((uint8_t)0x0B)
#define GPIO_AF11_FDCAN3 ((uint8_t)0x0B)
#define GPIO_AF12_LPUART1 ((uint8_t)0x0C)
#define GPIO_AF6_TIM8    ((uint8_t)0x06)
#define GPIO_AF8_I2C3    ((uint8_t)0x08)
#endif
#if defined(VHAL_STM32HX)
/* H743 (DS12110), H563 (cùng bảng AF timer/FDCAN, 41.10): TIM1/2/16/17 AF1, TIM3/4/5/12 AF2, TIM8 AF3, TIM15 AF4, TIM13/14 AF9, FDCAN1/2 AF9 */
#define GPIO_AF1_TIM16   ((uint8_t)0x01)
#define GPIO_AF1_TIM17   ((uint8_t)0x01)
#define GPIO_AF2_TIM12   ((uint8_t)0x02)
#define GPIO_AF4_TIM15   ((uint8_t)0x04)
#define GPIO_AF4_I2C4    ((uint8_t)0x04)
#define GPIO_AF9_TIM13   ((uint8_t)0x09)
#define GPIO_AF9_TIM14   ((uint8_t)0x09)
#define GPIO_AF9_FDCAN1  ((uint8_t)0x09)
#define GPIO_AF9_FDCAN2  ((uint8_t)0x09)
#define GPIO_AF3_LPUART1 ((uint8_t)0x03)
#define GPIO_AF7_USART6  ((uint8_t)0x07)
#endif
#endif /* AF G0 / F4-L4-G4 */

void HAL_GPIO_Init(GPIO_TypeDef *GPIOx, GPIO_InitTypeDef *GPIO_Init);
void HAL_GPIO_DeInit(GPIO_TypeDef *GPIOx, uint32_t GPIO_Pin);
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin);
void HAL_GPIO_WritePin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin, GPIO_PinState PinState);
void HAL_GPIO_TogglePin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin);
void HAL_GPIO_EXTI_IRQHandler(uint16_t GPIO_Pin);
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin);   /* weak: code người dùng định nghĩa lại */
#if defined(VHAL_EXTI_EDGE_CB)
/* G0/H5: EXTI tách cờ cạnh lên / xuống - HAL gọi hai callback riêng (không có HAL_GPIO_EXTI_Callback) */
void HAL_GPIO_EXTI_Rising_Callback(uint16_t GPIO_Pin);    /* weak */
void HAL_GPIO_EXTI_Falling_Callback(uint16_t GPIO_Pin);   /* weak */
#define __HAL_GPIO_EXTI_CLEAR_RISING_IT(__EXTI_LINE__)  ((void)(__EXTI_LINE__))
#define __HAL_GPIO_EXTI_CLEAR_FALLING_IT(__EXTI_LINE__) ((void)(__EXTI_LINE__))
#endif
#define __HAL_GPIO_EXTI_CLEAR_IT(__EXTI_LINE__) ((void)(__EXTI_LINE__))
#define __HAL_GPIO_EXTI_GET_IT(__EXTI_LINE__)   (0U)

/* ---- DMA (E1.1: chỉ để code CubeMX biên dịch và chạy; dữ liệu đi thẳng, không mô phỏng stream) ---- */
typedef struct { uint32_t CR, NDTR, PAR, M0AR, M1AR, FCR; } DMA_Stream_TypeDef;
extern DMA_Stream_TypeDef vhal_stm32_dma[16];
#if defined(VHAL_STM32L4)
/* L4: DMA theo kênh (DMA1_Channel1..7, DMA2_Channel1..7), chọn yêu cầu bằng Init.Request */
typedef DMA_Stream_TypeDef DMA_Channel_TypeDef;
typedef struct {
    uint32_t Request, Direction, PeriphInc, MemInc, PeriphDataAlignment, MemDataAlignment, Mode, Priority;
} DMA_InitTypeDef;
typedef struct __DMA_HandleTypeDef {
    DMA_Channel_TypeDef *Instance;
    DMA_InitTypeDef Init;
    HAL_LockTypeDef Lock;
    __IO uint32_t State, ErrorCode;
    void *Parent;
} DMA_HandleTypeDef;
#define DMA1_Channel1 (&vhal_stm32_dma[0])
#define DMA1_Channel2 (&vhal_stm32_dma[1])
#define DMA1_Channel3 (&vhal_stm32_dma[2])
#define DMA1_Channel4 (&vhal_stm32_dma[3])
#define DMA1_Channel5 (&vhal_stm32_dma[4])
#define DMA1_Channel6 (&vhal_stm32_dma[5])
#define DMA1_Channel7 (&vhal_stm32_dma[6])
#define DMA2_Channel1 (&vhal_stm32_dma[8])
#define DMA2_Channel2 (&vhal_stm32_dma[9])
#define DMA2_Channel3 (&vhal_stm32_dma[10])
#define DMA2_Channel4 (&vhal_stm32_dma[11])
#define DMA2_Channel5 (&vhal_stm32_dma[12])
#define DMA2_Channel6 (&vhal_stm32_dma[13])
#define DMA2_Channel7 (&vhal_stm32_dma[14])
#define DMA_REQUEST_0 0U
#define DMA_REQUEST_1 1U
#define DMA_REQUEST_2 2U
#define DMA_REQUEST_3 3U
#define DMA_REQUEST_4 4U
#define DMA_REQUEST_5 5U
#define DMA_REQUEST_6 6U
#define DMA_REQUEST_7 7U
#else
typedef struct {
    uint32_t Channel, Direction, PeriphInc, MemInc, PeriphDataAlignment, MemDataAlignment, Mode, Priority,
             FIFOMode, FIFOThreshold, MemBurst, PeriphBurst;
} DMA_InitTypeDef;
typedef struct __DMA_HandleTypeDef {
    DMA_Stream_TypeDef *Instance;
    DMA_InitTypeDef Init;
    HAL_LockTypeDef Lock;
    __IO uint32_t State, ErrorCode;
    void *Parent;
} DMA_HandleTypeDef;
#define DMA1_Stream0 (&vhal_stm32_dma[0])
#define DMA1_Stream1 (&vhal_stm32_dma[1])
#define DMA1_Stream2 (&vhal_stm32_dma[2])
#define DMA1_Stream3 (&vhal_stm32_dma[3])
#define DMA1_Stream4 (&vhal_stm32_dma[4])
#define DMA1_Stream5 (&vhal_stm32_dma[5])
#define DMA1_Stream6 (&vhal_stm32_dma[6])
#define DMA1_Stream7 (&vhal_stm32_dma[7])
#define DMA2_Stream0 (&vhal_stm32_dma[8])
#define DMA2_Stream1 (&vhal_stm32_dma[9])
#define DMA2_Stream2 (&vhal_stm32_dma[10])
#define DMA2_Stream3 (&vhal_stm32_dma[11])
#define DMA2_Stream4 (&vhal_stm32_dma[12])
#define DMA2_Stream5 (&vhal_stm32_dma[13])
#define DMA2_Stream6 (&vhal_stm32_dma[14])
#define DMA2_Stream7 (&vhal_stm32_dma[15])
#define DMA_CHANNEL_0 0x00000000U
#define DMA_CHANNEL_1 0x02000000U
#define DMA_CHANNEL_2 0x04000000U
#define DMA_CHANNEL_3 0x06000000U
#define DMA_CHANNEL_4 0x08000000U
#define DMA_CHANNEL_5 0x0A000000U
#define DMA_CHANNEL_6 0x0C000000U
#define DMA_CHANNEL_7 0x0E000000U
#endif /* DMA F4 / L4 */
#define DMA_PERIPH_TO_MEMORY 0x00000000U
#define DMA_MEMORY_TO_PERIPH 0x00000040U
#define DMA_MEMORY_TO_MEMORY 0x00000080U
#define DMA_PINC_ENABLE  0x00000200U
#define DMA_PINC_DISABLE 0x00000000U
#define DMA_MINC_ENABLE  0x00000400U
#define DMA_MINC_DISABLE 0x00000000U
#define DMA_PDATAALIGN_BYTE     0x00000000U
#define DMA_PDATAALIGN_HALFWORD 0x00000800U
#define DMA_PDATAALIGN_WORD     0x00001000U
#define DMA_MDATAALIGN_BYTE     0x00000000U
#define DMA_MDATAALIGN_HALFWORD 0x00002000U
#define DMA_MDATAALIGN_WORD     0x00004000U
#define DMA_NORMAL   0x00000000U
#define DMA_CIRCULAR 0x00000100U
#define DMA_PFCTRL   0x00000020U
#define DMA_PRIORITY_LOW       0x00000000U
#define DMA_PRIORITY_MEDIUM    0x00010000U
#define DMA_PRIORITY_HIGH      0x00020000U
#define DMA_PRIORITY_VERY_HIGH 0x00030000U
#define DMA_FIFOMODE_DISABLE 0x00000000U
#define DMA_FIFOMODE_ENABLE  0x00000004U
#define DMA_FIFO_THRESHOLD_FULL 0x00000003U
#define DMA_MBURST_SINGLE 0x00000000U
#define DMA_PBURST_SINGLE 0x00000000U
#define __HAL_RCC_DMA1_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_DMA2_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_LINKDMA(__HANDLE__, __PPP_DMA_FIELD__, __DMA_HANDLE__) \
    do { (__HANDLE__)->__PPP_DMA_FIELD__ = &(__DMA_HANDLE__); (__DMA_HANDLE__).Parent = (__HANDLE__); } while (0)
HAL_StatusTypeDef HAL_DMA_Init(DMA_HandleTypeDef *hdma);
HAL_StatusTypeDef HAL_DMA_DeInit(DMA_HandleTypeDef *hdma);
void HAL_DMA_IRQHandler(DMA_HandleTypeDef *hdma);

/* ---- UART --------------------------------------------------------------- */
#if defined(VHAL_STM32L4)
typedef struct { uint32_t BaudRate, WordLength, StopBits, Parity, Mode, HwFlowCtl, OverSampling, OneBitSampling;
#if defined(VHAL_STM32_UART_PRESC)
                 uint32_t ClockPrescaler;
#endif
} UART_InitTypeDef;
#if defined(VHAL_STM32_UART_PRESC)
#define UART_PRESCALER_DIV1   0x00000000U
#define UART_PRESCALER_DIV2   0x00000001U
#define UART_PRESCALER_DIV4   0x00000002U
#define UART_PRESCALER_DIV8   0x00000004U
#define UART_PRESCALER_DIV16  0x00000007U
#define UART_PRESCALER_DIV256 0x0000000BU
#define UART_TXFIFO_THRESHOLD_1_8 0x00000000U
#define UART_TXFIFO_THRESHOLD_1_4 0x20000000U
#define UART_TXFIFO_THRESHOLD_1_2 0x40000000U
#define UART_TXFIFO_THRESHOLD_8_8 0xA0000000U
#define UART_RXFIFO_THRESHOLD_1_8 0x00000000U
#define UART_RXFIFO_THRESHOLD_1_4 0x02000000U
#define UART_RXFIFO_THRESHOLD_1_2 0x04000000U
#define UART_RXFIFO_THRESHOLD_8_8 0x0A000000U
#endif
typedef struct {
    uint32_t AdvFeatureInit, TxPinLevelInvert, RxPinLevelInvert, DataInvert, Swap, OverrunDisable,
             DMADisableonRxError, AutoBaudRateEnable, AutoBaudRateMode, MSBFirst;
} UART_AdvFeatureInitTypeDef;
#define UART_ONE_BIT_SAMPLE_DISABLE 0x00000000U
#define UART_ONE_BIT_SAMPLE_ENABLE  0x00000800U
#define UART_ADVFEATURE_NO_INIT     0x00000000U
#define UART_ADVFEATURE_TXINVERT_INIT 0x00000001U
#define UART_ADVFEATURE_RXINVERT_INIT 0x00000002U
#define UART_ADVFEATURE_SWAP_INIT     0x00000008U
#define UART_WORDLENGTH_7B   0x10000000U
#define UART_STOPBITS_0_5    0x00001000U
#define UART_STOPBITS_1_5    0x00003000U
#else
typedef struct { uint32_t BaudRate, WordLength, StopBits, Parity, Mode, HwFlowCtl, OverSampling; } UART_InitTypeDef;
#endif
typedef struct __UART_HandleTypeDef {
    USART_TypeDef *Instance;
    UART_InitTypeDef Init;
#if defined(VHAL_STM32L4)
    UART_AdvFeatureInitTypeDef AdvancedInit;
#endif
    const uint8_t *pTxBuffPtr;
    uint16_t TxXferSize;
    __IO uint16_t TxXferCount;
    uint8_t *pRxBuffPtr;
    uint16_t RxXferSize;
    __IO uint16_t RxXferCount;
    DMA_HandleTypeDef *hdmatx, *hdmarx;
    HAL_LockTypeDef Lock;
    __IO uint32_t gState, RxState, ErrorCode;
} UART_HandleTypeDef;
#define HAL_UART_STATE_READY   0x00000020U
#define HAL_UART_STATE_BUSY_RX 0x00000022U
#define HAL_UART_STATE_BUSY_TX 0x00000021U
#define HAL_UART_ERROR_NONE    0x00000000U
#define UART_IT_RXNE 0x00000020U
#define UART_IT_IDLE 0x00000010U
#define UART_IT_TC   0x00000040U
#define UART_IT_TXE  0x00000080U
#define __HAL_UART_ENABLE_IT(__HANDLE__, __IT__)  ((void)(__HANDLE__), (void)(__IT__))
#define __HAL_UART_DISABLE_IT(__HANDLE__, __IT__) ((void)(__HANDLE__), (void)(__IT__))
#define __HAL_UART_CLEAR_IDLEFLAG(__HANDLE__)     ((void)(__HANDLE__))
#define __HAL_DMA_DISABLE_IT(__HANDLE__, __IT__)  ((void)(__HANDLE__), (void)(__IT__))
#define DMA_IT_HT 0x00000008U
#define DMA_IT_TC 0x00000010U
HAL_StatusTypeDef HAL_UART_Transmit_IT(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UART_Transmit_DMA(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UART_Receive_IT(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UART_Receive_DMA(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UARTEx_ReceiveToIdle_IT(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UARTEx_ReceiveToIdle_DMA(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_UART_AbortReceive(UART_HandleTypeDef *huart);
HAL_StatusTypeDef HAL_UART_DMAStop(UART_HandleTypeDef *huart);
void HAL_UART_IRQHandler(UART_HandleTypeDef *huart);
void HAL_UART_TxCpltCallback(UART_HandleTypeDef *huart);       /* weak */
void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart);       /* weak */
void HAL_UART_ErrorCallback(UART_HandleTypeDef *huart);        /* weak */
void HAL_UARTEx_RxEventCallback(UART_HandleTypeDef *huart, uint16_t Size);   /* weak */
#define UART_WORDLENGTH_8B   0x00000000U
#if defined(VHAL_STM32L4)
#define UART_WORDLENGTH_9B   0x00010000U
#else
#define UART_WORDLENGTH_9B   0x00001000U
#endif
#define UART_STOPBITS_1      0x00000000U
#define UART_STOPBITS_2      0x00002000U
#define UART_PARITY_NONE     0x00000000U
#define UART_PARITY_EVEN     0x00000400U
#define UART_PARITY_ODD      0x00000600U
#define UART_MODE_RX         0x00000004U
#define UART_MODE_TX         0x00000008U
#define UART_MODE_TX_RX      0x0000000CU
#define UART_HWCONTROL_NONE  0x00000000U
#define UART_HWCONTROL_RTS   0x00000100U
#define UART_HWCONTROL_CTS   0x00000200U
#define UART_HWCONTROL_RTS_CTS 0x00000300U
#define UART_OVERSAMPLING_16 0x00000000U
#define UART_OVERSAMPLING_8  0x00008000U
/* nội bộ shim: UART nào nối Serial Monitor (đấu dây `serial`, mặc định USART2) */
int vhal_stm32_serial_index(void);
int vhal_stm32_is_serial(const USART_TypeDef *u);
int vhal_stm32_uart_linked(const USART_TypeDef *u);   /* G2: UART có dây sang board khác */
void vhal_stm32_uart_put(const USART_TypeDef *u, const uint8_t *d, size_t n);
int vhal_stm32_uart_getc(const USART_TypeDef *u);
HAL_StatusTypeDef HAL_UART_Init(UART_HandleTypeDef *huart);
HAL_StatusTypeDef HAL_UART_DeInit(UART_HandleTypeDef *huart);
void HAL_UART_MspInit(UART_HandleTypeDef *huart);
HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_UART_Receive(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size, uint32_t Timeout);
#if defined(VHAL_STM32_UART_PRESC)
HAL_StatusTypeDef HAL_UARTEx_SetTxFifoThreshold(UART_HandleTypeDef *huart, uint32_t Threshold);
HAL_StatusTypeDef HAL_UARTEx_SetRxFifoThreshold(UART_HandleTypeDef *huart, uint32_t Threshold);
HAL_StatusTypeDef HAL_UARTEx_EnableFifoMode(UART_HandleTypeDef *huart);
HAL_StatusTypeDef HAL_UARTEx_DisableFifoMode(UART_HandleTypeDef *huart);
#endif

/* ---- ADC ---------------------------------------------------------------- */
#if defined(VHAL_STM32L4)
typedef struct { uint32_t Ratio, RightBitShift, TriggeredMode, OversamplingStopReset; } ADC_OversamplingTypeDef;
typedef struct {
    uint32_t ClockPrescaler, Resolution, DataAlign, ScanConvMode, EOCSelection;
    FunctionalState LowPowerAutoWait, ContinuousConvMode;
    uint32_t NbrOfConversion;
    FunctionalState DiscontinuousConvMode;
    uint32_t NbrOfDiscConversion, ExternalTrigConv, ExternalTrigConvEdge;
    FunctionalState DMAContinuousRequests;
    uint32_t Overrun;
    FunctionalState OversamplingMode;
    ADC_OversamplingTypeDef Oversampling;
    uint32_t DFSDMConfig;
#if defined(VHAL_STM32G)
    uint32_t GainCompensation, SamplingTimeCommon1, SamplingTimeCommon2, TriggerFrequencyMode;
    FunctionalState LowPowerAutoPowerOff;
#endif
#if defined(VHAL_STM32H5)
    uint32_t SamplingMode;                                /* H5: ADC_SAMPLING_MODE_NORMAL */
#endif
#if defined(VHAL_STM32H7)
    uint32_t ConversionDataManagement, LeftBitShift;      /* H7: không có DataAlign (shim vẫn giữ trường, mặc định 0) */
#endif
} ADC_InitTypeDef;
typedef struct { uint32_t Channel, Rank, SamplingTime, SingleDiff, OffsetNumber, Offset;
#if defined(VHAL_STM32H7)
                 uint32_t OffsetRightShift, OffsetSignedSaturation;
#endif
#if defined(VHAL_STM32H5)
                 uint32_t OffsetSign, OffsetSaturation;
#endif
} ADC_ChannelConfTypeDef;
typedef struct { uint32_t Mode, DMAAccessMode, TwoSamplingDelay; } ADC_MultiModeTypeDef;
#define ADC_SCAN_DISABLE 0x00000000U
#define ADC_SCAN_ENABLE  0x00000001U   /* = ENABLE: shim đọc ScanConvMode == ENABLE như F4 */
#define ADC_OVR_DATA_PRESERVED   0x00000000U
#define ADC_OVR_DATA_OVERWRITTEN 0x00001000U
#define ADC_CLOCK_ASYNC_DIV1     0x00000000U
#define ADC_CLOCK_ASYNC_DIV2     0x00040000U
#define ADC_CLOCK_ASYNC_DIV4     0x00080000U
#define ADC_CLOCK_SYNC_PCLK_DIV1 0x00010000U
#define ADC_REGULAR_RANK_1  1U
#define ADC_REGULAR_RANK_2  2U
#define ADC_REGULAR_RANK_3  3U
#define ADC_REGULAR_RANK_4  4U
#define ADC_REGULAR_RANK_5  5U
#define ADC_REGULAR_RANK_6  6U
#define ADC_REGULAR_RANK_7  7U
#define ADC_REGULAR_RANK_8  8U
#if defined(VHAL_STM32G0)
/* G0: thời gian lấy mẫu chung (SamplingTimeCommon1/2), kênh chọn ADC_SAMPLINGTIME_COMMON_1/2 */
#define ADC_SAMPLETIME_1CYCLE_5    0x00000000U
#define ADC_SAMPLETIME_3CYCLES_5   0x00000001U
#define ADC_SAMPLETIME_7CYCLES_5   0x00000002U
#define ADC_SAMPLETIME_12CYCLES_5  0x00000003U
#define ADC_SAMPLETIME_19CYCLES_5  0x00000004U
#define ADC_SAMPLETIME_39CYCLES_5  0x00000005U
#define ADC_SAMPLETIME_79CYCLES_5  0x00000006U
#define ADC_SAMPLETIME_160CYCLES_5 0x00000007U
#define ADC_SAMPLINGTIME_COMMON_1  0x00000000U
#define ADC_SAMPLINGTIME_COMMON_2  0x80000000U
#define ADC_TRIGGER_FREQ_HIGH      0x00000000U
#define ADC_TRIGGER_FREQ_LOW       0x20000000U
#define ADC_CLOCK_SYNC_PCLK_DIV1_G0 0x00000000U
#endif
#if defined(VHAL_STM32G4) || defined(VHAL_STM32H5)
#define ADC_OFFSET_SIGN_NEGATIVE 0x00000000U
#define ADC_OFFSET_SIGN_POSITIVE 0x01000000U
#define ADC_GAINCOMPENSATION_NONE 0U
#endif
#if defined(VHAL_STM32H5)
#define ADC_SAMPLING_MODE_NORMAL         0x00000000U
#define ADC_SAMPLING_MODE_BULB           0x00000001U
#define ADC_SAMPLING_MODE_TRIGGER_CONTROLED 0x00000002U
#endif
#if !defined(VHAL_STM32G0)
#define ADC_SAMPLETIME_2CYCLES_5   0x00000000U
#define ADC_SAMPLETIME_6CYCLES_5   0x00000001U
#define ADC_SAMPLETIME_12CYCLES_5  0x00000002U
#define ADC_SAMPLETIME_24CYCLES_5  0x00000003U
#define ADC_SAMPLETIME_47CYCLES_5  0x00000004U
#define ADC_SAMPLETIME_92CYCLES_5  0x00000005U
#define ADC_SAMPLETIME_247CYCLES_5 0x00000006U
#define ADC_SAMPLETIME_640CYCLES_5 0x00000007U
#endif
#define ADC_SINGLE_ENDED      0x0000007FU
#define ADC_DIFFERENTIAL_ENDED 0x407F0000U
#define ADC_OFFSET_NONE 0x00000004U
#define ADC_OFFSET_1    0x00000000U
#define ADC_MULTIMODE_INDEPENDENT 0x00000000U
#define ADC_EXTERNALTRIG_T1_CC1   0x00000000U
#define ADC_EXTERNALTRIG_T2_TRGO  0x000002C0U
#define ADC_EXTERNALTRIGCONVEDGE_FALLING 0x00000800U
#define ADC_EOC_SEQ_CONV    0x00000008U
#define ADC_EOC_SINGLE_CONV 0x00000004U
#define ADC_CHANNEL_VREFINT    0x00000000U
#define ADC_CHANNEL_TEMPSENSOR 0x00000011U
#define ADC_CHANNEL_VBAT       0x00000012U
struct __ADC_HandleTypeDef;
#if defined(VHAL_STM32G0)
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(struct __ADC_HandleTypeDef *hadc);   /* G0: một tham số */
#elif defined(VHAL_STM32H7)
/* H7: (hadc, CalibrationMode, SingleDiff) */
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(struct __ADC_HandleTypeDef *hadc, uint32_t CalibrationMode,
                                              uint32_t SingleDiff);
#define ADC_CALIB_OFFSET            0x00000000U
#define ADC_CALIB_OFFSET_LINEARITY  0x00010000U
#define ADC_CONVERSIONDATA_DR       0x00000000U
#define ADC_CONVERSIONDATA_DMA_ONESHOT  0x00000001U
#define ADC_CONVERSIONDATA_DMA_CIRCULAR 0x00000003U
#define ADC_LEFTBITSHIFT_NONE       0x00000000U
#define ADC_OFFSET_SIGNED_SATURATION_DISABLE 0x00000000U
#define ADC_SAMPLETIME_1CYCLE_5     0x00000000U
#define ADC_SAMPLETIME_8CYCLES_5    0x00000002U
#define ADC_SAMPLETIME_16CYCLES_5   0x00000003U
#define ADC_SAMPLETIME_32CYCLES_5   0x00000004U
#define ADC_SAMPLETIME_64CYCLES_5   0x00000005U
#define ADC_SAMPLETIME_387CYCLES_5  0x00000006U
#define ADC_SAMPLETIME_810CYCLES_5  0x00000007U
#define ADC_CLOCK_ASYNC_DIV6        0x000C0000U
#define ADC_CLOCK_ASYNC_DIV8        0x00100000U
#define ADC_CHANNEL_19 0x00000013U
#else
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(struct __ADC_HandleTypeDef *hadc, uint32_t SingleDiff);
#endif
HAL_StatusTypeDef HAL_ADCEx_MultiModeConfigChannel(struct __ADC_HandleTypeDef *hadc, ADC_MultiModeTypeDef *multimode);
#else
typedef struct {
    uint32_t ClockPrescaler, Resolution, DataAlign;
    FunctionalState ScanConvMode;
    uint32_t EOCSelection;
    FunctionalState ContinuousConvMode;
    uint32_t NbrOfConversion;
    FunctionalState DiscontinuousConvMode;
    uint32_t NbrOfDiscConversion, ExternalTrigConv, ExternalTrigConvEdge;
    FunctionalState DMAContinuousRequests;
} ADC_InitTypeDef;
typedef struct { uint32_t Channel, Rank, SamplingTime, Offset; } ADC_ChannelConfTypeDef;
#endif
typedef struct __ADC_HandleTypeDef {
    ADC_TypeDef *Instance;
    ADC_InitTypeDef Init;
    __IO uint32_t NbrOfCurrentConversionRank;
    HAL_LockTypeDef Lock;
    __IO uint32_t State, ErrorCode;
    DMA_HandleTypeDef *DMA_Handle;
    uint32_t vhal_channel;   /* nội bộ shim */
    uint32_t vhal_rank[16];  /* nội bộ shim: kênh theo Rank (quét nhiều kênh) */
} ADC_HandleTypeDef;
#if defined(VHAL_STM32L4)
#define ADC_CLOCK_SYNC_PCLK_DIV2 0x00020000U
#define ADC_CLOCK_SYNC_PCLK_DIV4 0x00030000U
#else
#define ADC_CLOCK_SYNC_PCLK_DIV2 0x00000000U
#define ADC_CLOCK_SYNC_PCLK_DIV4 0x00010000U
#define ADC_CLOCK_SYNC_PCLK_DIV6 0x00020000U
#define ADC_CLOCK_SYNC_PCLK_DIV8 0x00030000U
#endif
#if defined(VHAL_STM32H7)
/* H7: mặc định 16 bit (RES = 0); 41.9: WS 0..4095 quy đổi theo độ phân giải */
#define ADC_RESOLUTION_16B 0x00000000U
#define ADC_RESOLUTION_14B 0x00000004U
#define ADC_RESOLUTION_12B 0x00000008U
#define ADC_RESOLUTION_10B 0x0000000CU
#define ADC_RESOLUTION_8B  0x0000001CU
#else
#define ADC_RESOLUTION_12B 0x00000000U
#define ADC_RESOLUTION_10B 0x01000000U
#define ADC_RESOLUTION_8B  0x02000000U
#define ADC_RESOLUTION_6B  0x03000000U
#endif
#define ADC_DATAALIGN_RIGHT 0x00000000U
#define ADC_DATAALIGN_LEFT  0x00000800U
#if !defined(VHAL_STM32L4)
#define ADC_EOC_SEQ_CONV    0x00000000U
#define ADC_EOC_SINGLE_CONV 0x00000001U
#endif
#define ADC_SOFTWARE_START  0x0F000001U
#if defined(VHAL_STM32F1)
/* F1: ADC 12 bit cố định, không có Resolution/ClockPrescaler/EOCSelection (code F4 dùng chúng vẫn biên dịch vì struct
 * shim là tập lớn hơn; code F1 thật chỉ dùng các trường dưới đây) */
#define ADC_SCAN_DISABLE 0x00000000U
#define ADC_SCAN_ENABLE  0x00000100U
#define ADC_REGULAR_RANK_1 1U
#define ADC_REGULAR_RANK_2 2U
#define ADC_REGULAR_RANK_3 3U
#define ADC_REGULAR_RANK_4 4U
#define ADC_REGULAR_RANK_5 5U
#define ADC_REGULAR_RANK_6 6U
#define ADC_REGULAR_RANK_7 7U
#define ADC_REGULAR_RANK_8 8U
#define ADC_SAMPLETIME_1CYCLE_5    0x00000000U
#define ADC_SAMPLETIME_7CYCLES_5   0x00000001U
#define ADC_SAMPLETIME_13CYCLES_5  0x00000002U
#define ADC_SAMPLETIME_28CYCLES_5  0x00000003U
#define ADC_SAMPLETIME_41CYCLES_5  0x00000004U
#define ADC_SAMPLETIME_55CYCLES_5  0x00000005U
#define ADC_SAMPLETIME_71CYCLES_5  0x00000006U
#define ADC_SAMPLETIME_239CYCLES_5 0x00000007U
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(struct __ADC_HandleTypeDef *hadc);
#endif
#define ADC_EXTERNALTRIGCONVEDGE_NONE    0x00000000U
#define ADC_EXTERNALTRIGCONVEDGE_RISING  0x10000000U
#define ADC_EXTERNALTRIGCONV_T1_CC1      0x00000000U
#define ADC_CHANNEL_0  0x00000000U
#define ADC_CHANNEL_1  0x00000001U
#define ADC_CHANNEL_2  0x00000002U
#define ADC_CHANNEL_3  0x00000003U
#define ADC_CHANNEL_4  0x00000004U
#define ADC_CHANNEL_5  0x00000005U
#define ADC_CHANNEL_6  0x00000006U
#define ADC_CHANNEL_7  0x00000007U
#define ADC_CHANNEL_8  0x00000008U
#define ADC_CHANNEL_9  0x00000009U
#define ADC_CHANNEL_10 0x0000000AU
#define ADC_CHANNEL_11 0x0000000BU
#define ADC_CHANNEL_12 0x0000000CU
#define ADC_CHANNEL_13 0x0000000DU
#define ADC_CHANNEL_14 0x0000000EU
#define ADC_CHANNEL_15 0x0000000FU
#define ADC_CHANNEL_16 0x00000010U
#define ADC_CHANNEL_17 0x00000011U
#define ADC_CHANNEL_18 0x00000012U
#if !defined(VHAL_STM32L4)
#define ADC_CHANNEL_TEMPSENSOR ADC_CHANNEL_16
#define ADC_CHANNEL_VREFINT    ADC_CHANNEL_17
#define ADC_SAMPLETIME_3CYCLES   0x00000000U
#define ADC_SAMPLETIME_15CYCLES  0x00000001U
#define ADC_SAMPLETIME_28CYCLES  0x00000002U
#define ADC_SAMPLETIME_56CYCLES  0x00000003U
#define ADC_SAMPLETIME_84CYCLES  0x00000004U
#define ADC_SAMPLETIME_112CYCLES 0x00000005U
#define ADC_SAMPLETIME_144CYCLES 0x00000006U
#define ADC_SAMPLETIME_480CYCLES 0x00000007U
#endif
HAL_StatusTypeDef HAL_ADC_Init(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_DeInit(ADC_HandleTypeDef *hadc);
void HAL_ADC_MspInit(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_ConfigChannel(ADC_HandleTypeDef *hadc, ADC_ChannelConfTypeDef *sConfig);
HAL_StatusTypeDef HAL_ADC_Start(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_Stop(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_PollForConversion(ADC_HandleTypeDef *hadc, uint32_t Timeout);
uint32_t HAL_ADC_GetValue(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_Start_IT(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_Stop_IT(ADC_HandleTypeDef *hadc);
HAL_StatusTypeDef HAL_ADC_Start_DMA(ADC_HandleTypeDef *hadc, uint32_t *pData, uint32_t Length);
HAL_StatusTypeDef HAL_ADC_Stop_DMA(ADC_HandleTypeDef *hadc);
void HAL_ADC_IRQHandler(ADC_HandleTypeDef *hadc);
void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *hadc);       /* weak */
void HAL_ADC_ConvHalfCpltCallback(ADC_HandleTypeDef *hadc);   /* weak */

/* ---- TIM (base + PWM) --------------------------------------------------- */
typedef struct { uint32_t Prescaler, CounterMode, Period, ClockDivision, RepetitionCounter, AutoReloadPreload; } TIM_Base_InitTypeDef;
typedef struct { uint32_t OCMode, Pulse, OCPolarity, OCNPolarity, OCFastMode, OCIdleState, OCNIdleState; } TIM_OC_InitTypeDef;
typedef struct { uint32_t ClockSource, ClockPolarity, ClockPrescaler, ClockFilter; } TIM_ClockConfigTypeDef;
#if defined(VHAL_STM32L4)
typedef struct { uint32_t MasterOutputTrigger, MasterOutputTrigger2, MasterSlaveMode; } TIM_MasterConfigTypeDef;
typedef struct { uint32_t OffStateRunMode, OffStateIDLEMode, LockLevel, DeadTime, BreakState,
                 BreakPolarity, BreakFilter, Break2State, Break2Polarity, Break2Filter,
                 AutomaticOutput
#if defined(VHAL_STM32G) || defined(VHAL_STM32H5)
                 , BreakAFMode, Break2AFMode
#endif
                 ; } TIM_BreakDeadTimeConfigTypeDef;
#if defined(VHAL_STM32G) || defined(VHAL_STM32H5)
#define TIM_BREAK_AFMODE_INPUT  0x00000000U
#define TIM_BREAK2_AFMODE_INPUT 0x00000000U
#endif
#define TIM_TRGO2_RESET           0x00000000U
#define TIM_BREAK2_DISABLE        0x00000000U
#define TIM_BREAK2POLARITY_HIGH   0x02000000U
#define TIM_OCMODE_FORCED_ACTIVE   0x00000050U
#define TIM_OCMODE_FORCED_INACTIVE 0x00000040U
#else
typedef struct { uint32_t MasterOutputTrigger, MasterSlaveMode; } TIM_MasterConfigTypeDef;
typedef struct { uint32_t OffStateRunMode, OffStateIDLEMode, LockLevel, DeadTime, BreakState,
                 BreakPolarity, BreakFilter, AutomaticOutput; } TIM_BreakDeadTimeConfigTypeDef;
#endif
typedef struct __TIM_HandleTypeDef {
    TIM_TypeDef *Instance;
    TIM_Base_InitTypeDef Init;
    uint32_t Channel;
    HAL_LockTypeDef Lock;
    __IO uint32_t State;
    /* nội bộ shim */
    uint32_t vhal_pulse[4];
    uint32_t vhal_ocmode[4];
    uint8_t  vhal_pol_low[4];
    uint8_t  vhal_running[4];
    uint8_t  vhal_counting;
    uint64_t vhal_t0_us;
    uint32_t vhal_cnt_offset;
    void    *vhal_timer;     /* ngắt update (HAL_TIM_Base_Start_IT) */
} TIM_HandleTypeDef;
#define TIM_COUNTERMODE_UP             0x00000000U
#define TIM_COUNTERMODE_DOWN           0x00000010U
#define TIM_COUNTERMODE_CENTERALIGNED1 0x00000020U
#define TIM_CLOCKDIVISION_DIV1 0x00000000U
#define TIM_CLOCKDIVISION_DIV2 0x00000100U
#define TIM_CLOCKDIVISION_DIV4 0x00000200U
#define TIM_AUTORELOAD_PRELOAD_DISABLE 0x00000000U
#define TIM_AUTORELOAD_PRELOAD_ENABLE  0x00000080U
#define TIM_CLOCKSOURCE_INTERNAL 0x00001000U
#define TIM_TRGO_RESET  0x00000000U
#define TIM_TRGO_UPDATE 0x00000020U
#define TIM_MASTERSLAVEMODE_DISABLE 0x00000000U
#define TIM_MASTERSLAVEMODE_ENABLE  0x00000080U
#define TIM_OCMODE_TIMING   0x00000000U
#define TIM_OCMODE_ACTIVE   0x00000010U
#define TIM_OCMODE_INACTIVE 0x00000020U
#define TIM_OCMODE_TOGGLE   0x00000030U
#define TIM_OCMODE_PWM1     0x00000060U
#define TIM_OCMODE_PWM2     0x00000070U
#define TIM_OCPOLARITY_HIGH  0x00000000U
#define TIM_OCPOLARITY_LOW   0x00000002U
#define TIM_OCNPOLARITY_HIGH 0x00000000U
#define TIM_OCNPOLARITY_LOW  0x00000008U
#define TIM_OCFAST_DISABLE   0x00000000U
#define TIM_OCFAST_ENABLE    0x00000004U
#define TIM_OCIDLESTATE_RESET  0x00000000U
#define TIM_OCIDLESTATE_SET    0x00000100U
#define TIM_OCNIDLESTATE_RESET 0x00000000U
#define TIM_OCNIDLESTATE_SET   0x00000200U
#define TIM_CHANNEL_1   0x00000000U
#define TIM_CHANNEL_2   0x00000004U
#define TIM_CHANNEL_3   0x00000008U
#define TIM_CHANNEL_4   0x0000000CU
#define TIM_CHANNEL_ALL 0x0000003CU
#define TIM_OSSR_DISABLE 0x00000000U
#define TIM_OSSI_DISABLE 0x00000000U
#define TIM_LOCKLEVEL_OFF 0x00000000U
#define TIM_BREAK_DISABLE 0x00000000U
#define TIM_BREAKPOLARITY_HIGH 0x00002000U
#define TIM_AUTOMATICOUTPUT_DISABLE 0x00000000U

HAL_StatusTypeDef HAL_TIM_Base_Init(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_Base_Start(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_Base_Stop(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_Base_Start_IT(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_Base_Stop_IT(TIM_HandleTypeDef *htim);
void HAL_TIM_IRQHandler(TIM_HandleTypeDef *htim);   /* không cần: shim tự gọi callback */
void HAL_TIM_Base_MspInit(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_ConfigClockSource(TIM_HandleTypeDef *htim, TIM_ClockConfigTypeDef *sClockSourceConfig);
HAL_StatusTypeDef HAL_TIMEx_MasterConfigSynchronization(TIM_HandleTypeDef *htim, TIM_MasterConfigTypeDef *sMasterConfig);
HAL_StatusTypeDef HAL_TIMEx_ConfigBreakDeadTime(TIM_HandleTypeDef *htim, TIM_BreakDeadTimeConfigTypeDef *sBreakDeadTimeConfig);
HAL_StatusTypeDef HAL_TIM_PWM_Init(TIM_HandleTypeDef *htim);
void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *htim);
HAL_StatusTypeDef HAL_TIM_PWM_ConfigChannel(TIM_HandleTypeDef *htim, TIM_OC_InitTypeDef *sConfig, uint32_t Channel);
HAL_StatusTypeDef HAL_TIM_PWM_Start(TIM_HandleTypeDef *htim, uint32_t Channel);
HAL_StatusTypeDef HAL_TIM_PWM_Stop(TIM_HandleTypeDef *htim, uint32_t Channel);
void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);   /* CubeMX: định nghĩa trong *_hal_msp.c */
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim);

void     vhal_stm32_tim_set_compare(TIM_HandleTypeDef *htim, uint32_t channel, uint32_t compare);
uint32_t vhal_stm32_tim_get_compare(TIM_HandleTypeDef *htim, uint32_t channel);
void     vhal_stm32_tim_set_autoreload(TIM_HandleTypeDef *htim, uint32_t arr);
uint32_t vhal_stm32_tim_get_counter(TIM_HandleTypeDef *htim);
void     vhal_stm32_tim_set_counter(TIM_HandleTypeDef *htim, uint32_t cnt);
#define __HAL_TIM_SET_COMPARE(h, ch, v)  vhal_stm32_tim_set_compare((h), (ch), (uint32_t)(v))
#define __HAL_TIM_GET_COMPARE(h, ch)     vhal_stm32_tim_get_compare((h), (ch))
#define __HAL_TIM_SET_AUTORELOAD(h, v)   vhal_stm32_tim_set_autoreload((h), (uint32_t)(v))
#define __HAL_TIM_GET_AUTORELOAD(h)      ((h)->Init.Period)
#define __HAL_TIM_SET_PRESCALER(h, v)    ((h)->Init.Prescaler = (uint32_t)(v))
#define __HAL_TIM_GET_COUNTER(h)         vhal_stm32_tim_get_counter((h))
#define __HAL_TIM_SET_COUNTER(h, v)      vhal_stm32_tim_set_counter((h), (uint32_t)(v))

/* ---- I2C1 nối bus ảo: SSD1306 @0x3C, LM75 @0x48 (địa chỉ HAL là 8 bit: 0x3C << 1) --- */
#if defined(VHAL_STM32L4)
/* L4: I2C khởi tạo bằng thanh ghi TIMINGR (Init.Timing), có mặt nạ địa chỉ 2 và bộ lọc */
typedef struct { uint32_t Timing, OwnAddress1, AddressingMode, DualAddressMode, OwnAddress2, OwnAddress2Masks,
                 GeneralCallMode, NoStretchMode; } I2C_InitTypeDef;
#define I2C_OA2_NOMASK          0x00U
#define I2C_ANALOGFILTER_ENABLE  0x00000000U
#define I2C_ANALOGFILTER_DISABLE 0x00001000U
#define I2C_ADDRESSINGMODE_10BIT 0x00000002U
#else
typedef struct { uint32_t ClockSpeed, DutyCycle, OwnAddress1, AddressingMode, DualAddressMode,
                 OwnAddress2, GeneralCallMode, NoStretchMode; } I2C_InitTypeDef;
#endif
typedef struct __I2C_HandleTypeDef {
    I2C_TypeDef *Instance;
    I2C_InitTypeDef Init;
    HAL_LockTypeDef Lock;
    __IO uint32_t State, ErrorCode;
    uint8_t *pBuffPtr;                       /* G3: slave (như HAL thật) */
    uint16_t XferSize;
    __IO uint16_t XferCount;
    __IO uint32_t XferOptions, Mode;
} I2C_HandleTypeDef;
/* G3 (25.3): trạng thái + slave */
#define HAL_I2C_STATE_RESET          0x00U
#define HAL_I2C_STATE_READY          0x20U
#define HAL_I2C_STATE_BUSY           0x24U
#define HAL_I2C_STATE_BUSY_TX        0x21U
#define HAL_I2C_STATE_BUSY_RX        0x22U
#define HAL_I2C_STATE_LISTEN         0x28U
#define HAL_I2C_STATE_BUSY_TX_LISTEN 0x29U
#define HAL_I2C_STATE_BUSY_RX_LISTEN 0x2AU
#define HAL_I2C_STATE_ABORT          0x60U
#define HAL_I2C_STATE_TIMEOUT        0xA0U
#define HAL_I2C_STATE_ERROR          0xE0U
typedef uint32_t HAL_I2C_StateTypeDef;
#if defined(VHAL_STM32L4)
#define I2C_DIRECTION_TRANSMIT       0x00000000U     /* master ghi (slave nhận) */
#define I2C_DIRECTION_RECEIVE        0x00000001U
#else
#define I2C_DIRECTION_RECEIVE        0x00000000U
#define I2C_DIRECTION_TRANSMIT       0x00000001U     /* master ghi (slave nhận) */
#endif
#define I2C_FIRST_FRAME              0x00000001U
#define I2C_FIRST_AND_NEXT_FRAME     0x00000002U
#define I2C_NEXT_FRAME               0x00000004U
#define I2C_FIRST_AND_LAST_FRAME     0x00000008U
#define I2C_LAST_FRAME_NO_STOP       0x00000010U
#define I2C_LAST_FRAME               0x00000020U
#define I2C_GENERALCALL_ENABLE       0x00000040U
#define I2C_NOSTRETCH_ENABLE         0x00000080U
HAL_I2C_StateTypeDef HAL_I2C_GetState(I2C_HandleTypeDef *hi2c);
const char *vhal_stm32_i2c_port(const I2C_HandleTypeDef *hi2c);   /* "I2C1".. (G3) */
void vhal_stm32_i2c_init_link(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef HAL_I2C_Slave_Transmit(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_Slave_Receive(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_Slave_Transmit_IT(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Slave_Receive_IT(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Slave_Transmit_DMA(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Slave_Receive_DMA(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Transmit_IT(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t XferOptions);
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Receive_IT(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t XferOptions);
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Transmit_DMA(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t XferOptions);
HAL_StatusTypeDef HAL_I2C_Slave_Seq_Receive_DMA(I2C_HandleTypeDef *hi2c, uint8_t *pData, uint16_t Size, uint32_t XferOptions);
HAL_StatusTypeDef HAL_I2C_EnableListen_IT(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef HAL_I2C_DisableListen_IT(I2C_HandleTypeDef *hi2c);
void HAL_I2C_SlaveTxCpltCallback(I2C_HandleTypeDef *hi2c);                                     /* weak */
void HAL_I2C_SlaveRxCpltCallback(I2C_HandleTypeDef *hi2c);                                     /* weak */
void HAL_I2C_AddrCallback(I2C_HandleTypeDef *hi2c, uint8_t TransferDirection, uint16_t AddrMatchCode); /* weak */
void HAL_I2C_ListenCpltCallback(I2C_HandleTypeDef *hi2c);                                      /* weak */
void HAL_I2C_AbortCpltCallback(I2C_HandleTypeDef *hi2c);                                       /* weak */
#define I2C_DUTYCYCLE_2          0x00000000U
#define I2C_DUTYCYCLE_16_9       0x00004000U
#define I2C_ADDRESSINGMODE_7BIT  0x00004000U
#define I2C_DUALADDRESS_DISABLE  0x00000000U
#define I2C_GENERALCALL_DISABLE  0x00000000U
#define I2C_NOSTRETCH_DISABLE    0x00000000U
#define I2C_MEMADD_SIZE_8BIT     0x00000001U
#define I2C_MEMADD_SIZE_16BIT    0x00000010U
HAL_StatusTypeDef HAL_I2C_Init(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef HAL_I2C_DeInit(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef HAL_I2CEx_ConfigAnalogFilter(I2C_HandleTypeDef *hi2c, uint32_t AnalogFilter);
HAL_StatusTypeDef HAL_I2CEx_ConfigDigitalFilter(I2C_HandleTypeDef *hi2c, uint32_t DigitalFilter);
void HAL_I2C_MspInit(I2C_HandleTypeDef *hi2c);
HAL_StatusTypeDef HAL_I2C_Master_Transmit(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_Master_Receive(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_Mem_Write(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint16_t MemAddress, uint16_t MemAddSize, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_Mem_Read(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint16_t MemAddress, uint16_t MemAddSize, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_I2C_IsDeviceReady(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint32_t Trials, uint32_t Timeout);
uint32_t HAL_I2C_GetError(I2C_HandleTypeDef *hi2c);
#define HAL_I2C_ERROR_NONE 0x00000000U
#define HAL_I2C_ERROR_AF   0x00000004U   /* NACK: không có thiết bị ở địa chỉ này */
/* IT/DMA: giao dịch chạy ngay rồi gọi callback (bus ảo không có độ trễ truyền) */
HAL_StatusTypeDef HAL_I2C_Master_Transmit_IT(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Master_Transmit_DMA(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Master_Receive_IT(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Mem_Write_DMA(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint16_t MemAddress, uint16_t MemAddSize, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_I2C_Mem_Read_DMA(I2C_HandleTypeDef *hi2c, uint16_t DevAddress, uint16_t MemAddress, uint16_t MemAddSize, uint8_t *pData, uint16_t Size);
void HAL_I2C_EV_IRQHandler(I2C_HandleTypeDef *hi2c);
void HAL_I2C_ER_IRQHandler(I2C_HandleTypeDef *hi2c);
void HAL_I2C_MasterTxCpltCallback(I2C_HandleTypeDef *hi2c);   /* weak */
void HAL_I2C_MasterRxCpltCallback(I2C_HandleTypeDef *hi2c);   /* weak */
void HAL_I2C_MemTxCpltCallback(I2C_HandleTypeDef *hi2c);      /* weak */
void HAL_I2C_MemRxCpltCallback(I2C_HandleTypeDef *hi2c);      /* weak */
void HAL_I2C_ErrorCallback(I2C_HandleTypeDef *hi2c);          /* weak */

/* ---- SPI (E1.1: biên dịch + chạy được; chưa có thiết bị SPI ảo, đọc ra 0xFF) ---- */
typedef struct { __IO uint32_t CR1, CR2, SR, DR, CRCPR, RXCRCR, TXCRCR, I2SCFGR, I2SPR; } SPI_TypeDef;
extern SPI_TypeDef vhal_stm32_spi[4];
#define SPI1 (&vhal_stm32_spi[0])
#define SPI2 (&vhal_stm32_spi[1])
#define SPI3 (&vhal_stm32_spi[2])
#define SPI4 (&vhal_stm32_spi[3])
#if defined(VHAL_STM32L4)
typedef struct { uint32_t Mode, Direction, DataSize, CLKPolarity, CLKPhase, NSS, BaudRatePrescaler, FirstBit,
                 TIMode, CRCCalculation, CRCPolynomial, CRCLength, NSSPMode; } SPI_InitTypeDef;
#define SPI_DATASIZE_4BIT  0x00000300U
#define SPI_CRC_LENGTH_DATASIZE 0x00000000U
#define SPI_NSS_PULSE_ENABLE  0x00000008U
#define SPI_NSS_PULSE_DISABLE 0x00000000U
#else
typedef struct { uint32_t Mode, Direction, DataSize, CLKPolarity, CLKPhase, NSS, BaudRatePrescaler, FirstBit,
                 TIMode, CRCCalculation, CRCPolynomial; } SPI_InitTypeDef;
#endif
typedef struct __SPI_HandleTypeDef {
    SPI_TypeDef *Instance;
    SPI_InitTypeDef Init;
    DMA_HandleTypeDef *hdmatx, *hdmarx;
    HAL_LockTypeDef Lock;
    __IO uint32_t State, ErrorCode;
} SPI_HandleTypeDef;
#define SPI_MODE_SLAVE  0x00000000U
#define SPI_MODE_MASTER 0x00000104U
#define SPI_DIRECTION_2LINES        0x00000000U
#define SPI_DIRECTION_2LINES_RXONLY 0x00000400U
#define SPI_DIRECTION_1LINE         0x00008000U
#if defined(VHAL_STM32L4)
#define SPI_DATASIZE_8BIT  0x00000700U
#define SPI_DATASIZE_16BIT 0x00000F00U
#else
#define SPI_DATASIZE_8BIT  0x00000000U
#define SPI_DATASIZE_16BIT 0x00000800U
#endif
#define SPI_POLARITY_LOW  0x00000000U
#define SPI_POLARITY_HIGH 0x00000002U
#define SPI_PHASE_1EDGE 0x00000000U
#define SPI_PHASE_2EDGE 0x00000001U
#define SPI_NSS_SOFT        0x00000200U
#define SPI_NSS_HARD_INPUT  0x00000000U
#define SPI_NSS_HARD_OUTPUT 0x00040000U
#define SPI_BAUDRATEPRESCALER_2   0x00000000U
#define SPI_BAUDRATEPRESCALER_4   0x00000008U
#define SPI_BAUDRATEPRESCALER_8   0x00000010U
#define SPI_BAUDRATEPRESCALER_16  0x00000018U
#define SPI_BAUDRATEPRESCALER_32  0x00000020U
#define SPI_BAUDRATEPRESCALER_64  0x00000028U
#define SPI_BAUDRATEPRESCALER_128 0x00000030U
#define SPI_BAUDRATEPRESCALER_256 0x00000038U
#define SPI_FIRSTBIT_MSB 0x00000000U
#define SPI_FIRSTBIT_LSB 0x00000080U
#define SPI_TIMODE_DISABLE 0x00000000U
#define SPI_CRCCALCULATION_DISABLE 0x00000000U
#define GPIO_AF5_SPI3   ((uint8_t)0x05)
#define GPIO_AF6_SPI3   ((uint8_t)0x06)
#define __HAL_RCC_SPI2_CLK_ENABLE() __VHAL_NOP_MACRO()
#define __HAL_RCC_SPI3_CLK_ENABLE() __VHAL_NOP_MACRO()
HAL_StatusTypeDef HAL_SPI_Init(SPI_HandleTypeDef *hspi);
HAL_StatusTypeDef HAL_SPI_DeInit(SPI_HandleTypeDef *hspi);
void HAL_SPI_MspInit(SPI_HandleTypeDef *hspi);                  /* weak */
HAL_StatusTypeDef HAL_SPI_Transmit(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_SPI_Receive(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_SPI_TransmitReceive(SPI_HandleTypeDef *hspi, const uint8_t *pTxData, uint8_t *pRxData, uint16_t Size, uint32_t Timeout);
HAL_StatusTypeDef HAL_SPI_Transmit_IT(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_SPI_Transmit_DMA(SPI_HandleTypeDef *hspi, const uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_SPI_TransmitReceive_DMA(SPI_HandleTypeDef *hspi, const uint8_t *pTxData, uint8_t *pRxData, uint16_t Size);
void HAL_SPI_IRQHandler(SPI_HandleTypeDef *hspi);
void HAL_SPI_TxCpltCallback(SPI_HandleTypeDef *hspi);            /* weak */
void HAL_SPI_TxRxCpltCallback(SPI_HandleTypeDef *hspi);          /* weak */
void HAL_SPI_RxCpltCallback(SPI_HandleTypeDef *hspi);            /* weak */
HAL_StatusTypeDef HAL_SPI_Receive_IT(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_SPI_Receive_DMA(SPI_HandleTypeDef *hspi, uint8_t *pData, uint16_t Size);
HAL_StatusTypeDef HAL_SPI_TransmitReceive_IT(SPI_HandleTypeDef *hspi, const uint8_t *pTxData, uint8_t *pRxData, uint16_t Size);

/* ---- CAN (bxCAN, G3 25.3) ---------------------------------------------- */
typedef struct {
    uint32_t Prescaler, Mode, SyncJumpWidth, TimeSeg1, TimeSeg2;
    FunctionalState TimeTriggeredMode, AutoBusOff, AutoWakeUp, AutoRetransmission, ReceiveFifoLocked, TransmitFifoPriority;
} CAN_InitTypeDef;
typedef struct {
    uint32_t FilterIdHigh, FilterIdLow, FilterMaskIdHigh, FilterMaskIdLow, FilterFIFOAssignment, FilterBank,
             FilterMode, FilterScale, FilterActivation, SlaveStartFilterBank;
} CAN_FilterTypeDef;
typedef struct { uint32_t StdId, ExtId, IDE, RTR, DLC; FunctionalState TransmitGlobalTime; } CAN_TxHeaderTypeDef;
typedef struct { uint32_t StdId, ExtId, IDE, RTR, DLC, Timestamp, FilterMatchIndex; } CAN_RxHeaderTypeDef;
typedef enum {
    HAL_CAN_STATE_RESET = 0x00U, HAL_CAN_STATE_READY = 0x01U, HAL_CAN_STATE_LISTENING = 0x02U,
    HAL_CAN_STATE_SLEEP_PENDING = 0x03U, HAL_CAN_STATE_SLEEP_ACTIVE = 0x04U, HAL_CAN_STATE_ERROR = 0x05U
} HAL_CAN_StateTypeDef;
typedef struct __CAN_HandleTypeDef {
    CAN_TypeDef *Instance;
    CAN_InitTypeDef Init;
    __IO HAL_CAN_StateTypeDef State;
    __IO uint32_t ErrorCode;
} CAN_HandleTypeDef;
#define CAN_MODE_NORMAL          0x00000000U
#define CAN_MODE_LOOPBACK        0x40000000U
#define CAN_MODE_SILENT          0x80000000U
#define CAN_MODE_SILENT_LOOPBACK 0xC0000000U
#define CAN_SJW_1TQ  0x00000000U
#define CAN_SJW_2TQ  0x01000000U
#define CAN_SJW_3TQ  0x02000000U
#define CAN_SJW_4TQ  0x03000000U
#define CAN_BS1_1TQ  0x00000000U
#define CAN_BS1_2TQ  0x00010000U
#define CAN_BS1_3TQ  0x00020000U
#define CAN_BS1_4TQ  0x00030000U
#define CAN_BS1_5TQ  0x00040000U
#define CAN_BS1_6TQ  0x00050000U
#define CAN_BS1_7TQ  0x00060000U
#define CAN_BS1_8TQ  0x00070000U
#define CAN_BS1_9TQ  0x00080000U
#define CAN_BS1_10TQ 0x00090000U
#define CAN_BS1_11TQ 0x000A0000U
#define CAN_BS1_12TQ 0x000B0000U
#define CAN_BS1_13TQ 0x000C0000U
#define CAN_BS1_14TQ 0x000D0000U
#define CAN_BS1_15TQ 0x000E0000U
#define CAN_BS1_16TQ 0x000F0000U
#define CAN_BS2_1TQ  0x00000000U
#define CAN_BS2_2TQ  0x00100000U
#define CAN_BS2_3TQ  0x00200000U
#define CAN_BS2_4TQ  0x00300000U
#define CAN_BS2_5TQ  0x00400000U
#define CAN_BS2_6TQ  0x00500000U
#define CAN_BS2_7TQ  0x00600000U
#define CAN_BS2_8TQ  0x00700000U
#define CAN_ID_STD   0x00000000U
#define CAN_ID_EXT   0x00000004U
#define CAN_RTR_DATA   0x00000000U
#define CAN_RTR_REMOTE 0x00000002U
#define CAN_RX_FIFO0 0x00000000U
#define CAN_RX_FIFO1 0x00000001U
#define CAN_FILTER_FIFO0 0x00000000U
#define CAN_FILTER_FIFO1 0x00000001U
#define CAN_FILTERMODE_IDMASK  0x00000000U
#define CAN_FILTERMODE_IDLIST  0x00000001U
#define CAN_FILTERSCALE_16BIT  0x00000000U
#define CAN_FILTERSCALE_32BIT  0x00000001U
#define CAN_FILTER_DISABLE 0x00000000U
#define CAN_FILTER_ENABLE  0x00000001U
#define CAN_TX_MAILBOX0 0x00000001U
#define CAN_TX_MAILBOX1 0x00000002U
#define CAN_TX_MAILBOX2 0x00000004U
#define CAN_IT_TX_MAILBOX_EMPTY     0x00000001U
#define CAN_IT_RX_FIFO0_MSG_PENDING 0x00000002U
#define CAN_IT_RX_FIFO0_FULL        0x00000004U
#define CAN_IT_RX_FIFO0_OVERRUN     0x00000008U
#define CAN_IT_RX_FIFO1_MSG_PENDING 0x00000010U
#define CAN_IT_RX_FIFO1_FULL        0x00000020U
#define CAN_IT_RX_FIFO1_OVERRUN     0x00000040U
#define CAN_IT_WAKEUP               0x00010000U
#define CAN_IT_SLEEP_ACK            0x00020000U
#define CAN_IT_ERROR_WARNING        0x00000100U
#define CAN_IT_ERROR_PASSIVE        0x00000200U
#define CAN_IT_BUSOFF               0x00000400U
#define CAN_IT_LAST_ERROR_CODE      0x00000800U
#define CAN_IT_ERROR                0x00008000U
#define HAL_CAN_ERROR_NONE      0x00000000U
#define HAL_CAN_ERROR_EWG       0x00000001U
#define HAL_CAN_ERROR_EPV       0x00000002U
#define HAL_CAN_ERROR_BOF       0x00000004U
#define HAL_CAN_ERROR_STF       0x00000008U
#define HAL_CAN_ERROR_FOR       0x00000010U
#define HAL_CAN_ERROR_ACK       0x00000020U
#define HAL_CAN_ERROR_BR        0x00000040U
#define HAL_CAN_ERROR_BD        0x00000080U
#define HAL_CAN_ERROR_CRC       0x00000100U
#define HAL_CAN_ERROR_RX_FOV0   0x00000200U
#define HAL_CAN_ERROR_RX_FOV1   0x00000400U
#define HAL_CAN_ERROR_TX_ALST0  0x00000800U
#define HAL_CAN_ERROR_TX_TERR0  0x00001000U
#define HAL_CAN_ERROR_NOT_INITIALIZED 0x00040000U
#define HAL_CAN_ERROR_NOT_READY       0x00080000U
#define HAL_CAN_ERROR_NOT_STARTED     0x00100000U
#define HAL_CAN_ERROR_PARAM           0x00200000U
HAL_StatusTypeDef HAL_CAN_Init(CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_DeInit(CAN_HandleTypeDef *hcan);
void HAL_CAN_MspInit(CAN_HandleTypeDef *hcan);       /* weak */
void HAL_CAN_MspDeInit(CAN_HandleTypeDef *hcan);     /* weak */
HAL_StatusTypeDef HAL_CAN_ConfigFilter(CAN_HandleTypeDef *hcan, const CAN_FilterTypeDef *sFilterConfig);
HAL_StatusTypeDef HAL_CAN_Start(CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_Stop(CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_RequestSleep(CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_WakeUp(CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_AddTxMessage(CAN_HandleTypeDef *hcan, const CAN_TxHeaderTypeDef *pHeader, const uint8_t aData[], uint32_t *pTxMailbox);
HAL_StatusTypeDef HAL_CAN_AbortTxRequest(CAN_HandleTypeDef *hcan, uint32_t TxMailboxes);
uint32_t HAL_CAN_GetTxMailboxesFreeLevel(const CAN_HandleTypeDef *hcan);
uint32_t HAL_CAN_IsTxMessagePending(const CAN_HandleTypeDef *hcan, uint32_t TxMailboxes);
HAL_StatusTypeDef HAL_CAN_GetRxMessage(CAN_HandleTypeDef *hcan, uint32_t RxFifo, CAN_RxHeaderTypeDef *pHeader, uint8_t aData[]);
uint32_t HAL_CAN_GetRxFifoFillLevel(const CAN_HandleTypeDef *hcan, uint32_t RxFifo);
HAL_StatusTypeDef HAL_CAN_ActivateNotification(CAN_HandleTypeDef *hcan, uint32_t ActiveITs);
HAL_StatusTypeDef HAL_CAN_DeactivateNotification(CAN_HandleTypeDef *hcan, uint32_t InactiveITs);
HAL_CAN_StateTypeDef HAL_CAN_GetState(const CAN_HandleTypeDef *hcan);
uint32_t HAL_CAN_GetError(const CAN_HandleTypeDef *hcan);
HAL_StatusTypeDef HAL_CAN_ResetError(CAN_HandleTypeDef *hcan);
void HAL_CAN_IRQHandler(CAN_HandleTypeDef *hcan);
void HAL_CAN_TxMailbox0CompleteCallback(CAN_HandleTypeDef *hcan);   /* weak */
void HAL_CAN_TxMailbox1CompleteCallback(CAN_HandleTypeDef *hcan);   /* weak */
void HAL_CAN_TxMailbox2CompleteCallback(CAN_HandleTypeDef *hcan);   /* weak */
void HAL_CAN_RxFifo0MsgPendingCallback(CAN_HandleTypeDef *hcan);    /* weak */
void HAL_CAN_RxFifo0FullCallback(CAN_HandleTypeDef *hcan);          /* weak */
void HAL_CAN_RxFifo1MsgPendingCallback(CAN_HandleTypeDef *hcan);    /* weak */
void HAL_CAN_RxFifo1FullCallback(CAN_HandleTypeDef *hcan);          /* weak */
void HAL_CAN_ErrorCallback(CAN_HandleTypeDef *hcan);                /* weak */
/* TEC/REC đọc qua (hcan->Instance->ESR >> 16) & 0xFF, >> 24 như thanh ghi thật */

#if defined(VHAL_HAS_FDCAN)
#include "stm32g4_fdcan.h"   /* M5 (40.3): FDCAN chỉ khung classic, qua bus CAN của VHAL */
#endif

/* ---- SysTick (CMSIS) --------------------------------------------------- */
/* SysTick_Config(ticks): ngắt SysTick mỗi ticks chu kỳ HCLK, gọi SysTick_Handler()
 * (mặc định weak: HAL_IncTick). Dùng cho code kiểu thanh ghi tự đếm tick. */
uint32_t SysTick_Config(uint32_t ticks);
uint32_t HAL_SYSTICK_Config(uint32_t TicksNumb);
void SysTick_Handler(void);

#ifdef __cplusplus
}
#endif

#endif /* STM32F4XX_HAL_H */
