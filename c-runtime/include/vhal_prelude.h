/*
 * vhal_prelude.h — Được bridge tự chèn trước code người dùng (-include).
 *
 * Chuyển printf/puts/putchar sang UART ảo, giống board thật đã "retarget"
 * printf ra UART (USART2 trên Nucleo, UART0 trên ESP32). Không dùng
 * fprintf(stdout, ...) / fwrite(..., stdout): sẽ làm hỏng luồng JSON Lines.
 */
#ifndef VHAL_PRELUDE_H
#define VHAL_PRELUDE_H

#include <stdio.h>
#include "vhal.h"

#undef printf
#undef puts
#undef putchar
#define printf  vhal_printf
#define puts    vhal_puts
#define putchar vhal_putchar

#endif /* VHAL_PRELUDE_H */
