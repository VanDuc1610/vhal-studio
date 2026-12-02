#ifndef VHAL_FREERTOS_TIMERS_H
#define VHAL_FREERTOS_TIMERS_H
/* FreeRTOS software timer: callback chạy trên "timer service task" (không phải ISR). */
#include "FreeRTOS.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef struct vhal_rtos_timer *TimerHandle_t;
typedef void (*TimerCallbackFunction_t)(TimerHandle_t xTimer);

TimerHandle_t xTimerCreate(const char *pcTimerName, TickType_t xTimerPeriodInTicks, UBaseType_t uxAutoReload,
                           void *pvTimerID, TimerCallbackFunction_t pxCallbackFunction);
BaseType_t xTimerStart(TimerHandle_t xTimer, TickType_t xTicksToWait);
BaseType_t xTimerStop(TimerHandle_t xTimer, TickType_t xTicksToWait);
BaseType_t xTimerReset(TimerHandle_t xTimer, TickType_t xTicksToWait);
BaseType_t xTimerChangePeriod(TimerHandle_t xTimer, TickType_t xNewPeriod, TickType_t xTicksToWait);
BaseType_t xTimerDelete(TimerHandle_t xTimer, TickType_t xTicksToWait);
BaseType_t xTimerIsTimerActive(TimerHandle_t xTimer);
void *pvTimerGetTimerID(TimerHandle_t xTimer);
void vTimerSetTimerID(TimerHandle_t xTimer, void *pvNewID);
const char *pcTimerGetName(TimerHandle_t xTimer);
TickType_t xTimerGetPeriod(TimerHandle_t xTimer);
#define xTimerStartFromISR(t, w)  xTimerStart((t), 0)
#define xTimerStopFromISR(t, w)   xTimerStop((t), 0)
#define xTimerResetFromISR(t, w)  xTimerReset((t), 0)
#ifdef __cplusplus
}
#endif
#endif
