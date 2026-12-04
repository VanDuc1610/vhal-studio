/*
 * 17_p4_spi_matrix_adc — Raspberry Pi Pico · Pico SDK (giai đoạn P4.0, PROJECT_SPEC 42.6)
 *
 *  - SPI0: SCK GP18, MISO (RX) GP16, MOSI (TX) GP19; mode 0, 8 bit, MSB trước, spi_init 1 MHz.
 *  - MCP3008 (CS GP21, Vref 3,3 V): đọc kênh 0 và 1 mỗi 100 ms, khung 3 byte 0x01, 0x80 | ch << 4, 0x00.
 *  - MAX7219 (CS GP17, 1 module 8×8): thanh mức k = code0 × 9 / 1024 cột sáng từ trái; độ sáng = code1 >> 6.
 *  - In khi kênh 0 đổi: "CH0=512 (1.65V)".
 *  CS là GPIO thường do code kéo (không dùng chức năng SPI0_CSN của chân).
 */
#include <stdio.h>
#include "pico/stdlib.h"
#include "hardware/spi.h"

#define PIN_SCK    18
#define PIN_MISO   16
#define PIN_MOSI   19
#define CS_MAX7219 17
#define CS_MCP3008 21
#define VREF_MV    3300

static void max7219_write(uint8_t reg, uint8_t val)
{
    uint8_t b[2] = { reg, val };
    gpio_put(CS_MAX7219, 0);
    spi_write_blocking(spi0, b, 2);
    gpio_put(CS_MAX7219, 1);                          /* cạnh lên: MAX7219 chốt */
}

static uint16_t mcp3008_read(uint8_t ch)
{
    uint8_t tx[3] = { 0x01, (uint8_t)(0x80 | (ch << 4)), 0x00 };
    uint8_t rx[3] = { 0 };
    gpio_put(CS_MCP3008, 0);
    spi_write_read_blocking(spi0, tx, rx, 3);
    gpio_put(CS_MCP3008, 1);
    return (uint16_t)(((rx[1] & 0x03) << 8) | rx[2]);
}

int main(void)
{
    int last0 = -1, last_k = -1, last_i = -1;
    stdio_init_all();
    uint hz = spi_init(spi0, 1000 * 1000);
    spi_set_format(spi0, 8, SPI_CPOL_0, SPI_CPHA_0, SPI_MSB_FIRST);
    gpio_set_function(PIN_SCK, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MISO, GPIO_FUNC_SPI);
    gpio_set_function(PIN_MOSI, GPIO_FUNC_SPI);
    gpio_init(CS_MAX7219);
    gpio_init(CS_MCP3008);
    gpio_set_dir(CS_MAX7219, GPIO_OUT);
    gpio_set_dir(CS_MCP3008, GPIO_OUT);
    gpio_put(CS_MAX7219, 1);                          /* CS nghỉ ở mức cao */
    gpio_put(CS_MCP3008, 1);

    max7219_write(0x0F, 0x00);                        /* display test tắt */
    max7219_write(0x0B, 0x07);                        /* scan limit: 8 hàng */
    max7219_write(0x09, 0x00);                        /* không giải mã */
    max7219_write(0x0A, 0x00);                        /* độ sáng thấp nhất */
    for (uint8_t r = 1; r <= 8; r++) max7219_write(r, 0x00);
    max7219_write(0x0C, 0x01);                        /* thoát shutdown */
    printf("17_p4_spi_matrix_adc: MAX7219 CS GP17, MCP3008 CS GP21 tren SPI0 (%u Hz)\n", hz);

    while (true) {
        uint16_t c0 = mcp3008_read(0);
        uint16_t c1 = mcp3008_read(1);
        int k = (int)((c0 * 9u) / 1024u);
        int inten = c1 >> 6;
        if (k != last_k) {
            uint8_t row = (uint8_t)((0xFF00u >> k) & 0xFF);   /* bit D7 = cột trái */
            for (uint8_t r = 1; r <= 8; r++) max7219_write(r, row);
            last_k = k;
        }
        if (inten != last_i) {
            max7219_write(0x0A, (uint8_t)inten);
            last_i = inten;
        }
        if (c0 != last0) {
            uint32_t mv = (uint32_t)c0 * VREF_MV / 1024u;
            printf("CH0=%u (%lu.%02luV)\n", (unsigned)c0, (unsigned long)(mv / 1000), (unsigned long)(mv % 1000 / 10));
            last0 = c0;
        }
        sleep_ms(100);
    }
}
