/*
 * vhal_internal.h — Hook nội bộ dành cho unit test. Firmware KHÔNG dùng file này.
 */
#ifndef VHAL_INTERNAL_H
#define VHAL_INTERNAL_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define VHAL_LINE_MAX       4096u          /* độ dài tối đa 1 dòng JSON từ stdin */
#define VHAL_ESCAPE_ERROR   ((size_t)-1)

/* Nơi nhận mỗi dòng JSON firmware phát ra (mặc định: stdout). */
typedef void (*vhal_sink_fn)(const char *line, size_t len, void *ctx);
/* Nơi nhận mỗi cảnh báo của vhal_warn_once (mặc định: stderr). */
typedef void (*vhal_warn_sink_fn)(const char *msg, void *ctx);

/* Khởi tạo khóa + đồng hồ, reset trạng thái và đánh dấu đã init: KHÔNG phát
 * "ready", KHÔNG chạy luồng đọc stdin, KHÔNG chờ sync. Gọi vhal_init() sau
 * đó sẽ không làm gì (để test được các board shim gọi HAL_Init/...). */
void vhal__test_init(void);
void vhal__reset_state(void);
void vhal__set_sink(vhal_sink_fn fn, void *ctx);          /* fn = NULL -> stdout */
void vhal__set_warn_sink(vhal_warn_sink_fn fn, void *ctx); /* fn = NULL -> stderr */
void vhal__reset_warnings(void);                          /* quên các key đã cảnh báo */

/* Xử lý 1 dòng nhận từ bridge (có thể kèm \r\n, khoảng trắng, hoặc rác). */
void vhal__process_line(const char *line, size_t len);

/* 1 nếu đã nhận {"type":"sync"}. */
int vhal__synced(void);

/* Đẩy byte vào ring buffer UART RX; trả về số byte thực sự nhận. */
size_t vhal__uart_rx_push(const uint8_t *data, size_t len);

/* JSON-escape in[0..in_len) vào out (kết thúc NUL). Trả về số byte ghi
 * (không tính NUL) hoặc VHAL_ESCAPE_ERROR nếu out không đủ chỗ. */
size_t vhal__json_escape(const char *in, size_t in_len, char *out, size_t out_size);

/* Unescape nội dung chuỗi JSON (không gồm dấu nháy) vào out (kết thúc NUL).
 * Trả về số byte ghi, hoặc -1 nếu escape sai / out không đủ chỗ. */
long vhal__json_unescape(const char *in, size_t in_len, char *out, size_t out_size);

const uint8_t *vhal__oled_buffer(void);
int vhal__gpio_state(uint8_t pin);   /* -1 nếu chưa từng ghi */
int vhal__pwm_state(uint8_t pin);    /* -1 nếu chưa từng ghi */

/* Đồng hồ ảo cho unit test: bật (đăng ký luồng gọi, t = 0, giới hạn = 0) /
 * tắt (luồng gọi rời đồng hồ, quay lại thời gian thực). Chỉ gọi khi không có
 * luồng firmware nào khác đang chạy. */
void vhal__vclock_enable(void);
void vhal__vclock_disable(void);
uint64_t vhal__vclock_now_us(void);

#ifdef __cplusplus
}
#endif

#endif /* VHAL_INTERNAL_H */
