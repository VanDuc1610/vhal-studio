/* lwip/sockets.h — socket BSD của lwIP trên mạng Wi-Fi ảo (G4b, PROJECT_SPEC 28.3).
 * fd socket bắt đầu từ LWIP_SOCKET_OFFSET (54) như ESP-IDF, nên không trùng fd của tệp / stdio. */
#ifndef VHAL_LWIP_SOCKETS_H
#define VHAL_LWIP_SOCKETS_H
#include <stddef.h>
#include <stdint.h>
#include <errno.h>
#include <sys/time.h>
#ifdef __cplusplus
extern "C" {
#endif

#define LWIP_SOCKET_OFFSET 54
#define LWIP_MAX_SOCKETS   10

typedef uint32_t socklen_t;
typedef uint8_t sa_family_t;
typedef uint16_t in_port_t;
typedef uint32_t in_addr_t;

struct in_addr { in_addr_t s_addr; };
struct sockaddr { uint8_t sa_len; sa_family_t sa_family; char sa_data[14]; };
struct sockaddr_in { uint8_t sin_len; sa_family_t sin_family; in_port_t sin_port; struct in_addr sin_addr; char sin_zero[8]; };
struct sockaddr_storage { uint8_t s2_len; sa_family_t ss_family; char s2_data1[2]; uint32_t s2_data2[3]; uint32_t s2_data3[3]; };

#define AF_UNSPEC 0
#define AF_INET   2
#define PF_INET   AF_INET
#define AF_INET6  10
#define SOCK_STREAM 1
#define SOCK_DGRAM  2
#define SOCK_RAW    3
#define IPPROTO_IP   0
#define IPPROTO_TCP  6
#define IPPROTO_UDP  17
#define IPPROTO_IPV6 41
#define INADDR_ANY       ((in_addr_t)0x00000000UL)
#define INADDR_BROADCAST ((in_addr_t)0xffffffffUL)
#define INADDR_NONE      ((in_addr_t)0xffffffffUL)
#define INADDR_LOOPBACK  ((in_addr_t)0x7f000001UL)

#define SOL_SOCKET   0xfff
#define SO_REUSEADDR 0x0004
#define SO_KEEPALIVE 0x0008
#define SO_BROADCAST 0x0020
#define SO_SNDTIMEO  0x1005
#define SO_RCVTIMEO  0x1006
#define SO_ERROR     0x1007
#define TCP_NODELAY  0x01
#define MSG_PEEK     0x01
#define MSG_DONTWAIT 0x08
#define SHUT_RD   0
#define SHUT_WR   1
#define SHUT_RDWR 2

#ifndef F_GETFL
#define F_GETFL 3
#endif
#ifndef F_SETFL
#define F_SETFL 4
#endif
#ifndef O_NONBLOCK
#define O_NONBLOCK 1
#endif

#ifndef EINPROGRESS
#define EINPROGRESS 119
#endif
#ifndef ECONNREFUSED
#define ECONNREFUSED 111
#endif
#ifndef ETIMEDOUT
#define ETIMEDOUT 116
#endif
#ifndef ECONNRESET
#define ECONNRESET 104
#endif
#ifndef EHOSTUNREACH
#define EHOSTUNREACH 113
#endif
#ifndef ENOTCONN
#define ENOTCONN 107
#endif
#ifndef EWOULDBLOCK
#define EWOULDBLOCK EAGAIN
#endif
#ifndef EADDRINUSE
#define EADDRINUSE 112
#endif

uint16_t lwip_htons(uint16_t x);
uint32_t lwip_htonl(uint32_t x);
#define htons(x) lwip_htons(x)
#define ntohs(x) lwip_htons(x)
#define htonl(x) lwip_htonl(x)
#define ntohl(x) lwip_htonl(x)

typedef struct { uint32_t bits[2]; } vhal_fd_set;
#undef fd_set
#define fd_set vhal_fd_set
#undef FD_SETSIZE
#define FD_SETSIZE 64
#undef FD_ZERO
#undef FD_SET
#undef FD_CLR
#undef FD_ISSET
#define FD_ZERO(s) do { (s)->bits[0] = (s)->bits[1] = 0; } while (0)
#define FD_SET(n, s) ((s)->bits[((unsigned)(n) & 63u) >> 5] |= 1u << ((unsigned)(n) & 31u))
#define FD_CLR(n, s) ((s)->bits[((unsigned)(n) & 63u) >> 5] &= ~(1u << ((unsigned)(n) & 31u)))
#define FD_ISSET(n, s) (((s)->bits[((unsigned)(n) & 63u) >> 5] >> ((unsigned)(n) & 31u)) & 1u)

int lwip_socket(int domain, int type, int protocol);
int lwip_connect(int s, const struct sockaddr *name, socklen_t namelen);
int lwip_bind(int s, const struct sockaddr *name, socklen_t namelen);
int lwip_listen(int s, int backlog);
int lwip_accept(int s, struct sockaddr *addr, socklen_t *addrlen);
long lwip_send(int s, const void *data, size_t size, int flags);
long lwip_recv(int s, void *mem, size_t len, int flags);
long lwip_sendto(int s, const void *data, size_t size, int flags, const struct sockaddr *to, socklen_t tolen);
long lwip_recvfrom(int s, void *mem, size_t len, int flags, struct sockaddr *from, socklen_t *fromlen);
long lwip_write(int s, const void *data, size_t size);
long lwip_read(int s, void *mem, size_t len);
int lwip_close(int s);
int lwip_shutdown(int s, int how);
int lwip_setsockopt(int s, int level, int optname, const void *optval, socklen_t optlen);
int lwip_getsockopt(int s, int level, int optname, void *optval, socklen_t *optlen);
int lwip_fcntl(int s, int cmd, int val);
int lwip_select(int maxfdp1, fd_set *readset, fd_set *writeset, fd_set *exceptset, struct timeval *timeout);
int lwip_getpeername(int s, struct sockaddr *name, socklen_t *namelen);
int lwip_getsockname(int s, struct sockaddr *name, socklen_t *namelen);

#define socket(a, b, c)           lwip_socket(a, b, c)
#define connect(a, b, c)          lwip_connect(a, b, c)
#define bind(a, b, c)             lwip_bind(a, b, c)
#define listen(a, b)              lwip_listen(a, b)
#define accept(a, b, c)           lwip_accept(a, b, c)
#define send(a, b, c, d)          lwip_send(a, b, c, d)
#define recv(a, b, c, d)          lwip_recv(a, b, c, d)
#define sendto(a, b, c, d, e, f)  lwip_sendto(a, b, c, d, e, f)
#define recvfrom(a, b, c, d, e, f) lwip_recvfrom(a, b, c, d, e, f)
#define closesocket(s)            lwip_close(s)
#define shutdown(a, b)            lwip_shutdown(a, b)
#define setsockopt(a, b, c, d, e) lwip_setsockopt(a, b, c, d, e)
#define getsockopt(a, b, c, d, e) lwip_getsockopt(a, b, c, d, e)
#define select(a, b, c, d, e)     lwip_select(a, b, c, d, e)
#define getpeername(a, b, c)      lwip_getpeername(a, b, c)
#define getsockname(a, b, c)      lwip_getsockname(a, b, c)
/* ESP-IDF dùng VFS: close/read/write/fcntl chạy được trên cả socket lẫn tệp */
#define close(s)                  lwip_close(s)
#define fcntl(a, b, c)            lwip_fcntl(a, b, c)

#include "lwip/inet.h"
#ifdef __cplusplus
}
#endif
#endif
