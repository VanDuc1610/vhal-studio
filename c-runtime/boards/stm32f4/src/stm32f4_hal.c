/*
 * stm32f4_hal.c — Cài đặt shim STM32F4 HAL trên VHAL (NUCLEO-F446RE / F411RE).
 * Sơ đồ chân phải khớp c-runtime/boards/boards.json.
 */
#include "stm32f4xx_hal.h"
#include "vhal_port.h"
#include "vhal_wiring.h"

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- Khối "thanh ghi" -------------------------------------------------- */
/* Trang thanh ghi người dùng thấy (GPIOx, SysTick) — xem stm32f4_regs.c. Shim KHÔNG đọc/ghi
 * trực tiếp trang này: trạng thái thật nằm ở s_shadow, đẩy lên trang qua regs_publish(). */
vhal_stm32_regs_t vhal_stm32_regs __attribute__((aligned(4096)));
RCC_TypeDef   vhal_stm32_rcc;
static GPIO_TypeDef s_shadow[8];
void vhal_stm32__regs_write(size_t off, const void *src, size_t len);   /* stm32f4_regs.c */
USART_TypeDef vhal_stm32_usart[6];
ADC_TypeDef   vhal_stm32_adc[3];
TIM_TypeDef   vhal_stm32_tim[14];
I2C_TypeDef   vhal_stm32_i2c[3];

#if defined(VHAL_STM32G0)
#  define VHAL_MAX_SYSCLK 64000000U
#  define VHAL_CHIP "STM32G071RB"
#  define RESET_HZ 16000000U  /* G0 khởi động bằng HSI16 / HSIDIV 1 */
#elif defined(VHAL_STM32G4)
#  define VHAL_MAX_SYSCLK 170000000U
#  if defined(STM32G474xx)
#    define VHAL_CHIP "STM32G474RE"
#  else
#    define VHAL_CHIP "STM32G431RB"
#  endif
#  define RESET_HZ 16000000U  /* G4 khởi động bằng HSI16 */
#elif defined(VHAL_STM32H5)
#  define VHAL_MAX_SYSCLK 250000000U
#  define VHAL_CHIP "STM32H563ZI"
#  define RESET_HZ 32000000U  /* H5 khởi động bằng HSI 64 MHz / HSIDIV 2 */
#elif defined(VHAL_STM32H7)
#  define VHAL_MAX_SYSCLK 480000000U
#  define VHAL_CHIP "STM32H743ZI"
#  define RESET_HZ 64000000U  /* H7 khởi động bằng HSI 64 MHz */
#elif defined(VHAL_STM32L4)
#  define VHAL_MAX_SYSCLK 80000000U
#  define VHAL_CHIP "STM32L476RG"
#  define RESET_HZ 4000000U  /* L4 khởi động bằng MSI 4 MHz */
#elif defined(VHAL_STM32F1)
#  define VHAL_MAX_SYSCLK 72000000U
#  define VHAL_CHIP "STM32F103C8"
#  define RESET_HZ 8000000U  /* F1 khởi động bằng HSI 8 MHz */
#elif defined(VHAL_BOARD_NUCLEO_F411RE)
#  define VHAL_MAX_SYSCLK 100000000U
#  define VHAL_CHIP "STM32F411RE"
#  define RESET_HZ 16000000U
#else
#  define VHAL_MAX_SYSCLK 180000000U
#  define VHAL_CHIP "STM32F446RE"
#  define RESET_HZ 16000000U
#endif
#if defined(VHAL_STM32F1)
#define HSI_HZ 8000000U
#elif defined(VHAL_STM32HX)
#define HSI_HZ 64000000U
#define CSI_HZ 4000000U
#else
#define HSI_HZ 16000000U
#endif
#if defined(VHAL_STM32G4)
#define HSE_HZ 24000000U     /* NUCLEO-G431RB/G474RE: thạch anh 24 MHz (X3) */
#else
#define HSE_HZ 8000000U      /* Nucleo: HSE bypass 8 MHz từ ST-LINK MCO; Blue Pill: thạch anh 8 MHz */
#endif

uint32_t SystemCoreClock = RESET_HZ;

/* ---- Sơ đồ chân: đấu dây đọc từ VHAL_WIRING (vhal_wiring.h, PROJECT_SPEC 13.5) ---- */
typedef struct { uint8_t port, pin; } pin_ref_t;
#define PID(port, pin) ((int)(port) * 16 + (int)(pin))
static pin_ref_t ref_of(int id) { pin_ref_t r; r.port = (uint8_t)(id / 16); r.pin = (uint8_t)(id % 16); return r; }

/* (port, pin, tim, ch, af): kênh timer xuất được PWM — khớp boards/gen_pins.py (STM32_TIM).
 * tim = số thứ tự ô trong vhal_stm32_tim + 1 (L4: TIM15/16/17 nằm ở ô của TIM9/10/11). */
#if defined(VHAL_STM32G0)
/* M5: STM32G071 (khớp boards/gen_pins.py G0_TIM). TIM14 ô 14, TIM15/16/17 ô 9/10/11 như L4. */
#define T14 14
#define T15 9
#define T16 10
#define T17 11
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 2}, {0, 1, 2, 2, 2}, {0, 2, 2, 3, 2}, {0, 3, 2, 4, 2}, {0, 2, T15, 1, 5}, {0, 3, T15, 2, 5},
    {0, 4, T14, 1, 4}, {0, 5, 2, 1, 2}, {0, 6, 3, 1, 1}, {0, 6, T16, 1, 5}, {0, 7, 3, 2, 1}, {0, 7, T14, 1, 4},
    {0, 7, T17, 1, 5}, {0, 8, 1, 1, 2}, {0, 9, 1, 2, 2}, {0, 10, 1, 3, 2}, {0, 11, 1, 4, 2}, {0, 15, 2, 1, 2},
    {1, 0, 3, 3, 1}, {1, 1, 3, 4, 1}, {1, 1, T14, 1, 0}, {1, 3, 1, 2, 1}, {1, 3, 2, 2, 2}, {1, 4, 3, 1, 1},
    {1, 5, 3, 2, 1}, {1, 6, 1, 3, 1}, {1, 8, T16, 1, 2}, {1, 9, T17, 1, 2}, {1, 10, 2, 3, 2}, {1, 11, 2, 4, 2},
    {1, 14, T15, 1, 5}, {1, 15, T15, 2, 5},
    {2, 6, 3, 1, 1}, {2, 6, 2, 3, 2}, {2, 7, 3, 2, 1}, {2, 7, 2, 4, 2}, {2, 8, 3, 3, 1}, {2, 8, 1, 1, 2},
    {2, 9, 3, 4, 1}, {2, 9, 1, 2, 2},
};
/* ADC1_INn -> chân (G071: IN0..7 = PA0..7, IN8/9/10 = PB0/1/2, IN11 = PB10, IN15/16 = PB11/12, IN17/18 = PC4/5) */
#define VHAL_ADC_NCH 19
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    PID(0, 0), PID(0, 1), PID(0, 2), PID(0, 3), PID(0, 4), PID(0, 5), PID(0, 6), PID(0, 7), PID(1, 0), PID(1, 1),
    PID(1, 2), PID(1, 10), -1, -1, -1, PID(1, 11), PID(1, 12), PID(2, 4), PID(2, 5)
};
#elif defined(VHAL_STM32G4)
/* M5: STM32G431/G474 (khớp boards/gen_pins.py G4_TIM). TIM15/16/17 ô 9/10/11 như L4, TIM8 ô 8. */
#define T15 9
#define T16 10
#define T17 11
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 1}, {0, 1, 2, 2, 1}, {0, 2, 2, 3, 1}, {0, 3, 2, 4, 1}, {0, 2, T15, 1, 9}, {0, 3, T15, 2, 9},
    {0, 4, 3, 2, 2}, {0, 5, 2, 1, 1}, {0, 6, 3, 1, 2}, {0, 6, T16, 1, 1}, {0, 7, 3, 2, 2}, {0, 7, T17, 1, 1},
    {0, 8, 1, 1, 6}, {0, 9, 1, 2, 6}, {0, 10, 1, 3, 6}, {0, 11, 1, 4, 11}, {0, 11, 4, 1, 10},
    {0, 12, 4, 2, 10}, {0, 12, T16, 1, 1}, {0, 15, 2, 1, 1},
    {1, 0, 3, 3, 2}, {1, 1, 3, 4, 2}, {1, 3, 2, 2, 1}, {1, 4, 3, 1, 2}, {1, 4, T16, 1, 1}, {1, 5, 3, 2, 2},
    {1, 5, T17, 1, 10}, {1, 6, 4, 1, 2}, {1, 7, 4, 2, 2}, {1, 8, 4, 3, 2}, {1, 8, T16, 1, 1}, {1, 9, 4, 4, 2},
    {1, 9, T17, 1, 1}, {1, 10, 2, 3, 1}, {1, 11, 2, 4, 1}, {1, 14, T15, 1, 1}, {1, 15, T15, 2, 1},
    {2, 0, 1, 1, 2}, {2, 1, 1, 2, 2}, {2, 2, 1, 3, 2}, {2, 3, 1, 4, 2},
    {2, 6, 3, 1, 2}, {2, 6, 8, 1, 4}, {2, 7, 3, 2, 2}, {2, 7, 8, 2, 4}, {2, 8, 3, 3, 2}, {2, 8, 8, 3, 4},
    {2, 9, 3, 4, 2}, {2, 9, 8, 4, 6},
};
/* ADC1_INn -> chân (G431/G474: IN1..4 = PA0..3, IN5 = PB14, IN6..9 = PC0..3, IN10 = PF0, IN11 = PB12,
 * IN12 = PB1, IN14 = PB11, IN15 = PB0) */
#define VHAL_ADC_NCH 16
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    -1, PID(0, 0), PID(0, 1), PID(0, 2), PID(0, 3), PID(1, 14), PID(2, 0), PID(2, 1), PID(2, 2), PID(2, 3),
    PID(5, 0), PID(1, 12), PID(1, 1), -1, PID(1, 11), PID(1, 0)
};
#elif defined(VHAL_STM32HX)
/* M6: STM32H743 / H563 (khớp boards/gen_pins.py H7_TIM; H563 dùng cùng bảng, 41.10). TIM15/16/17 ô 9/10/11 như L4, TIM8 ô 8, TIM12/13/14 ô 12/13/14. */
#define T15 9
#define T16 10
#define T17 11
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 1}, {0, 0, 5, 1, 2}, {0, 1, 2, 2, 1}, {0, 1, 5, 2, 2}, {0, 2, 2, 3, 1}, {0, 2, 5, 3, 2},
    {0, 2, T15, 1, 4}, {0, 3, 2, 4, 1}, {0, 3, 5, 4, 2}, {0, 3, T15, 2, 4}, {0, 5, 2, 1, 1},
    {0, 6, 3, 1, 2}, {0, 6, 13, 1, 9}, {0, 7, 3, 2, 2}, {0, 7, 14, 1, 9},
    {0, 8, 1, 1, 1}, {0, 9, 1, 2, 1}, {0, 10, 1, 3, 1}, {0, 11, 1, 4, 1}, {0, 15, 2, 1, 1},
    {1, 0, 3, 3, 2}, {1, 1, 3, 4, 2}, {1, 3, 2, 2, 1}, {1, 4, 3, 1, 2}, {1, 5, 3, 2, 2},
    {1, 6, 4, 1, 2}, {1, 6, T16, 1, 1}, {1, 7, 4, 2, 2}, {1, 7, T17, 1, 1}, {1, 8, 4, 3, 2}, {1, 8, T16, 1, 1},
    {1, 9, 4, 4, 2}, {1, 9, T17, 1, 1}, {1, 10, 2, 3, 1}, {1, 11, 2, 4, 1}, {1, 14, 12, 1, 2}, {1, 15, 12, 2, 2},
    {2, 6, 3, 1, 2}, {2, 7, 3, 2, 2}, {2, 8, 3, 3, 2}, {2, 9, 3, 4, 2},
    {2, 6, 8, 1, 3}, {2, 7, 8, 2, 3}, {2, 8, 8, 3, 3}, {2, 9, 8, 4, 3},
    {3, 12, 4, 1, 2}, {3, 13, 4, 2, 2}, {3, 14, 4, 3, 2}, {3, 15, 4, 4, 2},
    {4, 5, T15, 1, 4}, {4, 6, T15, 2, 4}, {4, 9, 1, 1, 1}, {4, 11, 1, 2, 1}, {4, 13, 1, 3, 1}, {4, 14, 1, 4, 1},
    {5, 6, T16, 1, 1}, {5, 7, T17, 1, 1}, {5, 8, 13, 1, 9}, {5, 9, 14, 1, 9},
};
#if defined(VHAL_STM32H5)
/* ADC1_INPn -> chân (H563, UM3115 bảng 23-24 + DS14258: INP0/1 = PA0/PA1, INP2 = PF11, INP3 = PA6, INP4 = PC4,
 * INP5 = PB1, INP6 = PF12, INP7 = PA7, INP8 = PC5, INP9 = PB0, INP10..13 = PC0..3, INP14/15 = PA2/PA3,
 * INP18/19 = PA4/PA5). ADC2 (PF13, PF14) chưa mô phỏng. */
#define VHAL_ADC_NCH 20
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    PID(0, 0), PID(0, 1), PID(5, 11), PID(0, 6), PID(2, 4), PID(1, 1), PID(5, 12), PID(0, 7), PID(2, 5), PID(1, 0),
    PID(2, 0), PID(2, 1), PID(2, 2), PID(2, 3), PID(0, 2), PID(0, 3), -1, -1, PID(0, 4), PID(0, 5)
};
#else
/* ADC12_INPn -> chân (H743: INP3 = PA6, INP4 = PC4, INP5 = PB1, INP7 = PA7, INP8 = PC5, INP9 = PB0, INP10..13 =
 * PC0..3, INP14/15 = PA2/PA3, INP16/17 = PA0/PA1, INP18/19 = PA4/PA5). ADC3 (PF10, ...) chưa mô phỏng. */
#define VHAL_ADC_NCH 20
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    -1, -1, -1, PID(0, 6), PID(2, 4), PID(1, 1), -1, PID(0, 7), PID(2, 5), PID(1, 0),
    PID(2, 0), PID(2, 1), PID(2, 2), PID(2, 3), PID(0, 2), PID(0, 3), PID(0, 0), PID(0, 1), PID(0, 4), PID(0, 5)
};
#endif
#elif defined(VHAL_STM32L4)
#define T15 9
#define T16 10
#define T17 11
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 1}, {0, 0, 5, 1, 2}, {0, 1, 2, 2, 1}, {0, 1, 5, 2, 2}, {0, 2, 2, 3, 1}, {0, 2, 5, 3, 2},
    {0, 2, T15, 1, 14}, {0, 3, 2, 4, 1}, {0, 3, 5, 4, 2}, {0, 3, T15, 2, 14}, {0, 5, 2, 1, 1},
    {0, 6, 3, 1, 2}, {0, 6, T16, 1, 14}, {0, 7, 3, 2, 2}, {0, 7, T17, 1, 14},
    {0, 8, 1, 1, 1}, {0, 9, 1, 2, 1}, {0, 10, 1, 3, 1}, {0, 11, 1, 4, 1}, {0, 15, 2, 1, 1},
    {1, 0, 3, 3, 2}, {1, 1, 3, 4, 2}, {1, 3, 2, 2, 1}, {1, 4, 3, 1, 2}, {1, 5, 3, 2, 2},
    {1, 6, 4, 1, 2}, {1, 7, 4, 2, 2}, {1, 8, 4, 3, 2}, {1, 8, T16, 1, 14}, {1, 9, 4, 4, 2},
    {1, 9, T17, 1, 14}, {1, 10, 2, 3, 1}, {1, 11, 2, 4, 1}, {1, 14, T15, 1, 14}, {1, 15, T15, 2, 14},
    {2, 6, 3, 1, 2}, {2, 7, 3, 2, 2}, {2, 8, 3, 3, 2}, {2, 9, 3, 4, 2},
    {2, 6, 8, 1, 3}, {2, 7, 8, 2, 3}, {2, 8, 8, 3, 3}, {2, 9, 8, 4, 3},
};
/* ADC123_INn -> chân (L476: IN1..4 = PC0..3, IN5..12 = PA0..7, IN13/14 = PC4/5, IN15/16 = PB0/1; IN0 = VREFINT) */
#define VHAL_ADC_NCH 17
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    -1, PID(2, 0), PID(2, 1), PID(2, 2), PID(2, 3), PID(0, 0), PID(0, 1), PID(0, 2), PID(0, 3),
    PID(0, 4), PID(0, 5), PID(0, 6), PID(0, 7), PID(2, 4), PID(2, 5), PID(1, 0), PID(1, 1)
};
#elif defined(VHAL_STM32F1)
/* F103 (khớp boards/gen_pins.py F103_TIM): af = 0 mặc định, 1 = remap. F1 không có số AF trên chân, nên khi tìm
 * chân của kênh timer chỉ cần chân đã cấu hình AF (xem tim_pin_of). */
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 0}, {0, 1, 2, 2, 0}, {0, 2, 2, 3, 0}, {0, 3, 2, 4, 0},
    {0, 6, 3, 1, 0}, {0, 7, 3, 2, 0}, {1, 0, 3, 3, 0}, {1, 1, 3, 4, 0},
    {0, 8, 1, 1, 0}, {0, 9, 1, 2, 0}, {0, 10, 1, 3, 0}, {0, 11, 1, 4, 0},
    {1, 6, 4, 1, 0}, {1, 7, 4, 2, 0}, {1, 8, 4, 3, 0}, {1, 9, 4, 4, 0},
    {0, 15, 2, 1, 1}, {1, 3, 2, 2, 1}, {1, 10, 2, 3, 1}, {1, 11, 2, 4, 1}, {1, 4, 3, 1, 1}, {1, 5, 3, 2, 1},
};
/* ADC12_INn -> chân (F103: IN0..7 = PA0..7, IN8/9 = PB0/1; IN10..15 = PC0..5 không có trên gói 48 chân) */
#define VHAL_ADC_NCH 10
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    PID(0, 0), PID(0, 1), PID(0, 2), PID(0, 3), PID(0, 4), PID(0, 5), PID(0, 6), PID(0, 7), PID(1, 0), PID(1, 1)
};
#else
static const struct { uint8_t port, pin, tim, ch, af; } k_pwm_map[] = {
    {0, 0, 2, 1, 1}, {0, 0, 5, 1, 2}, {0, 1, 2, 2, 1}, {0, 1, 5, 2, 2}, {0, 5, 2, 1, 1},
    {0, 6, 3, 1, 2}, {0, 7, 3, 2, 2}, {0, 8, 1, 1, 1}, {0, 9, 1, 2, 1}, {0, 10, 1, 3, 1},
    {0, 11, 1, 4, 1}, {0, 15, 2, 1, 1},
    {1, 0, 3, 3, 2}, {1, 1, 3, 4, 2}, {1, 3, 2, 2, 1}, {1, 4, 3, 1, 2}, {1, 5, 3, 2, 2},
    {1, 6, 4, 1, 2}, {1, 7, 4, 2, 2}, {1, 8, 4, 3, 2}, {1, 8, 10, 1, 3}, {1, 9, 4, 4, 2},
    {1, 9, 11, 1, 3}, {1, 10, 2, 3, 1},
    {2, 6, 3, 1, 2}, {2, 7, 3, 2, 2}, {2, 8, 3, 3, 2}, {2, 9, 3, 4, 2},
#if !defined(VHAL_STM32F4_LITE)          /* F411/F401 không có TIM8, TIM12..14 */
    {0, 6, 13, 1, 9}, {0, 7, 14, 1, 9}, {1, 14, 12, 1, 9}, {1, 15, 12, 2, 9},
    {2, 6, 8, 1, 3}, {2, 7, 8, 2, 3}, {2, 8, 8, 3, 3}, {2, 9, 8, 4, 3},
#endif
#if defined(VHAL_BOARD_STM32F407G_DISC1)   /* M1 (36.2): cổng D/E của gói 100 chân */
    {3, 12, 4, 1, 2}, {3, 13, 4, 2, 2}, {3, 14, 4, 3, 2}, {3, 15, 4, 4, 2},
    {4, 9, 1, 1, 1}, {4, 11, 1, 2, 1}, {4, 13, 1, 3, 1}, {4, 14, 1, 4, 1}, {4, 5, 9, 1, 3}, {4, 6, 9, 2, 3},
    {0, 2, 2, 3, 1}, {0, 3, 2, 4, 1}, {0, 2, 5, 3, 2}, {0, 3, 5, 4, 2}, {0, 2, 9, 1, 3}, {0, 3, 9, 2, 3},
    {1, 11, 2, 4, 1},
#endif
};
/* ADC1_INn -> chân (giống nhau ở F446/F411) */
#define VHAL_ADC_NCH 16
static const int8_t k_adc_ch_pin[VHAL_ADC_NCH] = {
    PID(0, 0), PID(0, 1), PID(0, 2), PID(0, 3), PID(0, 4), PID(0, 5), PID(0, 6), PID(0, 7),
    PID(1, 0), PID(1, 1), PID(2, 0), PID(2, 1), PID(2, 2), PID(2, 3), PID(2, 4), PID(2, 5)
};
#endif /* bảng chân F4 / L4 / F1 */
#define BUZZER_ACTIVE_HZ 2000u   /* GPIO mức cao = buzzer chủ động */

enum { M_INPUT = 0, M_OUTPUT = 1, M_AF = 2, M_ANALOG = 3 };
enum { EDGE_RISING = 1, EDGE_FALLING = 2 };

typedef struct {
    uint8_t configured, mode, pull, it_edges, af, pwm_driven;
} pin_state_t;

static pin_state_t   s_pin[8][16];
static uint8_t       s_irq_enabled[128];
static vhal_mutex_t *s_mtx;       /* ODR + trạng thái chân */

static uint32_t s_sysclk = RESET_HZ, s_hclk = RESET_HZ, s_pclk1 = RESET_HZ, s_pclk2 = RESET_HZ;
static uint32_t s_apb1_div = 1, s_apb2_div = 1;
static uint32_t s_pll_p_hz, s_pll_r_hz;

static void ensure_init(void)
{
    if (s_mtx == NULL) s_mtx = vhal_mutex_create();
}

static int port_of(const GPIO_TypeDef *g)
{
    ptrdiff_t i = g - vhal_stm32_regs.r.port;
    return (g != NULL && i >= 0 && i < 8) ? (int)i : -1;
}

static void pin_name(char out[8], int port, int pin)
{
    out[0] = 'P';
    out[1] = (char)('A' + port);
    if (pin >= 10) {
        out[2] = '1';
        out[3] = (char)('0' + pin - 10);
        out[4] = '\0';
    } else {
        out[2] = (char)('0' + pin);
        out[3] = '\0';
    }
}

static int led_index(int port, int pin)     { return vhal_wiring_led(PID(port, pin)); }
static int btn_index(int port, int pin)     { return vhal_wiring_btn(PID(port, pin)); }
static int adc_pin_index(int port, int pin) { return vhal_wiring_adc(PID(port, pin)); }
static int is_id(int id, int port, int pin) { return id >= 0 && id == PID(port, pin); }
static int is_mapped(int port, int pin)     { return vhal_wiring_used(PID(port, pin)); }
/* ADC_CHANNEL_n -> chỉ số biến trở ảo (adc ch trong giao thức), -1 nếu kênh không nối */
static int adc_channel_index(uint32_t ch)   { return ch < VHAL_ADC_NCH ? vhal_wiring_adc(k_adc_ch_pin[ch]) : -1; }

/* Mức thật trên dây open-drain có kéo lên của module: chân không lái = 1. */
static int line_level(int id)
{
    pin_ref_t r = ref_of(id);
    const pin_state_t *ps;
    if (id < 0) return 1;
    ps = &s_pin[r.port][r.pin];
    if (ps->configured && ps->mode == M_OUTPUT) return (int)((s_shadow[r.port].ODR >> r.pin) & 1u);
    return 1;
}

/* Chân đang LÁI dây: push-pull (mọi mức) hoặc open-drain mức 0. Open-drain mức 1 = nhả dây. */
static int pin_driving(int port, int pin)
{
    const pin_state_t *ps = &s_pin[port][pin];
    if (!ps->configured || ps->mode != M_OUTPUT || ps->pwm_driven) return 0;
    return !((s_shadow[port].OTYPER >> pin) & 1u) || !((s_shadow[port].ODR >> pin) & 1u);
}

/* Mức chân do mô hình thiết bị lái (DHT, ECHO của HC-SR04); 0 nếu không phải chân mô hình. */
static int model_level(int port, int pin, int *lv)
{
    if (pin_driving(port, pin)) return 0;
    return vhal_periph_pin_in(PID(port, pin), lv);
}

static void periph_pin_changed(int port, int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    vhal_periph_pin_out(PID(port, pin), pin_driving(port, pin), (int)((s_shadow[port].ODR >> pin) & 1u));
    if (is_id(w->seg_clk, port, pin) || is_id(w->seg_dio, port, pin)) {
        vhal_tm1637_lines(line_level(w->seg_clk), line_level(w->seg_dio));
    } else if (is_id(w->buzzer, port, pin)) {
        const pin_state_t *ps = &s_pin[port][pin];
        if (ps->configured && ps->mode == M_OUTPUT && !ps->pwm_driven) {
            vhal_tone(((s_shadow[port].ODR >> pin) & 1u) ? BUZZER_ACTIVE_HZ : 0u);
        }
    }
}

static int active_low(int port, int pin)
{
    const pin_state_t *ps = &s_pin[port][pin];
    int b = btn_index(port, pin);
    if (b >= 0 && vhal_wiring()->btn_low[b] >= 0) return vhal_wiring()->btn_low[b];   /* đấu dây ghi rõ */
    if (ps->configured && ps->pull == GPIO_PULLUP) return 1;
    if (ps->configured && ps->pull == GPIO_PULLDOWN) return 0;
    return 0;
}

static void warn_unmapped(int port, int pin, const char *what)
{
    char name[8], key[48];
    pin_name(name, port, pin);
    if (vhal_link_pin_known(name)) return;                /* G2: chân có dây sang board khác */
    snprintf(key, sizeof key, "stm32:unmapped:%s", name);
    vhal_warn_once(key, "%s khong noi voi linh kien ao nao (%s bi bo qua). Xem so do chan cua board.",
                   name, what);
}

/* Xuất mức ODR hiện tại của một chân LED (nếu đang là output và không bị PWM chiếm). */
static void drive_led(int port, int pin)
{
    int led = led_index(port, pin);
    const pin_state_t *ps = &s_pin[port][pin];
    periph_pin_changed(port, pin);
    if (led < 0 || ps->pwm_driven) return;
    if (ps->configured && ps->mode == M_OUTPUT) {
        vhal_gpio_write((uint8_t)led, (s_shadow[port].ODR >> pin) & 1u);
    }
}

/* Đẩy MODER/OTYPER/PUPDR/ODR của shadow lên trang thanh ghi (BSRR luôn đọc ra 0). */
static void regs_publish(int port)
{
    GPIO_TypeDef g = s_shadow[port];
    g.BSRR = 0;
    vhal_stm32__regs_write((size_t)port * sizeof(GPIO_TypeDef), &g, sizeof g);
}

/* ---- HAL core ---------------------------------------------------------- */

__weak void HAL_MspInit(void) { }
__weak void HAL_MspDeInit(void) { }
__weak void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin) { UNUSED(GPIO_Pin); }
__weak void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim) { UNUSED(htim); }
__weak void HAL_UART_MspInit(UART_HandleTypeDef *huart) { UNUSED(huart); }
__weak void HAL_ADC_MspInit(ADC_HandleTypeDef *hadc) { UNUSED(hadc); }
__weak void HAL_TIM_Base_MspInit(TIM_HandleTypeDef *htim) { UNUSED(htim); }
__weak void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *htim) { UNUSED(htim); }
__weak void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim) { UNUSED(htim); }
__weak void HAL_I2C_MspInit(I2C_HandleTypeDef *hi2c) { UNUSED(hi2c); }

#if defined(VHAL_EXTI_EDGE_CB)
__weak void HAL_GPIO_EXTI_Rising_Callback(uint16_t GPIO_Pin) { UNUSED(GPIO_Pin); }
__weak void HAL_GPIO_EXTI_Falling_Callback(uint16_t GPIO_Pin) { UNUSED(GPIO_Pin); }
#endif
#if defined(VHAL_STM32H5)
static IRQn_Type exti_irq(int line)       /* H5: mỗi đường EXTI0..15 một IRQ */
{
    return (IRQn_Type)(EXTI0_IRQn + line);
}

static const char *exti_irq_name(int line)
{
    static const char *names[16] = { "EXTI0_IRQn", "EXTI1_IRQn", "EXTI2_IRQn", "EXTI3_IRQn", "EXTI4_IRQn",
        "EXTI5_IRQn", "EXTI6_IRQn", "EXTI7_IRQn", "EXTI8_IRQn", "EXTI9_IRQn", "EXTI10_IRQn", "EXTI11_IRQn",
        "EXTI12_IRQn", "EXTI13_IRQn", "EXTI14_IRQn", "EXTI15_IRQn" };
    return names[line & 15];
}
#elif defined(VHAL_STM32G0)
static IRQn_Type exti_irq(int line)       /* G0: EXTI0_1 / EXTI2_3 / EXTI4_15 */
{
    return line <= 1 ? EXTI0_1_IRQn : line <= 3 ? EXTI2_3_IRQn : EXTI4_15_IRQn;
}

static const char *exti_irq_name(int line)
{
    return line <= 1 ? "EXTI0_1_IRQn" : line <= 3 ? "EXTI2_3_IRQn" : "EXTI4_15_IRQn";
}
#else
static IRQn_Type exti_irq(int line)
{
    if (line <= 4) return (IRQn_Type)(EXTI0_IRQn + line);
    if (line <= 9) return EXTI9_5_IRQn;
    return EXTI15_10_IRQn;
}

static const char *exti_irq_name(int line)
{
    static const char *names[] = { "EXTI0_IRQn", "EXTI1_IRQn", "EXTI2_IRQn", "EXTI3_IRQn", "EXTI4_IRQn" };
    if (line <= 4) return names[line];
    return line <= 9 ? "EXTI9_5_IRQn" : "EXTI15_10_IRQn";
}
#endif

static void exti_edge(int port, int pin, int level);

/* Gọi từ luồng đọc stdin khi nút đổi trạng thái: giả lập ngắt EXTI. */
static void button_hook(uint8_t id, uint8_t pressed, void *ctx)
{
    int port, pin;
    (void)ctx;
    if (id >= vhal_wiring()->nbtn) return;
    port = ref_of(vhal_wiring()->btn[id]).port;
    pin = ref_of(vhal_wiring()->btn[id]).pin;
    exti_edge(port, pin, pressed ^ active_low(port, pin));
}

/* F6 (21.3): chân do mô hình lái (encoder) đổi mức -> EXTI như nút */
static void pin_hook(int id, int level, void *ctx)
{
    (void)ctx;
    if (id >= 0) exti_edge(ref_of(id).port, ref_of(id).pin, level);
}

static void exti_edge(int port, int pin, int level)
{
    int edge;
    const pin_state_t *ps = &s_pin[port][pin];
    if (!ps->configured || ps->it_edges == 0) return;
    edge = level ? EDGE_RISING : EDGE_FALLING;
    if (!(ps->it_edges & edge)) return;
    if (!s_irq_enabled[exti_irq(pin)]) {
        char key[40];
        snprintf(key, sizeof key, "stm32:nvic:exti%d", pin);
        vhal_warn_once(key, "EXTI%d da cau hinh ngat nhung NVIC chua bat: goi HAL_NVIC_EnableIRQ(%s)",
                       pin, exti_irq_name(pin));
        return;
    }
    vhal_isr_enter();
#if defined(VHAL_EXTI_EDGE_CB)
    if (level) HAL_GPIO_EXTI_Rising_Callback((uint16_t)(1u << pin));       /* G0/H5: callback theo cạnh */
    else HAL_GPIO_EXTI_Falling_Callback((uint16_t)(1u << pin));
#else
    HAL_GPIO_EXTI_Callback((uint16_t)(1u << pin));
#endif
    vhal_isr_exit();
}

HAL_StatusTypeDef HAL_Init(void)
{
    ensure_init();
    vhal_stm32_regs_install();
    vhal_init();
    vhal_set_button_hook(button_hook, NULL);
    vhal_set_pin_hook(pin_hook, NULL);
    vhal_cfg_clock(s_sysclk, s_hclk, s_pclk1, s_pclk2);      /* H2: clock khởi động */
    HAL_MspInit();
    return HAL_OK;
}

HAL_StatusTypeDef HAL_DeInit(void) { HAL_MspDeInit(); return HAL_OK; }

void HAL_Delay(uint32_t Delay)
{
    uint32_t wait = Delay;
    if (wait < HAL_MAX_DELAY) wait += 1U;   /* như HAL thật: tối thiểu Delay+1 tick */
    vhal_delay_ms(wait);
}

uint32_t HAL_GetTick(void) { vhal_warn_flush(); return vhal_millis(); }
void HAL_IncTick(void) { }

/* PRIMASK: __disable_irq chặn mọi ISR cho tới __enable_irq (không lồng). */
static _Thread_local int t_primask;
void vhal_stm32_disable_irq(void)
{
    if (!t_primask) {
        t_primask = 1;
        vhal_isr_enter();
    }
}
void vhal_stm32_enable_irq(void)
{
    if (t_primask) {
        t_primask = 0;
        vhal_isr_exit();
    }
}

/* ---- SysTick (mô hình thanh ghi CTRL/LOAD/VAL) -------------------------- */
__weak void SysTick_Handler(void) { HAL_IncTick(); }
static vhal_ptimer_t *s_systick;
static struct { uint32_t ctrl, load; uint64_t t0, read_wraps; } s_st;
static void systick_isr(void *arg) { (void)arg; SysTick_Handler(); }

static uint64_t systick_hz(void)
{
    uint64_t f = SystemCoreClock ? SystemCoreClock : 16000000U;
    return (s_st.ctrl & 4U) ? f : f / 8U;              /* CLKSOURCE: 1 = HCLK, 0 = HCLK/8 */
}

static uint64_t systick_elapsed_ticks(void)
{
    uint64_t us = vhal_now_us() - s_st.t0, f = systick_hz();
    return (us / 1000000U) * f + (us % 1000000U) * f / 1000000U;
}

/* Áp CTRL/LOAD mới: chạy lại bộ đếm, bật/tắt ngắt SysTick. */
static void systick_apply(uint32_t ctrl, uint32_t load, int restart)
{
    int was_on = (s_st.ctrl & 1U) != 0;
    s_st.ctrl = ctrl & 7U;
    s_st.load = load & 0x00FFFFFFU;
    if (restart || !was_on) {
        s_st.t0 = vhal_now_us();
        s_st.read_wraps = 0;
    }
    if (s_systick == NULL) s_systick = vhal_ptimer_create(systick_isr, NULL, 1);
    if ((s_st.ctrl & 3U) == 3U && s_st.load > 0) {
        uint64_t f = systick_hz(), ticks = (uint64_t)s_st.load + 1U;
        uint64_t us = (ticks * 1000000U + f / 2U) / f, now = vhal_now_us(), first;
        if (us == 0) us = 1U;
        /* Lần tràn kế tiếp SAU bây giờ (bật TICKINT khi bộ đếm đang chạy: không bắn bù). */
        first = s_st.t0 + ((now - s_st.t0) / us + 1U) * us;
        vhal_ptimer_start_abs(s_systick, first, us, 1);
    } else {
        vhal_ptimer_stop(s_systick);
    }
}

uint32_t SysTick_Config(uint32_t ticks)
{
    SysTick_Type r;
    if (ticks == 0 || ticks > 0x01000000U) return 1U;   /* như CMSIS: LOAD 24 bit */
    systick_apply(7U, ticks - 1U, 1);                    /* CLKSOURCE | TICKINT | ENABLE */
    r.CTRL = 7U; r.LOAD = ticks - 1U; r.VAL = 0; r.CALIB = 0;
    vhal_stm32__regs_write(offsetof(vhal_stm32_regs_t, r.systick), &r, sizeof r);
    return 0U;
}
uint32_t HAL_SYSTICK_Config(uint32_t TicksNumb) { return SysTick_Config(TicksNumb); }
void HAL_SuspendTick(void) { }
void HAL_ResumeTick(void) { }
uint32_t HAL_GetHalVersion(void) { return 0x01080300U; }
void SystemInit(void) { }
void SystemCoreClockUpdate(void) { SystemCoreClock = s_hclk; }

void HAL_NVIC_SetPriorityGrouping(uint32_t PriorityGroup) { UNUSED(PriorityGroup); }
void HAL_NVIC_SetPriority(IRQn_Type IRQn, uint32_t PreemptPriority, uint32_t SubPriority)
{
    UNUSED(IRQn); UNUSED(PreemptPriority); UNUSED(SubPriority);
}
void HAL_NVIC_EnableIRQ(IRQn_Type IRQn)  { if (IRQn >= 0 && IRQn < 128) s_irq_enabled[IRQn] = 1; }
void HAL_NVIC_DisableIRQ(IRQn_Type IRQn) { if (IRQn >= 0 && IRQn < 128) s_irq_enabled[IRQn] = 0; }

/* ---- RCC --------------------------------------------------------------- */

#if defined(VHAL_STM32H7)
/* M6 (41.3/41.9): H7 HSI 64 MHz / HSIDIV, CSI 4 MHz, HSE 8 MHz; PLL1: VCO = src / DIVM1 * DIVN1, SYSCLK = VCO / DIVP1.
 * HCLK = SYSCLK / D1CPRE / HPRE; PCLK1/2 (APB1/2) = HCLK / D2PPRE1/2; PCLK3 (APB3) = HCLK / D1PPRE; PCLK4 = HCLK / D3PPRE. */
static uint32_t s_hsi_hz = HSI_HZ;
static uint32_t s_pclk3 = RESET_HZ, s_pclk4 = RESET_HZ;
static uint32_t s_vos = 3U;                       /* reset: VOS3 */
uint32_t vhal_stm32_fdcan_clksel = RCC_FDCANCLKSOURCE_HSE;   /* reset FDCANSEL = hse_ck */
uint32_t vhal_stm32_pllq_hz, vhal_stm32_pll2q_hz, vhal_stm32_hse_on;

static uint32_t h7_src_hz(uint32_t src)
{
    return src == RCC_PLLSOURCE_HSE ? HSE_HZ : src == RCC_PLLSOURCE_CSI ? CSI_HZ : s_hsi_hz;
}

HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *o)
{
    if (o == NULL) return HAL_ERROR;
    if ((o->OscillatorType & RCC_OSCILLATORTYPE_HSI) && (o->HSIState & 1U)) s_hsi_hz = HSI_HZ >> ((o->HSIState >> 3) & 3U);
    if (o->OscillatorType & RCC_OSCILLATORTYPE_HSE) vhal_stm32_hse_on = o->HSEState != RCC_HSE_OFF;
    if (o->PLL.PLLState == RCC_PLL_ON) {
        uint32_t src = h7_src_hz(o->PLL.PLLSource);
        uint64_t vco;
        if (o->PLL.PLLM < 1 || o->PLL.PLLM > 63 || o->PLL.PLLN < 4 || o->PLL.PLLN > 512 || o->PLL.PLLP == 0
            || (o->PLL.PLLP > 1 && (o->PLL.PLLP & 1U)) || o->PLL.PLLP > 128) {
            vhal_warn_once("stm32:pll", "Thong so PLL1 khong hop le (DIVM1=%lu DIVN1=%lu DIVP1=%lu; DIVP1 = 1 hoac so chan)",
                           (unsigned long)o->PLL.PLLM, (unsigned long)o->PLL.PLLN, (unsigned long)o->PLL.PLLP);
            return HAL_ERROR;
        }
        vco = (uint64_t)src / o->PLL.PLLM * o->PLL.PLLN;
        s_pll_p_hz = (uint32_t)(vco / o->PLL.PLLP);
        s_pll_r_hz = o->PLL.PLLR ? (uint32_t)(vco / o->PLL.PLLR) : 0;
        vhal_stm32_pllq_hz = o->PLL.PLLQ ? (uint32_t)(vco / o->PLL.PLLQ) : 0;
    } else if (o->PLL.PLLState == RCC_PLL_OFF) {
        s_pll_p_hz = s_pll_r_hz = vhal_stm32_pllq_hz = 0;
    }
    return HAL_OK;
}

static uint32_t ahb_div(uint32_t v)                   /* HPRE / D1CPRE: 1000..1111 = 2,4,8,16,64,128,256,512 */
{
    static const uint32_t t8[8] = { 2, 4, 8, 16, 64, 128, 256, 512 };
    return (v & 0x8U) ? t8[v & 7U] : 1U;
}

static uint32_t apb_div(uint32_t v)                   /* DxPPRE: 100..111 = 2,4,8,16 */
{
    static const uint32_t t4[4] = { 2, 4, 8, 16 };
    return (v & 0x4U) ? t4[v & 3U] : 1U;
}

static uint32_t sysclk_of(uint32_t source)
{
    switch (source) {
    case RCC_SYSCLKSOURCE_CSI:    return CSI_HZ;
    case RCC_SYSCLKSOURCE_HSE:    return HSE_HZ;
    case RCC_SYSCLKSOURCE_PLLCLK: return s_pll_p_hz ? s_pll_p_hz : s_hsi_hz;
    default:                      return s_hsi_hz;
    }
}

static uint32_t vos_max_hz(uint32_t vos)
{
    static const uint32_t t[4] = { 480000000U, 400000000U, 300000000U, 200000000U };
    return t[vos & 3U];
}

void vhal_stm32_set_vos(uint32_t scale)
{
    s_vos = scale == PWR_REGULATOR_VOLTAGE_SCALE0 ? 0U : scale == PWR_REGULATOR_VOLTAGE_SCALE1 ? 1U
          : scale == PWR_REGULATOR_VOLTAGE_SCALE2 ? 2U : 3U;
}
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling) { vhal_stm32_set_vos(VoltageScaling); return HAL_OK; }
HAL_StatusTypeDef HAL_PWREx_ConfigSupply(uint32_t SupplySource) { UNUSED(SupplySource); return HAL_OK; }
void HAL_PWR_EnableBkUpAccess(void) { }
void HAL_PWR_DisableBkUpAccess(void) { }

HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p)
{
    if (p == NULL) return HAL_ERROR;
    if (p->PeriphClockSelection & RCC_PERIPHCLK_FDCAN) {
        vhal_stm32_fdcan_clksel = p->FdcanClockSelection;
        if (p->FdcanClockSelection == RCC_FDCANCLKSOURCE_PLL2) {
            uint32_t m = p->PLL2.PLL2M ? p->PLL2.PLL2M : 1U;
            uint64_t vco = (uint64_t)HSE_HZ / m * p->PLL2.PLL2N;    /* PLL2 dùng chung PLLSRC; Nucleo: HSE */
            vhal_stm32_pll2q_hz = (p->PLL2.PLL2Q && p->PLL2.PLL2N) ? (uint32_t)(vco / p->PLL2.PLL2Q) : 0;
        }
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_RCC_ClockConfig(RCC_ClkInitTypeDef *c, uint32_t FLatency)
{
    uint32_t core;
    UNUSED(FLatency);
    if (c == NULL) return HAL_ERROR;
    if (c->ClockType & RCC_CLOCKTYPE_SYSCLK) s_sysclk = sysclk_of(c->SYSCLKSource);
    core = s_sysclk / ahb_div(c->SYSCLKDivider >> 8);
    if (c->ClockType & (RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK)) s_hclk = core / ahb_div(c->AHBCLKDivider);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK1)   s_apb1_div = apb_div(c->APB1CLKDivider >> 4);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK2)   s_apb2_div = apb_div(c->APB2CLKDivider >> 8);
    s_pclk1 = s_hclk / s_apb1_div;
    s_pclk2 = s_hclk / s_apb2_div;
    if (c->ClockType & RCC_CLOCKTYPE_D1PCLK1) s_pclk3 = s_hclk / apb_div(c->APB3CLKDivider >> 4);
    if (c->ClockType & RCC_CLOCKTYPE_D3PCLK1) s_pclk4 = s_hclk / apb_div(c->APB4CLKDivider >> 4);
    SystemCoreClock = core;                          /* H7: SystemCoreClock = tần số lõi CPU (sau D1CPRE) */
    vhal_cfg_clock(s_sysclk, s_hclk, s_pclk1, s_pclk2);      /* H2: đo khi chạy */
    if (s_sysclk > vos_max_hz(s_vos)) {
        vhal_warn_once("stm32:vos", "SYSCLK %lu MHz vuot muc VOS%lu (toi da %lu MHz): goi "
                       "__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0) truoc [clock_vos]",
                       (unsigned long)(s_sysclk / 1000000U), (unsigned long)s_vos,
                       (unsigned long)(vos_max_hz(s_vos) / 1000000U));
    }
    if (s_sysclk > VHAL_MAX_SYSCLK) {
        vhal_warn_once("stm32:overclock", "SYSCLK %lu MHz vuot muc toi da cua %s (%lu MHz)",
                       (unsigned long)(s_sysclk / 1000000U), VHAL_CHIP,
                       (unsigned long)(VHAL_MAX_SYSCLK / 1000000U));
    }
    return HAL_OK;
}
uint32_t HAL_RCC_GetD3PCLK1Freq(void) { return s_pclk4; }
uint32_t HAL_RCC_GetPCLK3Freq_H7(void) { return s_pclk3; }

/* Cache / MPU: chỉ API (41.9) */
void HAL_MPU_Enable(uint32_t MPU_Control) { UNUSED(MPU_Control); }
void HAL_MPU_Disable(void) { }
void HAL_MPU_ConfigRegion(MPU_Region_InitTypeDef *MPU_Init) { UNUSED(MPU_Init); }
void SCB_EnableICache(void) { }
void SCB_DisableICache(void) { }
void SCB_InvalidateICache(void) { }
void SCB_EnableDCache(void) { }
void SCB_DisableDCache(void) { }
void SCB_InvalidateDCache(void) { }
void SCB_CleanDCache(void) { }
void SCB_CleanInvalidateDCache(void) { }
void SCB_InvalidateDCache_by_Addr(void *addr, int32_t dsize) { UNUSED(addr); UNUSED(dsize); }
void SCB_CleanDCache_by_Addr(uint32_t *addr, int32_t dsize) { UNUSED(addr); UNUSED(dsize); }
void SCB_CleanInvalidateDCache_by_Addr(uint32_t *addr, int32_t dsize) { UNUSED(addr); UNUSED(dsize); }
#elif defined(VHAL_STM32H5)
/* M6 (41.3/41.9/41.10): H5 HSI 64 MHz / HSIDIV (reset /2 = 32 MHz), CSI 4 MHz, HSE 8 MHz (bypass MCO ST-LINK);
 * PLL1: VCO = src / PLL1M * PLL1N, SYSCLK = VCO / PLL1P. HCLK = SYSCLK / HPRE; PCLK1/2/3 = HCLK / PPRE1/2/3. */
static uint32_t s_hsi_hz = HSI_HZ / 2U;
static uint32_t s_pclk3 = RESET_HZ;
static uint32_t s_vos = 3U;                       /* reset: VOS3 */
uint32_t vhal_stm32_fdcan_clksel = RCC_FDCANCLKSOURCE_HSE;   /* reset FDCANSEL = hse_ck */
uint32_t vhal_stm32_pllq_hz, vhal_stm32_pll2q_hz, vhal_stm32_hse_on;

static uint32_t h5_src_hz(uint32_t src)
{
    return src == RCC_PLL1_SOURCE_HSE ? HSE_HZ : src == RCC_PLL1_SOURCE_CSI ? CSI_HZ
         : src == RCC_PLL1_SOURCE_HSI ? s_hsi_hz : 0U;
}

HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *o)
{
    if (o == NULL) return HAL_ERROR;
    if ((o->OscillatorType & RCC_OSCILLATORTYPE_HSI) && (o->HSIState & 1U)) s_hsi_hz = HSI_HZ >> ((o->HSIDiv >> 3) & 3U);
    if (o->OscillatorType & RCC_OSCILLATORTYPE_HSE) vhal_stm32_hse_on = o->HSEState != RCC_HSE_OFF;
    if (o->PLL.PLLState == RCC_PLL_ON) {
        uint32_t src = h5_src_hz(o->PLL.PLLSource);
        uint64_t vco;
        if (src == 0U || o->PLL.PLLM < 1 || o->PLL.PLLM > 63 || o->PLL.PLLN < 4 || o->PLL.PLLN > 512
            || o->PLL.PLLP == 0 || o->PLL.PLLP > 128 || o->PLL.PLLQ > 128 || o->PLL.PLLR > 128) {
            vhal_warn_once("stm32:pll", "Thong so PLL1 khong hop le (PLL1SRC=%lu PLL1M=%lu PLL1N=%lu PLL1P=%lu)",
                           (unsigned long)o->PLL.PLLSource, (unsigned long)o->PLL.PLLM,
                           (unsigned long)o->PLL.PLLN, (unsigned long)o->PLL.PLLP);
            return HAL_ERROR;
        }
        vco = (uint64_t)src / o->PLL.PLLM * o->PLL.PLLN;
        s_pll_p_hz = (uint32_t)(vco / o->PLL.PLLP);
        s_pll_r_hz = o->PLL.PLLR ? (uint32_t)(vco / o->PLL.PLLR) : 0;
        vhal_stm32_pllq_hz = o->PLL.PLLQ ? (uint32_t)(vco / o->PLL.PLLQ) : 0;
    } else if (o->PLL.PLLState == RCC_PLL_OFF) {
        s_pll_p_hz = s_pll_r_hz = vhal_stm32_pllq_hz = 0;
    }
    return HAL_OK;
}

static uint32_t ahb_div(uint32_t v)                   /* HPRE: 1000..1111 = 2,4,8,16,64,128,256,512 */
{
    static const uint32_t t8[8] = { 2, 4, 8, 16, 64, 128, 256, 512 };
    return (v & 0x8U) ? t8[v & 7U] : 1U;
}

static uint32_t apb_div(uint32_t v)                   /* PPREx: 100..111 = 2,4,8,16 */
{
    static const uint32_t t4[4] = { 2, 4, 8, 16 };
    return (v & 0x4U) ? t4[v & 3U] : 1U;
}

static uint32_t sysclk_of(uint32_t source)
{
    switch (source) {
    case RCC_SYSCLKSOURCE_CSI:    return CSI_HZ;
    case RCC_SYSCLKSOURCE_HSE:    return HSE_HZ;
    case RCC_SYSCLKSOURCE_PLLCLK: return s_pll_p_hz ? s_pll_p_hz : s_hsi_hz;
    default:                      return s_hsi_hz;
    }
}

static uint32_t vos_max_hz(uint32_t vos)            /* DS14258: SYSCLK/HCLK tối đa theo VOS */
{
    static const uint32_t t[4] = { 250000000U, 200000000U, 150000000U, 100000000U };
    return t[vos & 3U];
}

void vhal_stm32_set_vos(uint32_t scale)
{
    s_vos = scale == PWR_REGULATOR_VOLTAGE_SCALE0 ? 0U : scale == PWR_REGULATOR_VOLTAGE_SCALE1 ? 1U
          : scale == PWR_REGULATOR_VOLTAGE_SCALE2 ? 2U : 3U;
}
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling) { vhal_stm32_set_vos(VoltageScaling); return HAL_OK; }
HAL_StatusTypeDef HAL_PWREx_ConfigSupply(uint32_t SupplySource) { UNUSED(SupplySource); return HAL_OK; }
void HAL_PWR_EnableBkUpAccess(void) { }
void HAL_PWR_DisableBkUpAccess(void) { }

HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p)
{
    if (p == NULL) return HAL_ERROR;
    if (p->PeriphClockSelection & RCC_PERIPHCLK_FDCAN) {
        vhal_stm32_fdcan_clksel = p->FdcanClockSelection;
        if (p->FdcanClockSelection == RCC_FDCANCLKSOURCE_PLL2Q) {
            uint32_t m = p->PLL2.PLL2M ? p->PLL2.PLL2M : 1U;
            uint32_t src = h5_src_hz(p->PLL2.PLL2Source);           /* H5: PLL2 có nguồn riêng */
            uint64_t vco = (uint64_t)src / m * p->PLL2.PLL2N;
            vhal_stm32_pll2q_hz = (p->PLL2.PLL2Q && p->PLL2.PLL2N) ? (uint32_t)(vco / p->PLL2.PLL2Q) : 0;
        }
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_RCC_ClockConfig(RCC_ClkInitTypeDef *c, uint32_t FLatency)
{
    UNUSED(FLatency);
    if (c == NULL) return HAL_ERROR;
    if (c->ClockType & RCC_CLOCKTYPE_SYSCLK) s_sysclk = sysclk_of(c->SYSCLKSource);
    if (c->ClockType & (RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK)) s_hclk = s_sysclk / ahb_div(c->AHBCLKDivider);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK1) s_apb1_div = apb_div(c->APB1CLKDivider >> 4);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK2) s_apb2_div = apb_div(c->APB2CLKDivider >> 4);
    s_pclk1 = s_hclk / s_apb1_div;
    s_pclk2 = s_hclk / s_apb2_div;
    if (c->ClockType & RCC_CLOCKTYPE_PCLK3) s_pclk3 = s_hclk / apb_div(c->APB3CLKDivider >> 4);
    SystemCoreClock = s_hclk;                        /* H5: SystemCoreClock = HCLK */
    vhal_cfg_clock(s_sysclk, s_hclk, s_pclk1, s_pclk2);      /* H2: đo khi chạy */
    if (s_sysclk > vos_max_hz(s_vos)) {
        vhal_warn_once("stm32:vos", "SYSCLK %lu MHz vuot muc VOS%lu (toi da %lu MHz): goi "
                       "__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE0) truoc [clock_vos]",
                       (unsigned long)(s_sysclk / 1000000U), (unsigned long)s_vos,
                       (unsigned long)(vos_max_hz(s_vos) / 1000000U));
    }
    if (s_sysclk > VHAL_MAX_SYSCLK) {
        vhal_warn_once("stm32:overclock", "SYSCLK %lu MHz vuot muc toi da cua %s (%lu MHz)",
                       (unsigned long)(s_sysclk / 1000000U), VHAL_CHIP,
                       (unsigned long)(VHAL_MAX_SYSCLK / 1000000U));
    }
    return HAL_OK;
}
uint32_t HAL_RCC_GetPCLK3Freq(void) { return s_pclk3; }

/* ICACHE / DCACHE: chỉ API (41.9) */
HAL_StatusTypeDef HAL_ICACHE_Enable(void) { return HAL_OK; }
HAL_StatusTypeDef HAL_ICACHE_Disable(void) { return HAL_OK; }
HAL_StatusTypeDef HAL_ICACHE_ConfigAssociativityMode(uint32_t AssociativityMode) { UNUSED(AssociativityMode); return HAL_OK; }
HAL_StatusTypeDef HAL_ICACHE_Invalidate(void) { return HAL_OK; }
#elif defined(VHAL_STM32L4)
/* L4: MSI theo dải (RCC_MSIRANGE_n), PLL nguồn MSI/HSI16/HSE; SYSCLK = VCO / PLLR, VCO = src / PLLM * PLLN */
#if defined(VHAL_STM32G)
static uint32_t s_msi_hz = 16000000U;     /* G0/G4 không có MSI: nguồn mặc định = HSI16 (HSISYS ở G0) */
#if defined(VHAL_STM32G0)
static uint32_t s_hsi_div = 1U;           /* G0: HSIDIV */
#endif
static int s_boost;                       /* G4: Scale 1 boost (> 150 MHz) */
#else
static uint32_t s_msi_hz = 4000000U;
#endif

#if !defined(VHAL_STM32G)
static uint32_t msi_hz(uint32_t range)
{
    static const uint32_t t[12] = { 100000U, 200000U, 400000U, 800000U, 1000000U, 2000000U, 4000000U,
                                    8000000U, 16000000U, 24000000U, 32000000U, 48000000U };
    uint32_t i = (range >> 4) & 0x0FU;
    return i < 12U ? t[i] : 4000000U;
}
#endif

HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *o)
{
    if (o == NULL) return HAL_ERROR;
#if defined(VHAL_STM32G0)
    if ((o->OscillatorType & RCC_OSCILLATORTYPE_HSI) && o->HSIState == RCC_HSI_ON) {
        s_hsi_div = 1U << ((o->HSIDiv >> 11) & 7U);
        s_msi_hz = HSI_HZ / s_hsi_div;
    }
#elif !defined(VHAL_STM32G)
    if ((o->OscillatorType & RCC_OSCILLATORTYPE_MSI) && o->MSIState == RCC_MSI_ON) s_msi_hz = msi_hz(o->MSIClockRange);
#endif
    if (o->PLL.PLLState == RCC_PLL_ON) {
        uint32_t src = o->PLL.PLLSource == RCC_PLLSOURCE_HSE ? HSE_HZ
                     : o->PLL.PLLSource == RCC_PLLSOURCE_HSI ? HSI_HZ : s_msi_hz;
        uint64_t vco;
#if defined(VHAL_STM32G4)
        if (o->PLL.PLLM < 1 || o->PLL.PLLM > 16 || o->PLL.PLLN < 8 || o->PLL.PLLN > 127 || o->PLL.PLLR == 0) {
#else
        if (o->PLL.PLLM < 1 || o->PLL.PLLM > 8 || o->PLL.PLLN < 8 || o->PLL.PLLN > 86 || o->PLL.PLLR == 0) {
#endif
            vhal_warn_once("stm32:pll", "Thong so PLL khong hop le (PLLM=%lu PLLN=%lu PLLR=%lu)",
                           (unsigned long)o->PLL.PLLM, (unsigned long)o->PLL.PLLN, (unsigned long)o->PLL.PLLR);
            return HAL_ERROR;
        }
        vco = (uint64_t)src / o->PLL.PLLM * o->PLL.PLLN;
        s_pll_r_hz = (uint32_t)(vco / o->PLL.PLLR);
        s_pll_p_hz = o->PLL.PLLP ? (uint32_t)(vco / o->PLL.PLLP) : 0;
#if defined(VHAL_STM32G)
        vhal_stm32_pllq_hz = o->PLL.PLLQ ? (uint32_t)(vco / o->PLL.PLLQ) : 0;
#endif
    }
    return HAL_OK;
}

static uint32_t ahb_div(uint32_t v)
{
    static const uint32_t t[8] = { 2, 4, 8, 16, 64, 128, 256, 512 };
    return (v & 0x80U) ? t[(v >> 4) & 7U] : 1U;
}

static uint32_t apb_div(uint32_t v)                     /* L4: PPRE ở bit 10:8 */
{
    static const uint32_t t[4] = { 2, 4, 8, 16 };
    return (v & 0x400U) ? t[(v >> 8) & 3U] : 1U;
}

static uint32_t sysclk_of(uint32_t source)
{
    switch (source) {
#if defined(VHAL_STM32G0)
    case RCC_SYSCLKSOURCE_HSI:    return HSI_HZ / s_hsi_div;
    case RCC_SYSCLKSOURCE_LSI:    return 32000U;
    case RCC_SYSCLKSOURCE_LSE:    return 32768U;
#else
    case RCC_SYSCLKSOURCE_HSI:    return HSI_HZ;
#endif
    case RCC_SYSCLKSOURCE_HSE:    return HSE_HZ;
    case RCC_SYSCLKSOURCE_PLLCLK: return s_pll_r_hz ? s_pll_r_hz : s_msi_hz;
    default:                      return s_msi_hz;
    }
}

#if defined(VHAL_STM32G)
uint32_t vhal_stm32_fdcan_clksel = RCC_FDCANCLKSOURCE_PCLK1;   /* như CubeMX; chip reset là HSE */
uint32_t vhal_stm32_pllq_hz;
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p)
{
    if (p == NULL) return HAL_ERROR;
    if (p->PeriphClockSelection & RCC_PERIPHCLK_FDCAN) vhal_stm32_fdcan_clksel = p->FdcanClockSelection;
    return HAL_OK;
}
#else
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p) { return p ? HAL_OK : HAL_ERROR; }
#endif
void HAL_RCCEx_EnableMSIPLLMode(void) { }
#if defined(VHAL_STM32G)
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling)
{
    s_boost = VoltageScaling == PWR_REGULATOR_VOLTAGE_SCALE1_BOOST;
    return HAL_OK;
}
void HAL_PWREx_DisableUCPDDeadBattery(void) { }
void HAL_SYSCFG_StrobeDBattpinsConfig(uint32_t ConfigDeadBattery) { UNUSED(ConfigDeadBattery); }
#else
HAL_StatusTypeDef HAL_PWREx_ControlVoltageScaling(uint32_t VoltageScaling) { UNUSED(VoltageScaling); return HAL_OK; }
#endif
void HAL_PWR_EnableBkUpAccess(void) { }
void HAL_PWR_DisableBkUpAccess(void) { }
#elif defined(VHAL_STM32F1)
/* F1: PLL = (HSE / (1|2) hoặc HSI / 2) × PLLMUL (2..16); SYSCLK chọn HSI / HSE / PLL; PPRE ở bit 10:8 */
HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *o)
{
    if (o == NULL) return HAL_ERROR;
    if (o->PLL.PLLState == RCC_PLL_ON) {
        uint32_t src = o->PLL.PLLSource == RCC_PLLSOURCE_HSE
                     ? HSE_HZ / (o->HSEPredivValue == RCC_HSE_PREDIV_DIV2 ? 2U : 1U) : HSI_HZ / 2U;
        uint32_t mul = ((o->PLL.PLLMUL >> 18) & 0x0FU) + 2U;
        if (mul > 16U) mul = 16U;
        s_pll_p_hz = src * mul;
        s_pll_r_hz = 0;
    }
    return HAL_OK;
}

static uint32_t ahb_div(uint32_t v)
{
    static const uint32_t t[8] = { 2, 4, 8, 16, 64, 128, 256, 512 };
    return (v & 0x80U) ? t[(v >> 4) & 7U] : 1U;
}

static uint32_t apb_div(uint32_t v)
{
    static const uint32_t t[4] = { 2, 4, 8, 16 };
    return (v & 0x400U) ? t[(v >> 8) & 3U] : 1U;
}

static uint32_t sysclk_of(uint32_t source)
{
    switch (source) {
    case RCC_SYSCLKSOURCE_HSE:    return HSE_HZ;
    case RCC_SYSCLKSOURCE_PLLCLK: return s_pll_p_hz ? s_pll_p_hz : HSI_HZ;
    default:                      return HSI_HZ;
    }
}

#if defined(VHAL_STM32G)
uint32_t vhal_stm32_fdcan_clksel = RCC_FDCANCLKSOURCE_PCLK1;   /* như CubeMX; chip reset là HSE */
uint32_t vhal_stm32_pllq_hz;
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p)
{
    if (p == NULL) return HAL_ERROR;
    if (p->PeriphClockSelection & RCC_PERIPHCLK_FDCAN) vhal_stm32_fdcan_clksel = p->FdcanClockSelection;
    return HAL_OK;
}
#else
HAL_StatusTypeDef HAL_RCCEx_PeriphCLKConfig(RCC_PeriphCLKInitTypeDef *p) { return p ? HAL_OK : HAL_ERROR; }
#endif
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(struct __ADC_HandleTypeDef *hadc) { return hadc ? HAL_OK : HAL_ERROR; }
#else
HAL_StatusTypeDef HAL_RCC_OscConfig(RCC_OscInitTypeDef *o)
{
    if (o == NULL) return HAL_ERROR;
    if (o->PLL.PLLState == RCC_PLL_ON) {
        uint32_t src = (o->PLL.PLLSource == RCC_PLLSOURCE_HSE) ? HSE_HZ : HSI_HZ;
        uint64_t vco;
        if (o->PLL.PLLM < 2 || o->PLL.PLLM > 63 || o->PLL.PLLN < 50 || o->PLL.PLLN > 432 || o->PLL.PLLP == 0) {
            vhal_warn_once("stm32:pll", "Thong so PLL khong hop le (PLLM=%lu PLLN=%lu PLLP=%lu)",
                           (unsigned long)o->PLL.PLLM, (unsigned long)o->PLL.PLLN, (unsigned long)o->PLL.PLLP);
            return HAL_ERROR;
        }
        vco = (uint64_t)src / o->PLL.PLLM * o->PLL.PLLN;
        s_pll_p_hz = (uint32_t)(vco / o->PLL.PLLP);
        s_pll_r_hz = o->PLL.PLLR ? (uint32_t)(vco / o->PLL.PLLR) : 0;
    }
    return HAL_OK;
}

static uint32_t ahb_div(uint32_t v)
{
    static const uint32_t t[8] = { 2, 4, 8, 16, 64, 128, 256, 512 };
    return (v & 0x80U) ? t[(v >> 4) & 7U] : 1U;
}

static uint32_t apb_div(uint32_t v)
{
    static const uint32_t t[4] = { 2, 4, 8, 16 };
    return (v & 0x1000U) ? t[(v >> 10) & 3U] : 1U;
}

static uint32_t sysclk_of(uint32_t source)
{
    switch (source) {
    case RCC_SYSCLKSOURCE_HSE:     return HSE_HZ;
    case RCC_SYSCLKSOURCE_PLLCLK:  return s_pll_p_hz ? s_pll_p_hz : HSI_HZ;
    case RCC_SYSCLKSOURCE_PLLRCLK: return s_pll_r_hz ? s_pll_r_hz : HSI_HZ;
    default:                       return HSI_HZ;
    }
}
#endif /* RCC F4 / L4 / F1 */

#if !defined(VHAL_STM32HX)
HAL_StatusTypeDef HAL_RCC_ClockConfig(RCC_ClkInitTypeDef *c, uint32_t FLatency)
{
    UNUSED(FLatency);
    if (c == NULL) return HAL_ERROR;
    if (c->ClockType & RCC_CLOCKTYPE_SYSCLK) s_sysclk = sysclk_of(c->SYSCLKSource);
    if (c->ClockType & RCC_CLOCKTYPE_HCLK)  s_hclk = s_sysclk / ahb_div(c->AHBCLKDivider);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK1) s_apb1_div = apb_div(c->APB1CLKDivider);
    if (c->ClockType & RCC_CLOCKTYPE_PCLK2) s_apb2_div = apb_div(c->APB2CLKDivider);
    s_pclk1 = s_hclk / s_apb1_div;
#if defined(VHAL_STM32G0)
    s_pclk2 = s_pclk1;                                        /* G0: một bus APB */
#else
    s_pclk2 = s_hclk / s_apb2_div;
#endif
    SystemCoreClock = s_hclk;
    vhal_cfg_clock(s_sysclk, s_hclk, s_pclk1, s_pclk2);      /* H2: đo khi chạy */
#if defined(VHAL_STM32G4)
    if (s_sysclk > 150000000U && !s_boost) {
        vhal_warn_once("stm32:boost", "SYSCLK %lu MHz > 150 MHz can che do boost: goi "
                       "HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST) truoc [clock_boost]",
                       (unsigned long)(s_sysclk / 1000000U));
    }
#endif
    if (s_sysclk > VHAL_MAX_SYSCLK) {
        vhal_warn_once("stm32:overclock", "SYSCLK %lu MHz vuot muc toi da cua %s (%lu MHz)",
                       (unsigned long)(s_sysclk / 1000000U), VHAL_CHIP,
                       (unsigned long)(VHAL_MAX_SYSCLK / 1000000U));
    }
    return HAL_OK;
}
#endif /* !H7/H5 */

uint32_t HAL_RCC_GetSysClockFreq(void) { return s_sysclk; }
uint32_t HAL_RCC_GetHCLKFreq(void)     { return s_hclk; }
uint32_t HAL_RCC_GetPCLK1Freq(void)    { return s_pclk1; }
uint32_t HAL_RCC_GetPCLK2Freq(void)    { return s_pclk2; }
HAL_StatusTypeDef HAL_PWREx_EnableOverDrive(void) { return HAL_OK; }

/* ---- GPIO -------------------------------------------------------------- */

void HAL_GPIO_Init(GPIO_TypeDef *GPIOx, GPIO_InitTypeDef *init)
{
    int port = port_of(GPIOx), pin;
    if (port < 0 || init == NULL) return;
    ensure_init();
    vhal_mutex_lock(s_mtx);
    for (pin = 0; pin < 16; pin++) {
        pin_state_t *ps;
        if (!(init->Pin & (1u << pin))) continue;
        ps = &s_pin[port][pin];
        {
            char name[8], key[48];
            pin_name(name, port, pin);
            snprintf(key, sizeof key, "stm32:notoutput:%s", name);
            vhal_warn_cancel(key);
        }
        ps->configured = 1;
        ps->mode = (uint8_t)(init->Mode & 0x3U);
        ps->pull = (uint8_t)init->Pull;
        vhal_periph_pin_pull(PID(port, pin), init->Pull == GPIO_PULLUP);   /* P3: DS18B20 */
        ps->af = (uint8_t)init->Alternate;
        ps->it_edges = 0;
        if (init->Mode & 0x00010000U) {   /* EXTI_IT */
            if (init->Mode & 0x00100000U) ps->it_edges |= EDGE_RISING;
            if (init->Mode & 0x00200000U) ps->it_edges |= EDGE_FALLING;
        }
        s_shadow[port].MODER = (s_shadow[port].MODER & ~(3u << (pin * 2))) | ((uint32_t)ps->mode << (pin * 2));
        s_shadow[port].PUPDR = (s_shadow[port].PUPDR & ~(3u << (pin * 2))) | ((init->Pull & 3u) << (pin * 2));
        s_shadow[port].OTYPER = (s_shadow[port].OTYPER & ~(1u << pin)) | (((init->Mode >> 4) & 1u) << pin);
        if ((ps->mode == M_INPUT || ps->mode == M_OUTPUT) && !is_mapped(port, pin)
#if defined(VHAL_STM32F1)
            /* F1: RX của USART cấu hình là input thường (USART1 PA10/PB7, USART2 PA3, USART3 PB11) */
            && !(ps->mode == M_INPUT && ((port == 0 && (pin == 10 || pin == 3)) || (port == 1 && (pin == 11 || pin == 7))))
#endif
            ) {
            warn_unmapped(port, pin, ps->mode == M_OUTPUT ? "lenh ghi" : "lenh doc");
        }
        if (ps->mode == M_OUTPUT) drive_led(port, pin);
        else periph_pin_changed(port, pin);
        {   /* H2: gpio_cfg (đo khi chạy) */
            char name[8], afs[8];
            const char *mode = ps->mode == M_OUTPUT ? (((init->Mode >> 4) & 1u) ? "out_od" : "out")
                             : ps->mode == M_AF ? "af" : ps->mode == M_ANALOG ? "analog"
                             : ps->it_edges ? "exti" : "in";
            const char *pull = init->Pull == GPIO_PULLUP ? "up" : init->Pull == GPIO_PULLDOWN ? "down" : "none";
            const char *edge = !ps->it_edges ? NULL : ps->it_edges == (EDGE_RISING | EDGE_FALLING) ? "both"
                             : (ps->it_edges & EDGE_RISING) ? "rising" : "falling";
            pin_name(name, port, pin);
#if defined(VHAL_STM32F1)
            afs[0] = '\0';
#else
            snprintf(afs, sizeof afs, "AF%u", (unsigned)ps->af);
#endif
            vhal_cfg_gpio(name, mode, pull, edge, ps->mode == M_AF ? afs : NULL);
        }
    }
    regs_publish(port);
    vhal_mutex_unlock(s_mtx);
}

void HAL_GPIO_DeInit(GPIO_TypeDef *GPIOx, uint32_t GPIO_Pin)
{
    int port = port_of(GPIOx), pin;
    if (port < 0) return;
    ensure_init();
    vhal_mutex_lock(s_mtx);
    for (pin = 0; pin < 16; pin++) {
        if (GPIO_Pin & (1u << pin)) {
            memset(&s_pin[port][pin], 0, sizeof s_pin[port][pin]);
            s_shadow[port].MODER &= ~(3u << (pin * 2));
            periph_pin_changed(port, pin);
        }
    }
    regs_publish(port);
    vhal_mutex_unlock(s_mtx);
}

static int read_level(int port, int pin)
{
    const pin_state_t *ps = &s_pin[port][pin];
    int b = btn_index(port, pin), a = adc_pin_index(port, pin), lv;
    if (model_level(port, pin, &lv)) {
        vhal_api_cost();        /* 1 µs ảo mỗi lần đọc: vòng chờ while(HAL_GPIO_ReadPin) tiến ở đồng hồ ảo */
        return lv;
    }
    /* Dây TM1637: IDR = mức thật trên dây (open-drain: TM1637 kéo DIO xuống khi ACK). */
    if (is_id(vhal_wiring()->seg_dio, port, pin)) return vhal_tm1637_dio_read();
    if (is_id(vhal_wiring()->seg_clk, port, pin)) return line_level(vhal_wiring()->seg_clk);
    if (ps->configured && ps->mode == M_OUTPUT) {
        return (int)((s_shadow[port].ODR >> pin) & 1u);
    }
    if (b >= 0) return vhal_button_read((uint8_t)b) ^ active_low(port, pin);
    if (a >= 0) return vhal_adc_read((uint8_t)a) >= 2048u;
    if (led_index(port, pin) >= 0) return 0;
    warn_unmapped(port, pin, "lenh doc");
    return 0;
}

GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin)
{
    int port = port_of(GPIOx), pin, any = 0;
    if (port < 0) return GPIO_PIN_RESET;
    for (pin = 0; pin < 16; pin++) {
        if ((GPIO_Pin & (1u << pin)) && read_level(port, pin)) any = 1;
    }
    return any ? GPIO_PIN_SET : GPIO_PIN_RESET;
}

static void write_pins(int port, uint16_t mask, int mode /* 0 reset, 1 set, 2 toggle */)
{
    int pin;
    GPIO_TypeDef *g = &s_shadow[port];
    ensure_init();
    vhal_mutex_lock(s_mtx);
    if (mode == 2) g->ODR ^= mask;
    else if (mode == 1) g->ODR |= mask;
    else g->ODR &= ~(uint32_t)mask;
    for (pin = 0; pin < 16; pin++) {
        const pin_state_t *ps;
        if (!(mask & (1u << pin))) continue;
        ps = &s_pin[port][pin];
        if (!ps->configured || ps->mode != M_OUTPUT) {
            char name[8], key[48];
            pin_name(name, port, pin);
            snprintf(key, sizeof key, "stm32:notoutput:%s", name);
            if (is_mapped(port, pin)) {
                /* Chưa Init: như chip thật, mức được giữ trong ODR và xuất ra khi
                 * HAL_GPIO_Init(OUTPUT) — CubeMX luôn ghi mức đầu TRƯỚC Init. Chỉ
                 * cảnh báo nếu tới lúc chạy (HAL_Delay/HAL_GetTick) vẫn chưa Init. */
                if (!ps->configured) {
                    vhal_warn_deferred(key, "%s chua duoc cau hinh OUTPUT (HAL_GPIO_Init) nen lenh ghi khong co tac dung",
                                       name);
                } else {
                    vhal_warn_once(key, "%s dang khong o che do OUTPUT nen lenh ghi khong co tac dung", name);
                }
            } else {
                warn_unmapped(port, pin, "lenh ghi");
            }
            continue;
        }
        drive_led(port, pin);
    }
    regs_publish(port);
    vhal_mutex_unlock(s_mtx);
}

void HAL_GPIO_WritePin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin, GPIO_PinState PinState)
{
    int port = port_of(GPIOx);
    if (port >= 0) write_pins(port, GPIO_Pin, PinState != GPIO_PIN_RESET);
}

void HAL_GPIO_TogglePin(GPIO_TypeDef *GPIOx, uint16_t GPIO_Pin)
{
    int port = port_of(GPIOx);
    if (port >= 0) write_pins(port, GPIO_Pin, 2);
}

#if defined(VHAL_EXTI_EDGE_CB)
void HAL_GPIO_EXTI_IRQHandler(uint16_t GPIO_Pin) { HAL_GPIO_EXTI_Rising_Callback(GPIO_Pin); }
#else
void HAL_GPIO_EXTI_IRQHandler(uint16_t GPIO_Pin) { HAL_GPIO_EXTI_Callback(GPIO_Pin); }
#endif

/* ---- Truy cập thanh ghi trực tiếp (PROJECT_SPEC 11.5) -------------------- */

/* Mức IDR "yên lặng" (không cảnh báo) của một chân. */
static int idr_level(int port, int pin)
{
    const pin_state_t *ps = &s_pin[port][pin];
    int b = btn_index(port, pin), a = adc_pin_index(port, pin), lv;
    uint32_t pupd = (s_shadow[port].PUPDR >> (pin * 2)) & 3u;
    if (model_level(port, pin, &lv)) return lv;
    if (is_id(vhal_wiring()->seg_dio, port, pin)) return vhal_tm1637_dio_read();
    if (is_id(vhal_wiring()->seg_clk, port, pin)) return line_level(vhal_wiring()->seg_clk);
    if (ps->configured && ps->mode == M_OUTPUT) return (int)((s_shadow[port].ODR >> pin) & 1u);
    if (b >= 0) return vhal_button_read((uint8_t)b) ^ active_low(port, pin);
    if (a >= 0) return vhal_adc_read((uint8_t)a) >= 2048u;
    return pupd == 1u;                                   /* chân bỏ trống: theo điện trở kéo */
}

/* Gọi khi trang đang mở (giữ khóa bẫy), TRƯỚC lệnh của người dùng: làm tươi IDR / SysTick. */
/* DWT->CYCCNT: đếm theo đồng hồ firmware (không tốn thời gian ảo: đang ở ngữ cảnh bẫy). */
static struct { uint32_t base; uint64_t t0_us; int running; } s_dwt;

static uint32_t dwt_now(void)
{
    uint64_t mhz = SystemCoreClock / 1000000U;
    if (!s_dwt.running) return s_dwt.base;
    return (uint32_t)(s_dwt.base + (vhal_now_us() - s_dwt.t0_us) * (mhz ? mhz : 16U));
}

void vhal_stm32__before_user_access(vhal_stm32_regs_t *page, size_t off)
{
    if (off >= offsetof(vhal_stm32_regs_t, r.dwt) && off < offsetof(vhal_stm32_regs_t, r.coredebug)) {
        page->r.dwt.CYCCNT = dwt_now();
        return;
    }
    if (off < sizeof page->r.port) {
        int port = (int)(off / sizeof(GPIO_TypeDef)), pin;
        uint32_t idr = 0;
        for (pin = 0; pin < 16; pin++) if (idr_level(port, pin)) idr |= 1u << pin;
        page->r.port[port].IDR = idr;
    } else if (off >= offsetof(vhal_stm32_regs_t, r.systick) &&
               off < offsetof(vhal_stm32_regs_t, r.systick) + sizeof(SysTick_Type)) {
        SysTick_Type *st = &page->r.systick;
        if (s_st.ctrl & 1U) {
            uint64_t period = (uint64_t)s_st.load + 1U, el = systick_elapsed_ticks();
            uint64_t wraps = el / period;
            st->VAL = (uint32_t)(s_st.load - (el % period));
            st->CTRL = (st->CTRL & ~0x10000U) | (wraps > s_st.read_wraps ? 0x10000U : 0U);
        }
    }
}

/* Chỉ áp các bit người dùng vừa đổi (trước -> sau) lên trạng thái hiện tại của shim. */
#define MERGE(cur, bf, af) (((cur) & ~((bf) ^ (af))) | ((af) & ((bf) ^ (af))))

static void gpio_user_access(int port, const GPIO_TypeDef *b, const GPIO_TypeDef *a)
{
    uint32_t odr, moder, pupdr, pin;
    char key[48], name[8];
    if (memcmp(a, b, sizeof *a) == 0 && a->BSRR == 0) return;   /* chỉ đọc */
    if (!(RCC->AHB1ENR & (1UL << port))) {
        /* Như chip thật: clock GPIO chưa bật -> thanh ghi không nhận lệnh ghi. */
        snprintf(key, sizeof key, "stm32:rcc:%d", port);
        vhal_warn_once(key, "GPIO%c chua bat clock: ghi thanh ghi khong co tac dung. Them "
                       "RCC->AHB1ENR |= RCC_AHB1ENR_GPIO%cEN; (hoac __HAL_RCC_GPIO%c_CLK_ENABLE())",
                       'A' + port, 'A' + port, 'A' + port);
        regs_publish(port);
        return;
    }
    vhal_mutex_lock(s_mtx);
    odr = MERGE(s_shadow[port].ODR, b->ODR, a->ODR);
    moder = MERGE(s_shadow[port].MODER, b->MODER, a->MODER);
    pupdr = MERGE(s_shadow[port].PUPDR, b->PUPDR, a->PUPDR);
    if (a->BSRR != 0) {                                  /* BSRR: set ưu tiên hơn reset */
        odr = (odr & ~(a->BSRR >> 16)) | (a->BSRR & 0xFFFFu);
    }
    for (pin = 0; pin < 16; pin++) {
        pin_state_t *ps = &s_pin[port][pin];
        uint32_t m_new = (moder >> (pin * 2)) & 3u, m_old = (s_shadow[port].MODER >> (pin * 2)) & 3u;
        uint32_t p_new = (pupdr >> (pin * 2)) & 3u;
        int mode_changed = m_new != m_old || (!ps->configured && m_new != 0);
        int odr_changed = ((odr ^ s_shadow[port].ODR) >> pin) & 1u;
        if (mode_changed || p_new != ((s_shadow[port].PUPDR >> (pin * 2)) & 3u)) {
            ps->configured = 1;
            ps->mode = (uint8_t)m_new;
            ps->pull = (uint8_t)p_new;
            pin_name(name, port, (int)pin);
            snprintf(key, sizeof key, "stm32:notoutput:%s", name);
            vhal_warn_cancel(key);
            if ((m_new == M_INPUT || m_new == M_OUTPUT) && !is_mapped(port, (int)pin)) {
                warn_unmapped(port, (int)pin, m_new == M_OUTPUT ? "lenh ghi" : "lenh doc");
            }
        }
        if (!(mode_changed || odr_changed)) continue;
        s_shadow[port].ODR = (s_shadow[port].ODR & ~(1u << pin)) | (odr & (1u << pin));
        s_shadow[port].MODER = (s_shadow[port].MODER & ~(3u << (pin * 2))) | (m_new << (pin * 2));
        if (ps->configured && ps->mode == M_OUTPUT) {
            drive_led(port, (int)pin);
        } else {
            if (odr_changed && is_mapped(port, (int)pin) && led_index(port, (int)pin) >= 0) {
                pin_name(name, port, (int)pin);
                snprintf(key, sizeof key, "stm32:notoutput:%s", name);
                vhal_warn_deferred(key, "%s chua cau hinh OUTPUT (MODER = 01) nen ghi ODR khong co tac dung", name);
            }
            periph_pin_changed(port, (int)pin);
        }
    }
    s_shadow[port].ODR = odr;
    s_shadow[port].MODER = moder;
    s_shadow[port].PUPDR = pupdr;
    s_shadow[port].OTYPER = MERGE(s_shadow[port].OTYPER, b->OTYPER, a->OTYPER);
    s_shadow[port].OSPEEDR = MERGE(s_shadow[port].OSPEEDR, b->OSPEEDR, a->OSPEEDR);
    s_shadow[port].AFR[0] = MERGE(s_shadow[port].AFR[0], b->AFR[0], a->AFR[0]);
    s_shadow[port].AFR[1] = MERGE(s_shadow[port].AFR[1], b->AFR[1], a->AFR[1]);
    regs_publish(port);
    vhal_mutex_unlock(s_mtx);
}

static void systick_user_access(size_t off, const SysTick_Type *b, const SysTick_Type *a)
{
    size_t rel = off - offsetof(vhal_stm32_regs_t, r.systick);
    SysTick_Type r = *a;
    if (rel == offsetof(SysTick_Type, CTRL) && (a->CTRL & ~0x10000U) == (b->CTRL & ~0x10000U)) {
        if (s_st.ctrl & 1U) {                            /* đọc CTRL: COUNTFLAG tự xóa */
            s_st.read_wraps = systick_elapsed_ticks() / ((uint64_t)s_st.load + 1U);
        }
        r.CTRL &= ~0x10000U;
    } else if (rel == offsetof(SysTick_Type, VAL) && a->VAL != b->VAL) {
        systick_apply(s_st.ctrl, s_st.load, 1);          /* ghi VAL: bộ đếm về 0, xóa COUNTFLAG */
        r.VAL = 0;
        r.CTRL &= ~0x10000U;
    } else if (a->CTRL != b->CTRL || a->LOAD != b->LOAD) {
        systick_apply(a->CTRL, a->LOAD, (a->CTRL & 1U) && !(s_st.ctrl & 1U));
        r.CTRL &= 0x10007U;
    } else {
        return;
    }
    vhal_stm32__regs_write(offsetof(vhal_stm32_regs_t, r.systick), &r, sizeof r);
}

/* Gọi SAU lệnh của người dùng (trang đã khóa lại, không giữ khóa bẫy). */
void vhal_stm32__after_user_access(const vhal_stm32_regs_t *before, const vhal_stm32_regs_t *after, size_t off)
{
    ensure_init();
    if (off < sizeof after->r.port) {
        int port = (int)(off / sizeof(GPIO_TypeDef));
        gpio_user_access(port, &before->r.port[port], &after->r.port[port]);
    } else if (off >= offsetof(vhal_stm32_regs_t, r.systick) &&
               off < offsetof(vhal_stm32_regs_t, r.systick) + sizeof(SysTick_Type)) {
        systick_user_access(off, &before->r.systick, &after->r.systick);
    } else if (off >= offsetof(vhal_stm32_regs_t, r.dwt) && off < offsetof(vhal_stm32_regs_t, r.coredebug)) {
        int en = (after->r.dwt.CTRL & DWT_CTRL_CYCCNTENA_Msk) != 0;
        if (after->r.dwt.CYCCNT != before->r.dwt.CYCCNT || en != s_dwt.running) {
            s_dwt.base = after->r.dwt.CYCCNT;          /* ghi CYCCNT = 0 hoặc bật/tắt đếm */
            s_dwt.t0_us = vhal_now_us();
            s_dwt.running = en;
        }
    }
}

#ifndef VHAL_NO_MAIN
/* Như Reset_Handler -> SystemInit trên chip thật: chạy trước main(), để code kiểu thanh ghi
 * (không gọi HAL_Init) vẫn kết nối board ảo. */
__attribute__((constructor)) static void vhal_stm32_startup(void)
{
    ensure_init();
    vhal_stm32_regs_install();
    vhal_init();
}
#endif

/* ---- UART -------------------------------------------------------------- */

static int usart_index(const USART_TypeDef *u)
{
    ptrdiff_t i = u - vhal_stm32_usart;
    return (u != NULL && i >= 0 && i < 6) ? (int)i : -1;
}

/* UART nối Serial Monitor (PROJECT_SPEC 15.3): đấu dây `ser` (1 = USART1 ...), mặc định USART2 = ST-LINK VCP */
int vhal_stm32_serial_index(void)
{
    int s = vhal_wiring()->serial;
    return (s >= 1 && s <= 6) ? s - 1 : 1;
}

int vhal_stm32_is_serial(const USART_TypeDef *u)
{
    return u != NULL && usart_index(u) == vhal_stm32_serial_index();
}

/* G2 (24.3): tên UART (như boards.json uarts) để nối dây giữa board */
static const char *const k_uart_names[6] = { "USART1", "USART2", "USART3", "UART4", "UART5",
#if defined(VHAL_STM32L4)
                                             "LPUART1"
#else
                                             "USART6"
#endif
};

static const char *uart_name(const USART_TypeDef *u)
{
    int i = usart_index(u);
    return i < 0 ? NULL : k_uart_names[i];
}

int vhal_stm32_uart_linked(const USART_TypeDef *u)
{
    const char *n = uart_name(u);
    return n != NULL && vhal_link_uart_has(n);
}

/* Byte UART gửi ra: Serial Monitor (nếu là UART đó) và/hoặc dây sang board khác */
void vhal_stm32_uart_put(const USART_TypeDef *u, const uint8_t *d, size_t n)
{
    if (vhal_stm32_is_serial(u)) vhal_uart_write(d, n);
    if (vhal_stm32_uart_linked(u)) vhal_link_uart_tx(uart_name(u), d, n);
}

/* Byte UART nhận: từ Serial Monitor (UART đó) hoặc từ dây; -1 nếu trống */
int vhal_stm32_uart_getc(const USART_TypeDef *u)
{
    if (vhal_stm32_is_serial(u)) return vhal_uart_read();
    if (vhal_stm32_uart_linked(u)) return vhal_link_uart_getc(uart_name(u));
    return -1;
}

static void uart_frame(const UART_HandleTypeDef *h, char out[4])
{
    int bits = h->Init.WordLength == UART_WORDLENGTH_9B ? 9 : 8;
    char par = h->Init.Parity == UART_PARITY_EVEN ? 'E' : h->Init.Parity == UART_PARITY_ODD ? 'O' : 'N';
    if (par != 'N') bits--;                      /* STM32: độ dài từ tính cả bit chẵn lẻ */
    out[0] = (char)('0' + bits);
    out[1] = par;
    out[2] = h->Init.StopBits == UART_STOPBITS_2 ? '2' : '1';
    out[3] = '\0';
}

HAL_StatusTypeDef HAL_UART_Init(UART_HandleTypeDef *huart)
{
    int idx;
    char frame[4];
    if (huart == NULL) return HAL_ERROR;
    idx = usart_index(huart->Instance);
    if (idx < 0) return HAL_ERROR;
    uart_frame(huart, frame);
    if (vhal_link_uart_cfg(k_uart_names[idx], NULL, NULL, huart->Init.BaudRate, frame)) {   /* không dây: H2 vẫn báo baud */
        /* UART có dây sang board khác (G2): dùng được dù không phải Serial Monitor */
    } else if (!vhal_stm32_is_serial(huart->Instance)) {
        char key[32];
        snprintf(key, sizeof key, "stm32:uart:%d", idx);
        vhal_warn_once(key, "%s khong noi voi Serial Monitor (dau day: Serial = %s)", k_uart_names[idx],
                       k_uart_names[vhal_stm32_serial_index()]);
    }
    HAL_UART_MspInit(huart);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_UART_DeInit(UART_HandleTypeDef *huart) { UNUSED(huart); return HAL_OK; }

HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef *huart, const uint8_t *pData, uint16_t Size, uint32_t Timeout)
{
    UNUSED(Timeout);
    if (huart == NULL || pData == NULL || Size == 0) return HAL_ERROR;
    vhal_stm32_uart_put(huart->Instance, pData, Size);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_UART_Receive(UART_HandleTypeDef *huart, uint8_t *pData, uint16_t Size, uint32_t Timeout)
{
    uint32_t start = vhal_millis();
    uint16_t got = 0;
    if (huart == NULL || pData == NULL || Size == 0) return HAL_ERROR;
    while (got < Size) {
        int c = vhal_stm32_uart_getc(huart->Instance);
        if (c >= 0) {
            pData[got++] = (uint8_t)c;
            continue;
        }
        if (Timeout != HAL_MAX_DELAY && (vhal_millis() - start) >= Timeout) return HAL_TIMEOUT;
        vhal_sleep_ms(1);
    }
    return HAL_OK;
}

/* ---- ADC --------------------------------------------------------------- */

HAL_StatusTypeDef HAL_ADC_Init(ADC_HandleTypeDef *hadc)
{
    if (hadc == NULL) return HAL_ERROR;
    hadc->vhal_channel = 0xFFFFFFFFU;
    memset(hadc->vhal_rank, 0xFF, sizeof hadc->vhal_rank);
    HAL_ADC_MspInit(hadc);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_ADC_DeInit(ADC_HandleTypeDef *hadc) { UNUSED(hadc); return HAL_OK; }

HAL_StatusTypeDef HAL_ADC_ConfigChannel(ADC_HandleTypeDef *hadc, ADC_ChannelConfTypeDef *sConfig)
{
    if (hadc == NULL || sConfig == NULL) return HAL_ERROR;
    hadc->vhal_channel = sConfig->Channel;
    if (sConfig->Rank >= 1U && sConfig->Rank <= 16U) hadc->vhal_rank[sConfig->Rank - 1U] = sConfig->Channel;
    if (adc_channel_index(sConfig->Channel) < 0) {
        char key[32], name[8], have[64] = "", one[20];
        const vhal_wiring_t *w = vhal_wiring();
        int i, c;
        snprintf(key, sizeof key, "stm32:adc:%lu", (unsigned long)sConfig->Channel);
        strcpy(name, "?");
        if (sConfig->Channel < VHAL_ADC_NCH && k_adc_ch_pin[sConfig->Channel] >= 0) pin_name(name, ref_of(k_adc_ch_pin[sConfig->Channel]).port,
                                             ref_of(k_adc_ch_pin[sConfig->Channel]).pin);
        for (i = 0; i < w->nadc; i++) {
            char pn[8];
            for (c = 0; c < VHAL_ADC_NCH && k_adc_ch_pin[c] != w->adc[i]; c++) { }
            pin_name(pn, ref_of(w->adc[i]).port, ref_of(w->adc[i]).pin);
            snprintf(one, sizeof one, "%s%s=CH%d", i ? ", " : "", pn, c);
            strncat(have, one, sizeof have - strlen(have) - 1);
        }
        vhal_warn_once(key, "ADC_CHANNEL_%lu (%s) khong noi bien tro ao; doc ra 0. Bien tro dang noi: %s",
                       (unsigned long)sConfig->Channel, name, w->nadc ? have : "khong co");
    }
    return HAL_OK;
}

HAL_StatusTypeDef HAL_ADC_Start(ADC_HandleTypeDef *hadc) { return hadc ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_ADC_Stop(ADC_HandleTypeDef *hadc)  { return hadc ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_ADC_PollForConversion(ADC_HandleTypeDef *hadc, uint32_t Timeout)
{
    UNUSED(Timeout);
    return hadc ? HAL_OK : HAL_ERROR;
}

uint32_t HAL_ADC_GetValue(ADC_HandleTypeDef *hadc)
{
    uint32_t v, shift = 0;
    if (hadc == NULL) return 0;
    if (hadc->vhal_channel == 0xFFFFFFFFU) {
        vhal_warn_once("stm32:adc:nochannel", "HAL_ADC_GetValue truoc khi HAL_ADC_ConfigChannel: mac dinh ADC_CHANNEL_0");
        hadc->vhal_channel = 0;
    }
    {
        int idx = adc_channel_index(hadc->vhal_channel);
        v = idx >= 0 ? vhal_adc_read((uint8_t)idx) : 0U;
    }
#if defined(VHAL_STM32H7)
    /* 41.9: WS 0..4095 quy đổi sang độ phân giải code chọn (16 bit lặp bit cao: 4095 -> 65535) */
    switch (hadc->Init.Resolution) {
    case ADC_RESOLUTION_14B: v = (v << 2) | (v >> 10); break;
    case ADC_RESOLUTION_12B: break;
    case ADC_RESOLUTION_10B: v >>= 2; break;
    case ADC_RESOLUTION_8B:  v >>= 4; break;
    default:                 v = (v << 4) | (v >> 8); break;     /* ADC_RESOLUTION_16B (= 0, mặc định) */
    }
    UNUSED(shift);
#else
    switch (hadc->Init.Resolution) {
    case ADC_RESOLUTION_10B: shift = 2; break;
    case ADC_RESOLUTION_8B:  shift = 4; break;
    case ADC_RESOLUTION_6B:  shift = 6; break;
    default: break;
    }
    v >>= shift;
    if (hadc->Init.DataAlign == ADC_DATAALIGN_LEFT) v <<= (16U - (12U - shift));
#endif
    hadc->Instance->DR = v;
    return v;
}

/* ---- TIM --------------------------------------------------------------- */

static int tim_number(const TIM_HandleTypeDef *htim)
{
    ptrdiff_t i;
    if (htim == NULL || htim->Instance == NULL) return -1;
    i = htim->Instance - vhal_stm32_tim;
    return (i >= 0 && i < 14) ? (int)i + 1 : -1;
}

static uint32_t tim_clock_hz(int tim)
{
    int apb2 = (tim == 1 || (tim >= 8 && tim <= 11));
    uint32_t pclk = apb2 ? s_pclk2 : s_pclk1;
    uint32_t div = apb2 ? s_apb2_div : s_apb1_div;
    return div == 1 ? pclk : pclk * 2U;
}

/* Chân xuất cho TIMx_CHy: ưu tiên chân đã cấu hình AF đúng; nếu không thì LED đầu tiên khớp. */
static int pwm_output_pin(int tim, int ch, int *port_out, int *pin_out)
{
    size_t i;
    int fallback = -1;
    for (i = 0; i < sizeof k_pwm_map / sizeof k_pwm_map[0]; i++) {
        const pin_state_t *ps;
        if (k_pwm_map[i].tim != tim || k_pwm_map[i].ch != ch) continue;
        ps = &s_pin[k_pwm_map[i].port][k_pwm_map[i].pin];
#if defined(VHAL_STM32F1)
        if (ps->configured && ps->mode == M_AF) {             /* F1: không có số AF, remap là việc của AFIO */
#else
        if (ps->configured && ps->mode == M_AF && ps->af == k_pwm_map[i].af) {
#endif
            *port_out = k_pwm_map[i].port;
            *pin_out = k_pwm_map[i].pin;
            return 1;
        }
        if (fallback < 0 && led_index(k_pwm_map[i].port, k_pwm_map[i].pin) >= 0) fallback = (int)i;
    }
    if (fallback >= 0) {
        *port_out = k_pwm_map[fallback].port;
        *pin_out = k_pwm_map[fallback].pin;
        return 1;
    }
    return 0;
}

static void pwm_apply(TIM_HandleTypeDef *htim, int c /* 0..3 */)
{
    int tim = tim_number(htim), port, pin, led;
    uint64_t period, pulse, d;
    if (tim < 0 || !htim->vhal_running[c]) return;
    if (pwm_output_pin(tim, c + 1, &port, &pin) && is_id(vhal_wiring()->buzzer, port, pin)) {
        /* Buzzer thụ động: kêu ở tần số PWM khi 0 < duty < 100 %. */
        uint64_t div = ((uint64_t)htim->Init.Prescaler + 1U) * ((uint64_t)htim->Init.Period + 1U);
        uint64_t hz = div ? (tim_clock_hz(tim) + div / 2U) / div : 0U;
        period = (uint64_t)htim->Init.Period + 1U;
        pulse = htim->vhal_pulse[c];
        s_pin[port][pin].pwm_driven = 1;
        vhal_tone((pulse > 0U && pulse < period) ? (uint32_t)(hz > 20000U ? 20000U : hz) : 0U);
        return;
    }
    if (tim == 3 && c == 0 && !s_pin[0][6].configured && !s_pin[1][4].configured) {
        vhal_warn_once("stm32:tim3ch1", "TIM3_CH1 co 2 chan tren board ao: PA6 (LED1) va PB4 (buzzer). "
                       "Chua cau hinh GPIO AF2 nen coi la PA6; muon dung buzzer hay HAL_GPIO_Init PB4 "
                       "voi GPIO_MODE_AF_PP + GPIO_AF2_TIM3");
    }
    if (!pwm_output_pin(tim, c + 1, &port, &pin)) port = pin = -1;
    led = port >= 0 ? led_index(port, pin) : -1;
    if (led < 0 && (port < 0 || (vhal_wiring_servo(PID(port, pin)) < 0 && vhal_wiring_rgb(PID(port, pin)) < 0
                                  && vhal_wiring_f6_out(PID(port, pin)) < 0))) {           /* F6: ENA của motor */
        char key[40];
        snprintf(key, sizeof key, "stm32:pwm:%d:%d", tim, c + 1);
        vhal_warn_once(key, "TIM%d_CH%d khong noi LED / servo / LED RGB ao nao (xem bang dau day)", tim, c + 1);
        return;
    }
    period = (uint64_t)htim->Init.Period + 1U;
    pulse = htim->vhal_pulse[c] > period ? period : htim->vhal_pulse[c];
    if (htim->vhal_ocmode[c] == TIM_OCMODE_PWM2) pulse = period - pulse;
    if (htim->vhal_pol_low[c]) pulse = period - pulse;
    d = (pulse * 255U + period / 2U) / period;
    s_pin[port][pin].pwm_driven = 1;
    if (led >= 0) vhal_pwm_write((uint8_t)led, (uint8_t)(d > 255U ? 255U : d));
    {
        /* servo / LED RGB: độ rộng xung (µs) = pulse × (PSC+1) / f_TIM */
        uint64_t f = tim_clock_hz(tim);
        uint64_t us = f ? (pulse * ((uint64_t)htim->Init.Prescaler + 1U) * 1000000U + f / 2U) / f : 0U;
        vhal_periph_pwm(PID(port, pin), (uint32_t)(us > 100000U ? 100000U : us), (uint32_t)(d > 255U ? 255U : d));
    }
}

static int ch_index(uint32_t Channel)
{
    return (Channel <= TIM_CHANNEL_4 && (Channel & 3U) == 0) ? (int)(Channel >> 2) : -1;
}

static void tim_start_counter(TIM_HandleTypeDef *htim)
{
    if (!htim->vhal_counting) {
        htim->vhal_counting = 1;
        htim->vhal_t0_us = vhal_micros64();
    }
}

HAL_StatusTypeDef HAL_TIM_Base_Init(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    HAL_TIM_Base_MspInit(htim);
    htim->Instance->ARR = htim->Init.Period;
    htim->Instance->PSC = htim->Init.Prescaler;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_Base_Start(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    tim_start_counter(htim);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_Base_Stop(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    htim->vhal_cnt_offset = vhal_stm32_tim_get_counter(htim);
    htim->vhal_counting = 0;
    return HAL_OK;
}

static void tim_update_isr(void *arg)
{
    HAL_TIM_PeriodElapsedCallback((TIM_HandleTypeDef *)arg);
}

/* Chu kỳ ngắt update = (PSC+1)(ARR+1) / f_TIM, f_TIM = PCLKx (×2 nếu bộ chia APB khác 1). */
static uint64_t tim_update_period_us(TIM_HandleTypeDef *htim)
{
    uint64_t clk = tim_clock_hz(tim_number(htim));
    uint64_t ticks = ((uint64_t)htim->Init.Prescaler + 1U) * ((uint64_t)htim->Init.Period + 1U);
    return clk ? (ticks * 1000000U + clk / 2U) / clk : 1000U;
}

HAL_StatusTypeDef HAL_TIM_Base_Start_IT(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    tim_start_counter(htim);
    if (htim->vhal_timer == NULL) htim->vhal_timer = vhal_ptimer_create(tim_update_isr, htim, 1);
    vhal_ptimer_start((vhal_ptimer_t *)htim->vhal_timer, tim_update_period_us(htim), 1);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_Base_Stop_IT(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    vhal_ptimer_stop((vhal_ptimer_t *)htim->vhal_timer);
    return HAL_TIM_Base_Stop(htim);
}

void HAL_TIM_IRQHandler(TIM_HandleTypeDef *htim) { UNUSED(htim); }

HAL_StatusTypeDef HAL_TIM_ConfigClockSource(TIM_HandleTypeDef *htim, TIM_ClockConfigTypeDef *s)
{
    UNUSED(s);
    return tim_number(htim) < 0 ? HAL_ERROR : HAL_OK;
}

HAL_StatusTypeDef HAL_TIMEx_MasterConfigSynchronization(TIM_HandleTypeDef *htim, TIM_MasterConfigTypeDef *s)
{
    UNUSED(s);
    return tim_number(htim) < 0 ? HAL_ERROR : HAL_OK;
}

HAL_StatusTypeDef HAL_TIMEx_ConfigBreakDeadTime(TIM_HandleTypeDef *htim, TIM_BreakDeadTimeConfigTypeDef *s)
{
    UNUSED(s);
    return tim_number(htim) < 0 ? HAL_ERROR : HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_PWM_Init(TIM_HandleTypeDef *htim)
{
    if (tim_number(htim) < 0) return HAL_ERROR;
    HAL_TIM_PWM_MspInit(htim);
    htim->Instance->ARR = htim->Init.Period;
    htim->Instance->PSC = htim->Init.Prescaler;
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_PWM_ConfigChannel(TIM_HandleTypeDef *htim, TIM_OC_InitTypeDef *s, uint32_t Channel)
{
    int c = ch_index(Channel);
    if (tim_number(htim) < 0 || s == NULL || c < 0) return HAL_ERROR;
    if (s->OCMode != TIM_OCMODE_PWM1 && s->OCMode != TIM_OCMODE_PWM2) {
        vhal_warn_once("stm32:ocmode", "Chi ho tro TIM_OCMODE_PWM1/PWM2; che do khac duoc coi nhu PWM1");
    }
    htim->vhal_pulse[c] = s->Pulse;
    htim->vhal_ocmode[c] = s->OCMode;
    htim->vhal_pol_low[c] = (uint8_t)(s->OCPolarity == TIM_OCPOLARITY_LOW);
    ensure_init();
    vhal_mutex_lock(s_mtx);
    pwm_apply(htim, c);
    vhal_mutex_unlock(s_mtx);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_PWM_Start(TIM_HandleTypeDef *htim, uint32_t Channel)
{
    int c = ch_index(Channel);
    if (tim_number(htim) < 0 || c < 0) return HAL_ERROR;
    ensure_init();
    tim_start_counter(htim);
    htim->vhal_running[c] = 1;
    vhal_mutex_lock(s_mtx);
    pwm_apply(htim, c);
    {   /* H2: pwm_cfg (đo khi chạy) — tần số = f_TIM / ((PSC+1)(ARR+1)) */
        int tim = tim_number(htim), port, pin;
        if (pwm_output_pin(tim, c + 1, &port, &pin)) {
            char name[8], tn[8];
            double div = ((double)htim->Init.Prescaler + 1.0) * ((double)htim->Init.Period + 1.0);
            pin_name(name, port, pin);
            snprintf(tn, sizeof tn, "TIM%d", tim);
            vhal_cfg_pwm(name, tn, c + 1, div > 0 ? (double)tim_clock_hz(tim) / div : 0.0);
        }
    }
    vhal_mutex_unlock(s_mtx);
    return HAL_OK;
}

HAL_StatusTypeDef HAL_TIM_PWM_Stop(TIM_HandleTypeDef *htim, uint32_t Channel)
{
    int c = ch_index(Channel), port, pin;
    if (tim_number(htim) < 0 || c < 0) return HAL_ERROR;
    ensure_init();
    htim->vhal_running[c] = 0;
    vhal_mutex_lock(s_mtx);
    if (pwm_output_pin(tim_number(htim), c + 1, &port, &pin)) {
        int led = led_index(port, pin);
        s_pin[port][pin].pwm_driven = 0;
        if (is_id(vhal_wiring()->buzzer, port, pin)) vhal_tone(0);
        if (led >= 0) vhal_pwm_write((uint8_t)led, 0);
        vhal_periph_pwm(PID(port, pin), 0U, 0U);
        drive_led(port, pin);
    }
    vhal_mutex_unlock(s_mtx);
    return HAL_OK;
}

void vhal_stm32_tim_set_compare(TIM_HandleTypeDef *htim, uint32_t channel, uint32_t compare)
{
    int c = ch_index(channel);
    if (tim_number(htim) < 0 || c < 0) return;
    htim->vhal_pulse[c] = compare;
    (&htim->Instance->CCR1)[c] = compare;
    ensure_init();
    vhal_mutex_lock(s_mtx);
    pwm_apply(htim, c);
    vhal_mutex_unlock(s_mtx);
}

uint32_t vhal_stm32_tim_get_compare(TIM_HandleTypeDef *htim, uint32_t channel)
{
    int c = ch_index(channel);
    return (tim_number(htim) < 0 || c < 0) ? 0U : htim->vhal_pulse[c];
}

void vhal_stm32_tim_set_autoreload(TIM_HandleTypeDef *htim, uint32_t arr)
{
    int c;
    if (tim_number(htim) < 0) return;
    htim->Init.Period = arr;
    htim->Instance->ARR = arr;
    if (vhal_ptimer_running((vhal_ptimer_t *)htim->vhal_timer)) {
        vhal_ptimer_start((vhal_ptimer_t *)htim->vhal_timer, tim_update_period_us(htim), 1);
    }
    ensure_init();
    vhal_mutex_lock(s_mtx);
    for (c = 0; c < 4; c++) pwm_apply(htim, c);
    vhal_mutex_unlock(s_mtx);
}

uint32_t vhal_stm32_tim_get_counter(TIM_HandleTypeDef *htim)
{
    uint64_t us, ticks, clk;
    int tim = tim_number(htim);
    if (tim < 0) return 0;
    if (!htim->vhal_counting) return htim->vhal_cnt_offset;
    us = vhal_micros64() - htim->vhal_t0_us;
    clk = tim_clock_hz(tim);
    ticks = (us / 1000000U) * clk + (us % 1000000U) * clk / 1000000U;
    ticks = ticks / ((uint64_t)htim->Init.Prescaler + 1U) + htim->vhal_cnt_offset;
    return (uint32_t)(ticks % ((uint64_t)htim->Init.Period + 1U));
}

void vhal_stm32_tim_set_counter(TIM_HandleTypeDef *htim, uint32_t cnt)
{
    if (tim_number(htim) < 0) return;
    htim->vhal_cnt_offset = cnt;
    htim->vhal_t0_us = vhal_micros64();
}

/* ---- I2C: I2C1 nối bus ảo (SSD1306 @0x3C, LM75 @0x48) --------------------- */

static int i2c_bus(I2C_HandleTypeDef *hi2c)
{
    const vhal_wiring_t *w = vhal_wiring();
    I2C_TypeDef *want;
    if (hi2c == NULL || hi2c->Instance == NULL) return 0;
    want = w->i2c_bus == 1 ? I2C1 : w->i2c_bus == 2 ? I2C2 : w->i2c_bus == 3 ? &vhal_stm32_i2c[2] : NULL;
    if (hi2c->Instance != want) {
        char scl[8], sda[8];
        if (want == NULL) {
            vhal_warn_once("stm32:i2cx", "Khong co thiet bi I2C ao nao duoc dau (vhal.json: i2c = false): moi giao dich NACK");
        } else {
            pin_name(scl, ref_of(w->i2c_scl).port, ref_of(w->i2c_scl).pin);
            pin_name(sda, ref_of(w->i2c_sda).port, ref_of(w->i2c_sda).pin);
            vhal_warn_once("stm32:i2cx", "Thiet bi I2C ao nam tren I2C%d (%s SCL / %s SDA); bus nay luon NACK",
                           w->i2c_bus, scl, sda);
        }
        return 0;
    }
    return 1;
}

/* HAL dùng địa chỉ 8 bit (7 bit << 1). Lỗi kinh điển: truyền 0x3C thay vì 0x78. */
static uint8_t i2c_addr7(uint16_t dev)
{
    uint8_t a = (uint8_t)((dev >> 1) & 0x7Fu);
    if (dev < 0x80 && vhal_wiring_i2c_dev(dev) != NULL && vhal_wiring_i2c_dev(a) == NULL) {
        char key[32];
        snprintf(key, sizeof key, "stm32:i2c7:%02x", dev);
        vhal_warn_once(key, "HAL_I2C_* nhan dia chi 8 bit: thiet bi 0x%02X phai truyen 0x%02X (0x%02X << 1) "
                       "-> hien dang NACK", dev, dev << 1, dev);
    }
    return a;
}

static HAL_StatusTypeDef i2c_result(I2C_HandleTypeDef *hi2c, int r)
{
    hi2c->ErrorCode = r == 0 ? HAL_I2C_ERROR_NONE : HAL_I2C_ERROR_AF;
    return r == 0 ? HAL_OK : HAL_ERROR;
}

HAL_StatusTypeDef HAL_I2C_Init(I2C_HandleTypeDef *hi2c)
{
    if (hi2c == NULL) return HAL_ERROR;
    HAL_I2C_MspInit(hi2c);
    hi2c->ErrorCode = HAL_I2C_ERROR_NONE;
    hi2c->State = HAL_I2C_STATE_READY;
    vhal_stm32_i2c_init_link(hi2c);              /* G3: bus có dây sang board khác -> i2c_cfg */
    return HAL_OK;
}

/* G3: bus nào đi đâu. Có dây -> qua dây (thiết bị ảo local chỉ trên bus đấu trong vhal.json). Không dây -> như cũ. */
static int i2c_route(I2C_HandleTypeDef *hi2c, const char **port, int *local_ok)
{
    const vhal_wiring_t *w = vhal_wiring();
    I2C_TypeDef *want;
    *port = vhal_stm32_i2c_port(hi2c);
    if (*port != NULL && vhal_link_i2c_has(*port)) {
        want = w->i2c_bus == 1 ? I2C1 : w->i2c_bus == 2 ? I2C2 : w->i2c_bus == 3 ? &vhal_stm32_i2c[2] : NULL;
        *local_ok = hi2c->Instance == want;
        return 1;
    }
    *local_ok = 1;
    return i2c_bus(hi2c);
}

HAL_StatusTypeDef HAL_I2C_DeInit(I2C_HandleTypeDef *hi2c) { return hi2c ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_I2CEx_ConfigAnalogFilter(I2C_HandleTypeDef *hi2c, uint32_t f) { UNUSED(f); return hi2c ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_I2CEx_ConfigDigitalFilter(I2C_HandleTypeDef *hi2c, uint32_t f) { UNUSED(f); return hi2c ? HAL_OK : HAL_ERROR; }

#if defined(VHAL_STM32G0)
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(ADC_HandleTypeDef *hadc) { return hadc ? HAL_OK : HAL_ERROR; }
#endif
#if defined(VHAL_STM32_UART_PRESC)
HAL_StatusTypeDef HAL_UARTEx_SetTxFifoThreshold(UART_HandleTypeDef *h, uint32_t t) { UNUSED(t); return h ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_UARTEx_SetRxFifoThreshold(UART_HandleTypeDef *h, uint32_t t) { UNUSED(t); return h ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_UARTEx_EnableFifoMode(UART_HandleTypeDef *h) { return h ? HAL_OK : HAL_ERROR; }
HAL_StatusTypeDef HAL_UARTEx_DisableFifoMode(UART_HandleTypeDef *h) { return h ? HAL_OK : HAL_ERROR; }
#endif
#if defined(VHAL_STM32H7)
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(ADC_HandleTypeDef *hadc, uint32_t CalibrationMode, uint32_t SingleDiff)
{
    UNUSED(CalibrationMode);
    UNUSED(SingleDiff);
    return hadc ? HAL_OK : HAL_ERROR;
}
#elif defined(VHAL_STM32L4) && !defined(VHAL_STM32G0)
HAL_StatusTypeDef HAL_ADCEx_Calibration_Start(ADC_HandleTypeDef *hadc, uint32_t SingleDiff)
{
    UNUSED(SingleDiff);
    return hadc ? HAL_OK : HAL_ERROR;
}
#endif
#if defined(VHAL_STM32L4)
HAL_StatusTypeDef HAL_ADCEx_MultiModeConfigChannel(ADC_HandleTypeDef *hadc, ADC_MultiModeTypeDef *m)
{
    UNUSED(m);
    return hadc ? HAL_OK : HAL_ERROR;
}
#endif

HAL_StatusTypeDef HAL_I2C_Master_Transmit(I2C_HandleTypeDef *hi2c, uint16_t a, uint8_t *p, uint16_t n, uint32_t t)
{
    const char *port;
    int lok;
    UNUSED(t);
    if (hi2c == NULL) return HAL_ERROR;
    if (!i2c_route(hi2c, &port, &lok)) return i2c_result(hi2c, -1);
    return i2c_result(hi2c, vhal_i2c_bus_xfer(port, lok, i2c_addr7(a), p, n, NULL, 0));
}

HAL_StatusTypeDef HAL_I2C_Master_Receive(I2C_HandleTypeDef *hi2c, uint16_t a, uint8_t *p, uint16_t n, uint32_t t)
{
    const char *port;
    int lok;
    UNUSED(t);
    if (hi2c == NULL) return HAL_ERROR;
    if (!i2c_route(hi2c, &port, &lok)) return i2c_result(hi2c, -1);
    return i2c_result(hi2c, vhal_i2c_bus_xfer(port, lok, i2c_addr7(a), NULL, 0, p, n));
}

static int i2c_mem_prefix(uint8_t *buf, uint16_t m, uint16_t ms)
{
    if (ms == I2C_MEMADD_SIZE_16BIT) {
        buf[0] = (uint8_t)(m >> 8);
        buf[1] = (uint8_t)m;
        return 2;
    }
    buf[0] = (uint8_t)m;
    return 1;
}

HAL_StatusTypeDef HAL_I2C_Mem_Write(I2C_HandleTypeDef *hi2c, uint16_t a, uint16_t m, uint16_t ms, uint8_t *p, uint16_t n, uint32_t t)
{
    uint8_t stackbuf[260], *buf = stackbuf;
    int k, r, lok;
    const char *port;
    UNUSED(t);
    if (hi2c == NULL) return HAL_ERROR;
    if (!i2c_route(hi2c, &port, &lok)) return i2c_result(hi2c, -1);
    if ((size_t)n + 2U > sizeof stackbuf) {
        buf = (uint8_t *)malloc((size_t)n + 2U);
        if (buf == NULL) return HAL_ERROR;
    }
    k = i2c_mem_prefix(buf, m, ms);
    if (n > 0 && p != NULL) memcpy(buf + k, p, n);
    r = vhal_i2c_bus_xfer(port, lok, i2c_addr7(a), buf, (size_t)k + n, NULL, 0);
    if (buf != stackbuf) free(buf);
    return i2c_result(hi2c, r);
}

HAL_StatusTypeDef HAL_I2C_Mem_Read(I2C_HandleTypeDef *hi2c, uint16_t a, uint16_t m, uint16_t ms, uint8_t *p, uint16_t n, uint32_t t)
{
    uint8_t pre[2];
    int k, lok;
    const char *port;
    UNUSED(t);
    if (hi2c == NULL) return HAL_ERROR;
    if (!i2c_route(hi2c, &port, &lok)) return i2c_result(hi2c, -1);
    k = i2c_mem_prefix(pre, m, ms);
    return i2c_result(hi2c, vhal_i2c_bus_xfer(port, lok, i2c_addr7(a), pre, (size_t)k, p, n));
}

HAL_StatusTypeDef HAL_I2C_IsDeviceReady(I2C_HandleTypeDef *hi2c, uint16_t a, uint32_t tr, uint32_t t)
{
    const char *port;
    int lok;
    UNUSED(tr); UNUSED(t);
    if (hi2c == NULL) return HAL_ERROR;
    if (!i2c_route(hi2c, &port, &lok)) return i2c_result(hi2c, -1);
    return i2c_result(hi2c, vhal_i2c_bus_xfer(port, lok, i2c_addr7(a), NULL, 0, NULL, 0));
}

uint32_t HAL_I2C_GetError(I2C_HandleTypeDef *hi2c) { return hi2c ? hi2c->ErrorCode : 0U; }
