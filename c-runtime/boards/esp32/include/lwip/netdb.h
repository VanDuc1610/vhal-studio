/* lwip/netdb.h — getaddrinfo / gethostbyname trên DNS của bridge (G4b). Tên được giữ nguyên để bridge phân giải. */
#ifndef VHAL_LWIP_NETDB_H
#define VHAL_LWIP_NETDB_H
#include "lwip/sockets.h"
#ifdef __cplusplus
extern "C" {
#endif
struct addrinfo {
    int ai_flags, ai_family, ai_socktype, ai_protocol;
    socklen_t ai_addrlen;
    struct sockaddr *ai_addr;
    char *ai_canonname;
    struct addrinfo *ai_next;
};
struct hostent { char *h_name; char **h_aliases; int h_addrtype; int h_length; char **h_addr_list; };
#define h_addr h_addr_list[0]
#define EAI_NONAME  200
#define EAI_SERVICE 201
#define EAI_FAIL    202
#define EAI_MEMORY  203
#define AI_PASSIVE  0x01
int lwip_getaddrinfo(const char *node, const char *service, const struct addrinfo *hints, struct addrinfo **res);
void lwip_freeaddrinfo(struct addrinfo *ai);
struct hostent *lwip_gethostbyname(const char *name);
#define getaddrinfo(a, b, c, d) lwip_getaddrinfo(a, b, c, d)
#define freeaddrinfo(a)         lwip_freeaddrinfo(a)
#define gethostbyname(a)        lwip_gethostbyname(a)
#ifdef __cplusplus
}
#endif
#endif
