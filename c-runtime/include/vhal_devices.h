/*
 * vhal_devices.h — Mô hình thiết bị E1.2 (PROJECT_SPEC 13.6), C thuần, không phụ thuộc vhal:
 * dùng chung cho runtime native (vhal_periph.c) và agent ESP32 trên QEMU (giai đoạn E1.3).
 * Mọi thời gian tính bằng µs theo đồng hồ của firmware (do người gọi truyền vào).
 */
#ifndef VHAL_DEVICES_H
#define VHAL_DEVICES_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ---- LCD 1602 qua PCF8574: P0 RS, P1 RW, P2 EN, P3 đèn nền, P4..P7 = D4..D7 (như LiquidCrystal_I2C) ---- */
typedef struct {
    uint8_t ddram[128], cgram[64];
    uint8_t ac, ac_cgram, inc, shift_on_write, display, cursor, blink, lines2, four_bit, have_hi, hi;
    int shift;               /* độ dịch màn hình (0..39) */
    uint8_t port;            /* byte PCF8574 gần nhất */
    uint32_t version;        /* tăng mỗi khi nội dung hiển thị đổi */
    uint64_t busy_until;     /* µs: đang chạy lệnh dài (clear / return home) */
} vd_lcd_t;

void vd_lcd_init(vd_lcd_t *l);
void vd_lcd_port_write(vd_lcd_t *l, uint8_t port);                    /* không mô phỏng thời gian bận */
/* timed = 1: bỏ qua mọi lần ghi trong 1,52 ms sau clear / return home, như HD44780 thật */
void vd_lcd_port_write_at(vd_lcd_t *l, uint8_t port, uint64_t now, int timed);
uint8_t vd_lcd_port_read(const vd_lcd_t *l);          /* đọc PCF8574: cờ bận = 0 */
/* 16 mã ký tự đang hiện trên mỗi dòng; on: bật hiển thị; con trỏ (dòng, cột, kiểu 0..3; kiểu 0 nếu ra ngoài 16 cột). */
void vd_lcd_view(const vd_lcd_t *l, uint8_t rows[2][16], int *bl, int *on, int *cr, int *cc, int *cm);
/* F5 (20.3): màn bất kỳ trên cùng DDRAM — 2×16 (1602) hoặc 4×20 (2004: hàng 2/3 nối tiếp hàng 0/1, tức
 * 0x00, 0x40, 0x14, 0x54). rows: nrows*ncols byte liên tiếp. */
void vd_lcd_view_n(const vd_lcd_t *l, int nrows, int ncols, uint8_t *rows, int *bl, int *on, int *cr, int *cc, int *cm);

/* ---- DHT11 / DHT22 (một dây, mức chân) ---- */
typedef struct {
    int type;                /* 11 | 22 */
    int mcu_low;             /* MCU đang kéo dây xuống */
    uint64_t low_since;
    int active;              /* đang phát dạng sóng trả lời */
    uint64_t t0;             /* lúc MCU nhả dây (bắt đầu trả lời) */
    uint32_t edge[90];       /* mốc đổi mức (µs kể từ t0), mức bắt đầu = 1 */
    int nedge;
} vd_dht_t;

void vd_dht_init(vd_dht_t *d, int type);
/* MCU đổi trạng thái chân: driving_low = 1 khi chân là output mức 0. */
void vd_dht_mcu(vd_dht_t *d, int driving_low, uint64_t now, int32_t temp_mc, int32_t hum_mpct);
/* Mức dây khi MCU không kéo xuống (dây có điện trở kéo lên: rảnh = 1). */
int vd_dht_level(vd_dht_t *d, uint64_t now);
/* 5 byte dữ liệu sẽ gửi (để thử nghiệm / đường tắt API). */
void vd_dht_bytes(int type, int32_t temp_mc, int32_t hum_mpct, uint8_t out[5]);

/* ---- HC-SR04 ---- */
typedef struct {
    int trig;
    uint64_t trig_rise;
    uint64_t echo_start, echo_end;   /* echo_end = 0: chưa từng đo */
} vd_sr04_t;

void vd_sr04_init(vd_sr04_t *s);
/* MCU đổi mức chân TRIG. Xung cao >= 8 µs (datasheet 10 µs) rồi xuống -> lên lịch xung ECHO. mm = 0: không có vật. */
void vd_sr04_trig(vd_sr04_t *s, int level, uint64_t now, int32_t mm);
int vd_sr04_echo(const vd_sr04_t *s, uint64_t now);

/* ---- LM75 (I2C, mặc định 0x48): 0 nhiệt độ (11 bit, 0,125 °C, căn trái), 1 config, 2 THYST, 3 TOS ---- */
typedef struct { uint8_t ptr, config; int16_t thyst, tos; } vd_lm75_t;
void vd_lm75_init(vd_lm75_t *l);
void vd_lm75_write(vd_lm75_t *l, const uint8_t *d, size_t n);
void vd_lm75_read(vd_lm75_t *l, uint8_t *d, size_t n, int32_t temp_mc);

/* ---- SSD1306 128x64 (I2C, mặc định 0x3C): mức chip, PROJECT_SPEC 11.4 ---- */
typedef struct {
    uint8_t ram[8][128];       /* GDDRAM: page × cột, bit0 = hàng trên cùng của page */
    uint8_t mode, col, page, col_lo, col_hi, page_lo, page_hi;
    uint8_t on, invert, all_on, seg_remap, com_dec;
    uint8_t cmd[8], cmd_len, cmd_need;
    int dirty;
} vd_ssd_t;
void vd_ssd_init(vd_ssd_t *s);
void vd_ssd_write(vd_ssd_t *s, const uint8_t *d, size_t n);   /* một giao dịch ghi: [control][payload]... */
uint8_t vd_ssd_status(const vd_ssd_t *s);                      /* byte trạng thái khi đọc: bit6 = tắt */
/* Khung row_major_msb (1024 byte) nếu có thay đổi kể từ lần trước: trả 1 và xóa cờ; 0 nếu không đổi. */
int vd_ssd_frame(vd_ssd_t *s, uint8_t fb[1024]);

/* ---- TM1637 (2 dây CLK/DIO, giải mã từ mức dây) ---- */
typedef struct {
    int clk, dio, eff_dio, in_frame, bitcnt, ack, nframe, on, fixed_addr;
    uint8_t cur, frame[16], disp[6];
} vd_tm_t;
void vd_tm_init(vd_tm_t *t);
/* Mức thật trên dây (open-drain có kéo lên). Trả 1 khi nội dung/bật-tắt màn hình vừa đổi. */
int vd_tm_lines(vd_tm_t *t, int clk, int dio);
int vd_tm_dio(const vd_tm_t *t);                 /* mức DIO MCU đọc được (0 trong nhịp ACK) */

/* ---- HX711 (cân, E4 / PROJECT_SPEC 15.4): SCK do MCU lái, DT do chip lái ---- */
typedef struct {
    uint32_t period_us;      /* 100000 (10 mẫu/s) | 12500 (80 mẫu/s) */
    uint32_t pd_us;          /* SCK cao lâu hơn mức này = power-down (datasheet 60 µs; init đặt 60) */
    int sck;                 /* mức SCK MCU đang lái */
    uint64_t sck_rise;       /* lúc SCK lên gần nhất */
    int reading;             /* đang đẩy 24 bit ra */
    int npulse;              /* số xung đã nhận trong lần đọc */
    uint32_t sample;         /* 24 bit (bù 2) đang đẩy ra */
    int dout;                /* mức DT khi đang đọc */
    uint64_t next_ready;     /* lúc có mẫu mới (DT xuống thấp) */
} vd_hx711_t;
void vd_hx711_init(vd_hx711_t *h, int rate_sps, uint64_t now);
/* MCU đổi mức SCK; value = mẫu 24 bit có dấu đo được lúc này (đã kẹp). */
void vd_hx711_sck(vd_hx711_t *h, int level, uint64_t now, int32_t value);
int vd_hx711_dout(const vd_hx711_t *h, uint64_t now);
/* Số đếm cho khối lượng mg: offset + round(g × scale), kẹp 24 bit có dấu. */
int32_t vd_hx711_value(int32_t offset, double scale, int32_t mg);

/* ---- DS3231 (đồng hồ I2C 0x68, E4 / PROJECT_SPEC 15.5) ---- */
typedef struct {
    uint8_t reg[0x13];       /* 0x07..0x12: báo thức, control, status, aging (0x00..0x06 tính từ giờ) */
    uint8_t ptr;
    int64_t base_s;          /* giây kể từ 2000-01-01 00:00:00 tại base_us */
    uint64_t base_us;
    int h12;                 /* giờ đang ở dạng 12 giờ (bit 6 thanh ghi 0x02) */
    int dow_off;             /* thứ (0x03) = (số ngày + dow_off) % 7 + 1 */
    int64_t alarm_checked;   /* giây cuối cùng đã xét báo thức */
    /* F5 (20.3): cùng mô hình cho DS1307 — 0x00..0x06 giờ (bit 7 của 0x00 = CH dừng đồng hồ), 0x07 control,
     * 0x08..0x3F RAM 56 byte; không báo thức, không nhiệt độ; con trỏ quay vòng ở 0x40. */
    int kind;                /* 3231 | 1307 */
    int halted;              /* DS1307: CH = 1 (giờ đứng ở base_s) */
    uint8_t ram[56];
} vd_ds3231_t;
void vd_ds3231_init(vd_ds3231_t *d, uint64_t now);           /* 2000-01-01 00:00:00, OSF = 1 */
void vd_ds1307_init(vd_ds3231_t *d, uint64_t now);           /* 2000-01-01 00:00:00, CH = 0 (đang chạy) */
int64_t vd_ds3231_now(const vd_ds3231_t *d, uint64_t now);  /* giây kể từ 2000-01-01 */
void vd_ds3231_set(vd_ds3231_t *d, int64_t secs, uint64_t now);   /* đặt giờ từ ngoài (pin nuôi: xóa OSF) */
/* Một giao dịch ghi I2C: [con trỏ][dữ liệu...]. Trả 1 nếu firmware vừa đặt giờ (thanh ghi 0x00..0x06). */
int vd_ds3231_write(vd_ds3231_t *d, const uint8_t *data, size_t n, uint64_t now);
void vd_ds3231_read(vd_ds3231_t *d, uint8_t *out, size_t n, uint64_t now, int32_t temp_mc);
/* Lịch: giây kể từ 2000-01-01 <-> "YYYY-MM-DDTHH:MM:SS" (năm 2000..2099). parse trả -1 nếu sai. */
int64_t vd_time_parse(const char *iso);
void vd_time_format(int64_t secs, char out[20]);

/* ==== F6 (PROJECT_SPEC 21.3): mô hình mức chân, dùng chung native + agent QEMU (Renode: bản port Python) ==== */

/* ---- Động cơ DC qua L298N: chiều theo IN1/IN2, tốc độ theo EN (PWM 0..255; EN không nối / mức 1 = 255) ---- */
typedef struct { int dir, duty, brake; } vd_motor_t;
/* Tính trạng thái; trả 1 nếu khác lần trước (cần phát tin). */
int vd_motor_eval(vd_motor_t *m, int in1, int in2, int duty255);

/* ---- Động cơ bước 4 cuộn (28BYJ-48 + ULN2003): mask bit0 = IN1 .. bit3 = IN4. Vòng 8 pha half-step
 * 0x1,0x3,0x2,0x6,0x4,0xC,0x8,0x9; full-step 1 hoặc 2 cuộn là pha cách 2. Đổi sang pha kề (±1..±3) thì pos đổi theo;
 * mẫu lạ (3 cuộn, cuộn đối nhau) hoặc tắt hết thì giữ pha. Nhảy đúng 4 pha (mơ hồ chiều) thì đi tiếp theo chiều đang
 * quay; chưa quay lần nào (lần cấp điện đầu chỉ là rôto nhảy về pha gần nhất, không phải chiều quay) thì không đếm.
 * 4096 nửa bước / vòng. ---- */
#define VD_STEPPER_HALF_STEPS_REV 4096
/* Người gọi chốt MỌI mẫu cuộn đổi, ngay trước lần ghi chân kế tiếp (và ở nhịp 1 ms cho mẫu cuối). Mẫu "ghi dở" giữa hai
 * bước (thư viện ghi lần lượt từng chân) luôn là pha nằm giữa hoặc mẫu lạ, nên đếm vẫn đúng. KHÔNG chờ "đứng yên" theo
 * giờ thật: trước 2026-11-26 chờ 200 µs, làm lỡ cả bước khi Windows tạm dừng luồng firmware (máy bận) -> mất 4 nửa bước. */
typedef struct { int phase; int32_t pos; int dir; int energized; } vd_stepper_t;
void vd_stepper_init(vd_stepper_t *s);
int vd_stepper_coils(vd_stepper_t *s, unsigned mask);   /* 1 nếu pos đổi */

/* ---- 74HC595: cạnh lên SHCP dịch DS vào (Q0 <- DS, Qn <- Qn-1); cạnh lên STCP chốt ra. q bit0 = Q0 ---- */
typedef struct { uint8_t shift, q; int ds, sh, st; } vd_sr595_t;
void vd_sr595_init(vd_sr595_t *r);
int vd_sr595_pins(vd_sr595_t *r, int ds, int sh, int st);  /* 1 nếu q đổi */

/* ---- Encoder KY-040: mỗi nấc = một chu kỳ cầu phương, 4 cạnh cách VD_ENC_EDGE_US. Nghỉ: CLK = DT = 1.
 * Thuận chiều kim đồng hồ (steps > 0): CLK đổi trước DT: (0,1) (0,0) (1,0) (1,1). Ngược: (1,0) (0,0) (0,1) (1,1). ---- */
#define VD_ENC_EDGE_US 2000u
typedef struct { int32_t pending; int dir, sub; uint64_t t_next; int clk, dt, sw; } vd_encoder_t;
void vd_encoder_init(vd_encoder_t *e);
void vd_encoder_add(vd_encoder_t *e, int32_t steps, uint64_t now);
/* Đưa mô hình tới thời điểm now; trả số cạnh vừa xảy ra (bit0 = CLK đổi, bit1 = DT đổi ở cạnh cuối),
 * *next = lúc cạnh kế tiếp (0 = hết). Gọi lặp tới khi trả 0 để không bỏ sót cạnh. */
int vd_encoder_step(vd_encoder_t *e, uint64_t now, uint64_t *next);

/* ---- Bàn phím 4x4: phím r*4 + c theo "123A456B789C*0#D". 8 đường: 0..3 = hàng, 4..7 = cột. Đối xứng như ma trận
 * công tắc thật: một đường đọc 0 khi có phím đang nhấn nối nó với một đường đang bị MCU kéo xuống 0 (code tự quét
 * hàng -> đọc cột, thư viện Keypad lái cột -> đọc hàng: cả hai đều đúng); còn lại 1 (kéo lên). ---- */
typedef struct { uint16_t pressed; } vd_keypad_t;
int vd_keypad_index(char key);                                      /* -1 nếu không phải phím */
int vd_keypad_line(const vd_keypad_t *k, int line, const int low[8]);    /* mức đọc ở đường line (0/1) */

/* ---- P2a (PROJECT_SPEC 32.3): BME280 (Bosch) — thanh ghi thật, hiệu chỉnh cố định, tính ngược dữ liệu thô ----
 * I2C: byte đầu = địa chỉ thanh ghi; ghi nhiều byte theo cặp (thanh ghi, dữ liệu); đọc tự tăng con trỏ.
 * Giá trị đặt: temp m°C, hum m%RH, press Pa. Thời gian đo theo datasheet (phụ lục B, điển hình). */
typedef struct {
    uint8_t ptr, ctrl_hum, ctrl_hum_lat, ctrl_meas, config;
    uint8_t data[8];                 /* 0xF7..0xFE */
    int measuring;                   /* forced đang đo / normal đang trong pha đo */
    uint64_t t_end;                  /* µs: lúc lần đo hiện tại xong */
    int wcount;                      /* vị trí byte trong giao dịch ghi */
} vd_bme280_t;
void vd_bme280_init(vd_bme280_t *b);
void vd_bme280_write(vd_bme280_t *b, const uint8_t *d, size_t n, uint64_t now, int32_t t_mc, int32_t h_m, int32_t p_pa);
void vd_bme280_read(vd_bme280_t *b, uint8_t *d, size_t n, uint64_t now, int32_t t_mc, int32_t h_m, int32_t p_pa);
/* Công thức bù chuẩn của datasheet (để kiểm thử và để tính ngược): T 0,01 °C, P Pa/256 (64 bit), H %RH/1024 */
int32_t vd_bme280_comp_t(int32_t adc_t, int32_t *t_fine);
uint32_t vd_bme280_comp_p(int32_t adc_p, int32_t t_fine);
uint32_t vd_bme280_comp_h(int32_t adc_h, int32_t t_fine);
extern const uint8_t vd_bme280_calib1[26];   /* 0x88..0xA1 */
extern const uint8_t vd_bme280_calib2[7];    /* 0xE1..0xE7 */

/* ---- P2a (32.3): BH1750 (ROHM) — lệnh 1 byte, đọc 2 byte (MSB trước) = lux × 1,2 × MTreg / 69 (H2: × 2) ---- */
typedef struct {
    int on, mode;                    /* mode: 0 chưa đo, 0x10/0x11/0x13 liên tục, 0x20/0x21/0x23 một lần */
    int mtreg;                       /* 31..254, mặc định 69 */
    uint16_t result;
    int measuring;
    uint64_t t_end;
} vd_bh1750_t;
void vd_bh1750_init(vd_bh1750_t *b);
void vd_bh1750_write(vd_bh1750_t *b, const uint8_t *d, size_t n, uint64_t now, int32_t lux);
void vd_bh1750_read(vd_bh1750_t *b, uint8_t *d, size_t n, uint64_t now, int32_t lux);

/* ---- P2b (PROJECT_SPEC 33.3): ADS1115 (TI) — con trỏ 0 conversion, 1 config, 2 Lo_thresh, 3 Hi_thresh ----
 * Ghi: byte đầu = con trỏ, 2 byte sau (MSB trước) = giá trị. Đọc 2 byte từ con trỏ hiện tại.
 * Config: OS[15] MUX[14:12] PGA[11:9] MODE[8] DR[7:5] COMP[4:0]; mặc định 0x8583 (single-shot, AIN0/AIN1, ±2,048 V, 128 SPS). */
typedef struct {
    uint8_t ptr, wcount;
    uint8_t wbuf[2];
    uint16_t config, lo, hi;
    int16_t conv;
    int converting;
    uint64_t t_end;
} vd_ads1115_t;
void vd_ads1115_init(vd_ads1115_t *a);
/* mv[4]: điện áp A0..A3 (mV) */
void vd_ads1115_write(vd_ads1115_t *a, const uint8_t *d, size_t n, uint64_t now, const int32_t mv[4]);
void vd_ads1115_read(vd_ads1115_t *a, uint8_t *d, size_t n, uint64_t now, const int32_t mv[4]);

/* ---- P2b (33.3): INA219 (TI) — 0x00 config, 0x01 shunt (10 µV/LSB), 0x02 bus (4 mV/LSB, bit1 CNVR, bit0 OVF),
 * 0x03 power, 0x04 current, 0x05 calibration. current = shunt × cal / 4096; power = current × bus / 5000. ---- */
typedef struct {
    uint8_t ptr, wcount;
    uint8_t wbuf[2];
    uint16_t config, cal;
    int cnvr;
} vd_ina219_t;
void vd_ina219_init(vd_ina219_t *i);
void vd_ina219_write(vd_ina219_t *i, const uint8_t *d, size_t n, int32_t bus_mv, int32_t current_ma, int32_t shunt_mohm);
void vd_ina219_read(vd_ina219_t *i, uint8_t *d, size_t n, int32_t bus_mv, int32_t current_ma, int32_t shunt_mohm);

/* ---- P2c (34.5): MCP23017 (Microchip), IOCON.BANK = 0 cố định (ghi BANK = 1 bị bỏ qua).
 * Thanh ghi 0x00..0x15: IODIR(A,B) IPOL GPINTEN DEFVAL INTCON IOCON IOCON GPPU INTF INTCAP GPIO OLAT.
 * Bit 0..7 = GPA0..7, bit 8..15 = GPB0..7. Mức chân: chân ra = OLAT; chân vào = linh kiện ngoài lái (drv/ext),
 * không thì GPPU (1) hoặc thả nổi (đọc 0). ---- */
typedef struct {
    uint8_t reg[0x16];
    uint8_t ptr;
    uint16_t drv, ext;      /* bit có linh kiện ngoài lái / mức nó lái */
    uint16_t last;          /* mức chân lần đánh giá ngắt trước (INTCON = 0: so giá trị trước) */
} vd_mcp23017_t;
void vd_mcp23017_init(vd_mcp23017_t *m);
void vd_mcp23017_write(vd_mcp23017_t *m, const uint8_t *d, size_t n);
void vd_mcp23017_read(vd_mcp23017_t *m, uint8_t *d, size_t n);
void vd_mcp23017_drive(vd_mcp23017_t *m, uint16_t drv, uint16_t ext);
uint16_t vd_mcp23017_pins(const vd_mcp23017_t *m);
uint16_t vd_mcp23017_dir(const vd_mcp23017_t *m);       /* bit 1 = chân vào (IODIR) */
uint16_t vd_mcp23017_pullup(const vd_mcp23017_t *m);    /* GPPU */
int vd_mcp23017_int(const vd_mcp23017_t *m, int which); /* mức chân INTA (0) / INTB (1) */

/* ---- P2c (34.5): PCA9685 (NXP). MODE1 0x00 (reset 0x11: SLEEP, ALLCALL), MODE2 0x01, LEDn 0x06 + 4n (ON_L ON_H OFF_L
 * OFF_H, bit 4 của _H = full-ON / full-OFF), ALL_LED 0xFA..0xFD, PRE_SCALE 0xFE (chỉ ghi được khi SLEEP, tối thiểu 3).
 * f = 25 MHz / (4096 × (PRE_SCALE + 1)). Không mô hình RESTART, INVRT, OUTDRV, OE: hết SLEEP là có xung. ---- */
typedef struct {
    uint8_t reg[256];
    uint8_t ptr;
} vd_pca9685_t;
void vd_pca9685_init(vd_pca9685_t *p);
void vd_pca9685_write(vd_pca9685_t *p, const uint8_t *d, size_t n);
void vd_pca9685_read(vd_pca9685_t *p, uint8_t *d, size_t n);
/* Kênh ch: trả 0 = luôn thấp, 1 = có xung (*us độ rộng, *duty255), 2 = luôn cao. */
int vd_pca9685_channel(const vd_pca9685_t *p, int ch, uint32_t *us, uint32_t *duty255);
uint32_t vd_pca9685_hz_x10(const vd_pca9685_t *p);       /* tần số × 10 */

/* ---- P3 (35.4): DS18B20 (Maxim) trên một dây 1-Wire, tối đa 4 cảm biến, mô hình mức chân theo µs.
 * ROM cảm biến i: 28 (i+1) 00 00 00 00 00 CRC8. Dây = AND (open-drain) của MCU và mọi cảm biến; không pull-up thì
 * dây lơ lửng, đọc 1, chip không trả lời. ---- */
#define VD_OW_MAX 4
typedef struct {
    int n;                    /* số cảm biến 0..4 */
    int pull_ok;              /* có kéo lên (module hoặc pull-up trong) */
    int mcu_low;
    int slot_tx;              /* khe hiện tại là khe đọc (chip gửi) */
    uint64_t low_since;
    uint64_t hold_start, hold_end;   /* chip giữ dây thấp trong [hold_start, hold_end) */
    int state;
    unsigned sel;             /* bit i: cảm biến i còn tham gia */
    uint8_t rx;               /* byte đang nhận (LSB trước) */
    int rxn;                  /* số bit đã nhận */
    uint8_t match[8];         /* Match ROM: 64 bit đang nhận */
    int search_bit, search_phase;
    uint8_t txs[VD_OW_MAX][9];/* byte gửi của từng cảm biến (dây = AND) */
    int txlen, txpos;         /* bit (Write Scratchpad: đếm byte) */
    uint8_t rom[VD_OW_MAX][8];
    uint8_t sp[VD_OW_MAX][9];
    uint8_t ee[VD_OW_MAX][3]; /* TH TL config trong EEPROM */
    uint64_t conv_end[VD_OW_MAX];
    int32_t conv_mc[VD_OW_MAX];
    int converting[VD_OW_MAX];
    int presences;            /* số lần trả presence (thử nghiệm) */
} vd_ow_t;
void vd_ow_init(vd_ow_t *o, int sensors, int pull_ok);
/* MCU đổi trạng thái chân; temps_mc: nhiệt độ môi trường từng cảm biến (chụp khi bắt đầu Convert). */
void vd_ow_mcu(vd_ow_t *o, int driving_low, uint64_t now, const int32_t *temps_mc);
int vd_ow_level(vd_ow_t *o, uint64_t now);          /* mức dây MCU đọc được */
int vd_ow_waiting(const vd_ow_t *o);                /* 1 = sau Convert T, MCU đang đọc khe chờ xong */
void vd_ow_rom(int id, uint8_t rom[8]);
uint8_t vd_crc8_maxim(const uint8_t *d, size_t n);
int16_t vd_ds18b20_raw(int32_t temp_mc, int bits);  /* thanh ghi nhiệt độ (1/16 °C) theo độ phân giải */

/* ---- P3 (35.4): WS2812 — giải mã chuỗi xung (QEMU: item RMT) và định dạng khung. ---- */
#define VD_WS_MAX 64
typedef struct {
    uint8_t buf[VD_WS_MAX * 3];
    int nbits;
    int bad;                  /* xung sai độ rộng trong khung đang nhận */
} vd_ws2812_t;
void vd_ws2812_init(vd_ws2812_t *w);
/* Một bit: mức cao high_ns rồi mức thấp low_ns. Trả 1 khi chốt khung hợp lệ (low_ns >= 50 µs), -1 khi khung sai
 * (bỏ khung), 0 khi đang nhận. Khi trả 1: *nbytes = số byte GRB trong buf. */
int vd_ws2812_pulse(vd_ws2812_t *w, uint32_t high_ns, uint32_t low_ns, int *nbytes);
/* Khung GRB (n LED) -> "rrggbb rrggbb ..." (out >= 7*n byte). */
void vd_ws2812_format(const uint8_t *grb, int n, char *out);

/* ---------------------------------------------------------------------- */
/* P4.0 (PROJECT_SPEC 42.4): thiết bị SPI. Byte vào MSB trước, mode do nền SPI kiểm.                */
/* ---------------------------------------------------------------------- */
#define VD_MAX7219_MAX 4
typedef struct {
    int count;                          /* 1..4 module nối chuỗi */
    uint16_t shift[VD_MAX7219_MAX];     /* thanh ghi dịch: shift[0] = module nối DIN của MCU */
    struct {
        uint8_t digit[8], decode, intensity, scan, on, test;
    } m[VD_MAX7219_MAX];
} vd_max7219_t;
void vd_max7219_init(vd_max7219_t *d, int count);
void vd_max7219_byte(vd_max7219_t *d, uint8_t b);    /* một byte MOSI trong lúc CS thấp */
void vd_max7219_latch(vd_max7219_t *d);              /* cạnh lên CS */
/* Ảnh 8 hàng của module k sau shutdown/test/scan/decode (bit 7 = cột trái). */
void vd_max7219_rows(const vd_max7219_t *d, int k, uint8_t rows[8]);

typedef struct {
    int state;           /* 0 = chờ start bit, 1..4 = đọc SGL/D2/D1/D0, 5 = lấy mẫu, 6 = null bit, 7 = dữ liệu */
    int sgl, ch, nout;   /* nout: số bit đã ra sau null bit */
    uint16_t code;       /* kết quả 10 bit đã lấy mẫu */
} vd_mcp3008_t;
void vd_mcp3008_select(vd_mcp3008_t *d);
/* Một byte: tx = MOSI; trả MISO. mv[8] = điện áp kênh, vref_mv > 0. */
uint8_t vd_mcp3008_byte(vd_mcp3008_t *d, uint8_t tx, const int32_t mv[8], int32_t vref_mv);

#ifdef __cplusplus
}
#endif
#endif
