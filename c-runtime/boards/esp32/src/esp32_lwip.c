/* esp32_lwip.c — socket BSD của lwIP cho ESP-IDF trên tầng vnet (G4b, PROJECT_SPEC 28.3). */
#include <errno.h>
#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#define _close close
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lwip/sockets.h"
#include "lwip/netdb.h"
#include "vhal_net.h"
#include "vhal_port.h"
#undef close
#undef fcntl

const char *vhal_lwip_dns_name(uint32_t ip);

typedef struct { int used, vid, udp, nonblock, listening, bound_port; uint32_t rcv_ms, snd_ms; int pending_err; } lsock_t;
static lsock_t s_fd[LWIP_MAX_SOCKETS];

static lsock_t *get(int fd)
{
    int i = fd - LWIP_SOCKET_OFFSET;
    if (i < 0 || i >= LWIP_MAX_SOCKETS || !s_fd[i].used) return NULL;
    return &s_fd[i];
}

static int set_errno(int e)
{
    errno = e;
    return -1;
}

static int map_err(int e)
{
    switch (e) {
    case VNET_E_REFUSED: return ECONNREFUSED;
    case VNET_E_TIMEOUT: return ETIMEDOUT;
    case VNET_E_DNS: return EHOSTUNREACH;
    case VNET_E_RESET: return ECONNRESET;
    case VNET_E_BLOCKED: return EHOSTUNREACH;
    case VNET_E_INUSE: return EADDRINUSE;
    case VNET_E_NOWIFI: return EHOSTUNREACH;
    case VNET_E_NOTCONN: return ENOTCONN;
    default: return EIO;
    }
}

uint16_t lwip_htons(uint16_t x) { return (uint16_t)((x << 8) | (x >> 8)); }
uint32_t lwip_htonl(uint32_t x)
{
    return ((x & 0xFFu) << 24) | ((x & 0xFF00u) << 8) | ((x >> 8) & 0xFF00u) | (x >> 24);
}

/* in_addr.s_addr ở thứ tự mạng: byte đầu = phần đầu của "a.b.c.d" */
static void addr_str(const struct sockaddr *sa, char out[64], int *port)
{
    const struct sockaddr_in *in = (const struct sockaddr_in *)sa;
    const uint8_t *b = (const uint8_t *)&in->sin_addr.s_addr;
    const char *nm = vhal_lwip_dns_name(in->sin_addr.s_addr);     /* tên từ getaddrinfo: để bridge phân giải */
    if (nm) snprintf(out, 64, "%s", nm);
    else snprintf(out, 64, "%u.%u.%u.%u", b[0], b[1], b[2], b[3]);
    if (port) *port = lwip_htons(in->sin_port);
}

static void fill_addr(struct sockaddr *sa, socklen_t *len, const char *ip, int port)
{
    struct sockaddr_in in;
    if (sa == NULL || len == NULL) return;
    memset(&in, 0, sizeof in);
    in.sin_len = sizeof in;
    in.sin_family = AF_INET;
    in.sin_port = lwip_htons((uint16_t)port);
    in.sin_addr.s_addr = lwip_inet_addr(ip);
    memcpy(sa, &in, *len < sizeof in ? *len : sizeof in);
    *len = sizeof in;
}

int lwip_socket(int domain, int type, int protocol)
{
    int i, vid;
    (void)protocol;
    if (domain != AF_INET) return set_errno(EAFNOSUPPORT);
    if (type != SOCK_STREAM && type != SOCK_DGRAM) return set_errno(EPROTONOSUPPORT);
    for (i = 0; i < LWIP_MAX_SOCKETS && s_fd[i].used; i++) {}
    if (i == LWIP_MAX_SOCKETS) return set_errno(ENFILE);
    vid = vnet_socket(type == SOCK_DGRAM);
    if (vid < 0) return set_errno(ENFILE);
    memset(&s_fd[i], 0, sizeof s_fd[i]);
    s_fd[i].used = 1;
    s_fd[i].vid = vid;
    s_fd[i].udp = type == SOCK_DGRAM;
    s_fd[i].snd_ms = 18000;              /* lwIP mặc định ~18 s cho connect */
    return i + LWIP_SOCKET_OFFSET;
}

int lwip_connect(int fd, const struct sockaddr *name, socklen_t namelen)
{
    lsock_t *s = get(fd);
    char ip[64];
    int port, r;
    (void)namelen;
    if (s == NULL) return set_errno(EBADF);
    if (name == NULL) return set_errno(EINVAL);
    addr_str(name, ip, &port);
    if (s->udp) {                       /* UDP "connect": chỉ nhớ đích mặc định */
        s->pending_err = 0;
        return 0;
    }
    if (s->nonblock) {
        r = vnet_connect_start(s->vid, ip, port);
        if (r != VNET_E_OK) return set_errno(map_err(r));
        return set_errno(EINPROGRESS);
    }
    r = vnet_connect(s->vid, ip, port, s->snd_ms ? s->snd_ms : 18000);
    return r == VNET_E_OK ? 0 : set_errno(map_err(r));
}

int lwip_bind(int fd, const struct sockaddr *name, socklen_t namelen)
{
    lsock_t *s = get(fd);
    int port;
    char ip[64];
    (void)namelen;
    if (s == NULL) return set_errno(EBADF);
    addr_str(name, ip, &port);
    s->bound_port = port;
    if (s->udp) vnet_bind(s->vid, port);
    return 0;
}

int lwip_listen(int fd, int backlog)
{
    lsock_t *s = get(fd);
    (void)backlog;
    if (s == NULL || s->udp) return set_errno(EBADF);
    if (vnet_listen(s->vid, s->bound_port) != VNET_E_OK) return set_errno(EADDRINUSE);
    s->listening = 1;
    return 0;
}

int lwip_accept(int fd, struct sockaddr *addr, socklen_t *addrlen)
{
    lsock_t *s = get(fd);
    char ip[48];
    int port = 0, nid, i;
    if (s == NULL || !s->listening) return set_errno(EINVAL);
    nid = vnet_accept(s->vid, s->nonblock ? 0 : (s->rcv_ms ? s->rcv_ms : 0xFFFFFFFFu), ip, &port);
    if (nid < 0) return set_errno(s->nonblock ? EAGAIN : ETIMEDOUT);
    for (i = 0; i < LWIP_MAX_SOCKETS && s_fd[i].used; i++) {}
    if (i == LWIP_MAX_SOCKETS) {
        vnet_close(nid);
        return set_errno(ENFILE);
    }
    memset(&s_fd[i], 0, sizeof s_fd[i]);
    s_fd[i].used = 1;
    s_fd[i].vid = nid;
    fill_addr(addr, addrlen, ip, port);
    return i + LWIP_SOCKET_OFFSET;
}

long lwip_send(int fd, const void *data, size_t size, int flags)
{
    lsock_t *s = get(fd);
    long n;
    (void)flags;
    if (s == NULL) return set_errno(EBADF);
    n = vnet_send(s->vid, data, size);
    return n < 0 ? set_errno(vnet_state(s->vid) == VNET_CONNECTING ? EAGAIN : ENOTCONN) : n;
}

long lwip_recv(int fd, void *mem, size_t len, int flags)
{
    lsock_t *s = get(fd);
    long n;
    uint32_t to;
    if (s == NULL) return set_errno(EBADF);
    if (s->udp) return lwip_recvfrom(fd, mem, len, flags, NULL, NULL);
    to = (s->nonblock || (flags & MSG_DONTWAIT)) ? 0 : (s->rcv_ms ? s->rcv_ms : 0xFFFFFFFFu);
    if (flags & MSG_PEEK) {
        int c = vnet_peek(s->vid);
        if (c < 0) return set_errno(EAGAIN);
        ((uint8_t *)mem)[0] = (uint8_t)c;
        return 1;
    }
    n = vnet_recv(s->vid, mem, len, to);
    if (n < 0) {
        if (vnet_error(s->vid) == VNET_E_RESET) return set_errno(ECONNRESET);
        return set_errno(EAGAIN);
    }
    return n;
}

long lwip_sendto(int fd, const void *data, size_t size, int flags, const struct sockaddr *to, socklen_t tolen)
{
    lsock_t *s = get(fd);
    char ip[64];
    int port;
    (void)tolen;
    if (s == NULL) return set_errno(EBADF);
    if (!s->udp || to == NULL) return lwip_send(fd, data, size, flags);
    addr_str(to, ip, &port);
    {
        long n = vnet_sendto(s->vid, ip, port, data, size);
        return n < 0 ? set_errno(EHOSTUNREACH) : n;
    }
}

long lwip_recvfrom(int fd, void *mem, size_t len, int flags, struct sockaddr *from, socklen_t *fromlen)
{
    lsock_t *s = get(fd);
    char ip[48];
    int port = 0;
    long n;
    uint32_t to;
    if (s == NULL) return set_errno(EBADF);
    if (!s->udp) {
        n = lwip_recv(fd, mem, len, flags);
        if (n >= 0 && from && fromlen) {
            vnet_remote(s->vid, ip, &port);
            fill_addr(from, fromlen, ip, port);
        }
        return n;
    }
    to = (s->nonblock || (flags & MSG_DONTWAIT)) ? 0 : (s->rcv_ms ? s->rcv_ms : 0xFFFFFFFFu);
    n = vnet_recvfrom(s->vid, mem, len, to, ip, &port);
    if (n < 0) return set_errno(EAGAIN);
    fill_addr(from, fromlen, ip, port);
    return n;
}

long lwip_write(int fd, const void *data, size_t size) { return lwip_send(fd, data, size, 0); }
long lwip_read(int fd, void *mem, size_t len) { return lwip_recv(fd, mem, len, 0); }

int lwip_close(int fd)
{
    lsock_t *s = get(fd);
    if (s == NULL) return fd >= 0 && fd < LWIP_SOCKET_OFFSET ? _close(fd) : set_errno(EBADF);   /* tệp thường */
    vnet_close(s->vid);
    s->used = 0;
    return 0;
}

int lwip_shutdown(int fd, int how)
{
    (void)how;
    return get(fd) ? 0 : set_errno(EBADF);
}

int lwip_setsockopt(int fd, int level, int optname, const void *optval, socklen_t optlen)
{
    lsock_t *s = get(fd);
    (void)optlen;
    if (s == NULL) return set_errno(EBADF);
    if (level == SOL_SOCKET && (optname == SO_RCVTIMEO || optname == SO_SNDTIMEO) && optval) {
        const struct timeval *tv = (const struct timeval *)optval;
        uint32_t ms = (uint32_t)(tv->tv_sec * 1000 + tv->tv_usec / 1000);
        if (optname == SO_RCVTIMEO) s->rcv_ms = ms;
        else s->snd_ms = ms;
    }
    return 0;
}

int lwip_getsockopt(int fd, int level, int optname, void *optval, socklen_t *optlen)
{
    lsock_t *s = get(fd);
    if (s == NULL) return set_errno(EBADF);
    if (level == SOL_SOCKET && optname == SO_ERROR && optval && optlen && *optlen >= sizeof(int)) {
        int st = vnet_state(s->vid), e = 0;
        if (st == VNET_FAILED) e = map_err(vnet_error(s->vid));
        else if (st == VNET_CONNECTING) e = EINPROGRESS;
        *(int *)optval = e;
        *optlen = sizeof(int);
    }
    return 0;
}

int lwip_fcntl(int fd, int cmd, int val)
{
    lsock_t *s = get(fd);
    if (s == NULL) return set_errno(EBADF);
    if (cmd == F_GETFL) return s->nonblock ? O_NONBLOCK : 0;
    if (cmd == F_SETFL) {
        s->nonblock = (val & O_NONBLOCK) != 0;
        return 0;
    }
    return set_errno(EINVAL);
}

static int ready_r(lsock_t *s)
{
    int st = vnet_state(s->vid);
    if (s->listening) return vnet_pending_accept(s->vid) > 0;
    return vnet_available(s->vid) > 0 || st == VNET_CLOSED || st == VNET_FAILED;
}

static int ready_w(lsock_t *s)
{
    int st = vnet_state(s->vid);
    return s->udp || st == VNET_CONNECTED || st == VNET_FAILED || st == VNET_CLOSED;
}

int lwip_select(int maxfdp1, fd_set *rs, fd_set *ws, fd_set *es, struct timeval *timeout)
{
    uint64_t end = timeout ? vhal_now_us() + (uint64_t)timeout->tv_sec * 1000000u + (uint64_t)timeout->tv_usec : UINT64_MAX;
    fd_set r0, w0;
    FD_ZERO(&r0);
    FD_ZERO(&w0);
    if (rs) r0 = *rs;
    if (ws) w0 = *ws;
    for (;;) {
        int fd, n = 0;
        fd_set ro, wo;
        FD_ZERO(&ro);
        FD_ZERO(&wo);
        for (fd = LWIP_SOCKET_OFFSET; fd < maxfdp1 && fd < LWIP_SOCKET_OFFSET + LWIP_MAX_SOCKETS; fd++) {
            lsock_t *s = get(fd);
            if (s == NULL) continue;
            if (rs && FD_ISSET(fd, &r0) && ready_r(s)) { FD_SET(fd, &ro); n++; }
            if (ws && FD_ISSET(fd, &w0) && ready_w(s)) { FD_SET(fd, &wo); n++; }
        }
        if (n > 0 || vhal_now_us() >= end) {
            if (rs) *rs = ro;
            if (ws) *ws = wo;
            if (es) FD_ZERO(es);
            return n;
        }
        vhal_sleep_ms(1);
    }
}

int lwip_getpeername(int fd, struct sockaddr *name, socklen_t *namelen)
{
    lsock_t *s = get(fd);
    char ip[48];
    int port = 0;
    if (s == NULL) return set_errno(EBADF);
    vnet_remote(s->vid, ip, &port);
    fill_addr(name, namelen, ip, port);
    return 0;
}

int lwip_getsockname(int fd, struct sockaddr *name, socklen_t *namelen)
{
    lsock_t *s = get(fd);
    char ip[16];
    if (s == NULL) return set_errno(EBADF);
    vnet_wifi_info(ip, NULL, NULL, NULL, NULL, NULL);
    fill_addr(name, namelen, ip, s->bound_port);
    return 0;
}

/* ---- địa chỉ ---- */
uint32_t lwip_inet_addr(const char *cp)
{
    unsigned a, b, c, d;
    uint8_t v[4];
    uint32_t r;
    if (cp == NULL || sscanf(cp, "%u.%u.%u.%u", &a, &b, &c, &d) != 4 || a > 255 || b > 255 || c > 255 || d > 255)
        return INADDR_NONE;
    v[0] = (uint8_t)a; v[1] = (uint8_t)b; v[2] = (uint8_t)c; v[3] = (uint8_t)d;
    memcpy(&r, v, 4);
    return r;
}

int lwip_inet_aton(const char *cp, struct in_addr *addr)
{
    uint32_t v = lwip_inet_addr(cp);
    if (v == INADDR_NONE && (cp == NULL || strcmp(cp, "255.255.255.255") != 0)) return 0;
    if (addr) addr->s_addr = v;
    return 1;
}

char *lwip_inet_ntoa(struct in_addr addr)
{
    static char buf[16];
    const uint8_t *b = (const uint8_t *)&addr.s_addr;
    snprintf(buf, sizeof buf, "%u.%u.%u.%u", b[0], b[1], b[2], b[3]);
    return buf;
}

int lwip_inet_pton(int af, const char *src, void *dst)
{
    if (af != AF_INET) return -1;
    return lwip_inet_aton(src, (struct in_addr *)dst);
}

const char *lwip_inet_ntop(int af, const void *src, char *dst, uint32_t size)
{
    struct in_addr a;
    if (af != AF_INET || size < 16) return NULL;
    memcpy(&a, src, 4);
    snprintf(dst, size, "%s", lwip_inet_ntoa(a));
    return dst;
}

/* ---- DNS: tên .local và tên ngoài do bridge phân giải lúc connect; ở đây trả địa chỉ "giả" 0.0.0.0? Không:
 * với tên chữ, trả địa chỉ hằng đặc biệt 198.18.x.y và nhớ tên, connect() đổi lại thành tên khi gửi cho bridge. */
#define DNS_MAX 16
static struct { char name[64]; uint32_t ip; } s_dns[DNS_MAX];
static int s_ndns;

static int dotted(const char *s)
{
    unsigned a, b, c, d;
    char x;
    return s && sscanf(s, "%u.%u.%u.%u%c", &a, &b, &c, &d, &x) == 4;
}

/* tên -> địa chỉ: IP của node theo quy ước 28.2 nếu biết, ngược lại dùng vùng 198.18.0.0/15 (dành cho kiểm thử) */
static uint32_t name_ip(const char *name)
{
    int i;
    uint8_t v[4] = {198, 18, 0, 0};
    uint32_t r;
    for (i = 0; i < s_ndns; i++) if (strcmp(s_dns[i].name, name) == 0) return s_dns[i].ip;
    if (s_ndns >= DNS_MAX) return INADDR_NONE;
    v[3] = (uint8_t)(s_ndns + 1);
    memcpy(&r, v, 4);
    snprintf(s_dns[s_ndns].name, sizeof s_dns[0].name, "%s", name);
    s_dns[s_ndns++].ip = r;
    return r;
}

const char *vhal_lwip_dns_name(uint32_t ip)
{
    int i;
    for (i = 0; i < s_ndns; i++) if (s_dns[i].ip == ip) return s_dns[i].name;
    return NULL;
}

int lwip_getaddrinfo(const char *node, const char *service, const struct addrinfo *hints, struct addrinfo **res)
{
    struct addrinfo *ai;
    struct sockaddr_in *sa;
    uint32_t ip;
    if (res == NULL) return EAI_FAIL;
    if (vnet_wifi_status() != VNET_WL_CONNECTED) return EAI_FAIL;
    ip = node == NULL ? INADDR_ANY : dotted(node) ? lwip_inet_addr(node) : name_ip(node);
    if (ip == INADDR_NONE) return EAI_NONAME;
    ai = (struct addrinfo *)calloc(1, sizeof *ai + sizeof *sa);
    if (ai == NULL) return EAI_MEMORY;
    sa = (struct sockaddr_in *)(ai + 1);
    sa->sin_len = sizeof *sa;
    sa->sin_family = AF_INET;
    sa->sin_addr.s_addr = ip;
    sa->sin_port = lwip_htons((uint16_t)(service ? atoi(service) : 0));
    ai->ai_family = AF_INET;
    ai->ai_socktype = hints ? hints->ai_socktype : SOCK_STREAM;
    ai->ai_protocol = hints ? hints->ai_protocol : 0;
    ai->ai_addrlen = sizeof *sa;
    ai->ai_addr = (struct sockaddr *)sa;
    *res = ai;
    return 0;
}

void lwip_freeaddrinfo(struct addrinfo *ai)
{
    while (ai) {
        struct addrinfo *n = ai->ai_next;
        free(ai);
        ai = n;
    }
}

struct hostent *lwip_gethostbyname(const char *name)
{
    static struct hostent h;
    static uint32_t ip;
    static char *list[2];
    static char nm[64];
    if (name == NULL || vnet_wifi_status() != VNET_WL_CONNECTED) return NULL;
    ip = dotted(name) ? lwip_inet_addr(name) : name_ip(name);
    snprintf(nm, sizeof nm, "%s", name);
    list[0] = (char *)&ip;
    list[1] = NULL;
    h.h_name = nm;
    h.h_aliases = NULL;
    h.h_addrtype = AF_INET;
    h.h_length = 4;
    h.h_addr_list = list;
    return &h;
}
