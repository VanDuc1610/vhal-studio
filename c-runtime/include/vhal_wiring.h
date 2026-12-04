/*
 * vhal_wiring.h — Đấu dây linh kiện ảo ↔ chân MCU (PROJECT_SPEC 13.5).
 *
 * Nguồn: biến môi trường VHAL_WIRING do c-runtime/project/project.py sinh (bridge đặt nguyên vẹn).
 * Không có biến này thì dùng đấu dây mặc định của board (khớp boards.json → wiring).
 * Mã chân: STM32 = cổng*16 + chân (PA5 = 5, PC13 = 45); ESP32 = số GPIO. -1 = không nối.
 */
#ifndef VHAL_WIRING_H
#define VHAL_WIRING_H

#ifdef __cplusplus
extern "C" {
#endif

/* P2c (34.2): chân mở rộng trong led/btn/servo: MCP23017 = VHAL_EXT_MCP + bit (GPB = 8..15), PCA9685 = VHAL_EXT_PCA + kênh */
#define VHAL_EXT_MCP 1000
#define VHAL_EXT_PCA 1100

typedef struct {
    int nled, led[8];
    int nbtn, btn[8];
    signed char btn_low[8];          /* 1 = active-low, 0 = active-high, -1 = theo pull (9.1) */
    int nadc, adc[4];
    int buzzer;
    int seg_clk, seg_dio;
    int i2c_bus, i2c_scl, i2c_sda;   /* i2c_bus: số ngoại vi (STM32 1..3, ESP32 0), -1 = không có bus */
    int oled_addr, lm75_addr, lcd_addr;
    int dht_pin, dht_type;           /* dht_type 11 | 22 */
    int nservo, servo[18];           /* P2c (34.2): tối đa 2 chân MCU + 16 kênh PCA9685 */
    int sr04_trig, sr04_echo;
    int rgb[3], rgb_common_anode;    /* rgb[0] = -1: không có LED RGB */
    /* E4 (PROJECT_SPEC 15) */
    int nhx;                         /* số kênh cân HX711 (0..2) */
    struct { int sck, dt, offset, rate; double scale; } hx[2];
    int rtc_addr;                    /* DS3231 trên bus I2C, -1 = không gắn */
    /* F5 (PROJECT_SPEC 20.3) */
    int lcd_rows;                    /* 2 = LCD 1602, 4 = LCD 2004 (cùng lcd_addr) */
    int rtc_kind;                    /* 3231 hoặc 1307 (cùng rtc_addr) */
    /* F6 (PROJECT_SPEC 21.2): -1 = chân không nối */
    int nmot; struct { int in1, in2, en; } mot[2];
    int nstp; struct { int in[4]; } stp[2];
    int nsr; struct { int ds, sh, st; } sr[2];
    int nenc; struct { int clk, dt, sw; } enc[2];
    int kp_row[4], kp_col[4];        /* kp_row[0] = -1: không có bàn phím */
    /* P1 (PROJECT_SPEC 31.3): joystick KY-023, trục X/Y là kênh ADC riêng (không chiếm adc[4]); sw = -1 nếu không nối */
    int njoy; struct { int x, y, sw; } joy[2];
    int bme_addr, bh_addr;           /* P2a (32.2): BME280 / BH1750 trên bus I2C, -1 = không gắn */
    int ads_addr, ina_addr;          /* P2b (33.2): ADS1115 / INA219, -1 = không gắn */
    int mcp_addr, mcp_inta, mcp_intb; /* P2c (34.2): MCP23017 + chân MCU nối INTA/INTB (-1 = không nối) */
    int pca_addr;                    /* P2c: PCA9685 */
    int ow_pin, ow_sensors, ow_pullup; /* P3 (35.2): DS18B20 1-Wire (ow=pin:sensors:pullup) */
    int ws_pin, ws_count;            /* P3: dải WS2812 (ws=pin:count) */
    int serial;                      /* STM32: UART nối Serial Monitor (1 = USART1 ... 5 = UART5), 0 = mặc định board */
    /* P4.0 (42.3): bus SPI có thiết bị (spi=bus:sck,miso,mosi), MAX7219 (m72=cs:count), MCP3008 (m38=cs:vref_mv) */
    int spi_bus, spi_sck, spi_miso, spi_mosi;   /* spi_bus: STM32 1..6, ESP32 2 = HSPI / 3 = VSPI, AVR 0, Pico 0..1; -1 = không */
    int m72_cs, m72_count;
    int m38_cs, m38_vref;
    char m72_name[8], m38_name[8], spi_name[8];   /* spi_name: "SPI1" | "VSPI" ... (trường thứ 3 của spi=) */  /* tên chân CS cho spi_log ("PB6"), từ trường thứ 3 */
} vhal_wiring_t;

/* Đấu dây hiện hành (đọc VHAL_WIRING ở lần gọi đầu, an toàn đa luồng sau khi vhal_init()). */
const vhal_wiring_t *vhal_wiring(void);

/* Tra ngược: chỉ số linh kiện của một chân, -1 nếu không phải. */
int vhal_wiring_led(int pin);
int vhal_wiring_btn(int pin);
int vhal_wiring_adc(int pin);        /* 0..3 = adc[], 4 + 2*j + trục = trục joystick j (P1 31.3) */
int vhal_wiring_joy_sw(int pin);     /* joystick có SW ở chân này */
int vhal_wiring_servo(int pin);
int vhal_wiring_rgb(int pin);        /* 0 = R, 1 = G, 2 = B */
int vhal_wiring_hx_sck(int pin);     /* kênh HX711 có SCK ở chân này */
int vhal_wiring_hx_dt(int pin);
/* F6: thiết bị (chỉ số) có chân này; -1 nếu không */
int vhal_wiring_f6_out(int pin);     /* motor / stepper / 74HC595 / hàng keypad (chân MCU lái) */
int vhal_wiring_f6_in(int pin);      /* encoder / cột keypad (chân mô hình lái) */
/* Chân có nối với linh kiện ảo nào không (kể cả bus I2C, TM1637, buzzer, DHT, HC-SR04). */
int vhal_wiring_used(int pin);
/* Tên thiết bị I2C ở địa chỉ 7 bit: "oled" | "lm75" | "lcd" | "ds3231" | "bme280" | "bh1750" | NULL. */
const char *vhal_wiring_i2c_dev(int addr7);
/* P4.0: thiết bị SPI có CS ở chân này: 0 = max7219, 1 = mcp3008, -1 = không. */
int vhal_wiring_spi_cs(int pin);

/* Kiểm thử: phân tích một chuỗi (NULL = mặc định của board). Trả 0 nếu hợp lệ. */
int vhal_wiring__load(const char *spec);

#ifdef __cplusplus
}
#endif
#endif
