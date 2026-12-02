/* Code mẫu — Lab 03 (Raspberry Pi Pico / Pico 2 · Pico SDK)
 * ADC0 = GP26 (12 bit, 0..4095), LED0 = GP25 (PWM slice 4 kênh B, wrap 255), UART0 (stdio). */
#include <string.h>
#include "pico/stdlib.h"
#include "hardware/adc.h"
#include "hardware/pwm.h"

#define LED_PIN PICO_DEFAULT_LED_PIN
#define POT_PIN 26

int main(void)
{
    stdio_init_all();
    adc_init();
    adc_gpio_init(POT_PIN);
    adc_select_input(0);
    gpio_set_function(LED_PIN, GPIO_FUNC_PWM);
    uint slice = pwm_gpio_to_slice_num(LED_PIN);
    pwm_set_wrap(slice, 255);
    pwm_set_enabled(slice, true);

    /* TODO: Mỗi ~10 ms: mức PWM = ADC0 >> 4; lệnh UART "adc" -> in "ADC0=<giá trị>". */
    while (true) {
        sleep_ms(10);
    }
}
