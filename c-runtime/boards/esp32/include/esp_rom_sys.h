#ifndef VHAL_ESP_ROM_SYS_H
#define VHAL_ESP_ROM_SYS_H
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void esp_rom_delay_us(uint32_t us);
#define ets_delay_us esp_rom_delay_us
#ifdef __cplusplus
}
#endif
#endif
