/*
 * 18_p3_onewire_neopixel — ESP32 DevKit · ESP-IDF (giai đoạn P3, PROJECT_SPEC 35.4)
 *
 *  - 2 cảm biến DS18B20 trên một dây 1-Wire ở GPIO15 (module có điện trở kéo lên 4,7 kΩ).
 *    Chân ở GPIO_MODE_INPUT_OUTPUT_OD: ghi 0 = kéo dây xuống, ghi 1 = nhả; đọc lại bằng gpio_get_level.
 *    Search ROM, xếp theo số sê-ri, Convert T 12 bit, đọc scratchpad từng ROM, kiểm CRC8.
 *  - Dải 8 LED WS2812 ở GPIO12 qua vhal_ws2812_show() (API VHAL: khung G, R, B mỗi LED):
 *    số LED sáng theo nhiệt độ cảm biến 0 (20 °C -> 0 LED, mỗi 2,5 °C thêm 1 LED).
 *  - In mỗi lần đo: "T0=25.00 T1=25.00 LED=2".
 */
#include <stdio.h>
#include <string.h>
#include "driver/gpio.h"
#include "esp_rom_sys.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define OW_GPIO  GPIO_NUM_15
#define NLED     8
#define MAXS     4

void vhal_ws2812_show(const uint8_t *grb, int n);    /* API VHAL (Mô phỏng nhanh + agent QEMU) */

static void ow_low(void)     { gpio_set_level(OW_GPIO, 0); }
static void ow_release(void) { gpio_set_level(OW_GPIO, 1); }

static int ow_reset(void)
{
    int presence;
    ow_low();
    esp_rom_delay_us(480);
    ow_release();
    esp_rom_delay_us(70);
    presence = gpio_get_level(OW_GPIO) == 0;
    esp_rom_delay_us(410);
    return presence;
}

static void ow_write_bit(int b)
{
    ow_low();
    if (b) { esp_rom_delay_us(6); ow_release(); esp_rom_delay_us(64); }
    else   { esp_rom_delay_us(60); ow_release(); esp_rom_delay_us(10); }
}

static int ow_read_bit(void)
{
    int b;
    ow_low();
    esp_rom_delay_us(3);
    ow_release();
    esp_rom_delay_us(10);
    b = gpio_get_level(OW_GPIO);
    esp_rom_delay_us(53);
    return b;
}

static void ow_write(uint8_t v)
{
    for (int i = 0; i < 8; i++) ow_write_bit((v >> i) & 1);
}

static uint8_t ow_read(void)
{
    uint8_t v = 0;
    for (int i = 0; i < 8; i++) v |= (uint8_t)(ow_read_bit() << i);
    return v;
}

static uint8_t crc8(const uint8_t *d, int n)
{
    uint8_t c = 0;
    while (n--) {
        uint8_t b = *d++;
        for (int k = 0; k < 8; k++) {
            uint8_t mix = (c ^ b) & 1;
            c >>= 1;
            if (mix) c ^= 0x8C;
            b >>= 1;
        }
    }
    return c;
}

static int ow_search_all(uint8_t roms[][8], int max)
{
    uint8_t rom[8] = {0};
    int last_disc = 0, n = 0, done = 0;
    while (!done && n < max) {
        int last_zero = 0;
        if (!ow_reset()) break;
        ow_write(0xF0);
        for (int bit = 1; bit <= 64; bit++) {
            int b = ow_read_bit(), cb = ow_read_bit(), dir;
            uint8_t *byte = &rom[(bit - 1) / 8], mask = (uint8_t)(1u << ((bit - 1) % 8));
            if (b && cb) return n;
            if (b != cb) dir = b;
            else {
                dir = bit < last_disc ? (*byte & mask) != 0 : bit == last_disc;
                if (!dir) last_zero = bit;
            }
            if (dir) *byte |= mask; else *byte &= (uint8_t)~mask;
            ow_write_bit(dir);
        }
        if (crc8(rom, 7) == rom[7]) memcpy(roms[n++], rom, 8);
        last_disc = last_zero;
        if (last_disc == 0) done = 1;
    }
    return n;
}

static void sort_by_serial(uint8_t roms[][8], int n)
{
    for (int i = 1; i < n; i++)
        for (int j = i; j > 0; j--) {
            int k = 6;
            while (k > 1 && roms[j][k] == roms[j - 1][k]) k--;
            if (roms[j][k] >= roms[j - 1][k]) break;
            uint8_t t[8];
            memcpy(t, roms[j], 8); memcpy(roms[j], roms[j - 1], 8); memcpy(roms[j - 1], t, 8);
        }
}

static int ds_read(const uint8_t rom[8], int16_t *raw)
{
    uint8_t sp[9];
    if (!ow_reset()) return -1;
    ow_write(0x55);
    for (int i = 0; i < 8; i++) ow_write(rom[i]);
    ow_write(0xBE);
    for (int i = 0; i < 9; i++) sp[i] = ow_read();
    if (crc8(sp, 8) != sp[8]) return -2;
    *raw = (int16_t)(sp[0] | (sp[1] << 8));
    return 0;
}

static int show_bar(int16_t raw0)
{
    uint8_t grb[NLED * 3];
    int lit = (raw0 - 20 * 16) / 40;
    if (lit < 0) lit = 0;
    if (lit > NLED) lit = NLED;
    memset(grb, 0, sizeof grb);
    for (int i = 0; i < lit; i++) {
        if (i < 5) grb[3 * i] = 0xFF;      /* G */
        else grb[3 * i + 1] = 0xFF;        /* R */
    }
    vhal_ws2812_show(grb, NLED);
    return lit;
}

void app_main(void)
{
    uint8_t roms[MAXS][8];
    gpio_config_t io = {
        .pin_bit_mask = 1ULL << OW_GPIO,
        .mode = GPIO_MODE_INPUT_OUTPUT_OD,
        .pull_up_en = GPIO_PULLUP_DISABLE,       /* module đã có điện trở kéo lên 4,7 kΩ */
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_set_level(OW_GPIO, 1);
    gpio_config(&io);
    show_bar(0);
    int n = ow_search_all(roms, MAXS);
    sort_by_serial(roms, n);
    printf("18_p3_onewire_neopixel: %d DS18B20 tren GPIO15\n", n);
    for (int i = 0; i < n; i++) {
        printf("ROM%d=", i);
        for (int k = 0; k < 8; k++) printf("%02x", roms[i][k]);
        printf("\n");
    }
    while (1) {
        int16_t raw0 = 20 * 16;
        if (!ow_reset()) {
            printf("khong co DS18B20 (thieu dien tro keo len?)\n");
            vTaskDelay(pdMS_TO_TICKS(250));
            continue;
        }
        ow_write(0xCC);
        ow_write(0x44);
        int64_t t0 = esp_timer_get_time();
        while (!ow_read_bit() && esp_timer_get_time() - t0 < 1000000) {}
        for (int i = 0; i < n; i++) {
            int16_t raw;
            if (ds_read(roms[i], &raw) == 0) {
                long c100 = (long)raw * 100 / 16, a = c100 < 0 ? -c100 : c100;
                printf("T%d=%s%ld.%02ld ", i, c100 < 0 ? "-" : "", a / 100, a % 100);
                if (i == 0) raw0 = raw;
            } else {
                printf("T%d=loi ", i);
            }
        }
        printf("LED=%d\n", show_bar(raw0));
        vTaskDelay(pdMS_TO_TICKS(250));
    }
}
