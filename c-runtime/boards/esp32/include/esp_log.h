/* esp_log.h — ESP_LOGx in ra UART0 theo định dạng IDF: "I (1234) TAG: msg" */
#ifndef VHAL_ESP_LOG_H
#define VHAL_ESP_LOG_H
#include <stdint.h>
#include "vhal.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { ESP_LOG_NONE, ESP_LOG_ERROR, ESP_LOG_WARN, ESP_LOG_INFO, ESP_LOG_DEBUG, ESP_LOG_VERBOSE } esp_log_level_t;
void vhal_esp_log(esp_log_level_t level, const char *tag, const char *fmt, ...) VHAL_PRINTF_LIKE(3, 4);
void esp_log_level_set(const char *tag, esp_log_level_t level);
uint32_t esp_log_timestamp(void);
#if defined(ARDUINO) && !defined(USE_ESP_IDF_LOG)
/* Core Arduino-ESP32: ESP_LOGx = log_x, chỉ in khi CORE_DEBUG_LEVEL đủ cao (mặc định 0 = tắt),
 * nên log nội bộ của thư viện (VD ESP32Servo) không hiện trên Serial như board thật. */
#ifndef CORE_DEBUG_LEVEL
#define CORE_DEBUG_LEVEL 0
#endif
#define VHAL_ARDUINO_LOG(lvl, tag, ...) \
    do { if (CORE_DEBUG_LEVEL >= (lvl)) vhal_esp_log((esp_log_level_t)(lvl), tag, __VA_ARGS__); } while (0)
#define ESP_LOGE(tag, ...) VHAL_ARDUINO_LOG(1, tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) VHAL_ARDUINO_LOG(2, tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) VHAL_ARDUINO_LOG(3, tag, __VA_ARGS__)
#define ESP_LOGD(tag, ...) VHAL_ARDUINO_LOG(4, tag, __VA_ARGS__)
#define ESP_LOGV(tag, ...) VHAL_ARDUINO_LOG(5, tag, __VA_ARGS__)
#define log_e(...) VHAL_ARDUINO_LOG(1, "", __VA_ARGS__)
#define log_w(...) VHAL_ARDUINO_LOG(2, "", __VA_ARGS__)
#define log_i(...) VHAL_ARDUINO_LOG(3, "", __VA_ARGS__)
#define log_d(...) VHAL_ARDUINO_LOG(4, "", __VA_ARGS__)
#define log_v(...) VHAL_ARDUINO_LOG(5, "", __VA_ARGS__)
#else
#define ESP_LOGE(tag, ...) vhal_esp_log(ESP_LOG_ERROR, tag, __VA_ARGS__)
#define ESP_LOGW(tag, ...) vhal_esp_log(ESP_LOG_WARN, tag, __VA_ARGS__)
#define ESP_LOGI(tag, ...) vhal_esp_log(ESP_LOG_INFO, tag, __VA_ARGS__)
#define ESP_LOGD(tag, ...) vhal_esp_log(ESP_LOG_DEBUG, tag, __VA_ARGS__)
#define ESP_LOGV(tag, ...) vhal_esp_log(ESP_LOG_VERBOSE, tag, __VA_ARGS__)
#endif
#define ESP_EARLY_LOGE ESP_LOGE
#define ESP_EARLY_LOGW ESP_LOGW
#define ESP_EARLY_LOGI ESP_LOGI
#define ESP_DRAM_LOGI  ESP_LOGI
#ifdef __cplusplus
}
#endif
#endif
