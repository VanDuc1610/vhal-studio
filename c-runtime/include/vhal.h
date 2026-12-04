/*
 * vhal.h — Virtual Hardware Abstraction Layer
 *
 * Firmware chạy như một tiến trình bình thường; mọi "ngoại vi" được ảo hóa
 * qua JSON Lines trên stdin/stdout theo hợp đồng trong PROJECT_SPEC.md.
 *
 * Build (Windows/MinGW):  gcc -std=c11 -Iinclude app.c src/vhal.c -o app.exe
 * Build (Linux/macOS):    gcc -std=c11 -Iinclude app.c src/vhal.c -o app -pthread
 *
 * Mọi hàm an toàn khi gọi từ nhiều luồng (PROJECT_SPEC 9.5).
 */
#ifndef VHAL_H
#define VHAL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define VHAL_GPIO_COUNT     8u
#define VHAL_PWM_COUNT      8u
#define VHAL_BUTTON_COUNT   8u   /* F5 (20.2): nút + cảm biến số */
#define VHAL_ADC_COUNT      4u   /* F5 (20.2): biến trở + cảm biến analog */
#define VHAL_ADC_MAX        4095u
#define VHAL_JOY_COUNT      2u   /* P1 (31.3): joystick, trục X/Y là kênh ADC VHAL_ADC_COUNT + 2*j + trục */
#define VHAL_ADC_SLOTS      (VHAL_ADC_COUNT + 2u * VHAL_JOY_COUNT)
#define VHAL_OLED_WIDTH     128u
#define VHAL_OLED_HEIGHT    64u
#define VHAL_OLED_BYTES     (VHAL_OLED_WIDTH * VHAL_OLED_HEIGHT / 8u) /* 1024 */
#define VHAL_UART_RX_SIZE   1024u  /* dung lượng ring buffer UART RX (byte) */
#define VHAL_FONT_WIDTH     5u
#define VHAL_FONT_HEIGHT    7u
#define VHAL_FONT_ADVANCE   6u     /* 5 px glyph + 1 px khoảng cách */
#define VHAL_SYNC_TIMEOUT_DEFAULT_MS 300u

#if defined(__GNUC__) || defined(__clang__)
#  define VHAL_PRINTF_LIKE(f, a) __attribute__((__format__(__printf__, f, a)))
#else
#  define VHAL_PRINTF_LIKE(f, a)
#endif

/* ---- Hệ thống ---------------------------------------------------------- */

/* Khởi tạo runtime: tắt buffer stdout, phát {"type":"ready","ts":0},
 * khởi động luồng đọc stdin, rồi chờ {"type":"sync"} từ bridge tối đa
 * VHAL_SYNC_TIMEOUT_MS (mặc định 300 ms, biến môi trường cùng tên ghi đè).
 * Gọi một lần ở đầu main(); gọi lại vô hại. */
void vhal_init(void);

/* Ngủ ms mili-giây (theo từng bước nhỏ, không giữ khóa khi ngủ). */
void vhal_delay_ms(uint32_t ms);

/* Số mili-giây kể từ vhal_init() (tràn sau ~49.7 ngày, như Arduino). */
uint32_t vhal_millis(void);

/* Số micro-giây kể từ vhal_init() (64-bit, không tràn trong thực tế). */
uint64_t vhal_micros64(void);

/* ---- GPIO / PWM -------------------------------------------------------- */

/* pin 0..7, val 0|1 (khác 0 coi là 1). Chỉ phát sự kiện khi giá trị đổi. */
void vhal_gpio_write(uint8_t pin, uint8_t val);

/* pin 0..7, duty 0..255. Chỉ phát sự kiện khi giá trị đổi. */
void vhal_pwm_write(uint8_t pin, uint8_t duty);

/* ---- Input ------------------------------------------------------------- */

/* id 0..3 -> 1 nếu đang nhấn, 0 nếu nhả (id sai -> 0). */
uint8_t vhal_button_read(uint8_t id);

/* ch 0..1 -> 0..4095 (ch sai -> 0). */
uint16_t vhal_adc_read(uint8_t ch);

/* ---- UART -------------------------------------------------------------- */

/* Gửi chuỗi ra UART ảo (tự JSON-escape). */
void vhal_uart_print(const char *str);

/* Gửi len byte bất kỳ (có thể chứa byte 0) ra UART ảo. */
void vhal_uart_write(const uint8_t *data, size_t len);

/* printf/puts/putchar ra UART ảo. vhal_putchar gom theo dòng: xả khi gặp
 * '\n', khi đầy, hoặc trước bất kỳ sự kiện nào khác / khi delay / khi đọc UART. */
int vhal_printf(const char *fmt, ...) VHAL_PRINTF_LIKE(1, 2);
int vhal_puts(const char *str);
int vhal_putchar(int c);

/* Số byte đang chờ trong buffer RX. */
int vhal_uart_available(void);

/* Đọc 1 byte (0..255), hoặc -1 nếu buffer rỗng. */
int vhal_uart_read(void);

/* ---- OLED 128x64 (framebuffer cục bộ, gửi đi khi flush) ---------------- */

void vhal_oled_clear(void);
void vhal_oled_pixel(uint8_t x, uint8_t y, uint8_t on);

/* Vẽ chữ font ASCII 5x7 tại góc trên-trái (x, y). '\n' xuống dòng (8 px).
 * Ký tự ngoài 0x20..0x7E hiển thị là '?'. Phần ngoài màn hình bị cắt. */
void vhal_oled_text(uint8_t x, uint8_t y, const char *str);

/* Gửi framebuffer (bỏ qua nếu không đổi so với lần gửi trước). */
void vhal_oled_flush(void);

/* ---- Giai đoạn C: ngoại vi nâng cao (PROJECT_SPEC mục 11) -------------- */

/* Ngắt timer: gọi cb mỗi period_us micro giây (>= 10) như một ISR — các ISR
 * (timer, ...) không bao giờ chạy chồng nhau. id 0..3. Trả về 0 nếu thành công. */
typedef void (*vhal_timer_cb)(void);
int  vhal_timer_start(uint8_t id, uint32_t period_us, vhal_timer_cb cb);
void vhal_timer_stop(uint8_t id);

/* Bus I2C ảo, địa chỉ 7 bit. Trên bus có: SSD1306 (OLED) @0x3C, LM75 (nhiệt độ) @0x48.
 * Trả về 0 nếu thiết bị ACK, -1 nếu không có thiết bị (NACK). */
int vhal_i2c_write(uint8_t addr, const uint8_t *data, size_t len);
int vhal_i2c_read(uint8_t addr, uint8_t *data, size_t len);
int vhal_i2c_write_read(uint8_t addr, const uint8_t *wdata, size_t wlen, uint8_t *rdata, size_t rlen);

/* Nhiệt độ cảm biến ảo (m°C, VD 25500 = 25,5 °C). Cũng đọc được qua LM75 @0x48. */
int32_t vhal_temp_read_mc(void);
/* P2a (32.4): giá trị đặt cho BME280 / BH1750: [0] T m°C, [1] H m%RH, [2] P Pa, [3] lux */
void vhal_env_read(int32_t out[4]);
/* P2b (33.4): [0..3] ADS1115 A0..A3 mV, [4] INA219 bus mV, [5] dòng mA */
void vhal_meas_read(int32_t out[6]);
/* P3 (35.3): nhiệt độ môi trường của DS18B20 id 0..3 (m°C, mặc định 25000). */
void vhal_ds18b20_temps(int32_t out[4]);
/* P3 (35.4): gửi khung tới dải WS2812 (grb: 3 byte G R B mỗi LED, n LED). Phát {"type":"ws2812"} khi khung đổi. */
void vhal_ws2812_show(const uint8_t *grb, int n);
/* P4.0 (42.5): điện áp đặt cho MCP3008 ch0..ch7 (mV, mặc định 0). */
void vhal_spi_adc_read(int32_t out[8]);
/* P4.0 (42.4): SPI master tới thiết bị ảo. bus = số ngoại vi theo wiring (STM32 1..6, ESP32 2 HSPI / 3 VSPI,
 * AVR 0, Pico 0..1); mode 0..3 (CPOL*2 + CPHA); hz = tần số SCK thật. tx NULL = gửi 0xFF; rx NULL = bỏ.
 * Thiết bị được chọn bằng chân CS (GPIO do firmware lái, báo qua vhal_periph_pin_out). Trả 0. */
int vhal_spi_xfer(int bus, const uint8_t *tx, uint8_t *rx, size_t n, int mode, int lsb_first, uint32_t hz);
/* Nội bộ (vhal.c phát tin): ảnh MAX7219 (8 byte mỗi module) và một mục spi_log. */
void vhal__max7219_emit(const uint8_t *rows, const uint8_t *intensity, int count);
void vhal__spi_log(int bus, const char *dev, const char *cs, const char *dev2, const char *cs2,
                   const uint8_t *tx, const uint8_t *rx, size_t n, int mode, int lsb, uint32_t hz);

/* Buzzer: phát tần số hz (0 = tắt, tối đa 20000). */
void vhal_tone(uint32_t hz);

/* LED 7 đoạn 4 số: seg[i] cho chữ số i (trái -> phải), bit0..6 = đoạn a..g,
 * bit7 của seg[1] = dấu hai chấm. on = 0: tắt màn hình. */
void vhal_seg7_write(const uint8_t seg[4], uint8_t on);

/* ---- Giai đoạn E1.2 (PROJECT_SPEC 13.6) --------------------------------- */
/* LCD 1602 ảo nằm trên bus I2C ở địa chỉ PCF8574 (mặc định 0x27): ghi bằng vhal_i2c_write như chip thật. */
/* Cảm biến DHT ảo: nhiệt độ m°C, độ ẩm m%RH (VD 60000 = 60 %). Mặc định 25 °C / 60 %. */
int32_t vhal_dht_temp_mc(void);
int32_t vhal_dht_hum_mpct(void);
/* Khoảng cách HC-SR04 ảo (mm); 0 = không có vật. Mặc định 1000. */
int32_t vhal_distance_mm(void);
/* Servo id (0..1): độ rộng xung µs (0 = không có xung). Góc = (us - 500) / 2000 * 180. */
void vhal_servo_write(uint8_t id, uint32_t pulse_us);
/* LED RGB: độ sáng 0..255 mỗi kênh. */
void vhal_rgb_write(uint8_t r, uint8_t g, uint8_t b);

/* ---- Giai đoạn E4 (PROJECT_SPEC 15) -------------------------------------- */
/* Cân HX711 ảo, kênh 0..1: khối lượng (mg) do UI/kịch bản đặt. Mặc định 0. Cân và đồng hồ DS3231 ảo được nối
 * qua chân / bus I2C theo đấu dây; firmware đọc chúng như chip thật. */
int32_t vhal_weight_mg(int ch);

#ifdef __cplusplus
}
#endif

#endif /* VHAL_H */
