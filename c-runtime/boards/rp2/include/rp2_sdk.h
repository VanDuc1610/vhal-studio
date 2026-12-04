/*
 * rp2_sdk.h — Shim Pico SDK (RP2040 / RP2350) cho Mô phỏng nhanh (PROJECT_SPEC 39.3).
 * Mọi header pico/... và hardware/... đều kéo tệp này; API theo pico-sdk 2.x công khai.
 * Không mô phỏng: PIO, DMA, USB device, flash/XIP, core1 (multicore chỉ cảnh báo).
 */
#ifndef VHAL_RP2_SDK_H
#define VHAL_RP2_SDK_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef unsigned int uint;
typedef uint64_t absolute_time_t;

#ifndef __not_in_flash_func
#define __not_in_flash_func(f) f
#define __time_critical_func(f) f
#define __no_inline_not_in_flash_func(f) f
#define __in_flash(...)
#define __scratch_x(...)
#define __scratch_y(...)
#define __isr
#endif
#ifndef count_of
#define count_of(a) (sizeof(a) / sizeof((a)[0]))
#endif
#ifndef MIN
#define MIN(a, b) ((b) > (a) ? (a) : (b))
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#endif
#define hard_assert(x) ((void)0)
#define invalid_params_if(x, test) ((void)0)
#define valid_params_if(x, test) ((void)0)

enum pico_error_codes {
    PICO_OK = 0, PICO_ERROR_NONE = 0, PICO_ERROR_TIMEOUT = -1, PICO_ERROR_GENERIC = -2,
    PICO_ERROR_NO_DATA = -3, PICO_ERROR_NOT_PERMITTED = -4, PICO_ERROR_INVALID_ARG = -5, PICO_ERROR_IO = -6
};

/* ---- Board ------------------------------------------------------------- */
#define PICO_DEFAULT_LED_PIN 25
#define PICO_DEFAULT_UART 0
#define PICO_DEFAULT_UART_TX_PIN 0
#define PICO_DEFAULT_UART_RX_PIN 1
#define PICO_DEFAULT_I2C 0
#define PICO_DEFAULT_I2C_SDA_PIN 4
#define PICO_DEFAULT_I2C_SCL_PIN 5
#define PICO_DEFAULT_SPI 0
#define PICO_DEFAULT_SPI_SCK_PIN 18
#define PICO_DEFAULT_SPI_TX_PIN 19
#define PICO_DEFAULT_SPI_RX_PIN 16
#define PICO_DEFAULT_SPI_CSN_PIN 17
#define NUM_BANK0_GPIOS 30
#if defined(VHAL_RP2350)
#define PICO_RP2350 1
#define PICO_RP2040 0
#define NUM_PWM_SLICES 12
#else
#define PICO_RP2040 1
#define PICO_RP2350 0
#define NUM_PWM_SLICES 8
#endif
#define NUM_ADC_CHANNELS 5
#define ADC_TEMPERATURE_CHANNEL_NUM 4

/* ---- Thời gian (pico/time.h) ------------------------------------------- */
#define nil_time ((absolute_time_t)0)
#define at_the_end_of_time ((absolute_time_t)UINT64_MAX)
void sleep_ms(uint32_t ms);
void sleep_us(uint64_t us);
void sleep_until(absolute_time_t t);
void busy_wait_us_32(uint32_t us);
void busy_wait_us(uint64_t us);
void busy_wait_ms(uint32_t ms);
uint32_t time_us_32(void);
uint64_t time_us_64(void);
absolute_time_t get_absolute_time(void);
static inline uint32_t to_ms_since_boot(absolute_time_t t) { return (uint32_t)(t / 1000u); }
static inline uint64_t to_us_since_boot(absolute_time_t t) { return t; }
static inline absolute_time_t from_us_since_boot(uint64_t us) { return us; }
static inline absolute_time_t delayed_by_us(absolute_time_t t, uint64_t us) { return t + us; }
static inline absolute_time_t delayed_by_ms(absolute_time_t t, uint32_t ms) { return t + (uint64_t)ms * 1000u; }
static inline int64_t absolute_time_diff_us(absolute_time_t from, absolute_time_t to) { return (int64_t)(to - from); }
static inline bool is_nil_time(absolute_time_t t) { return t == 0; }
absolute_time_t make_timeout_time_us(uint64_t us);
absolute_time_t make_timeout_time_ms(uint32_t ms);
bool time_reached(absolute_time_t t);
static inline void tight_loop_contents(void) {}

typedef int32_t alarm_id_t;
typedef int64_t (*alarm_callback_t)(alarm_id_t id, void *user_data);
typedef struct repeating_timer repeating_timer_t;
typedef bool (*repeating_timer_callback_t)(repeating_timer_t *rt);
struct repeating_timer {
    int64_t delay_us;
    alarm_id_t alarm_id;
    repeating_timer_callback_t callback;
    void *user_data;
    void *impl;          /* esp_timer nội bộ */
};
alarm_id_t add_alarm_in_us(uint64_t us, alarm_callback_t cb, void *user_data, bool fire_if_past);
alarm_id_t add_alarm_in_ms(uint32_t ms, alarm_callback_t cb, void *user_data, bool fire_if_past);
alarm_id_t add_alarm_at(absolute_time_t t, alarm_callback_t cb, void *user_data, bool fire_if_past);
bool cancel_alarm(alarm_id_t id);
bool add_repeating_timer_us(int64_t delay_us, repeating_timer_callback_t cb, void *user_data, repeating_timer_t *out);
bool add_repeating_timer_ms(int32_t delay_ms, repeating_timer_callback_t cb, void *user_data, repeating_timer_t *out);
bool cancel_repeating_timer(repeating_timer_t *timer);

/* ---- stdio (pico/stdio.h) ---------------------------------------------- */
bool stdio_init_all(void);
bool stdio_uart_init(void);
void stdio_uart_init_full(void *uart, uint baud, int tx, int rx);
bool stdio_usb_init(void);
bool stdio_usb_connected(void);
int  getchar_timeout_us(uint32_t timeout_us);
void stdio_flush(void);
void stdio_set_translate_crlf(void *driver, bool translate);
#define PICO_ERROR_TIMEOUT_CHAR PICO_ERROR_TIMEOUT
/* getchar() của C đọc stdin = luồng JSON của bridge -> chuyển sang console ảo (chờ tới khi có byte) */
int vhal_rp2_getchar(void);
#undef getchar
#define getchar vhal_rp2_getchar

/* ---- GPIO (hardware/gpio.h) -------------------------------------------- */
enum gpio_function_rp2 {
    GPIO_FUNC_XIP = 0, GPIO_FUNC_SPI = 1, GPIO_FUNC_UART = 2, GPIO_FUNC_I2C = 3, GPIO_FUNC_PWM = 4,
    GPIO_FUNC_SIO = 5, GPIO_FUNC_PIO0 = 6, GPIO_FUNC_PIO1 = 7, GPIO_FUNC_GPCK = 8, GPIO_FUNC_USB = 9,
    GPIO_FUNC_UART_AUX = 11, GPIO_FUNC_NULL = 0x1f
};
typedef enum gpio_function_rp2 gpio_function_t;
#define GPIO_OUT 1
#define GPIO_IN 0
enum gpio_irq_level {
    GPIO_IRQ_LEVEL_LOW = 0x1u, GPIO_IRQ_LEVEL_HIGH = 0x2u, GPIO_IRQ_EDGE_FALL = 0x4u, GPIO_IRQ_EDGE_RISE = 0x8u
};
enum gpio_slew_rate { GPIO_SLEW_RATE_SLOW = 0, GPIO_SLEW_RATE_FAST = 1 };
enum gpio_drive_strength { GPIO_DRIVE_STRENGTH_2MA = 0, GPIO_DRIVE_STRENGTH_4MA = 1,
                           GPIO_DRIVE_STRENGTH_8MA = 2, GPIO_DRIVE_STRENGTH_12MA = 3 };
typedef void (*gpio_irq_callback_t)(uint gpio, uint32_t event_mask);
void gpio_init(uint gpio);
void gpio_deinit(uint gpio);
void gpio_init_mask(uint32_t mask);
void gpio_set_function(uint gpio, gpio_function_t fn);
gpio_function_t gpio_get_function(uint gpio);
void gpio_set_dir(uint gpio, bool out);
bool gpio_get_dir(uint gpio);
bool gpio_is_dir_out(uint gpio);
void gpio_put(uint gpio, bool value);
bool gpio_get(uint gpio);
bool gpio_get_out_level(uint gpio);
void gpio_xor_mask(uint32_t mask);
void gpio_put_masked(uint32_t mask, uint32_t value);
void gpio_put_all(uint32_t value);
void gpio_set_mask(uint32_t mask);
void gpio_clr_mask(uint32_t mask);
void gpio_set_dir_out_masked(uint32_t mask);
void gpio_set_dir_in_masked(uint32_t mask);
void gpio_set_dir_masked(uint32_t mask, uint32_t value);
uint32_t gpio_get_all(void);
void gpio_set_pulls(uint gpio, bool up, bool down);
void gpio_pull_up(uint gpio);
void gpio_pull_down(uint gpio);
void gpio_disable_pulls(uint gpio);
bool gpio_is_pulled_up(uint gpio);
bool gpio_is_pulled_down(uint gpio);
static inline void gpio_set_input_enabled(uint gpio, bool en) { (void)gpio; (void)en; }
static inline void gpio_set_slew_rate(uint gpio, enum gpio_slew_rate r) { (void)gpio; (void)r; }
static inline void gpio_set_drive_strength(uint gpio, enum gpio_drive_strength s) { (void)gpio; (void)s; }
static inline void gpio_set_input_hysteresis_enabled(uint gpio, bool en) { (void)gpio; (void)en; }
void gpio_set_irq_enabled(uint gpio, uint32_t events, bool enabled);
void gpio_set_irq_enabled_with_callback(uint gpio, uint32_t events, bool enabled, gpio_irq_callback_t cb);
void gpio_set_irq_callback(gpio_irq_callback_t cb);
void gpio_acknowledge_irq(uint gpio, uint32_t events);

/* ---- IRQ / sync (tối thiểu) --------------------------------------------- */
#define IO_IRQ_BANK0 13
#define TIMER_IRQ_0 0
void irq_set_enabled(uint num, bool enabled);
uint32_t save_and_disable_interrupts(void);
void restore_interrupts(uint32_t status);
static inline void __wfi(void) {}
static inline void __sev(void) {}
static inline void __wfe(void) {}
static inline void __dmb(void) {}

/* ---- PWM (hardware/pwm.h) ---------------------------------------------- */
enum pwm_chan { PWM_CHAN_A = 0, PWM_CHAN_B = 1 };
enum pwm_clkdiv_mode { PWM_DIV_FREE_RUNNING = 0, PWM_DIV_B_HIGH = 1, PWM_DIV_B_RISING = 2, PWM_DIV_B_FALLING = 3 };
typedef struct { uint32_t csr, div, top; } pwm_config;
uint pwm_gpio_to_slice_num(uint gpio);
uint pwm_gpio_to_channel(uint gpio);
pwm_config pwm_get_default_config(void);
void pwm_config_set_clkdiv(pwm_config *c, float div);
void pwm_config_set_clkdiv_int(pwm_config *c, uint div);
void pwm_config_set_clkdiv_int_frac(pwm_config *c, uint8_t integer, uint8_t fract);
void pwm_config_set_wrap(pwm_config *c, uint16_t wrap);
void pwm_config_set_phase_correct(pwm_config *c, bool phase_correct);
void pwm_config_set_clkdiv_mode(pwm_config *c, enum pwm_clkdiv_mode mode);
void pwm_config_set_output_polarity(pwm_config *c, bool a, bool b);
void pwm_init(uint slice, pwm_config *c, bool start);
void pwm_set_wrap(uint slice, uint16_t wrap);
void pwm_set_clkdiv(uint slice, float div);
void pwm_set_clkdiv_int_frac(uint slice, uint8_t integer, uint8_t fract);
void pwm_set_phase_correct(uint slice, bool phase_correct);
void pwm_set_output_polarity(uint slice, bool a, bool b);
void pwm_set_chan_level(uint slice, uint chan, uint16_t level);
void pwm_set_both_levels(uint slice, uint16_t level_a, uint16_t level_b);
void pwm_set_gpio_level(uint gpio, uint16_t level);
void pwm_set_enabled(uint slice, bool enabled);
void pwm_set_mask_enabled(uint32_t mask);
uint16_t pwm_get_counter(uint slice);
void pwm_set_counter(uint slice, uint16_t c);
void pwm_clear_irq(uint slice);
void pwm_set_irq_enabled(uint slice, bool enabled);
uint32_t pwm_get_irq_status_mask(void);

/* ---- ADC (hardware/adc.h) ---------------------------------------------- */
void adc_init(void);
void adc_gpio_init(uint gpio);
void adc_select_input(uint input);
uint adc_get_selected_input(void);
void adc_set_temp_sensor_enabled(bool enable);
uint16_t adc_read(void);
void adc_set_round_robin(uint mask);
void adc_set_clkdiv(float div);
void adc_run(bool run);
void adc_fifo_setup(bool en, bool dreq_en, uint16_t dreq_thresh, bool err_in_fifo, bool byte_shift);
bool adc_fifo_is_empty(void);
uint8_t adc_fifo_get_level(void);
uint16_t adc_fifo_get(void);
uint16_t adc_fifo_get_blocking(void);
void adc_fifo_drain(void);

/* ---- UART (hardware/uart.h) -------------------------------------------- */
typedef struct uart_inst uart_inst_t;
extern uart_inst_t *const vhal_rp2_uart0;
extern uart_inst_t *const vhal_rp2_uart1;
#define uart0 vhal_rp2_uart0
#define uart1 vhal_rp2_uart1
#define uart_default uart0
typedef enum { UART_PARITY_NONE = 0, UART_PARITY_EVEN = 1, UART_PARITY_ODD = 2 } uart_parity_t;
uint uart_init(uart_inst_t *uart, uint baudrate);
void uart_deinit(uart_inst_t *uart);
uint uart_set_baudrate(uart_inst_t *uart, uint baudrate);
void uart_set_format(uart_inst_t *uart, uint data_bits, uint stop_bits, uart_parity_t parity);
void uart_set_hw_flow(uart_inst_t *uart, bool cts, bool rts);
void uart_set_fifo_enabled(uart_inst_t *uart, bool enabled);
void uart_set_translate_crlf(uart_inst_t *uart, bool translate);
void uart_set_irq_enables(uart_inst_t *uart, bool rx_has_data, bool tx_needs_data);
uint uart_get_index(uart_inst_t *uart);
bool uart_is_enabled(uart_inst_t *uart);
bool uart_is_writable(uart_inst_t *uart);
bool uart_is_readable(uart_inst_t *uart);
bool uart_is_readable_within_us(uart_inst_t *uart, uint32_t us);
void uart_tx_wait_blocking(uart_inst_t *uart);
void uart_write_blocking(uart_inst_t *uart, const uint8_t *src, size_t len);
void uart_read_blocking(uart_inst_t *uart, uint8_t *dst, size_t len);
void uart_putc_raw(uart_inst_t *uart, char c);
void uart_putc(uart_inst_t *uart, char c);
void uart_puts(uart_inst_t *uart, const char *s);
char uart_getc(uart_inst_t *uart);
void uart_default_tx_wait_blocking(void);
#define UART0_IRQ 20
#define UART1_IRQ 21

/* ---- I2C (hardware/i2c.h) ---------------------------------------------- */
typedef struct i2c_inst i2c_inst_t;
extern i2c_inst_t *const vhal_rp2_i2c0;
extern i2c_inst_t *const vhal_rp2_i2c1;
#define i2c0 vhal_rp2_i2c0
#define i2c1 vhal_rp2_i2c1
#define i2c_default i2c0
uint i2c_init(i2c_inst_t *i2c, uint baudrate);
void i2c_deinit(i2c_inst_t *i2c);
uint i2c_set_baudrate(i2c_inst_t *i2c, uint baudrate);
void i2c_set_slave_mode(i2c_inst_t *i2c, bool slave, uint8_t addr);
uint i2c_get_index(i2c_inst_t *i2c);
int i2c_write_blocking(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop);
int i2c_read_blocking(i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop);
int i2c_write_timeout_us(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop, uint timeout_us);
int i2c_read_timeout_us(i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop, uint timeout_us);
int i2c_write_blocking_until(i2c_inst_t *i2c, uint8_t addr, const uint8_t *src, size_t len, bool nostop, absolute_time_t until);
int i2c_read_blocking_until(i2c_inst_t *i2c, uint8_t addr, uint8_t *dst, size_t len, bool nostop, absolute_time_t until);
size_t i2c_get_write_available(i2c_inst_t *i2c);
size_t i2c_get_read_available(i2c_inst_t *i2c);

/* ---- SPI (hardware/spi.h, tối thiểu: không có thiết bị SPI ảo ở M4) ---- */
typedef struct spi_inst spi_inst_t;
extern spi_inst_t *const vhal_rp2_spi0;
extern spi_inst_t *const vhal_rp2_spi1;
#define spi0 vhal_rp2_spi0
#define spi1 vhal_rp2_spi1
#define spi_default spi0
typedef enum { SPI_CPHA_0 = 0, SPI_CPHA_1 = 1 } spi_cpha_t;
typedef enum { SPI_CPOL_0 = 0, SPI_CPOL_1 = 1 } spi_cpol_t;
typedef enum { SPI_LSB_FIRST = 0, SPI_MSB_FIRST = 1 } spi_order_t;
uint spi_init(spi_inst_t *spi, uint baudrate);
void spi_deinit(spi_inst_t *spi);
uint spi_set_baudrate(spi_inst_t *spi, uint baudrate);
void spi_set_format(spi_inst_t *spi, uint data_bits, spi_cpol_t cpol, spi_cpha_t cpha, spi_order_t order);
void spi_set_slave(spi_inst_t *spi, bool slave);
int spi_write_blocking(spi_inst_t *spi, const uint8_t *src, size_t len);
int spi_read_blocking(spi_inst_t *spi, uint8_t repeated_tx_data, uint8_t *dst, size_t len);
int spi_write_read_blocking(spi_inst_t *spi, const uint8_t *src, uint8_t *dst, size_t len);
int spi_write16_blocking(spi_inst_t *spi, const uint16_t *src, size_t len);
uint spi_get_baudrate(const spi_inst_t *spi);

/* ---- Clock (hardware/clocks.h) ----------------------------------------- */
enum clock_index { clk_gpout0 = 0, clk_gpout1, clk_gpout2, clk_gpout3, clk_ref, clk_sys, clk_peri,
                   clk_usb, clk_adc, clk_rtc, CLK_COUNT };
typedef enum clock_index clock_handle_t;
bool set_sys_clock_khz(uint32_t freq_khz, bool required);
void set_sys_clock_48mhz(void);
uint32_t clock_get_hz(clock_handle_t clk);
uint32_t frequency_count_khz(uint src);
bool clock_configure(clock_handle_t clk, uint32_t src, uint32_t auxsrc, uint32_t src_freq, uint32_t freq);

/* ---- Watchdog (tối thiểu) ----------------------------------------------- */
void watchdog_enable(uint32_t delay_ms, bool pause_on_debug);
void watchdog_update(void);
bool watchdog_caused_reboot(void);
bool watchdog_enable_caused_reboot(void);

/* ---- Multicore (39.1: core1 KHÔNG chạy ở M4) ---------------------------- */
void multicore_launch_core1(void (*entry)(void));
void multicore_reset_core1(void);
void multicore_fifo_push_blocking(uint32_t data);
uint32_t multicore_fifo_pop_blocking(void);
bool multicore_fifo_rvalid(void);
bool multicore_fifo_wready(void);
void multicore_fifo_drain(void);
uint get_core_num(void);

/* ---- binary_info: không có tác dụng --------------------------------------- */
#define bi_decl(...)
#define bi_decl_if_func_used(...)
#define bi_program_description(...) 0
#define bi_1pin_with_name(...) 0
#define bi_2pins_with_func(...) 0

/* ---- unique id ------------------------------------------------------------ */
#define PICO_UNIQUE_BOARD_ID_SIZE_BYTES 8
typedef struct { uint8_t id[PICO_UNIQUE_BOARD_ID_SIZE_BYTES]; } pico_unique_board_id_t;
void pico_get_unique_board_id(pico_unique_board_id_t *id_out);
void pico_get_unique_board_id_string(char *id_out, uint len);

#ifdef __cplusplus
}
#endif

#endif /* VHAL_RP2_SDK_H */
