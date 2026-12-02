/*
 * FreeRTOS.h — FreeRTOS (bản ESP-IDF) giả lập: mỗi task là một luồng thật.
 * Không có ưu tiên/preemption thật; tick = CONFIG_FREERTOS_HZ (100 Hz như IDF mặc định).
 */
#ifndef VHAL_FREERTOS_H
#define VHAL_FREERTOS_H

#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include "sdkconfig.h"
#include "esp_attr.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef uint32_t TickType_t;
typedef int      BaseType_t;
typedef unsigned UBaseType_t;
typedef uint32_t StackType_t;
typedef uint32_t configSTACK_DEPTH_TYPE;

#define pdFALSE  ((BaseType_t)0)
#define pdTRUE   ((BaseType_t)1)
#define pdFAIL   pdFALSE
#define pdPASS   pdTRUE
#define errQUEUE_EMPTY ((BaseType_t)0)
#define errQUEUE_FULL  ((BaseType_t)0)
#define portMAX_DELAY  ((TickType_t)0xFFFFFFFFUL)

#define configTICK_RATE_HZ     CONFIG_FREERTOS_HZ
#define configMAX_PRIORITIES   25
#define configMINIMAL_STACK_SIZE 768
#define tskIDLE_PRIORITY       ((UBaseType_t)0U)
#define tskNO_AFFINITY         ((BaseType_t)0x7FFFFFFF)
#define portNUM_PROCESSORS     2
#define portTICK_PERIOD_MS     ((TickType_t)(1000 / configTICK_RATE_HZ))
#define portTICK_RATE_MS       portTICK_PERIOD_MS
#define pdMS_TO_TICKS(xTimeInMs) ((TickType_t)(((uint64_t)(xTimeInMs) * (uint64_t)configTICK_RATE_HZ) / 1000U))
#define pdTICKS_TO_MS(xTicks)    ((uint32_t)(((uint64_t)(xTicks) * 1000U) / (uint64_t)configTICK_RATE_HZ))

typedef struct { int vhal_unused; } portMUX_TYPE;
#define portMUX_INITIALIZER_UNLOCKED { 0 }
void vhal_rtos_enter_critical(void);
void vhal_rtos_exit_critical(void);
#define portENTER_CRITICAL(mux)      do { (void)(mux); vhal_rtos_enter_critical(); } while (0)
#define portEXIT_CRITICAL(mux)       do { (void)(mux); vhal_rtos_exit_critical(); } while (0)
#define portENTER_CRITICAL_ISR(mux)  portENTER_CRITICAL(mux)
#define portEXIT_CRITICAL_ISR(mux)   portEXIT_CRITICAL(mux)
#define taskENTER_CRITICAL(mux)      portENTER_CRITICAL(mux)
#define taskEXIT_CRITICAL(mux)       portEXIT_CRITICAL(mux)
#define taskENTER_CRITICAL_ISR(mux)  portENTER_CRITICAL(mux)
#define taskEXIT_CRITICAL_ISR(mux)   portEXIT_CRITICAL(mux)
#define portYIELD_FROM_ISR(x)        ((void)(x))
#define portYIELD()                  vhal_rtos_yield()
#define taskYIELD()                  vhal_rtos_yield()
void vhal_rtos_yield(void);

/* ---- Task -------------------------------------------------------------- */
typedef void (*TaskFunction_t)(void *);
typedef struct vhal_task *TaskHandle_t;

BaseType_t xTaskCreate(TaskFunction_t fn, const char *name, configSTACK_DEPTH_TYPE stack,
                       void *param, UBaseType_t prio, TaskHandle_t *created);
BaseType_t xTaskCreatePinnedToCore(TaskFunction_t fn, const char *name, configSTACK_DEPTH_TYPE stack,
                                   void *param, UBaseType_t prio, TaskHandle_t *created, BaseType_t core);
void vTaskDelete(TaskHandle_t task);
void vTaskDelay(TickType_t ticks);
void vTaskDelayUntil(TickType_t *prev_wake, TickType_t increment);
BaseType_t xTaskDelayUntil(TickType_t *prev_wake, TickType_t increment);
TickType_t xTaskGetTickCount(void);
TickType_t xTaskGetTickCountFromISR(void);
TaskHandle_t xTaskGetCurrentTaskHandle(void);
const char *pcTaskGetName(TaskHandle_t task);
UBaseType_t uxTaskGetStackHighWaterMark(TaskHandle_t task);
UBaseType_t uxTaskPriorityGet(TaskHandle_t task);
void vTaskPrioritySet(TaskHandle_t task, UBaseType_t prio);
void vTaskStartScheduler(void);
uint32_t ulTaskNotifyTake(BaseType_t clear_on_exit, TickType_t ticks);
BaseType_t xTaskNotifyGive(TaskHandle_t task);
void vTaskNotifyGiveFromISR(TaskHandle_t task, BaseType_t *higher_prio_woken);

/* ---- Queue / Semaphore -------------------------------------------------- */
typedef struct QueueDefinition *QueueHandle_t;
typedef QueueHandle_t SemaphoreHandle_t;

#define queueSEND_TO_BACK  ((BaseType_t)0)
#define queueSEND_TO_FRONT ((BaseType_t)1)
#define queueOVERWRITE     ((BaseType_t)2)

QueueHandle_t xQueueCreate(UBaseType_t length, UBaseType_t item_size);
BaseType_t xQueueGenericSend(QueueHandle_t q, const void *item, TickType_t ticks, BaseType_t pos);
BaseType_t xQueueReceive(QueueHandle_t q, void *buffer, TickType_t ticks);
BaseType_t xQueuePeek(QueueHandle_t q, void *buffer, TickType_t ticks);
UBaseType_t uxQueueMessagesWaiting(QueueHandle_t q);
UBaseType_t uxQueueSpacesAvailable(QueueHandle_t q);
BaseType_t xQueueReset(QueueHandle_t q);
void vQueueDelete(QueueHandle_t q);
BaseType_t xQueueGenericSendFromISR(QueueHandle_t q, const void *item, BaseType_t *woken, BaseType_t pos);
BaseType_t xQueueReceiveFromISR(QueueHandle_t q, void *buffer, BaseType_t *woken);
#define xQueueSend(q, item, ticks)          xQueueGenericSend((q), (item), (ticks), queueSEND_TO_BACK)
#define xQueueSendToBack(q, item, ticks)    xQueueGenericSend((q), (item), (ticks), queueSEND_TO_BACK)
#define xQueueSendToFront(q, item, ticks)   xQueueGenericSend((q), (item), (ticks), queueSEND_TO_FRONT)
#define xQueueOverwrite(q, item)            xQueueGenericSend((q), (item), 0, queueOVERWRITE)
#define xQueueSendFromISR(q, item, w)       xQueueGenericSendFromISR((q), (item), (w), queueSEND_TO_BACK)
#define xQueueSendToBackFromISR(q, item, w) xQueueGenericSendFromISR((q), (item), (w), queueSEND_TO_BACK)
#define xQueueOverwriteFromISR(q, item, w)  xQueueGenericSendFromISR((q), (item), (w), queueOVERWRITE)

SemaphoreHandle_t vhal_semaphore_create(UBaseType_t max_count, UBaseType_t initial);
#define xSemaphoreCreateBinary()              vhal_semaphore_create(1, 0)
#define xSemaphoreCreateMutex()               vhal_semaphore_create(1, 1)
#define xSemaphoreCreateCounting(max, init)   vhal_semaphore_create((max), (init))
#define xSemaphoreTake(s, ticks)              xQueueReceive((s), NULL, (ticks))
#define xSemaphoreGive(s)                     xQueueGenericSend((s), NULL, 0, queueSEND_TO_BACK)
#define xSemaphoreGiveFromISR(s, w)           xQueueGenericSendFromISR((s), NULL, (w), queueSEND_TO_BACK)
#define xSemaphoreTakeFromISR(s, w)           xQueueReceiveFromISR((s), NULL, (w))
#define uxSemaphoreGetCount(s)                uxQueueMessagesWaiting((s))
#define vSemaphoreDelete(s)                   vQueueDelete((s))

#ifdef __cplusplus
}
#endif

#endif /* VHAL_FREERTOS_H */
