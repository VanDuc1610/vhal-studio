/* esp_event.h — vòng sự kiện mặc định (G4b): WIFI_EVENT / IP_EVENT chạy trên task sự kiện riêng như ESP-IDF. */
#ifndef VHAL_ESP_EVENT_H
#define VHAL_ESP_EVENT_H
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef const char *esp_event_base_t;
typedef void *esp_event_handler_instance_t;
typedef void (*esp_event_handler_t)(void *arg, esp_event_base_t base, int32_t id, void *data);
#define ESP_EVENT_ANY_ID (-1)
extern const esp_event_base_t WIFI_EVENT;
extern const esp_event_base_t IP_EVENT;
enum { WIFI_EVENT_WIFI_READY = 0, WIFI_EVENT_SCAN_DONE, WIFI_EVENT_STA_START, WIFI_EVENT_STA_STOP, WIFI_EVENT_STA_CONNECTED,
       WIFI_EVENT_STA_DISCONNECTED };
enum { IP_EVENT_STA_GOT_IP = 0, IP_EVENT_STA_LOST_IP };
esp_err_t esp_event_loop_create_default(void);
esp_err_t esp_event_handler_register(esp_event_base_t base, int32_t id, esp_event_handler_t h, void *arg);
esp_err_t esp_event_handler_instance_register(esp_event_base_t base, int32_t id, esp_event_handler_t h, void *arg,
                                              esp_event_handler_instance_t *inst);
esp_err_t esp_event_handler_unregister(esp_event_base_t base, int32_t id, esp_event_handler_t h);
esp_err_t esp_event_handler_instance_unregister(esp_event_base_t base, int32_t id, esp_event_handler_instance_t inst);
esp_err_t esp_event_post(esp_event_base_t base, int32_t id, const void *data, size_t size, uint32_t ticks);
#ifdef __cplusplus
}
#endif
#endif
