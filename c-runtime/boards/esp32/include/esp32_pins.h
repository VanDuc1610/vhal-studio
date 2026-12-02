/*
 * esp32_pins.h — Lớp chân dùng chung cho shim ESP-IDF và Arduino-ESP32.
 * Sơ đồ chân khớp c-runtime/boards/boards.json (board esp32_*).
 */
#ifndef ESP32_PINS_H
#define ESP32_PINS_H

#include <stdint.h>
#include "vhal_wiring.h"

#ifdef __cplusplus
extern "C" {
#endif

/* M2 (37.3): số GPIO theo chip (S3: GPIO0..48, C3: GPIO0..21, ESP32: GPIO0..39) */
/* M3 (38.3): Arduino AVR dùng lại shim này; "GPIO n" = số chân Arduino (D0..; A0 = 14 trên Uno/Nano, 54 trên Mega) */
/* M4 (39.3): Pico / Pico 2 dùng lại shim này; "GPIO n" = GP n (GP0..GP29; 23/24/29 nội bộ) */
#if defined(VHAL_RP2)
#define ESP32_GPIO_COUNT 30
#elif defined(VHAL_AVR_MEGA)
#define ESP32_GPIO_COUNT 70
#define AVR_A0 54
#define AVR_NUM_ANALOG 16
#elif defined(VHAL_AVR_NANO)
#define ESP32_GPIO_COUNT 22
#define AVR_A0 14
#define AVR_NUM_ANALOG 8
#elif defined(VHAL_AVR)
#define ESP32_GPIO_COUNT 20
#define AVR_A0 14
#define AVR_NUM_ANALOG 6
#elif defined(VHAL_ESP32_S3)
#define ESP32_GPIO_COUNT 49
#elif defined(VHAL_ESP32_C3)
#define ESP32_GPIO_COUNT 22
#else
#define ESP32_GPIO_COUNT 40
#endif

enum { ESP32_EDGE_NONE = 0, ESP32_EDGE_RISING = 1, ESP32_EDGE_FALLING = 2, ESP32_EDGE_ANY = 3,
       ESP32_LEVEL_LOW = 4, ESP32_LEVEL_HIGH = 5 };

/* Tên chân chuẩn gửi lên bridge/H2/G2: "GPIO5" (ESP32) hoặc "D13"/"A0" (AVR). buf >= 8 byte. */
const char *esp32_pin_name(int gpio, char *buf);
void esp32_pins_init(void);                       /* idempotent; đăng ký hook nút */
int  esp32_pin_exists(int gpio);
void esp32_pin_config(int gpio, int input, int output, int pullup, int pulldown);
void esp32_pin_reset(int gpio);
void esp32_pin_write(int gpio, int level);
int  esp32_pin_read(int gpio);
int  esp32_pin_adc_raw12(int gpio);               /* 0..4095; chân ADC không nối -> 0 + cảnh báo */
void esp32_pin_pwm(int gpio, uint32_t duty, uint32_t max_duty);
void esp32_pin_pwm_detach(int gpio);
void esp32_pin_pwm_freq(int gpio, uint32_t hz);     /* tần số LEDC (buzzer kêu đúng nốt) */
/* Chân linh kiện theo đấu dây (vhal.json, PROJECT_SPEC 13.5); -1 = không nối.
 * Mặc định: buzzer GPIO32, TM1637 CLK GPIO16 / DIO GPIO17, I2C SDA 21 / SCL 22. */
#define ESP32_BUZZER_GPIO  (vhal_wiring()->buzzer)
#define ESP32_TM_CLK_GPIO  (vhal_wiring()->seg_clk)
#define ESP32_TM_DIO_GPIO  (vhal_wiring()->seg_dio)
#define ESP32_I2C_SDA_GPIO (vhal_wiring()->i2c_sda)
#define ESP32_I2C_SCL_GPIO (vhal_wiring()->i2c_scl)
/* Chân mặc định của Wire.begin() trên DevKit thật (không đổi theo đấu dây). */
#if defined(VHAL_RP2)               /* M4: Wire = I2C0 GP4/GP5 (arduino-pico) */
#define ESP32_WIRE_DEFAULT_SDA 4
#define ESP32_WIRE_DEFAULT_SCL 5
#elif defined(VHAL_AVR_MEGA)        /* M3: I2C phần cứng cố định của AVR (TWI) */
#define ESP32_WIRE_DEFAULT_SDA 20
#define ESP32_WIRE_DEFAULT_SCL 21
#elif defined(VHAL_AVR)
#define ESP32_WIRE_DEFAULT_SDA (AVR_A0 + 4)
#define ESP32_WIRE_DEFAULT_SCL (AVR_A0 + 5)
#else
#define ESP32_WIRE_DEFAULT_SDA 21
#define ESP32_WIRE_DEFAULT_SCL 22
#endif
void esp32_pin_set_isr(int gpio, int type, void (*fn)(void *), void *arg); /* type ESP32_EDGE_* */
void esp32_isr_lock(void);                        /* dùng cho noInterrupts()/critical section */
void esp32_isr_unlock(void);

/* G3 (25.3): bus I2C ra dây sang board khác. num = 0/1 (I2C0/Wire, I2C1/Wire1).
 * esp32_i2c_cfg: phát i2c_cfg nếu chân SDA/SCL có dây (addr7 < 0: chỉ master).
 * esp32_i2c_route: 1 nếu bus dùng được; *local_ok = 1 nếu là chân của thiết bị I2C ảo (vhal.json). */
const char *esp32_i2c_port(int num);
void esp32_i2c_cfg(int num, int sda, int scl, uint32_t hz, int addr7);
int  esp32_i2c_route(int num, int sda, int scl, int *local_ok);

/* ADC1_CHn -> GPIO (ESP32 cổ điển) */
int  esp32_adc1_channel_gpio(int channel);

#ifdef __cplusplus
}
#endif

#endif /* ESP32_PINS_H */
