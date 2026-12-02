/*
 * freertos.c — FreeRTOS + esp_log/esp_err/esp_timer/esp_system giả lập
 * (dùng chung cho board esp32_idf và esp32_arduino).
 *
 * Mỗi task là một luồng thật. Queue/semaphore dùng mutex + chờ vòng 1 ms:
 * đơn giản, đủ chính xác cho tick 10 ms của IDF.
 */
#include "freertos/FreeRTOS.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_system.h"
#include "esp_rom_sys.h"
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---- Task -------------------------------------------------------------- */

struct vhal_task {
    TaskFunction_t fn;
    void *param;
    char name[16];
    UBaseType_t prio;
    volatile int deleted;
    vhal_mutex_t *nmtx;
    uint32_t notify;
};

static _Thread_local struct vhal_task *t_self;

static struct vhal_task *task_new(const char *name, UBaseType_t prio)
{
    struct vhal_task *t = (struct vhal_task *)calloc(1, sizeof *t);
    if (t == NULL) return NULL;
    snprintf(t->name, sizeof t->name, "%s", name ? name : "task");
    t->prio = prio;
    t->nmtx = vhal_mutex_create();
    return t;
}

static struct vhal_task *self_task(void)
{
    if (t_self == NULL) t_self = task_new("main", 1);
    return t_self;
}

static void task_trampoline(void *arg)
{
    struct vhal_task *t = (struct vhal_task *)arg;
    t_self = t;
    t->fn(t->param);
    if (!t->deleted) {
        char key[48];
        snprintf(key, sizeof key, "rtos:return:%s", t->name);
        vhal_warn_once(key, "Task '%s' da return. Tren ESP32 that dieu nay gay abort(): "
                            "ket thuc task bang vTaskDelete(NULL).", t->name);
    }
}

BaseType_t xTaskCreatePinnedToCore(TaskFunction_t fn, const char *name, configSTACK_DEPTH_TYPE stack,
                                   void *param, UBaseType_t prio, TaskHandle_t *created, BaseType_t core)
{
    struct vhal_task *t;
    (void)stack; (void)core;
    if (fn == NULL) return pdFAIL;
    esp32_pins_init();
    t = task_new(name, prio);
    if (t == NULL) return pdFAIL;
    t->fn = fn;
    t->param = param;
    if (created) *created = t;
    if (vhal_thread_start(task_trampoline, t) != 0) return pdFAIL;
    return pdPASS;
}

BaseType_t xTaskCreate(TaskFunction_t fn, const char *name, configSTACK_DEPTH_TYPE stack,
                       void *param, UBaseType_t prio, TaskHandle_t *created)
{
    return xTaskCreatePinnedToCore(fn, name, stack, param, prio, created, tskNO_AFFINITY);
}

static void check_deleted(void)
{
    if (t_self != NULL && t_self->deleted) vhal_thread_exit();
}

void vTaskDelete(TaskHandle_t task)
{
    if (task == NULL || task == t_self) {
        if (t_self == NULL || strcmp(self_task()->name, "main") == 0) {
            /* app_main / loop chính: không thoát tiến trình, chỉ ngủ mãi */
            for (;;) vhal_sleep_ms(1000);
        }
        t_self->deleted = 1;
        vhal_thread_exit();
    }
    task->deleted = 1;   /* task khác dừng ở lần gọi vTaskDelay/chờ queue kế tiếp */
}

void vTaskDelay(TickType_t ticks)
{
    check_deleted();
    vhal_delay_ms(pdTICKS_TO_MS(ticks));
    check_deleted();
}

TickType_t xTaskGetTickCount(void)        { vhal_warn_flush(); return (TickType_t)(vhal_micros64() / 1000u / portTICK_PERIOD_MS); }
TickType_t xTaskGetTickCountFromISR(void) { return xTaskGetTickCount(); }

BaseType_t xTaskDelayUntil(TickType_t *prev, TickType_t inc)
{
    TickType_t target, now;
    if (prev == NULL) return pdFALSE;
    target = *prev + inc;
    now = xTaskGetTickCount();
    *prev = target;
    if ((int32_t)(target - now) > 0) {
        vTaskDelay(target - now);
        return pdTRUE;
    }
    check_deleted();
    return pdFALSE;
}

void vTaskDelayUntil(TickType_t *prev, TickType_t inc) { (void)xTaskDelayUntil(prev, inc); }
TaskHandle_t xTaskGetCurrentTaskHandle(void) { return self_task(); }
const char *pcTaskGetName(TaskHandle_t t) { return (t ? t : self_task())->name; }
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t t) { (void)t; return 1024; }
UBaseType_t uxTaskPriorityGet(TaskHandle_t t) { return (t ? t : self_task())->prio; }
void vTaskPrioritySet(TaskHandle_t t, UBaseType_t p) { (t ? t : self_task())->prio = p; }
void vTaskStartScheduler(void) { }
void vhal_rtos_yield(void) { check_deleted(); vhal_sleep_ms(0); }

static uint32_t ticks_to_ms(TickType_t ticks)
{
    return ticks == portMAX_DELAY ? 0xFFFFFFFFu : pdTICKS_TO_MS(ticks);
}

uint32_t ulTaskNotifyTake(BaseType_t clear_on_exit, TickType_t ticks)
{
    struct vhal_task *t = self_task();
    uint32_t start = vhal_millis(), limit = ticks_to_ms(ticks);
    for (;;) {
        uint32_t v;
        vhal_mutex_lock(t->nmtx);
        v = t->notify;
        if (v > 0) {
            t->notify = clear_on_exit ? 0 : v - 1;
            vhal_mutex_unlock(t->nmtx);
            return v;
        }
        vhal_mutex_unlock(t->nmtx);
        check_deleted();
        if (limit != 0xFFFFFFFFu && vhal_millis() - start >= limit) return 0;
        vhal_sleep_ms(1);
    }
}

BaseType_t xTaskNotifyGive(TaskHandle_t t)
{
    if (t == NULL) return pdFAIL;
    vhal_mutex_lock(t->nmtx);
    t->notify++;
    vhal_mutex_unlock(t->nmtx);
    return pdPASS;
}

void vTaskNotifyGiveFromISR(TaskHandle_t t, BaseType_t *woken)
{
    if (woken) *woken = pdFALSE;
    (void)xTaskNotifyGive(t);
}

void vhal_rtos_enter_critical(void) { esp32_isr_lock(); }
void vhal_rtos_exit_critical(void)  { esp32_isr_unlock(); }

/* ---- Queue / Semaphore ------------------------------------------------- */

struct QueueDefinition {
    vhal_mutex_t *m;
    uint8_t *buf;
    UBaseType_t len, item, head, count;
};

QueueHandle_t xQueueCreate(UBaseType_t length, UBaseType_t item_size)
{
    struct QueueDefinition *q;
    if (length == 0) return NULL;
    q = (struct QueueDefinition *)calloc(1, sizeof *q);
    if (q == NULL) return NULL;
    q->len = length;
    q->item = item_size;
    if (item_size > 0) {
        q->buf = (uint8_t *)calloc(length, item_size);
        if (q->buf == NULL) { free(q); return NULL; }
    }
    q->m = vhal_mutex_create();
    return q;
}

SemaphoreHandle_t vhal_semaphore_create(UBaseType_t max_count, UBaseType_t initial)
{
    QueueHandle_t q = xQueueCreate(max_count, 0);
    if (q != NULL) q->count = initial > max_count ? max_count : initial;
    return q;
}

static int q_try_send(QueueHandle_t q, const void *item, BaseType_t pos)
{
    UBaseType_t slot;
    if (q->count >= q->len) {
        if (pos != queueOVERWRITE) return 0;
        q->count = 0;                    /* overwrite: queue độ dài 1 */
    }
    if (pos == queueSEND_TO_FRONT) {
        q->head = (q->head + q->len - 1) % q->len;
        slot = q->head;
    } else {
        slot = (q->head + q->count) % q->len;
    }
    if (q->item > 0 && item != NULL) memcpy(q->buf + (size_t)slot * q->item, item, q->item);
    q->count++;
    return 1;
}

static int q_try_recv(QueueHandle_t q, void *buffer, int peek)
{
    if (q->count == 0) return 0;
    if (q->item > 0 && buffer != NULL) memcpy(buffer, q->buf + (size_t)q->head * q->item, q->item);
    if (!peek) {
        q->head = (q->head + 1) % q->len;
        q->count--;
    }
    return 1;
}

BaseType_t xQueueGenericSend(QueueHandle_t q, const void *item, TickType_t ticks, BaseType_t pos)
{
    uint32_t start = vhal_millis(), limit = ticks_to_ms(ticks);
    if (q == NULL) return pdFAIL;
    for (;;) {
        int ok;
        vhal_mutex_lock(q->m);
        ok = q_try_send(q, item, pos);
        vhal_mutex_unlock(q->m);
        if (ok) return pdPASS;
        check_deleted();
        if (limit != 0xFFFFFFFFu && vhal_millis() - start >= limit) return errQUEUE_FULL;
        vhal_sleep_ms(1);
    }
}

static BaseType_t q_recv(QueueHandle_t q, void *buffer, TickType_t ticks, int peek)
{
    uint32_t start = vhal_millis(), limit = ticks_to_ms(ticks);
    if (q == NULL) return pdFAIL;
    for (;;) {
        int ok;
        vhal_mutex_lock(q->m);
        ok = q_try_recv(q, buffer, peek);
        vhal_mutex_unlock(q->m);
        if (ok) return pdPASS;
        check_deleted();
        if (limit != 0xFFFFFFFFu && vhal_millis() - start >= limit) return errQUEUE_EMPTY;
        vhal_sleep_ms(1);
    }
}

BaseType_t xQueueReceive(QueueHandle_t q, void *buffer, TickType_t ticks) { return q_recv(q, buffer, ticks, 0); }
BaseType_t xQueuePeek(QueueHandle_t q, void *buffer, TickType_t ticks)    { return q_recv(q, buffer, ticks, 1); }

BaseType_t xQueueGenericSendFromISR(QueueHandle_t q, const void *item, BaseType_t *woken, BaseType_t pos)
{
    if (woken) *woken = pdFALSE;
    return xQueueGenericSend(q, item, 0, pos);
}

BaseType_t xQueueReceiveFromISR(QueueHandle_t q, void *buffer, BaseType_t *woken)
{
    if (woken) *woken = pdFALSE;
    return q_recv(q, buffer, 0, 0);
}

UBaseType_t uxQueueMessagesWaiting(QueueHandle_t q)
{
    UBaseType_t n;
    if (q == NULL) return 0;
    vhal_mutex_lock(q->m);
    n = q->count;
    vhal_mutex_unlock(q->m);
    return n;
}

UBaseType_t uxQueueSpacesAvailable(QueueHandle_t q)
{
    return q == NULL ? 0 : q->len - uxQueueMessagesWaiting(q);
}

BaseType_t xQueueReset(QueueHandle_t q)
{
    if (q == NULL) return pdFAIL;
    vhal_mutex_lock(q->m);
    q->head = q->count = 0;
    vhal_mutex_unlock(q->m);
    return pdPASS;
}

void vQueueDelete(QueueHandle_t q)
{
    if (q == NULL) return;
    vhal_mutex_destroy(q->m);
    free(q->buf);
    free(q);
}

/* ---- esp_err / esp_log / esp_timer / esp_system ------------------------ */

const char *esp_err_to_name(esp_err_t code)
{
    switch (code) {
    case ESP_OK: return "ESP_OK";
    case ESP_FAIL: return "ESP_FAIL";
    case ESP_ERR_NO_MEM: return "ESP_ERR_NO_MEM";
    case ESP_ERR_INVALID_ARG: return "ESP_ERR_INVALID_ARG";
    case ESP_ERR_INVALID_STATE: return "ESP_ERR_INVALID_STATE";
    case ESP_ERR_INVALID_SIZE: return "ESP_ERR_INVALID_SIZE";
    case ESP_ERR_NOT_FOUND: return "ESP_ERR_NOT_FOUND";
    case ESP_ERR_NOT_SUPPORTED: return "ESP_ERR_NOT_SUPPORTED";
    case ESP_ERR_TIMEOUT: return "ESP_ERR_TIMEOUT";
    /* G4a (27.2): Wi-Fi / ESP-NOW (giá trị như esp_wifi.h / esp_now.h) */
    case 0x3001: return "ESP_ERR_WIFI_NOT_INIT";
    case 0x3002: return "ESP_ERR_WIFI_NOT_STARTED";
    case 0x3065: return "ESP_ERR_ESPNOW_NOT_INIT";
    case 0x3066: return "ESP_ERR_ESPNOW_ARG";
    case 0x3067: return "ESP_ERR_ESPNOW_NO_MEM";
    case 0x3068: return "ESP_ERR_ESPNOW_FULL";
    case 0x3069: return "ESP_ERR_ESPNOW_NOT_FOUND";
    case 0x306A: return "ESP_ERR_ESPNOW_INTERNAL";
    case 0x306B: return "ESP_ERR_ESPNOW_EXIST";
    case 0x306C: return "ESP_ERR_ESPNOW_IF";
    case 0x306D: return "ESP_ERR_ESPNOW_CHAN";
    default: return "UNKNOWN ERROR";
    }
}

void vhal_esp_error_check_failed(esp_err_t rc, const char *file, int line, const char *function, const char *expression)
{
    vhal_printf("ESP_ERROR_CHECK failed: esp_err_t 0x%x (%s) at %s:%d\nfile: \"%s\" line %d\nfunc: %s\nexpression: %s\n\n"
                "abort() was called\nRebooting...\n",
                (unsigned)rc, esp_err_to_name(rc), file, line, file, line, function, expression);
    vhal_delay_ms(1);
    fflush(stdout);
    exit(3);
}

static esp_log_level_t s_log_default = ESP_LOG_INFO;
static struct { char tag[24]; esp_log_level_t level; } s_log_tags[16];
static int s_log_ntags;

void esp_log_level_set(const char *tag, esp_log_level_t level)
{
    int i;
    if (tag == NULL) return;
    if (strcmp(tag, "*") == 0) { s_log_default = level; return; }
    for (i = 0; i < s_log_ntags; i++) {
        if (strcmp(s_log_tags[i].tag, tag) == 0) { s_log_tags[i].level = level; return; }
    }
    if (s_log_ntags < 16) {
        snprintf(s_log_tags[s_log_ntags].tag, sizeof s_log_tags[0].tag, "%s", tag);
        s_log_tags[s_log_ntags++].level = level;
    }
}

uint32_t esp_log_timestamp(void) { return vhal_millis(); }

void vhal_esp_log(esp_log_level_t level, const char *tag, const char *fmt, ...)
{
    static const char letters[] = "NEWIDV";
    char msg[512], line[600];
    esp_log_level_t limit = s_log_default;
    va_list ap;
    int i, n;
    if (tag == NULL) tag = "";
    for (i = 0; i < s_log_ntags; i++) if (strcmp(s_log_tags[i].tag, tag) == 0) limit = s_log_tags[i].level;
    if (level > limit || level == ESP_LOG_NONE) return;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    n = snprintf(line, sizeof line, "%c (%lu) %s: %s\n", letters[level], (unsigned long)vhal_millis(), tag, msg);
    if (n > 0) vhal_uart_write((const uint8_t *)line, (size_t)(n < (int)sizeof line ? n : (int)sizeof line - 1));
}

int64_t esp_timer_get_time(void) { return (int64_t)vhal_micros64(); }

void esp_rom_delay_us(uint32_t us) { vhal_delay_us(us); }

void esp_restart(void)
{
    vhal_printf("Rebooting...\n");
    vhal_delay_ms(1);
    fflush(stdout);
    exit(0);
}

uint32_t esp_get_free_heap_size(void)         { return 300000u; }
uint32_t esp_get_minimum_free_heap_size(void) { return 280000u; }
