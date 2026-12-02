/* driver/adc.h — API ADC "legacy" (IDF 4.x, vẫn có trong 5.x) */
#ifndef VHAL_DRIVER_ADC_H
#define VHAL_DRIVER_ADC_H
#include "esp_err.h"
#include "hal/adc_types.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { ADC_WIDTH_BIT_9 = 0, ADC_WIDTH_BIT_10 = 1, ADC_WIDTH_BIT_11 = 2, ADC_WIDTH_BIT_12 = 3,
               ADC_WIDTH_MAX } adc_bits_width_t;
#define ADC_WIDTH_BIT_DEFAULT ADC_WIDTH_BIT_12
typedef enum { ADC1_CHANNEL_0 = 0, ADC1_CHANNEL_1, ADC1_CHANNEL_2, ADC1_CHANNEL_3, ADC1_CHANNEL_4,
               ADC1_CHANNEL_5, ADC1_CHANNEL_6, ADC1_CHANNEL_7,
#if defined(VHAL_ESP32_S3)
               ADC1_CHANNEL_8, ADC1_CHANNEL_9,
#endif
               ADC1_CHANNEL_MAX } adc1_channel_t;
esp_err_t adc1_config_width(adc_bits_width_t width_bit);
esp_err_t adc1_config_channel_atten(adc1_channel_t channel, adc_atten_t atten);
int adc1_get_raw(adc1_channel_t channel);
#ifdef __cplusplus
}
#endif
#endif
