/* vhal_net.h — tầng socket chung cho Arduino (WiFiClient/Server/UDP) và lwIP (G4b, PROJECT_SPEC 28.3).
 * Code người dùng không cần file này. */
#ifndef VHAL_NET_H
#define VHAL_NET_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

/* ---- Wi-Fi STA ---- */
enum { VNET_WL_IDLE = 0, VNET_WL_CONNECTING, VNET_WL_CONNECTED, VNET_WL_NO_SSID, VNET_WL_WRONG_PASS, VNET_WL_DISCONNECTED };
void vnet_wifi_begin(const char *ssid, const char *pass, int channel);   /* không chặn */
void vnet_wifi_off(void);
int  vnet_wifi_status(void);
/* IP dạng chuỗi ("" khi chưa có); rssi, kênh */
void vnet_wifi_info(char ip[16], char gw[16], char mask[16], char dns[16], int *rssi, int *channel);
const char *vnet_wifi_ssid(void);
uint32_t vnet_ip4(const char *dotted);                                  /* "192.168.4.11" -> byte thấp = 192 (như lwIP) */

/* ---- socket ---- */
enum { VNET_NEW = 0, VNET_CONNECTING, VNET_CONNECTED, VNET_LISTENING, VNET_BOUND, VNET_CLOSED, VNET_FAILED };
/* lỗi kiểu errno cho lwIP */
enum { VNET_E_OK = 0, VNET_E_REFUSED, VNET_E_TIMEOUT, VNET_E_DNS, VNET_E_RESET, VNET_E_BLOCKED, VNET_E_INUSE,
       VNET_E_NOTCONN, VNET_E_NOWIFI, VNET_E_AGAIN, VNET_E_INVAL };
int  vnet_socket(int udp);                                     /* -> id > 0, hoặc -1 (hết chỗ) */
int  vnet_connect(int s, const char *host, int port, uint32_t timeout_ms);   /* 0 hoặc mã VNET_E_* */
int  vnet_connect_start(int s, const char *host, int port);   /* không chặn: 0 hoặc mã lỗi */
int  vnet_listen(int s, int port);                             /* TCP: 0 / VNET_E_INUSE */
int  vnet_bind(int s, int port);                               /* UDP */
int  vnet_accept(int s, uint32_t timeout_ms, char ip[48], int *port);   /* -> id mới hoặc -1 */
long vnet_send(int s, const void *d, size_t n);                /* -> n hoặc -1 */
long vnet_recv(int s, void *d, size_t n, uint32_t timeout_ms); /* -> >0, 0 = đã đóng, -1 = hết giờ / lỗi */
long vnet_sendto(int s, const char *host, int port, const void *d, size_t n);
long vnet_recvfrom(int s, void *d, size_t n, uint32_t timeout_ms, char ip[48], int *port);
int  vnet_available(int s);                                    /* byte (TCP) / byte gói đầu (UDP) */
int  vnet_peek(int s);                                         /* -1 nếu trống */
int  vnet_state(int s);
int  vnet_error(int s);                                        /* VNET_E_* lần cuối */
const char *vnet_message(int s);                               /* câu của bridge (VD "blocked") */
int  vnet_pending_accept(int s);
void vnet_close(int s);
void vnet_remote(int s, char ip[48], int *port);

#ifdef __cplusplus
}
#endif
#endif
