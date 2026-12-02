/*
 * esp_idf_main.c — điểm vào giống ESP-IDF: main() -> app_main() trong "main task".
 */
#include "esp_log.h"
#include "esp32_pins.h"
#include "vhal.h"
#include "vhal_port.h"

#ifndef VHAL_NO_MAIN
void app_main(void);

int main(void)
{
    vhal_init();
    esp32_pins_init();
    vhal_cfg_clock(160000000u, 160000000u, 80000000u, 80000000u);   /* H2: sdkconfig mặc định 160 MHz, APB 80 MHz */
    vhal_esp_log(ESP_LOG_INFO, "main_task", "Calling app_main()");
    app_main();
    vhal_esp_log(ESP_LOG_INFO, "main_task", "Returned from app_main()");
    for (;;) vhal_sleep_ms(1000);   /* các task khác vẫn chạy */
}
#endif
