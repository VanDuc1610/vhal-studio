/*
 * 02_button_pwm_adc — Raspberry Pi Pico 2 (RP2350) · Pico SDK (M4, PROJECT_SPEC 39.3)
 *
 *  - Nút GP16 (kéo lên trong chip, nhấn = 0) — ngắt cạnh xuống: mỗi lần nhấn đảo LED GP14.
 *  - Biến trở GP26 (ADC0, 12 bit) -> độ sáng LED GP15 (PWM slice 7 kênh B, wrap 4095).
 *  - In "ADC=..." mỗi 300 ms.
 */
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/pwm.h"

#define BTN_PIN 16
#define LED_TOGGLE 14
#define LED_PWM 15
#define POT_PIN 26

static volatile bool s_pressed;

static void on_button(uint gpio, uint32_t events)
{
    if (gpio == BTN_PIN && (events & GPIO_IRQ_EDGE_FALL)) s_pressed = true;
}

int main(void)
{
    stdio_init_all();
    gpio_init(LED_TOGGLE);
    gpio_set_dir(LED_TOGGLE, GPIO_OUT);
    gpio_init(BTN_PIN);
    gpio_set_dir(BTN_PIN, GPIO_IN);
    gpio_pull_up(BTN_PIN);
    gpio_set_irq_enabled_with_callback(BTN_PIN, GPIO_IRQ_EDGE_FALL, true, on_button);

    adc_init();
    adc_gpio_init(POT_PIN);
    adc_select_input(0);

    gpio_set_function(LED_PWM, GPIO_FUNC_PWM);
    uint slice = pwm_gpio_to_slice_num(LED_PWM);
    pwm_set_wrap(slice, 4095);
    pwm_set_enabled(slice, true);
    printf("02_button_pwm_adc: nut GP16 dao LED GP14, bien tro GP26 -> LED GP15\n");

    bool led = false;
    uint32_t last_print = 0, last_press = 0;
    while (true) {
        uint32_t now = to_ms_since_boot(get_absolute_time());
        if (s_pressed) {
            s_pressed = false;
            if (now - last_press > 50) {                 /* chống dội */
                led = !led;
                gpio_put(LED_TOGGLE, led);
                printf(led ? "LED GP14 ON\n" : "LED GP14 OFF\n");
            }
            last_press = now;
        }
        uint16_t raw = adc_read();
        pwm_set_gpio_level(LED_PWM, raw);
        if (now - last_print >= 300) {
            last_print = now;
            printf("ADC=%u\n", raw);
        }
        sleep_ms(10);
    }
}
