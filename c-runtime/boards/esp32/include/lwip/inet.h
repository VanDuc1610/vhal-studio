/* lwip/inet.h — chuyển đổi địa chỉ IPv4 (G4b). */
#ifndef VHAL_LWIP_INET_H
#define VHAL_LWIP_INET_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
struct in_addr;
#ifndef INET_ADDRSTRLEN
#define INET_ADDRSTRLEN 16
#endif
uint32_t lwip_inet_addr(const char *cp);
int lwip_inet_aton(const char *cp, struct in_addr *addr);
char *lwip_inet_ntoa(struct in_addr addr);
int lwip_inet_pton(int af, const char *src, void *dst);
const char *lwip_inet_ntop(int af, const void *src, char *dst, uint32_t size);
#define inet_addr(cp)            lwip_inet_addr(cp)
#define inet_aton(cp, a)         lwip_inet_aton(cp, a)
#define inet_ntoa(a)             lwip_inet_ntoa(a)
#define inet_pton(af, s, d)      lwip_inet_pton(af, s, d)
#define inet_ntop(af, s, d, n)   lwip_inet_ntop(af, s, d, n)
#ifdef __cplusplus
}
#endif
#endif
