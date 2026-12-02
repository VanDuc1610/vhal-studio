/*
 * test_stm32.c — Unit test shim STM32F4 HAL (build với board nucleo_f446re).
 * Chạy: python c-runtime/tests/check_boards.py --only nucleo_f446re
 */
#include "stm32f4xx.h"
#include "vhal_internal.h"

#include <stdio.h>
#include <string.h>

static int g_checks, g_failures;
#define CHECK(c) do { g_checks++; if (!(c)) { g_failures++; printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define CHECK_EQ(a, b) do { long a_ = (long)(a), b_ = (long)(b); g_checks++; if (a_ != b_) { g_failures++; \
    printf("  FAIL %s:%d: %s == %ld, expected %ld\n", __FILE__, __LINE__, #a, a_, b_); } } while (0)

static char g_out[65536];
static size_t g_out_len;
static char g_warn[4096];

static void sink(const char *line, size_t len, void *ctx)
{
    (void)ctx;
    if (g_out_len + len < sizeof g_out) { memcpy(g_out + g_out_len, line, len); g_out_len += len; g_out[g_out_len] = 0; }
}
static void warn_sink(const char *msg, void *ctx)
{
    (void)ctx;
    strncat(g_warn, msg, sizeof g_warn - strlen(g_warn) - 2);
    strcat(g_warn, "\n");
}
static void reset_capture(void) { g_out_len = 0; g_out[0] = 0; g_warn[0] = 0; }
static void feed(const char *s) { vhal__process_line(s, strlen(s)); }
static void btn(int id, int st) { char b[64]; snprintf(b, sizeof b, "{\"type\":\"btn\",\"id\":%d,\"state\":%d}", id, st); feed(b); }

static int g_exti_calls;
static uint16_t g_exti_pin;
void HAL_GPIO_EXTI_Callback(uint16_t GPIO_Pin) { g_exti_calls++; g_exti_pin = GPIO_Pin; }

static void setup(void)
{
    vhal__test_init();
    vhal__set_sink(sink, NULL);
    vhal__set_warn_sink(warn_sink, NULL);
    reset_capture();
    HAL_Init();   /* vhal_init() đã được đánh dấu -> không chạm stdin */
}

static void gpio_init(GPIO_TypeDef *port, uint32_t pin, uint32_t mode, uint32_t pull)
{
    GPIO_InitTypeDef g = {0};
    g.Pin = pin; g.Mode = mode; g.Pull = pull; g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(port, &g);
}

static void test_gpio_output(void)
{
    setup();
    gpio_init(GPIOA, GPIO_PIN_5, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    CHECK_EQ(vhal__gpio_state(0), 0);                     /* Init xuất mức ODR hiện tại */
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);
    CHECK_EQ(vhal__gpio_state(0), 1);
    CHECK(strstr(g_out, "\"pin\":0,\"val\":1") != NULL);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_5), GPIO_PIN_SET);
    HAL_GPIO_TogglePin(GPIOA, GPIO_PIN_5);
    CHECK_EQ(vhal__gpio_state(0), 0);
    CHECK((GPIOA->ODR & GPIO_PIN_5) == 0);

    /* Nhiều chân một lần: PA5 (LED0) + PA6 (LED1) */
    gpio_init(GPIOA, GPIO_PIN_6, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5 | GPIO_PIN_6, GPIO_PIN_SET);
    CHECK_EQ(vhal__gpio_state(0), 1);
    CHECK_EQ(vhal__gpio_state(1), 1);

    /* LED7 = PB10 */
    gpio_init(GPIOB, GPIO_PIN_10, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_10, GPIO_PIN_SET);
    CHECK_EQ(vhal__gpio_state(7), 1);
}

static void test_gpio_not_configured_and_unmapped(void)
{
    setup();
    /* PA7 (LED2) chưa HAL_GPIO_Init -> như phần cứng thật: không sáng + cảnh báo */
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, GPIO_PIN_SET);
    CHECK_EQ(vhal__gpio_state(2), -1);
    CHECK(strstr(g_warn, "PA7") == NULL);                 /* hoãn: có thể Init ngay sau */
    HAL_Delay(1);                                         /* chương trình đã chạy mà vẫn chưa Init */
    CHECK(strstr(g_warn, "PA7 chua duoc cau hinh OUTPUT") != NULL);

    /* Mẫu CubeMX: ghi mức đầu TRƯỚC HAL_GPIO_Init -> hợp lệ, không cảnh báo,
     * mức đã chốt trong ODR xuất ra ngay khi Init (PC7 = LED4). */
    reset_capture();
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_7, GPIO_PIN_SET);
    CHECK_EQ(vhal__gpio_state(4), -1);
    gpio_init(GPIOC, GPIO_PIN_7, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    CHECK_EQ(vhal__gpio_state(4), 1);
    HAL_Delay(1);
    (void)HAL_GetTick();
    CHECK(strstr(g_warn, "PC7") == NULL);

    /* PB7 không nối gì: cảnh báo đúng 1 lần */
    reset_capture();
    gpio_init(GPIOB, GPIO_PIN_7, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_7, GPIO_PIN_RESET);
    CHECK(strstr(g_warn, "PB7 khong noi") != NULL);
    CHECK(strstr(strstr(g_warn, "PB7") + 1, "PB7") == NULL);
    /* không có tin gpio của LED (H2: chỉ còn gpio_cfg báo chế độ chân) */
    CHECK(strstr(g_out, "\"type\":\"gpio\"") == NULL);
}

static void test_buttons_polarity(void)
{
    setup();
    /* B1 (PC13), NOPULL: board có kéo lên -> active-low */
    gpio_init(GPIOC, GPIO_PIN_13, GPIO_MODE_INPUT, GPIO_NOPULL);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13), GPIO_PIN_SET);
    btn(0, 1);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13), GPIO_PIN_RESET);
    btn(0, 0);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_13), GPIO_PIN_SET);

    /* D2 (PA10) PULLDOWN -> active-high; PULLUP -> active-low */
    gpio_init(GPIOA, GPIO_PIN_10, GPIO_MODE_INPUT, GPIO_PULLDOWN);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10), GPIO_PIN_RESET);
    btn(1, 1);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10), GPIO_PIN_SET);
    gpio_init(GPIOA, GPIO_PIN_10, GPIO_MODE_INPUT, GPIO_PULLUP);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10), GPIO_PIN_RESET);
    btn(1, 0);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10), GPIO_PIN_SET);

    /* D4 (PB5) chưa Init: reset = input floating, NOPULL mặc định active-high */
    btn(3, 1);
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_5), GPIO_PIN_SET);
}

static void test_exti(void)
{
    setup();
    g_exti_calls = 0;
    gpio_init(GPIOC, GPIO_PIN_13, GPIO_MODE_IT_FALLING, GPIO_NOPULL);
    btn(0, 1);                                   /* nhấn = cạnh xuống, nhưng NVIC chưa bật */
    CHECK_EQ(g_exti_calls, 0);
    CHECK(strstr(g_warn, "HAL_NVIC_EnableIRQ(EXTI15_10_IRQn)") != NULL);
    btn(0, 0);

    HAL_NVIC_EnableIRQ(EXTI15_10_IRQn);
    btn(0, 1);
    CHECK_EQ(g_exti_calls, 1);
    CHECK_EQ(g_exti_pin, GPIO_PIN_13);
    btn(0, 0);                                   /* cạnh lên: không gọi */
    CHECK_EQ(g_exti_calls, 1);
    btn(0, 0);                                   /* không đổi: không gọi */
    CHECK_EQ(g_exti_calls, 1);

    /* PA10 RISING_FALLING + pull-down, EXTI15_10 đã bật */
    gpio_init(GPIOA, GPIO_PIN_10, GPIO_MODE_IT_RISING_FALLING, GPIO_PULLDOWN);
    btn(1, 1);
    btn(1, 0);
    CHECK_EQ(g_exti_calls, 3);
    CHECK_EQ(g_exti_pin, GPIO_PIN_10);
}

static void test_uart(void)
{
    UART_HandleTypeDef h = {0};
    uint8_t buf[8] = {0};
    setup();
    h.Instance = USART2;
    h.Init.BaudRate = 115200;
    CHECK_EQ(HAL_UART_Init(&h), HAL_OK);
    CHECK_EQ(HAL_UART_Transmit(&h, (const uint8_t *)"hi\r\n", 4, 100), HAL_OK);
    CHECK(strstr(g_out, "\"text\":\"hi\\r\\n\"") != NULL);

    CHECK_EQ(HAL_UART_Receive(&h, buf, 3, 20), HAL_TIMEOUT);
    feed("{\"type\":\"uart_rx\",\"text\":\"abc\"}");
    CHECK_EQ(HAL_UART_Receive(&h, buf, 3, 20), HAL_OK);
    CHECK(memcmp(buf, "abc", 3) == 0);

    reset_capture();
    h.Instance = USART1;
    HAL_UART_Init(&h);
    CHECK(strstr(g_warn, "USART1 khong noi") != NULL);
    HAL_UART_Transmit(&h, (const uint8_t *)"x", 1, 10);
    /* không có chữ lên Serial Monitor (H2: chỉ còn uart_cfg báo baud, tx/rx rỗng vì không có dây) */
    CHECK(strstr(g_out, "\"text\"") == NULL);
    CHECK(strstr(g_out, "\"type\":\"uart_cfg\",\"port\":\"USART1\",\"tx\":\"\"") != NULL);
}

static void test_adc(void)
{
    ADC_HandleTypeDef h = {0};
    ADC_ChannelConfTypeDef c = {0};
    setup();
    h.Instance = ADC1;
    h.Init.Resolution = ADC_RESOLUTION_12B;
    HAL_ADC_Init(&h);
    c.Channel = ADC_CHANNEL_1;
    HAL_ADC_ConfigChannel(&h, &c);
    feed("{\"type\":\"adc\",\"ch\":1,\"val\":3000}");
    HAL_ADC_Start(&h);
    CHECK_EQ(HAL_ADC_PollForConversion(&h, 10), HAL_OK);
    CHECK_EQ(HAL_ADC_GetValue(&h), 3000);
    h.Init.Resolution = ADC_RESOLUTION_8B;
    CHECK_EQ(HAL_ADC_GetValue(&h), 3000 >> 4);
    c.Channel = ADC_CHANNEL_5;
    HAL_ADC_ConfigChannel(&h, &c);
    CHECK_EQ(HAL_ADC_GetValue(&h), 0);
    CHECK(strstr(g_warn, "ADC_CHANNEL_5") != NULL);
}

static void test_rcc_and_pwm(void)
{
    RCC_OscInitTypeDef o = {0};
    RCC_ClkInitTypeDef k = {0};
    TIM_HandleTypeDef t = {0};
    TIM_OC_InitTypeDef oc = {0};
    uint32_t c1, c2;
    setup();
    CHECK_EQ(HAL_RCC_GetHCLKFreq(), 16000000);            /* mặc định HSI */
    o.OscillatorType = RCC_OSCILLATORTYPE_HSI;
    o.PLL.PLLState = RCC_PLL_ON; o.PLL.PLLSource = RCC_PLLSOURCE_HSI;
    o.PLL.PLLM = 8; o.PLL.PLLN = 180; o.PLL.PLLP = RCC_PLLP_DIV2; o.PLL.PLLQ = 2; o.PLL.PLLR = 2;
    CHECK_EQ(HAL_RCC_OscConfig(&o), HAL_OK);
    k.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    k.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    k.AHBCLKDivider = RCC_SYSCLK_DIV1; k.APB1CLKDivider = RCC_HCLK_DIV4; k.APB2CLKDivider = RCC_HCLK_DIV2;
    CHECK_EQ(HAL_RCC_ClockConfig(&k, FLASH_LATENCY_5), HAL_OK);
    CHECK_EQ(HAL_RCC_GetHCLKFreq(), 180000000);
    CHECK_EQ(HAL_RCC_GetPCLK1Freq(), 45000000);
    CHECK_EQ(HAL_RCC_GetPCLK2Freq(), 90000000);
    CHECK_EQ(SystemCoreClock, 180000000);

    /* TIM2 (APB1 timer clock = 90 MHz) -> 1 MHz */
    t.Instance = TIM2;
    t.Init.Prescaler = 89;
    t.Init.Period = 999;
    HAL_TIM_PWM_Init(&t);
    oc.OCMode = TIM_OCMODE_PWM1; oc.Pulse = 500; oc.OCPolarity = TIM_OCPOLARITY_HIGH;
    HAL_TIM_PWM_ConfigChannel(&t, &oc, TIM_CHANNEL_1);
    CHECK_EQ(vhal__pwm_state(0), -1);                     /* chưa Start */
    HAL_TIM_PWM_Start(&t, TIM_CHANNEL_1);
    CHECK_EQ(vhal__pwm_state(0), 128);                    /* 500/1000 -> 127.5 làm tròn */
    __HAL_TIM_SET_COMPARE(&t, TIM_CHANNEL_1, 1000);
    CHECK_EQ(vhal__pwm_state(0), 255);
    __HAL_TIM_SET_COMPARE(&t, TIM_CHANNEL_1, 0);
    CHECK_EQ(vhal__pwm_state(0), 0);
    __HAL_TIM_SET_AUTORELOAD(&t, 99);
    __HAL_TIM_SET_COMPARE(&t, TIM_CHANNEL_1, 25);
    CHECK_EQ(vhal__pwm_state(0), 64);

    /* Ghi GPIO lên chân đang PWM bị bỏ qua (chân thuộc timer) */
    gpio_init(GPIOA, GPIO_PIN_6, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    HAL_TIM_PWM_Stop(&t, TIM_CHANNEL_1);
    CHECK_EQ(vhal__pwm_state(0), 0);

    /* Bộ đếm: 1 MHz -> sau ~20 ms đếm ~20000 (ARR lớn) */
    __HAL_TIM_SET_AUTORELOAD(&t, 0xFFFFFFFFU);
    HAL_TIM_Base_Start(&t);
    __HAL_TIM_SET_COUNTER(&t, 0);
    c1 = __HAL_TIM_GET_COUNTER(&t);
    HAL_Delay(20);
    c2 = __HAL_TIM_GET_COUNTER(&t);
    CHECK(c2 - c1 >= 19000 && c2 - c1 <= 60000);

    /* TIM3_CH1 -> PA6 (LED1) khi không cấu hình AF */
    {
        TIM_HandleTypeDef t3 = {0};
        t3.Instance = TIM3; t3.Init.Period = 254;
        HAL_TIM_PWM_Init(&t3);
        oc.Pulse = 255;
        HAL_TIM_PWM_ConfigChannel(&t3, &oc, TIM_CHANNEL_1);
        HAL_TIM_PWM_Start(&t3, TIM_CHANNEL_1);
        CHECK_EQ(vhal__pwm_state(1), 255);
    }
}

static void test_hal_delay_tick(void)
{
    uint32_t t0;
    setup();
    t0 = HAL_GetTick();
    HAL_Delay(30);
    CHECK(HAL_GetTick() - t0 >= 31);
}

static void test_printf_prelude_path(void)
{
    setup();
    vhal_printf("x=%d\r\n", 42);
    CHECK(strstr(g_out, "\"text\":\"x=42\\r\\n\"") != NULL);
    reset_capture();
    vhal_printf("prompt> ");                     /* chưa có '\n' -> chưa gửi */
    CHECK_EQ(g_out_len, 0);
    HAL_Delay(1);                                /* delay xả buffer */
    CHECK(strstr(g_out, "prompt> ") != NULL);
}

/* ---- Giai đoạn C ---------------------------------------------------------- */

static uint32_t tim_clk_hz(void)    /* TIM2/3 trên APB1 */
{
    uint32_t p1 = HAL_RCC_GetPCLK1Freq();
    return p1 == HAL_RCC_GetHCLKFreq() ? p1 : p1 * 2U;
}

static volatile int g_tim_calls;
static TIM_HandleTypeDef *volatile g_tim_seen;
void HAL_TIM_PeriodElapsedCallback(TIM_HandleTypeDef *htim) { g_tim_calls++; g_tim_seen = htim; }

static volatile int g_systicks;
void SysTick_Handler(void) { g_systicks++; }

static void run_until(long ms)
{
    char b[64];
    snprintf(b, sizeof b, "{\"type\":\"run\",\"until\":%ld}", ms);
    feed(b);
}

static void test_tim_interrupt_virtual(void)
{
    TIM_HandleTypeDef h;
    setup();
    vhal__vclock_enable();
    run_until(1000000);
    memset(&h, 0, sizeof h);
    h.Instance = TIM2;
    h.Init.Prescaler = tim_clk_hz() / 1000000U - 1U;    /* 1 MHz */
    h.Init.Period = 999;                                  /* -> 1 kHz */
    CHECK_EQ(HAL_TIM_Base_Init(&h), HAL_OK);
    g_tim_calls = 0;
    CHECK_EQ(HAL_TIM_Base_Start_IT(&h), HAL_OK);
    HAL_Delay(99);                                        /* = 100 ms */
    CHECK(g_tim_calls == 100 || g_tim_calls == 99);
    CHECK(g_tim_seen == &h);
    __HAL_TIM_SET_AUTORELOAD(&h, 9999);                   /* -> 100 Hz, áp dụng ngay */
    g_tim_calls = 0;
    HAL_Delay(199);
    CHECK(g_tim_calls == 20 || g_tim_calls == 19);
    CHECK_EQ(HAL_TIM_Base_Stop_IT(&h), HAL_OK);
    g_tim_calls = 0;
    HAL_Delay(100);
    CHECK_EQ(g_tim_calls, 0);
}

static void test_systick_virtual(void)
{
    /* chạy sau test_tim_interrupt_virtual: đồng hồ ảo vẫn bật */
    g_systicks = 0;
    CHECK_EQ(SysTick_Config(SystemCoreClock / 1000U), 0);
    HAL_Delay(49);
    CHECK(g_systicks == 50 || g_systicks == 49);
    CHECK(SysTick_Config(0x02000000U) != 0);              /* > 24 bit */
}

static void test_i2c_hal(void)
{
    I2C_HandleTypeDef hi2c;
    uint8_t buf[2], init_cmds[] = { 0xAE, 0xA1, 0xC8, 0x20, 0x00, 0x8D, 0x14, 0xAF };
    static uint8_t frame[1024];
    const char *o;
    setup();
    memset(&hi2c, 0, sizeof hi2c);
    hi2c.Instance = I2C1;
    hi2c.Init.ClockSpeed = 400000;
    CHECK_EQ(HAL_I2C_Init(&hi2c), HAL_OK);
    CHECK_EQ(HAL_I2C_IsDeviceReady(&hi2c, 0x48 << 1, 3, 10), HAL_OK);
    CHECK_EQ(HAL_I2C_IsDeviceReady(&hi2c, 0x50 << 1, 3, 10), HAL_ERROR);
    CHECK_EQ(HAL_I2C_Mem_Read(&hi2c, 0x48 << 1, 0x00, I2C_MEMADD_SIZE_8BIT, buf, 2, 100), HAL_OK);
    CHECK_EQ(buf[0], 0x19);                               /* 25,0 °C mặc định */
    CHECK_EQ(buf[1], 0x00);
    /* Lỗi kinh điển: địa chỉ 7 bit -> NACK + gợi ý */
    CHECK_EQ(HAL_I2C_Master_Transmit(&hi2c, 0x3C, buf, 1, 100), HAL_ERROR);
    CHECK_EQ(HAL_I2C_GetError(&hi2c), HAL_I2C_ERROR_AF);
    CHECK(strstr(g_warn, "0x78") != NULL);
    /* SSD1306 qua Mem_Write (control byte 0x00 = lệnh, 0x40 = dữ liệu) */
    CHECK_EQ(HAL_I2C_Mem_Write(&hi2c, 0x3C << 1, 0x00, I2C_MEMADD_SIZE_8BIT, init_cmds, sizeof init_cmds, 100), HAL_OK);
    memset(frame, 0, sizeof frame);
    frame[0] = 0x01;                                      /* pixel (0,0) */
    frame[1023] = 0x80;                                   /* pixel (127,63) */
    CHECK_EQ(HAL_I2C_Mem_Write(&hi2c, 0x3C << 1, 0x40, I2C_MEMADD_SIZE_8BIT, frame, sizeof frame, 100), HAL_OK);
    HAL_Delay(80);
    o = strstr(g_out, "\"type\":\"oled\"");
    CHECK(o != NULL);
    if (o) {
        const char *d = strstr(o, "\"data\":\"") + 8;
        CHECK(d[0] == '8' && d[1] == '0');                /* byte 0 = 0x80 -> (0,0) */
        CHECK(d[2046] == '0' && d[2047] == '1');          /* byte 1023 = 0x01 -> (127,63) */
    }
    hi2c.Instance = I2C2;
    CHECK_EQ(HAL_I2C_Master_Transmit(&hi2c, 0x78, buf, 1, 100), HAL_ERROR);
    CHECK(strstr(g_warn, "I2C1") != NULL);
}

static void test_buzzer(void)
{
    TIM_HandleTypeDef h;
    TIM_OC_InitTypeDef oc;
    GPIO_InitTypeDef g;
    setup();
    memset(&g, 0, sizeof g);
    g.Pin = GPIO_PIN_4; g.Mode = GPIO_MODE_AF_PP; g.Alternate = GPIO_AF2_TIM3;
    HAL_GPIO_Init(GPIOB, &g);
    memset(&h, 0, sizeof h);
    memset(&oc, 0, sizeof oc);
    h.Instance = TIM3;
    h.Init.Prescaler = tim_clk_hz() / 1000000U - 1U;
    h.Init.Period = 1000000U / 440U - 1U;                 /* ~440 Hz */
    HAL_TIM_PWM_Init(&h);
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = (h.Init.Period + 1U) / 2U;
    HAL_TIM_PWM_ConfigChannel(&h, &oc, TIM_CHANNEL_1);
    HAL_TIM_PWM_Start(&h, TIM_CHANNEL_1);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":440,") != NULL);
    CHECK_EQ(vhal__pwm_state(1), -1);                     /* PA6 (LED1) không bị đụng */
    __HAL_TIM_SET_COMPARE(&h, TIM_CHANNEL_1, 0);          /* duty 0 -> im */
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":0,") != NULL);
    HAL_TIM_PWM_Stop(&h, TIM_CHANNEL_1);
    reset_capture();
    gpio_init(GPIOB, GPIO_PIN_4, GPIO_MODE_OUTPUT_PP, GPIO_NOPULL);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_4, GPIO_PIN_SET);   /* buzzer chủ động */
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":2000,") != NULL);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_4, GPIO_PIN_RESET);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":0,") != NULL);
    CHECK(g_warn[0] == 0);
}

/* TM1637 bit-bang bằng HAL, chân open-drain (SET = thả = 1 nhờ kéo lên). */
#define TM_CLK(v) HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
#define TM_DIO(v) HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, (v) ? GPIO_PIN_SET : GPIO_PIN_RESET)
static int g_tm_acks;
static void tm_start(void) { TM_DIO(0); }
static void tm_stop(void) { TM_CLK(0); TM_DIO(0); TM_CLK(1); TM_DIO(1); }
static void tm_byte(uint8_t b)
{
    int i;
    for (i = 0; i < 8; i++) { TM_CLK(0); TM_DIO((b >> i) & 1); TM_CLK(1); }
    TM_CLK(0); TM_DIO(1); TM_CLK(1);
    if (HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_0) == GPIO_PIN_RESET) g_tm_acks++;
    TM_DIO(0); TM_CLK(0);
}

static void test_tm1637_hal(void)
{
    setup();
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_4, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0, GPIO_PIN_SET);
    gpio_init(GPIOA, GPIO_PIN_4, GPIO_MODE_OUTPUT_OD, GPIO_PULLUP);
    gpio_init(GPIOB, GPIO_PIN_0, GPIO_MODE_OUTPUT_OD, GPIO_PULLUP);
    g_tm_acks = 0;
    tm_start(); tm_byte(0x40); tm_stop();
    tm_start(); tm_byte(0xC0); tm_byte(0x06); tm_byte(0xDB); tm_byte(0x4F); tm_byte(0x66); tm_stop();
    tm_start(); tm_byte(0x8A); tm_stop();
    CHECK_EQ(g_tm_acks, 7);                               /* 1 + 5 + 1 byte */
    CHECK(strstr(g_out, "{\"type\":\"seg7\",\"data\":\"06db4f66\",\"on\":1,") != NULL);   /* "12:34" */
    CHECK(g_warn[0] == 0);
}


/* ---- Thanh ghi trực tiếp (PROJECT_SPEC 11.5) ------------------------------ */

static void test_registers(void)
{
    setup();
    if (!vhal_stm32_regs_install()) {
        /* Nền tảng không single-step được (VD Cygwin/MSYS POSIX, macOS, ARM): chế độ thăm dò
         * 1 ms không đảm bảo ngữ nghĩa từng lệnh -> bỏ qua phần này. */
        printf("  (bo qua: che do tham do, khong bat tung lenh)\n");
        return;
    }
    RCC->AHB1ENR = 0;
    /* Quên bật clock: ghi không có tác dụng + gợi ý */
    GPIOA->MODER |= GPIO_MODER_MODER7_0;
    CHECK((GPIOA->MODER & GPIO_MODER_MODER7) == 0);
    CHECK(strstr(g_warn, "GPIOA chua bat clock") != NULL);
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOCEN;
    GPIOA->MODER = (GPIOA->MODER & ~GPIO_MODER_MODER7) | GPIO_MODER_MODER7_0;   /* PA7 = LED2 output */
    GPIOA->ODR |= GPIO_ODR_OD7;
    CHECK_EQ(vhal__gpio_state(2), 1);
    CHECK((GPIOA->ODR & GPIO_ODR_OD7) != 0);
    GPIOA->ODR ^= GPIO_ODR_OD7;
    CHECK_EQ(vhal__gpio_state(2), 0);
    /* Hai lệnh BSRR liền nhau trên 2 chân: không được lỡ lệnh nào */
    GPIOA->MODER |= GPIO_MODER_MODER9_0;                 /* PA9 = LED5 */
    GPIOA->BSRR = GPIO_BSRR_BS7;
    GPIOA->BSRR = GPIO_BSRR_BS9;
    CHECK_EQ(vhal__gpio_state(2), 1);
    CHECK_EQ(vhal__gpio_state(5), 1);
    CHECK_EQ(GPIOA->BSRR, 0);                            /* thanh ghi chỉ ghi: đọc ra 0 */
    GPIOA->BSRR = GPIO_BSRR_BR7 | GPIO_BSRR_BR9;
    CHECK_EQ(vhal__gpio_state(2), 0);
    CHECK_EQ(vhal__gpio_state(5), 0);
    /* HAL và thanh ghi nhìn cùng một trạng thái */
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_7, GPIO_PIN_SET);
    CHECK((GPIOA->ODR & GPIO_ODR_OD7) != 0);
    GPIOA->BSRR = GPIO_BSRR_BR7;
    CHECK_EQ(HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_7), GPIO_PIN_RESET);
    /* IDR đọc nút B1 (PC13, active-low) tại đúng thời điểm đọc */
    GPIOC->MODER &= ~GPIO_MODER_MODER13;
    btn(0, 1);
    CHECK((GPIOC->IDR & GPIO_IDR_ID13) == 0);
    btn(0, 0);
    CHECK((GPIOC->IDR & GPIO_IDR_ID13) != 0);
    /* Ghi ODR chân LED chưa cấu hình output: cảnh báo hoãn tới lúc chạy */
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOBEN;
    reset_capture();
    GPIOB->ODR |= GPIO_ODR_OD6;                          /* PB6 = LED3, MODER chưa đặt */
    HAL_Delay(1);
    CHECK(strstr(g_warn, "PB6 chua cau hinh OUTPUT") != NULL);
    CHECK_EQ(vhal__gpio_state(3), -1);
}

static void test_systick_regs_virtual(void)
{
    /* chạy sau các test đồng hồ ảo: vẫn bật */
    uint32_t t0;
    int i;
    if (!vhal_stm32_regs_install()) return;
    SysTick->CTRL = 0;
    SysTick->LOAD = SystemCoreClock / 1000U - 1U;        /* 1 ms */
    SysTick->VAL = 0;
    SysTick->CTRL = SysTick_CTRL_CLKSOURCE_Msk | SysTick_CTRL_ENABLE_Msk;   /* không ngắt */
    t0 = HAL_GetTick();
    for (i = 0; i < 50; i++) {
        while (!(SysTick->CTRL & SysTick_CTRL_COUNTFLAG_Msk)) { }          /* delay kiểu bare-metal */
    }
    CHECK(HAL_GetTick() - t0 >= 49 && HAL_GetTick() - t0 <= 51);
    CHECK(SysTick->VAL <= SysTick->LOAD);
    g_systicks = 0;
    SysTick->CTRL = SysTick_CTRL_CLKSOURCE_Msk | SysTick_CTRL_TICKINT_Msk | SysTick_CTRL_ENABLE_Msk;
    HAL_Delay(19);
    CHECK(g_systicks >= 19 && g_systicks <= 21);
    SysTick->CTRL = 0;
    g_systicks = 0;
    HAL_Delay(10);
    CHECK_EQ(g_systicks, 0);
}

int main(void)
{
    struct { const char *name; void (*fn)(void); } t[] = {
        {"gpio_output", test_gpio_output},
        {"gpio_not_configured_unmapped", test_gpio_not_configured_and_unmapped},
        {"buttons_polarity", test_buttons_polarity},
        {"exti", test_exti},
        {"uart", test_uart},
        {"adc", test_adc},
        {"rcc_pwm_counter", test_rcc_and_pwm},
        {"hal_delay_tick", test_hal_delay_tick},
        {"printf_prelude", test_printf_prelude_path},
        {"i2c_hal", test_i2c_hal},
        {"buzzer", test_buzzer},
        {"tm1637_hal", test_tm1637_hal},
        {"tim_interrupt_virtual", test_tim_interrupt_virtual},
        {"registers", test_registers},
        {"systick_virtual", test_systick_virtual},
        {"systick_regs_virtual", test_systick_regs_virtual},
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
