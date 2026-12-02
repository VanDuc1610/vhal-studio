/* Code mẫu — Lab 05 (board generic) */
#include "vhal.h"

static const uint8_t DIGITS[10] = { 0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F };

/* TODO: Ngắt timer đảo LED0 mỗi 500 ms. */

/* TODO: Đọc LM75 (@0x48, thanh ghi 0) -> nhiệt độ × 10, xử lý cả số âm. */

/* TODO: Hiện t10 dạng " 25.5" / " -5.5" (dấu chấm = bit7 chữ số 2). */

int main(void)
{
    vhal_init();

    /* TODO: Timer 500 ms; vòng lặp đọc nhiệt độ mỗi 100 ms, hiện số, báo động > 30,0 °C. */
}
