/*
 * 17_p2c_expanders — ESP32 DevKit · ESP-IDF (giai đoạn P2c, PROJECT_SPEC 34.8)
 *
 *  - I2C0 (SDA GPIO21, SCL GPIO22), đọc/ghi thanh ghi trực tiếp:
 *      MCP23017 @0x20: GPA0..7 = 8 nút (kích mức thấp, bật pull-up GPPU), GPB0..7 = 8 LED;
 *                      ngắt khi đổi mức trên GPA -> INTA (mức thấp khi có ngắt) nối GPIO4 (cạnh xuống)
 *      PCA9685  @0x40: 50 Hz (PRE_SCALE 121, chỉ ghi được khi SLEEP), servo ở CH0 và CH1
 *  - Nhấn nút n: in "BTN<n>=1", LED n sáng; nhả: "BTN<n>=0".
 *  - Mỗi giây hai servo đổi chỗ 1000 µs <-> 2000 µs, in "SERVO 1000 2000".
 */
#include <stdio.h>
#include "driver/gpio.h"
#include "driver/i2c.h"
#include "esp_attr.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define I2C_PORT  I2C_NUM_0
#define MCP_ADDR  0x20
#define PCA_ADDR  0x40
#define INTA_GPIO GPIO_NUM_4
#define TMO       pdMS_TO_TICKS(100)

static volatile int s_int;

static void IRAM_ATTR inta_isr(void *arg) { (void)arg; s_int = 1; }

static esp_err_t wr(uint8_t dev, uint8_t reg, const uint8_t *b, int n)
{
    uint8_t buf[8];
    int i;
    buf[0] = reg;
    for (i = 0; i < n; i++) buf[1 + i] = b[i];
    return i2c_master_write_to_device(I2C_PORT, dev, buf, (size_t)(n + 1), TMO);
}

static esp_err_t wr1(uint8_t dev, uint8_t reg, uint8_t v) { return wr(dev, reg, &v, 1); }

static uint8_t rd1(uint8_t dev, uint8_t reg)
{
    uint8_t v = 0;
    i2c_master_write_read_device(I2C_PORT, dev, &reg, 1, &v, 1, TMO);
    return v;
}

/* độ rộng xung µs -> số đếm 12 bit ở PRE_SCALE 121 (chu kỳ ≈ 19 988 µs) */
static void servo_us(int ch, int us)
{
    int cnt = (us * 25 + 61) / 122;
    uint8_t b[4] = { 0, 0, (uint8_t)cnt, (uint8_t)(cnt >> 8) };
    wr(PCA_ADDR, (uint8_t)(0x06 + 4 * ch), b, 4);
}

void app_main(void)
{
    i2c_config_t ic = {
        .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
        .sda_pullup_en = GPIO_PULLUP_ENABLE, .scl_pullup_en = GPIO_PULLUP_ENABLE,
        .master.clk_speed = 400000,
    };
    gpio_config_t inta = {
        .pin_bit_mask = 1ULL << INTA_GPIO, .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE, .intr_type = GPIO_INTR_NEGEDGE,
    };
    int ok_mcp, ok_pca, swap = 0;
    uint8_t prev = 0xFF;
    int64_t t_servo;

    i2c_param_config(I2C_PORT, &ic);
    i2c_driver_install(I2C_PORT, I2C_MODE_MASTER, 0, 0, 0);
    gpio_config(&inta);
    gpio_install_isr_service(0);
    gpio_isr_handler_add(INTA_GPIO, inta_isr, NULL);
    printf("17_p2c_expanders: MCP23017 (8 nut + 8 LED) + PCA9685 (2 servo)\n");

    ok_mcp = wr1(MCP_ADDR, 0x0A, 0x00) == ESP_OK;      /* IOCON: INTA đẩy-kéo, tích cực mức thấp */
    if (ok_mcp) {
        wr1(MCP_ADDR, 0x00, 0xFF);                     /* IODIRA: vào */
        wr1(MCP_ADDR, 0x0C, 0xFF);                     /* GPPUA: pull-up, nút nhả = 1 */
        wr1(MCP_ADDR, 0x08, 0x00);                     /* INTCONA: ngắt khi đổi so với giá trị trước */
        wr1(MCP_ADDR, 0x04, 0xFF);                     /* GPINTENA */
        wr1(MCP_ADDR, 0x01, 0x00);                     /* IODIRB: ra */
        wr1(MCP_ADDR, 0x15, 0x00);                     /* OLATB */
        prev = rd1(MCP_ADDR, 0x12);                    /* đọc GPIOA để xóa ngắt cũ */
        printf("MCP23017 OK\n");
    } else {
        printf("MCP23017: khong tra loi (NACK) o 0x%02X\n", MCP_ADDR);
    }
    ok_pca = wr1(PCA_ADDR, 0x00, 0x10) == ESP_OK;      /* MODE1 = SLEEP: mới ghi được PRE_SCALE */
    if (ok_pca) {
        wr1(PCA_ADDR, 0xFE, 121);                      /* 25 MHz / (4096 × 122) ≈ 50 Hz */
        wr1(PCA_ADDR, 0x00, 0x20);                     /* thức dậy, AI */
        vTaskDelay(pdMS_TO_TICKS(1));
        servo_us(0, 1000);
        servo_us(1, 2000);
        printf("PCA9685 OK\nSERVO 1000 2000\n");
    } else {
        printf("PCA9685: khong tra loi (NACK) o 0x%02X\n", PCA_ADDR);
    }
    t_servo = esp_timer_get_time();

    while (1) {
        if (s_int && ok_mcp) {
            uint8_t now, ch;
            int k;
            s_int = 0;
            now = rd1(MCP_ADDR, 0x12);                 /* đọc GPIOA: xóa cờ ngắt, INTA lên lại */
            ch = (uint8_t)(now ^ prev);
            for (k = 0; k < 8; k++)
                if (ch & (1u << k)) printf("BTN%d=%d\n", k, (now >> k) & 1 ? 0 : 1);
            wr1(MCP_ADDR, 0x15, (uint8_t)~now);        /* nút nhấn (0) -> LED cùng số sáng */
            prev = now;
        }
        if (ok_pca && esp_timer_get_time() - t_servo >= 1000000) {
            t_servo += 1000000;
            swap = !swap;
            servo_us(0, swap ? 2000 : 1000);
            servo_us(1, swap ? 1000 : 2000);
            printf("SERVO %d %d\n", swap ? 2000 : 1000, swap ? 1000 : 2000);
        }
        vTaskDelay(pdMS_TO_TICKS(1));
    }
}
