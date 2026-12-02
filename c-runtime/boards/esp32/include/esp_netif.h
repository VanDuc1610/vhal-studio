/* esp_netif.h — IP của node trên mạng Wi-Fi ảo (G4b, PROJECT_SPEC 28). */
#ifndef VHAL_ESP_NETIF_H
#define VHAL_ESP_NETIF_H
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef struct esp_netif_obj esp_netif_t;
typedef struct { uint32_t addr; } esp_ip4_addr_t;
typedef struct { esp_ip4_addr_t ip, netmask, gw; } esp_netif_ip_info_t;
typedef struct { int if_index; esp_netif_t *esp_netif; esp_netif_ip_info_t ip_info; bool ip_changed; } ip_event_got_ip_t;
#define esp_ip4_addr1(a) ((uint8_t)((a)->addr >> 0))
#define esp_ip4_addr2(a) ((uint8_t)((a)->addr >> 8))
#define esp_ip4_addr3(a) ((uint8_t)((a)->addr >> 16))
#define esp_ip4_addr4(a) ((uint8_t)((a)->addr >> 24))
#define IPSTR "%d.%d.%d.%d"
#define IP2STR(a) esp_ip4_addr1(a), esp_ip4_addr2(a), esp_ip4_addr3(a), esp_ip4_addr4(a)
esp_err_t esp_netif_get_ip_info(esp_netif_t *netif, esp_netif_ip_info_t *ip_info);
esp_err_t esp_netif_init(void);
esp_netif_t *esp_netif_create_default_wifi_sta(void);
esp_netif_t *esp_netif_create_default_wifi_ap(void);
#ifdef __cplusplus
}
#endif
#endif
