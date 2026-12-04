/*
 * vhal.c — Virtual HAL runtime (Windows MinGW + POSIX).
 *
 * Kiến trúc:
 *   - Luồng firmware (có thể nhiều luồng: task FreeRTOS giả lập) gọi API,
 *     ghi JSON Lines ra stdout dưới khóa xuất g_out_lock.
 *   - Luồng nền đọc stdin bằng read()/ReadFile() blocking (không dùng
 *     select/fcntl), ghép dòng, parse JSON và cập nhật trạng thái input
 *     (button, ADC, UART RX, sync) dưới khóa g_lock.
 *   - Không dùng stdio trên stdin để tránh deadlock khóa CRT khi exit().
 */
#if !defined(_WIN32) && !defined(_POSIX_C_SOURCE)
#define _POSIX_C_SOURCE 200809L
#endif

#include "vhal.h"
#include "vhal_port.h"
#include "vhal_internal.h"
#include "vhal_wiring.h"      /* G3: vhal_wiring_i2c_dev (địa chỉ linh kiện I2C local) */
#include "vhal_devices.h"     /* vd_time_parse / vd_time_format (DS3231, E4) */

#include <stdarg.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#  ifndef _WIN32_WINNT
#    define _WIN32_WINNT 0x0501          /* TryEnterCriticalSection trên MinGW.org */
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  include <windows.h>
#  include <io.h>
#  include <fcntl.h>
#else
#  include <errno.h>
#  include <pthread.h>
#  include <time.h>
#  include <unistd.h>
#endif

#define VHAL_DELAY_STEP_MS  5u
#define VHAL_UART_CHUNK     256u   /* byte thô tối đa mỗi thông điệp uart_tx */
#define VHAL_TXBUF_SIZE     128u   /* buffer gom dòng cho vhal_putchar */
#define VHAL_WARN_KEYS_MAX  256u

/* ======================================================================= */
/* Khóa nền tảng                                                            */
/* ======================================================================= */

#ifdef _WIN32
typedef CRITICAL_SECTION plat_lock_t;
static void plat_lock_init(plat_lock_t *l) { InitializeCriticalSection(l); }
static void plat_lock(plat_lock_t *l)      { EnterCriticalSection(l); }
static int  plat_trylock(plat_lock_t *l)   { return TryEnterCriticalSection(l) != 0; }
static void plat_unlock(plat_lock_t *l)    { LeaveCriticalSection(l); }
static void plat_lock_free(plat_lock_t *l) { DeleteCriticalSection(l); }
#else
typedef pthread_mutex_t plat_lock_t;
static void plat_lock_init(plat_lock_t *l)
{
    pthread_mutexattr_t a;
    pthread_mutexattr_init(&a);
    pthread_mutexattr_settype(&a, PTHREAD_MUTEX_RECURSIVE);
    pthread_mutex_init(l, &a);
    pthread_mutexattr_destroy(&a);
}
static void plat_lock(plat_lock_t *l)      { pthread_mutex_lock(l); }
static int  plat_trylock(plat_lock_t *l)   { return pthread_mutex_trylock(l) == 0; }
static void plat_unlock(plat_lock_t *l)    { pthread_mutex_unlock(l); }
static void plat_lock_free(plat_lock_t *l) { pthread_mutex_destroy(l); }
#endif

static plat_lock_t g_lock;       /* trạng thái input (luồng đọc <-> firmware) */
static plat_lock_t g_out_lock;   /* mọi thứ xuất ra stdout + trạng thái output */
static int g_lock_ready;

/* Đồng hồ ảo: luồng firmware chỉ được "ngủ ảo" khi KHÔNG giữ khóa nào của
 * vhal/shim (t_vdepth == 0); chi phí phát sinh trong lúc giữ khóa được cộng
 * dồn vào t_vpending và trả khi nhả khóa cuối cùng. */
static _Thread_local int      t_vdepth;
static _Thread_local uint64_t t_vpending;
static void vclock_settle(void);

#define LOCK()       do { plat_lock(&g_lock); t_vdepth++; } while (0)
#define UNLOCK()     do { plat_unlock(&g_lock); \
                          if (--t_vdepth == 0 && t_vpending) vclock_settle(); } while (0)
#define OUT_LOCK()   do { plat_lock(&g_out_lock); t_vdepth++; } while (0)
#define OUT_UNLOCK() do { plat_unlock(&g_out_lock); \
                          if (--t_vdepth == 0 && t_vpending) vclock_settle(); } while (0)

static void vclock_lock_init(void);

/* Gọi khi chỉ có 1 luồng (trước khi luồng đọc / task chạy). */
static void lock_init_once(void)
{
    if (g_lock_ready) return;
    plat_lock_init(&g_lock);
    plat_lock_init(&g_out_lock);
    vclock_lock_init();
    g_lock_ready = 1;
}

/* ======================================================================= */
/* Thời gian                                                                */
/* ======================================================================= */

static int      g_time_ready;
static uint64_t g_t0_us;

static uint64_t now_us_raw(void)
{
#ifdef _WIN32
    static LARGE_INTEGER freq;
    LARGE_INTEGER c;
    if (freq.QuadPart == 0) {
        QueryPerformanceFrequency(&freq);
    }
    QueryPerformanceCounter(&c);
    return (uint64_t)(c.QuadPart / freq.QuadPart) * 1000000u
         + (uint64_t)((c.QuadPart % freq.QuadPart) * 1000000 / freq.QuadPart);
#else
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000u + (uint64_t)ts.tv_nsec / 1000u;
#endif
}

static void time_init(void)
{
    g_t0_us = now_us_raw();
    g_time_ready = 1;
}

/* Đồng hồ co giãn (thời gian thực, E1.2): trong lúc một giao dịch bit-bang tính bằng µs đang chạy
 * (DHT trả lời, ECHO của HC-SR04), mỗi lần đọc thời gian chỉ tiến tối đa VHAL_BURST_STEP_US. Hệ điều hành
 * tạm dừng luồng vài trăm µs (thường gặp trên Windows) thì cả mô hình cảm biến lẫn bộ đếm của firmware
 * cùng "không thấy" khoảng đó -> phép đo vẫn khớp. Hết giao dịch: nhảy lại giờ thật (đơn điệu tăng). */
#define VHAL_BURST_STEP_US 4u
static int g_vclock;                         /* khai báo tạm; định nghĩa ở phần đồng hồ ảo bên dưới */
static volatile int g_burst;
static uint64_t g_burst_now, g_burst_last, g_burst_until;
static atomic_flag g_burst_lock = ATOMIC_FLAG_INIT;
/* cap = 0: người gọi vừa NGỦ có chủ ý (vhal_sleep_until_us) -> khoảng đó là thời gian thật của chương trình,
 * tiến đủ. Không vậy, chờ bằng Sleep(1) mỗi vòng chỉ tiến 4 µs: 300 µs đệm sau ECHO thành vài giây. */
static uint64_t real_micros_x(int cap)
{
    uint64_t r;
    if (!g_time_ready) {
        time_init();
    }
    r = now_us_raw() - g_t0_us;
    if (!g_burst) return r;
    while (atomic_flag_test_and_set(&g_burst_lock)) { }
    if (g_burst) {
        uint64_t d = r > g_burst_last ? r - g_burst_last : 0;
        g_burst_last = r;
        g_burst_now += (cap && d > VHAL_BURST_STEP_US) ? VHAL_BURST_STEP_US : d;
        if (g_burst_now >= g_burst_until) g_burst = 0;
        else r = g_burst_now;
    }
    atomic_flag_clear(&g_burst_lock);
    return r;
}

static uint64_t real_micros(void)
{
    return real_micros_x(1);
}

void vhal__time_burst(uint64_t until_us)
{
    uint64_t r;
    if (g_vclock) return;                   /* đồng hồ ảo đã tất định */
    r = real_micros();
    while (atomic_flag_test_and_set(&g_burst_lock)) { }
    if (!g_burst) {
        g_burst_now = r;
        g_burst_last = now_us_raw() - g_t0_us;
        g_burst_until = until_us;
        g_burst = 1;
    } else if (until_us > g_burst_until) {
        g_burst_until = until_us;
    }
    atomic_flag_clear(&g_burst_lock);
}

static void real_sleep_ms(uint32_t ms)
{
#ifdef _WIN32
    Sleep((DWORD)ms);
#else
    struct timespec req, rem;
    req.tv_sec = (time_t)(ms / 1000u);
    req.tv_nsec = (long)(ms % 1000u) * 1000000L;
    while (nanosleep(&req, &rem) != 0 && errno == EINTR) {
        req = rem;
    }
#endif
}

/* ======================================================================= */
/* Đồng hồ ảo (PROJECT_SPEC 10.2) — bật bằng VHAL_CLOCK=virtual               */
/*                                                                          */
/* Mô phỏng sự kiện rời rạc: mỗi luồng firmware (luồng chính + task) được     */
/* đăng ký một "slot". Thời gian ảo CHỈ tiến khi mọi luồng đăng ký đều đang    */
/* chờ (ngủ / chờ khóa); khi đó nó nhảy tới thời điểm thức sớm nhất, nhưng    */
/* không vượt quá giới hạn g_vlimit do bridge cấp bằng {"type":"run",...}.     */
/* Chạm giới hạn mà mọi luồng đều chờ -> phát {"type":"time","t":ms} và dừng.  */
/* Đọc thời gian / gọi API tốn VHAL_VCOST_US để vòng lặp bận vẫn tiến được.    */
/* ======================================================================= */

#define VHAL_VSLOTS   64
#define VHAL_VCOST_US 1u
#define VHAL_VINF     UINT64_MAX

typedef struct {
    int      used;
    int      waiting;
    uint64_t wake;          /* VHAL_VINF = chờ khóa (không có hạn) */
    const void *blocked_on; /* vhal_mutex_t đang chờ (người nhả khóa đánh thức) */
    int      isr;           /* 1 = luồng ngắt (timer): tới hạn cùng lúc thì chạy TRƯỚC luồng thường */
    int      go;            /* bộ lập lịch đã cho phép thức */
    volatile unsigned long activity;   /* tăng mỗi lần luồng chạm đồng hồ ảo */
    unsigned long mon_activity;        /* bộ phá kẹt: activity lần lấy mẫu trước */
    int      spin_streak;              /* đã bị xác định đang quay vòng (chưa chạm API lại) */
    uint64_t mon_cpu;                  /* bộ phá kẹt: thời gian CPU lúc activity đổi */
    int      has_cpu;
    int      stall_ok;                 /* 0 = bộ phá kẹt bỏ qua (luồng chính còn trong vhal_init / chờ sync) */
#ifdef _WIN32
    HANDLE   ev;            /* auto-reset event, giữ lại khi slot được tái dùng */
    HANDLE   th;            /* handle luồng (đọc thời gian CPU) */
#else
    clockid_t cid;
#endif
} vslot_t;

static int               g_vclock;            /* 1 = đồng hồ ảo */
static volatile uint64_t g_vnow;              /* µs; ghi dưới g_vlock, đọc không khóa cho ts */
static uint64_t          g_vlimit;            /* µs */
static uint64_t          g_vannounced = VHAL_VINF;
static int               g_vthreads, g_vwaiting;
static vslot_t           g_vslot[VHAL_VSLOTS];
static _Thread_local vslot_t *t_vslot;        /* NULL: luồng không đăng ký (luồng đọc) */
#ifdef _WIN32
static CRITICAL_SECTION  g_vlock;
#else
static pthread_mutex_t   g_vlock = PTHREAD_MUTEX_INITIALIZER;   /* không đệ quy */
static pthread_cond_t    g_vcond = PTHREAD_COND_INITIALIZER;
#endif

static void vclock_lock_init(void)
{
#ifdef _WIN32
    InitializeCriticalSection(&g_vlock);
#endif
}
#ifdef _WIN32
#  define VLOCK()   EnterCriticalSection(&g_vlock)
#  define VUNLOCK() LeaveCriticalSection(&g_vlock)
#else
#  define VLOCK()   pthread_mutex_lock(&g_vlock)
#  define VUNLOCK() pthread_mutex_unlock(&g_vlock)
#endif

#define VHAL_SPIN_STEP_US 1000u   /* bộ phá kẹt: bước tiến tối đa mỗi lần */
static void vclock_emit_time(uint64_t ms);   /* phần xuất JSON, định nghĩa phía dưới */
static int thread_start_ex(vhal_thread_fn fn, void *arg, int reg, int isr);

/* Yêu cầu giữ g_vlock. Tiến đồng hồ nếu mọi luồng đều chờ (hoặc force: các luồng còn
 * chạy đều đang quay vòng chờ — xem bộ phá kẹt), đánh thức luồng tới hạn. */
static void vadvance_ex(int force)
{
    size_t i;
    uint64_t next = VHAL_VINF;
    int due = 0;
    if (g_vthreads == 0 || (!force && g_vwaiting < g_vthreads)) return;
    for (i = 0; i < VHAL_VSLOTS; i++) {
        const vslot_t *s = &g_vslot[i];
        if (!s->used || !s->waiting) continue;
        if (s->wake <= g_vnow) due = 1;
        else if (s->wake < next) next = s->wake;
    }
    if (!due) {
        uint64_t target = next < g_vlimit ? next : g_vlimit;
        /* Phá kẹt: chỉ tiến từng bước nhỏ, để nếu nhận nhầm một đoạn tính toán dài là
         * "quay vòng" thì sai lệch thời gian ảo cũng bị chặn ở 1 ms. */
        if (force == 1 && target > g_vnow + VHAL_SPIN_STEP_US) target = g_vnow + VHAL_SPIN_STEP_US;
        /* force == 2: vòng lặp chờ đã được xác nhận -> không thể sinh sự kiện nào trước
         * mốc kế tiếp, nhảy thẳng tới đó (chấm chương trình quay vòng nhanh). */
        if (target > g_vnow) g_vnow = target;
    }
    /* Ngắt đang chờ được phục vụ trước (như NVIC): nếu có luồng ISR tới hạn thì
     * chỉ đánh thức chúng; luồng thường tới hạn cùng lúc chờ ISR xong. */
    {
        int isr_due = 0;
        for (i = 0; i < VHAL_VSLOTS; i++) {
            const vslot_t *s = &g_vslot[i];
            if (s->used && s->waiting && s->isr && s->wake <= g_vnow) isr_due = 1;
        }
        due = 0;
        for (i = 0; i < VHAL_VSLOTS; i++) {
            vslot_t *s = &g_vslot[i];
            if (!s->used || !s->waiting || s->wake > g_vnow) continue;
            due = 1;
            if (isr_due && !s->isr) continue;
            if (s->go) continue;
            s->go = 1;
#ifdef _WIN32
            if (s != t_vslot) SetEvent(s->ev);
#endif
        }
    }
#ifndef _WIN32
    if (due) pthread_cond_broadcast(&g_vcond);
#endif
    if (!due && g_vnow >= g_vlimit && g_vannounced != g_vlimit) {
        g_vannounced = g_vlimit;
        vclock_emit_time(g_vlimit / 1000u);
    }
}

static void vadvance_locked(void) { vadvance_ex(0); }

/* ---- Bộ phá kẹt -------------------------------------------------------- */
/* Vòng lặp chờ kiểu `while (!flag) {}` / `while (ms_ticks - s < n) {}` không gọi API nào:
 * luồng không bao giờ "chờ" nên đồng hồ ảo đứng yên và ISR không bao giờ tới hạn. Trên
 * chip thật thời gian vẫn trôi khi CPU quay vòng. Luồng giám sát (thời gian thực) phát
 * hiện mọi luồng còn chạy đã tiêu >= ~1 ms CPU mà không chạm đồng hồ ảo -> cho thời gian
 * tiến tới sự kiện kế tiếp. Dùng thời gian CPU (không phải thời gian thực) nên luồng chỉ
 * bị hệ điều hành tạm dừng sẽ KHÔNG bị coi là kẹt: kết quả vẫn tất định khi máy bận. */
#ifdef _WIN32
typedef BOOL (WINAPI *qtct_fn)(HANDLE, unsigned long long *);
static qtct_fn g_qtct;
#  define VHAL_SPIN_CPU 6000000ull          /* chu kỳ CPU (~2 ms ở 3 GHz) */
#else
#  define VHAL_SPIN_CPU 2000000ull          /* ns CPU (2 ms) */
#endif
static int vslot_cpu(const vslot_t *s, uint64_t *out);

static void vslot_bind_cpu(vslot_t *s)
{
    if (s == NULL) return;
#ifdef _WIN32
    if (g_qtct == NULL) {
        HMODULE k = GetModuleHandleA("kernel32.dll");
        g_qtct = k ? (qtct_fn)(void (*)(void))GetProcAddress(k, "QueryThreadCycleTime") : NULL;
    }
    if (g_qtct != NULL && DuplicateHandle(GetCurrentProcess(), GetCurrentThread(), GetCurrentProcess(),
                                          &s->th, 0, FALSE, DUPLICATE_SAME_ACCESS)) {
        s->has_cpu = 1;
    }
#else
    if (pthread_getcpuclockid(pthread_self(), &s->cid) == 0) s->has_cpu = 1;
#endif
    /* Mốc ban đầu = CPU hiện tại: thời gian CPU lúc khởi động process KHÔNG phải quay vòng. */
    s->mon_activity = s->activity;
    if (!vslot_cpu(s, &s->mon_cpu)) s->mon_cpu = 0;
}

static int vslot_cpu(const vslot_t *s, uint64_t *out)
{
    if (!s->has_cpu) return 0;
#ifdef _WIN32
    {
        unsigned long long c;
        if (!g_qtct(s->th, &c)) return 0;
        *out = c;
    }
#else
    {
        struct timespec ts;
        if (clock_gettime(s->cid, &ts) != 0) return 0;
        *out = (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
    }
#endif
    return 1;
}

static void stall_monitor(void *arg)
{
    (void)arg;
    int busy = 0;
    for (;;) {
        size_t i;
        int runnable = 0, spinning = 0, confirmed = 0;
        /* Sleep(1) trên Windows thực tế ~15 ms: khi có luồng đang chạy thì chỉ nhường CPU
         * (chỉ xảy ra với đồng hồ ảo, tức lúc chấm bài). */
        real_sleep_ms(busy ? 0 : 1);
        VLOCK();
        if (g_vthreads > 0 && g_vwaiting < g_vthreads) {
            for (i = 0; i < VHAL_VSLOTS; i++) {
                vslot_t *s = &g_vslot[i];
                uint64_t cpu;
                if (!s->used || s->waiting) continue;
                runnable++;
                if (!s->stall_ok) continue;              /* vhal_init (chờ sync) không phải vòng lặp chờ của người dùng */
                if (!vslot_cpu(s, &cpu)) continue;
                if (s->activity != s->mon_activity) {        /* có tiến triển: lấy mốc mới */
                    s->mon_activity = s->activity;
                    s->mon_cpu = cpu;
                    s->spin_streak = 0;
                } else if (cpu - s->mon_cpu >= (s->spin_streak ? VHAL_SPIN_CPU / 10u : VHAL_SPIN_CPU)) {
                    /* Lần đầu cần ~2 ms CPU để chắc chắn là vòng lặp chờ; sau đó mỗi bước
                     * chỉ cần ~0,2 ms CPU và được nhảy thẳng tới sự kiện kế tiếp. */
                    spinning++;
                    if (s->spin_streak) confirmed++;
                }
            }
            if (runnable > 0 && spinning == runnable) {
                vadvance_ex(confirmed == runnable ? 2 : 1);
                for (i = 0; i < VHAL_VSLOTS; i++) {          /* bước sau cần quay thêm một ít CPU nữa */
                    vslot_t *s = &g_vslot[i];
                    uint64_t cpu;
                    if (s->used && !s->waiting && vslot_cpu(s, &cpu)) {
                        s->mon_cpu = cpu;
                        s->spin_streak = 1;
                    }
                }
            }
        }
        busy = g_vthreads > 0 && g_vwaiting < g_vthreads;
        VUNLOCK();
    }
}

/* Yêu cầu giữ g_vlock đúng 1 lần, t_vslot != NULL. */
static void vwait_locked(uint64_t wake)
{
    vslot_t *s = t_vslot;
    s->wake = wake;
    s->waiting = 1;
    s->go = 0;
    g_vwaiting++;
    for (;;) {
        vadvance_locked();
        if (g_vnow >= wake && s->go) break;
#ifdef _WIN32
        VUNLOCK();
        WaitForSingleObject(s->ev, INFINITE);
        VLOCK();
#else
        pthread_cond_wait(&g_vcond, &g_vlock);
#endif
    }
    s->waiting = 0;
    g_vwaiting--;
    s->activity++;
}

static void vsleep_us(uint64_t us)
{
    VLOCK();
    vwait_locked(g_vnow + us);
    VUNLOCK();
}

/* Trả chi phí đang nợ khi không còn giữ khóa nào. */
static void vclock_settle(void)
{
    uint64_t us;
    if (!g_vclock || t_vslot == NULL || t_vdepth != 0 || t_vpending == 0) return;
    us = t_vpending;
    t_vpending = 0;
    vsleep_us(us);
}

static void vclock_charge(uint64_t us)
{
    if (!g_vclock || t_vslot == NULL) return;
    t_vslot->activity++;
    t_vpending += us;
    vclock_settle();
}

static vslot_t *vslot_alloc(void)
{
    size_t i;
    vslot_t *s = NULL;
    VLOCK();
    for (i = 0; i < VHAL_VSLOTS; i++) {
        if (!g_vslot[i].used) {
            s = &g_vslot[i];
            break;
        }
    }
    if (s != NULL) {
#ifdef _WIN32
        if (s->ev == NULL) s->ev = CreateEventA(NULL, FALSE, FALSE, NULL);
        else ResetEvent(s->ev);
#endif
        s->used = 1;
        s->waiting = 0;
        s->wake = 0;
        s->blocked_on = NULL;
        s->isr = 0;
        s->go = 0;
        s->activity = 0;
        s->mon_activity = 0;
        s->mon_cpu = 0;
        s->has_cpu = 0;
        s->spin_streak = 0;
        s->stall_ok = 1;
        g_vthreads++;
    }
    VUNLOCK();
    if (s == NULL) {
        vhal_warn_once("vclock:slots", "Qua %d luong: luong moi chay ngoai dong ho ao (ket qua cham co the dao dong)",
                       VHAL_VSLOTS);
    }
    return s;
}

static void vslot_free(vslot_t *s)
{
    if (s == NULL) return;
    VLOCK();
#ifdef _WIN32
    if (s->has_cpu) CloseHandle(s->th);
#endif
    s->has_cpu = 0;
    s->used = 0;
    s->waiting = 0;
    g_vthreads--;
    vadvance_locked();          /* có thể các luồng còn lại đều đang chờ */
    VUNLOCK();
}

static void vslot_release(void)
{
    vslot_t *s = t_vslot;
    t_vslot = NULL;
    vslot_free(s);
}

/* Luồng đọc nhận {"type":"run","until":ms}. */
static void vclock_run_until(uint64_t until_ms)
{
    uint64_t limit = until_ms * 1000u;
    if (!g_vclock) return;
    VLOCK();
    if (limit > g_vlimit) {
        g_vlimit = limit;
        vadvance_locked();
    }
    VUNLOCK();
}

void vhal__vclock_enable(void)
{
    lock_init_once();
    VLOCK();
    g_vnow = 0;
    g_vlimit = 0;
    g_vannounced = VHAL_VINF;
    VUNLOCK();
    t_vpending = 0;
    g_vclock = 1;
    if (t_vslot == NULL) {
        t_vslot = vslot_alloc();
        if (t_vslot != NULL) {
            VLOCK();
            vslot_bind_cpu(t_vslot);
            VUNLOCK();
        }
    }
    {
        static int monitor_started;
        if (!monitor_started) {
            monitor_started = 1;
            thread_start_ex(stall_monitor, NULL, 0, 0);
        }
    }
}

void vhal__vclock_disable(void)
{
    vslot_release();
    t_vpending = 0;
    g_vclock = 0;
}

uint64_t vhal__vclock_now_us(void) { return g_vnow; }

/* ---- API thời gian công khai ----------------------------------------- */

uint64_t vhal_micros64(void)
{
    if (g_vclock) {
        vclock_charge(VHAL_VCOST_US);
        return g_vnow;
    }
    return real_micros();
}

uint32_t vhal_millis(void)
{
    return (uint32_t)(vhal_micros64() / 1000u);
}

void vhal_sleep_ms(uint32_t ms)
{
    if (g_vclock && t_vslot != NULL) {
        uint64_t us = ms ? (uint64_t)ms * 1000u : VHAL_VCOST_US;   /* sleep(0) = nhường CPU */
        t_vpending += us;
        if (t_vdepth != 0) {    /* ngủ khi đang giữ khóa: vẫn phải ngủ, các luồng chờ khóa được tính là "chờ" */
            us = t_vpending;
            t_vpending = 0;
            vsleep_us(us);
        } else {
            vclock_settle();
        }
        return;
    }
    real_sleep_ms(ms);
}

void vhal_delay_us(uint32_t us)
{
    if (g_vclock && t_vslot != NULL) {
        vclock_charge(us ? us : VHAL_VCOST_US);
        return;
    }
    {
        uint64_t end = real_micros() + us;
        if (us >= 2000u) real_sleep_ms(us / 1000u - 1u);
        while (real_micros() < end) { }
    }
}

static void tx_flush(void);

static void spi_out_flush(int force);

void vhal_delay_ms(uint32_t ms)
{
    uint32_t start;
    vhal_warn_flush();              /* chương trình đã vào vòng chạy: in cảnh báo hoãn */
    spi_out_flush(1);               /* P4.0: spi_log / ảnh MAX7219 đang hoãn */
    tx_flush();                     /* chữ đang chờ (VD prompt không có '\n') hiện trước khi ngủ */
    if (g_vclock && t_vslot != NULL) {
        vhal_sleep_ms(ms);
        return;
    }
    if (ms == 0) {
        real_sleep_ms(0);
        return;
    }
    /* delay() là NGỦ có chủ ý: đọc giờ không bị kẹp bước (cap = 0), như vhal_sleep_until_us. Nếu còn đồng hồ
     * co giãn (VD pulseIn hết giờ 30 ms khi ECHO 38 ms chưa xong), đọc kẹp 4 µs/lần sẽ biến delay(100)
     * thành hàng chục giây (Sleep(1) ~ 1-15 ms mỗi vòng). */
    start = (uint32_t)(real_micros_x(0) / 1000u);
    for (;;) {
        uint32_t elapsed = (uint32_t)(real_micros_x(0) / 1000u) - start;
        uint32_t remain;
        if (elapsed >= ms) {
            break;
        }
        remain = ms - elapsed;
        real_sleep_ms(remain < VHAL_DELAY_STEP_MS ? remain : VHAL_DELAY_STEP_MS);
    }
}

/* ======================================================================= */
/* Luồng & mutex cho board shim (vhal_port.h)                               */
/* ======================================================================= */

struct vhal_mutex {
    plat_lock_t lock;
};

vhal_mutex_t *vhal_mutex_create(void)
{
    vhal_mutex_t *m = (vhal_mutex_t *)malloc(sizeof *m);
    if (m != NULL) {
        plat_lock_init(&m->lock);
    }
    return m;
}

void vhal_mutex_destroy(vhal_mutex_t *m)
{
    if (m == NULL) return;
    plat_lock_free(&m->lock);
    free(m);
}

void vhal_mutex_lock(vhal_mutex_t *m)
{
    vslot_t *s = t_vslot;
    if (m == NULL) return;
    if (!g_vclock || s == NULL) {
        plat_lock(&m->lock);
        t_vdepth++;
        return;
    }
    /* Đồng hồ ảo: không chặn trong OS. Bị chặn = "đang chờ" (đồng hồ được phép
     * tiến khi chủ khóa ngủ ảo); người nhả khóa đánh dấu ta "chạy được" NGAY
     * lúc nhả, trước khi đồng hồ kịp tiến -> lấy khóa đúng thời điểm ảo. */
    while (!plat_trylock(&m->lock)) {
        VLOCK();
        s->wake = VHAL_VINF;
        s->blocked_on = m;
        s->waiting = 1;
        g_vwaiting++;
        /* Chủ khóa có thể đã nhả GIỮA lần trylock trên và VLOCK: lúc nó dò người chờ thì ta chưa đăng ký, nên không
         * ai đánh thức ta nữa -> đồng hồ ảo coi mọi luồng đều chờ, chạy thẳng tới mốc "run", còn ta kẹt tới lần nhả
         * khóa kế (VD input kế tiếp của luồng đọc). Thử lại một lần SAU khi đã đăng ký: chủ khóa nhả sau điểm này
         * thì sẽ thấy ta (nó cũng dò dưới VLOCK). Lỗi chập chờn của check_devices đồng hồ ảo, sửa 2026-11-26. */
        if (plat_trylock(&m->lock)) {
            s->blocked_on = NULL;
            s->waiting = 0;
            g_vwaiting--;
            VUNLOCK();
            t_vdepth++;
            return;
        }
        vadvance_locked();
        while (s->blocked_on == m) {
#ifdef _WIN32
            VUNLOCK();
            WaitForSingleObject(s->ev, INFINITE);
            VLOCK();
#else
            pthread_cond_wait(&g_vcond, &g_vlock);
#endif
        }
        VUNLOCK();
    }
    t_vdepth++;
}

void vhal_mutex_unlock(vhal_mutex_t *m)
{
    if (m == NULL) return;
    plat_unlock(&m->lock);
    if (g_vclock) {
        size_t i;
        int woke = 0;
        VLOCK();
        for (i = 0; i < VHAL_VSLOTS; i++) {
            vslot_t *s = &g_vslot[i];
            if (!s->used || s->blocked_on != m) continue;
            s->blocked_on = NULL;       /* thành "chạy được"; sẽ thử lại trylock */
            s->waiting = 0;
            g_vwaiting--;
            woke = 1;
#ifdef _WIN32
            SetEvent(s->ev);
#endif
        }
#ifndef _WIN32
        if (woke) pthread_cond_broadcast(&g_vcond);
#else
        (void)woke;
#endif
        VUNLOCK();
    }
    if (--t_vdepth == 0 && t_vpending) vclock_settle();
}

typedef struct {
    vhal_thread_fn fn;
    void *arg;
    vslot_t *slot;
} thread_start_t;

#ifdef _WIN32
static DWORD WINAPI thread_trampoline(LPVOID p)
#else
static void *thread_trampoline(void *p)
#endif
{
    thread_start_t s = *(thread_start_t *)p;
    free(p);
    t_vslot = s.slot;
    if (s.slot != NULL) {
        VLOCK();
        vslot_bind_cpu(s.slot);
        VUNLOCK();
    }
    s.fn(s.arg);
    vslot_release();
#ifdef _WIN32
    return 0;
#else
    return NULL;
#endif
}

/* register = 1: luồng firmware (tham gia đồng hồ ảo). Slot được cấp ở luồng
 * cha nên đồng hồ không thể tiến trước khi luồng con kịp chạy. */
static int thread_start_ex(vhal_thread_fn fn, void *arg, int reg, int isr)
{
    thread_start_t *s = (thread_start_t *)malloc(sizeof *s);
    if (s == NULL) return -1;
    s->fn = fn;
    s->arg = arg;
    s->slot = (reg && g_vclock) ? vslot_alloc() : NULL;
    if (s->slot != NULL) s->slot->isr = isr;   /* trước khi luồng con chạy */
#ifdef _WIN32
    {
        HANDLE h = CreateThread(NULL, 0, thread_trampoline, s, 0, NULL);
        if (h == NULL) {
            vslot_free(s->slot);
            free(s);
            return -1;
        }
        CloseHandle(h);
    }
#else
    {
        pthread_t th;
        if (pthread_create(&th, NULL, thread_trampoline, s) != 0) {
            vslot_free(s->slot);
            free(s);
            return -1;
        }
        pthread_detach(th);
    }
#endif
    return 0;
}

int vhal_thread_start(vhal_thread_fn fn, void *arg)
{
    return thread_start_ex(fn, arg, 1, 0);
}

int vhal_thread_start_isr(vhal_thread_fn fn, void *arg)
{
    return thread_start_ex(fn, arg, 1, 1);
}

int vhal__clock_is_virtual(void)
{
    return g_vclock != 0;
}

void vhal__api_cost_us(uint32_t us)
{
    vclock_charge(us ? us : VHAL_VCOST_US);
}

void vhal_api_cost(void)
{
    vclock_charge(VHAL_VCOST_US);
}

uint64_t vhal_now_us(void)
{
    return g_vclock ? g_vnow : real_micros();
}

void vhal_sleep_until_us(uint64_t t)
{
    if (g_vclock && t_vslot != NULL) {
        uint64_t extra;
        VLOCK();
        extra = t_vpending;                 /* chi phí đang nợ cũng là thời gian đã trôi */
        t_vpending = 0;
        vwait_locked(t > g_vnow + extra ? t : g_vnow + extra);
        VUNLOCK();
        return;
    }
    for (;;) {
        uint64_t now = real_micros_x(0);
        if (now >= t) return;
        real_sleep_ms((t - now) >= 2000u ? (uint32_t)((t - now) / 1000u - 1u) : 1u);
    }
}

/* ---- Khóa ngắt dùng chung: mọi ISR (EXTI, timer) + __disable_irq/noInterrupts --- */
static vhal_mutex_t *g_isr_mtx;

void vhal_isr_enter(void)
{
    lock_init_once();
    if (g_isr_mtx == NULL) {
        plat_lock(&g_out_lock);             /* tạo đúng 1 lần dù nhiều luồng gọi */
        if (g_isr_mtx == NULL) g_isr_mtx = vhal_mutex_create();
        plat_unlock(&g_out_lock);
    }
    vhal_mutex_lock(g_isr_mtx);
}

void vhal_isr_exit(void)
{
    if (g_isr_mtx != NULL) vhal_mutex_unlock(g_isr_mtx);
}

void vhal_thread_exit(void)
{
    vslot_release();
#ifdef _WIN32
    ExitThread(0);
#else
    pthread_exit(NULL);
#endif
}

/* ======================================================================= */
/* Trạng thái                                                               */
/* ======================================================================= */

/* Chia sẻ giữa luồng đọc và firmware -> g_lock */
static uint8_t  g_btn[VHAL_BUTTON_COUNT];
static uint16_t g_adc[VHAL_ADC_SLOTS] = { 0, 0, 0, 0, 2048, 2048, 2048, 2048 };   /* P1: trục joystick ở giữa */
static int32_t  g_temp_mc = 25000;    /* cảm biến nhiệt độ ảo (m°C), mặc định 25 °C */
static int32_t  g_env[4] = { 25000, 50000, 101325, 100 };   /* P2a (32.4): BME280 T m°C, H m%RH, P Pa; BH1750 lux */
static int32_t  g_meas[6] = { 0, 0, 0, 0, 5000, 0 };        /* P2b (33.4): ADS1115 A0..A3 mV; INA219 bus mV, dòng mA */
static int32_t  g_spi_adc[8];                                /* P4.0 (42.5): MCP3008 ch0..ch7 mV */
static int32_t  g_ds_temp[4] = { 25000, 25000, 25000, 25000 };   /* P3 (35.3): DS18B20 id 0..3, m°C */
static int32_t  g_dht_temp = 25000;   /* DHT ảo: m°C */
static int32_t  g_dht_hum = 60000;    /* DHT ảo: m%RH */
static int32_t  g_dist_mm = 1000;     /* HC-SR04 ảo: mm, 0 = không có vật */
static int32_t  g_weight_mg[2];       /* HX711 ảo (E4): mg mỗi kênh */
static int      g_rtc_pending;        /* DS3231 ảo (E4): giờ đặt từ ngoài, chờ mô hình áp dụng */
static int64_t  g_rtc_secs;
static uint64_t g_rtc_at;
static uint8_t  g_rx_buf[VHAL_UART_RX_SIZE];
static size_t   g_rx_head;   /* vị trí đọc */
static size_t   g_rx_count;
static int      g_synced;
static int      g_stdin_eof;
static vhal_button_hook_fn g_btn_hook;
static void    *g_btn_hook_ctx;

/* Phía xuất -> g_out_lock */
static uint8_t  g_gpio[VHAL_GPIO_COUNT];
static uint8_t  g_gpio_known;          /* bitmask: pin đã từng được ghi */
static uint8_t  g_pwm[VHAL_PWM_COUNT];
static uint8_t  g_pwm_known;
static uint8_t  g_fb[VHAL_OLED_BYTES]; /* framebuffer: trách nhiệm đồng bộ thuộc code người dùng */
static uint8_t  g_fb_sent[VHAL_OLED_BYTES];
static int      g_fb_sent_valid;
static char     g_txbuf[VHAL_TXBUF_SIZE];
static size_t   g_txlen;
static char    *g_warn_keys[VHAL_WARN_KEYS_MAX];
static size_t   g_warn_count;
#define VHAL_DEFER_MAX 32
typedef struct { char key[64]; char msg[200]; } vhal_deferred_t;
static vhal_deferred_t g_defer[VHAL_DEFER_MAX];   /* cảnh báo hoãn, giữ OUT_LOCK */
static size_t          g_defer_count;

static vhal_sink_fn      g_sink;
static void             *g_sink_ctx;
static vhal_warn_sink_fn g_warn_sink;
static void             *g_warn_sink_ctx;
static int               g_initialized;

void vhal__reset_state(void)
{
    lock_init_once();
    LOCK();
    memset(g_btn, 0, sizeof g_btn);
    memset(g_adc, 0, sizeof g_adc);
    { unsigned j; for (j = VHAL_ADC_COUNT; j < VHAL_ADC_SLOTS; j++) g_adc[j] = 2048; }
    g_env[0] = 25000; g_env[1] = 50000; g_env[2] = 101325; g_env[3] = 100;
    memset(g_meas, 0, sizeof g_meas); g_meas[4] = 5000;
    memset(g_spi_adc, 0, sizeof g_spi_adc);
    { int j; for (j = 0; j < 4; j++) g_ds_temp[j] = 25000; }
    g_rx_head = 0;
    g_rx_count = 0;
    g_synced = 0;
    UNLOCK();

    OUT_LOCK();
    memset(g_gpio, 0, sizeof g_gpio);
    memset(g_pwm, 0, sizeof g_pwm);
    g_gpio_known = 0;
    g_pwm_known = 0;
    memset(g_fb, 0, sizeof g_fb);
    g_fb_sent_valid = 0;
    g_txlen = 0;
    OUT_UNLOCK();
}

void vhal__reset_warnings(void)
{
    size_t i;
    lock_init_once();
    OUT_LOCK();
    for (i = 0; i < g_warn_count; i++) {
        free(g_warn_keys[i]);
        g_warn_keys[i] = NULL;
    }
    g_warn_count = 0;
    g_defer_count = 0;
    OUT_UNLOCK();
}

void vhal__test_init(void)
{
    lock_init_once();
    time_init();
    vhal__reset_state();
    vhal__reset_warnings();
    g_initialized = 1;
}

void vhal__set_sink(vhal_sink_fn fn, void *ctx)
{
    g_sink = fn;
    g_sink_ctx = ctx;
}

void vhal__set_warn_sink(vhal_warn_sink_fn fn, void *ctx)
{
    g_warn_sink = fn;
    g_warn_sink_ctx = ctx;
}

int vhal__synced(void)
{
    int s;
    lock_init_once();
    LOCK();
    s = g_synced;
    UNLOCK();
    return s;
}

int vhal__gpio_state(uint8_t pin)
{
    int r;
    if (pin >= VHAL_GPIO_COUNT) return -1;
    OUT_LOCK();
    r = (g_gpio_known & (1u << pin)) ? g_gpio[pin] : -1;
    OUT_UNLOCK();
    return r;
}

int vhal__pwm_state(uint8_t pin)
{
    int r;
    if (pin >= VHAL_PWM_COUNT) return -1;
    OUT_LOCK();
    r = (g_pwm_known & (1u << pin)) ? g_pwm[pin] : -1;
    OUT_UNLOCK();
    return r;
}

const uint8_t *vhal__oled_buffer(void)
{
    return g_fb;
}

/* F6: hook chân do mô hình lái (encoder) -> shim giả lập ngắt */
static vhal_pin_hook_fn g_pin_hook;
static void *g_pin_hook_ctx;

void vhal_set_pin_hook(vhal_pin_hook_fn fn, void *ctx)
{
    lock_init_once();
    LOCK();
    g_pin_hook = fn;
    g_pin_hook_ctx = ctx;
    UNLOCK();
}

void vhal__pin_edge(int pin, int level)
{
    vhal_pin_hook_fn fn;
    void *ctx;
    lock_init_once();
    LOCK();
    fn = g_pin_hook;
    ctx = g_pin_hook_ctx;
    UNLOCK();
    if (fn) fn(pin, level, ctx);
}

void vhal_set_button_hook(vhal_button_hook_fn fn, void *ctx)
{
    lock_init_once();
    LOCK();
    g_btn_hook = fn;
    g_btn_hook_ctx = ctx;
    UNLOCK();
}

/* ======================================================================= */
/* Cảnh báo                                                                 */
/* ======================================================================= */

void vhal_warn_once(const char *key, const char *fmt, ...)
{
    char msg[256];
    size_t i;
    va_list ap;

    if (key == NULL || fmt == NULL) return;
    lock_init_once();
    OUT_LOCK();
    for (i = 0; i < g_warn_count; i++) {
        if (strcmp(g_warn_keys[i], key) == 0) {
            OUT_UNLOCK();
            return;
        }
    }
    if (g_warn_count < VHAL_WARN_KEYS_MAX) {
        size_t n = strlen(key) + 1;
        char *copy = (char *)malloc(n);
        if (copy != NULL) {
            memcpy(copy, key, n);
            g_warn_keys[g_warn_count++] = copy;
        }
    }
    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    if (g_warn_sink) {
        g_warn_sink(msg, g_warn_sink_ctx);
    } else {
        fprintf(stderr, "[vhal] WARN: %s\n", msg);
        fflush(stderr);
    }
    OUT_UNLOCK();
}

void vhal_warn_deferred(const char *key, const char *fmt, ...)
{
    size_t i;
    va_list ap;
    if (key == NULL || fmt == NULL) return;
    lock_init_once();
    OUT_LOCK();
    for (i = 0; i < g_defer_count; i++) {
        if (strcmp(g_defer[i].key, key) == 0) {
            OUT_UNLOCK();
            return;
        }
    }
    if (g_defer_count < VHAL_DEFER_MAX) {
        vhal_deferred_t *d = &g_defer[g_defer_count++];
        snprintf(d->key, sizeof d->key, "%s", key);
        va_start(ap, fmt);
        vsnprintf(d->msg, sizeof d->msg, fmt, ap);
        va_end(ap);
    }
    OUT_UNLOCK();
}

void vhal_warn_cancel(const char *key)
{
    size_t i;
    if (key == NULL) return;
    lock_init_once();
    OUT_LOCK();
    for (i = 0; i < g_defer_count; i++) {
        if (strcmp(g_defer[i].key, key) == 0) {
            g_defer[i] = g_defer[--g_defer_count];
            break;
        }
    }
    OUT_UNLOCK();
}

void vhal_warn_flush(void)
{
    size_t i;
    lock_init_once();
    OUT_LOCK();
    for (i = 0; i < g_defer_count; i++) {
        vhal_warn_once(g_defer[i].key, "%s", g_defer[i].msg);
    }
    g_defer_count = 0;
    OUT_UNLOCK();
}

/* ======================================================================= */
/* JSON escape / unescape                                                   */
/* ======================================================================= */

static const char k_hex[] = "0123456789abcdef";

size_t vhal__json_escape(const char *in, size_t in_len, char *out, size_t out_size)
{
    size_t i, o = 0;
    if (out == NULL || out_size == 0 || (in == NULL && in_len > 0)) {
        return VHAL_ESCAPE_ERROR;
    }
    for (i = 0; i < in_len; i++) {
        unsigned char c = (unsigned char)in[i];
        char tmp[6];
        size_t k = 2;
        tmp[0] = '\\';
        switch (c) {
        case '"':  tmp[1] = '"';  break;
        case '\\': tmp[1] = '\\'; break;
        case '\n': tmp[1] = 'n';  break;
        case '\r': tmp[1] = 'r';  break;
        case '\t': tmp[1] = 't';  break;
        case '\b': tmp[1] = 'b';  break;
        case '\f': tmp[1] = 'f';  break;
        default:
            if (c < 0x20u) {
                tmp[1] = 'u';
                tmp[2] = '0';
                tmp[3] = '0';
                tmp[4] = k_hex[c >> 4];
                tmp[5] = k_hex[c & 0x0Fu];
                k = 6;
            } else {
                tmp[0] = (char)c;   /* ASCII in được + byte UTF-8 giữ nguyên */
                k = 1;
            }
            break;
        }
        if (o + k + 1 > out_size) {
            out[0] = '\0';
            return VHAL_ESCAPE_ERROR;
        }
        memcpy(out + o, tmp, k);
        o += k;
    }
    out[o] = '\0';
    return o;
}

static int hex_val(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int parse_hex4(const char *p, unsigned *out)
{
    unsigned v = 0;
    int i;
    for (i = 0; i < 4; i++) {
        int h = hex_val(p[i]);
        if (h < 0) {
            return 0;
        }
        v = (v << 4) | (unsigned)h;
    }
    *out = v;
    return 1;
}

static size_t utf8_encode(unsigned cp, char out[4])
{
    if (cp < 0x80u) {
        out[0] = (char)cp;
        return 1;
    }
    if (cp < 0x800u) {
        out[0] = (char)(0xC0u | (cp >> 6));
        out[1] = (char)(0x80u | (cp & 0x3Fu));
        return 2;
    }
    if (cp < 0x10000u) {
        out[0] = (char)(0xE0u | (cp >> 12));
        out[1] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
        out[2] = (char)(0x80u | (cp & 0x3Fu));
        return 3;
    }
    out[0] = (char)(0xF0u | (cp >> 18));
    out[1] = (char)(0x80u | ((cp >> 12) & 0x3Fu));
    out[2] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
    out[3] = (char)(0x80u | (cp & 0x3Fu));
    return 4;
}

long vhal__json_unescape(const char *in, size_t in_len, char *out, size_t out_size)
{
    size_t i = 0, o = 0;
    if (out == NULL || out_size == 0 || (in == NULL && in_len > 0)) {
        return -1;
    }
    while (i < in_len) {
        char c = in[i];
        char e;
        if (c != '\\') {
            if (o + 1 >= out_size) return -1;
            out[o++] = c;
            i++;
            continue;
        }
        if (i + 1 >= in_len) return -1;          /* '\' ở cuối chuỗi */
        e = in[i + 1];
        i += 2;
        switch (e) {
        case '"':  c = '"';  break;
        case '\\': c = '\\'; break;
        case '/':  c = '/';  break;
        case 'b':  c = '\b'; break;
        case 'f':  c = '\f'; break;
        case 'n':  c = '\n'; break;
        case 'r':  c = '\r'; break;
        case 't':  c = '\t'; break;
        case 'u': {
            unsigned cp, lo;
            char u8[4];
            size_t n;
            if (i + 4 > in_len || !parse_hex4(in + i, &cp)) return -1;
            i += 4;
            if (cp >= 0xD800u && cp <= 0xDBFFu) {
                if (i + 6 <= in_len && in[i] == '\\' && in[i + 1] == 'u'
                    && parse_hex4(in + i + 2, &lo) && lo >= 0xDC00u && lo <= 0xDFFFu) {
                    cp = 0x10000u + ((cp - 0xD800u) << 10) + (lo - 0xDC00u);
                    i += 6;
                } else {
                    cp = 0xFFFDu;                 /* surrogate lẻ */
                }
            } else if (cp >= 0xDC00u && cp <= 0xDFFFu) {
                cp = 0xFFFDu;
            }
            n = utf8_encode(cp, u8);
            if (o + n >= out_size) return -1;
            memcpy(out + o, u8, n);
            o += n;
            continue;
        }
        default:
            return -1;
        }
        if (o + 1 >= out_size) return -1;
        out[o++] = c;
    }
    out[o] = '\0';
    return (long)o;
}

/* ======================================================================= */
/* Xuất JSON Lines (mọi hàm *_locked yêu cầu đang giữ g_out_lock)           */
/* ======================================================================= */

static unsigned long ts_now(void)
{
    if (g_vclock) return (unsigned long)(g_vnow / 1000u);   /* không tốn chi phí ảo */
    return (unsigned long)(real_micros() / 1000u);
}

static void emit_raw_locked(const char *line, size_t len)
{
    if (g_sink) {
        g_sink(line, len, g_sink_ctx);
        return;
    }
    fwrite(line, 1, len, stdout);
    fflush(stdout);
}

static void uart_emit_locked(const char *data, size_t total)
{
    static char esc[VHAL_UART_CHUNK * 6u + 1u];
    static char buf[VHAL_UART_CHUNK * 6u + 96u];
    size_t off = 0;

    while (off < total) {
        size_t take = total - off;
        size_t elen;
        int n;
        if (take > VHAL_UART_CHUNK) {
            take = VHAL_UART_CHUNK;
            /* Không cắt giữa ký tự UTF-8 nhiều byte */
            while (take > 1 && ((unsigned char)data[off + take] & 0xC0u) == 0x80u) {
                take--;
            }
        }
        elen = vhal__json_escape(data + off, take, esc, sizeof esc);
        if (elen == VHAL_ESCAPE_ERROR) return;   /* không thể xảy ra với kích thước trên */
        n = snprintf(buf, sizeof buf, "{\"type\":\"uart_tx\",\"text\":\"%s\",\"ts\":%lu}\n",
                     esc, ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_raw_locked(buf, (size_t)n);
        off += take;
    }
}

static void tx_flush_locked(void)
{
    if (g_txlen > 0) {
        size_t n = g_txlen;
        g_txlen = 0;
        uart_emit_locked(g_txbuf, n);
    }
}

static void tx_flush(void)
{
    lock_init_once();
    OUT_LOCK();
    tx_flush_locked();
    OUT_UNLOCK();
}

/* Mọi sự kiện không phải UART: xả chữ đang gom trước để giữ đúng thứ tự. */
static void emit_locked(const char *line, size_t len)
{
    tx_flush_locked();
    emit_raw_locked(line, len);
}

/* Gọi dưới g_vlock (thứ tự khóa luôn là g_vlock -> g_out_lock). */
static void vclock_emit_time(uint64_t ms)
{
    char buf[64];
    int n = snprintf(buf, sizeof buf, "{\"type\":\"time\",\"t\":%lu}\n", (unsigned long)ms);   /* ms < 2^32: ~49 ngày */
    lock_init_once();
    plat_lock(&g_out_lock);          /* không qua OUT_LOCK: không được trả chi phí ảo ở đây */
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    plat_unlock(&g_out_lock);
}

/* ======================================================================= */
/* Parser JSON tối giản cho object phẳng từ bridge                          */
/* ======================================================================= */

typedef struct {
    const char *p;
    const char *end;
    int bad;                 /* P1/P2a: có trường số mà giá trị không phải số (true, "1", null...) */
} cursor_t;

typedef struct {
    char   type[16];
    int    has_id, has_state, has_ch, has_val, has_text, has_until, has_temp, has_hum, has_mm, has_mg, has_time;
    long   id, state, ch, val, until, temp, hum, mm, mg;
    char   time[24];
    int    has_steps, has_sw, has_key;       /* F6 (21.3): encoder / keypad */
    long   steps, sw;
    int    has_jx, has_jy;                 /* P1 (31.3): joystick */
    long   jx, jy;
    int    bad;                            /* P1/P2a: một trường số sai kiểu -> bỏ cả tin (31.3, 32.4) */
    int    has_press, has_lux;             /* P2a (32.4): BME280 / BH1750 */
    long   press, lux;
    int    has_a[4], has_bus, has_cur;     /* P2b (33.4): ADS1115 / INA219 */
    long   a[4], bus, cur;
    int    has_sch[8];                     /* P4.0 (42.5): MCP3008 ch0..ch7 */
    long   sch[8];
    char   key[8];
    int    has_pin, has_port, has_hex;       /* G2 (24.3): pin / link_rx */
    char   pin[12], port[12];
    int    has_addr, has_rd, has_dlc, has_ack, has_ext, has_rtr, has_what;   /* G3 (25.3): I2C / CAN */
    long   addr, rd, dlc, ack, ext, rtr;
    char   what[16];
    int    has_src, has_dst, has_ok, has_rssi;   /* G4a (27.2): ESP-NOW */
    char   src[20], dst[20];
    long   ok, rssi;
    int    has_state_s, has_ip, has_gw, has_mask, has_dns, has_ev, has_msg, has_sock, has_new, has_reason,
           has_portn, has_channel;               /* G4b (28.3): Wi-Fi / socket */
    char   state_s[24], ip[48], gw[20], mask[20], dns[20], ev[16], msgtxt[200];
    long   sock, newsock, reason, portn, channel;
    size_t text_len;
    char   text[VHAL_LINE_MAX];
} msg_t;

static int is_ws(char c)
{
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

static int is_digit(char c)
{
    return c >= '0' && c <= '9';
}

static void skip_ws(cursor_t *c)
{
    while (c->p < c->end && is_ws(*c->p)) {
        c->p++;
    }
}

/* c->p trỏ vào '"'. Trả về nội dung thô (chưa unescape). */
static int scan_string(cursor_t *c, const char **start, size_t *len)
{
    const char *p;
    if (c->p >= c->end || *c->p != '"') return 0;
    p = c->p + 1;
    *start = p;
    while (p < c->end) {
        if (*p == '\\') {
            p += 2;
            continue;
        }
        if (*p == '"') {
            *len = (size_t)(p - *start);
            c->p = p + 1;
            return 1;
        }
        p++;
    }
    return 0;   /* thiếu dấu nháy đóng */
}

/* Số nguyên JSON; phần thập phân / số mũ được chấp nhận nhưng bỏ qua. */
static int parse_number(cursor_t *c, long *out)
{
    const char *p = c->p;
    int neg = 0;
    long v = 0;
    if (p < c->end && *p == '-') {
        neg = 1;
        p++;
    }
    if (p >= c->end || !is_digit(*p)) return 0;
    while (p < c->end && is_digit(*p)) {
        if (v < 100000000L) {             /* chặn tràn, giá trị lớn sẽ bị clamp */
            v = v * 10 + (*p - '0');
        }
        p++;
    }
    if (p < c->end && *p == '.') {
        p++;
        while (p < c->end && is_digit(*p)) p++;
    }
    if (p < c->end && (*p == 'e' || *p == 'E')) {
        p++;
        if (p < c->end && (*p == '+' || *p == '-')) p++;
        while (p < c->end && is_digit(*p)) p++;
    }
    c->p = p;
    *out = neg ? -v : v;
    return 1;
}

static int match_literal(cursor_t *c, const char *lit)
{
    size_t n = strlen(lit);
    if ((size_t)(c->end - c->p) >= n && memcmp(c->p, lit, n) == 0) {
        c->p += n;
        return 1;
    }
    return 0;
}

static int skip_value(cursor_t *c)
{
    const char *s;
    size_t n;
    long dummy;
    skip_ws(c);
    if (c->p >= c->end) return 0;
    switch (*c->p) {
    case '"':
        return scan_string(c, &s, &n);
    case '{':
    case '[': {
        int depth = 0;
        while (c->p < c->end) {
            char ch = *c->p;
            if (ch == '"') {
                if (!scan_string(c, &s, &n)) return 0;
                continue;
            }
            if (ch == '{' || ch == '[') {
                depth++;
            } else if (ch == '}' || ch == ']') {
                depth--;
                if (depth == 0) {
                    c->p++;
                    return 1;
                }
            }
            c->p++;
        }
        return 0;
    }
    case 't': return match_literal(c, "true");
    case 'f': return match_literal(c, "false");
    case 'n': return match_literal(c, "null");
    default:
        return parse_number(c, &dummy);
    }
}

static int key_is(const char *k, size_t klen, const char *name)
{
    return strlen(name) == klen && memcmp(k, name, klen) == 0;
}

/* Đọc trường số: nếu không phải số thì bỏ qua giá trị, has = 0. */
static int read_num_field(cursor_t *c, long *val, int *has)
{
    if (c->p < c->end && (*c->p == '-' || is_digit(*c->p))) {
        if (!parse_number(c, val)) return 0;
        *has = 1;
        return 1;
    }
    *has = 0;
    c->bad = 1;
    return skip_value(c);
}

/* true/false (hoặc số) -> 1/0 */
static int read_bool_field(cursor_t *c, long *val, int *has)
{
    if (c->end - c->p >= 4 && strncmp(c->p, "true", 4) == 0) {
        c->p += 4;
        *val = 1;
        *has = 1;
        return 1;
    }
    if (c->end - c->p >= 5 && strncmp(c->p, "false", 5) == 0) {
        c->p += 5;
        *val = 0;
        *has = 1;
        return 1;
    }
    return read_num_field(c, val, has);
}

static int parse_message(const char *line, size_t len, msg_t *m)
{
    cursor_t c;
    c.p = line;
    c.end = line + len;
    c.bad = 0;

    m->type[0] = '\0';
    m->has_id = m->has_state = m->has_ch = m->has_val = m->has_text = m->has_until = 0;
    m->has_temp = m->has_hum = m->has_mm = m->has_mg = m->has_time = 0;
    m->has_steps = m->has_sw = m->has_key = 0;
    m->has_jx = m->has_jy = 0;
    m->has_press = m->has_lux = 0;
    m->has_a[0] = m->has_a[1] = m->has_a[2] = m->has_a[3] = m->has_bus = m->has_cur = 0;
    memset(m->has_sch, 0, sizeof m->has_sch);
    m->has_pin = m->has_port = m->has_hex = 0;
    m->pin[0] = m->port[0] = '\0';
    m->has_addr = m->has_rd = m->has_dlc = m->has_ack = m->has_ext = m->has_rtr = m->has_what = 0;
    m->addr = m->rd = m->dlc = m->ack = m->ext = m->rtr = 0;
    m->what[0] = '\0';
    m->has_src = m->has_dst = m->has_ok = m->has_rssi = 0;
    m->src[0] = m->dst[0] = '\0';
    m->ok = m->rssi = 0;
    m->has_state_s = m->has_ip = m->has_gw = m->has_mask = m->has_dns = m->has_ev = m->has_msg = 0;
    m->has_sock = m->has_new = m->has_reason = m->has_portn = m->has_channel = 0;
    m->state_s[0] = m->ip[0] = m->gw[0] = m->mask[0] = m->dns[0] = m->ev[0] = m->msgtxt[0] = '\0';
    m->sock = m->newsock = m->reason = m->portn = m->channel = 0;
    m->id = m->state = m->ch = m->val = m->until = m->temp = m->hum = m->mm = m->mg = 0;
    m->time[0] = '\0';
    m->text_len = 0;
    m->text[0] = '\0';

    if (len >= 3 && (unsigned char)line[0] == 0xEFu
        && (unsigned char)line[1] == 0xBBu && (unsigned char)line[2] == 0xBFu) {
        c.p += 3;                                   /* UTF-8 BOM */
    }
    skip_ws(&c);
    if (c.p >= c.end || *c.p != '{') return 0;
    c.p++;
    skip_ws(&c);
    if (c.p < c.end && *c.p == '}') {
        c.p++;
    } else {
        for (;;) {
            const char *k, *s;
            size_t klen, slen;
            skip_ws(&c);
            if (!scan_string(&c, &k, &klen)) return 0;
            skip_ws(&c);
            if (c.p >= c.end || *c.p != ':') return 0;
            c.p++;
            skip_ws(&c);

            if (key_is(k, klen, "type") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                if (vhal__json_unescape(s, slen, m->type, sizeof m->type) < 0) {
                    m->type[0] = '\0';              /* type quá dài / sai -> bỏ */
                }
            } else if (key_is(k, klen, "text") && c.p < c.end && *c.p == '"') {
                long n;
                if (!scan_string(&c, &s, &slen)) return 0;
                n = vhal__json_unescape(s, slen, m->text, sizeof m->text);
                if (n < 0) return 0;
                m->text_len = (size_t)n;
                m->has_text = 1;
            } else if (key_is(k, klen, "id")) {
                if (!read_num_field(&c, &m->id, &m->has_id)) return 0;
            } else if (key_is(k, klen, "state") && c.p < c.end && *c.p == '"') {   /* G4b: wifi_state */
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_state_s = vhal__json_unescape(s, slen, m->state_s, sizeof m->state_s) > 0;
            } else if (key_is(k, klen, "state")) {
                if (!read_num_field(&c, &m->state, &m->has_state)) return 0;
            } else if (key_is(k, klen, "ch")) {
                if (!read_num_field(&c, &m->ch, &m->has_ch)) return 0;
            } else if (key_is(k, klen, "val")) {
                if (!read_num_field(&c, &m->val, &m->has_val)) return 0;
            } else if (key_is(k, klen, "until")) {
                if (!read_num_field(&c, &m->until, &m->has_until)) return 0;
            } else if (key_is(k, klen, "temp")) {
                if (!read_num_field(&c, &m->temp, &m->has_temp)) return 0;
            } else if (key_is(k, klen, "hum")) {
                if (!read_num_field(&c, &m->hum, &m->has_hum)) return 0;
            } else if (key_is(k, klen, "mm")) {
                if (!read_num_field(&c, &m->mm, &m->has_mm)) return 0;
            } else if (key_is(k, klen, "mg")) {
                if (!read_num_field(&c, &m->mg, &m->has_mg)) return 0;
            } else if (key_is(k, klen, "time") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_time = vhal__json_unescape(s, slen, m->time, sizeof m->time) > 0;
            } else if (key_is(k, klen, "steps")) {
                if (!read_num_field(&c, &m->steps, &m->has_steps)) return 0;
            } else if (key_is(k, klen, "sw")) {
                if (!read_num_field(&c, &m->sw, &m->has_sw)) return 0;
            } else if (klen == 2 && k[0] == 'a' && k[1] >= '0' && k[1] <= '3') {    /* P2b: a0..a3 */
                if (!read_num_field(&c, &m->a[k[1] - '0'], &m->has_a[k[1] - '0'])) return 0;
            } else if (klen == 3 && k[0] == 'c' && k[1] == 'h' && k[2] >= '0' && k[2] <= '7') {   /* P4.0: ch0..ch7 */
                if (!read_num_field(&c, &m->sch[k[2] - '0'], &m->has_sch[k[2] - '0'])) return 0;
            } else if (key_is(k, klen, "bus_mv")) {
                if (!read_num_field(&c, &m->bus, &m->has_bus)) return 0;
            } else if (key_is(k, klen, "current_ma")) {
                if (!read_num_field(&c, &m->cur, &m->has_cur)) return 0;
            } else if (key_is(k, klen, "press")) {
                if (!read_num_field(&c, &m->press, &m->has_press)) return 0;
            } else if (key_is(k, klen, "lux")) {
                if (!read_num_field(&c, &m->lux, &m->has_lux)) return 0;
            } else if (key_is(k, klen, "x")) {
                if (!read_num_field(&c, &m->jx, &m->has_jx)) return 0;
            } else if (key_is(k, klen, "y")) {
                if (!read_num_field(&c, &m->jy, &m->has_jy)) return 0;
            } else if (key_is(k, klen, "key") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_key = vhal__json_unescape(s, slen, m->key, sizeof m->key) == 1;
            } else if (key_is(k, klen, "pin") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_pin = vhal__json_unescape(s, slen, m->pin, sizeof m->pin) > 0;
            } else if (key_is(k, klen, "port") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_port = vhal__json_unescape(s, slen, m->port, sizeof m->port) > 0;
            } else if (key_is(k, klen, "port")) {                                  /* G4b: cổng TCP/UDP (số) */
                if (!read_num_field(&c, &m->portn, &m->has_portn)) return 0;
            } else if ((key_is(k, klen, "ip") || key_is(k, klen, "gw") || key_is(k, klen, "mask") || key_is(k, klen, "dns")
                        || key_is(k, klen, "ev") || key_is(k, klen, "msg")) && c.p < c.end && *c.p == '"') {
                char *dst;
                size_t cap;
                int *has;
                if (key_is(k, klen, "ip")) { dst = m->ip; cap = sizeof m->ip; has = &m->has_ip; }
                else if (key_is(k, klen, "gw")) { dst = m->gw; cap = sizeof m->gw; has = &m->has_gw; }
                else if (key_is(k, klen, "mask")) { dst = m->mask; cap = sizeof m->mask; has = &m->has_mask; }
                else if (key_is(k, klen, "dns")) { dst = m->dns; cap = sizeof m->dns; has = &m->has_dns; }
                else if (key_is(k, klen, "ev")) { dst = m->ev; cap = sizeof m->ev; has = &m->has_ev; }
                else { dst = m->msgtxt; cap = sizeof m->msgtxt; has = &m->has_msg; }
                if (!scan_string(&c, &s, &slen)) return 0;
                *has = vhal__json_unescape(s, slen, dst, cap) > 0;
            } else if (key_is(k, klen, "sock")) {
                if (!read_num_field(&c, &m->sock, &m->has_sock)) return 0;
            } else if (key_is(k, klen, "new")) {
                if (!read_num_field(&c, &m->newsock, &m->has_new)) return 0;
            } else if (key_is(k, klen, "reason")) {
                if (!read_num_field(&c, &m->reason, &m->has_reason)) return 0;
            } else if (key_is(k, klen, "channel")) {
                if (!read_num_field(&c, &m->channel, &m->has_channel)) return 0;
            } else if (key_is(k, klen, "addr")) {
                if (!read_num_field(&c, &m->addr, &m->has_addr)) return 0;
            } else if (key_is(k, klen, "rd")) {
                if (!read_num_field(&c, &m->rd, &m->has_rd)) return 0;
            } else if (key_is(k, klen, "dlc")) {
                if (!read_num_field(&c, &m->dlc, &m->has_dlc)) return 0;
            } else if (key_is(k, klen, "ack")) {
                if (!read_bool_field(&c, &m->ack, &m->has_ack)) return 0;
            } else if (key_is(k, klen, "ext")) {
                if (!read_bool_field(&c, &m->ext, &m->has_ext)) return 0;
            } else if (key_is(k, klen, "rtr")) {
                if (!read_bool_field(&c, &m->rtr, &m->has_rtr)) return 0;
            } else if (key_is(k, klen, "src") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_src = vhal__json_unescape(s, slen, m->src, sizeof m->src) > 0;
            } else if (key_is(k, klen, "dst") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_dst = vhal__json_unescape(s, slen, m->dst, sizeof m->dst) > 0;
            } else if (key_is(k, klen, "ok")) {
                if (!read_bool_field(&c, &m->ok, &m->has_ok)) return 0;
            } else if (key_is(k, klen, "rssi")) {
                if (!read_num_field(&c, &m->rssi, &m->has_rssi)) return 0;
            } else if (key_is(k, klen, "what") && c.p < c.end && *c.p == '"') {
                if (!scan_string(&c, &s, &slen)) return 0;
                m->has_what = vhal__json_unescape(s, slen, m->what, sizeof m->what) > 0;
            } else if ((key_is(k, klen, "hex") || key_is(k, klen, "wr")) && c.p < c.end && *c.p == '"') {
                size_t i;
                if (!scan_string(&c, &s, &slen)) return 0;
                if (slen % 2 || slen / 2 > sizeof m->text) return 0;
                for (i = 0; i < slen / 2; i++) {          /* byte thô của UART (G2) vào m->text */
                    int hi = s[2 * i], lo = s[2 * i + 1];
                    hi = hi >= 'a' ? hi - 'a' + 10 : hi >= 'A' ? hi - 'A' + 10 : hi - '0';
                    lo = lo >= 'a' ? lo - 'a' + 10 : lo >= 'A' ? lo - 'A' + 10 : lo - '0';
                    if (hi < 0 || hi > 15 || lo < 0 || lo > 15) return 0;
                    m->text[i] = (char)(hi * 16 + lo);
                }
                m->text_len = slen / 2;
                m->has_hex = 1;
            } else {
                if (!skip_value(&c)) return 0;
            }

            skip_ws(&c);
            if (c.p < c.end && *c.p == ',') {
                c.p++;
                continue;
            }
            if (c.p < c.end && *c.p == '}') {
                c.p++;
                break;
            }
            return 0;
        }
    }
    skip_ws(&c);
    m->bad = c.bad;
    return c.p == c.end;    /* rác phía sau object -> bỏ cả dòng */
}

size_t vhal__uart_rx_push(const uint8_t *data, size_t len)
{
    size_t i, pushed = 0;
    lock_init_once();
    LOCK();
    for (i = 0; i < len && g_rx_count < VHAL_UART_RX_SIZE; i++) {
        g_rx_buf[(g_rx_head + g_rx_count) % VHAL_UART_RX_SIZE] = data[i];
        g_rx_count++;
        pushed++;
    }
    UNLOCK();
    return pushed;   /* buffer đầy -> byte mới bị bỏ (giống UART thật bị overrun) */
}

/* ======================================================================= */
/* G2 (PROJECT_SPEC 24.3): dây giữa board                                   */
/* VHAL_LINKS="PA9:9,PA10:10" (tên:mã chân của chân tín hiệu có dây sang board khác);                   */
/* VHAL_LINK_UARTS="USART1:PA9:PA10;UART2:GPIO17:GPIO16" (UART có dây + chân TX:RX).                      */
/* Firmware -> bridge: pin / uart_cfg / link_tx. Bridge -> firmware: pin / link_rx.                       */
/* ======================================================================= */
#define VHAL_LNK_MAX    32
#define VHAL_LUART_MAX  6
#define VHAL_LUART_RX   1024

typedef struct { char name[12]; int id; int dir; int val; int ext; } lnk_pin_t;   /* dir -1 chưa, 0 vào, 1 ra */
typedef struct { char port[12], tx[12], rx[12]; uint8_t buf[VHAL_LUART_RX]; size_t head, count; } luart_t;
static lnk_pin_t g_lnk[VHAL_LNK_MAX];
static int       g_nlnk;
static luart_t   g_luart[VHAL_LUART_MAX];
static int       g_nluart;

static void g3_init(void);

static void links_init(void)
{
    const char *e = getenv("VHAL_LINKS");
    char buf[512];
    char *tok;
    g_nlnk = 0;
    g_nluart = 0;
    if (e != NULL && strlen(e) < sizeof buf) {
        strcpy(buf, e);
        for (tok = strtok(buf, ","); tok && g_nlnk < VHAL_LNK_MAX; tok = strtok(NULL, ","))  /* chỉ gọi lúc khởi động, 1 luồng */ {
            char *c = strchr(tok, ':');
            if (c == NULL || (size_t)(c - tok) >= sizeof g_lnk[0].name) continue;
            *c = '\0';
            strcpy(g_lnk[g_nlnk].name, tok);
            g_lnk[g_nlnk].id = atoi(c + 1);
            g_lnk[g_nlnk].dir = -1;
            g_lnk[g_nlnk].val = -1;
            g_lnk[g_nlnk].ext = -1;
            g_nlnk++;
        }
    }
    e = getenv("VHAL_LINK_UARTS");
    if (e != NULL && strlen(e) < sizeof buf) {
        strcpy(buf, e);
        for (tok = strtok(buf, ";"); tok && g_nluart < VHAL_LUART_MAX; tok = strtok(NULL, ";")) {
            luart_t *u = &g_luart[g_nluart];
            char *a = strchr(tok, ':'), *b = a ? strchr(a + 1, ':') : NULL;
            if (b == NULL) continue;
            *a = '\0';
            *b = '\0';
            if (strlen(tok) >= sizeof u->port || strlen(a + 1) >= sizeof u->tx || strlen(b + 1) >= sizeof u->rx) continue;
            memset(u, 0, sizeof *u);
            strcpy(u->port, tok);
            strcpy(u->tx, a + 1);
            strcpy(u->rx, b + 1);
            g_nluart++;
        }
    }
    g3_init();                                  /* G3: bus I2C / CAN có dây */
}

static lnk_pin_t *lnk_by_id(int id)
{
    int i;
    for (i = 0; i < g_nlnk; i++) if (g_lnk[i].id == id) return &g_lnk[i];
    return NULL;
}

static lnk_pin_t *lnk_by_name(const char *name)
{
    int i;
    for (i = 0; name && i < g_nlnk; i++) if (strcmp(g_lnk[i].name, name) == 0) return &g_lnk[i];
    return NULL;
}

static luart_t *luart_by_port(const char *port)
{
    int i;
    for (i = 0; port && i < g_nluart; i++) if (strcmp(g_luart[i].port, port) == 0) return &g_luart[i];
    return NULL;
}

int vhal_link_pin_known(const char *name) { return lnk_by_name(name) != NULL; }

void vhal_link_pin_state(int id, int is_output, int level)
{
    char buf[128];
    int n, dir = is_output ? 1 : 0, val = is_output ? (level ? 1 : 0) : 0;
    lnk_pin_t *p;
    if (g_nlnk == 0) return;
    lock_init_once();
    OUT_LOCK();
    p = lnk_by_id(id);
    if (p != NULL && (p->dir != dir || p->val != val)) {
        p->dir = dir;
        p->val = val;
        n = snprintf(buf, sizeof buf, "{\"type\":\"pin\",\"pin\":\"%s\",\"dir\":\"%s\",\"val\":%d,\"ts\":%lu}\n",
                     p->name, dir ? "out" : "in", val, ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

int vhal_link_pin_ext(int id, int *level)
{
    int r = 0;
    lnk_pin_t *p;
    if (g_nlnk == 0) return 0;
    lock_init_once();
    LOCK();
    p = lnk_by_id(id);
    if (p != NULL && p->ext >= 0) {
        *level = p->ext;
        r = 1;
    }
    UNLOCK();
    return r;
}

int vhal_link_uart_has(const char *port) { return luart_by_port(port) != NULL; }

/* ---- H2 (29.3): cấu hình đo khi chạy ------------------------------------ */
#define VHAL_CFG_MAX 96
static struct { char key[16]; char val[200]; int changes; } g_cfgseen[VHAL_CFG_MAX];
static int g_ncfgseen;

/* 1 nếu (kind:key) đổi giá trị so với lần phát trước (và ghi nhớ giá trị mới). */
static int cfg_changed(const char *key, const char *val)
{
    int i;
    for (i = 0; i < g_ncfgseen; i++) {
        if (strcmp(g_cfgseen[i].key, key) == 0) {
            if (strcmp(g_cfgseen[i].val, val) == 0) return 0;
            snprintf(g_cfgseen[i].val, sizeof g_cfgseen[i].val, "%s", val);
            /* P3: chân đổi chế độ liên tục (1-Wire / DHT bit-bang bằng pinMode) -> chỉ báo 8 lần đầu, không làm ngập stdout */
            return ++g_cfgseen[i].changes <= 8;
        }
    }
    if (g_ncfgseen < VHAL_CFG_MAX) {
        snprintf(g_cfgseen[g_ncfgseen].key, sizeof g_cfgseen[0].key, "%s", key);
        snprintf(g_cfgseen[g_ncfgseen].val, sizeof g_cfgseen[0].val, "%s", val);
        g_ncfgseen++;
    }
    return 1;
}

static void cfg_emit(const char *key, const char *body)
{
    char buf[256];
    int n, changed;
    lock_init_once();
    OUT_LOCK();
    changed = cfg_changed(key, body);
    if (changed) {
        n = snprintf(buf, sizeof buf, "{%s,\"ts\":%lu}\n", body, ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

void vhal_cfg_uart(const char *port, const char *tx, const char *rx, uint32_t baud, const char *frame)
{
    char body[200], key[16];
    if (port == NULL || !*port) return;
    snprintf(body, sizeof body, "\"type\":\"uart_cfg\",\"port\":\"%s\",\"tx\":\"%s\",\"rx\":\"%s\",\"baud\":%lu,"
             "\"frame\":\"%s\"", port, tx ? tx : "", rx ? rx : "", (unsigned long)baud, frame ? frame : "8N1");
    snprintf(key, sizeof key, "u:%s", port);
    cfg_emit(key, body);
}

void vhal_cfg_gpio(const char *pin, const char *mode, const char *pull, const char *edge, const char *af)
{
    char body[200], key[16], e[40] = "", a[40] = "";
    if (pin == NULL || !*pin || mode == NULL) return;
    if (edge) snprintf(e, sizeof e, ",\"edge\":\"%s\"", edge);
    if (af) snprintf(a, sizeof a, ",\"af\":\"%s\"", af);
    snprintf(body, sizeof body, "\"type\":\"gpio_cfg\",\"pin\":\"%s\",\"mode\":\"%s\",\"pull\":\"%s\"%s%s",
             pin, mode, pull ? pull : "none", e, a);
    snprintf(key, sizeof key, "g:%s", pin);
    cfg_emit(key, body);
}

void vhal_cfg_clock(uint32_t sysclk, uint32_t hclk, uint32_t pclk1, uint32_t pclk2)
{
    char body[200];
    snprintf(body, sizeof body, "\"type\":\"clock\",\"sysclk\":%lu,\"hclk\":%lu,\"pclk1\":%lu,\"pclk2\":%lu",
             (unsigned long)sysclk, (unsigned long)hclk, (unsigned long)pclk1, (unsigned long)pclk2);
    cfg_emit("c:", body);
}

void vhal_cfg_pwm(const char *pin, const char *timer, int ch, double hz)
{
    char body[200], key[16], c[24] = "";
    if (pin == NULL || !*pin) return;
    if (ch > 0) snprintf(c, sizeof c, ",\"ch\":%d", ch);
    snprintf(body, sizeof body, "\"type\":\"pwm_cfg\",\"pin\":\"%s\",\"timer\":\"%s\"%s,\"hz\":%.1f",
             pin, timer ? timer : "", c, hz);
    snprintf(key, sizeof key, "p:%s", pin);
    cfg_emit(key, body);
}

int vhal_link_uart_cfg(const char *port, const char *tx, const char *rx, uint32_t baud, const char *frame)
{
    char buf[200];
    int n;
    luart_t *u = luart_by_port(port);
    lock_init_once();
    if (tx != NULL || rx != NULL) {         /* ESP32: chân do code chọn (begin/uart_set_pin) */
        if (!(lnk_by_name(tx) || lnk_by_name(rx))) return 0;
        if (u == NULL) {
            if (g_nluart >= VHAL_LUART_MAX || strlen(port) >= sizeof u->port) return 0;
            u = &g_luart[g_nluart++];
            memset(u, 0, sizeof *u);
            strcpy(u->port, port);
        }
        snprintf(u->tx, sizeof u->tx, "%s", tx ? tx : "");
        snprintf(u->rx, sizeof u->rx, "%s", rx ? rx : "");
    }
    if (u == NULL) {
        vhal_cfg_uart(port, tx, rx, baud, frame);   /* H2: vẫn báo baud, nhưng UART không có dây */
        return 0;
    }
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"uart_cfg\",\"port\":\"%s\",\"tx\":\"%s\",\"rx\":\"%s\",\"baud\":%lu,"
                 "\"frame\":\"%s\",\"ts\":%lu}\n", u->port, u->tx, u->rx, (unsigned long)baud, frame, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
    return 1;
}

void vhal_link_uart_tx(const char *port, const uint8_t *data, size_t len)
{
    static const char hx[] = "0123456789abcdef";
    char buf[700];
    size_t off = 0, i;
    if (data == NULL || len == 0 || luart_by_port(port) == NULL) return;
    lock_init_once();
    OUT_LOCK();
    while (off < len) {
        size_t chunk = len - off > 256 ? 256 : len - off;
        int n = snprintf(buf, sizeof buf, "{\"type\":\"link_tx\",\"port\":\"%s\",\"hex\":\"", port);
        for (i = 0; i < chunk; i++) {
            buf[n++] = hx[data[off + i] >> 4];
            buf[n++] = hx[data[off + i] & 15];
        }
        n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"ts\":%lu}\n", ts_now());
        emit_locked(buf, (size_t)n);
        off += chunk;
    }
    OUT_UNLOCK();
}

int vhal_link_uart_getc(const char *port)
{
    int c = -1;
    luart_t *u;
    lock_init_once();
    LOCK();
    u = luart_by_port(port);
    if (u != NULL && u->count > 0) {
        c = u->buf[u->head];
        u->head = (u->head + 1) % VHAL_LUART_RX;
        u->count--;
    }
    UNLOCK();
    return c;
}

size_t vhal_link_uart_avail(const char *port)
{
    size_t n = 0;
    luart_t *u;
    lock_init_once();
    LOCK();
    u = luart_by_port(port);
    if (u != NULL) n = u->count;
    UNLOCK();
    return n;
}

static void link_rx_push(const char *port, const uint8_t *data, size_t len)
{
    size_t i;
    luart_t *u;
    LOCK();
    u = luart_by_port(port);
    for (i = 0; u != NULL && i < len && u->count < VHAL_LUART_RX; i++) {   /* đầy -> bỏ byte mới (overrun) */
        u->buf[(u->head + u->count) % VHAL_LUART_RX] = data[i];
        u->count++;
    }
    UNLOCK();
}

static void link_pin_set(const char *name, int val)
{
    int id = -1;
    lnk_pin_t *p;
    LOCK();
    p = lnk_by_name(name);
    if (p != NULL && p->ext != val) {
        p->ext = val;
        id = p->id;
    }
    UNLOCK();
    if (id >= 0) vhal__pin_edge(id, val);      /* ngắt EXTI / attachInterrupt như nút */
}

/* ======================================================================= */
/* G3 (PROJECT_SPEC 25.3): bus I2C / CAN giữa board                         */
/* VHAL_LINK_I2C="I2C1:PB9:PB8" (bus:SDA:SCL), VHAL_LINK_CAN="CAN1:PA12:PA11" (port:TX:RX).                 */
/* I2C master: i2c_xfer -> chờ i2c_done (≤ 50 ms giờ thật). Slave: i2c_req -> handler -> i2c_resp.         */
/* CAN: can_cfg / can_tx ra; can_rx / can_err vào -> handler của shim (bộ lọc, FIFO, TEC).                  */
/* ======================================================================= */
#define VHAL_LI2C_MAX   3
#define VHAL_LCAN_MAX   2
#define VHAL_I2C_WAITS  4
#define VHAL_I2C_MAXB   256
#define VHAL_I2C_TIMEOUT_US 50000u

typedef struct { char port[12], sda[12], scl[12]; int from_env; vhal_i2c_slave_fn fn; void *ctx; } li2c_t;
typedef struct { char port[12], tx[12], rx[12]; vhal_can_rx_fn fn; void *ctx; } lcan_t;
typedef struct { long id; int used, done, ack; size_t len; uint8_t data[VHAL_I2C_MAXB]; } i2c_wait_t;
static li2c_t     g_li2c[VHAL_LI2C_MAX];
static int        g_nli2c;
static lcan_t     g_lcan[VHAL_LCAN_MAX];
static int        g_nlcan;
static i2c_wait_t g_i2cw[VHAL_I2C_WAITS];
static long       g_i2c_seq;

/* "A:B:C;D:E:F" -> gọi add(a, b, c) cho từng bộ (chỉ lúc khởi động, một luồng) */
static void env_triples(const char *name, void (*add)(const char *, const char *, const char *))
{
    const char *e = getenv(name);
    char buf[256];
    char *tok;
    if (e == NULL || strlen(e) >= sizeof buf) return;
    strcpy(buf, e);
    for (tok = strtok(buf, ";"); tok; tok = strtok(NULL, ";")) {
        char *a = strchr(tok, ':'), *b = a ? strchr(a + 1, ':') : NULL;
        if (b == NULL) continue;
        *a = '\0';
        *b = '\0';
        if (strlen(tok) < 12 && strlen(a + 1) < 12 && strlen(b + 1) < 12) add(tok, a + 1, b + 1);
    }
}

static void add_i2c(const char *port, const char *sda, const char *scl)
{
    li2c_t *b;
    if (g_nli2c >= VHAL_LI2C_MAX) return;
    b = &g_li2c[g_nli2c++];
    memset(b, 0, sizeof *b);
    strcpy(b->port, port);
    strcpy(b->sda, sda);
    strcpy(b->scl, scl);
    b->from_env = 1;
}

static void add_can(const char *port, const char *tx, const char *rx)
{
    lcan_t *b;
    if (g_nlcan >= VHAL_LCAN_MAX) return;
    b = &g_lcan[g_nlcan++];
    memset(b, 0, sizeof *b);
    strcpy(b->port, port);
    strcpy(b->tx, tx);
    strcpy(b->rx, rx);
}

static void g3_init(void)
{
    g_nli2c = g_nlcan = 0;
    memset(g_i2cw, 0, sizeof g_i2cw);
    env_triples("VHAL_LINK_I2C", add_i2c);
    env_triples("VHAL_LINK_CAN", add_can);
}

static li2c_t *li2c_by_port(const char *port)
{
    int i;
    for (i = 0; port && i < g_nli2c; i++) if (strcmp(g_li2c[i].port, port) == 0) return &g_li2c[i];
    return NULL;
}

static lcan_t *lcan_by_port(const char *port)
{
    int i;
    for (i = 0; port && i < g_nlcan; i++) if (strcmp(g_lcan[i].port, port) == 0) return &g_lcan[i];
    return NULL;
}

static int hex_put(char *dst, const uint8_t *d, size_t n)
{
    static const char hx[] = "0123456789abcdef";
    size_t i;
    for (i = 0; i < n; i++) {
        dst[2 * i] = hx[d[i] >> 4];
        dst[2 * i + 1] = hx[d[i] & 15];
    }
    return (int)(2 * n);
}

int vhal_link_i2c_has(const char *port) { return li2c_by_port(port) != NULL; }

int vhal_link_i2c_cfg(const char *port, const char *sda, const char *scl, uint32_t hz, int addr7)
{
    char buf[256], loc[160];
    int n, a, nl = 0;
    li2c_t *b;
    lock_init_once();
    LOCK();
    b = li2c_by_port(port);
    if (sda != NULL && scl != NULL) {           /* ESP32: chân do code chọn */
        int linked = lnk_by_name(sda) != NULL && lnk_by_name(scl) != NULL;
        if (b == NULL && linked && g_nli2c < VHAL_LI2C_MAX && strlen(port) < sizeof b->port) {
            b = &g_li2c[g_nli2c++];
            memset(b, 0, sizeof *b);
            strcpy(b->port, port);
        }
        if (b != NULL && !linked) {             /* code dùng chân khác chân có dây: bus này không ra ngoài */
            b->port[0] = '\0';
            b->fn = NULL;
            b = NULL;
        }
        if (b != NULL) {
            snprintf(b->sda, sizeof b->sda, "%s", sda);
            snprintf(b->scl, sizeof b->scl, "%s", scl);
        }
    }
    UNLOCK();
    if (b == NULL) return 0;
    loc[0] = '\0';
    for (a = 1; a < 128; a++) {
        if (vhal_wiring_i2c_dev(a) != NULL && nl < 24) {
            size_t L = strlen(loc);
            snprintf(loc + L, sizeof loc - L, "%s%d", nl ? "," : "", a);
            nl++;
        }
    }
    OUT_LOCK();
    if (addr7 >= 0 && addr7 < 128)
        n = snprintf(buf, sizeof buf, "{\"type\":\"i2c_cfg\",\"port\":\"%s\",\"sda\":\"%s\",\"scl\":\"%s\",\"hz\":%lu,"
                     "\"addr\":%d,\"local\":[%s],\"ts\":%lu}\n", b->port, b->sda, b->scl, (unsigned long)hz, addr7, loc, ts_now());
    else
        n = snprintf(buf, sizeof buf, "{\"type\":\"i2c_cfg\",\"port\":\"%s\",\"sda\":\"%s\",\"scl\":\"%s\",\"hz\":%lu,"
                     "\"addr\":null,\"local\":[%s],\"ts\":%lu}\n", b->port, b->sda, b->scl, (unsigned long)hz, loc, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
    return 1;
}

void vhal_link_i2c_slave(const char *port, vhal_i2c_slave_fn fn, void *ctx)
{
    li2c_t *b;
    lock_init_once();
    LOCK();
    b = li2c_by_port(port);
    if (b != NULL) {
        b->fn = fn;
        b->ctx = ctx;
    }
    UNLOCK();
}

/* Giao dịch qua dây: phát i2c_xfer, chờ i2c_done của bridge. */
static int link_i2c_xfer(const char *port, uint8_t addr, const uint8_t *w, size_t wl, uint8_t *r, size_t rl)
{
    char buf[80 + 2 * VHAL_I2C_MAXB];
    i2c_wait_t *wt = NULL;
    long id;
    int i, n, ack = 0, done = 0;
    uint64_t start;
    if (wl > VHAL_I2C_MAXB || rl > VHAL_I2C_MAXB) return -1;
    LOCK();
    for (i = 0; i < VHAL_I2C_WAITS; i++) {
        if (!g_i2cw[i].used) {
            wt = &g_i2cw[i];
            break;
        }
    }
    if (wt == NULL) {
        UNLOCK();
        return -1;
    }
    id = ++g_i2c_seq;
    wt->id = id;
    wt->used = 1;
    wt->done = 0;
    wt->ack = 0;
    wt->len = 0;
    UNLOCK();
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"i2c_xfer\",\"port\":\"%s\",\"id\":%ld,\"addr\":%u,\"wr\":\"", port, id, addr);
    n += hex_put(buf + n, w, wl);
    n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"rd\":%lu,\"ts\":%lu}\n", (unsigned long)rl, ts_now());
    emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
    start = real_micros();
    for (;;) {
        uint64_t el;
        LOCK();
        done = wt->done;
        if (done) {
            ack = wt->ack;
            if (ack && r != NULL) {
                size_t k;
                for (k = 0; k < rl; k++) r[k] = k < wt->len ? wt->data[k] : 0xFFu;
            }
            wt->used = 0;
        }
        UNLOCK();
        if (done) break;
        el = real_micros() - start;
        if (el > VHAL_I2C_TIMEOUT_US) break;
        real_sleep_ms(el < 2000u ? 0u : 1u);
    }
    if (!done) {
        LOCK();
        wt->used = 0;                           /* i2c_done tới muộn sẽ bị bỏ (id không còn chờ) */
        UNLOCK();
    }
    return done && ack ? 0 : -1;
}

int vhal_i2c_bus_xfer(const char *port, int local_ok, uint8_t addr7, const uint8_t *w, size_t wl, uint8_t *r, size_t rl)
{
    if (local_ok && vhal_wiring_i2c_dev(addr7) != NULL) {
        if (rl == 0) return vhal_i2c_write(addr7, w, wl);
        if (wl == 0) return vhal_i2c_read(addr7, r, rl);
        return vhal_i2c_write_read(addr7, w, wl, r, rl);
    }
    if (port != NULL && li2c_by_port(port) != NULL) {
        vhal_api_cost();
        return link_i2c_xfer(port, addr7, w, wl, r, rl);
    }
    if (local_ok) {                              /* không thiết bị, không dây: NACK như trước (giữ chi phí API) */
        if (rl == 0) return vhal_i2c_write(addr7, w, wl);
        return vhal_i2c_read(addr7, r, rl);
    }
    return -1;
}

static void link_i2c_done(long id, int ack, const uint8_t *d, size_t len)
{
    int i;
    LOCK();
    for (i = 0; i < VHAL_I2C_WAITS; i++) {
        i2c_wait_t *wt = &g_i2cw[i];
        if (wt->used && !wt->done && wt->id == id) {
            wt->ack = ack;
            wt->len = len > VHAL_I2C_MAXB ? VHAL_I2C_MAXB : len;
            if (wt->len) memcpy(wt->data, d, wt->len);
            wt->done = 1;
            break;
        }
    }
    UNLOCK();
}

static void link_i2c_req(const char *port, long id, const uint8_t *w, size_t wl, size_t rl)
{
    static uint8_t r[VHAL_I2C_MAXB];
    char buf[96 + 2 * VHAL_I2C_MAXB];
    vhal_i2c_slave_fn fn = NULL;
    void *ctx = NULL;
    li2c_t *b;
    int ack = 0, n;
    if (rl > VHAL_I2C_MAXB) rl = VHAL_I2C_MAXB;
    LOCK();
    b = li2c_by_port(port);
    if (b != NULL) {
        fn = b->fn;
        ctx = b->ctx;
    }
    UNLOCK();
    memset(r, 0xFF, rl);
    if (fn != NULL) ack = fn(w, wl, r, rl, ctx) ? 1 : 0;
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"i2c_resp\",\"port\":\"%s\",\"id\":%ld,\"ack\":%s,\"hex\":\"",
                 port, id, ack ? "true" : "false");
    if (ack) n += hex_put(buf + n, r, rl);
    n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"ts\":%lu}\n", ts_now());
    emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

int vhal_link_can_has(const char *port) { return lcan_by_port(port) != NULL; }

int vhal_link_can_cfg(const char *port, const char *tx, const char *rx, uint32_t bitrate, const char *mode)
{
    char buf[220];
    int n;
    lcan_t *b;
    lock_init_once();
    b = lcan_by_port(port);
    if (b == NULL) return 0;
    if ((tx != NULL && strcmp(tx, b->tx) != 0) || (rx != NULL && strcmp(rx, b->rx) != 0)) {
        char key[32];
        snprintf(key, sizeof key, "can:pins:%s", port);
        vhal_warn_once(key, "%s dung TX=%s RX=%s nhung transceiver CAN noi TX=%s RX=%s (vhal.json): khung khong ra bus",
                       port, tx ? tx : b->tx, rx ? rx : b->rx, b->tx, b->rx);
        return 0;
    }
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"can_cfg\",\"port\":\"%s\",\"tx\":\"%s\",\"rx\":\"%s\",\"bitrate\":%lu,"
                 "\"mode\":\"%s\",\"ts\":%lu}\n", b->port, b->tx, b->rx, (unsigned long)bitrate, mode ? mode : "normal", ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
    return 1;
}

void vhal_link_can_tx(const char *port, uint32_t id, int ext, int rtr, int dlc, const uint8_t *data)
{
    char buf[200];
    int n, k = dlc < 0 ? 0 : dlc > 8 ? 8 : dlc;
    if (lcan_by_port(port) == NULL) return;
    lock_init_once();
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"can_tx\",\"port\":\"%s\",\"id\":%lu,\"ext\":%s,\"rtr\":%s,\"dlc\":%d,\"hex\":\"",
                 port, (unsigned long)id, ext ? "true" : "false", rtr ? "true" : "false", dlc);
    if (!rtr && data != NULL) n += hex_put(buf + n, data, (size_t)k);
    n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"ts\":%lu}\n", ts_now());
    emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

void vhal_link_can_handler(const char *port, vhal_can_rx_fn fn, void *ctx)
{
    lcan_t *b;
    lock_init_once();
    LOCK();
    b = lcan_by_port(port);
    if (b != NULL) {
        b->fn = fn;
        b->ctx = ctx;
    }
    UNLOCK();
}

static void link_can_in(const char *port, const vhal_can_frame_t *f, const char *what)
{
    vhal_can_rx_fn fn = NULL;
    void *ctx = NULL;
    lcan_t *b;
    LOCK();
    b = lcan_by_port(port);
    if (b != NULL) {
        fn = b->fn;
        ctx = b->ctx;
    }
    UNLOCK();
    if (fn != NULL) fn(f, what, ctx);
}

/* ======================================================================= */
/* G4a (PROJECT_SPEC 27.2): ESP-NOW giữa các ESP32                          */
/* MAC station của node: env VHAL_WIFI_MAC. Firmware -> bridge: espnow_cfg / espnow_tx.                    */
/* Bridge -> firmware: espnow_sent / espnow_rx -> handler của shim (shim gọi callback ở "Wi-Fi task").    */
/* ======================================================================= */
static uint8_t             g_wifi_mac[6];
static int                 g_wifi_mac_ok;
static vhal_espnow_rx_fn   g_en_rx;
static vhal_espnow_sent_fn g_en_sent;
static void               *g_en_ctx;
static long                g_en_seq;

int vhal_mac_parse(const char *s, uint8_t mac[6])
{
    unsigned v[6];
    int i;
    if (s == NULL || sscanf(s, "%2x:%2x:%2x:%2x:%2x:%2x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6) return 0;
    for (i = 0; i < 6; i++) mac[i] = (uint8_t)v[i];
    return 1;
}

void vhal_mac_format(const uint8_t mac[6], char out[18])
{
    snprintf(out, 18, "%02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

void vhal_wifi_mac(uint8_t mac[6])
{
    lock_init_once();
    LOCK();
    if (!g_wifi_mac_ok) {
        static const uint8_t def[6] = {0x24, 0x0A, 0xC4, 0x00, 0x00, 0x01};
        if (!vhal_mac_parse(getenv("VHAL_WIFI_MAC"), g_wifi_mac)) memcpy(g_wifi_mac, def, 6);
        g_wifi_mac_ok = 1;
    }
    memcpy(mac, g_wifi_mac, 6);
    UNLOCK();
}

void vhal_espnow_cfg(int on, int channel, const vhal_espnow_peer_t *peers, int npeers, const char *pmk_hash)
{
    char buf[2048], m[18];
    size_t o;
    int i, n;
    uint8_t mac[6];
    vhal_wifi_mac(mac);
    vhal_mac_format(mac, m);
    lock_init_once();
    OUT_LOCK();
    o = (size_t)snprintf(buf, sizeof buf, "{\"type\":\"espnow_cfg\",\"mac\":\"%s\",\"on\":%s,\"channel\":%d,\"peers\":[",
                         m, on ? "true" : "false", channel);
    for (i = 0; i < npeers && o < sizeof buf - 128; i++) {
        char pm[18];
        vhal_mac_format(peers[i].mac, pm);
        o += (size_t)snprintf(buf + o, sizeof buf - o, "%s{\"mac\":\"%s\",\"enc\":%s", i ? "," : "", pm,
                              peers[i].enc ? "true" : "false");
        if (peers[i].enc) o += (size_t)snprintf(buf + o, sizeof buf - o, ",\"lmk\":\"%08lx\"", (unsigned long)peers[i].lmk_hash);
        if (peers[i].channel) o += (size_t)snprintf(buf + o, sizeof buf - o, ",\"channel\":%d", peers[i].channel);
        o += (size_t)snprintf(buf + o, sizeof buf - o, "}");
    }
    if (pmk_hash) n = snprintf(buf + o, sizeof buf - o, "],\"pmk\":\"%s\",\"ts\":%lu}\n", pmk_hash, ts_now());
    else n = snprintf(buf + o, sizeof buf - o, "],\"pmk\":null,\"ts\":%lu}\n", ts_now());
    if (n > 0 && o + (size_t)n < sizeof buf) emit_locked(buf, o + (size_t)n);
    OUT_UNLOCK();
}

long vhal_espnow_tx(const uint8_t dst[6], const uint8_t *data, size_t len, int enc)
{
    char buf[700], d[18];
    long id;
    int n;
    if (len > 250) len = 250;
    vhal_mac_format(dst, d);
    lock_init_once();
    OUT_LOCK();
    id = ++g_en_seq;
    n = snprintf(buf, sizeof buf, "{\"type\":\"espnow_tx\",\"id\":%ld,\"dst\":\"%s\",\"hex\":\"", id, d);
    n += hex_put(buf + n, data, len);
    n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"enc\":%s,\"ts\":%lu}\n", enc ? "true" : "false", ts_now());
    emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
    return id;
}

void vhal_espnow_handler(vhal_espnow_rx_fn rx, vhal_espnow_sent_fn sent, void *ctx)
{
    lock_init_once();
    LOCK();
    g_en_rx = rx;
    g_en_sent = sent;
    g_en_ctx = ctx;
    UNLOCK();
}

static void espnow_in(const msg_t *m)
{
    vhal_espnow_rx_fn rx;
    vhal_espnow_sent_fn sent;
    void *ctx;
    LOCK();
    rx = g_en_rx;
    sent = g_en_sent;
    ctx = g_en_ctx;
    UNLOCK();
    if (strcmp(m->type, "espnow_sent") == 0) {
        if (sent && m->has_id) sent(m->id, m->has_ok && m->ok, ctx);
    } else if (rx && m->has_src) {
        uint8_t src[6], dst[6];
        if (!vhal_mac_parse(m->src, src)) return;
        if (!(m->has_dst && vhal_mac_parse(m->dst, dst))) vhal_wifi_mac(dst);
        rx(src, dst, (const uint8_t *)m->text, m->has_hex ? m->text_len : 0, m->has_rssi ? (int)m->rssi : -40, ctx);
    }
}


/* ======================================================================= */
/* G4b (PROJECT_SPEC 28.3): Wi-Fi + socket TCP/UDP qua bridge               */
/* ======================================================================= */
static vhal_net_fn g_net_fn;
static void       *g_net_ctx;

static void json_str(char *out, size_t cap, const char *in)
{
    size_t n = in ? vhal__json_escape(in, strlen(in), out, cap) : 0;
    if (in == NULL || n == VHAL_ESCAPE_ERROR) out[0] = '\0';
}

void vhal_wifi_cfg(const char *mode, const char *ssid, const char *pass_hash, int channel)
{
    char buf[400], es[200];
    int n;
    json_str(es, sizeof es, ssid);
    lock_init_once();
    OUT_LOCK();
    if (ssid == NULL)
        n = snprintf(buf, sizeof buf, "{\"type\":\"wifi_cfg\",\"mode\":\"%s\",\"ts\":%lu}\n", mode, ts_now());
    else
        n = snprintf(buf, sizeof buf, "{\"type\":\"wifi_cfg\",\"mode\":\"%s\",\"ssid\":\"%s\",\"pass\":\"%s\",\"channel\":%d,"
                     "\"ts\":%lu}\n", mode, es, pass_hash ? pass_hash : "", channel, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

static void net_emit(const char *fmt, ...) VHAL_PRINTF_LIKE(1, 2);
static void net_emit(const char *fmt, ...)
{
    char buf[512];
    va_list ap;
    int n;
    va_start(ap, fmt);
    n = vsnprintf(buf, sizeof buf - 32, fmt, ap);
    va_end(ap);
    if (n <= 0 || (size_t)n >= sizeof buf - 32) return;
    n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"ts\":%lu}\n", ts_now());
    lock_init_once();
    OUT_LOCK();
    emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

void vhal_net_open(int sock, const char *proto) { net_emit("{\"type\":\"net_open\",\"sock\":%d,\"proto\":\"%s\"", sock, proto); }

void vhal_net_connect(int sock, const char *host, int port)
{
    char eh[200];
    json_str(eh, sizeof eh, host);
    net_emit("{\"type\":\"net_connect\",\"sock\":%d,\"host\":\"%s\",\"port\":%d", sock, eh, port);
}

void vhal_net_listen(int sock, int port) { net_emit("{\"type\":\"net_listen\",\"sock\":%d,\"port\":%d", sock, port); }
void vhal_net_bind(int sock, int port) { net_emit("{\"type\":\"net_bind\",\"sock\":%d,\"port\":%d", sock, port); }
void vhal_net_close(int sock) { net_emit("{\"type\":\"net_close\",\"sock\":%d", sock); }

static void net_data(int sock, const char *host, int port, const uint8_t *d, size_t len)
{
    char buf[3200], eh[200];
    size_t off = 0;
    json_str(eh, sizeof eh, host);
    lock_init_once();
    do {
        size_t k = len - off > 1460 ? 1460 : len - off;
        int n;
        OUT_LOCK();
        if (host != NULL)
            n = snprintf(buf, sizeof buf, "{\"type\":\"net_sendto\",\"sock\":%d,\"host\":\"%s\",\"port\":%d,\"hex\":\"",
                         sock, eh, port);
        else
            n = snprintf(buf, sizeof buf, "{\"type\":\"net_send\",\"sock\":%d,\"hex\":\"", sock);
        n += hex_put(buf + n, d + off, k);
        n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"ts\":%lu}\n", ts_now());
        emit_locked(buf, (size_t)n);
        OUT_UNLOCK();
        off += k;
    } while (off < len && host == NULL);
}

void vhal_net_send(int sock, const uint8_t *d, size_t len) { if (len) net_data(sock, NULL, 0, d, len); }
void vhal_net_sendto(int sock, const char *host, int port, const uint8_t *d, size_t len)
{
    net_data(sock, host, port, d, len > 1472 ? 1472 : len);
}

void vhal_net_handler(vhal_net_fn fn, void *ctx)
{
    lock_init_once();
    LOCK();
    g_net_fn = fn;
    g_net_ctx = ctx;
    UNLOCK();
}

static void net_in(const msg_t *m)
{
    vhal_net_fn fn;
    void *ctx;
    vhal_net_in_t in;
    LOCK();
    fn = g_net_fn;
    ctx = g_net_ctx;
    UNLOCK();
    if (fn == NULL) return;
    memset(&in, 0, sizeof in);
    in.type = m->type;
    in.state = m->has_state_s ? m->state_s : "";
    in.ip = m->has_ip ? m->ip : "";
    in.gw = m->has_gw ? m->gw : "";
    in.mask = m->has_mask ? m->mask : "";
    in.dns = m->has_dns ? m->dns : "";
    in.ev = m->has_ev ? m->ev : "";
    in.msg = m->has_msg ? m->msgtxt : "";
    in.reason = m->has_reason ? (int)m->reason : 0;
    in.rssi = m->has_rssi ? (int)m->rssi : -55;
    in.channel = m->has_channel ? (int)m->channel : 0;
    in.sock = m->has_sock ? (int)m->sock : -1;
    in.newsock = m->has_new ? (int)m->newsock : -1;
    in.port = m->has_portn ? (int)m->portn : 0;
    in.data = (const uint8_t *)m->text;
    in.len = m->has_hex ? m->text_len : 0;
    fn(&in, ctx);
}

void vhal__process_line(const char *line, size_t len)
{
    msg_t m;
    if (line == NULL || len == 0) return;
    if (!parse_message(line, len, &m)) return;
    lock_init_once();

    if (strcmp(m.type, "btn") == 0) {
        if (m.has_id && m.has_state && m.id >= 0 && m.id < (long)VHAL_BUTTON_COUNT) {
            uint8_t v = m.state ? 1u : 0u;
            uint8_t changed;
            vhal_button_hook_fn hook;
            void *ctx;
            LOCK();
            changed = (uint8_t)(g_btn[m.id] != v);
            g_btn[m.id] = v;
            hook = g_btn_hook;
            ctx = g_btn_hook_ctx;
            UNLOCK();
            if (changed && vhal_wiring()->btn[m.id] >= VHAL_EXT_MCP && vhal_wiring()->btn[m.id] < VHAL_EXT_MCP + 16) {
                vhal_periph_ext_btn((int)m.id, v);   /* P2c (34.4): nút trên chân MCP23017 */
            } else if (changed && hook) {
                hook((uint8_t)m.id, v, ctx);   /* ngoài khóa: hook có thể gọi API vhal */
            }
        }
    } else if (strcmp(m.type, "adc") == 0) {
        if (m.has_ch && m.has_val && m.ch >= 0 && m.ch < (long)VHAL_ADC_COUNT) {
            long v = m.val;
            if (v < 0) v = 0;
            if (v > (long)VHAL_ADC_MAX) v = (long)VHAL_ADC_MAX;
            LOCK();
            g_adc[m.ch] = (uint16_t)v;
            UNLOCK();
        }
    } else if (strcmp(m.type, "uart_rx") == 0) {
        if (m.has_text && m.text_len > 0) {
            vhal__uart_rx_push((const uint8_t *)m.text, m.text_len);
        }
    } else if (strcmp(m.type, "sync") == 0) {
        LOCK();
        g_synced = 1;
        UNLOCK();
    } else if (strcmp(m.type, "temp") == 0) {
        if (m.has_val) {
            long v = m.val;
            if (v < -55000L) v = -55000L;       /* dải đo của LM75 */
            if (v > 125000L) v = 125000L;
            LOCK();
            g_temp_mc = (int32_t)v;
            UNLOCK();
        }
    } else if (strcmp(m.type, "dht") == 0) {
        LOCK();
        if (m.has_temp) g_dht_temp = (int32_t)(m.temp < -40000L ? -40000L : m.temp > 80000L ? 80000L : m.temp);
        if (m.has_hum) g_dht_hum = (int32_t)(m.hum < 0L ? 0L : m.hum > 100000L ? 100000L : m.hum);
        UNLOCK();
    } else if (strcmp(m.type, "distance") == 0) {
        if (m.has_mm) {
            long v = m.mm;
            if (v != 0 && v < 20) v = 20;
            if (v > 4000) v = 4000;
            if (v < 0) v = 0;
            LOCK();
            g_dist_mm = (int32_t)v;
            UNLOCK();
        }
    } else if (strcmp(m.type, "weight") == 0) {
        if (m.has_ch && m.ch >= 0 && m.ch < 2 && m.has_mg) {
            long v = m.mg;
            if (v < -5000000L) v = -5000000L;
            if (v > 50000000L) v = 50000000L;
            LOCK();
            g_weight_mg[m.ch] = (int32_t)v;
            UNLOCK();
        }
    } else if (strcmp(m.type, "encoder") == 0) {        /* F6 (21.3) */
        if (m.has_id && m.has_steps && m.steps != 0 && m.steps >= -100 && m.steps <= 100)
            vhal_periph_encoder((int)m.id, (int32_t)m.steps);
        if (m.has_id && m.has_sw && (m.sw == 0 || m.sw == 1)) vhal_periph_encoder_sw((int)m.id, (int)m.sw);
    } else if (strcmp(m.type, "bme280") == 0) {         /* P2a (32.4): một trường sai -> bỏ cả tin */
        int okb = !m.bad && (m.has_temp || m.has_hum || m.has_press)
                  && (!m.has_temp || (m.temp >= -40000L && m.temp <= 85000L))
                  && (!m.has_hum || (m.hum >= 0 && m.hum <= 100000L))
                  && (!m.has_press || (m.press >= 30000L && m.press <= 110000L));
        if (okb) {
            LOCK();
            if (m.has_temp) g_env[0] = (int32_t)m.temp;
            if (m.has_hum) g_env[1] = (int32_t)m.hum;
            if (m.has_press) g_env[2] = (int32_t)m.press;
            UNLOCK();
        }
    } else if (strcmp(m.type, "ads1115") == 0) {        /* P2b (33.4): một trường sai -> bỏ cả tin */
        int j, any = 0, okv = !m.bad;
        for (j = 0; j < 4; j++) if (m.has_a[j]) { any = 1; if (m.a[j] < -300 || m.a[j] > 6000) okv = 0; }
        if (okv && any) {
            LOCK();
            for (j = 0; j < 4; j++) if (m.has_a[j]) g_meas[j] = (int32_t)m.a[j];
            UNLOCK();
        }
    } else if (strcmp(m.type, "mcp3008") == 0) {        /* P4.0 (42.5): 0..5500 mV, một trường sai -> bỏ cả tin */
        int j, any = 0, okv = !m.bad;
        for (j = 0; j < 8; j++) if (m.has_sch[j]) { any = 1; if (m.sch[j] < 0 || m.sch[j] > 5500) okv = 0; }
        if (okv && any) {
            LOCK();
            for (j = 0; j < 8; j++) if (m.has_sch[j]) g_spi_adc[j] = (int32_t)m.sch[j];
            UNLOCK();
        }
    } else if (strcmp(m.type, "ina219") == 0) {
        int okv = !m.bad && (m.has_bus || m.has_cur)
                  && (!m.has_bus || (m.bus >= 0 && m.bus <= 26000L))
                  && (!m.has_cur || (m.cur >= -3200L && m.cur <= 3200L));
        if (okv) {
            LOCK();
            if (m.has_bus) g_meas[4] = (int32_t)m.bus;
            if (m.has_cur) g_meas[5] = (int32_t)m.cur;
            UNLOCK();
        }
    } else if (strcmp(m.type, "ds18b20") == 0) {        /* P3 (35.3): id < số cảm biến, −55..125 °C; sai -> bỏ */
        const vhal_wiring_t *w = vhal_wiring();
        if (!m.bad && m.has_id && m.has_temp && m.id >= 0 && m.id < (long)w->ow_sensors
            && m.temp >= -55000L && m.temp <= 125000L) {
            LOCK();
            g_ds_temp[m.id] = (int32_t)m.temp;
            UNLOCK();
        }
    } else if (strcmp(m.type, "bh1750") == 0) {
        if (!m.bad && m.has_lux && m.lux >= 0 && m.lux <= 100000L) {
            LOCK();
            g_env[3] = (int32_t)m.lux;
            UNLOCK();
        }
    } else if (strcmp(m.type, "joystick") == 0) {       /* P1 (31.3): trường sai -> bỏ cả tin */
        int okj = !m.bad && m.has_id && m.id >= 0 && m.id < (long)VHAL_JOY_COUNT && (m.has_jx || m.has_jy || m.has_sw)
                  && (!m.has_jx || (m.jx >= 0 && m.jx <= (long)VHAL_ADC_MAX))
                  && (!m.has_jy || (m.jy >= 0 && m.jy <= (long)VHAL_ADC_MAX))
                  && (!m.has_sw || m.sw == 0 || m.sw == 1);
        if (okj) {
            LOCK();
            if (m.has_jx) g_adc[VHAL_ADC_COUNT + 2u * (unsigned)m.id] = (uint16_t)m.jx;
            if (m.has_jy) g_adc[VHAL_ADC_COUNT + 2u * (unsigned)m.id + 1u] = (uint16_t)m.jy;
            UNLOCK();
            if (m.has_sw) vhal_periph_joystick_sw((int)m.id, (int)m.sw);
        }
    } else if (strcmp(m.type, "keypad") == 0) {
        if (m.has_key && m.has_state && (m.state == 0 || m.state == 1))
            vhal_periph_keypad(vd_keypad_index(m.key[0]), (int)m.state);
    } else if (strcmp(m.type, "rtc") == 0) {
        int64_t secs = m.has_time ? vd_time_parse(m.time) : -1;
        if (secs >= 0) {
            LOCK();
            g_rtc_pending = 1;
            g_rtc_secs = secs;
            g_rtc_at = vhal_now_us();          /* đồng hồ ảo: đúng thời điểm nhận (10.2) */
            UNLOCK();
            vhal_rtc_emit(secs);
        }
    } else if (strcmp(m.type, "run") == 0) {
        if (m.has_until && m.until >= 0) {
            vclock_run_until((uint64_t)m.until);
        }
    } else if (strcmp(m.type, "link_rx") == 0) {          /* G2: byte UART từ board khác */
        if (m.has_port && m.has_hex && m.text_len > 0) link_rx_push(m.port, (const uint8_t *)m.text, m.text_len);
    } else if (strcmp(m.type, "pin") == 0) {              /* G2: mức chân do board khác lái qua dây */
        if (m.has_pin && m.has_val && (m.val == 0 || m.val == 1)) link_pin_set(m.pin, (int)m.val);
    } else if (strcmp(m.type, "i2c_done") == 0) {         /* G3: kết quả giao dịch master qua dây */
        if (m.has_id) link_i2c_done(m.id, m.has_ack && m.ack, (const uint8_t *)m.text, m.has_hex ? m.text_len : 0);
    } else if (strcmp(m.type, "i2c_req") == 0) {          /* G3: master ở board khác gọi slave của node này */
        if (m.has_port && m.has_id) link_i2c_req(m.port, m.id, (const uint8_t *)m.text, m.has_hex ? m.text_len : 0,
                                                 m.has_rd && m.rd > 0 ? (size_t)m.rd : 0);
    } else if (strcmp(m.type, "can_rx") == 0) {           /* G3: khung CAN từ bus */
        if (m.has_port && m.has_id && m.id >= 0) {
            vhal_can_frame_t f;
            memset(&f, 0, sizeof f);
            f.id = (uint32_t)m.id & (m.has_ext && m.ext ? 0x1FFFFFFFu : 0x7FFu);
            f.ext = m.has_ext && m.ext;
            f.rtr = m.has_rtr && m.rtr;
            f.dlc = m.has_dlc ? (int)(m.dlc < 0 ? 0 : m.dlc > 8 ? 8 : m.dlc) : (int)(m.text_len > 8 ? 8 : m.text_len);
            if (!f.rtr) memcpy(f.data, m.text, m.text_len > 8 ? 8 : m.text_len);
            link_can_in(m.port, &f, NULL);
        }
    } else if (strcmp(m.type, "can_err") == 0) {
        if (m.has_port && m.has_what) link_can_in(m.port, NULL, m.what);
    } else if (strcmp(m.type, "espnow_rx") == 0 || strcmp(m.type, "espnow_sent") == 0) {   /* G4a */
        espnow_in(&m);
    } else if (strcmp(m.type, "wifi_state") == 0 || strcmp(m.type, "net_event") == 0 || strcmp(m.type, "net_accept") == 0
               || strcmp(m.type, "net_recv") == 0) {                                          /* G4b */
        net_in(&m);
    }
    /* type khác / thiếu -> bỏ qua */
}

/* ======================================================================= */
/* Luồng đọc stdin                                                          */
/* ======================================================================= */

/* Đọc thô từ stdin; trả về số byte, 0 = EOF/lỗi. */
static long read_stdin(char *buf, size_t cap)
{
#ifdef _WIN32
    DWORD got = 0;
    HANDLE h = GetStdHandle(STD_INPUT_HANDLE);
    if (h == NULL || h == INVALID_HANDLE_VALUE) return 0;
    if (!ReadFile(h, buf, (DWORD)cap, &got, NULL)) return 0;   /* pipe đóng */
    return (long)got;
#else
    for (;;) {
        ssize_t n = read(STDIN_FILENO, buf, cap);
        if (n < 0 && errno == EINTR) continue;
        return n > 0 ? (long)n : 0;
    }
#endif
}

static void reader_loop(void *arg)
{
    static char line[VHAL_LINE_MAX];
    static char chunk[1024];
    size_t used = 0;
    int discarding = 0;   /* dòng quá dài: bỏ tới '\n' tiếp theo */
    (void)arg;

    for (;;) {
        long n = read_stdin(chunk, sizeof chunk);
        long i;
        if (n <= 0) break;
        for (i = 0; i < n; i++) {
            char ch = chunk[i];
            if (ch == '\n') {
                if (!discarding) {
                    vhal__process_line(line, used);
                }
                used = 0;
                discarding = 0;
            } else if (!discarding) {
                if (used < sizeof line) {
                    line[used++] = ch;
                } else {
                    discarding = 1;
                    used = 0;
                }
            }
        }
    }
    if (!discarding && used > 0) {
        vhal__process_line(line, used);   /* dòng cuối không có '\n' */
    }
    LOCK();
    g_stdin_eof = 1;
    UNLOCK();
}

static uint32_t sync_timeout_ms(void)
{
    const char *s = getenv("VHAL_SYNC_TIMEOUT_MS");
    if (s != NULL && *s != '\0') {
        char *end;
        unsigned long v = strtoul(s, &end, 10);
        if (*end == '\0' && v <= 60000ul) return (uint32_t)v;
    }
    return VHAL_SYNC_TIMEOUT_DEFAULT_MS;
}

/* ======================================================================= */
/* H1 (PROJECT_SPEC 26.4): dòng tiêu thụ trực tiếp                         */
/* ======================================================================= */
/* VHAL_POWER = "slot:when:idle:on:peak;..." do project.py sinh từ danh mục (bảng `elec`, một nguồn số liệu).
 * when: always | pin_high | pin_low | moving | running | tone | lit. Hook ở các hàm thiết bị (đang giữ OUT_LOCK)
 * chỉ ghi trạng thái; luồng pw_loop tính dòng mỗi 50 ms và phát {"type":"power","ma":{...}} khi đổi, ≤ 5 lần/giây. */
#define PW_MAX       40
#define PW_PEAK_US   200000u      /* đỉnh ngắn lúc servo đổi góc lớn / động cơ khởi động */
#define PW_MOVE_US   400000u      /* servo/stepper coi là "đang chạy" trong khoảng này sau lần đổi cuối */
#define PW_EMIT_US   200000u
enum { PW_ALWAYS, PW_PIN_HIGH, PW_PIN_LOW, PW_MOVING, PW_RUNNING, PW_TONE, PW_LIT };
typedef struct {
    char slot[24];
    int when;
    float idle, on, peak;
    int known, active;            /* pin/tone/running: đang bật */
    float frac;                   /* lit: tỉ lệ đoạn/LED đang sáng */
    long last;                    /* servo: xung cuối (µs) */
    uint64_t until_on, until_peak;
} pw_slot_t;
static pw_slot_t g_pw[PW_MAX];
static int g_pw_n;
static float g_pw_sent[PW_MAX];
static int g_pw_sent_valid;

static pw_slot_t *pw_find(const char *key, int idx)
{
    char name[24];
    int i;
    if (g_pw_n == 0) return NULL;
    if (idx >= 0) snprintf(name, sizeof name, "%s.%d", key, idx);
    else snprintf(name, sizeof name, "%s", key);
    for (i = 0; i < g_pw_n; i++)
        if (strcmp(g_pw[i].slot, name) == 0) return &g_pw[i];
    return NULL;
}

static float pw_now_ma(const pw_slot_t *s, uint64_t t)
{
    switch (s->when) {
    case PW_ALWAYS: return s->on;
    case PW_PIN_HIGH: return (s->known && s->active) ? s->on : s->idle;
    case PW_PIN_LOW: return (s->known && !s->active) ? s->on : s->idle;
    case PW_TONE: return s->active ? s->on : s->idle;
    case PW_RUNNING:
        if (!s->active) return s->idle;
        return t < s->until_peak ? s->peak : s->on;
    case PW_MOVING:
        if (t < s->until_peak) return s->peak;
        return t < s->until_on ? s->on : s->idle;
    case PW_LIT: return s->idle + (s->on - s->idle) * s->frac;
    default: return s->idle;
    }
}

static int pw_popcount(unsigned v)
{
    int n = 0;
    while (v) { n += (int)(v & 1u); v >>= 1; }
    return n;
}

/* ---- hook (gọi khi đang giữ OUT_LOCK) ---- */
static void pw_gpio(unsigned pin, unsigned val)
{
    pw_slot_t *s = pw_find("leds", (int)pin);
    if (s == NULL) return;
    s->known = 1;
    s->active = val ? 1 : 0;
}

static void pw_servo(unsigned id, unsigned long us)
{
    pw_slot_t *s = pw_find("servo", (int)id);
    uint64_t t;
    if (s == NULL) return;
    t = real_micros();
    if (us == 0) {                       /* tắt xung: servo thả lỏng */
        s->until_on = s->until_peak = 0;
    } else {
        if (s->last <= 0 || labs((long)us - s->last) >= 200) s->until_peak = t + PW_PEAK_US;
        s->until_on = t + PW_MOVE_US;
    }
    s->last = (long)us;
}

static void pw_tone(unsigned long hz)
{
    pw_slot_t *s = pw_find("buzzer", -1);
    if (s != NULL) s->active = hz > 0;
}

static void pw_seg7(const uint8_t seg[4], unsigned on)
{
    pw_slot_t *s = pw_find("seg7", -1);
    int k, n = 0;
    if (s == NULL) return;
    for (k = 0; k < 4; k++) n += pw_popcount(seg[k]);
    s->frac = on ? (float)n / 32.0f : 0.0f;
}

static void pw_motor(int id, int dir, int duty, int brake)
{
    pw_slot_t *s = pw_find("motors", id);
    int run = dir != 0 && duty > 0 && !brake;
    if (s == NULL) return;
    if (run && !s->active) s->until_peak = real_micros() + PW_PEAK_US;
    s->active = run;
}

static void pw_stepper(int id)
{
    pw_slot_t *s = pw_find("steppers", id);
    if (s != NULL) s->until_on = real_micros() + PW_MOVE_US;
}

static void pw_sr595(int id, unsigned q)
{
    pw_slot_t *s = pw_find("sr595", id);
    if (s != NULL) s->frac = (float)pw_popcount(q & 0xFFu) / 8.0f;
}

/* Peak-hold: pw_loop lấy mẫu mỗi 50 ms vào g_pw_win (giá trị lớn nhất từ lần phát trước); mỗi lần phát (≤ 5/giây)
 * gửi giá trị cửa sổ đó, nên đỉnh 200 ms của servo / động cơ luôn được báo ít nhất một lần. */
static float g_pw_win[PW_MAX];
static int g_pw_win_valid;

static void pw_sample_locked(uint64_t t)
{
    int i;
    for (i = 0; i < g_pw_n; i++) {
        float v = pw_now_ma(&g_pw[i], t);
        if (!g_pw_win_valid || v > g_pw_win[i]) g_pw_win[i] = v;
    }
    g_pw_win_valid = 1;
}

static void pw_emit_locked(uint64_t t, int force)
{
    char buf[1600];
    size_t o;
    int i, n, changed = !g_pw_sent_valid || force;
    float cur[PW_MAX];
    pw_sample_locked(t);
    for (i = 0; i < g_pw_n; i++) {
        float v = g_pw_win[i];
        cur[i] = (float)((long)(v * 10.0f + 0.5f)) / 10.0f;
        if (!g_pw_sent_valid || cur[i] != g_pw_sent[i]) changed = 1;
    }
    for (i = 0; i < g_pw_n; i++) g_pw_win[i] = pw_now_ma(&g_pw[i], t);     /* cửa sổ mới bắt đầu từ giá trị hiện tại */
    if (!changed) return;
    o = (size_t)snprintf(buf, sizeof buf, "{\"type\":\"power\",\"ma\":{");
    for (i = 0; i < g_pw_n && o < sizeof buf - 64; i++) {
        o += (size_t)snprintf(buf + o, sizeof buf - o, "%s\"%s\":%g", i ? "," : "", g_pw[i].slot, (double)cur[i]);
        g_pw_sent[i] = cur[i];
    }
    n = snprintf(buf + o, sizeof buf - o, "},\"ts\":%lu}\n", ts_now());
    if (n > 0 && o + (size_t)n < sizeof buf) emit_locked(buf, o + (size_t)n);
    g_pw_sent_valid = 1;
}

static void pw_loop(void *arg)
{
    uint64_t last = 0;
    (void)arg;
    for (;;) {
        uint64_t t = real_micros();
        OUT_LOCK();
        if (last == 0 || t - last >= PW_EMIT_US) {
            pw_emit_locked(t, 0);
            last = t;
        } else {
            pw_sample_locked(t);
        }
        OUT_UNLOCK();
        real_sleep_ms(50);
    }
}

static void power_init(void)
{
    const char *env = getenv("VHAL_POWER");
    const char *p;
    g_pw_n = 0;
    g_pw_sent_valid = 0;
    if (env == NULL || *env == '\0') return;
    p = env;
    while (*p && g_pw_n < PW_MAX) {
        char tok[96], when[16];
        size_t len = strcspn(p, ";");
        pw_slot_t *s = &g_pw[g_pw_n];
        if (len > 0 && len < sizeof tok) {
            memcpy(tok, p, len);
            tok[len] = '\0';
            memset(s, 0, sizeof *s);
            if (sscanf(tok, "%23[^:]:%15[^:]:%f:%f:%f", s->slot, when, &s->idle, &s->on, &s->peak) == 5) {
                s->when = strcmp(when, "pin_high") == 0 ? PW_PIN_HIGH : strcmp(when, "pin_low") == 0 ? PW_PIN_LOW
                        : strcmp(when, "moving") == 0 ? PW_MOVING : strcmp(when, "running") == 0 ? PW_RUNNING
                        : strcmp(when, "tone") == 0 ? PW_TONE : strcmp(when, "lit") == 0 ? PW_LIT : PW_ALWAYS;
                g_pw_n++;
            }
        }
        p += len;
        if (*p == ';') p++;
    }
    if (g_pw_n > 0) thread_start_ex(pw_loop, NULL, 0, 0);
}

void vhal_init(void)
{
    static const char ready[] = "{\"type\":\"ready\",\"ts\":0}\n";
    static const char ready_virtual[] = "{\"type\":\"ready\",\"ts\":0,\"clock\":\"virtual\"}\n";
    const char *clock_env = getenv("VHAL_CLOCK");
    uint32_t timeout;
    uint64_t start;
    if (g_initialized) return;
    g_initialized = 1;

    lock_init_once();
    if (clock_env != NULL && strcmp(clock_env, "virtual") == 0) {
        g_vclock = 1;               /* thời gian đứng ở 0 tới khi bridge gửi "run" */
        t_vslot = vslot_alloc();    /* luồng chính */
        if (t_vslot != NULL) {
            VLOCK();
            vslot_bind_cpu(t_vslot);
            /* Bộ phá kẹt bỏ qua luồng chính tới hết vhal_init: vòng chờ sync (giờ thật, không chạm đồng hồ ảo) tiêu
             * CPU; nếu "run" tới sớm, bộ phá kẹt nhầm là vòng lặp chờ và đẩy giờ ảo tới mốc trước khi code người dùng
             * chạy dòng nào (check_devices đồng hồ ảo chập chờn ~8 %, sửa 2026-11-26). */
            t_vslot->stall_ok = 0;
            VUNLOCK();
        }
        thread_start_ex(stall_monitor, NULL, 0, 0);
    }
#ifdef _WIN32
    _setmode(1 /* stdout */, _O_BINARY);    /* '\n' thuần, không thành "\r\n" */
    {
        /* Sleep(1) mặc định ~15,6 ms: HAL_Delay(1)/delay(1) trong vòng lặp (stepper, quét phím) chậm ~8-15 lần.
         * Xin độ phân giải 1 ms cho riêng tiến trình này (Windows 10 2004+). Nạp động: không thêm -lwinmm.
         * Windows 11 bỏ qua yêu cầu này với tiến trình không có cửa sổ hiển thị (power throttling), nên trước đó
         * tắt throttling cho tiến trình (EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION). Đo 2026-12-01: 2048 × HAL_Delay(1)
         * mất 21 s thay vì ~2 s khi thiếu bước này (F6 stepper hết giờ). */
        HMODULE k32 = GetModuleHandleA("kernel32.dll");
        if (k32 != NULL) {
            typedef BOOL (WINAPI *setinfo_fn)(HANDLE, int, LPVOID, DWORD);
            setinfo_fn setinfo = (setinfo_fn)(void (*)(void))GetProcAddress(k32, "SetProcessInformation");
            if (setinfo != NULL) {
                struct { ULONG version, control_mask, state_mask; } pt = { 1u, 0x1u | 0x4u, 0u };
                setinfo(GetCurrentProcess(), 4 /* ProcessPowerThrottling */, &pt, (DWORD)sizeof pt);
            }
        }
        HMODULE mm = LoadLibraryA("winmm.dll");
        if (mm != NULL) {
            typedef unsigned (__stdcall *period_fn)(unsigned);
            period_fn begin = (period_fn)(void (*)(void))GetProcAddress(mm, "timeBeginPeriod");
            if (begin != NULL) begin(1u);
        }
    }
#endif
    setvbuf(stdout, NULL, _IONBF, 0);
    vhal__reset_state();
    links_init();                    /* G2: chân/UART có dây sang board khác (env) */
    time_init();
    OUT_LOCK();
    if (g_vclock) emit_raw_locked(ready_virtual, sizeof ready_virtual - 1);
    else emit_raw_locked(ready, sizeof ready - 1);
    OUT_UNLOCK();
    fflush(stdout);
    power_init();                    /* H1: dòng tiêu thụ trực tiếp (env VHAL_POWER) */
    thread_start_ex(reader_loop, NULL, 0, 0);

    /* Handshake (PROJECT_SPEC 9.4): chờ bridge replay input rồi gửi sync (thời gian thực). */
    timeout = sync_timeout_ms();
    start = real_micros();
    while (timeout > 0 && (real_micros() - start) < (uint64_t)timeout * 1000u) {
        int done;
        LOCK();
        done = g_synced || g_stdin_eof;
        UNLOCK();
        if (done) break;
        real_sleep_ms(1);
    }
    if (g_vclock && t_vslot != NULL) {     /* từ đây là code người dùng: bộ phá kẹt tính CPU từ mốc này */
        VLOCK();
        t_vslot->mon_activity = t_vslot->activity;
        if (!vslot_cpu(t_vslot, &t_vslot->mon_cpu)) t_vslot->mon_cpu = 0;
        t_vslot->spin_streak = 0;
        t_vslot->stall_ok = 1;
        VUNLOCK();
    }
}

/* ======================================================================= */
/* GPIO / PWM / Input                                                       */
/* ======================================================================= */

static void gpio_emit(uint8_t pin, uint8_t val, const char *ep)
{
    char buf[128];
    int n;
    uint8_t v = val ? 1u : 0u;
    vclock_charge(VHAL_VCOST_US);
    if (pin >= VHAL_GPIO_COUNT) return;
    lock_init_once();
    OUT_LOCK();
    if (!((g_gpio_known & (1u << pin)) && g_gpio[pin] == v)) {
        g_gpio[pin] = v;
        g_gpio_known |= (uint8_t)(1u << pin);
        pw_gpio(pin, v);
        n = snprintf(buf, sizeof buf, "{\"type\":\"gpio\",\"pin\":%u,\"val\":%u%s%s%s,\"ts\":%lu}\n",
                     (unsigned)pin, (unsigned)v, ep ? ",\"endpoint\":\"" : "", ep ? ep : "", ep ? "\"" : "", ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

void vhal_gpio_write(uint8_t pin, uint8_t val) { gpio_emit(pin, val, NULL); }
void vhal__gpio_ep(uint8_t pin, uint8_t val, const char *ep) { gpio_emit(pin, val, ep); }   /* P2c: chân mở rộng */

static void pwm_emit(uint8_t pin, uint8_t duty, const char *ep)
{
    char buf[128];
    int n;
    vclock_charge(VHAL_VCOST_US);
    if (pin >= VHAL_PWM_COUNT) return;
    lock_init_once();
    OUT_LOCK();
    if (!((g_pwm_known & (1u << pin)) && g_pwm[pin] == duty)) {
        g_pwm[pin] = duty;
        g_pwm_known |= (uint8_t)(1u << pin);
        n = snprintf(buf, sizeof buf, "{\"type\":\"pwm\",\"pin\":%u,\"duty\":%u%s%s%s,\"ts\":%lu}\n",
                     (unsigned)pin, (unsigned)duty, ep ? ",\"endpoint\":\"" : "", ep ? ep : "", ep ? "\"" : "", ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

void vhal_pwm_write(uint8_t pin, uint8_t duty) { pwm_emit(pin, duty, NULL); }
void vhal__pwm_ep(uint8_t pin, uint8_t duty, const char *ep) { pwm_emit(pin, duty, ep); }

uint8_t vhal_button_read(uint8_t id)
{
    uint8_t v;
    vclock_charge(VHAL_VCOST_US);
    if (id >= VHAL_BUTTON_COUNT) return 0;
    lock_init_once();
    LOCK();
    v = g_btn[id];
    UNLOCK();
    return v;
}

uint16_t vhal_adc_read(uint8_t ch)
{
    uint16_t v;
    vclock_charge(VHAL_VCOST_US);
    if (ch >= VHAL_ADC_SLOTS) return 0;
    lock_init_once();
    LOCK();
    v = g_adc[ch];
    UNLOCK();
    return v;
}

/* ======================================================================= */
/* UART                                                                     */
/* ======================================================================= */

/* M5: firmware gửi ký tự UTF-8 nhiều byte từng byte một (echo HAL_UART_Transmit 1 byte): giữ phần đuôi chưa đủ
 * byte, ghép với lần ghi sau, để mỗi tin uart_tx luôn là UTF-8 hợp lệ (trước đây ra JSON hỏng). */
static unsigned char g_u8pend[4];
static size_t g_u8n;

static size_t utf8_incomplete_tail(const unsigned char *b, size_t n)
{
    size_t i, back;
    for (back = 1; back <= 4 && back <= n; back++) {
        i = n - back;
        if ((b[i] & 0xC0u) != 0x80u) {                    /* byte đầu của ký tự cuối */
            size_t need = b[i] >= 0xF0u ? 4u : b[i] >= 0xE0u ? 3u : b[i] >= 0xC0u ? 2u : 1u;
            return back < need ? back : 0u;
        }
    }
    return 0u;
}

void vhal_uart_write(const uint8_t *data, size_t len)
{
    unsigned char stackbuf[512];
    unsigned char *buf;
    size_t total, keep;
    if (data == NULL || len == 0) return;
    vclock_charge(VHAL_VCOST_US);
    lock_init_once();
    OUT_LOCK();
    tx_flush_locked();
    total = g_u8n + len;
    buf = total <= sizeof stackbuf ? stackbuf : (unsigned char *)malloc(total);
    if (buf == NULL) {
        uart_emit_locked((const char *)data, len);
        OUT_UNLOCK();
        return;
    }
    memcpy(buf, g_u8pend, g_u8n);
    memcpy(buf + g_u8n, data, len);
    keep = utf8_incomplete_tail(buf, total);
    if (total > keep) uart_emit_locked((const char *)buf, total - keep);
    memcpy(g_u8pend, buf + total - keep, keep);
    g_u8n = keep;
    if (buf != stackbuf) free(buf);
    OUT_UNLOCK();
}

void vhal_uart_print(const char *str)
{
    if (str == NULL) return;
    vhal_uart_write((const uint8_t *)str, strlen(str));
}

int vhal_putchar(int c)
{
    lock_init_once();
    OUT_LOCK();
    g_txbuf[g_txlen++] = (char)(unsigned char)c;
    if ((char)c == '\n' || g_txlen >= sizeof g_txbuf) {
        tx_flush_locked();
    }
    OUT_UNLOCK();
    return (unsigned char)c;
}

int vhal_puts(const char *str)
{
    if (str == NULL) return -1;
    lock_init_once();
    OUT_LOCK();                         /* chuỗi + '\n' ra cùng một thông điệp */
    tx_flush_locked();
    {
        size_t n = strlen(str);
        char stackbuf[256];
        char *tmp = n + 1 <= sizeof stackbuf ? stackbuf : (char *)malloc(n + 1);
        if (tmp != NULL) {
            memcpy(tmp, str, n);
            tmp[n] = '\n';
            uart_emit_locked(tmp, n + 1);
            if (tmp != stackbuf) free(tmp);
        }
    }
    OUT_UNLOCK();
    return 1;
}

int vhal_printf(const char *fmt, ...)
{
    char stackbuf[512];
    char *buf = stackbuf;
    va_list ap;
    int n;

    if (fmt == NULL) return -1;
    va_start(ap, fmt);
    n = vsnprintf(stackbuf, sizeof stackbuf, fmt, ap);
    va_end(ap);
    if (n < 0) return n;
    if ((size_t)n >= sizeof stackbuf) {
        buf = (char *)malloc((size_t)n + 1);
        if (buf == NULL) return -1;
        va_start(ap, fmt);
        vsnprintf(buf, (size_t)n + 1, fmt, ap);
        va_end(ap);
    }
    /* Như printf thật: giữ phần cuối chưa có '\n' trong buffer dòng. */
    lock_init_once();
    OUT_LOCK();
    {
        int i;
        for (i = 0; i < n; i++) {
            g_txbuf[g_txlen++] = buf[i];
            if (buf[i] == '\n' || g_txlen >= sizeof g_txbuf) {
                tx_flush_locked();
            }
        }
    }
    OUT_UNLOCK();
    if (buf != stackbuf) free(buf);
    return n;
}

int vhal_uart_available(void)
{
    int n;
    vclock_charge(VHAL_VCOST_US);
    tx_flush();                     /* prompt đang chờ phải hiện trước khi chờ nhập */
    LOCK();
    n = (int)g_rx_count;
    UNLOCK();
    return n;
}

int vhal_uart_read(void)
{
    int c = -1;
    vclock_charge(VHAL_VCOST_US);
    tx_flush();
    LOCK();
    if (g_rx_count > 0) {
        c = g_rx_buf[g_rx_head];
        g_rx_head = (g_rx_head + 1u) % VHAL_UART_RX_SIZE;
        g_rx_count--;
    }
    UNLOCK();
    return c;
}

/* ======================================================================= */
/* OLED                                                                     */
/* ======================================================================= */

/* Font ASCII 5x7 (0x20..0x7E): mỗi ký tự 5 cột, bit0 = hàng trên cùng. */
static const uint8_t k_font5x7[95][5] = {
    {0x00,0x00,0x00,0x00,0x00}, /* ' ' */ {0x00,0x00,0x5F,0x00,0x00}, /* ! */
    {0x00,0x07,0x00,0x07,0x00}, /* " */   {0x14,0x7F,0x14,0x7F,0x14}, /* # */
    {0x24,0x2A,0x7F,0x2A,0x12}, /* $ */   {0x23,0x13,0x08,0x64,0x62}, /* % */
    {0x36,0x49,0x55,0x22,0x50}, /* & */   {0x00,0x05,0x03,0x00,0x00}, /* ' */
    {0x00,0x1C,0x22,0x41,0x00}, /* ( */   {0x00,0x41,0x22,0x1C,0x00}, /* ) */
    {0x14,0x08,0x3E,0x08,0x14}, /* * */   {0x08,0x08,0x3E,0x08,0x08}, /* + */
    {0x00,0x50,0x30,0x00,0x00}, /* , */   {0x08,0x08,0x08,0x08,0x08}, /* - */
    {0x00,0x60,0x60,0x00,0x00}, /* . */   {0x20,0x10,0x08,0x04,0x02}, /* / */
    {0x3E,0x51,0x49,0x45,0x3E}, /* 0 */   {0x00,0x42,0x7F,0x40,0x00}, /* 1 */
    {0x42,0x61,0x51,0x49,0x46}, /* 2 */   {0x21,0x41,0x45,0x4B,0x31}, /* 3 */
    {0x18,0x14,0x12,0x7F,0x10}, /* 4 */   {0x27,0x45,0x45,0x45,0x39}, /* 5 */
    {0x3C,0x4A,0x49,0x49,0x30}, /* 6 */   {0x01,0x71,0x09,0x05,0x03}, /* 7 */
    {0x36,0x49,0x49,0x49,0x36}, /* 8 */   {0x06,0x49,0x49,0x29,0x1E}, /* 9 */
    {0x00,0x36,0x36,0x00,0x00}, /* : */   {0x00,0x56,0x36,0x00,0x00}, /* ; */
    {0x08,0x14,0x22,0x41,0x00}, /* < */   {0x14,0x14,0x14,0x14,0x14}, /* = */
    {0x00,0x41,0x22,0x14,0x08}, /* > */   {0x02,0x01,0x51,0x09,0x06}, /* ? */
    {0x32,0x49,0x79,0x41,0x3E}, /* @ */   {0x7E,0x11,0x11,0x11,0x7E}, /* A */
    {0x7F,0x49,0x49,0x49,0x36}, /* B */   {0x3E,0x41,0x41,0x41,0x22}, /* C */
    {0x7F,0x41,0x41,0x22,0x1C}, /* D */   {0x7F,0x49,0x49,0x49,0x41}, /* E */
    {0x7F,0x09,0x09,0x09,0x01}, /* F */   {0x3E,0x41,0x49,0x49,0x7A}, /* G */
    {0x7F,0x08,0x08,0x08,0x7F}, /* H */   {0x00,0x41,0x7F,0x41,0x00}, /* I */
    {0x20,0x40,0x41,0x3F,0x01}, /* J */   {0x7F,0x08,0x14,0x22,0x41}, /* K */
    {0x7F,0x40,0x40,0x40,0x40}, /* L */   {0x7F,0x02,0x0C,0x02,0x7F}, /* M */
    {0x7F,0x04,0x08,0x10,0x7F}, /* N */   {0x3E,0x41,0x41,0x41,0x3E}, /* O */
    {0x7F,0x09,0x09,0x09,0x06}, /* P */   {0x3E,0x41,0x51,0x21,0x5E}, /* Q */
    {0x7F,0x09,0x19,0x29,0x46}, /* R */   {0x46,0x49,0x49,0x49,0x31}, /* S */
    {0x01,0x01,0x7F,0x01,0x01}, /* T */   {0x3F,0x40,0x40,0x40,0x3F}, /* U */
    {0x1F,0x20,0x40,0x20,0x1F}, /* V */   {0x3F,0x40,0x38,0x40,0x3F}, /* W */
    {0x63,0x14,0x08,0x14,0x63}, /* X */   {0x07,0x08,0x70,0x08,0x07}, /* Y */
    {0x61,0x51,0x49,0x45,0x43}, /* Z */   {0x00,0x7F,0x41,0x41,0x00}, /* [ */
    {0x02,0x04,0x08,0x10,0x20}, /* \ */   {0x00,0x41,0x41,0x7F,0x00}, /* ] */
    {0x04,0x02,0x01,0x02,0x04}, /* ^ */   {0x40,0x40,0x40,0x40,0x40}, /* _ */
    {0x00,0x01,0x02,0x04,0x00}, /* ` */   {0x20,0x54,0x54,0x54,0x78}, /* a */
    {0x7F,0x48,0x44,0x44,0x38}, /* b */   {0x38,0x44,0x44,0x44,0x20}, /* c */
    {0x38,0x44,0x44,0x48,0x7F}, /* d */   {0x38,0x54,0x54,0x54,0x18}, /* e */
    {0x08,0x7E,0x09,0x01,0x02}, /* f */   {0x0C,0x52,0x52,0x52,0x3E}, /* g */
    {0x7F,0x08,0x04,0x04,0x78}, /* h */   {0x00,0x44,0x7D,0x40,0x00}, /* i */
    {0x20,0x40,0x44,0x3D,0x00}, /* j */   {0x7F,0x10,0x28,0x44,0x00}, /* k */
    {0x00,0x41,0x7F,0x40,0x00}, /* l */   {0x7C,0x04,0x18,0x04,0x78}, /* m */
    {0x7C,0x08,0x04,0x04,0x78}, /* n */   {0x38,0x44,0x44,0x44,0x38}, /* o */
    {0x7C,0x14,0x14,0x14,0x08}, /* p */   {0x08,0x14,0x14,0x18,0x7C}, /* q */
    {0x7C,0x08,0x04,0x04,0x08}, /* r */   {0x48,0x54,0x54,0x54,0x20}, /* s */
    {0x04,0x3F,0x44,0x40,0x20}, /* t */   {0x3C,0x40,0x40,0x20,0x7C}, /* u */
    {0x1C,0x20,0x40,0x20,0x1C}, /* v */   {0x3C,0x40,0x30,0x40,0x3C}, /* w */
    {0x44,0x28,0x10,0x28,0x44}, /* x */   {0x0C,0x50,0x50,0x50,0x3C}, /* y */
    {0x44,0x64,0x54,0x4C,0x44}, /* z */   {0x00,0x08,0x36,0x41,0x00}, /* { */
    {0x00,0x00,0x7F,0x00,0x00}, /* | */   {0x00,0x41,0x36,0x08,0x00}, /* } */
    {0x10,0x08,0x08,0x10,0x08}, /* ~ */
};

void vhal_oled_clear(void)
{
    memset(g_fb, 0, sizeof g_fb);
}

static void fb_set(int x, int y, int on)
{
    size_t byte_index;
    uint8_t bit_mask;
    if (x < 0 || y < 0 || x >= (int)VHAL_OLED_WIDTH || y >= (int)VHAL_OLED_HEIGHT) return;
    byte_index = (size_t)y * 16u + ((unsigned)x >> 3);
    bit_mask = (uint8_t)(1u << (7u - ((unsigned)x & 7u)));
    if (on) {
        g_fb[byte_index] |= bit_mask;
    } else {
        g_fb[byte_index] &= (uint8_t)~bit_mask;
    }
}

void vhal_oled_pixel(uint8_t x, uint8_t y, uint8_t on)
{
    fb_set(x, y, on != 0);
}

void vhal_oled_text(uint8_t x, uint8_t y, const char *str)
{
    int cx = x, cy = y;
    if (str == NULL) return;
    for (; *str; str++) {
        unsigned char c = (unsigned char)*str;
        const uint8_t *glyph;
        int col, row;
        if (c == '\n') {
            cx = x;
            cy += 8;
            continue;
        }
        if (c < 0x20u || c > 0x7Eu) c = '?';
        glyph = k_font5x7[c - 0x20u];
        for (col = 0; col < (int)VHAL_FONT_WIDTH; col++) {
            for (row = 0; row < (int)VHAL_FONT_HEIGHT; row++) {
                if (glyph[col] & (1u << row)) {
                    fb_set(cx + col, cy + row, 1);
                }
            }
        }
        cx += (int)VHAL_FONT_ADVANCE;
    }
}

void vhal_meas_read(int32_t out[6])
{
    lock_init_once();
    LOCK();
    memcpy(out, g_meas, sizeof g_meas);
    UNLOCK();
}

void vhal_spi_adc_read(int32_t out[8])
{
    lock_init_once();
    LOCK();
    memcpy(out, g_spi_adc, sizeof g_spi_adc);
    UNLOCK();
}

void vhal_ds18b20_temps(int32_t out[4])
{
    lock_init_once();
    LOCK();
    memcpy(out, g_ds_temp, sizeof g_ds_temp);
    UNLOCK();
}

void vhal_env_read(int32_t out[4])
{
    lock_init_once();
    LOCK();
    memcpy(out, g_env, sizeof g_env);
    UNLOCK();
}

int32_t vhal_temp_read_mc(void)
{
    int32_t v;
    vclock_charge(VHAL_VCOST_US);
    lock_init_once();
    LOCK();
    v = g_temp_mc;
    UNLOCK();
    return v;
}

/* ---- DHT / HC-SR04 / servo / RGB / LCD (PROJECT_SPEC 13.6) ---------------- */

static int32_t read_locked_i32(const int32_t *p)
{
    int32_t v;
    lock_init_once();
    LOCK();
    v = *p;
    UNLOCK();
    return v;
}

int32_t vhal_dht_temp_mc(void)  { return read_locked_i32(&g_dht_temp); }
int32_t vhal_dht_hum_mpct(void) { return read_locked_i32(&g_dht_hum); }
int32_t vhal_distance_mm(void)  { return read_locked_i32(&g_dist_mm); }
int32_t vhal_weight_mg(int ch)  { return ch >= 0 && ch < 2 ? read_locked_i32(&g_weight_mg[ch]) : 0; }

int vhal__rtc_take_pending(int64_t *secs, uint64_t *at_us)
{
    int got;
    lock_init_once();
    LOCK();
    got = g_rtc_pending;
    if (got) {
        *secs = g_rtc_secs;
        *at_us = g_rtc_at;
        g_rtc_pending = 0;
    }
    UNLOCK();
    return got;
}

void vhal_rtc_emit(int64_t secs)
{
    char buf[96], t[20];
    int n;
    vd_time_format(secs, t);
    lock_init_once();
    OUT_LOCK();
    n = snprintf(buf, sizeof buf, "{\"type\":\"rtc\",\"time\":\"%s\",\"ts\":%lu}\n", t, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

static void servo_emit(uint8_t id, uint32_t pulse_us, const char *ep)
{
    static long sent[18] = {-100, -100, -100, -100, -100, -100, -100, -100, -100,
                            -100, -100, -100, -100, -100, -100, -100, -100, -100};
    char buf[128];
    int n;
    if (id >= 18) return;                 /* P2c (34.2): 2 MCU + 16 PCA9685 */
    if (pulse_us > 5000u) pulse_us = 5000u;
    lock_init_once();
    OUT_LOCK();
    /* chỉ gửi khi đổi >= 2 µs (hoặc bật/tắt xung) */
    if ((pulse_us == 0) != (sent[id] == 0) || labs((long)pulse_us - sent[id]) >= 2) {
        sent[id] = (long)pulse_us;
        pw_servo(id, (unsigned long)pulse_us);
        n = snprintf(buf, sizeof buf, "{\"type\":\"servo\",\"id\":%u,\"us\":%lu%s%s%s,\"ts\":%lu}\n",
                     (unsigned)id, (unsigned long)pulse_us, ep ? ",\"endpoint\":\"" : "", ep ? ep : "",
                     ep ? "\"" : "", ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

void vhal_servo_write(uint8_t id, uint32_t pulse_us) { servo_emit(id, pulse_us, NULL); }
void vhal__servo_ep(uint8_t id, uint32_t pulse_us, const char *ep) { servo_emit(id, pulse_us, ep); }

void vhal_rgb_write(uint8_t r, uint8_t g, uint8_t b)
{
    static long sent = -1;
    long cur = ((long)r << 16) | ((long)g << 8) | b;
    char buf[80];
    int n;
    lock_init_once();
    OUT_LOCK();
    if (cur != sent) {
        sent = cur;
        n = snprintf(buf, sizeof buf, "{\"type\":\"rgb\",\"r\":%u,\"g\":%u,\"b\":%u,\"ts\":%lu}\n",
                     (unsigned)r, (unsigned)g, (unsigned)b, ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

/* P3 (35.3/35.4): dải WS2812. LED ngoài n giữ màu cũ (như chip thật); phát đúng count LED khi khung đổi. */
void vhal_ws2812_show(const uint8_t *grb, int n)
{
    static uint8_t cur[VD_WS_MAX * 3], sent[VD_WS_MAX * 3];
    static int sent_valid;
    static char buf[32 + VD_WS_MAX * 7 + 32];
    const vhal_wiring_t *w = vhal_wiring();
    int count = w->ws_count, k;
    if (grb == NULL || n < 0) return;
    if (count <= 0) {
        vhal_warn_once("ws2812_nowire", "WS2812: vhal.json không có dải ws2812 - khung bị bỏ qua");
        return;
    }
    vclock_charge((uint64_t)(n < VD_WS_MAX ? n : VD_WS_MAX) * 30u + 50u);   /* 24 bit × 1,25 µs + chốt */
    lock_init_once();
    OUT_LOCK();
    memcpy(cur, grb, (size_t)(n < count ? n : count) * 3u);
    if (!sent_valid || memcmp(cur, sent, (size_t)count * 3u) != 0) {
        k = snprintf(buf, sizeof buf, "{\"type\":\"ws2812\",\"pixels\":\"");
        vd_ws2812_format(cur, count, buf + k);
        k += count * 7 - 1;
        k += snprintf(buf + k, sizeof buf - (size_t)k, "\",\"ts\":%lu}\n", ts_now());
        emit_locked(buf, (size_t)k);
        memcpy(sent, cur, (size_t)count * 3u);
        sent_valid = 1;
    }
    OUT_UNLOCK();
}

/* P4.0 (42.4/42.5): ảnh MAX7219 phát mỗi lần đổi (không giới hạn, như ws2812 35.3); spi_log gom theo thời
 * gian thực monotonic (≤ 10 tin/giây, ≤ 200 mục/giây, tx/rx cắt ở 64 byte), đợt cuối phát ở lần delay kế. */
#define SPL_MAX 24
#define SPL_BYTES 64
static struct {
    uint8_t sent_rows[4 * 8], sent_inten[4];
    int sent_count;
    struct { unsigned long t; char dev[8], cs[8]; uint8_t tx[SPL_BYTES], rx[SPL_BYTES]; size_t n; int mode, lsb, conflict;
             char dev2[8], cs2[8]; uint32_t hz; } it[SPL_MAX];
    int nit, bus;
    unsigned long dropped, win_items;
    uint64_t last_flush, win_start;      /* real_micros */
} g_spo;

void vhal__max7219_emit(const uint8_t *rows, const uint8_t *intensity, int count)
{
    char buf[64 + 4 * 48];
    int k, n, i;
    if (count < 1 || count > 4) return;
    lock_init_once();
    OUT_LOCK();
    if (count != g_spo.sent_count || memcmp(rows, g_spo.sent_rows, (size_t)count * 8u) != 0
        || memcmp(intensity, g_spo.sent_inten, (size_t)count) != 0) {
        n = snprintf(buf, sizeof buf, "{\"type\":\"max7219\",\"mods\":[");
        for (k = 0; k < count; k++) {
            n += snprintf(buf + n, sizeof buf - (size_t)n, "%s{\"rows\":\"", k ? "," : "");
            for (i = 0; i < 8; i++) n += snprintf(buf + n, sizeof buf - (size_t)n, "%02x", rows[k * 8 + i]);
            n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"intensity\":%u}", (unsigned)intensity[k]);
        }
        n += snprintf(buf + n, sizeof buf - (size_t)n, "],\"ts\":%lu}\n", ts_now());
        emit_locked(buf, (size_t)n);
        memcpy(g_spo.sent_rows, rows, (size_t)count * 8u);
        memcpy(g_spo.sent_inten, intensity, (size_t)count);
        g_spo.sent_count = count;
    }
    OUT_UNLOCK();
}

static int spl_str(char *dst, size_t cap, const char *v)
{
    return v[0] ? snprintf(dst, cap, "\"%s\"", v) : snprintf(dst, cap, "null");
}

static void spl_flush_locked(void)
{
    static char buf[256 + SPL_MAX * (160 + 4 * SPL_BYTES)];
    const vhal_wiring_t *w = vhal_wiring();
    int n, i;
    if (g_spo.nit == 0 && g_spo.dropped == 0) return;
    if (w->spi_name[0] && g_spo.bus == w->spi_bus)
        n = snprintf(buf, sizeof buf, "{\"type\":\"spi_log\",\"bus\":\"%s\",\"items\":[", w->spi_name);
    else n = snprintf(buf, sizeof buf, "{\"type\":\"spi_log\",\"bus\":\"SPI%d\",\"items\":[", g_spo.bus < 0 ? 0 : g_spo.bus);
    for (i = 0; i < g_spo.nit; i++) {
        size_t m = g_spo.it[i].n > SPL_BYTES ? SPL_BYTES : g_spo.it[i].n;
        n += snprintf(buf + n, sizeof buf - (size_t)n, "%s{\"t\":%lu,\"dev\":", i ? "," : "", g_spo.it[i].t);
        n += spl_str(buf + n, sizeof buf - (size_t)n, g_spo.it[i].dev);
        n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"cs\":");
        n += spl_str(buf + n, sizeof buf - (size_t)n, g_spo.it[i].cs);
        n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"tx\":\"");
        n += hex_put(buf + n, g_spo.it[i].tx, m);
        n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"rx\":\"");
        n += hex_put(buf + n, g_spo.it[i].rx, m);
        n += snprintf(buf + n, sizeof buf - (size_t)n, "\",\"mode\":%d,\"hz\":%lu", g_spo.it[i].mode,
                      (unsigned long)g_spo.it[i].hz);
        if (g_spo.it[i].n > SPL_BYTES) n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"len\":%lu", (unsigned long)g_spo.it[i].n);
        if (g_spo.it[i].lsb) n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"lsb\":true");
        if (g_spo.it[i].conflict)
            n += snprintf(buf + n, sizeof buf - (size_t)n, ",\"selected\":[{\"dev\":\"%s\",\"cs\":\"%s\"},{\"dev\":\"%s\",\"cs\":\"%s\"}]",
                          g_spo.it[i].dev, g_spo.it[i].cs, g_spo.it[i].dev2, g_spo.it[i].cs2);
        n += snprintf(buf + n, sizeof buf - (size_t)n, "}");
    }
    n += snprintf(buf + n, sizeof buf - (size_t)n, "],\"dropped\":%lu,\"ts\":%lu}\n", g_spo.dropped, ts_now());
    emit_locked(buf, (size_t)n);
    g_spo.nit = 0;
    g_spo.dropped = 0;
    g_spo.last_flush = real_micros();
}

static void spi_out_flush(int force)
{
    if (g_spo.nit == 0 && g_spo.dropped == 0) return;    /* đọc không khóa: chỉ để thoát nhanh */
    lock_init_once();
    OUT_LOCK();
    if (force || real_micros() - g_spo.last_flush >= 100000u) spl_flush_locked();
    OUT_UNLOCK();
}

void vhal__spi_log(int bus, const char *dev, const char *cs, const char *dev2, const char *cs2,
                   const uint8_t *tx, const uint8_t *rx, size_t n, int mode, int lsb, uint32_t hz)
{
    uint64_t now = real_micros();
    size_t m = n > SPL_BYTES ? SPL_BYTES : n;
    lock_init_once();
    OUT_LOCK();
    if (g_spo.nit && bus != g_spo.bus) spl_flush_locked();
    g_spo.bus = bus;
    if (now - g_spo.win_start >= 1000000u) { g_spo.win_start = now; g_spo.win_items = 0; }
    if (g_spo.win_items >= 200u || g_spo.nit >= SPL_MAX) g_spo.dropped++;
    else {
        int i = g_spo.nit++;
        g_spo.win_items++;
        g_spo.it[i].t = ts_now();
        snprintf(g_spo.it[i].dev, sizeof g_spo.it[i].dev, "%s", dev ? dev : "");
        snprintf(g_spo.it[i].cs, sizeof g_spo.it[i].cs, "%s", cs ? cs : "");
        g_spo.it[i].conflict = dev2 != NULL;
        snprintf(g_spo.it[i].dev2, sizeof g_spo.it[i].dev2, "%s", dev2 ? dev2 : "");
        snprintf(g_spo.it[i].cs2, sizeof g_spo.it[i].cs2, "%s", cs2 ? cs2 : "");
        if (tx) memcpy(g_spo.it[i].tx, tx, m); else memset(g_spo.it[i].tx, 0xFF, m);
        if (rx) memcpy(g_spo.it[i].rx, rx, m); else memset(g_spo.it[i].rx, 0xFF, m);
        g_spo.it[i].n = n;
        g_spo.it[i].mode = mode;
        g_spo.it[i].lsb = lsb;
        g_spo.it[i].hz = hz;
    }
    if (now - g_spo.last_flush >= 100000u) spl_flush_locked();
    OUT_UNLOCK();
}

/* LCD 1602: trạng thái hiển thị (mô hình ở vhal_devices.c); gửi khi đổi. */
void vhal_lcd_emit(const uint8_t rows[2][16], const uint8_t cgram[64], int bl, int on, int cr, int cc, int cm)
{
    vhal_lcd_emit_n(&rows[0][0], 2, 16, cgram, bl, on, cr, cc, cm);
}

/* F5 (20.3): 2×16 hoặc 4×20; LCD 1602 ra đúng từng byte như trước, 2004 có thêm "cols":20. */
void vhal_lcd_emit_n(const uint8_t *rows, int nrows, int ncols, const uint8_t cgram[64], int bl, int on, int cr, int cc, int cm)
{
    static uint8_t sent[4 * 20 + 64 + 6];
    static int sent_valid;
    uint8_t cur[sizeof sent];
    char buf[640];
    int n, i, r;
    size_t o;
    if (nrows == 4) ncols = 20;
    else { nrows = 2; ncols = 16; }
    memset(cur, 0, sizeof cur);
    memcpy(cur, rows, (size_t)(nrows * ncols));
    memcpy(cur + 80, cgram, 64);
    cur[144] = (uint8_t)bl; cur[145] = (uint8_t)on; cur[146] = (uint8_t)cr; cur[147] = (uint8_t)cc; cur[148] = (uint8_t)cm;
    cur[149] = (uint8_t)nrows;
    lock_init_once();
    OUT_LOCK();
    if (!sent_valid || memcmp(cur, sent, sizeof cur) != 0) {
        memcpy(sent, cur, sizeof cur);
        sent_valid = 1;
        o = (size_t)snprintf(buf, sizeof buf, "{\"type\":\"lcd\",\"rows\":[");
        for (r = 0; r < nrows; r++) {
            o += (size_t)snprintf(buf + o, sizeof buf - o, r ? ",\"" : "\"");
            for (i = 0; i < ncols; i++) o += (size_t)snprintf(buf + o, sizeof buf - o, "%02x", rows[r * ncols + i]);
            o += (size_t)snprintf(buf + o, sizeof buf - o, "\"");
        }
        o += (size_t)snprintf(buf + o, sizeof buf - o, nrows == 4 ? "],\"cols\":20,\"cgram\":\"" : "],\"cgram\":\"");
        for (i = 0; i < 64; i++) o += (size_t)snprintf(buf + o, sizeof buf - o, "%02x", cgram[i] & 0x1Fu);
        n = snprintf(buf + o, sizeof buf - o, "\",\"bl\":%d,\"on\":%d,\"cursor\":[%d,%d,%d],\"ts\":%lu}\n",
                     bl ? 1 : 0, on ? 1 : 0, cr, cc, cm, ts_now());
        if (n > 0 && o + (size_t)n < sizeof buf) emit_locked(buf, o + (size_t)n);
    }
    OUT_UNLOCK();
}

/* ---- Buzzer / LED 7 đoạn (PROJECT_SPEC 11.3) ------------------------------ */

void vhal_tone(uint32_t hz)
{
    static uint32_t sent = 0xFFFFFFFFu;
    char buf[80];
    int n;
    vclock_charge(VHAL_VCOST_US);
    if (hz > 20000u) hz = 20000u;
    lock_init_once();
    OUT_LOCK();
    if (hz != sent) {
        sent = hz;
        pw_tone((unsigned long)hz);
        n = snprintf(buf, sizeof buf, "{\"type\":\"tone\",\"freq\":%lu,\"ts\":%lu}\n",
                     (unsigned long)hz, ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

void vhal_seg7_write(const uint8_t seg[4], uint8_t on)
{
    static uint8_t sent[5];
    static int sent_valid;
    char buf[96];
    int n;
    uint8_t cur[5];
    if (seg == NULL) return;
    vclock_charge(VHAL_VCOST_US);
    memcpy(cur, seg, 4);
    cur[4] = on ? 1u : 0u;
    lock_init_once();
    OUT_LOCK();
    if (!sent_valid || memcmp(cur, sent, sizeof cur) != 0) {
        memcpy(sent, cur, sizeof cur);
        sent_valid = 1;
        pw_seg7(cur, cur[4]);
        n = snprintf(buf, sizeof buf,
                     "{\"type\":\"seg7\",\"data\":\"%02x%02x%02x%02x\",\"on\":%u,\"ts\":%lu}\n",
                     cur[0], cur[1], cur[2], cur[3], (unsigned)cur[4], ts_now());
        if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    }
    OUT_UNLOCK();
}

/* ---- F6 (PROJECT_SPEC 21.3): tin ra của motor / stepper / 74HC595 (mô hình gọi khi đổi) ---- */
void vhal_motor_emit(int id, int dir, int duty, int brake)
{
    char buf[120];
    int n;
    lock_init_once();
    OUT_LOCK();
    pw_motor(id, dir, duty, brake);
    n = snprintf(buf, sizeof buf, "{\"type\":\"motor\",\"id\":%d,\"dir\":%d,\"duty\":%d,\"brake\":%s,\"ts\":%lu}\n",
                 id, dir, duty, brake ? "true" : "false", ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

void vhal_stepper_emit(int id, int32_t pos)
{
    char buf[120];
    int n;
    double deg = (double)pos * 360.0 / VD_STEPPER_HALF_STEPS_REV;
    lock_init_once();
    OUT_LOCK();
    pw_stepper(id);
    n = snprintf(buf, sizeof buf, "{\"type\":\"stepper\",\"id\":%d,\"pos\":%ld,\"deg\":%.1f,\"ts\":%lu}\n",
                 id, (long)pos, deg, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

void vhal_sr595_emit(int id, unsigned q)
{
    char buf[80];
    int n;
    lock_init_once();
    OUT_LOCK();
    pw_sr595(id, q);
    n = snprintf(buf, sizeof buf, "{\"type\":\"sr595\",\"id\":%d,\"q\":%u,\"ts\":%lu}\n", id, q & 0xFFu, ts_now());
    if (n > 0 && (size_t)n < sizeof buf) emit_locked(buf, (size_t)n);
    OUT_UNLOCK();
}

/* Nạp nguyên khung row_major_msb (SSD1306 ảo) rồi gửi nếu khác khung trước. */
void vhal_oled_frame(const uint8_t *fb)
{
    if (fb == NULL) return;
    lock_init_once();
    OUT_LOCK();
    memcpy(g_fb, fb, sizeof g_fb);
    OUT_UNLOCK();
    vhal_oled_flush();
}

void vhal_oled_flush(void)
{
    static const char head[] =
        "{\"type\":\"oled\",\"w\":128,\"h\":64,\"layout\":\"row_major_msb\",\"data\":\"";
    static char buf[sizeof head + VHAL_OLED_BYTES * 2u + 48u];
    size_t i, o;
    int n;

    vclock_charge(VHAL_VCOST_US);
    lock_init_once();
    OUT_LOCK();
    if (g_fb_sent_valid && memcmp(g_fb, g_fb_sent, sizeof g_fb) == 0) {
        OUT_UNLOCK();
        return;   /* không đổi -> không tốn băng thông */
    }
    memcpy(buf, head, sizeof head - 1);
    o = sizeof head - 1;
    for (i = 0; i < VHAL_OLED_BYTES; i++) {
        buf[o++] = k_hex[g_fb[i] >> 4];
        buf[o++] = k_hex[g_fb[i] & 0x0Fu];
    }
    n = snprintf(buf + o, sizeof buf - o, "\",\"ts\":%lu}\n", ts_now());
    if (n > 0 && (size_t)n < sizeof buf - o) {
        o += (size_t)n;
        emit_locked(buf, o);
        memcpy(g_fb_sent, g_fb, sizeof g_fb);
        g_fb_sent_valid = 1;
    }
    OUT_UNLOCK();
}
