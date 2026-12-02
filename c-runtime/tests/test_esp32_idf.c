/*
 * test_esp32_idf.c — Unit test shim ESP-IDF + FreeRTOS (board esp32_idf, -DVHAL_NO_MAIN).
 */
#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "freertos/semphr.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/adc.h"
#include "driver/uart.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "driver/gptimer.h"
#include "freertos/timers.h"
#include "driver/i2c.h"
#include "driver/i2c_master.h"
#include "vhal_port.h"
#include "vhal.h"
#include "vhal_internal.h"

static int g_checks, g_failures;
#define CHECK(c) do { g_checks++; if (!(c)) { g_failures++; printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define CHECK_EQ(a, b) do { long a_ = (long)(a), b_ = (long)(b); g_checks++; if (a_ != b_) { g_failures++; \
    printf("  FAIL %s:%d: %s == %ld, expected %ld\n", __FILE__, __LINE__, #a, a_, b_); } } while (0)

static char g_out[65536];
static size_t g_out_len;
static char g_warn[4096];
static void sink(const char *l, size_t n, void *c) { (void)c; if (g_out_len + n < sizeof g_out) { memcpy(g_out + g_out_len, l, n); g_out_len += n; g_out[g_out_len] = 0; } }
static void wsink(const char *m, void *c) { (void)c; strncat(g_warn, m, sizeof g_warn - strlen(g_warn) - 2); strcat(g_warn, "\n"); }
static void reset_capture(void) { g_out_len = 0; g_out[0] = 0; g_warn[0] = 0; }
static void feed(const char *s) { vhal__process_line(s, strlen(s)); }
static void btn(int id, int st) { char b[64]; snprintf(b, sizeof b, "{\"type\":\"btn\",\"id\":%d,\"state\":%d}", id, st); feed(b); }
static void setup(void) { vhal__test_init(); vhal__set_sink(sink, NULL); vhal__set_warn_sink(wsink, NULL); reset_capture(); }

static void test_gpio(void)
{
    gpio_config_t out = { .pin_bit_mask = 1ULL << 2, .mode = GPIO_MODE_OUTPUT };
    gpio_config_t io = { .pin_bit_mask = 1ULL << 4, .mode = GPIO_MODE_INPUT_OUTPUT };
    gpio_config_t bad = { .pin_bit_mask = 1ULL << 34, .mode = GPIO_MODE_OUTPUT };
    setup();
    CHECK_EQ(gpio_config(&out), ESP_OK);
    CHECK_EQ(gpio_set_level(GPIO_NUM_2, 1), ESP_OK);
    CHECK_EQ(vhal__gpio_state(0), 1);
    CHECK_EQ(gpio_get_level(GPIO_NUM_2), 0);                 /* OUTPUT thuần: đọc lại = 0 như chip thật */
    CHECK(strstr(g_warn, "GPIO_MODE_INPUT_OUTPUT") != NULL);
    CHECK_EQ(gpio_config(&io), ESP_OK);
    gpio_set_level(GPIO_NUM_4, 1);
    CHECK_EQ(gpio_get_level(GPIO_NUM_4), 1);
    CHECK_EQ(vhal__gpio_state(1), 1);
    CHECK_EQ(gpio_config(&bad), ESP_ERR_INVALID_ARG);        /* 34..39 chỉ input */
    CHECK_EQ(gpio_set_level((gpio_num_t)20, 1), ESP_ERR_INVALID_ARG);

    /* GPIO5 chưa cấu hình output -> không sáng + cảnh báo */
    reset_capture();
    gpio_set_level(GPIO_NUM_5, 1);
    CHECK_EQ(vhal__gpio_state(2), -1);
    CHECK(strstr(g_warn, "GPIO5") == NULL);               /* hoãn tới lúc chạy */
    vTaskDelay(1);
    CHECK(strstr(g_warn, "GPIO5 chua duoc cau hinh OUTPUT") != NULL);

    /* đặt mức trước rồi mới gpio_config: hợp lệ, không cảnh báo (GPIO19 = LED4) */
    reset_capture();
    gpio_set_level(GPIO_NUM_19, 1);
    {
        gpio_config_t c19 = { .pin_bit_mask = 1ULL << 19, .mode = GPIO_MODE_OUTPUT };
        CHECK_EQ(gpio_config(&c19), ESP_OK);
    }
    CHECK_EQ(vhal__gpio_state(4), 1);
    vTaskDelay(1);
    CHECK(strstr(g_warn, "GPIO19") == NULL);

    /* gpio_reset_pin + set_direction (kiểu ví dụ blink của IDF) */
    gpio_reset_pin(GPIO_NUM_18);
    gpio_set_direction(GPIO_NUM_18, GPIO_MODE_OUTPUT);
    gpio_set_level(GPIO_NUM_18, 1);
    CHECK_EQ(vhal__gpio_state(3), 1);
}

static void test_buttons(void)
{
    gpio_config_t boot = { .pin_bit_mask = 1ULL << 0, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_config_t b13 = { .pin_bit_mask = 1ULL << 13, .mode = GPIO_MODE_INPUT, .pull_down_en = GPIO_PULLDOWN_ENABLE };
    setup();
    gpio_config(&boot);
    gpio_config(&b13);
    CHECK_EQ(gpio_get_level(GPIO_NUM_0), 1);
    btn(0, 1);
    CHECK_EQ(gpio_get_level(GPIO_NUM_0), 0);
    CHECK_EQ(gpio_get_level(GPIO_NUM_13), 0);
    btn(1, 1);
    CHECK_EQ(gpio_get_level(GPIO_NUM_13), 1);
    btn(0, 0);
    btn(1, 0);
}

static volatile int g_isr_hits;
static void *g_isr_arg;
static void isr(void *arg) { g_isr_hits++; g_isr_arg = arg; }

static void test_isr(void)
{
    gpio_config_t boot = { .pin_bit_mask = 1ULL << 0, .mode = GPIO_MODE_INPUT, .pull_up_en = GPIO_PULLUP_ENABLE,
                           .intr_type = GPIO_INTR_NEGEDGE };
    setup();
    g_isr_hits = 0;
    gpio_config(&boot);
    CHECK_EQ(gpio_isr_handler_add(GPIO_NUM_0, isr, (void *)0x1234), ESP_ERR_INVALID_STATE);
    CHECK_EQ(gpio_install_isr_service(0), ESP_OK);
    CHECK_EQ(gpio_install_isr_service(0), ESP_ERR_INVALID_STATE);
    CHECK_EQ(gpio_isr_handler_add(GPIO_NUM_0, isr, (void *)0x1234), ESP_OK);
    btn(0, 1);                                   /* nhấn = cạnh xuống */
    CHECK_EQ(g_isr_hits, 1);
    CHECK(g_isr_arg == (void *)0x1234);
    btn(0, 0);
    CHECK_EQ(g_isr_hits, 1);
    gpio_set_intr_type(GPIO_NUM_0, GPIO_INTR_ANYEDGE);
    btn(0, 1);
    btn(0, 0);
    CHECK_EQ(g_isr_hits, 3);
    gpio_intr_disable(GPIO_NUM_0);
    btn(0, 1);
    CHECK_EQ(g_isr_hits, 3);
    btn(0, 0);
    gpio_isr_handler_remove(GPIO_NUM_0);
    gpio_uninstall_isr_service();
}

static QueueHandle_t g_q;
static SemaphoreHandle_t g_done;
static void producer(void *arg)
{
    int i;
    (void)arg;
    for (i = 1; i <= 5; i++) {
        xQueueSend(g_q, &i, portMAX_DELAY);
        vTaskDelay(1);
    }
    xSemaphoreGive(g_done);
    vTaskDelete(NULL);
}

static TaskHandle_t g_waiter_handle;
static volatile uint32_t g_notified;
static void waiter(void *arg)
{
    (void)arg;
    g_notified = ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(1000));
    vTaskDelete(NULL);
}

static void test_freertos(void)
{
    int v, sum = 0, i;
    uint32_t t0;
    SemaphoreHandle_t m;
    setup();
    CHECK_EQ(pdMS_TO_TICKS(1000), 100);                     /* tick 100 Hz như IDF */
    CHECK_EQ(portTICK_PERIOD_MS, 10);
    g_q = xQueueCreate(2, sizeof(int));
    g_done = xSemaphoreCreateBinary();
    CHECK_EQ(xTaskCreate(producer, "producer", 2048, NULL, 5, NULL), pdPASS);
    for (i = 0; i < 5; i++) {
        CHECK_EQ(xQueueReceive(g_q, &v, pdMS_TO_TICKS(1000)), pdTRUE);
        sum += v;
    }
    CHECK_EQ(sum, 15);
    CHECK_EQ(xSemaphoreTake(g_done, pdMS_TO_TICKS(1000)), pdTRUE);

    t0 = vhal_millis();
    CHECK_EQ(xQueueReceive(g_q, &v, pdMS_TO_TICKS(50)), pdFALSE);
    CHECK(vhal_millis() - t0 >= 45);

    v = 7;
    CHECK_EQ(xQueueSendToBack(g_q, &v, 0), pdTRUE);
    v = 9;
    CHECK_EQ(xQueueSendToFront(g_q, &v, 0), pdTRUE);
    CHECK_EQ(xQueueSend(g_q, &v, 0), errQUEUE_FULL);
    CHECK_EQ(uxQueueMessagesWaiting(g_q), 2);
    xQueueReceive(g_q, &v, 0);
    CHECK_EQ(v, 9);
    xQueuePeek(g_q, &v, 0);
    CHECK_EQ(v, 7);
    CHECK_EQ(uxQueueMessagesWaiting(g_q), 1);

    m = xSemaphoreCreateMutex();
    CHECK_EQ(xSemaphoreTake(m, 0), pdTRUE);
    CHECK_EQ(xSemaphoreTake(m, 0), pdFALSE);
    CHECK_EQ(xSemaphoreGive(m), pdTRUE);
    CHECK_EQ(xSemaphoreGive(m), pdFALSE);
    m = xSemaphoreCreateCounting(3, 2);
    CHECK_EQ(uxSemaphoreGetCount(m), 2);

    g_notified = 0;
    xTaskCreate(waiter, "waiter", 2048, NULL, 5, &g_waiter_handle);
    vTaskDelay(pdMS_TO_TICKS(30));
    xTaskNotifyGive(g_waiter_handle);
    vTaskDelay(pdMS_TO_TICKS(50));
    CHECK_EQ(g_notified, 1);

    t0 = vhal_millis();
    vTaskDelay(5);                                          /* 5 tick = 50 ms */
    CHECK(vhal_millis() - t0 >= 48 && vhal_millis() - t0 < 200);
    CHECK(esp_timer_get_time() > 0);
}

static void test_ledc_adc(void)
{
    ledc_timer_config_t t = { .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_13_BIT,
                              .timer_num = LEDC_TIMER_0, .freq_hz = 5000 };
    ledc_channel_config_t c = { .gpio_num = 2, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_0,
                                .timer_sel = LEDC_TIMER_0, .duty = 0 };
    adc_oneshot_unit_handle_t h;
    adc_oneshot_unit_init_cfg_t ucfg = { .unit_id = ADC_UNIT_1 };
    adc_oneshot_chan_cfg_t ccfg = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_12 };
    int raw = -1;
    setup();
    CHECK_EQ(ledc_timer_config(&t), ESP_OK);
    CHECK_EQ(ledc_channel_config(&c), ESP_OK);
    CHECK_EQ(vhal__pwm_state(0), 0);
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 4096);
    CHECK_EQ(vhal__pwm_state(0), 0);                         /* chưa update_duty */
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0);
    CHECK_EQ(vhal__pwm_state(0), 128);
    CHECK_EQ(ledc_get_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0), 4096);

    feed("{\"type\":\"adc\",\"ch\":0,\"val\":4095}");
    feed("{\"type\":\"adc\",\"ch\":1,\"val\":1000}");
    CHECK_EQ(adc1_config_width(ADC_WIDTH_BIT_10), ESP_OK);
    CHECK_EQ(adc1_get_raw(ADC1_CHANNEL_6), 1023);            /* GPIO34, 10 bit */
    adc1_config_width(ADC_WIDTH_BIT_12);
    CHECK_EQ(adc1_get_raw(ADC1_CHANNEL_7), 1000);            /* GPIO35 */
    CHECK_EQ(adc1_get_raw(ADC1_CHANNEL_0), 0);               /* GPIO36 không nối */
    CHECK(strstr(g_warn, "GPIO36") != NULL);

    CHECK_EQ(adc_oneshot_new_unit(&ucfg, &h), ESP_OK);
    CHECK_EQ(adc_oneshot_config_channel(h, ADC_CHANNEL_7, &ccfg), ESP_OK);
    CHECK_EQ(adc_oneshot_read(h, ADC_CHANNEL_7, &raw), ESP_OK);
    CHECK_EQ(raw, 1000);
    adc_oneshot_del_unit(h);
}

static void test_uart_log(void)
{
    char buf[8] = {0};
    setup();
    CHECK_EQ(uart_write_bytes(UART_NUM_0, "x", 1), -1);      /* chưa cài driver */
    CHECK_EQ(uart_driver_install(UART_NUM_0, 256, 0, 0, NULL, 0), ESP_OK);
    reset_capture();
    CHECK_EQ(uart_write_bytes(UART_NUM_0, "hey\n", 4), 4);
    CHECK(strstr(g_out, "\"text\":\"hey\\n\"") != NULL);
    CHECK_EQ(uart_read_bytes(UART_NUM_0, buf, 3, pdMS_TO_TICKS(30)), 0);
    feed("{\"type\":\"uart_rx\",\"text\":\"abc\"}");
    CHECK_EQ(uart_read_bytes(UART_NUM_0, buf, 3, pdMS_TO_TICKS(30)), 3);
    CHECK(memcmp(buf, "abc", 3) == 0);

    reset_capture();
    ESP_LOGI("demo", "gia tri %d", 42);
    CHECK(strstr(g_out, "I (") != NULL && strstr(g_out, ") demo: gia tri 42\\n") != NULL);
    ESP_LOGD("demo", "an");
    CHECK(strstr(g_out, "an\\n") == NULL);
    esp_log_level_set("*", ESP_LOG_DEBUG);
    ESP_LOGD("demo", "hien");
    CHECK(strstr(g_out, "D (") != NULL && strstr(g_out, "hien") != NULL);
    esp_log_level_set("demo", ESP_LOG_ERROR);
    ESP_LOGW("demo", "bi chan");
    CHECK(strstr(g_out, "bi chan") == NULL);
    CHECK(strcmp(esp_err_to_name(ESP_ERR_INVALID_ARG), "ESP_ERR_INVALID_ARG") == 0);
}


/* ---- Giai đoạn C ---------------------------------------------------------- */

static void run_until(long ms) { char b[64]; snprintf(b, sizeof b, "{\"type\":\"run\",\"until\":%ld}", ms); feed(b); }

static volatile int g_esp_t, g_rtos_t, g_gpt_auto, g_gpt_manual;
static void esp_t_cb(void *a) { (void)a; g_esp_t++; }
static void rtos_cb(TimerHandle_t t) { (void)t; g_rtos_t++; }
static bool gpt_auto_cb(gptimer_handle_t t, const gptimer_alarm_event_data_t *e, void *c) { (void)t; (void)e; (void)c; g_gpt_auto++; return false; }
static bool gpt_manual_cb(gptimer_handle_t t, const gptimer_alarm_event_data_t *e, void *c)
{
    /* Mẫu phổ biến trong tài liệu IDF: tự đặt mốc báo động tiếp theo = mốc cũ + 1 s */
    gptimer_alarm_config_t a = { .alarm_count = e->alarm_value + 1000000 };
    (void)c;
    g_gpt_manual++;
    gptimer_set_alarm_action(t, &a);
    return false;
}

static void test_timers_virtual(void)
{
    esp_timer_handle_t et;
    esp_timer_create_args_t ea = { .callback = esp_t_cb, .name = "t" };
    TimerHandle_t rt;
    gptimer_handle_t g1, g2;
    gptimer_config_t gc = { .clk_src = GPTIMER_CLK_SRC_DEFAULT, .direction = GPTIMER_COUNT_UP, .resolution_hz = 1000000 };
    gptimer_event_callbacks_t cb1 = { .on_alarm = gpt_auto_cb }, cb2 = { .on_alarm = gpt_manual_cb };
    gptimer_alarm_config_t a1 = { .alarm_count = 10000, .reload_count = 0, .flags.auto_reload_on_alarm = 1 };
    gptimer_alarm_config_t a2 = { .alarm_count = 1000000 };
    uint64_t cnt = 0;
    setup();
    vhal__vclock_enable();
    run_until(1000000);
    g_esp_t = g_rtos_t = g_gpt_auto = g_gpt_manual = 0;

    CHECK_EQ(esp_timer_create(&ea, &et), ESP_OK);
    CHECK_EQ(esp_timer_start_periodic(et, 50000), ESP_OK);           /* 20 Hz */
    CHECK_EQ(esp_timer_start_periodic(et, 50000), ESP_ERR_INVALID_STATE);
    rt = xTimerCreate("rt", pdMS_TO_TICKS(100), pdTRUE, (void *)7, rtos_cb);
    CHECK(pvTimerGetTimerID(rt) == (void *)7);
    CHECK_EQ(xTimerStart(rt, 0), pdPASS);
    CHECK_EQ(gptimer_new_timer(&gc, &g1), ESP_OK);
    CHECK_EQ(gptimer_start(g1), ESP_ERR_INVALID_STATE);              /* chưa enable */
    CHECK_EQ(gptimer_register_event_callbacks(g1, &cb1, NULL), ESP_OK);
    CHECK_EQ(gptimer_set_alarm_action(g1, &a1), ESP_OK);
    CHECK_EQ(gptimer_enable(g1), ESP_OK);
    CHECK_EQ(gptimer_start(g1), ESP_OK);                             /* 100 Hz */
    gptimer_new_timer(&gc, &g2);
    gptimer_register_event_callbacks(g2, &cb2, NULL);
    gptimer_set_alarm_action(g2, &a2);
    gptimer_enable(g2);
    gptimer_start(g2);                                                /* 1 Hz, tự đặt mốc */

    vTaskDelay(pdMS_TO_TICKS(3000) + 1);                              /* 3,01 s */
    CHECK_EQ(g_esp_t, 60);
    CHECK_EQ(g_rtos_t, 30);
    CHECK_EQ(g_gpt_auto, 301);
    CHECK_EQ(g_gpt_manual, 3);
    gptimer_get_raw_count(g2, &cnt);
    CHECK(cnt >= 3010000 && cnt <= 3011000);                          /* không nạp lại: đếm tiếp */
    CHECK_EQ(xTimerIsTimerActive(rt), pdTRUE);
    xTimerStop(rt, 0);
    esp_timer_stop(et);
    gptimer_stop(g1);
    gptimer_stop(g2);
    vTaskDelay(pdMS_TO_TICKS(500));
    CHECK_EQ(g_esp_t, 60);
    CHECK_EQ(g_rtos_t, 30);
    CHECK_EQ(g_gpt_auto, 301);
    CHECK_EQ(esp_timer_delete(et), ESP_OK);
}

static void test_i2c_idf(void)
{
    i2c_config_t c = { .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22,
                       .sda_pullup_en = 1, .scl_pullup_en = 1, .master.clk_speed = 400000 };
    uint8_t reg = 0, b[2] = {0, 0};
    i2c_cmd_handle_t cmd;
    i2c_master_bus_config_t bc = { .i2c_port = I2C_NUM_0, .sda_io_num = 21, .scl_io_num = 22 };
    i2c_master_bus_handle_t bus;
    i2c_device_config_t dc = { .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = 0x48, .scl_speed_hz = 100000 };
    i2c_master_dev_handle_t dev;
    setup();
    /* Chưa cài driver -> lỗi như IDF */
    CHECK_EQ(i2c_master_write_to_device(I2C_NUM_0, 0x48, &reg, 1, 10), ESP_FAIL);
    CHECK_EQ(i2c_param_config(I2C_NUM_0, &c), ESP_OK);
    CHECK_EQ(i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0), ESP_OK);
    CHECK_EQ(i2c_master_write_read_device(I2C_NUM_0, 0x48, &reg, 1, b, 2, 10), ESP_OK);
    CHECK_EQ(b[0], 0x19);
    CHECK_EQ(i2c_master_write_to_device(I2C_NUM_0, 0x50, &reg, 1, 10), ESP_FAIL);   /* NACK */
    /* cmd link: START addr|W reg START addr|R read2 STOP */
    b[0] = b[1] = 0xEE;
    cmd = i2c_cmd_link_create();
    i2c_master_start(cmd);
    i2c_master_write_byte(cmd, (0x48 << 1) | I2C_MASTER_WRITE, true);
    i2c_master_write_byte(cmd, 0x00, true);
    i2c_master_start(cmd);
    i2c_master_write_byte(cmd, (0x48 << 1) | I2C_MASTER_READ, true);
    i2c_master_read(cmd, b, 1, I2C_MASTER_ACK);
    i2c_master_read_byte(cmd, b + 1, I2C_MASTER_NACK);
    i2c_master_stop(cmd);
    CHECK_EQ(i2c_master_cmd_begin(I2C_NUM_0, cmd, 10), ESP_OK);
    i2c_cmd_link_delete(cmd);
    CHECK_EQ(b[0], 0x19);
    CHECK_EQ(b[1], 0x00);
    /* Driver mới */
    CHECK_EQ(i2c_new_master_bus(&bc, &bus), ESP_OK);
    CHECK_EQ(i2c_master_probe(bus, 0x3C, 10), ESP_OK);
    CHECK_EQ(i2c_master_probe(bus, 0x3D, 10), ESP_ERR_NOT_FOUND);
    CHECK_EQ(i2c_master_bus_add_device(bus, &dc, &dev), ESP_OK);
    b[0] = 0;
    CHECK_EQ(i2c_master_transmit_receive(dev, &reg, 1, b, 2, 10), ESP_OK);
    CHECK_EQ(b[0], 0x19);
    /* Sai chân -> NACK + gợi ý */
    bc.sda_io_num = 4;
    i2c_new_master_bus(&bc, &bus);
    CHECK_EQ(i2c_master_probe(bus, 0x3C, 10), ESP_ERR_NOT_FOUND);
    CHECK(strstr(g_warn, "GPIO21") != NULL);
}

static void test_buzzer_tm_idf(void)
{
    ledc_timer_config_t lt = { .speed_mode = LEDC_LOW_SPEED_MODE, .duty_resolution = LEDC_TIMER_10_BIT,
                               .timer_num = LEDC_TIMER_1, .freq_hz = 523, .clk_cfg = LEDC_AUTO_CLK };
    ledc_channel_config_t lc = { .gpio_num = 32, .speed_mode = LEDC_LOW_SPEED_MODE, .channel = LEDC_CHANNEL_3,
                                 .timer_sel = LEDC_TIMER_1, .duty = 512 };
    gpio_config_t od = { .pin_bit_mask = (1ULL << 16) | (1ULL << 17), .mode = GPIO_MODE_INPUT_OUTPUT_OD,
                         .pull_up_en = GPIO_PULLUP_ENABLE };
    int i, k, acks = 0;
    static const uint8_t frames[3][6] = { {1, 0x40}, {5, 0xC0, 0x3F, 0x06, 0x5B, 0x4F}, {1, 0x8F} };
    setup();
    CHECK_EQ(ledc_timer_config(&lt), ESP_OK);
    CHECK_EQ(ledc_channel_config(&lc), ESP_OK);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":523,") != NULL);   /* nốt Đô (C5) */
    ledc_set_freq(LEDC_LOW_SPEED_MODE, LEDC_TIMER_1, 659);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":659,") != NULL);
    ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_3, 0);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_3);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":0,") != NULL);
    /* TM1637 bit-bang bằng gpio_set_level trên chân open-drain */
    gpio_set_level(16, 1);
    gpio_set_level(17, 1);
    gpio_config(&od);
    for (k = 0; k < 3; k++) {
        gpio_set_level(17, 0);                                   /* START */
        for (i = 1; i <= frames[k][0]; i++) {
            int bit;
            for (bit = 0; bit < 8; bit++) {
                gpio_set_level(16, 0);
                gpio_set_level(17, (frames[k][i] >> bit) & 1);
                gpio_set_level(16, 1);
            }
            gpio_set_level(16, 0);
            gpio_set_level(17, 1);
            gpio_set_level(16, 1);
            if (gpio_get_level(17) == 0) acks++;
            gpio_set_level(16, 0);
        }
        gpio_set_level(17, 0);                                   /* STOP */
        gpio_set_level(16, 1);
        gpio_set_level(17, 1);
    }
    CHECK_EQ(acks, 7);
    CHECK(strstr(g_out, "{\"type\":\"seg7\",\"data\":\"3f065b4f\",\"on\":1,") != NULL);
    CHECK(g_warn[0] == 0);
}

int main(void)
{
    struct { const char *name; void (*fn)(void); } t[] = {
        {"gpio", test_gpio}, {"buttons", test_buttons}, {"isr", test_isr},
        {"freertos", test_freertos}, {"ledc_adc", test_ledc_adc}, {"uart_log", test_uart_log},
        {"i2c_idf", test_i2c_idf}, {"buzzer_tm1637", test_buzzer_tm_idf}, {"timers_virtual", test_timers_virtual},
    };
    size_t i;
    for (i = 0; i < sizeof t / sizeof t[0]; i++) {
        int before = g_failures;
        t[i].fn();
        printf("[%s] %s\n", g_failures == before ? " OK " : "FAIL", t[i].name);
    }
    printf("\n%d checks, %d failures\n", g_checks, g_failures);
    return g_failures != 0;
}
