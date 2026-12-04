#ifndef VHAL_DRIVER_SPI_MASTER_H
#define VHAL_DRIVER_SPI_MASTER_H
/* driver/spi_master.h — shim ESP-IDF (P4.0, PROJECT_SPEC 42.4). Byte tới thiết bị SPI ảo qua vhal_spi_xfer.
 * Driver tự kéo chân spics_io_num xuống trong lúc giao dịch (như IDF thật). Pha cmd/addr/dummy phải là bội số 8 bit.
 * Host -> bus wiring: ESP32 SPI2_HOST = HSPI (2), SPI3_HOST = VSPI (3); S3/C3 SPI2_HOST = FSPI (1), SPI3_HOST = HSPI (2). */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#ifdef __cplusplus
extern "C" {
#endif

typedef enum { SPI1_HOST = 0, SPI2_HOST = 1, SPI3_HOST = 2, SPI_HOST_MAX } spi_host_device_t;
#define HSPI_HOST SPI2_HOST
#define VSPI_HOST SPI3_HOST
#define FSPI_HOST SPI2_HOST
typedef enum { SPI_DMA_DISABLED = 0, SPI_DMA_CH1 = 1, SPI_DMA_CH2 = 2, SPI_DMA_CH_AUTO = 3 } spi_common_dma_t;
typedef spi_common_dma_t spi_dma_chan_t;
typedef int spi_clock_source_t;
#define SPI_CLK_SRC_DEFAULT 0

#define SPI_MASTER_FREQ_8M  (80 * 1000 * 1000 / 10)
#define SPI_MASTER_FREQ_9M  (80 * 1000 * 1000 / 9)
#define SPI_MASTER_FREQ_10M (80 * 1000 * 1000 / 8)
#define SPI_MASTER_FREQ_11M (80 * 1000 * 1000 / 7)
#define SPI_MASTER_FREQ_13M (80 * 1000 * 1000 / 6)
#define SPI_MASTER_FREQ_16M (80 * 1000 * 1000 / 5)
#define SPI_MASTER_FREQ_20M (80 * 1000 * 1000 / 4)
#define SPI_MASTER_FREQ_26M (80 * 1000 * 1000 / 3)
#define SPI_MASTER_FREQ_40M (80 * 1000 * 1000 / 2)
#define SPI_MASTER_FREQ_80M (80 * 1000 * 1000 / 1)

#define SPICOMMON_BUSFLAG_MASTER (1u << 0)
#define SPI_DEVICE_TXBIT_LSBFIRST (1u << 0)
#define SPI_DEVICE_RXBIT_LSBFIRST (1u << 1)
#define SPI_DEVICE_BIT_LSBFIRST   (SPI_DEVICE_TXBIT_LSBFIRST | SPI_DEVICE_RXBIT_LSBFIRST)
#define SPI_DEVICE_3WIRE          (1u << 2)
#define SPI_DEVICE_POSITIVE_CS    (1u << 3)
#define SPI_DEVICE_HALFDUPLEX     (1u << 4)
#define SPI_DEVICE_CLK_AS_CS      (1u << 5)
#define SPI_DEVICE_NO_DUMMY       (1u << 6)

#define SPI_TRANS_MODE_DIO        (1u << 0)
#define SPI_TRANS_MODE_QIO        (1u << 1)
#define SPI_TRANS_USE_RXDATA      (1u << 2)
#define SPI_TRANS_USE_TXDATA      (1u << 3)
#define SPI_TRANS_MODE_DIOQIO_ADDR (1u << 4)
#define SPI_TRANS_VARIABLE_CMD    (1u << 5)
#define SPI_TRANS_VARIABLE_ADDR   (1u << 6)
#define SPI_TRANS_VARIABLE_DUMMY  (1u << 7)
#define SPI_TRANS_CS_KEEP_ACTIVE  (1u << 8)

typedef struct {
    union { int mosi_io_num; int data0_io_num; };
    union { int miso_io_num; int data1_io_num; };
    int sclk_io_num;
    union { int quadwp_io_num; int data2_io_num; };
    union { int quadhd_io_num; int data3_io_num; };
    int data4_io_num, data5_io_num, data6_io_num, data7_io_num;
    int max_transfer_sz;
    uint32_t flags;
    int isr_cpu_id;
    int intr_flags;
} spi_bus_config_t;

typedef struct spi_transaction_t spi_transaction_t;
typedef void (*transaction_cb_t)(spi_transaction_t *trans);

typedef struct {
    uint8_t command_bits, address_bits, dummy_bits, mode;
    spi_clock_source_t clock_source;
    uint16_t duty_cycle_pos, cs_ena_pretrans;
    uint8_t cs_ena_posttrans;
    int clock_speed_hz;
    int input_delay_ns;
    int spics_io_num;
    uint32_t flags;
    int queue_size;
    transaction_cb_t pre_cb, post_cb;
} spi_device_interface_config_t;

struct spi_transaction_t {
    uint32_t flags;
    uint16_t cmd;
    uint64_t addr;
    size_t length;      /* bit */
    size_t rxlength;    /* bit, 0 = length */
    void *user;
    union { const void *tx_buffer; uint8_t tx_data[4]; };
    union { void *rx_buffer; uint8_t rx_data[4]; };
};

typedef struct spi_device_t *spi_device_handle_t;

esp_err_t spi_bus_initialize(spi_host_device_t host_id, const spi_bus_config_t *bus_config, spi_dma_chan_t dma_chan);
esp_err_t spi_bus_free(spi_host_device_t host_id);
esp_err_t spi_bus_add_device(spi_host_device_t host_id, const spi_device_interface_config_t *dev_config,
                             spi_device_handle_t *handle);
esp_err_t spi_bus_remove_device(spi_device_handle_t handle);
esp_err_t spi_device_transmit(spi_device_handle_t handle, spi_transaction_t *trans_desc);
esp_err_t spi_device_polling_transmit(spi_device_handle_t handle, spi_transaction_t *trans_desc);
esp_err_t spi_device_queue_trans(spi_device_handle_t handle, spi_transaction_t *trans_desc, uint32_t ticks_to_wait);
esp_err_t spi_device_get_trans_result(spi_device_handle_t handle, spi_transaction_t **trans_desc, uint32_t ticks_to_wait);
esp_err_t spi_device_polling_start(spi_device_handle_t handle, spi_transaction_t *trans_desc, uint32_t ticks_to_wait);
esp_err_t spi_device_polling_end(spi_device_handle_t handle, uint32_t ticks_to_wait);
esp_err_t spi_device_acquire_bus(spi_device_handle_t device, uint32_t wait);
void spi_device_release_bus(spi_device_handle_t dev);
esp_err_t spi_device_get_actual_freq(spi_device_handle_t handle, int *freq_khz);

#ifdef __cplusplus
}
#endif
#endif
