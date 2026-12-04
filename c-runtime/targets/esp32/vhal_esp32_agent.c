/*
 * vhal_esp32_agent.c — lớp móc mỏng cho firmware ESP32 THẬT chạy trong QEMU-Espressif (giai đoạn D).
 *
 * QEMU-Espressif chạy CPU/FreeRTOS/IDF thật nhưng model GPIO chỉ là vỏ (không lưu GPIO_OUT,
 * không có đường input) và không có ADC. Vì firmware do chính ta build, ta link thêm file này
 * với -Wl,--wrap=... để:
 *   - báo mỗi lần gpio_set_level / đổi duty LEDC  -> hàng đợi sự kiện trong RAM
 *   - gpio_get_level / ADC đọc giá trị do host đặt  <- vùng input trong RAM
 * Host (qemu_runner.py) đọc/ghi vùng `vhal_mb` qua kênh qtest của QEMU (địa chỉ lấy từ ELF).
 * Mọi thứ khác (CPU, ngắt timer, FreeRTOS, UART, printf, crash/watchdog) là hàng thật.
 */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_timer.h"
#include "esp_cpu.h"
#include "esp_rom_sys.h"
#include "esp_attr.h"
#include "driver/i2c.h"          /* API I2C legacy (IDF) — chỉ để lấy kiểu, mọi hàm đều bị wrap */
#include "driver/i2c_master.h"   /* API I2C mới (IDF >= 5.2) */
#include "driver/spi_master.h"   /* P4.0: API SPI master (IDF) — mọi hàm dùng tới đều bị wrap */
#include "vhal_devices.h"        /* mô hình thiết bị dùng chung với native (c-runtime/src/vhal_devices.c) */
#include "hal/wdt_hal.h"         /* tắt IWDT ở chế độ thời gian thực (xem iwdt_off) */
#include "soc/timer_group_struct.h"

#define VHAL_MB_MAGIC 0x4C414856u /* "VHAL" */
#define VHAL_EV_N     256u
#ifndef VHAL_NPIN              /* M2: S3 49, C3 22 (build_esp32.CHIPS) */
#define VHAL_NPIN     40
#endif

/* EV_PULSE: độ rộng xung LEDC (µs) trên chân servo; EV_SEG7: pin = bật màn hình, value = 4 byte chữ số */
enum { VHAL_EV_GPIO = 1, VHAL_EV_PWM = 2, VHAL_EV_PULSE = 3, VHAL_EV_SEG7 = 4,
       VHAL_EV_STEPPER = 5, VHAL_EV_SR595 = 6,           /* F6: pin = id, value = pos (int32) / q */
       VHAL_EV_MCP = 7,      /* P2c: value = mức 16 chân | IODIR << 16 */
       VHAL_EV_PCA = 8,      /* P2c: pin = kênh, value = trạng thái << 24 | duty255 << 16 | µs (0 = thấp, 1 = xung, 2 = cao) */
       VHAL_EV_WS1 = 9 };    /* M2: khung WS2812 một LED (LED RGB trên board), value = R << 16 | G << 8 | B */

/* Đấu dây (PROJECT_SPEC 13.5): build_esp32 truyền -D theo vhal.json; -1 = không nối */
#ifndef VHAL_W_I2C_SDA
#define VHAL_W_I2C_SDA 21
#endif
#ifndef VHAL_W_I2C_SCL
#define VHAL_W_I2C_SCL 22
#endif
#ifndef VHAL_W_OLED
#define VHAL_W_OLED 0x3C
#endif
#ifndef VHAL_W_LM75
#define VHAL_W_LM75 0x48
#endif
#ifndef VHAL_W_LCD
#define VHAL_W_LCD 0x27
#endif
/* F5 (PROJECT_SPEC 20.3): LCD 2004 (4 hàng) và đồng hồ DS3231/DS1307 */
/* F6 (PROJECT_SPEC 21.3): mảng chân, -1 = không nối. build_esp32 truyền -DVHAL_W_STP={...} */
#ifndef VHAL_W_STP
#define VHAL_W_STP {-1, -1, -1, -1, -1, -1, -1, -1}
#endif
#ifndef VHAL_W_SR
#define VHAL_W_SR {-1, -1, -1, -1, -1, -1}
#endif
#ifndef VHAL_W_ENC
#define VHAL_W_ENC {-1, -1, -1, -1, -1, -1}
#endif
#ifndef VHAL_W_KP
#define VHAL_W_KP {-1, -1, -1, -1, -1, -1, -1, -1}
#endif
#ifndef VHAL_W_LCD_ROWS
#define VHAL_W_LCD_ROWS 2
#endif
#ifndef VHAL_W_RTC
#define VHAL_W_RTC (-1)
#endif
#ifndef VHAL_W_BME      /* P2a (32.3): BME280 / BH1750, -1 = không gắn */
#define VHAL_W_BME (-1)
#endif
#ifndef VHAL_W_BH
#define VHAL_W_BH (-1)
#endif
#ifndef VHAL_W_ADS      /* P2b (33.3): ADS1115 / INA219, -1 = không gắn */
#define VHAL_W_ADS (-1)
#endif
#ifndef VHAL_W_INA
#define VHAL_W_INA (-1)
#endif
#ifndef VHAL_W_MCP      /* P2c (34.5): MCP23017 / PCA9685, -1 = không gắn; INTA/INTB: chân GPIO, -1 = không nối */
#define VHAL_W_MCP (-1)
#endif
#ifndef VHAL_W_MCP_INTA
#define VHAL_W_MCP_INTA (-1)
#endif
#ifndef VHAL_W_MCP_INTB
#define VHAL_W_MCP_INTB (-1)
#endif
#ifndef VHAL_W_PCA
#define VHAL_W_PCA (-1)
#endif
#ifndef VHAL_MCP_DRV0    /* chân MCP do linh kiện lái lúc nhả hết (nút kích mức cao luôn lái) */
#define VHAL_MCP_DRV0 0u
#endif
#ifndef VHAL_W_RTC_KIND
#define VHAL_W_RTC_KIND 3231
#endif
#ifndef VHAL_W_TM_CLK
#define VHAL_W_TM_CLK 16
#endif
#ifndef VHAL_W_TM_DIO
#define VHAL_W_TM_DIO 17
#endif
#ifndef VHAL_W_DHT
#define VHAL_W_DHT 15
#endif
#ifndef VHAL_W_DHT_TYPE
#define VHAL_W_DHT_TYPE 22
#endif
#ifndef VHAL_W_TRIG
#define VHAL_W_TRIG 12
#endif
#ifndef VHAL_W_ECHO
#define VHAL_W_ECHO 39
#endif
#ifndef VHAL_W_SERVO0
#define VHAL_W_SERVO0 33
#endif
#ifndef VHAL_W_SERVO1
#define VHAL_W_SERVO1 (-1)
#endif
#ifndef VHAL_W_OW          /* P3 (35.4): DS18B20 trên 1-Wire: chân, số cảm biến, module có điện trở kéo lên */
#define VHAL_W_OW (-1)
#endif
#ifndef VHAL_W_OW_N
#define VHAL_W_OW_N 0
#endif
#ifndef VHAL_W_OW_PU
#define VHAL_W_OW_PU 1
#endif
#ifndef VHAL_W_WS          /* P3: dải WS2812: chân, số LED */
#define VHAL_W_WS (-1)
#endif
#ifndef VHAL_W_WS_N
#define VHAL_W_WS_N 0
#endif
#ifndef VHAL_W_SPI_BUS     /* P4.0 (42.4): bus SPI có thiết bị (FSPI 1, HSPI 2, VSPI 3), -1 = không lắp */
#define VHAL_W_SPI_BUS (-1)
#endif
#ifndef VHAL_W_M72_CS      /* MAX7219: chân CS, số module nối chuỗi */
#define VHAL_W_M72_CS (-1)
#endif
#ifndef VHAL_W_M72_N
#define VHAL_W_M72_N 1
#endif
#ifndef VHAL_W_M38_CS      /* MCP3008: chân CS, Vref (mV) */
#define VHAL_W_M38_CS (-1)
#endif
#ifndef VHAL_W_M38_VREF
#define VHAL_W_M38_VREF 3300
#endif
#define VHAL_SPL_N 32u     /* vòng log SPI trong mailbox (mỗi mục = một lần gọi API) */

#ifndef VHAL_BTN_MASK      /* chân nút: host điều khiển mức đọc vào (mặc định: nhả) */
#define VHAL_BTN_MASK  0ull
#endif
#ifndef VHAL_BTN_LEVEL
#define VHAL_BTN_LEVEL 0ull
#endif

typedef struct {
  uint32_t magic;
  uint32_t version;
  volatile uint32_t ev_head;            /* firmware ghi */
  volatile uint32_t ev_tail;            /* host ghi */
  volatile uint32_t ev[VHAL_EV_N][3];   /* t_ms, type<<8|pin, value */
  volatile uint32_t in_seq;             /* host tăng sau khi đổi input */
  volatile uint32_t in_mask_lo, in_mask_hi;
  volatile uint32_t in_level_lo, in_level_hi;
  volatile int32_t adc[10];             /* ADC1 kênh 0..9; < 0 = không ghi đè */
  volatile uint32_t dropped;
  /* ---- v2 (E1.3) ---- */
  volatile int32_t temp_mc, dht_t, dht_h, dist_mm;   /* host ghi: LM75, DHT (m°C, m%RH), HC-SR04 (mm) */
  volatile uint32_t oled_seq;                         /* agent tăng sau mỗi khung OLED mới */
  volatile uint8_t oled_fb[1024];                     /* row_major_msb */
  volatile uint32_t lcd_seq;
  volatile uint8_t lcd_rows[32], lcd_cgram[64];
  volatile uint32_t lcd_flags;                        /* bl | on<<1 | dòng<<4 | cột<<8 | kiểu con trỏ<<16 */
  /* ---- v3 (E3): đồng hồ ảo. Từ v3, ev[k][0] là µs (32 bit thấp của esp_timer), không còn là ms ---- */
  volatile uint32_t vt_mode;                          /* host ghi lúc dừng khởi động: 1 = đồng hồ ảo */
  /* agent chép khối dưới đây lúc dừng (runner đọc một lần); halt_seq tăng mỗi lần dừng */
  volatile uint32_t halt_reason;                      /* VT_BOOT / VT_UNTIL / VT_DRAIN */
  volatile uint32_t now_lo, now_hi;                   /* esp_timer lúc dừng (µs) */
  volatile uint32_t snap_head, snap_oled, snap_lcd;   /* ev_head, oled_seq, lcd_seq lúc dừng */
  volatile uint32_t next_lo, next_hi;                 /* VT_UNTIL: esp_timer kế tiếp sẽ nổ (µs), 0 = không rõ */
  volatile uint32_t halt_seq;
  volatile uint32_t until_lo, until_hi;               /* host: dừng khi esp_timer tới mốc này (µs) */
  /* ---- v4 (F5): thêm ở cuối, offset cũ giữ nguyên ---- */
  volatile uint8_t lcd_rows4[80];                     /* LCD 2004: 4 hàng × 20 (lcd_seq dùng chung) */
  volatile uint32_t rtc_in_seq, rtc_in_lo, rtc_in_hi; /* host: đặt giờ (giây từ 2000-01-01), tăng seq SAU */
  volatile uint32_t rtc_out_seq, rtc_out_lo, rtc_out_hi;   /* agent: firmware vừa ghi giờ vào chip */
  /* ---- v5 (F6): host ghi, agent đọc (tăng in_seq như input khác) ---- */
  volatile int32_t enc_total[2];                      /* tổng số nấc host đã gửi (cộng dồn) */
  volatile uint32_t enc_sw[2];                        /* 1 = nút encoder đang nhấn */
  volatile uint32_t kp_mask;                          /* bit r*4+c = phím đang nhấn */
  /* ---- v6 (P2a, 32.4): giá trị đặt cho BME280 / BH1750: T m°C, H m%RH, P Pa, lux ---- */
  volatile int32_t env[4];
  /* ---- v7 (P2b, 33.4): ADS1115 A0..A3 mV, INA219 bus mV, dòng mA ---- */
  volatile int32_t meas[6];
  /* ---- v8 (P2c, 34.5): chân MCP23017 do linh kiện ngoài lái (bit) và mức nó lái; host ghi rồi tăng in_seq ---- */
  volatile uint32_t mcp_drv, mcp_ext;
  /* ---- v9 (P3, 35.4): host ghi nhiệt độ DS18B20 id 0..3 (m°C); agent ghi khung WS2812 rồi tăng ws_seq ---- */
  volatile int32_t ds_t[4];
  volatile uint32_t ws_seq, ws_n;
  volatile uint8_t ws_grb[192];
  /* ---- v10 (P4.0, 42.4): host ghi mV MCP3008 ch0..7 rồi tăng in_seq; agent ghi ảnh MAX7219 (tăng m72_seq),
   *      bit cảnh báo SPI (host in một lần) và vòng log SPI (host nhớ đuôi, mục quá cũ bị đè -> spl_dropped) ---- */
  volatile int32_t m38_mv[8];
  volatile uint32_t m72_seq, m72_n;
  volatile uint8_t m72_rows[32], m72_int[4];
  volatile uint32_t spi_warn;
  volatile uint32_t spl_head, spl_dropped;
  volatile struct {
    uint32_t t_us, hz;
    uint8_t dev, mode, lsb, bus;       /* dev: bit0 MAX7219, bit1 MCP3008 (0 = không thiết bị nào được chọn) */
    uint16_t len, nlog;                /* len = tổng byte của lần gọi, nlog = số byte ghi lại (≤ 64) */
    uint8_t tx[64], rx[64];
  } spl[VHAL_SPL_N];
} vhal_mb_t;

vhal_mb_t vhal_mb __attribute__((used)) = {
  .magic = VHAL_MB_MAGIC, .version = 10,
  .in_mask_lo = (uint32_t)VHAL_BTN_MASK, .in_mask_hi = (uint32_t)(VHAL_BTN_MASK >> 32),
  .in_level_lo = (uint32_t)VHAL_BTN_LEVEL, .in_level_hi = (uint32_t)(VHAL_BTN_LEVEL >> 32),
  .adc = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 },
  .temp_mc = 25000, .dht_t = 25000, .dht_h = 60000, .dist_mm = 1000,
  .env = { 25000, 50000, 101325, 100 },
  .meas = { 0, 0, 0, 0, 5000, 0 },
  .mcp_drv = VHAL_MCP_DRV0, .mcp_ext = 0,
  .ds_t = { 25000, 25000, 25000, 25000 },
};

static portMUX_TYPE s_mux = portMUX_INITIALIZER_UNLOCKED;

int64_t __real_esp_timer_get_time(void);

/* ---------------- Đồng hồ ảo (E3, PROJECT_SPEC 14.2) ----------------
 * Chấm bài: runner chạy QEMU với -icount (thời gian = số lệnh đã chạy, CPU rảnh thì nhảy tới timer kế tiếp)
 * nên mọi thứ tất định. Runner đặt breakpoint (gdbstub) ở vhal_vt_bp: mỗi lần agent gọi nó, CẢ máy ảo đứng
 * yên đúng thời điểm đó; runner đọc sự kiện / ghi input rồi cho chạy tiếp. Agent dừng:
 *   VT_BOOT  - đầu setup() (thời điểm ảo 0), trước mọi code người dùng;
 *   VT_UNTIL - esp_timer tới mốc `until` do runner đặt (bridge gửi {"type":"run","until":T});
 *   VT_DRAIN - hàng đợi sự kiện đầy 3/4 (runner đọc rồi chạy tiếp ngay, không mất sự kiện).
 * Chạy thường (không có gdb) thì vhal_vt_bp chỉ là một hàm rỗng.
 * Breakpoint đặt ở nhãn vhal_vt_bp_at (lệnh nop giữa hàm, không phải lệnh `entry` đầu hàm); runner chạy tiếp
 * bằng cách ghi PC = vhal_vt_bp_after rồi 'c' (bước 's' rồi 'c' làm gdbstub QEMU 9.2 đóng kết nối; watchpoint
 * thì dừng TRƯỚC lệnh ghi nên cũng phải bước qua). */
enum { VT_BOOT = 1, VT_UNTIL = 2, VT_DRAIN = 3 };

void IRAM_ATTR __attribute__((noinline, used)) vhal_vt_bp(void)
{
  __asm__ __volatile__(".global vhal_vt_bp_at\n"
                       "vhal_vt_bp_at:\n"
                       "  nop\n"
                       ".global vhal_vt_bp_after\n"
                       "vhal_vt_bp_after:\n" ::: "memory");
}

static void IRAM_ATTR vt_halt(uint32_t reason)
{
  int64_t now = __real_esp_timer_get_time();
  vhal_mb.halt_reason = reason;
  vhal_mb.now_lo = (uint32_t)now;
  vhal_mb.now_hi = (uint32_t)((uint64_t)now >> 32);
  vhal_mb.snap_head = vhal_mb.ev_head;
  vhal_mb.snap_oled = vhal_mb.oled_seq;
  vhal_mb.snap_lcd = vhal_mb.lcd_seq;
  {
    /* runner dùng để bỏ qua các bước yên lặng (không task nào thức, không timer nào nổ trước mốc này) */
    int64_t next = reason == VT_UNTIL ? esp_timer_get_next_alarm() : 0;
    vhal_mb.next_lo = (uint32_t)next;
    vhal_mb.next_hi = (uint32_t)((uint64_t)next >> 32);
  }
  vhal_mb.halt_seq = vhal_mb.halt_seq + 1;
#if defined(__XTENSA__)
  __asm__ __volatile__("memw" ::: "memory");
#else
  __asm__ __volatile__("fence" ::: "memory");   /* M2: ESP32-C3 (RISC-V) */
#endif
  vhal_vt_bp();                                /* <- breakpoint của runner */
}

void __real_esp_rom_delay_us(uint32_t us);

static void push(uint32_t type, uint32_t pin, uint32_t value)
{
  uint32_t t, used;
  /* Thời gian thực: host đọc vòng đệm mỗi ~15 ms. QEMU chạy hết tốc độ (không bị Windows bóp CPU) sinh hơn 256 sự
   * kiện trong khoảng đó (shiftOut 595 + stepper) -> trước đây bị bỏ (dropped), UI thấy stepper/595 sai
   * (F6 09_conveyor, 2026-12-02). Gần đầy thì chờ host rút bớt, tối đa ~100 ms, rồi mới chấp nhận bỏ.
   * Không chờ trong ngắt / khi đang giữ khóa (xPortInIsrContext) và không dùng ở giờ ảo (đã có VT_DRAIN). */
  if (!vhal_mb.vt_mode && !xPortInIsrContext()) {
    for (int i = 0; i < 1000 && vhal_mb.ev_head - vhal_mb.ev_tail >= VHAL_EV_N * 3 / 4; i++)
      __real_esp_rom_delay_us(100);
  }
  t = (uint32_t)__real_esp_timer_get_time();   /* µs (v3); giờ thật của QEMU, không qua giờ ảo */
  portENTER_CRITICAL_SAFE(&s_mux);
  uint32_t h = vhal_mb.ev_head;
  if (h - vhal_mb.ev_tail >= VHAL_EV_N) {
    vhal_mb.dropped++;
  } else {
    volatile uint32_t *e = vhal_mb.ev[h % VHAL_EV_N];
    e[0] = t;
    e[1] = (type << 8) | pin;
    e[2] = value;
    vhal_mb.ev_head = h + 1;
  }
  used = vhal_mb.ev_head - vhal_mb.ev_tail;
  portEXIT_CRITICAL_SAFE(&s_mux);
  if (vhal_mb.vt_mode && used >= VHAL_EV_N * 3 / 4) vt_halt(VT_DRAIN);
}

static int input_level(int pin, int *level)
{
  if (pin < 0 || pin >= 64) return 0;
  uint32_t m = pin < 32 ? vhal_mb.in_mask_lo : vhal_mb.in_mask_hi;
  uint32_t l = pin < 32 ? vhal_mb.in_level_lo : vhal_mb.in_level_hi;
  if (!((m >> (pin & 31)) & 1u)) return 0;
  *level = (int)((l >> (pin & 31)) & 1u);
  return 1;
}

/* ---------------- Thiết bị mức chân (E1.3): TM1637, DHT, HC-SR04 ---------------- */
static vd_tm_t s_tm;
static vd_dht_t s_dht;
static vd_sr04_t s_sr04;
static portMUX_TYPE s_dev = portMUX_INITIALIZER_UNLOCKED;
static uint8_t s_out[VHAL_NPIN], s_od[VHAL_NPIN], s_lvl[VHAL_NPIN], s_pu[VHAL_NPIN], s_dev_ready;
/* P3: DS18B20. Mỗi cạnh trên dây 1-Wire kéo dài giờ ảo giao dịch thêm VHAL_OW_HOLD µs (khe ~70 µs: cả chuỗi
 * Search ROM / Convert / đọc scratchpad tính bằng giờ ảo, tất định dù QEMU nhanh chậm). */
#define VHAL_OW_HOLD 2000u
static vd_ow_t s_ow;
static uint64_t s_ow_until;

/* Đồng hồ mô hình (s_mt, µs) cho các thiết bị có thời gian (DHT, HC-SR04).
 * Ngoài giao dịch: theo giờ thật esp_timer - một đồng hồ CHUNG cho cả hai core (CCOUNT thì riêng từng core,
 * task không ghim core chuyển qua lại là lệch). esp_timer trên QEMU đọc chậm nên chỉ đọc khi thật cần.
 * Trong giao dịch - DHT đang trả lời (~5 ms) hoặc HC-SR04 từ lúc nhận TRIG tới hết ECHO - là GIỜ ẢO: mỗi lần
 * QUAN SÁT thời gian (chạm chân có mô hình, hay gọi esp_timer_get_time/micros/delayMicroseconds) tiến đúng
 * VHAL_TX_STEP µs và không đọc giờ thật, bất kể QEMU nhanh/chậm (dịch mã TCG lần đầu, Windows giành CPU có thể
 * khựng hàng ms -> giờ thật nhảy qua cả giao dịch hoặc làm sai độ rộng ±30%; đọc esp_timer hàng nghìn lần lúc
 * khoá ngắt -> Interrupt WDT). Bước cố định giữ đúng tỉ lệ số vòng đếm LOW/HIGH mà thư viện Adafruit DHT dùng
 * để giải bit; code đo bằng esp_timer (IDF bit-bang...) đo đúng độ rộng xung mô hình; vòng chờ bận
 * (delayMicroseconds) vẫn tiến. pulseIn (đo bằng CCOUNT) thì được wrap riêng.
 * Hết giao dịch: giờ ảo kéo dài thêm VHAL_TX_GRACE µs (vài lần đọc giờ ngay sau - "đọc giờ kết thúc phép
 * đo" - vẫn tất định; đọc esp_timer thật trên QEMU tốn hàng trăm µs), rồi esp_timer KHÔNG nhảy về giờ thật
 * mà chạy x2 đuổi kịp (hoặc x1/2 chờ giờ thật nếu giờ ảo đang đi trước - không bao giờ lùi) rồi trở lại giờ
 * thật - không lệch lâu dài, vì esp_timer.c của IDF cũng gọi hàm này để đặt alarm. */
#define VHAL_TX_STEP 3u
#define VHAL_TX_GRACE 200u
#define VHAL_TX_BAIL_US 500000   /* giờ ảo quá 0,5 s thật (MCU bỏ ngang, không quan sát nữa) -> thôi */
int64_t __real_esp_timer_get_time(void);
static uint64_t s_mt, s_mt_real;
static volatile uint8_t s_vt_on;          /* đang giờ ảo */
static int64_t s_vt0, s_vt_real0;         /* giờ chương trình / giờ thật lúc vào giờ ảo */
static uint64_t s_vt_mt0;                 /* s_mt lúc vào giờ ảo */
static volatile uint8_t s_cu_on, s_cu_fast;   /* đang đuổi kịp giờ thật; x2 (1) hay x1/2 (0) */
static int64_t s_cu_v0, s_cu_r0;          /* giờ chương trình / giờ thật lúc bắt đầu đuổi */

/* Giờ ảo còn tới khi nào: cạnh cuối của giao dịch DHT / hết ECHO, cộng khoảng đệm */
static uint64_t IRAM_ATTR tx_until(void)
{
  uint64_t u = s_sr04.echo_end;
  if (s_dht.active && s_dht.nedge > 0 && s_dht.t0 + s_dht.edge[s_dht.nedge - 1] > u)
    u = s_dht.t0 + s_dht.edge[s_dht.nedge - 1];
  if (s_ow_until > u) u = s_ow_until;
  return u + VHAL_TX_GRACE;
}

/* Giờ chương trình nhìn thấy (ngoài giờ ảo) ứng với giờ thật r */
static int64_t IRAM_ATTR prog_time(int64_t r)
{
  if (s_cu_on) {
    int64_t dt = r - s_cu_r0, c = s_cu_fast ? s_cu_v0 + 2 * dt : s_cu_v0 + dt / 2;
    if (s_cu_fast ? c < r : c > r) return c;
    s_cu_on = 0;
  }
  return r;
}

/* Rời giờ ảo (trong critical section): bắt đầu đuổi kịp từ giá trị ảo hiện tại */
static void IRAM_ATTR vt_end(int64_t r)
{
  s_cu_v0 = s_vt0 + (int64_t)(s_mt - s_vt_mt0);
  s_cu_r0 = r;
  s_cu_fast = s_cu_v0 < r;
  s_cu_on = s_cu_v0 != r;
  s_mt_real = (uint64_t)r;       /* s_mt không cộng thêm phần giờ thật đã trôi trong giao dịch */
  s_vt_on = 0;
}

/* write: MCU vừa GHI lên chân (khác với đọc). Ghi trong khoảng đệm sau giao dịch = chương trình đã sang việc
 * khác (vd. tín hiệu start DHT ngay sau khi đo HC-SR04, giữ LOW bằng esp_rom_delay_us - không quan sát được)
 * -> về giờ thật ngay. */
static uint64_t model_now(int p, int write)
{
  (void)p;
  /* Đồng hồ ảo (-icount) cũng cần giờ ảo giao dịch: QEMU chạy 2 core LẦN LƯỢT, core đang đọc DHT có thể bị
   * dừng cả quãng dài trong khi thời gian vẫn trôi -> thư viện lỡ cạnh, lệch bit, chờ mãi khi khóa ngắt. */
  if (s_vt_on && write && s_mt + VHAL_TX_GRACE >= tx_until()) vt_end(__real_esp_timer_get_time());
  if (s_vt_on) {
    s_mt += VHAL_TX_STEP;
    if (s_mt >= tx_until()) vt_end(__real_esp_timer_get_time());
  } else {
    uint64_t r = (uint64_t)__real_esp_timer_get_time();
    if (!s_mt_real) s_mt_real = r;
    s_mt += r - s_mt_real;
    s_mt_real = r;
  }
  return s_mt;
}

/* Bắt đầu một giao dịch (trong critical section, ngay sau model_now) */
static void tx_begin(uint64_t now)
{
  int64_t r;
  if (s_vt_on) return;           /* giao dịch nối tiếp: giữ mốc cũ cho giờ ảo liên tục */
  r = __real_esp_timer_get_time();
  s_vt0 = prog_time(r);
  s_vt_real0 = r;
  s_cu_on = 0;
  s_vt_mt0 = now;
  s_vt_on = 1;
}

/* esp_timer_get_time (micros/millis/delayMicroseconds của Arduino cũng gọi nó). IRAM vì IDF có thể gọi lúc
 * cache flash tắt. */
int64_t IRAM_ATTR __wrap_esp_timer_get_time(void)
{
  int64_t r = __real_esp_timer_get_time(), v;
  if (s_vt_on) {
    portENTER_CRITICAL_SAFE(&s_dev);
    if (s_vt_on) {
      if (r - s_vt_real0 < VHAL_TX_BAIL_US || s_mt < s_ow_until) {   /* 1-Wire còn hoạt động: không bỏ */
        s_mt += VHAL_TX_STEP;
        v = s_vt0 + (int64_t)(s_mt - s_vt_mt0);
        if (s_mt >= tx_until()) vt_end(r);
        portEXIT_CRITICAL_SAFE(&s_dev);
        return v;
      }
      vt_end(r);
    }
    portEXIT_CRITICAL_SAFE(&s_dev);
  }
  return prog_time(r);
}

static void dev_init(void)
{
  if (s_dev_ready) return;
  vd_tm_init(&s_tm);
  vd_dht_init(&s_dht, VHAL_W_DHT_TYPE);
  vd_sr04_init(&s_sr04);
  vd_ow_init(&s_ow, VHAL_W_OW_N, VHAL_W_OW_PU);
  s_dev_ready = 1;
}

/* Mức thật trên dây: chân không lái (input hoặc open-drain mức 1) = 1 nhờ điện trở kéo lên của module */
static int line(int p)
{
  if (p < 0 || p >= VHAL_NPIN) return 1;
  return (s_out[p] && (!s_od[p] || !s_lvl[p])) ? s_lvl[p] : 1;
}

static int f6_pin_changed(int p);              /* F6: cuối khối GPIO */
static int f6_level(int p, int *lv);

static void pin_changed(int p)
{
  uint64_t now;
  if (f6_pin_changed(p)) return;
  if (p >= 0 && p == VHAL_W_OW) {                      /* P3: DS18B20 */
    portENTER_CRITICAL_SAFE(&s_dev);
    dev_init();
    now = model_now(p, 0);
    s_ow.pull_ok = VHAL_W_OW_PU || s_pu[p];
    vd_ow_mcu(&s_ow, s_out[p] && !s_lvl[p], now, (const int32_t *)vhal_mb.ds_t);
    /* Chờ Convert (tới 750 ms, MCU đọc khe liên tục): giờ thật, không giữ giờ ảo cả giây (lệch đồng hồ -icount).
     * Reset / lệnh / Search / đọc scratchpad: giờ ảo. */
    if (!vd_ow_waiting(&s_ow)) {
      s_ow_until = now + VHAL_OW_HOLD;
      tx_begin(now);
    }
    portEXIT_CRITICAL_SAFE(&s_dev);
    return;
  }
  if (p != VHAL_W_TM_CLK && p != VHAL_W_TM_DIO && p != VHAL_W_DHT && p != VHAL_W_TRIG) return;
  portENTER_CRITICAL_SAFE(&s_dev);
  dev_init();
  now = (p == VHAL_W_DHT || p == VHAL_W_TRIG || p == VHAL_W_ECHO) ? model_now(p, 1) : 0;   /* TM1637 không cần giờ */
  if (p == VHAL_W_TM_CLK || p == VHAL_W_TM_DIO) {
    if (vd_tm_lines(&s_tm, line(VHAL_W_TM_CLK), line(VHAL_W_TM_DIO))) {
      uint32_t d = ((uint32_t)s_tm.disp[0] << 24) | ((uint32_t)s_tm.disp[1] << 16) |
                   ((uint32_t)s_tm.disp[2] << 8) | s_tm.disp[3];
      portEXIT_CRITICAL_SAFE(&s_dev);
      push(VHAL_EV_SEG7, (uint32_t)s_tm.on, d);
      return;
    }
  }
  if (p == VHAL_W_DHT) {
    int was = s_dht.active;
    vd_dht_mcu(&s_dht, s_out[p] && !s_lvl[p], now, vhal_mb.dht_t, vhal_mb.dht_h);
    if (s_dht.active && !was) tx_begin(now);
  }
  if (p == VHAL_W_TRIG) {
    uint64_t was = s_sr04.echo_end;
    vd_sr04_trig(&s_sr04, s_out[p] && s_lvl[p], now, vhal_mb.dist_mm);
    if (s_sr04.echo_end != was) tx_begin(now);
  }
  portEXIT_CRITICAL_SAFE(&s_dev);
}

/* Mức đọc vào từ thiết bị mô phỏng; 0 nếu chân không thuộc thiết bị nào */
/* ---- P2c (34.5): MCP23017 / PCA9685 (mô hình dùng chung vhal_devices.c) ---- */
static vd_mcp23017_t s_mcp;
static vd_pca9685_t s_pca;
static uint8_t s_p2c_ready;
static uint32_t s_mcp_seen_drv = 0xFFFFFFFFu, s_mcp_seen_ext = 0xFFFFFFFFu, s_mcp_sent = 0xFFFFFFFFu;
static uint32_t s_pca_sent[16];
static int s_int_sent[2] = { -1, -1 };

static void p2c_init(void)             /* trong s_dev */
{
  if (s_p2c_ready) return;
  s_p2c_ready = 1;
  vd_mcp23017_init(&s_mcp);
  vd_pca9685_init(&s_pca);
  vd_mcp23017_drive(&s_mcp, (uint16_t)vhal_mb.mcp_drv, (uint16_t)vhal_mb.mcp_ext);
  s_mcp_seen_drv = vhal_mb.mcp_drv;
  s_mcp_seen_ext = vhal_mb.mcp_ext;
}

static int p2c_level(int p, int *lv)
{
  if (p < 0 || VHAL_W_MCP < 0 || (p != VHAL_W_MCP_INTA && p != VHAL_W_MCP_INTB)) return 0;
  portENTER_CRITICAL_SAFE(&s_dev);
  p2c_init();
  *lv = vd_mcp23017_int(&s_mcp, p == VHAL_W_MCP_INTB);
  portEXIT_CRITICAL_SAFE(&s_dev);
  return 1;
}

static int device_level(int p, int *lv)
{
  uint64_t now;
  if (f6_level(p, lv)) return 1;
  if (p2c_level(p, lv)) return 1;
  if (p >= 0 && p == VHAL_W_OW) {                      /* P3: DS18B20 */
    portENTER_CRITICAL_SAFE(&s_dev);
    dev_init();
    now = model_now(p, 0);
    *lv = vd_ow_level(&s_ow, now);
    portEXIT_CRITICAL_SAFE(&s_dev);
    return 1;
  }
  if (p != VHAL_W_TM_DIO && p != VHAL_W_DHT && p != VHAL_W_ECHO) return 0;
  portENTER_CRITICAL_SAFE(&s_dev);
  dev_init();
  now = (p == VHAL_W_DHT || p == VHAL_W_TRIG || p == VHAL_W_ECHO) ? model_now(p, 0) : 0;   /* TM1637 không cần giờ */
  if (p == VHAL_W_TM_DIO) *lv = vd_tm_dio(&s_tm);
  else if (p == VHAL_W_DHT) *lv = (s_out[p] && !s_lvl[p]) ? 0 : vd_dht_level(&s_dht, now);
  else *lv = vd_sr04_echo(&s_sr04, now);
  portEXIT_CRITICAL_SAFE(&s_dev);
  return 1;
}

/* pulseIn của Arduino trên chân ECHO: trả ĐÚNG độ rộng xung mô hình. Bản gốc đo bằng CCOUNT giữa hai lần
 * đọc chân; QEMU khựng (dịch mã, Windows giành CPU) làm sai ±30%. Vẫn chờ giờ thật tới hết xung và giữ
 * timeout (xung dài quá timeout -> 0 sau timeout µs).
 * Chân khác, hay không có xung nào đang chờ -> bản gốc. Code IDF tự đo bằng esp_timer thì nhờ giờ ảo ở trên. */
unsigned long __real_pulseIn(uint8_t pin, uint8_t state, unsigned long timeout);
unsigned long __real_pulseInLong(uint8_t pin, uint8_t state, unsigned long timeout);

static int echo_pulse(uint8_t pin, uint8_t state, unsigned long timeout, unsigned long *res)
{
  uint64_t now, start, end;
  if (pin != VHAL_W_ECHO || !state) return 0;
  portENTER_CRITICAL_SAFE(&s_dev);
  dev_init();
  now = model_now(-1, 0);
  start = s_sr04.echo_start;
  end = s_sr04.echo_end;
  portEXIT_CRITICAL_SAFE(&s_dev);
  if (!end || now >= end) return 0;
  /* xung đã bắt đầu lúc gọi vẫn tính trọn: trên QEMU đó thường là do dịch mã lần đầu chậm, không phải
   * chương trình gọi trễ thật (không phân biệt được) */
  if (end - start > timeout) {
    esp_rom_delay_us(timeout);
    *res = 0;
  } else {
    esp_rom_delay_us((uint32_t)(end - now));
    *res = (unsigned long)(end - start);
  }
  portENTER_CRITICAL_SAFE(&s_dev);   /* thời gian mô hình đi tới lúc pulseIn trả về */
  if (s_sr04.echo_end == end) {
    uint64_t to = *res ? end : now + timeout;
    if (s_mt < to) s_mt = to;
    if (s_vt_on && s_mt >= tx_until()) vt_end(__real_esp_timer_get_time());
  }
  portEXIT_CRITICAL_SAFE(&s_dev);
  return 1;
}

unsigned long __wrap_pulseIn(uint8_t pin, uint8_t state, unsigned long timeout)
{
  unsigned long r;
  return echo_pulse(pin, state, timeout, &r) ? r : __real_pulseIn(pin, state, timeout);
}

unsigned long __wrap_pulseInLong(uint8_t pin, uint8_t state, unsigned long timeout)
{
  unsigned long r;
  return echo_pulse(pin, state, timeout, &r) ? r : __real_pulseInLong(pin, state, timeout);
}

static void pin_mode(int p, gpio_mode_t mode)
{
  if (p < 0 || p >= VHAL_NPIN) return;
  s_out[p] = (mode & GPIO_MODE_DEF_OUTPUT) != 0;
  s_od[p] = (mode & GPIO_MODE_DEF_OD) != 0;
  pin_changed(p);
}

/* P3: esp_rom_delay_us đếm CCOUNT, mô hình không thấy. Trong giao dịch 1-Wire nó là giờ ảo: tiến đúng `us`
 * (code IDF bit-bang giữ dây thấp 480 / 60 µs bằng hàm này). Ngoài giao dịch 1-Wire: hàm gốc trong ROM. */
void __real_esp_rom_delay_us(uint32_t us);
void IRAM_ATTR __wrap_esp_rom_delay_us(uint32_t us)
{
  if (s_vt_on && s_mt < s_ow_until) {
    portENTER_CRITICAL_SAFE(&s_dev);
    if (s_vt_on && s_mt < s_ow_until) {
      s_mt += us;
      portEXIT_CRITICAL_SAFE(&s_dev);
      return;
    }
    portEXIT_CRITICAL_SAFE(&s_dev);
  }
  __real_esp_rom_delay_us(us);
}

/* P3 (35.4): khung WS2812 (G, R, B mỗi LED) từ shim Adafruit_NeoPixel / API VHAL -> mailbox, host đọc ws_seq.
 * LED ngoài n giữ màu cũ như chip thật. */
void vhal_ws2812_show(const uint8_t *grb, int n)
{
  int count = VHAL_W_WS_N, k;
  if (grb == NULL || n < 0 || count <= 0) return;
  if (count > 64) count = 64;
  if (n > count) n = count;
  if (count == 1 && n >= 1) {          /* M2: một LED -> sự kiện (không mất khung giữa hai lần runner đọc) */
    push(VHAL_EV_WS1, 0, ((uint32_t)grb[1] << 16) | ((uint32_t)grb[0] << 8) | grb[2]);
  }
  for (k = 0; k < n * 3; k++) vhal_mb.ws_grb[k] = grb[k];
  vhal_mb.ws_n = (uint32_t)count;
  __sync_synchronize();
  vhal_mb.ws_seq++;
}

/* M2 (37.3): IDF tự hiệu chỉnh SAR ADC lúc khởi động (S3/C3) bằng cách chờ cờ chuyển đổi xong; QEMU không mô phỏng
 * SAR ADC nên vòng chờ không bao giờ thoát. Trả ngay mã hiệu chỉnh giữa thang (ESP32 gốc không có hàm này). */
uint32_t __wrap_adc_hal_self_calibration(int adc_n, int atten, bool internal_gnd)
{
  (void)adc_n; (void)atten; (void)internal_gnd;
  return 2048;
}

/* M2 (37.3): rgbLedWrite / neopixelWrite / digitalWrite(RGB_BUILTIN) của core: chân = GPIO hoặc
 * SOC_GPIO_PIN_COUNT + GPIO. Chân bus ws2812 của wiring -> khung mailbox; chân khác -> hàm gốc (RMT). */
void __real_rgbLedWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue);
void __wrap_rgbLedWrite(uint8_t pin, uint8_t red, uint8_t green, uint8_t blue)
{
  int g = pin >= VHAL_NPIN ? pin - VHAL_NPIN : pin;
  if (g == VHAL_W_WS && VHAL_W_WS_N > 0) {
    uint8_t grb[3] = { green, red, blue };
    vhal_ws2812_show(grb, 1);
    return;
  }
  __real_rgbLedWrite(pin, red, green, blue);
}

/* ======================================================================= */
/* P4.0 (42.4): SPI -> MAX7219 / MCP3008 (mô hình chung vhal_devices.c).   */
/* CS do firmware lái bằng GPIO (digitalWrite / gpio_set_level) hoặc do     */
/* driver IDF (spics_io_num). Arduino: wrap esp32-hal-spi (spiTransfer*,    */
/* spiWrite*, spiTransaction); IDF: wrap spi_bus_* / spi_device_*.          */
/* QEMU không cần mô phỏng thanh ghi GP-SPI: không hàm gốc nào chạy byte.   */
/* ======================================================================= */
enum { SPW_BUS = 1, SPW_MODE72 = 2, SPW_MODE38 = 4, SPW_LSB72 = 8, SPW_LSB38 = 16, SPW_SPEED72 = 32,
       SPW_SPEED38 = 64, SPW_CONFLICT = 128, SPW_HWCS = 256 };
static vd_max7219_t s_m72;
static vd_mcp3008_t s_m38;
static uint8_t s_spi_cs_low[2], s_spi_init;
static uint8_t s_m72_last[32], s_m72_int_last[4], s_m72_pub;

static void spi_dev_init(void)
{
  if (!s_spi_init) {
    vd_max7219_init(&s_m72, VHAL_W_M72_N >= 1 && VHAL_W_M72_N <= 4 ? VHAL_W_M72_N : 1);
    s_spi_init = 1;
  }
}

static uint32_t spi_mcp_max_hz(int32_t vdd_mv)    /* 3,6 MHz @5 V, 1,35 MHz @2,7 V (giống vhal_periph.c) */
{
  if (vdd_mv >= 5000) return 3600000u;
  if (vdd_mv <= 2700) return 1350000u;
  return (uint32_t)(1350000 + (int64_t)(vdd_mv - 2700) * 2250000 / 2300);
}

/* gọi trong s_dev: ảnh MAX7219 đổi -> mailbox (host đọc m72_seq, như ws_seq) */
static void spi_m72_publish(void)
{
  uint8_t rows[32];
  int k, n = s_m72.count, changed = !s_m72_pub;
  for (k = 0; k < n; k++) {
    vd_max7219_rows(&s_m72, k, rows + 8 * k);
    if (s_m72.m[k].intensity != s_m72_int_last[k]) changed = 1;
  }
  if (memcmp(rows, s_m72_last, (size_t)n * 8)) changed = 1;
  if (!changed) return;
  memcpy(s_m72_last, rows, (size_t)n * 8);
  for (k = 0; k < n * 8; k++) vhal_mb.m72_rows[k] = rows[k];
  for (k = 0; k < n; k++) vhal_mb.m72_int[k] = s_m72_int_last[k] = s_m72.m[k].intensity;
  vhal_mb.m72_n = (uint32_t)n;
  s_m72_pub = 1;
  __sync_synchronize();
  vhal_mb.m72_seq++;
}

/* chân CS của thiết bị SPI đổi mức (thấp = chọn). Trả 1 nếu chân là CS. */
static int spi_cs_pin(int pin, int level)
{
  int d = pin == VHAL_W_M72_CS ? 0 : pin == VHAL_W_M38_CS ? 1 : -1, low = !level;
  if (d < 0 || pin < 0) return 0;
  portENTER_CRITICAL_SAFE(&s_dev);
  spi_dev_init();
  if (low != s_spi_cs_low[d]) {
    s_spi_cs_low[d] = (uint8_t)low;
    if (d == 1 && low) vd_mcp3008_select(&s_m38);
    if (d == 0 && !low) { vd_max7219_latch(&s_m72); spi_m72_publish(); }   /* chốt ở cạnh lên CS */
  }
  portEXIT_CRITICAL_SAFE(&s_dev);
  return 1;
}

/* một lần gọi API SPI: n byte trên `bus` (FSPI 1 / HSPI 2 / VSPI 3) */
static void spi_xfer(int bus, const uint8_t *tx, uint8_t *rx, uint32_t n, int mode, int lsb, uint32_t hz)
{
  int32_t mv[8];
  int sel[2], lst = 0, d;
  uint32_t i, w = 0, h;
  if (n == 0) return;
  if (hz == 0) hz = 1000000u;
  for (d = 0; d < 8; d++) mv[d] = vhal_mb.m38_mv[d];
  portENTER_CRITICAL_SAFE(&s_dev);
  spi_dev_init();
  for (d = 0; d < 2; d++) {
    sel[d] = (d == 0 ? VHAL_W_M72_CS : VHAL_W_M38_CS) >= 0 && s_spi_cs_low[d];
    if (sel[d] && bus != VHAL_W_SPI_BUS) { sel[d] = 0; w |= SPW_BUS; }
    if (!sel[d]) continue;
    lst |= 1 << d;                                     /* log: thiết bị CS đang chọn */
    if (mode == 1 || mode == 2) { sel[d] = 0; w |= d ? SPW_MODE38 : SPW_MODE72; continue; }
    if (lsb) { sel[d] = 0; w |= d ? SPW_LSB38 : SPW_LSB72; continue; }
    if (hz > (d == 0 ? 10000000u : spi_mcp_max_hz(VHAL_W_M38_VREF))) w |= d ? SPW_SPEED38 : SPW_SPEED72;
  }
  if (lst == 3) w |= SPW_CONFLICT;
  h = vhal_mb.spl_head;                               /* vòng: mục host chưa đọc bị đè, host đếm qua spl_head */
  {
    uint32_t k = h % VHAL_SPL_N;
    vhal_mb.spl[k].t_us = (uint32_t)__real_esp_timer_get_time();
    vhal_mb.spl[k].hz = hz;
    vhal_mb.spl[k].dev = (uint8_t)lst;
    vhal_mb.spl[k].mode = (uint8_t)mode;
    vhal_mb.spl[k].lsb = (uint8_t)(lsb ? 1 : 0);
    vhal_mb.spl[k].bus = (uint8_t)bus;
    vhal_mb.spl[k].len = (uint16_t)(n > 0xFFFFu ? 0xFFFFu : n);
    vhal_mb.spl[k].nlog = (uint16_t)(n > 64 ? 64 : n);
    for (i = 0; i < n; i++) {
      uint8_t b = tx ? tx[i] : 0xFFu, r = 0xFFu;
      if (sel[0]) vd_max7219_byte(&s_m72, b);          /* DOUT của MAX7219 không nối MISO */
      if (sel[1]) r &= vd_mcp3008_byte(&s_m38, b, mv, VHAL_W_M38_VREF);
      if (rx) rx[i] = r;
      if (i < 64) { vhal_mb.spl[k].tx[i] = b; vhal_mb.spl[k].rx[i] = r; }
    }
    __sync_synchronize();
    vhal_mb.spl_head = h + 1;
  }
  if (w) vhal_mb.spi_warn |= w;
  portEXIT_CRITICAL_SAFE(&s_dev);
}

/* ---- Arduino esp32-hal-spi (core 3.x/4.x): spi_t* -> số bus + mode/thứ tự bit/tần số ---- */
struct spi_struct_t;
typedef struct spi_struct_t spi_t;
typedef struct { spi_t *p; uint8_t bus, mode, msb; uint32_t div; } spi_ard_t;
static spi_ard_t s_spa[4];
uint32_t spiClockDivToFrequency(spi_t *spi, uint32_t clockDiv);

static spi_ard_t *spa(spi_t *p)
{
  for (int i = 0; i < 4; i++) if (s_spa[i].p == p) return &s_spa[i];
  return NULL;
}

static void spa_xfer(spi_t *p, const uint8_t *tx, uint8_t *rx, uint32_t n)
{
  spi_ard_t *s = spa(p);
  if (!s) return;
  spi_xfer(s->bus, tx, rx, n, s->mode & 3, !s->msb, spiClockDivToFrequency(p, s->div));
}

/* giá trị 16/32 bit: MSB first gửi byte cao trước (như spiTransferShortNL của core) */
static uint32_t spa_word(spi_t *p, uint32_t v, int nb)
{
  spi_ard_t *s = spa(p);
  uint8_t t[4], r[4] = { 0xFF, 0xFF, 0xFF, 0xFF };
  uint32_t out = 0;
  int i, msb = s ? s->msb : 1;
  for (i = 0; i < nb; i++) t[i] = (uint8_t)(msb ? v >> (8 * (nb - 1 - i)) : v >> (8 * i));
  spa_xfer(p, t, r, (uint32_t)nb);
  for (i = 0; i < nb; i++) out |= (uint32_t)r[i] << (msb ? 8 * (nb - 1 - i) : 8 * i);
  return out;
}

spi_t *__real_spiStartBus(uint8_t spi_num, uint32_t clockDiv, uint8_t dataMode, uint8_t bitOrder);
spi_t *__wrap_spiStartBus(uint8_t spi_num, uint32_t clockDiv, uint8_t dataMode, uint8_t bitOrder)
{
  spi_t *p = __real_spiStartBus(spi_num, clockDiv, dataMode, bitOrder);
  spi_ard_t *s;
  if (!p) return p;
  s = spa(p);
  for (int i = 0; !s && i < 4; i++) if (!s_spa[i].p) s = &s_spa[i];
  if (s) {
    s->p = p;
#if defined(CONFIG_IDF_TARGET_ESP32)
    s->bus = spi_num;                       /* ESP32: FSPI 1, HSPI 2, VSPI 3 = số wiring */
#else
    s->bus = (uint8_t)(spi_num + 1);        /* S3/C3: FSPI 0 -> 1, HSPI 1 -> 2 */
#endif
    s->div = clockDiv;
    s->mode = dataMode;
    s->msb = bitOrder != 0;                 /* SPI_MSBFIRST = 1 */
  }
  return p;
}
void __wrap_spiTransaction(spi_t *p, uint32_t clockDiv, uint8_t dataMode, uint8_t bitOrder)
{
  spi_ard_t *s = spa(p);
  if (s) { s->div = clockDiv; s->mode = dataMode; s->msb = bitOrder != 0; }
}
void __wrap_spiSimpleTransaction(spi_t *p) { (void)p; }
void __wrap_spiEndTransaction(spi_t *p) { (void)p; }
void __real_spiSetClockDiv(spi_t *p, uint32_t clockDiv);
void __wrap_spiSetClockDiv(spi_t *p, uint32_t clockDiv)
{
  spi_ard_t *s = spa(p);
  if (s) s->div = clockDiv;
  __real_spiSetClockDiv(p, clockDiv);
}
void __real_spiSetDataMode(spi_t *p, uint8_t dataMode);
void __wrap_spiSetDataMode(spi_t *p, uint8_t dataMode)
{
  spi_ard_t *s = spa(p);
  if (s) s->mode = dataMode;
  __real_spiSetDataMode(p, dataMode);
}
void __real_spiSetBitOrder(spi_t *p, uint8_t bitOrder);
void __wrap_spiSetBitOrder(spi_t *p, uint8_t bitOrder)
{
  spi_ard_t *s = spa(p);
  if (s) s->msb = bitOrder != 0;
  __real_spiSetBitOrder(p, bitOrder);
}
bool __wrap_spiAttachSS(spi_t *p, uint8_t ss_num, int8_t ss)
{
  (void)p; (void)ss_num; (void)ss;
  vhal_mb.spi_warn |= SPW_HWCS;             /* setHwCs: CS phần cứng chưa mô phỏng */
  return true;
}
uint8_t __wrap_spiTransferByte(spi_t *p, uint8_t d) { return (uint8_t)spa_word(p, d, 1); }
uint8_t __wrap_spiTransferByteNL(spi_t *p, uint8_t d) { return (uint8_t)spa_word(p, d, 1); }
uint16_t __wrap_spiTransferWord(spi_t *p, uint16_t d) { return (uint16_t)spa_word(p, d, 2); }
uint16_t __wrap_spiTransferShortNL(spi_t *p, uint16_t d) { return (uint16_t)spa_word(p, d, 2); }
uint32_t __wrap_spiTransferLong(spi_t *p, uint32_t d) { return spa_word(p, d, 4); }
uint32_t __wrap_spiTransferLongNL(spi_t *p, uint32_t d) { return spa_word(p, d, 4); }
void __wrap_spiWriteByte(spi_t *p, uint8_t d) { (void)spa_word(p, d, 1); }
void __wrap_spiWriteByteNL(spi_t *p, uint8_t d) { (void)spa_word(p, d, 1); }
void __wrap_spiWriteWord(spi_t *p, uint16_t d) { (void)spa_word(p, d, 2); }
void __wrap_spiWriteShortNL(spi_t *p, uint16_t d) { (void)spa_word(p, d, 2); }
void __wrap_spiWriteLong(spi_t *p, uint32_t d) { (void)spa_word(p, d, 4); }
void __wrap_spiWriteLongNL(spi_t *p, uint32_t d) { (void)spa_word(p, d, 4); }
void __wrap_spiTransferBytes(spi_t *p, const uint8_t *in, uint8_t *out, uint32_t n) { spa_xfer(p, in, out, n); }
void __wrap_spiTransferBytesNL(spi_t *p, const void *in, uint8_t *out, uint32_t n) { spa_xfer(p, in, out, n); }
void __wrap_spiWriteNL(spi_t *p, const void *in, uint32_t n) { spa_xfer(p, in, NULL, n); }
void __wrap_spiWritePixelsNL(spi_t *p, const void *in, uint32_t n) { spa_xfer(p, in, NULL, n); }
void __wrap_spiWrite(spi_t *p, const uint32_t *in, uint8_t len) { spa_xfer(p, (const uint8_t *)in, NULL, 4u * len); }
void __wrap_spiTransfer(spi_t *p, uint32_t *io, uint8_t len) { spa_xfer(p, (const uint8_t *)io, (uint8_t *)io, 4u * len); }
static void spa_bits(spi_t *p, uint32_t d, uint32_t *out, uint8_t bits)
{
  uint32_t v = spa_word(p, d, bits > 24 ? 4 : bits > 16 ? 3 : bits > 8 ? 2 : 1);
  if (out) *out = v;
}
void __wrap_spiTransferBits(spi_t *p, uint32_t d, uint32_t *out, uint8_t bits) { spa_bits(p, d, out, bits); }
void __wrap_spiTransferBitsNL(spi_t *p, uint32_t d, uint32_t *out, uint8_t bits) { spa_bits(p, d, out, bits); }

/* ---- IDF spi_master: thiết bị ảo trên host SPI2/SPI3, driver tự kéo spics_io_num như IDF thật ---- */
struct spi_device_t {
  int used, bus, cs, mode, hz;
  uint32_t flags;
  uint8_t cmd_bits, addr_bits, dummy_bits;
  transaction_cb_t pre_cb, post_cb;
  spi_transaction_t *q[8];
  int qh, qt;
};
static struct spi_device_t s_spd[6];

static int spi_host_bus(spi_host_device_t host)
{
#if defined(CONFIG_IDF_TARGET_ESP32)
  return host == SPI2_HOST ? 2 : host == SPI3_HOST ? 3 : -1;    /* HSPI 2, VSPI 3 */
#else
  return host == SPI2_HOST ? 1 : (int)host == 2 ? 2 : -1;       /* FSPI 1, HSPI 2 */
#endif
}

esp_err_t __wrap_spi_bus_initialize(spi_host_device_t host, const spi_bus_config_t *cfg, spi_dma_chan_t dma)
{
  (void)cfg; (void)dma;
  return spi_host_bus(host) < 0 ? ESP_ERR_INVALID_ARG : ESP_OK;
}
esp_err_t __wrap_spi_bus_free(spi_host_device_t host) { (void)host; return ESP_OK; }
esp_err_t __wrap_spi_bus_add_device(spi_host_device_t host, const spi_device_interface_config_t *c, spi_device_handle_t *out)
{
  int i;
  if (!c || !out || spi_host_bus(host) < 0) return ESP_ERR_INVALID_ARG;
  for (i = 0; i < 6 && s_spd[i].used; i++) {}
  if (i == 6) return ESP_ERR_NOT_FOUND;
  memset(&s_spd[i], 0, sizeof s_spd[i]);
  s_spd[i].used = 1;
  s_spd[i].bus = spi_host_bus(host);
  s_spd[i].cs = c->spics_io_num;
  s_spd[i].mode = c->mode;
  s_spd[i].flags = c->flags;
  {   /* tần số thật: 80 MHz / số chia nguyên, không vượt tần số yêu cầu */
    int want = c->clock_speed_hz > 0 ? c->clock_speed_hz : 1000000, div = (80000000 + want - 1) / want;
    s_spd[i].hz = 80000000 / (div < 1 ? 1 : div);
  }
  s_spd[i].cmd_bits = c->command_bits;
  s_spd[i].addr_bits = c->address_bits;
  s_spd[i].dummy_bits = c->dummy_bits;
  s_spd[i].pre_cb = c->pre_cb;
  s_spd[i].post_cb = c->post_cb;
  if (c->spics_io_num >= 0) spi_cs_pin(c->spics_io_num, 1);     /* CS nghỉ ở mức cao */
  *out = &s_spd[i];
  return ESP_OK;
}
esp_err_t __wrap_spi_bus_remove_device(spi_device_handle_t h)
{
  if (h) h->used = 0;
  return ESP_OK;
}

static void spd_bits(struct spi_device_t *d, uint64_t v, unsigned bits)
{
  uint8_t b[8];
  unsigned n = bits / 8, i;
  if (!bits) return;
  for (i = 0; i < n && i < 8; i++) b[i] = (uint8_t)(v >> (8 * (n - 1 - i)));
  spi_xfer(d->bus, b, NULL, n, d->mode, (d->flags & SPI_DEVICE_BIT_LSBFIRST) != 0, (uint32_t)d->hz);
}

static esp_err_t spd_run(spi_device_handle_t d, spi_transaction_t *t)
{
  unsigned cb, ab, db;
  size_t nb, rb;
  uint8_t txb[64], rxb[64];
  const uint8_t *tx;
  uint8_t *rx;
  if (!d || !d->used || !t) return ESP_ERR_INVALID_ARG;
  cb = d->cmd_bits; ab = d->addr_bits; db = d->dummy_bits;
  if (t->flags & (SPI_TRANS_VARIABLE_CMD | SPI_TRANS_VARIABLE_ADDR | SPI_TRANS_VARIABLE_DUMMY)) {
    spi_transaction_ext_t *e = (spi_transaction_ext_t *)t;
    if (t->flags & SPI_TRANS_VARIABLE_CMD) cb = e->command_bits;
    if (t->flags & SPI_TRANS_VARIABLE_ADDR) ab = e->address_bits;
    if (t->flags & SPI_TRANS_VARIABLE_DUMMY) db = e->dummy_bits;
  }
  if (d->pre_cb) d->pre_cb(t);
  if (d->cs >= 0) spi_cs_pin(d->cs, 0);
  spd_bits(d, t->cmd, cb);
  spd_bits(d, t->addr, ab);
  if (db >= 8) { uint8_t z[8] = { 0 }; spi_xfer(d->bus, z, NULL, db / 8 > 8 ? 8 : db / 8, d->mode, 0, (uint32_t)d->hz); }
  nb = (t->length + 7) / 8;
  rb = ((t->rxlength ? t->rxlength : t->length) + 7) / 8;
  if (nb < rb) nb = rb;
  tx = (t->flags & SPI_TRANS_USE_TXDATA) ? t->tx_data : (const uint8_t *)t->tx_buffer;
  rx = (t->flags & SPI_TRANS_USE_RXDATA) ? t->rx_data : (uint8_t *)t->rx_buffer;
  if ((t->flags & SPI_TRANS_USE_TXDATA) && nb > 4) nb = 4;
  if (nb <= sizeof txb) {
    memset(txb, 0, sizeof txb);
    if (tx) memcpy(txb, tx, t->length ? (t->length + 7) / 8 : 0);
    spi_xfer(d->bus, txb, rxb, (uint32_t)nb, d->mode, (d->flags & SPI_DEVICE_BIT_LSBFIRST) != 0, (uint32_t)d->hz);
    if (rx) memcpy(rx, rxb, rb > nb ? nb : rb);
  } else {                                     /* khung lớn: gửi thẳng từ bộ đệm của firmware */
    spi_xfer(d->bus, tx, rx, (uint32_t)nb, d->mode, (d->flags & SPI_DEVICE_BIT_LSBFIRST) != 0, (uint32_t)d->hz);
  }
  if (d->cs >= 0 && !(t->flags & SPI_TRANS_CS_KEEP_ACTIVE)) spi_cs_pin(d->cs, 1);
  if (d->post_cb) d->post_cb(t);
  return ESP_OK;
}
esp_err_t __wrap_spi_device_transmit(spi_device_handle_t h, spi_transaction_t *t) { return spd_run(h, t); }
esp_err_t __wrap_spi_device_polling_transmit(spi_device_handle_t h, spi_transaction_t *t) { return spd_run(h, t); }
esp_err_t __wrap_spi_device_polling_start(spi_device_handle_t h, spi_transaction_t *t, TickType_t w)
{
  (void)w;
  return spd_run(h, t);
}
esp_err_t __wrap_spi_device_polling_end(spi_device_handle_t h, TickType_t w) { (void)h; (void)w; return ESP_OK; }
esp_err_t __wrap_spi_device_queue_trans(spi_device_handle_t h, spi_transaction_t *t, TickType_t w)
{
  esp_err_t r;
  (void)w;
  if (!h || ((h->qh + 1) & 7) == h->qt) return ESP_ERR_TIMEOUT;
  r = spd_run(h, t);
  if (r == ESP_OK) { h->q[h->qh] = t; h->qh = (h->qh + 1) & 7; }
  return r;
}
esp_err_t __wrap_spi_device_get_trans_result(spi_device_handle_t h, spi_transaction_t **t, TickType_t w)
{
  (void)w;
  if (!h || h->qt == h->qh) return ESP_ERR_TIMEOUT;
  if (t) *t = h->q[h->qt];
  h->qt = (h->qt + 1) & 7;
  return ESP_OK;
}
esp_err_t __wrap_spi_device_acquire_bus(spi_device_handle_t h, TickType_t w) { (void)h; (void)w; return ESP_OK; }
void __wrap_spi_device_release_bus(spi_device_handle_t h) { (void)h; }
esp_err_t __wrap_spi_device_get_actual_freq(spi_device_handle_t h, int *khz)
{
  if (!h || !khz) return ESP_ERR_INVALID_ARG;
  *khz = h->hz / 1000;
  return ESP_OK;
}

/* ---------------- GPIO ---------------- */
esp_err_t __real_gpio_set_level(gpio_num_t gpio_num, uint32_t level);
esp_err_t __wrap_gpio_set_level(gpio_num_t gpio_num, uint32_t level)
{
  esp_err_t r = __real_gpio_set_level(gpio_num, level);
  /* P4.0: CS của MAX7219 / MCP3008 -> mô hình SPI (đổi mức mỗi khung: không đẩy sự kiện GPIO) */
  if (r == ESP_OK && spi_cs_pin((int)gpio_num, level ? 1 : 0)) return r;
  /* P3: dây 1-Wire / WS2812 đổi mức hàng nghìn lần mỗi giây: không đẩy sự kiện GPIO (không phải LED) */
  if (r == ESP_OK && (int)gpio_num != VHAL_W_OW && (int)gpio_num != VHAL_W_WS)
    push(VHAL_EV_GPIO, (uint32_t)gpio_num, level ? 1u : 0u);
  if ((int)gpio_num >= 0 && gpio_num < VHAL_NPIN) {
    s_lvl[gpio_num] = level ? 1u : 0u;
    pin_changed((int)gpio_num);
  }
  return r;
}

int __real_gpio_get_level(gpio_num_t gpio_num);
int __wrap_gpio_get_level(gpio_num_t gpio_num)
{
  int lv;
  if (input_level((int)gpio_num, &lv)) return lv;
  if (device_level((int)gpio_num, &lv)) return lv;
  return __real_gpio_get_level(gpio_num);
}

esp_err_t __real_gpio_set_direction(gpio_num_t gpio_num, gpio_mode_t mode);
esp_err_t __wrap_gpio_set_direction(gpio_num_t gpio_num, gpio_mode_t mode)
{
  esp_err_t r = __real_gpio_set_direction(gpio_num, mode);
  pin_mode((int)gpio_num, mode);
  return r;
}

/* Ngắt GPIO: QEMU không phát được ngắt từ chân, nên một task ưu tiên cao của agent
   gọi handler đã đăng ký khi host đổi mức chân (ngữ cảnh task, không phải ISR thật). */
static gpio_isr_t s_isr[VHAL_NPIN];
static void *s_isr_arg[VHAL_NPIN];
static uint8_t s_intr_type[VHAL_NPIN];
static TaskHandle_t s_task;
static portMUX_TYPE s_in_mux = portMUX_INITIALIZER_UNLOCKED;
static uint32_t s_in_seq;
static uint64_t s_in_last;
static uint8_t s_in_init;

/* Host đổi mức chân -> gọi handler đã đăng ký. Gọi từ task agent (chạy thường, hỏi mỗi tick) và ngay khi
 * máy ảo chạy tiếp sau một lần dừng (đồng hồ ảo: input có hiệu lực đúng tại T). Ai tới trước thì xử lý. */
/* Chốt mức hiện tại làm mốc (đổi mức TRƯỚC khi có handler không phát ngắt, như chip thật) */
static void in_latch(void)
{
  portENTER_CRITICAL_SAFE(&s_in_mux);
  s_in_init = 1;
  s_in_seq = vhal_mb.in_seq;
  s_in_last = ((uint64_t)vhal_mb.in_level_hi << 32) | vhal_mb.in_level_lo;
  portEXIT_CRITICAL_SAFE(&s_in_mux);
}

static void f6_inputs(void);

static void p2c_inputs(void);

static void dispatch_inputs(void)
{
  uint64_t now, changed;
  f6_inputs();
  p2c_inputs();
  if (!s_in_init) in_latch();
  portENTER_CRITICAL_SAFE(&s_in_mux);
  if (vhal_mb.in_seq == s_in_seq) {
    portEXIT_CRITICAL_SAFE(&s_in_mux);
    return;
  }
  s_in_seq = vhal_mb.in_seq;
  now = ((uint64_t)vhal_mb.in_level_hi << 32) | vhal_mb.in_level_lo;
  changed = (now ^ s_in_last) & (((uint64_t)vhal_mb.in_mask_hi << 32) | vhal_mb.in_mask_lo);
  s_in_last = now;
  portEXIT_CRITICAL_SAFE(&s_in_mux);
  for (int p = 0; p < VHAL_NPIN; p++) {
    if (!((changed >> p) & 1u) || !s_isr[p]) continue;
    int lv = (int)((now >> p) & 1u);
    int t = s_intr_type[p];
    int fire = (t == GPIO_INTR_ANYEDGE) || (t == GPIO_INTR_POSEDGE && lv) || (t == GPIO_INTR_NEGEDGE && !lv)
            || (t == GPIO_INTR_HIGH_LEVEL && lv) || (t == GPIO_INTR_LOW_LEVEL && !lv);
    if (fire) s_isr[p](s_isr_arg[p]);
  }
}

/* ======================================================================= */
/* F6 (PROJECT_SPEC 21.3): stepper, 74HC595, encoder, bàn phím (motor: runner ghép từ GPIO + PWM)            */
/* ======================================================================= */
static const int8_t k_stp[8] = VHAL_W_STP, k_sr[6] = VHAL_W_SR, k_enc[6] = VHAL_W_ENC, k_kp[8] = VHAL_W_KP;
static vd_stepper_t s_stp[2];
static unsigned s_stp_mask[2];
static uint8_t s_stp_dirty[2];
static int64_t s_stp_t[2], s_stp_sent_t[2];
static int32_t s_stp_sent[2];
static vd_sr595_t s_sr[2];
static vd_encoder_t s_enc[2];
static int32_t s_enc_seen[2];
static uint8_t s_f6_ready, s_kp_low[8];
static esp_timer_handle_t s_f6_timer;
static uint8_t s_f6_running;

static void f6_init(void)
{
  if (s_f6_ready) return;
  for (int i = 0; i < 2; i++) { vd_stepper_init(&s_stp[i]); vd_sr595_init(&s_sr[i]); vd_encoder_init(&s_enc[i]); }
  s_f6_ready = 1;
}

static void f6_timer_cb(void *arg);

static void f6_kick(void)
{
  if (s_f6_running) return;
  if (!s_f6_timer) {
    const esp_timer_create_args_t a = { .callback = f6_timer_cb, .name = "vhal_f6" };
    if (esp_timer_create(&a, &s_f6_timer) != ESP_OK) return;
  }
  s_f6_running = 1;
  esp_timer_start_periodic(s_f6_timer, 1000);
}

/* Trong s_dev: chốt mẫu cuộn đã đứng yên đủ lâu; trả bit i nếu cần phát tin stepper i */
static unsigned f6_stp_commit(int64_t now)
{
  unsigned out = 0;
  for (int i = 0; i < 2; i++) {
    if (k_stp[i * 4] < 0) continue;
    if (s_stp_dirty[i]) {                     /* chốt mọi mẫu cuộn đổi (vhal_devices.h: không chờ đứng yên) */
      s_stp_dirty[i] = 0;
      vd_stepper_coils(&s_stp[i], s_stp_mask[i]);
    }
    if (s_stp[i].pos != s_stp_sent[i] && now - s_stp_sent_t[i] >= 20000) {
      s_stp_sent[i] = s_stp[i].pos;
      s_stp_sent_t[i] = now;
      out |= 1u << i;
    }
  }
  return out;
}

static int f6_pin_changed(int p)
{
  int hit = 0;
  unsigned emit = 0, sr_emit = 0;
  int64_t now = __real_esp_timer_get_time();
  for (int k = 0; k < 8; k++) if (p == k_stp[k] || p == k_kp[k]) hit = 1;
  for (int k = 0; k < 6; k++) if (p == k_sr[k]) hit = 1;
  if (!hit || p < 0) return 0;
  portENTER_CRITICAL_SAFE(&s_dev);
  f6_init();
  emit = f6_stp_commit(now);
  for (int i = 0; i < 2; i++)
    for (int k = 0; k < 4; k++)
      if (p == k_stp[i * 4 + k]) {
        unsigned m = (s_stp_mask[i] & ~(1u << k)) | ((unsigned)(s_out[p] && s_lvl[p]) << k);
        if (m != s_stp_mask[i]) { s_stp_mask[i] = m; s_stp_dirty[i] = 1; s_stp_t[i] = now; }
      }
  for (int i = 0; i < 2; i++)
    if (k_sr[i * 3] >= 0 && (p == k_sr[i * 3] || p == k_sr[i * 3 + 1] || p == k_sr[i * 3 + 2])) {
      int ds = s_out[k_sr[i * 3]] && s_lvl[k_sr[i * 3]];
      int sh = s_out[k_sr[i * 3 + 1]] && s_lvl[k_sr[i * 3 + 1]];
      int st = s_out[k_sr[i * 3 + 2]] && s_lvl[k_sr[i * 3 + 2]];
      if (vd_sr595_pins(&s_sr[i], ds, sh, st)) sr_emit |= 1u << i;
    }
  for (int k = 0; k < 8; k++) if (p == k_kp[k]) s_kp_low[k] = s_out[p] && !s_lvl[p];
  portEXIT_CRITICAL_SAFE(&s_dev);
  for (int i = 0; i < 2; i++) {
    if (emit & (1u << i)) push(VHAL_EV_STEPPER, (uint32_t)i, (uint32_t)s_stp_sent[i]);
    if (sr_emit & (1u << i)) push(VHAL_EV_SR595, (uint32_t)i, s_sr[i].q);
  }
  for (int i = 0; i < 2; i++) if (s_stp_dirty[i] || s_stp[i].pos != s_stp_sent[i]) f6_kick();
  return 1;
}

static int f6_level(int p, int *lv)
{
  if (p < 0) return 0;
  for (int i = 0; i < 2; i++) {
    if (k_enc[i * 3] < 0) continue;
    if (p == k_enc[i * 3]) { *lv = s_f6_ready ? s_enc[i].clk : 1; return 1; }
    if (p == k_enc[i * 3 + 1]) { *lv = s_f6_ready ? s_enc[i].dt : 1; return 1; }
    if (p == k_enc[i * 3 + 2]) { *lv = vhal_mb.enc_sw[i] ? 0 : 1; return 1; }
  }
  for (int k = 0; k < 8; k++)
    if (p == k_kp[k]) {
      vd_keypad_t kp = { (uint16_t)vhal_mb.kp_mask };
      int low[8];
      for (int j = 0; j < 8; j++) low[j] = s_kp_low[j];
      *lv = vd_keypad_line(&kp, k, low);
      return 1;
    }
  return 0;
}

static void f6_fire(int p, int lv)
{
  if (p < 0 || p >= VHAL_NPIN || !s_isr[p]) return;
  int t = s_intr_type[p];
  if ((t == GPIO_INTR_ANYEDGE) || (t == GPIO_INTR_POSEDGE && lv) || (t == GPIO_INTR_NEGEDGE && !lv)
      || (t == GPIO_INTR_HIGH_LEVEL && lv) || (t == GPIO_INTR_LOW_LEVEL && !lv))
    s_isr[p](s_isr_arg[p]);
}

/* P2c: sau mỗi giao dịch / đổi input -> tin MCP/PCA đổi và cạnh INTA/INTB (gọi ngoài s_dev) */
static void p2c_after(void)
{
  uint32_t mcp = 0, pca[16];
  int intl[2] = { -1, -1 };
  if (VHAL_W_MCP < 0 && VHAL_W_PCA < 0) return;
  portENTER_CRITICAL_SAFE(&s_dev);
  p2c_init();
  mcp = (uint32_t)vd_mcp23017_pins(&s_mcp) | ((uint32_t)vd_mcp23017_dir(&s_mcp) << 16);
  for (int ch = 0; ch < 16; ch++) {
    uint32_t us, d;
    int st = vd_pca9685_channel(&s_pca, ch, &us, &d);
    pca[ch] = ((uint32_t)st << 24) | ((d & 0xFFu) << 16) | (us & 0xFFFFu);
  }
  for (int k = 0; k < 2; k++) intl[k] = vd_mcp23017_int(&s_mcp, k);
  portEXIT_CRITICAL_SAFE(&s_dev);
  if (VHAL_W_MCP >= 0 && mcp != s_mcp_sent) {
    s_mcp_sent = mcp;
    push(VHAL_EV_MCP, 0, mcp);
  }
  if (VHAL_W_PCA >= 0)
    for (int ch = 0; ch < 16; ch++)
      if (pca[ch] != s_pca_sent[ch]) {
        s_pca_sent[ch] = pca[ch];
        push(VHAL_EV_PCA, (uint32_t)ch, pca[ch]);
      }
  for (int k = 0; k < 2; k++) {
    int pin = k ? VHAL_W_MCP_INTB : VHAL_W_MCP_INTA;
    if (pin < 0 || VHAL_W_MCP < 0 || intl[k] == s_int_sent[k]) continue;
    int was = s_int_sent[k];
    s_int_sent[k] = intl[k];
    if (was >= 0) f6_fire(pin, intl[k]);
  }
}

static void p2c_inputs(void)
{
  if (VHAL_W_MCP < 0) return;
  uint32_t drv = vhal_mb.mcp_drv, ext = vhal_mb.mcp_ext;
  if (drv == s_mcp_seen_drv && ext == s_mcp_seen_ext && s_p2c_ready) return;
  portENTER_CRITICAL_SAFE(&s_dev);
  p2c_init();
  s_mcp_seen_drv = drv;
  s_mcp_seen_ext = ext;
  vd_mcp23017_drive(&s_mcp, (uint16_t)drv, (uint16_t)ext);
  portEXIT_CRITICAL_SAFE(&s_dev);
  p2c_after();
}

/* Host gửi nấc encoder / nhấn SW: gọi từ dispatch_inputs (agent task hoặc sau lần dừng của đồng hồ ảo) */
static uint32_t s_sw_seen[2];
static void f6_inputs(void)
{
  int64_t now = __real_esp_timer_get_time();
  for (int i = 0; i < 2; i++) {
    if (k_enc[i * 3] < 0) continue;
    int32_t tot = vhal_mb.enc_total[i];
    if (tot != s_enc_seen[i]) {
      portENTER_CRITICAL_SAFE(&s_dev);
      f6_init();
      vd_encoder_add(&s_enc[i], tot - s_enc_seen[i], (uint64_t)now);
      s_enc_seen[i] = tot;
      portEXIT_CRITICAL_SAFE(&s_dev);
      f6_kick();
    }
    uint32_t sw = vhal_mb.enc_sw[i] ? 1u : 0u;
    if (sw != s_sw_seen[i]) {
      s_sw_seen[i] = sw;
      f6_fire(k_enc[i * 3 + 2], sw ? 0 : 1);
    }
  }
}

static void f6_timer_cb(void *arg)
{
  (void)arg;
  int64_t now = __real_esp_timer_get_time();
  int busy = 0;
  for (int i = 0; i < 2; i++) {
    if (k_enc[i * 3] < 0) continue;
    for (;;) {                                /* từng cạnh một, ngắt ngay sau mỗi cạnh */
      uint64_t next;
      int ch, clk, dt;
      portENTER_CRITICAL_SAFE(&s_dev);
      ch = vd_encoder_step(&s_enc[i], (uint64_t)now, &next);
      clk = s_enc[i].clk;
      dt = s_enc[i].dt;
      portEXIT_CRITICAL_SAFE(&s_dev);
      if (!ch) { if (next) busy = 1; break; }
      if (ch & 1) f6_fire(k_enc[i * 3], clk);
      if (ch & 2) f6_fire(k_enc[i * 3 + 1], dt);
    }
  }
  portENTER_CRITICAL_SAFE(&s_dev);
  unsigned emit = f6_stp_commit(now);
  for (int i = 0; i < 2; i++) if (s_stp_dirty[i] || s_stp[i].pos != s_stp_sent[i]) busy = 1;
  portEXIT_CRITICAL_SAFE(&s_dev);
  for (int i = 0; i < 2; i++) if (emit & (1u << i)) push(VHAL_EV_STEPPER, (uint32_t)i, (uint32_t)s_stp_sent[i]);
  if (!busy) {                                /* rảnh: tắt timer để đồng hồ ảo nhảy được */
    esp_timer_stop(s_f6_timer);
    s_f6_running = 0;
  }
}

static void agent_task(void *arg)
{
  (void)arg;
  for (;;) {
    vTaskDelay(1);
    dispatch_inputs();
  }
}

/* ---- Đồng hồ ảo: dừng khởi động + dừng ở mốc `until` ---- */
static esp_timer_handle_t s_vt_timer;

static void vt_arm(void)
{
  int64_t until = (int64_t)(((uint64_t)vhal_mb.until_hi << 32) | vhal_mb.until_lo);
  int64_t now = __real_esp_timer_get_time();
  esp_timer_stop(s_vt_timer);
  esp_timer_start_once(s_vt_timer, (uint64_t)(until > now ? until - now : 1));
}

/* QEMU chạy 2 core LẦN LƯỢT. Core này vấp breakpoint thì chỉ nó dừng ngay; core kia còn chạy thêm vài lệnh tới
 * khi QEMU dừng hẳn máy ảo, số lệnh tùy độ trễ máy thật -> đồng hồ (-icount) lệch giữa các lần chấm.
 * Core kia đang ở task idle thì nó đang ngủ (waiti) hoặc sắp ngủ theo một đường cố định: kết quả tất định. Nên
 * hoãn dừng (mỗi lần 20 µs) tới khi core kia rảnh - vd. thư viện DHT khóa ngắt ~5 ms. Quá 6 ms (core kia bận
 * liên tục, vd. loop() không delay) thì vẫn dừng: kết quả có thể lệch nhỏ. Dừng trễ thì runner giữ lại các sự
 * kiện sau mốc. (Đã thử "đỗ" core kia bằng task + waiti: ngắt chéo core làm QEMU chuyển core giữa chừng, tệ hơn.) */
#define VT_DEFER_US   20
#define VT_DEFER_MAX  300
static int s_vt_defer;

static int core_idle(int core)
{
#if portNUM_PROCESSORS < 2
  (void)core;                            /* M2: ESP32-C3 một nhân - không có "core kia" */
  return 1;
#else
  return xTaskGetCurrentTaskHandleForCore(core) == xTaskGetIdleTaskHandleForCore(core);
#endif
}

static void vt_cb(void *arg)
{
  (void)arg;
  if (!core_idle(!xPortGetCoreID()) && s_vt_defer < VT_DEFER_MAX) {
    s_vt_defer++;
    esp_timer_start_once(s_vt_timer, VT_DEFER_US);
    return;
  }
  s_vt_defer = 0;
  vt_halt(VT_UNTIL);
  dispatch_inputs();
  vt_arm();
}

/* setup() của sketch (C++: _Z5setupv) được bọc để dừng ở thời điểm 0: như native, thời điểm 0 là lúc chương
 * trình người dùng bắt đầu (khởi động core Arduino trên CPU ảo mất ~100 ms ảo trước đó). Code IDF cũng chạy
 * từ setup() sinh tự động (build_esp32.py), nên áp dụng cho cả hai board ESP32. */
/* Watchdog ngắt (IWDT, TIMG1, 300 ms trong sdkconfig) ở chế độ THỜI GIAN THỰC: QEMU không chạy icount nên giờ ảo đi
 * theo giờ thật của máy chủ; máy chủ quá tải (VD Chrome vẽ 3D bằng CPU) bỏ đói luồng CPU ảo > 300 ms giữa một ISR
 * là IWDT nổ "Interrupt wdt timeout" và chip khởi động lại, dù code người dùng không sai (gặp 2026-11-26, F6 accept).
 * IDF chỉ BẬT IWDT lúc khởi tạo; nhịp tick sau đó cấu hình lại các tầng + cho ăn nhưng không bật lại, nên xóa EN một
 * lần là đủ. Chế độ ĐỒNG HỒ ẢO (chấm bài, -icount) GIỮ IWDT: giờ ảo đếm theo lệnh, máy chủ chậm không làm nó trôi,
 * nên ISR treo thật vẫn bị bắt như trên chip. Đánh đổi: Run tương tác không còn báo ISR treo bằng khởi động lại. */
static void iwdt_off(void)
{
  wdt_hal_context_t ctx = { .inst = WDT_MWDT1, .mwdt_dev = &TIMERG1 };
  wdt_hal_write_protect_disable(&ctx);
  wdt_hal_disable(&ctx);
  wdt_hal_write_protect_enable(&ctx);
}

void __real__Z5setupv(void);
void __wrap__Z5setupv(void)
{
  /* dừng lúc core kia đang ngủ (xem vt_cb); khởi động xong core 0 thường đã rảnh */
  for (int i = 0; i < 50 && !core_idle(!xPortGetCoreID()); i++) vTaskDelay(1);
  vt_halt(VT_BOOT);                        /* đồng hồ ảo: runner ghi input ban đầu (và vt_mode) trong lúc dừng */
  if (!vhal_mb.vt_mode) iwdt_off();        /* sau vt_halt: chỉ lúc đó mới biết chế độ */
  if (vhal_mb.vt_mode) {
    const esp_timer_create_args_t a = { .callback = vt_cb, .name = "vhal_vt" };
    if (esp_timer_create(&a, &s_vt_timer) == ESP_OK) vt_arm();
  }
  __real__Z5setupv();
}

esp_err_t __real_gpio_set_intr_type(gpio_num_t gpio_num, gpio_int_type_t intr_type);
esp_err_t __wrap_gpio_set_intr_type(gpio_num_t gpio_num, gpio_int_type_t intr_type)
{
  if ((int)gpio_num >= 0 && gpio_num < VHAL_NPIN) s_intr_type[gpio_num] = (uint8_t)intr_type;
  return __real_gpio_set_intr_type(gpio_num, intr_type);
}

esp_err_t __real_gpio_config(const gpio_config_t *cfg);
esp_err_t __wrap_gpio_config(const gpio_config_t *cfg)
{
  esp_err_t r;
  for (int p = 0; p < VHAL_NPIN; p++)
    if ((cfg->pin_bit_mask >> p) & 1u) s_intr_type[p] = (uint8_t)cfg->intr_type;
  r = __real_gpio_config(cfg);
  for (int p = 0; p < VHAL_NPIN; p++)
    if ((cfg->pin_bit_mask >> p) & 1u) {
      s_pu[p] = cfg->pull_up_en == GPIO_PULLUP_ENABLE;      /* P3: pull-up trong thay điện trở 1-Wire */
      pin_mode(p, cfg->mode);
    }
  return r;
}

esp_err_t __real_gpio_isr_handler_add(gpio_num_t gpio_num, gpio_isr_t isr_handler, void *args);
esp_err_t __wrap_gpio_isr_handler_add(gpio_num_t gpio_num, gpio_isr_t isr_handler, void *args)
{
  if ((int)gpio_num >= 0 && gpio_num < VHAL_NPIN) {
    s_isr_arg[gpio_num] = args;
    s_isr[gpio_num] = isr_handler;
  }
  if (!s_task && !s_in_init) in_latch();
  /* Đồng hồ ảo: input chỉ đổi lúc máy ảo dừng và vt_cb xử lý ngay khi chạy tiếp, nên không cần task hỏi mỗi
   * tick (task thức mỗi 1 ms còn làm runner không bỏ qua được bước yên lặng nào). */
  if (!s_task && !vhal_mb.vt_mode)
    xTaskCreatePinnedToCore(agent_task, "vhal_agent", 3072, NULL, configMAX_PRIORITIES - 2, &s_task, 0);
  return __real_gpio_isr_handler_add(gpio_num, isr_handler, args);
}

esp_err_t __real_gpio_isr_handler_remove(gpio_num_t gpio_num);
esp_err_t __wrap_gpio_isr_handler_remove(gpio_num_t gpio_num)
{
  if ((int)gpio_num >= 0 && gpio_num < VHAL_NPIN) s_isr[gpio_num] = NULL;
  return __real_gpio_isr_handler_remove(gpio_num);
}

/* ---------------- LEDC (PWM / buzzer) ---------------- */
static struct { uint8_t bits; uint32_t freq; } s_timer[LEDC_SPEED_MODE_MAX][LEDC_TIMER_MAX];
static struct { int8_t gpio; uint8_t timer; uint32_t duty; } s_chan[LEDC_SPEED_MODE_MAX][LEDC_CHANNEL_MAX];

static void pwm_report(int mode, int ch)
{
  int g = s_chan[mode][ch].gpio;
  if (g < 0 || g >= VHAL_NPIN) return;
  int t = s_chan[mode][ch].timer;
  uint32_t bits = s_timer[mode][t].bits ? s_timer[mode][t].bits : 8;
  uint32_t full = (1u << bits) - 1u;
  uint32_t d = s_chan[mode][ch].duty;
  uint32_t d255 = d >= full ? 255u : (uint32_t)(((uint64_t)d * 255u + full / 2) / full);
  push(VHAL_EV_PWM, (uint32_t)g, d255 | (s_timer[mode][t].freq << 8));
  if ((g == VHAL_W_SERVO0 || g == VHAL_W_SERVO1) && s_timer[mode][t].freq) {
    /* servo: độ rộng xung chính xác (µs), không qua duty 0..255 */
    uint64_t span = (uint64_t)s_timer[mode][t].freq << bits;
    push(VHAL_EV_PULSE, (uint32_t)g, (uint32_t)(((uint64_t)d * 1000000u + span / 2) / span));
  }
}

esp_err_t __real_ledc_timer_config(const ledc_timer_config_t *cfg);
esp_err_t __wrap_ledc_timer_config(const ledc_timer_config_t *cfg)
{
  esp_err_t r = __real_ledc_timer_config(cfg);
  if (cfg && cfg->speed_mode < LEDC_SPEED_MODE_MAX && cfg->timer_num < LEDC_TIMER_MAX) {
    s_timer[cfg->speed_mode][cfg->timer_num].bits = (uint8_t)cfg->duty_resolution;
    s_timer[cfg->speed_mode][cfg->timer_num].freq = cfg->freq_hz;
    for (int ch = 0; ch < LEDC_CHANNEL_MAX; ch++)
      if (s_chan[cfg->speed_mode][ch].gpio > 0 && s_chan[cfg->speed_mode][ch].timer == cfg->timer_num)
        pwm_report(cfg->speed_mode, ch);
  }
  return r;
}

esp_err_t __real_ledc_channel_config(const ledc_channel_config_t *cfg);
esp_err_t __wrap_ledc_channel_config(const ledc_channel_config_t *cfg)
{
  esp_err_t r = __real_ledc_channel_config(cfg);
  if (cfg && cfg->speed_mode < LEDC_SPEED_MODE_MAX && cfg->channel < LEDC_CHANNEL_MAX) {
    s_chan[cfg->speed_mode][cfg->channel].gpio = (int8_t)cfg->gpio_num;
    s_chan[cfg->speed_mode][cfg->channel].timer = (uint8_t)cfg->timer_sel;
    s_chan[cfg->speed_mode][cfg->channel].duty = cfg->duty;
    pwm_report(cfg->speed_mode, cfg->channel);
  }
  return r;
}

esp_err_t __real_ledc_set_duty(ledc_mode_t mode, ledc_channel_t ch, uint32_t duty);
esp_err_t __wrap_ledc_set_duty(ledc_mode_t mode, ledc_channel_t ch, uint32_t duty)
{
  if (mode < LEDC_SPEED_MODE_MAX && ch < LEDC_CHANNEL_MAX) s_chan[mode][ch].duty = duty;
  return __real_ledc_set_duty(mode, ch, duty);
}

esp_err_t __real_ledc_update_duty(ledc_mode_t mode, ledc_channel_t ch);
esp_err_t __wrap_ledc_update_duty(ledc_mode_t mode, ledc_channel_t ch)
{
  esp_err_t r = __real_ledc_update_duty(mode, ch);
  if (mode < LEDC_SPEED_MODE_MAX && ch < LEDC_CHANNEL_MAX) pwm_report(mode, ch);
  return r;
}

esp_err_t __real_ledc_set_freq(ledc_mode_t mode, ledc_timer_t t, uint32_t freq);
esp_err_t __wrap_ledc_set_freq(ledc_mode_t mode, ledc_timer_t t, uint32_t freq)
{
  esp_err_t r = __real_ledc_set_freq(mode, t, freq);
  if (mode < LEDC_SPEED_MODE_MAX && t < LEDC_TIMER_MAX) {
    s_timer[mode][t].freq = freq;
    for (int ch = 0; ch < LEDC_CHANNEL_MAX; ch++)
      if (s_chan[mode][ch].gpio > 0 && s_chan[mode][ch].timer == t) pwm_report(mode, ch);
  }
  return r;
}

esp_err_t __real_ledc_stop(ledc_mode_t mode, ledc_channel_t ch, uint32_t idle);
esp_err_t __wrap_ledc_stop(ledc_mode_t mode, ledc_channel_t ch, uint32_t idle)
{
  esp_err_t r = __real_ledc_stop(mode, ch, idle);
  if (mode < LEDC_SPEED_MODE_MAX && ch < LEDC_CHANNEL_MAX) {
    s_chan[mode][ch].duty = 0;
    pwm_report(mode, ch);
  }
  return r;
}

/* ---------------- ADC (QEMU không có SAR ADC) ---------------- */
static int adc_value(int ch, int *out)
{
  if (ch < 0 || ch >= 10 || vhal_mb.adc[ch] < 0) return 0;
  *out = vhal_mb.adc[ch];
  return 1;
}

esp_err_t __real_adc_oneshot_read(adc_oneshot_unit_handle_t h, adc_channel_t ch, int *out_raw);
esp_err_t __wrap_adc_oneshot_read(adc_oneshot_unit_handle_t h, adc_channel_t ch, int *out_raw)
{
  if (out_raw && adc_value((int)ch, out_raw)) return ESP_OK;
  return __real_adc_oneshot_read(h, ch, out_raw);
}

esp_err_t __real_adc_oneshot_get_calibrated_result(adc_oneshot_unit_handle_t h, void *cali, adc_channel_t ch, int *mv);
esp_err_t __wrap_adc_oneshot_get_calibrated_result(adc_oneshot_unit_handle_t h, void *cali, adc_channel_t ch, int *mv)
{
  int raw;
  if (mv && adc_value((int)ch, &raw)) {
    *mv = (int)((raw * 3300L + 2047) / 4095);
    return ESP_OK;
  }
  return __real_adc_oneshot_get_calibrated_result(h, cali, ch, mv);
}

/* ======================================================================= */
/* I2C (E1.3): OLED SSD1306, LM75, LCD 1602 — mô hình ở vhal_devices.c      */
/* QEMU không có thiết bị I2C: chặn ở mọi tầng mà code người dùng dùng:      */
/* Arduino (i2cInit/i2cWrite/...), IDF legacy (i2c_master_*_device, cmd     */
/* link) và IDF mới (i2c_new_master_bus, i2c_master_transmit...).           */
/* ======================================================================= */
static vd_ssd_t s_ssd;
static vd_lm75_t s_lm75;
static vd_bme280_t s_bme;      /* P2a */
static vd_bh1750_t s_bh;
static vd_ads1115_t s_ads;     /* P2b */
static vd_ina219_t s_ina;
static vd_lcd_t s_lcd;
static vd_ds3231_t s_rtc;
static uint32_t s_rtc_in_seen;
static uint8_t s_i2c_ready, s_lcd_used;
static uint32_t s_lcd_sent = 0xFFFFFFFFu;
static esp_timer_handle_t s_refresh;

static void refresh_cb(void *arg)
{
  static vd_ssd_t snap;
  static uint8_t fb[1024];
  static vd_lcd_t lsnap;
  int changed, lcd_changed = 0;
  (void)arg;
  portENTER_CRITICAL_SAFE(&s_dev);
  changed = s_ssd.dirty;
  if (changed) {
    snap = s_ssd;
    s_ssd.dirty = 0;
  }
  if (s_lcd_used && s_lcd.version != s_lcd_sent) {
    lsnap = s_lcd;
    s_lcd_sent = s_lcd.version;
    lcd_changed = 1;
  }
  portEXIT_CRITICAL_SAFE(&s_dev);
  if (changed && vd_ssd_frame(&snap, fb)) {           /* dựng khung NGOÀI vùng khóa ngắt */
    memcpy((void *)vhal_mb.oled_fb, fb, sizeof fb);
    vhal_mb.oled_seq++;
  }
  if (lcd_changed) {
    uint8_t rows[80];
    int bl, on, cr, cc, cm;
    if (VHAL_W_LCD_ROWS == 4) {
      vd_lcd_view_n(&lsnap, 4, 20, rows, &bl, &on, &cr, &cc, &cm);
      memcpy((void *)vhal_mb.lcd_rows4, rows, 80);
    } else {
      vd_lcd_view_n(&lsnap, 2, 16, rows, &bl, &on, &cr, &cc, &cm);
      memcpy((void *)vhal_mb.lcd_rows, rows, 32);
    }
    memcpy((void *)vhal_mb.lcd_cgram, lsnap.cgram, 64);
    vhal_mb.lcd_flags = (uint32_t)(bl | (on << 1) | (cr << 4) | (cc << 8) | (cm << 16));
    vhal_mb.lcd_seq++;
  }
}

static void i2c_ready(void)
{
  if (s_i2c_ready) return;
  s_i2c_ready = 1;
  vd_ssd_init(&s_ssd);
  vd_lm75_init(&s_lm75);
  vd_bme280_init(&s_bme);
  vd_bh1750_init(&s_bh);
  vd_ads1115_init(&s_ads);
  vd_ina219_init(&s_ina);
  vd_lcd_init(&s_lcd);
  if (VHAL_W_RTC_KIND == 1307) vd_ds1307_init(&s_rtc, 0);
  else vd_ds3231_init(&s_rtc, 0);
  {
    const esp_timer_create_args_t a = { .callback = refresh_cb, .name = "vhal_i2c" };
    if (esp_timer_create(&a, &s_refresh) == ESP_OK) esp_timer_start_periodic(s_refresh, 25000);   /* ~40 Hz */
  }
}

/* Một giao dịch trên bus (sda, scl): ghi wn byte rồi đọc rn byte. 0 = ACK, -1 = NACK (không có thiết bị). */
static int i2c_xfer(int sda, int scl, uint8_t addr, const uint8_t *w, size_t wn, uint8_t *r, size_t rn)
{
  if (sda != VHAL_W_I2C_SDA || scl != VHAL_W_I2C_SCL) return -1;   /* sai chân: như mạch thật */
  if (addr != VHAL_W_OLED && addr != VHAL_W_LM75 && addr != VHAL_W_LCD && addr != VHAL_W_RTC
      && addr != VHAL_W_BME && addr != VHAL_W_BH && addr != VHAL_W_ADS && addr != VHAL_W_INA
      && addr != VHAL_W_MCP && addr != VHAL_W_PCA) return -1;
  i2c_ready();
  if (addr == VHAL_W_MCP || addr == VHAL_W_PCA) {          /* P2c (34.5) */
    portENTER_CRITICAL_SAFE(&s_dev);
    p2c_init();
    if (addr == VHAL_W_MCP) {
      if (wn) vd_mcp23017_write(&s_mcp, w, wn);
      if (rn) vd_mcp23017_read(&s_mcp, r, rn);
    } else {
      if (wn) vd_pca9685_write(&s_pca, w, wn);
      if (rn) vd_pca9685_read(&s_pca, r, rn);
    }
    portEXIT_CRITICAL_SAFE(&s_dev);
    p2c_after();
    return 0;
  }
  portENTER_CRITICAL_SAFE(&s_dev);
  if (addr == VHAL_W_RTC) {
    uint64_t now = (uint64_t)__real_esp_timer_get_time();
    uint32_t seq = vhal_mb.rtc_in_seq;
    if (seq != s_rtc_in_seen) {                       /* UI vừa đặt giờ (pin nuôi) */
      s_rtc_in_seen = seq;
      vd_ds3231_set(&s_rtc, (int64_t)(((uint64_t)vhal_mb.rtc_in_hi << 32) | vhal_mb.rtc_in_lo), now);
    }
    if (wn && vd_ds3231_write(&s_rtc, w, wn, now)) {  /* firmware đặt giờ: báo host để UI hiện theo */
      uint64_t s = (uint64_t)vd_ds3231_now(&s_rtc, now);
      vhal_mb.rtc_out_lo = (uint32_t)s;
      vhal_mb.rtc_out_hi = (uint32_t)(s >> 32);
      vhal_mb.rtc_out_seq++;
    }
    if (rn) vd_ds3231_read(&s_rtc, r, rn, now, vhal_mb.temp_mc);
  } else if (addr == VHAL_W_OLED) {
    if (wn) vd_ssd_write(&s_ssd, w, wn);
    for (size_t i = 0; i < rn; i++) r[i] = vd_ssd_status(&s_ssd);
  } else if (addr == VHAL_W_LM75) {
    if (wn) vd_lm75_write(&s_lm75, w, wn);
    if (rn) vd_lm75_read(&s_lm75, r, rn, vhal_mb.temp_mc);
  } else if (addr == VHAL_W_ADS || addr == VHAL_W_INA) {     /* P2b (33.3) */
    uint64_t now = (uint64_t)__real_esp_timer_get_time();
    int32_t q[6];
    for (int k = 0; k < 6; k++) q[k] = vhal_mb.meas[k];
    if (addr == VHAL_W_ADS) {
      if (wn) vd_ads1115_write(&s_ads, w, wn, now, q);
      if (rn) vd_ads1115_read(&s_ads, r, rn, now, q);
    } else {
      if (wn) vd_ina219_write(&s_ina, w, wn, q[4], q[5], 100);
      if (rn) vd_ina219_read(&s_ina, r, rn, q[4], q[5], 100);
    }
  } else if (addr == VHAL_W_BME || addr == VHAL_W_BH) {      /* P2a (32.3) */
    uint64_t now = (uint64_t)__real_esp_timer_get_time();
    if (addr == VHAL_W_BME) {
      if (wn) vd_bme280_write(&s_bme, w, wn, now, vhal_mb.env[0], vhal_mb.env[1], vhal_mb.env[2]);
      if (rn) vd_bme280_read(&s_bme, r, rn, now, vhal_mb.env[0], vhal_mb.env[1], vhal_mb.env[2]);
    } else {
      if (wn) vd_bh1750_write(&s_bh, w, wn, now, vhal_mb.env[3]);
      if (rn) vd_bh1750_read(&s_bh, r, rn, now, vhal_mb.env[3]);
    }
  } else {
    s_lcd_used = 1;
    for (size_t i = 0; i < wn; i++) vd_lcd_port_write_at(&s_lcd, w[i], (uint64_t)__real_esp_timer_get_time(), 1);
    for (size_t i = 0; i < rn; i++) r[i] = vd_lcd_port_read(&s_lcd);
  }
  portEXIT_CRITICAL_SAFE(&s_dev);
  return 0;
}

/* ---- Arduino (esp32-hal-i2c): Wire đi qua các hàm này ---- */
static struct { int8_t sda, scl; uint8_t init; uint32_t clk; } s_ard[2];

esp_err_t __wrap_i2cInit(uint8_t num, int8_t sda, int8_t scl, uint32_t clk)
{
  if (num > 1) return ESP_FAIL;
  s_ard[num].sda = sda;
  s_ard[num].scl = scl;
  s_ard[num].clk = clk;
  s_ard[num].init = 1;
  return ESP_OK;
}
esp_err_t __wrap_i2cDeinit(uint8_t num) { if (num < 2) s_ard[num].init = 0; return ESP_OK; }
bool __wrap_i2cIsInit(uint8_t num) { return num < 2 && s_ard[num].init; }
esp_err_t __wrap_i2cSetClock(uint8_t num, uint32_t f) { if (num < 2) s_ard[num].clk = f; return ESP_OK; }
esp_err_t __wrap_i2cGetClock(uint8_t num, uint32_t *f) { if (num < 2 && f) *f = s_ard[num].clk; return ESP_OK; }

esp_err_t __wrap_i2cWrite(uint8_t num, uint16_t addr, const uint8_t *buf, size_t n, uint32_t to)
{
  (void)to;
  if (num > 1 || !s_ard[num].init) return ESP_FAIL;
  return i2c_xfer(s_ard[num].sda, s_ard[num].scl, (uint8_t)addr, buf, n, NULL, 0) ? ESP_FAIL : ESP_OK;
}
esp_err_t __wrap_i2cRead(uint8_t num, uint16_t addr, uint8_t *buf, size_t n, uint32_t to, size_t *got)
{
  (void)to;
  if (got) *got = 0;
  if (num > 1 || !s_ard[num].init) return ESP_FAIL;
  if (i2c_xfer(s_ard[num].sda, s_ard[num].scl, (uint8_t)addr, NULL, 0, buf, n)) return ESP_FAIL;
  if (got) *got = n;
  return ESP_OK;
}
esp_err_t __wrap_i2cWriteReadNonStop(uint8_t num, uint16_t addr, const uint8_t *w, size_t wn, uint8_t *r, size_t rn,
                                     uint32_t to, size_t *got)
{
  (void)to;
  if (got) *got = 0;
  if (num > 1 || !s_ard[num].init) return ESP_FAIL;
  if (i2c_xfer(s_ard[num].sda, s_ard[num].scl, (uint8_t)addr, w, wn, r, rn)) return ESP_FAIL;
  if (got) *got = rn;
  return ESP_OK;
}

/* ---- IDF legacy: i2c_param_config + i2c_master_*_device + cmd link ---- */
static struct { int sda, scl; } s_port[I2C_NUM_MAX];

esp_err_t __wrap_i2c_param_config(i2c_port_t port, const i2c_config_t *c)
{
  if (port >= I2C_NUM_MAX || !c) return ESP_ERR_INVALID_ARG;
  s_port[port].sda = c->sda_io_num;
  s_port[port].scl = c->scl_io_num;
  return ESP_OK;
}
esp_err_t __wrap_i2c_driver_install(i2c_port_t port, i2c_mode_t m, size_t a, size_t b, int f)
{
  (void)m; (void)a; (void)b; (void)f;
  return port < I2C_NUM_MAX ? ESP_OK : ESP_ERR_INVALID_ARG;
}
esp_err_t __wrap_i2c_driver_delete(i2c_port_t port) { (void)port; return ESP_OK; }

static esp_err_t legacy(i2c_port_t port, uint8_t addr, const uint8_t *w, size_t wn, uint8_t *r, size_t rn)
{
  if (port >= I2C_NUM_MAX) return ESP_ERR_INVALID_ARG;
  return i2c_xfer(s_port[port].sda, s_port[port].scl, addr, w, wn, r, rn) ? ESP_FAIL : ESP_OK;
}
esp_err_t __wrap_i2c_master_write_to_device(i2c_port_t port, uint8_t addr, const uint8_t *w, size_t wn, TickType_t t)
{
  (void)t;
  return legacy(port, addr, w, wn, NULL, 0);
}
esp_err_t __wrap_i2c_master_read_from_device(i2c_port_t port, uint8_t addr, uint8_t *r, size_t rn, TickType_t t)
{
  (void)t;
  return legacy(port, addr, NULL, 0, r, rn);
}
esp_err_t __wrap_i2c_master_write_read_device(i2c_port_t port, uint8_t addr, const uint8_t *w, size_t wn,
                                              uint8_t *r, size_t rn, TickType_t t)
{
  (void)t;
  return legacy(port, addr, w, wn, r, rn);
}

/* cmd link: ghi lại các bước, chạy khi i2c_master_cmd_begin. START lặp lại / STOP kết thúc một giao dịch. */
enum { OP_START = 1, OP_WRITE, OP_READ, OP_STOP };
typedef struct { uint8_t op; uint8_t *rd; size_t n, woff; } cmd_op_t;
typedef struct { int n; cmd_op_t op[48]; uint8_t w[512]; size_t wlen; } cmd_t;

i2c_cmd_handle_t __wrap_i2c_cmd_link_create(void) { return (i2c_cmd_handle_t)calloc(1, sizeof(cmd_t)); }
i2c_cmd_handle_t __wrap_i2c_cmd_link_create_static(uint8_t *buf, uint32_t size)
{
  (void)buf; (void)size;
  return (i2c_cmd_handle_t)calloc(1, sizeof(cmd_t));
}
void __wrap_i2c_cmd_link_delete(i2c_cmd_handle_t h) { free(h); }
void __wrap_i2c_cmd_link_delete_static(i2c_cmd_handle_t h) { free(h); }

static esp_err_t cmd_add(i2c_cmd_handle_t h, uint8_t op, const uint8_t *wd, uint8_t *rd, size_t n)
{
  cmd_t *c = (cmd_t *)h;
  if (!c || c->n >= 48 || (wd && c->wlen + n > sizeof c->w)) return ESP_ERR_NO_MEM;
  c->op[c->n].op = op;
  c->op[c->n].rd = rd;
  c->op[c->n].n = n;
  c->op[c->n].woff = c->wlen;
  if (wd) {
    memcpy(c->w + c->wlen, wd, n);
    c->wlen += n;
  }
  c->n++;
  return ESP_OK;
}
esp_err_t __wrap_i2c_master_start(i2c_cmd_handle_t h) { return cmd_add(h, OP_START, NULL, NULL, 0); }
esp_err_t __wrap_i2c_master_stop(i2c_cmd_handle_t h) { return cmd_add(h, OP_STOP, NULL, NULL, 0); }
esp_err_t __wrap_i2c_master_write_byte(i2c_cmd_handle_t h, uint8_t d, bool ack) { (void)ack; return cmd_add(h, OP_WRITE, &d, NULL, 1); }
esp_err_t __wrap_i2c_master_write(i2c_cmd_handle_t h, const uint8_t *d, size_t n, bool ack) { (void)ack; return cmd_add(h, OP_WRITE, d, NULL, n); }
esp_err_t __wrap_i2c_master_read_byte(i2c_cmd_handle_t h, uint8_t *d, i2c_ack_type_t a) { (void)a; return cmd_add(h, OP_READ, NULL, d, 1); }
esp_err_t __wrap_i2c_master_read(i2c_cmd_handle_t h, uint8_t *d, size_t n, i2c_ack_type_t a) { (void)a; return cmd_add(h, OP_READ, NULL, d, n); }

esp_err_t __wrap_i2c_master_cmd_begin(i2c_port_t port, i2c_cmd_handle_t h, TickType_t t)
{
  cmd_t *c = (cmd_t *)h;
  uint8_t tx[512], rx[512];
  size_t txn = 0, rxn = 0;
  int addr = -1, rw = 0, first_read = -1, i;
  (void)t;
  if (!c || port >= I2C_NUM_MAX) return ESP_ERR_INVALID_ARG;
  for (i = 0; i <= c->n; i++) {
    uint8_t op = i < c->n ? c->op[i].op : OP_STOP;
    if (op == OP_START || op == OP_STOP) {             /* kết thúc giao dịch đang gom */
      if (addr >= 0) {
        if (legacy(port, (uint8_t)addr, rw ? NULL : tx, rw ? 0 : txn, rw ? rx : NULL, rw ? rxn : 0) != ESP_OK)
          return ESP_FAIL;
        if (rw && first_read >= 0) {                   /* chép byte đọc về các bước READ của giao dịch này */
          size_t off = 0;
          for (int k = first_read; k < i; k++) {
            if (c->op[k].op != OP_READ) continue;
            memcpy(c->op[k].rd, rx + off, c->op[k].n);
            off += c->op[k].n;
          }
        }
      }
      addr = -1;
      txn = rxn = 0;
      first_read = -1;
      continue;
    }
    if (op == OP_WRITE) {
      const uint8_t *d = c->w + c->op[i].woff;
      size_t n = c->op[i].n, k = 0;
      if (addr < 0 && n) {                             /* byte đầu sau START = địa chỉ << 1 | R/W */
        addr = d[0] >> 1;
        rw = d[0] & 1;
        k = 1;
      }
      for (; k < n && txn < sizeof tx; k++) tx[txn++] = d[k];
    } else if (op == OP_READ) {
      if (first_read < 0) first_read = i;
      rxn += c->op[i].n;
      if (rxn > sizeof rx) return ESP_ERR_INVALID_SIZE;
    }
  }
  return ESP_OK;
}

/* ---- IDF mới: driver/i2c_master.h ---- */
typedef struct { uint8_t used; int sda, scl; } vbus_t;
typedef struct { uint8_t used; vbus_t *bus; uint16_t addr; } vdev_t;
static vbus_t s_vbus[4];
static vdev_t s_vdev[16];

esp_err_t __wrap_i2c_new_master_bus(const i2c_master_bus_config_t *cfg, i2c_master_bus_handle_t *ret)
{
  for (int i = 0; i < 4; i++) {
    if (!s_vbus[i].used) {
      s_vbus[i].used = 1;
      s_vbus[i].sda = cfg->sda_io_num;
      s_vbus[i].scl = cfg->scl_io_num;
      *ret = (i2c_master_bus_handle_t)(void *)&s_vbus[i];
      return ESP_OK;
    }
  }
  return ESP_ERR_NOT_FOUND;
}
esp_err_t __wrap_i2c_del_master_bus(i2c_master_bus_handle_t b) { ((vbus_t *)(void *)b)->used = 0; return ESP_OK; }
esp_err_t __wrap_i2c_master_bus_add_device(i2c_master_bus_handle_t b, const i2c_device_config_t *cfg,
                                           i2c_master_dev_handle_t *ret)
{
  for (int i = 0; i < 16; i++) {
    if (!s_vdev[i].used) {
      s_vdev[i].used = 1;
      s_vdev[i].bus = (vbus_t *)(void *)b;
      s_vdev[i].addr = cfg->device_address;
      *ret = (i2c_master_dev_handle_t)(void *)&s_vdev[i];
      return ESP_OK;
    }
  }
  return ESP_ERR_NO_MEM;
}
esp_err_t __wrap_i2c_master_bus_rm_device(i2c_master_dev_handle_t d) { ((vdev_t *)(void *)d)->used = 0; return ESP_OK; }

static esp_err_t ng(i2c_master_dev_handle_t h, const uint8_t *w, size_t wn, uint8_t *r, size_t rn)
{
  vdev_t *d = (vdev_t *)(void *)h;
  if (!d || !d->used) return ESP_ERR_INVALID_ARG;
  return i2c_xfer(d->bus->sda, d->bus->scl, (uint8_t)d->addr, w, wn, r, rn) ? ESP_FAIL : ESP_OK;
}
esp_err_t __wrap_i2c_master_transmit(i2c_master_dev_handle_t h, const uint8_t *w, size_t n, int to) { (void)to; return ng(h, w, n, NULL, 0); }
esp_err_t __wrap_i2c_master_receive(i2c_master_dev_handle_t h, uint8_t *r, size_t n, int to) { (void)to; return ng(h, NULL, 0, r, n); }
esp_err_t __wrap_i2c_master_transmit_receive(i2c_master_dev_handle_t h, const uint8_t *w, size_t wn, uint8_t *r,
                                             size_t rn, int to)
{
  (void)to;
  return ng(h, w, wn, r, rn);
}
esp_err_t __wrap_i2c_master_probe(i2c_master_bus_handle_t b, uint16_t addr, int to)
{
  vbus_t *bus = (vbus_t *)(void *)b;
  (void)to;
  return i2c_xfer(bus->sda, bus->scl, (uint8_t)addr, NULL, 0, NULL, 0) ? ESP_ERR_NOT_FOUND : ESP_OK;
}
