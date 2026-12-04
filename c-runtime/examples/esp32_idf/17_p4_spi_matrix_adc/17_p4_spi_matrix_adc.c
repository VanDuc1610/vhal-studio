/*
 * 17_p4_spi_matrix_adc — ESP32 DevKit · ESP-IDF spi_master (giai đoạn P4.0, PROJECT_SPEC 42.6)
 *
 *  - SPI3_HOST (= VSPI trên ESP32): SCK GPIO18, MISO GPIO19, MOSI GPIO23; mode 0, MSB trước, 1 MHz.
 *    Mỗi thiết bị một spi_device_handle_t; driver tự kéo chân spics_io_num xuống trong lúc giao dịch.
 *  - MCP3008 (CS GPIO4, Vref 3,3 V): đọc kênh 0 và 1 mỗi 100 ms, khung 3 byte 0x01, 0x80 | ch << 4, 0x00.
 *  - MAX7219 (CS GPIO5, 1 module 8×8): thanh mức k = code0 × 9 / 1024 cột sáng từ trái; độ sáng = code1 >> 6.
 *  - In khi kênh 0 đổi: "CH0=512 (1.65V)".
 */
#include <stdio.h>
#include <string.h>
#include "driver/spi_master.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define PIN_SCK    18
#define PIN_MISO   19
#define PIN_MOSI   23
#define CS_MAX7219 5
#define CS_MCP3008 4
#define VREF_MV    3300

static spi_device_handle_t s_max, s_adc;

static void max7219_write(uint8_t reg, uint8_t val)
{
    spi_transaction_t t = {
        .flags = SPI_TRANS_USE_TXDATA,
        .length = 16,                                    /* bit */
        .tx_data = { reg, val },
    };
    spi_device_polling_transmit(s_max, &t);              /* CS lên sau giao dịch: MAX7219 chốt */
}

static uint16_t mcp3008_read(uint8_t ch)
{
    spi_transaction_t t = {
        .flags = SPI_TRANS_USE_TXDATA | SPI_TRANS_USE_RXDATA,
        .length = 24,
        .tx_data = { 0x01, (uint8_t)(0x80 | (ch << 4)), 0x00 },
    };
    spi_device_polling_transmit(s_adc, &t);
    return (uint16_t)(((t.rx_data[1] & 0x03) << 8) | t.rx_data[2]);
}

void app_main(void)
{
    int last0 = -1, last_k = -1, last_i = -1;
    spi_bus_config_t bus = {
        .mosi_io_num = PIN_MOSI,
        .miso_io_num = PIN_MISO,
        .sclk_io_num = PIN_SCK,
        .quadwp_io_num = -1,
        .quadhd_io_num = -1,
        .max_transfer_sz = 32,
    };
    spi_device_interface_config_t dmax = {
        .mode = 0,
        .clock_speed_hz = 1000000,
        .spics_io_num = CS_MAX7219,
        .queue_size = 2,
    };
    spi_device_interface_config_t dadc = dmax;
    dadc.spics_io_num = CS_MCP3008;
    ESP_ERROR_CHECK(spi_bus_initialize(SPI3_HOST, &bus, SPI_DMA_DISABLED));
    ESP_ERROR_CHECK(spi_bus_add_device(SPI3_HOST, &dmax, &s_max));
    ESP_ERROR_CHECK(spi_bus_add_device(SPI3_HOST, &dadc, &s_adc));

    max7219_write(0x0F, 0x00);                           /* display test tắt */
    max7219_write(0x0B, 0x07);                           /* scan limit: 8 hàng */
    max7219_write(0x09, 0x00);                           /* không giải mã */
    max7219_write(0x0A, 0x00);                           /* độ sáng thấp nhất */
    for (uint8_t r = 1; r <= 8; r++) max7219_write(r, 0x00);
    max7219_write(0x0C, 0x01);                           /* thoát shutdown */
    printf("17_p4_spi_matrix_adc: MAX7219 CS GPIO5, MCP3008 CS GPIO4 tren SPI3_HOST\n");

    while (1) {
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
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
