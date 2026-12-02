/*
 * stm32f4_regs.c — Bắt truy cập thanh ghi trực tiếp (GPIOx->ODR/BSRR/IDR/MODER,
 * SysTick->CTRL/LOAD/VAL) của code người dùng (PROJECT_SPEC 11.5).
 *
 * Trang thanh ghi bị khóa (không đọc/ghi được). Mỗi lệnh chạm vào trang gây lỗi trang:
 *   1. handler mở trang, chụp trạng thái "trước", làm tươi IDR / SysTick->VAL,
 *      bật cờ single-step (TF) rồi cho lệnh chạy lại;
 *   2. sau đúng MỘT lệnh, CPU báo single-step: chụp "sau", khóa trang lại,
 *      shim so trước/sau -> biết chính xác lệnh vừa đọc/ghi gì (kể cả 2 lần ghi
 *      BSRR liên tiếp), cập nhật board ảo.
 * Hỗ trợ: Windows x64 (VEH), Linux x86-64 (SIGSEGV/SIGTRAP). Nền tảng khác: thăm dò
 * trang mỗi 1 ms (có thể lỡ các lần ghi rất sát nhau).
 */
#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
/* Header hệ thống TRƯỚC header STM32: macro __I/__O của CMSIS trùng tên tham số
 * trong các header intrinsics mà windows.h kéo vào. */
#if defined(_WIN32) && (defined(__x86_64__) || defined(_M_X64))
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  define NOGDI      /* wingdi.h định nghĩa ERROR, trùng enum ErrorStatus của HAL */
#  define NOMINMAX
#  include <windows.h>
#elif defined(__linux__) && defined(__x86_64__)
#  include <pthread.h>
#  include <signal.h>
#  include <stdint.h>
#  include <sys/mman.h>
#  include <ucontext.h>
#endif
#include <stddef.h>
#include <string.h>

#include "stm32f4xx_hal.h"
#include "vhal_port.h"

void vhal_stm32__before_user_access(vhal_stm32_regs_t *page, size_t off);
void vhal_stm32__after_user_access(const vhal_stm32_regs_t *before, const vhal_stm32_regs_t *after, size_t off);

#define REG_SPAN VHAL_STM32_REG_SPAN

static int s_installed;        /* 0 chưa, 1 bắt từng lệnh, 2 thăm dò */

typedef struct {
    int active;
    size_t off;
    unsigned char before[REG_SPAN];
} trap_state_t;
static _Thread_local trap_state_t t_trap __attribute__((unused));   /* chỉ dùng ở nhánh bắt từng lệnh */

#if defined(_WIN32) && (defined(__x86_64__) || defined(_M_X64))
/* ======================================================================= */
/* Windows x64: Vectored Exception Handler                                  */
/* ======================================================================= */
#  define VHAL_TRAP_NATIVE 1

static CRITICAL_SECTION s_lock;
static void page_protect(int on)
{
    DWORD old;
    VirtualProtect(&vhal_stm32_regs, sizeof vhal_stm32_regs, on ? PAGE_NOACCESS : PAGE_READWRITE, &old);
}
#  define TRAP_LOCK()   EnterCriticalSection(&s_lock)
#  define TRAP_UNLOCK() LeaveCriticalSection(&s_lock)

static LONG CALLBACK vhal_veh(EXCEPTION_POINTERS *e)
{
    DWORD code = e->ExceptionRecord->ExceptionCode;
    if (code == EXCEPTION_ACCESS_VIOLATION && e->ExceptionRecord->NumberParameters >= 2) {
        ULONG_PTR addr = e->ExceptionRecord->ExceptionInformation[1];
        ULONG_PTR base = (ULONG_PTR)&vhal_stm32_regs;
        if (addr < base || addr >= base + sizeof vhal_stm32_regs) return EXCEPTION_CONTINUE_SEARCH;
        TRAP_LOCK();
        page_protect(0);
        t_trap.off = (size_t)(addr - base);
        memcpy(t_trap.before, &vhal_stm32_regs, REG_SPAN);
        vhal_stm32__before_user_access(&vhal_stm32_regs, t_trap.off);
        memcpy(t_trap.before, &vhal_stm32_regs, REG_SPAN);   /* "trước" = sau khi làm tươi */
        t_trap.active = 1;
        e->ContextRecord->EFlags |= 0x100;                    /* TF: dừng sau 1 lệnh */
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    if (code == EXCEPTION_SINGLE_STEP && t_trap.active) {
        static vhal_stm32_regs_t after;
        vhal_stm32_regs_t before;
        size_t off = t_trap.off;
        memcpy(&before, t_trap.before, REG_SPAN);
        memcpy(&after, &vhal_stm32_regs, REG_SPAN);
        t_trap.active = 0;
        page_protect(1);
        e->ContextRecord->EFlags &= ~(DWORD)0x100;
        {
            vhal_stm32_regs_t a = after;
            TRAP_UNLOCK();
            vhal_stm32__after_user_access(&before, &a, off);
        }
        vhal_api_cost();                                     /* mỗi lần chạm thanh ghi = 1 µs ảo */
        return EXCEPTION_CONTINUE_EXECUTION;
    }
    return EXCEPTION_CONTINUE_SEARCH;
}

static int native_install(void)
{
    if (((ULONG_PTR)&vhal_stm32_regs & 4095u) != 0) return 0;  /* trang không riêng: không bẫy được */
    InitializeCriticalSection(&s_lock);
    if (AddVectoredExceptionHandler(1, vhal_veh) == NULL) return 0;
    page_protect(1);
    return 1;
}

#elif defined(__linux__) && defined(__x86_64__)
/* ======================================================================= */
/* Linux x86-64: SIGSEGV + SIGTRAP                                          */
/* ======================================================================= */
#  define VHAL_TRAP_NATIVE 1

static pthread_mutex_t s_lock;
static void page_protect(int on)
{
    mprotect(&vhal_stm32_regs, sizeof vhal_stm32_regs, on ? PROT_NONE : (PROT_READ | PROT_WRITE));
}
#  define TRAP_LOCK()   pthread_mutex_lock(&s_lock)
#  define TRAP_UNLOCK() pthread_mutex_unlock(&s_lock)

static void reset_and_return(int sig)
{
    signal(sig, SIG_DFL);   /* không phải lỗi của trang thanh ghi: để lỗi thật hiện ra */
}

static void on_segv(int sig, siginfo_t *si, void *ctx)
{
    ucontext_t *uc = (ucontext_t *)ctx;
    uintptr_t addr = (uintptr_t)si->si_addr, base = (uintptr_t)&vhal_stm32_regs;
    if (addr < base || addr >= base + sizeof vhal_stm32_regs) {
        reset_and_return(sig);
        return;
    }
    TRAP_LOCK();
    page_protect(0);
    t_trap.off = (size_t)(addr - base);
    vhal_stm32__before_user_access(&vhal_stm32_regs, t_trap.off);
    memcpy(t_trap.before, &vhal_stm32_regs, REG_SPAN);
    t_trap.active = 1;
    uc->uc_mcontext.gregs[REG_EFL] |= 0x100;
}

static void on_trap(int sig, siginfo_t *si, void *ctx)
{
    ucontext_t *uc = (ucontext_t *)ctx;
    vhal_stm32_regs_t before, after;
    size_t off = t_trap.off;
    (void)si;
    if (!t_trap.active) {
        reset_and_return(sig);
        return;
    }
    memcpy(&before, t_trap.before, REG_SPAN);
    memcpy(&after, &vhal_stm32_regs, REG_SPAN);
    t_trap.active = 0;
    page_protect(1);
    uc->uc_mcontext.gregs[REG_EFL] &= ~0x100;
    TRAP_UNLOCK();
    vhal_stm32__after_user_access(&before, &after, off);
    vhal_api_cost();
}

static int native_install(void)
{
    struct sigaction sa;
    pthread_mutexattr_t at;
    if (((uintptr_t)&vhal_stm32_regs & 4095u) != 0) return 0;
    pthread_mutexattr_init(&at);
    pthread_mutexattr_settype(&at, PTHREAD_MUTEX_RECURSIVE);
    pthread_mutex_init(&s_lock, &at);
    memset(&sa, 0, sizeof sa);
    sa.sa_flags = SA_SIGINFO | SA_NODEFER;
    sa.sa_sigaction = on_segv;
    if (sigaction(SIGSEGV, &sa, NULL) != 0) return 0;
    sa.sa_sigaction = on_trap;
    if (sigaction(SIGTRAP, &sa, NULL) != 0) return 0;
    page_protect(1);
    return 1;
}

#else
/* ======================================================================= */
/* Nền tảng khác: không bẫy được từng lệnh -> thăm dò                       */
/* ======================================================================= */
#  define TRAP_LOCK()   ((void)0)
#  define TRAP_UNLOCK() ((void)0)
static void page_protect(int on) { (void)on; }
static int native_install(void) { return 0; }
#endif

/* Chế độ thăm dò: shim ghi trang + s_poll_last trong CÙNG khóa này, nên mọi khác biệt
 * mà bộ thăm dò thấy chắc chắn do người dùng. Thứ tự khóa: s_mtx (shim) -> s_poll_mtx;
 * bộ thăm dò không bao giờ gọi vào shim khi đang giữ s_poll_mtx. */
static vhal_mutex_t *s_poll_mtx;

/* ---- Thăm dò (dự phòng) -------------------------------------------------- */

static unsigned char s_poll_last[REG_SPAN];

static void poll_once(void)
{
    static vhal_stm32_regs_t snap, last;
    size_t off, todo[9];
    int n = 0, i, port;
    vhal_mutex_lock(s_poll_mtx);
    memcpy(&snap, &vhal_stm32_regs, REG_SPAN);
    memcpy(&last, s_poll_last, REG_SPAN);
    for (port = 0; port < 8; port++) {
        off = (size_t)port * sizeof(GPIO_TypeDef);
        if (memcmp(s_poll_last + off, &snap.r.port[port], sizeof(GPIO_TypeDef)) != 0 || snap.r.port[port].BSRR != 0) {
            todo[n++] = off;
            /* coi như đã xử lý: lần ghi tiếp theo của người dùng so với ảnh này */
            memcpy(s_poll_last + off, &snap.r.port[port], sizeof(GPIO_TypeDef));
            if (snap.r.port[port].BSRR != 0) {
                vhal_stm32_regs.r.port[port].BSRR = 0;
                ((GPIO_TypeDef *)(void *)(s_poll_last + off))->BSRR = 0;
            }
        }
    }
    off = offsetof(vhal_stm32_regs_t, r.systick);
    if (memcmp(s_poll_last + off, &snap.r.systick, sizeof(SysTick_Type)) != 0) {
        todo[n++] = off;
        memcpy(s_poll_last + off, &snap.r.systick, sizeof(SysTick_Type));
    }
    vhal_mutex_unlock(s_poll_mtx);

    for (i = 0; i < n; i++) vhal_stm32__after_user_access(&last, &snap, todo[i]);

    vhal_mutex_lock(s_poll_mtx);
    for (port = 0; port <= 8; port++) {               /* làm tươi IDR (+ SysTick) */
        off = port < 8 ? (size_t)port * sizeof(GPIO_TypeDef) : offsetof(vhal_stm32_regs_t, r.systick);
        vhal_stm32__before_user_access(&vhal_stm32_regs, off);
        if (port < 8) ((GPIO_TypeDef *)(void *)(s_poll_last + off))->IDR = vhal_stm32_regs.r.port[port].IDR;
        else memcpy(s_poll_last + off, &vhal_stm32_regs.r.systick, sizeof(SysTick_Type));
    }
    vhal_mutex_unlock(s_poll_mtx);
}

static void poll_fn(void *arg)
{
    (void)arg;
    poll_once();
}

/* ---- API --------------------------------------------------------------- */

/* Shim ghi lên trang (đã khóa): mở - ghi - khóa dưới khóa bẫy. */
void vhal_stm32__regs_write(size_t off, const void *src, size_t len)
{
    if (s_installed == 1) {
        TRAP_LOCK();
        page_protect(0);
        memcpy((unsigned char *)&vhal_stm32_regs + off, src, len);
        page_protect(1);
        TRAP_UNLOCK();
        return;
    }
    if (s_installed == 2) {
        vhal_mutex_lock(s_poll_mtx);
        memcpy((unsigned char *)&vhal_stm32_regs + off, src, len);
        memcpy(s_poll_last + off, src, len);
        vhal_mutex_unlock(s_poll_mtx);
        return;
    }
    memcpy((unsigned char *)&vhal_stm32_regs + off, src, len);
}

int vhal_stm32_regs_install(void)
{
    if (s_installed) return s_installed == 1;
    if (native_install()) {
        s_installed = 1;
        return 1;
    }
    s_poll_mtx = vhal_mutex_create();
    s_installed = 2;
    memcpy(s_poll_last, &vhal_stm32_regs, REG_SPAN);
    {
        /* Thăm dò 1 ms bằng luồng thời gian thực (không tham gia đồng hồ ảo). */
        vhal_ptimer_t *t = vhal_ptimer_create(poll_fn, NULL, 0);
        vhal_ptimer_start(t, 1000u, 1);
    }
    return 0;
}
