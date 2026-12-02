/*
 * vhal_port.h — Lớp tương thích luồng/khóa/thời gian + hook dành cho các
 * board shim (STM32 HAL, ESP-IDF, Arduino). Code người dùng không cần file này.
 */
#ifndef VHAL_PORT_H
#define VHAL_PORT_H

#include <stddef.h>
#include <stdint.h>
#include "vhal.h"

#ifdef __cplusplus
extern "C" {
#endif

/* ---- Luồng / khóa ------------------------------------------------------ */
typedef void (*vhal_thread_fn)(void *arg);

/* Tạo luồng tách rời chạy fn(arg). Trả về 0 nếu thành công. */
int  vhal_thread_start(vhal_thread_fn fn, void *arg);
/* Kết thúc luồng hiện tại (không được gọi trên luồng chính). */
void vhal_thread_exit(void);

/* Mutex đệ quy (khóa lại trên cùng luồng là hợp lệ). */
typedef struct vhal_mutex vhal_mutex_t;
vhal_mutex_t *vhal_mutex_create(void);
void vhal_mutex_destroy(vhal_mutex_t *m);
void vhal_mutex_lock(vhal_mutex_t *m);
void vhal_mutex_unlock(vhal_mutex_t *m);

/* Ngủ đúng ms (không xả buffer UART, khác vhal_delay_ms). ms = 0: nhường CPU. */
void vhal_sleep_ms(uint32_t ms);
/* Trễ chính xác us micro giây (esp_rom_delay_us, delayMicroseconds). */
void vhal_delay_us(uint32_t us);

/* Mọi hàm thời gian/ngủ ở trên và vhal_millis/vhal_micros64 tự theo đồng hồ ảo
 * khi VHAL_CLOCK=virtual (PROJECT_SPEC 10.2). Shim KHÔNG được tự đo thời gian
 * thực hay tạo luồng ngoài vhal_thread_start. */

/* ---- Cảnh báo cho người dùng ------------------------------------------ */
/* In "[vhal] WARN: <msg>" ra stderr đúng MỘT lần cho mỗi key. */
void vhal_warn_once(const char *key, const char *fmt, ...) VHAL_PRINTF_LIKE(2, 3);
/* P3: board báo pull-up trong của chân (DS18B20 cần kéo lên). */
void vhal_periph_pin_pull(int pin, int pullup);

/* Cảnh báo HOÃN: xếp hàng, chỉ in (qua vhal_warn_once) khi chương trình bắt đầu
 * "chạy" — ở lần vhal_delay_ms / vhal_warn_flush kế tiếp — nếu chưa bị hủy.
 * Dùng cho mẫu hợp lệ trên chip thật như CubeMX ghi ODR trước HAL_GPIO_Init,
 * hay Arduino digitalWrite trước pinMode: lệnh ghi chỉ lưu mức chờ cấu hình. */
void vhal_warn_deferred(const char *key, const char *fmt, ...) VHAL_PRINTF_LIKE(2, 3);
void vhal_warn_cancel(const char *key);   /* bỏ cảnh báo đang chờ (nếu có) */
void vhal_warn_flush(void);               /* in mọi cảnh báo đang chờ */

/* ---- Thời gian / luồng cho ngắt (giai đoạn C) --------------------------- */
/* Tính chi phí 1 lần gọi API (1 µs ảo) — cho shim/thiết bị không đi qua API vhal khác. */
void vhal_api_cost(void);
/* Thời điểm hiện tại (µs, ảo hoặc thật), KHÔNG tốn chi phí ảo. */
uint64_t vhal_now_us(void);
/* Ngủ tới thời điểm tuyệt đối t (µs theo vhal_now_us). Đồng hồ ảo: chính xác. */
void vhal_sleep_until_us(uint64_t t);
/* Như vhal_thread_start nhưng là luồng NGẮT: với đồng hồ ảo, khi tới hạn cùng
 * lúc với luồng thường thì luồng ngắt chạy trước (ngắt đang chờ được phục vụ trước). */
int vhal_thread_start_isr(vhal_thread_fn fn, void *arg);

/* Khóa ngắt toàn cục (đệ quy). Mọi callback ngắt (EXTI, timer) chạy bên trong
 * nó; __disable_irq / noInterrupts / portENTER_CRITICAL cũng giữ nó. */
void vhal_isr_enter(void);
void vhal_isr_exit(void);

/* Timer ảo: gọi fn(arg) trên một luồng riêng. periodic = 0: một lần. Khởi động
 * lại timer đang chạy = đặt lại pha. isr:
 *   0 = như task thường (FreeRTOS software timer)
 *   1 = ISR thật: ưu tiên khi trùng mốc + giữ vhal_isr_enter (TIM, gptimer, hw_timer)
 *   2 = task ưu tiên cao: ưu tiên khi trùng mốc, KHÔNG giữ khóa ngắt (esp_timer) */
typedef struct vhal_ptimer vhal_ptimer_t;
vhal_ptimer_t *vhal_ptimer_create(void (*fn)(void *arg), void *arg, int isr);
void vhal_ptimer_start(vhal_ptimer_t *t, uint64_t period_us, int periodic);
/* Lần kích đầu ở thời điểm tuyệt đối first_us (theo vhal_now_us), sau đó mỗi period_us. */
void vhal_ptimer_start_abs(vhal_ptimer_t *t, uint64_t first_us, uint64_t period_us, int periodic);
void vhal_ptimer_stop(vhal_ptimer_t *t);
int  vhal_ptimer_running(const vhal_ptimer_t *t);
void vhal_ptimer_delete(vhal_ptimer_t *t);

/* Nạp nguyên khung OLED row_major_msb (1024 byte) và gửi nếu đổi. */
void vhal_oled_frame(const uint8_t *fb);
/* LCD 1602 (E1.2): gửi trạng thái nếu đổi. cm: 0 tắt con trỏ, 1 gạch dưới, 2 nhấp nháy, 3 cả hai. */
void vhal_lcd_emit(const uint8_t rows[2][16], const uint8_t cgram[64], int bl, int on, int cr, int cc, int cm);
/* F5 (20.3): nrows × ncols (2×16 hoặc 4×20); 4 hàng thì tin có thêm "cols". */
void vhal_lcd_emit_n(const uint8_t *rows, int nrows, int ncols, const uint8_t cgram[64], int bl, int on, int cr, int cc, int cm);
/* Shim báo cho mô hình thiết bị E1.2 (DHT, HC-SR04, servo, RGB). pin = mã chân như vhal_wiring.h. */
void vhal_periph_pin_out(int pin, int is_output, int level);   /* ghi mức / đổi chế độ chân (không phải PWM) */
int  vhal_periph_pin_in(int pin, int *level);                  /* 1 nếu chân do mô hình lái (đọc mức vào *level) */
void vhal_periph_pwm(int pin, uint32_t pulse_us, uint32_t duty255); /* PWM trên chân đổi (pulse_us 0 = tắt) */
long vhal_periph_pulse_in(int pin, int state, uint32_t timeout_us); /* pulseIn trên ECHO; -1 = không phải chân mô hình */
/* Đồng hồ ảo: lần gọi này tốn us µs (vhal_api_cost = 1 µs). Thời gian thực: không làm gì. */
void vhal__api_cost_us(uint32_t us);
int  vhal__clock_is_virtual(void);   /* 1 khi chạy đồng hồ ảo (VHAL_CLOCK=virtual, chấm bài) */
/* DS3231 (E4): giờ do UI/kịch bản đặt, chờ mô hình áp dụng ở lần truy cập kế tiếp (giữ thời điểm đặt).
 * Trả 1 nếu có. vhal_rtc_emit gửi {"type":"rtc","time":...} (secs = giây kể từ 2000-01-01). */
int  vhal__rtc_take_pending(int64_t *secs, uint64_t *at_us);
void vhal_rtc_emit(int64_t secs);
/* Thời gian thực: đồng hồ co giãn tới mốc until_us (theo vhal_now_us) cho giao dịch bit-bang µs. */
void vhal__time_burst(uint64_t until_us);

/* TM1637 ảo (LED 7 đoạn): shim báo MỨC THỰC trên dây CLK/DIO mỗi khi chân đổi
 * (open-drain có kéo lên: chân không lái = 1). vhal_tm1637_dio_read() trả về mức
 * DIO mà MCU đọc được (0 trong nhịp ACK do TM1637 kéo xuống). */
void vhal_tm1637_lines(int clk, int dio);
int  vhal_tm1637_dio_read(void);

/* ---- Hook nút nhấn (dùng để giả lập ngắt EXTI / attachInterrupt) ------- */
/* Được gọi từ luồng đọc stdin mỗi khi trạng thái nút id THỰC SỰ đổi.
 * pressed = 1 khi nhấn. Chỉ một hook; đăng ký lại sẽ thay hook cũ. */
typedef void (*vhal_button_hook_fn)(uint8_t id, uint8_t pressed, void *ctx);
void vhal_set_button_hook(vhal_button_hook_fn fn, void *ctx);

/* ---- F6 (PROJECT_SPEC 21.3) ------------------------------------------- */
/* Chân do mô hình lái (encoder CLK/DT/SW) vừa đổi mức: shim giả lập ngắt nếu chân có cấu hình ngắt.
 * Gọi KHÔNG giữ khóa thiết bị. Chỉ một hook. */
typedef void (*vhal_pin_hook_fn)(int pin, int level, void *ctx);
void vhal_set_pin_hook(vhal_pin_hook_fn fn, void *ctx);
void vhal__pin_edge(int pin, int level);

/* ---- G2 (PROJECT_SPEC 24.3): dây giữa board ---------------------------- */
/* Chân tín hiệu có dây (env VHAL_LINKS): vhal_periph báo chế độ/mức (tin "pin"), mức do board khác lái. */
int  vhal_link_pin_known(const char *name);                 /* 1 nếu chân (tên "PA9"/"GPIO16") có dây */
void vhal_link_pin_state(int pin, int is_output, int level);/* pin = mã chân; phát {"type":"pin"} khi đổi */
int  vhal_link_pin_ext(int pin, int *level);                /* 1 nếu board khác đang lái chân này */
/* UART có dây (env VHAL_LINK_UARTS, hoặc tx/rx do code ESP32 chọn): port "USART1", "UART2"... */
int  vhal_link_uart_has(const char *port);
/* Phát uart_cfg. tx/rx = NULL: dùng chân trong env (STM32). Có tx/rx: UART được tính là có dây nếu một chân có dây.
 * Trả 1 nếu UART này có dây. frame VD "8N1". */
int  vhal_link_uart_cfg(const char *port, const char *tx, const char *rx, uint32_t baud, const char *frame);
/* H2 (29.3): UART không có dây vẫn phát uart_cfg (tx/rx có thể rỗng) để bridge đo baud khi chạy. */
void vhal_cfg_uart(const char *port, const char *tx, const char *rx, uint32_t baud, const char *frame);
/* H2: {"type":"gpio_cfg","pin","mode":"out|out_od|in|exti|analog|af","pull","edge","af"} — chỉ phát khi khác lần trước.
 * edge/af NULL = bỏ trường. */
void vhal_cfg_gpio(const char *pin, const char *mode, const char *pull, const char *edge, const char *af);
/* H2: {"type":"clock","sysclk","hclk","pclk1","pclk2"} (Hz) — chỉ phát khi đổi. */
void vhal_cfg_clock(uint32_t sysclk, uint32_t hclk, uint32_t pclk1, uint32_t pclk2);
/* H2: {"type":"pwm_cfg","pin","timer","ch","hz"} — ch <= 0: bỏ trường; chỉ phát khi đổi. */
void vhal_cfg_pwm(const char *pin, const char *timer, int ch, double hz);
void vhal_link_uart_tx(const char *port, const uint8_t *data, size_t len);
int  vhal_link_uart_getc(const char *port);                 /* -1 nếu trống */
size_t vhal_link_uart_avail(const char *port);

/* ---- G3 (PROJECT_SPEC 25.3): bus I2C / CAN giữa board ------------------ */
/* I2C có dây (env VHAL_LINK_I2C="I2C1:PB9:PB8", hoặc sda/scl do code ESP32 chọn): port "I2C1", "I2C0"... */
int  vhal_link_i2c_has(const char *port);
/* Phát i2c_cfg. sda/scl NULL: chân trong env. addr7 < 0: chỉ master. Trả 1 nếu bus có dây. */
int  vhal_link_i2c_cfg(const char *port, const char *sda, const char *scl, uint32_t hz, int addr7);
/* Một giao dịch master (ghi wl byte, rồi đọc rl byte sau repeated START). Thiết bị ảo local (local_ok) được ưu tiên,
 * không có thì đi qua dây (chặn tới khi board kia trả lời, tối đa 50 ms). 0 = ACK, -1 = NACK. */
int  vhal_i2c_bus_xfer(const char *port, int local_ok, uint8_t addr7, const uint8_t *w, size_t wl, uint8_t *r, size_t rl);
/* Slave: board khác gửi giao dịch tới địa chỉ của node này. Hàm chạy trên luồng nhận (shim tự giữ khóa ngắt nếu cần);
 * nhận w/wl, ghi tối đa rl byte vào r (đã đặt sẵn 0xFF), trả 1 = ACK, 0 = NACK (slave không nghe). */
typedef int (*vhal_i2c_slave_fn)(const uint8_t *w, size_t wl, uint8_t *r, size_t rl, void *ctx);
void vhal_link_i2c_slave(const char *port, vhal_i2c_slave_fn fn, void *ctx);
/* CAN có dây (env VHAL_LINK_CAN="CAN1:PA12:PA11" / "TWAI:GPIO5:GPIO4"). */
int  vhal_link_can_has(const char *port);
/* mode: "normal" | "loopback" | "silent" | "silent_loopback". Trả 1 nếu bus có dây. */
int  vhal_link_can_cfg(const char *port, const char *tx, const char *rx, uint32_t bitrate, const char *mode);
void vhal_link_can_tx(const char *port, uint32_t id, int ext, int rtr, int dlc, const uint8_t *data);
typedef struct { uint32_t id; int ext, rtr, dlc; uint8_t data[8]; } vhal_can_frame_t;
/* Khung từ bus (luồng nhận). what_err != NULL: lỗi bus (VD "no_ack"), frame = NULL. */
typedef void (*vhal_can_rx_fn)(const vhal_can_frame_t *frame, const char *what_err, void *ctx);
void vhal_link_can_handler(const char *port, vhal_can_rx_fn fn, void *ctx);
/* ---- G4a (PROJECT_SPEC 27.2): ESP-NOW giữa các ESP32 ------------------- */
/* MAC station của node (env VHAL_WIFI_MAC, mặc định 24:0A:C4:00:00:01). */
void vhal_wifi_mac(uint8_t mac[6]);
int  vhal_mac_parse(const char *s, uint8_t mac[6]);            /* "AA:BB:..." -> 1 nếu đúng dạng */
void vhal_mac_format(const uint8_t mac[6], char out[18]);      /* -> "AA:BB:CC:DD:EE:FF" */
typedef struct { uint8_t mac[6]; int enc; uint32_t lmk_hash; int channel; } vhal_espnow_peer_t;
/* Phát espnow_cfg (init/deinit, đổi kênh/peer/PMK). pmk_hash: 8 hex hoặc NULL. */
void vhal_espnow_cfg(int on, int channel, const vhal_espnow_peer_t *peers, int npeers, const char *pmk_hash);
/* Phát espnow_tx, trả id (bridge trả lời espnow_sent cùng id). */
long vhal_espnow_tx(const uint8_t dst[6], const uint8_t *data, size_t len, int enc);
/* Handler chạy trên luồng nhận stdin: shim chuyển sang "Wi-Fi task" của nó rồi mới gọi callback người dùng. */
typedef void (*vhal_espnow_rx_fn)(const uint8_t src[6], const uint8_t dst[6], const uint8_t *data, size_t len, int rssi,
                                  void *ctx);
typedef void (*vhal_espnow_sent_fn)(long id, int ok, void *ctx);
void vhal_espnow_handler(vhal_espnow_rx_fn rx, vhal_espnow_sent_fn sent, void *ctx);

/* ---- G4b (PROJECT_SPEC 28.3): Wi-Fi + socket TCP/UDP qua bridge -------- */
/* mode "sta" | "off"; pass_hash: 8 hex (không gửi mật khẩu thật). */
void vhal_wifi_cfg(const char *mode, const char *ssid, const char *pass_hash, int channel);
void vhal_net_open(int sock, const char *proto);                 /* proto "tcp" | "udp" */
void vhal_net_connect(int sock, const char *host, int port);
void vhal_net_listen(int sock, int port);
void vhal_net_bind(int sock, int port);
void vhal_net_send(int sock, const uint8_t *d, size_t len);      /* tự chia gói 1460 byte */
void vhal_net_sendto(int sock, const char *host, int port, const uint8_t *d, size_t len);
void vhal_net_close(int sock);
/* Tin vào: type "wifi_state" | "net_event" | "net_accept" | "net_recv" (chuỗi rỗng khi thiếu trường). */
typedef struct {
    const char *type, *state, *ip, *gw, *mask, *dns, *ev, *msg;
    int reason, rssi, channel, sock, newsock, port;
    const uint8_t *data;
    size_t len;
} vhal_net_in_t;
typedef void (*vhal_net_fn)(const vhal_net_in_t *in, void *ctx);   /* chạy trên luồng nhận stdin */
void vhal_net_handler(vhal_net_fn fn, void *ctx);
/* Tin ra */
void vhal_motor_emit(int id, int dir, int duty, int brake);
void vhal_stepper_emit(int id, int32_t pos);
void vhal_sr595_emit(int id, unsigned q);
/* Tin vào (vhal.c gọi khi đọc stdin) */
void vhal_periph_encoder(int id, int32_t steps);
void vhal_periph_encoder_sw(int id, int pressed);
void vhal_periph_keypad(int key, int pressed);
void vhal_periph_joystick_sw(int id, int pressed);   /* P1 (31.3) */
/* P2c (34.4): nút trên chân MCP23017; tin ra của linh kiện nối chân mở rộng (có "endpoint") */
void vhal_periph_ext_btn(int id, int pressed);
void vhal__gpio_ep(uint8_t pin, uint8_t val, const char *ep);
void vhal__pwm_ep(uint8_t pin, uint8_t duty, const char *ep);
void vhal__servo_ep(uint8_t id, uint32_t pulse_us, const char *ep);

#ifdef __cplusplus
}
#endif

#endif /* VHAL_PORT_H */
