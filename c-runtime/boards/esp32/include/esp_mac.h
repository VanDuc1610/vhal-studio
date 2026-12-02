/* esp_mac.h — MAC của node (G4a, PROJECT_SPEC 27.2): station = env VHAL_WIFI_MAC; AP +1, BT +2, Ethernet +3. */
#ifndef VHAL_ESP_MAC_H
#define VHAL_ESP_MAC_H
#include <stdint.h>
#include "esp_err.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef enum { ESP_MAC_WIFI_STA = 0, ESP_MAC_WIFI_SOFTAP, ESP_MAC_BT, ESP_MAC_ETH, ESP_MAC_BASE = 0 } esp_mac_type_t;
#define MACSTR "%02x:%02x:%02x:%02x:%02x:%02x"
#define MAC2STR(a) (a)[0], (a)[1], (a)[2], (a)[3], (a)[4], (a)[5]
esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t type);
esp_err_t esp_efuse_mac_get_default(uint8_t *mac);
esp_err_t esp_base_mac_addr_get(uint8_t *mac);
#ifdef __cplusplus
}
#endif
#endif
