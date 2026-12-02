#ifndef VHAL_HAL_I2C_TYPES_H
#define VHAL_HAL_I2C_TYPES_H
/* Kiểu dùng chung cho driver I2C cũ (driver/i2c.h) và mới (driver/i2c_master.h). */
typedef int i2c_port_t;
#define I2C_NUM_0   0
#define I2C_NUM_1   1
#define I2C_NUM_MAX 2
typedef enum { I2C_CLK_SRC_DEFAULT = 0, I2C_CLK_SRC_APB = 0 } i2c_clock_source_t;
typedef enum { I2C_ADDR_BIT_LEN_7 = 0, I2C_ADDR_BIT_LEN_10 = 1 } i2c_addr_bit_len_t;
#endif
