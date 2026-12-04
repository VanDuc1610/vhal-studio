/*
 * test_vhal.c — Unit test cho vhal (không cần framework ngoài).
 *
 *   cd c-runtime
 *   gcc -std=c11 -Wall -Wextra -Iinclude tests/test_vhal.c src/vhal.c -o test_vhal [-pthread]
 *   ./test_vhal
 */
#include "vhal.h"
#include "vhal_port.h"
#include "../src/vhal_internal.h"
#include "vhal_devices.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static int g_checks;
static int g_failures;

#define CHECK(cond) do { \
    g_checks++; \
    if (!(cond)) { \
        g_failures++; \
        printf("  FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
    } \
} while (0)

#define CHECK_EQ_INT(a, b) do { \
    long a_ = (long)(a), b_ = (long)(b); \
    g_checks++; \
    if (a_ != b_) { \
        g_failures++; \
        printf("  FAIL %s:%d: %s == %ld, expected %ld\n", __FILE__, __LINE__, #a, a_, b_); \
    } \
} while (0)

#define CHECK_STR(a, b) do { \
    g_checks++; \
    if (strcmp((a), (b)) != 0) { \
        g_failures++; \
        printf("  FAIL %s:%d: \"%s\" != \"%s\"\n", __FILE__, __LINE__, (a), (b)); \
    } \
} while (0)

/* ---- Sink thu output thay cho stdout ------------------------------------ */

static char   g_out[16384];
static size_t g_out_len;
static int    g_out_lines;

static void capture_sink(const char *line, size_t len, void *ctx)
{
    (void)ctx;
    if (g_out_len + len < sizeof g_out) {
        memcpy(g_out + g_out_len, line, len);
        g_out_len += len;
        g_out[g_out_len] = '\0';
    }
    g_out_lines++;
}

static void capture_reset(void)
{
    g_out_len = 0;
    g_out[0] = '\0';
    g_out_lines = 0;
}

static void setup(void)
{
    vhal__test_init();
    vhal__set_sink(capture_sink, NULL);
    capture_reset();
}

static void feed(const char *line)
{
    vhal__process_line(line, strlen(line));
}

static int pixel_at(int x, int y)
{
    const uint8_t *fb = vhal__oled_buffer();
    return (fb[y * 16 + (x >> 3)] >> (7 - (x & 7))) & 1;
}

/* ======================================================================= */

static void test_json_escape(void)
{
    char out[128];
    const char in[] = "a\"b\\c\nd\re\tf";
    size_t n = vhal__json_escape(in, strlen(in), out, sizeof out);
    CHECK_STR(out, "a\\\"b\\\\c\\nd\\re\\tf");
    CHECK_EQ_INT(n, strlen("a\\\"b\\\\c\\nd\\re\\tf"));

    {   /* ký tự điều khiển khác -> \u00XX */
        const char ctl[] = { 'x', 0x01, 0x1f, 'y' };
        vhal__json_escape(ctl, sizeof ctl, out, sizeof out);
        CHECK_STR(out, "x\\u0001\\u001fy");
    }

    /* UTF-8 giữ nguyên */
    vhal__json_escape("Xin chào", strlen("Xin chào"), out, sizeof out);
    CHECK_STR(out, "Xin chào");

    /* Chuỗi rỗng */
    CHECK_EQ_INT(vhal__json_escape("", 0, out, sizeof out), 0);
    CHECK_STR(out, "");

    /* Không đủ chỗ: phải báo lỗi, không tràn */
    {
        char small[4];
        CHECK(vhal__json_escape("\n\n", 2, small, sizeof small) == VHAL_ESCAPE_ERROR);
        CHECK(vhal__json_escape("abc", 3, small, sizeof small) == 3);
        CHECK(vhal__json_escape("abcd", 4, small, sizeof small) == VHAL_ESCAPE_ERROR);
    }
}

static void test_json_unescape(void)
{
    char out[64];
    const char *s;

    s = "cmd\\n";
    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), 4);
    CHECK_STR(out, "cmd\n");

    s = "q\\\"\\\\\\/\\t\\r\\b\\f";
    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), 8);
    CHECK_STR(out, "q\"\\/\t\r\b\f");

    s = "\\u0041\\u00e9";                       /* A é */
    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), 3);
    CHECK_STR(out, "A\xC3\xA9");

    s = "\\u20AC";                              /* € */
    vhal__json_unescape(s, strlen(s), out, sizeof out);
    CHECK_STR(out, "\xE2\x82\xAC");

    s = "\\ud83d\\ude00";                       /* 😀 cặp surrogate */
    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), 4);
    CHECK_STR(out, "\xF0\x9F\x98\x80");

    s = "\\ud83dx";                             /* surrogate lẻ -> U+FFFD */
    vhal__json_unescape(s, strlen(s), out, sizeof out);
    CHECK_STR(out, "\xEF\xBF\xBDx");

    /* Escape sai */
    s = "bad\\q";   CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), -1);
    s = "end\\";    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), -1);
    s = "\\u12";    CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), -1);
    s = "\\uZZZZ";  CHECK_EQ_INT(vhal__json_unescape(s, strlen(s), out, sizeof out), -1);

    /* Không đủ chỗ */
    {
        char small[3];
        CHECK_EQ_INT(vhal__json_unescape("abc", 3, small, sizeof small), -1);
        CHECK_EQ_INT(vhal__json_unescape("ab", 2, small, sizeof small), 2);
    }

    /* Round-trip */
    {
        const char orig[] = "Line1\r\n\t\"quoted\" \\path\\ ok";
        char esc[128], back[128];
        size_t n = vhal__json_escape(orig, strlen(orig), esc, sizeof esc);
        CHECK(n != VHAL_ESCAPE_ERROR);
        CHECK_EQ_INT(vhal__json_unescape(esc, n, back, sizeof back), (long)strlen(orig));
        CHECK_STR(back, orig);
    }
}

static void test_uart_ring_buffer(void)
{
    uint8_t big[VHAL_UART_RX_SIZE + 100];
    size_t i;
    int ok;

    setup();
    CHECK_EQ_INT(vhal_uart_available(), 0);
    CHECK_EQ_INT(vhal_uart_read(), -1);

    CHECK_EQ_INT(vhal__uart_rx_push((const uint8_t *)"hello", 5), 5);
    CHECK_EQ_INT(vhal_uart_available(), 5);
    CHECK_EQ_INT(vhal_uart_read(), 'h');
    CHECK_EQ_INT(vhal_uart_read(), 'e');
    CHECK_EQ_INT(vhal_uart_available(), 3);
    CHECK_EQ_INT(vhal_uart_read(), 'l');
    CHECK_EQ_INT(vhal_uart_read(), 'l');
    CHECK_EQ_INT(vhal_uart_read(), 'o');
    CHECK_EQ_INT(vhal_uart_read(), -1);

    /* Byte 0xFF phải đọc ra 255, không phải -1 */
    {
        const uint8_t ff = 0xFF;
        vhal__uart_rx_push(&ff, 1);
        CHECK_EQ_INT(vhal_uart_read(), 255);
    }

    /* Tràn: chỉ nhận đúng dung lượng, phần dư bị bỏ */
    for (i = 0; i < sizeof big; i++) big[i] = (uint8_t)(i & 0xFF);
    CHECK_EQ_INT(vhal__uart_rx_push(big, sizeof big), VHAL_UART_RX_SIZE);
    CHECK_EQ_INT(vhal_uart_available(), VHAL_UART_RX_SIZE);
    CHECK_EQ_INT(vhal__uart_rx_push(big, 1), 0);
    ok = 1;
    for (i = 0; i < VHAL_UART_RX_SIZE; i++) {
        if (vhal_uart_read() != (int)(i & 0xFF)) ok = 0;
    }
    CHECK(ok);
    CHECK_EQ_INT(vhal_uart_available(), 0);

    /* Wrap-around: đẩy/đọc xen kẽ qua biên buffer nhiều lần */
    ok = 1;
    for (i = 0; i < 3 * VHAL_UART_RX_SIZE; i += 7) {
        uint8_t chunk[7];
        size_t k;
        for (k = 0; k < 7; k++) chunk[k] = (uint8_t)(i + k);
        if (vhal__uart_rx_push(chunk, 7) != 7) ok = 0;
        for (k = 0; k < 7; k++) {
            if (vhal_uart_read() != (int)(uint8_t)(i + k)) ok = 0;
        }
    }
    CHECK(ok);
    CHECK_EQ_INT(vhal_uart_available(), 0);
}

static void test_stdin_parser(void)
{
    setup();

    /* Button */
    feed("{\"type\":\"btn\",\"id\":0,\"state\":1}");
    CHECK_EQ_INT(vhal_button_read(0), 1);
    feed("{\"type\":\"btn\",\"id\":3,\"state\":1}\r\n");          /* CRLF */
    CHECK_EQ_INT(vhal_button_read(3), 1);
    feed("   {  \"state\" : 0 ,\t\"id\" : 0 , \"type\" : \"btn\" }   \n");  /* khoảng trắng, đảo thứ tự */
    CHECK_EQ_INT(vhal_button_read(0), 0);
    feed("{\"type\":\"btn\",\"id\":7,\"state\":1}");               /* F5: 8 nút (id 0..7) */
    CHECK_EQ_INT(vhal_button_read(7), 1);
    feed("{\"type\":\"btn\",\"id\":7,\"state\":0}");
    feed("{\"type\":\"btn\",\"id\":8,\"state\":1}");               /* id ngoài phạm vi */
    feed("{\"type\":\"btn\",\"id\":-1,\"state\":1}");
    CHECK_EQ_INT(vhal_button_read(8), 0);
    CHECK_EQ_INT(vhal_button_read(7), 0);
    CHECK_EQ_INT(vhal_button_read(1), 0);
    CHECK_EQ_INT(vhal_button_read(2), 0);
    feed("{\"type\":\"btn\",\"id\":\"1\",\"state\":1}");           /* id kiểu chuỗi */
    CHECK_EQ_INT(vhal_button_read(1), 0);
    feed("{\"type\":\"btn\",\"id\":2}");                          /* thiếu state */
    CHECK_EQ_INT(vhal_button_read(2), 0);

    /* ADC */
    CHECK_EQ_INT(vhal_adc_read(0), 0);
    feed("{\"type\":\"adc\",\"ch\":0,\"val\":2048}");
    CHECK_EQ_INT(vhal_adc_read(0), 2048);
    feed("{\"type\":\"adc\",\"ch\":1,\"val\":99999}");             /* clamp trên */
    CHECK_EQ_INT(vhal_adc_read(1), 4095);
    feed("{\"type\":\"adc\",\"ch\":1,\"val\":-5}");                /* clamp dưới */
    CHECK_EQ_INT(vhal_adc_read(1), 0);
    feed("{\"type\":\"adc\",\"ch\":0,\"val\":1000.7}");            /* số thực -> phần nguyên */
    CHECK_EQ_INT(vhal_adc_read(0), 1000);
    feed("{\"type\":\"adc\",\"ch\":3,\"val\":10}");                /* F5: 4 kênh (ch 0..3) */
    CHECK_EQ_INT(vhal_adc_read(3), 10);
    feed("{\"type\":\"adc\",\"ch\":4,\"val\":10}");                /* ch ngoài phạm vi: tin bị bỏ */
    CHECK_EQ_INT(vhal_adc_read(4), 2048);                           /* P1: kênh 4.. là trục joystick, mặc định giữa */
    feed("{\"type\":\"joystick\",\"id\":0,\"x\":4095,\"y\":7}");      /* P1 (31.3) */
    CHECK_EQ_INT(vhal_adc_read(4), 4095);
    CHECK_EQ_INT(vhal_adc_read(5), 7);
    feed("{\"type\":\"joystick\",\"id\":0,\"x\":5000,\"y\":9}");      /* một trường sai -> bỏ cả tin */
    CHECK_EQ_INT(vhal_adc_read(4), 4095);
    CHECK_EQ_INT(vhal_adc_read(5), 7);
    feed("{\"type\":\"joystick\",\"id\":2,\"x\":1}");                 /* id ngoài phạm vi */
    CHECK_EQ_INT(vhal_adc_read(8), 0);
    CHECK_EQ_INT(vhal_adc_read(0), 1000);

    /* Trường lạ / lồng nhau bị bỏ qua */
    feed("{\"type\":\"adc\",\"extra\":{\"a\":[1,{\"b\":\"}\"}]},\"ok\":true,\"n\":null,\"ch\":0,\"val\":7}");
    CHECK_EQ_INT(vhal_adc_read(0), 7);

    /* UART RX có escape */
    feed("{\"type\":\"uart_rx\",\"text\":\"cmd\\n\"}");
    CHECK_EQ_INT(vhal_uart_available(), 4);
    CHECK_EQ_INT(vhal_uart_read(), 'c');
    CHECK_EQ_INT(vhal_uart_read(), 'm');
    CHECK_EQ_INT(vhal_uart_read(), 'd');
    CHECK_EQ_INT(vhal_uart_read(), '\n');
    feed("{\"type\":\"uart_rx\",\"text\":\"a\\\"b\\\\c\\u0041\"}");
    {
        char got[8] = {0};
        int i = 0, c;
        while ((c = vhal_uart_read()) >= 0 && i < 7) got[i++] = (char)c;
        CHECK_STR(got, "a\"b\\cA");
    }

    /* Dòng rác: không crash, không đổi trạng thái */
    {
        static const char *junk[] = {
            "", " ", "\r\n", "not json", "{", "}", "[1,2,3]", "{\"type\":",
            "{\"type\":\"btn\",\"id\":1,\"state\":1", /* thiếu } */
            "{\"type\":\"btn\",\"id\":1,\"state\":1} trailing",
            "{\"type\":\"btn\" \"id\":1}", "{\"type\":\"btn\",,}",
            "{\"type\":\"uart_rx\",\"text\":\"bad\\x\"}",
            "{\"type\":\"uart_rx\",\"text\":\"unterminated}",
            "{\"type\":\"unknown\",\"id\":1,\"state\":1}",
            "{\"type\":123,\"id\":1,\"state\":1}",
            "{\"type\":\"btn\",\"id\":1,\"state\":tru}",
            "{\"type\":\"btn\",\"id\":-,\"state\":1}",
            "\xff\xfe\x00garbage",
            "{\"type\":\"adc\",\"x\":[[[[[[",
        };
        size_t i;
        for (i = 0; i < sizeof junk / sizeof junk[0]; i++) {
            feed(junk[i]);
        }
        vhal__process_line(NULL, 10);
        vhal__process_line("{}", 2);
        CHECK_EQ_INT(vhal_button_read(1), 0);
        CHECK_EQ_INT(vhal_adc_read(0), 7);
        CHECK_EQ_INT(vhal_uart_available(), 0);
    }

    /* Dòng rất dài toàn rác */
    {
        static char longline[20000];
        memset(longline, '{', sizeof longline);
        vhal__process_line(longline, sizeof longline);
        memset(longline, '"', sizeof longline);
        vhal__process_line(longline, sizeof longline);
        CHECK(1);
    }

    /* UTF-8 BOM ở đầu dòng */
    feed("\xEF\xBB\xBF{\"type\":\"btn\",\"id\":2,\"state\":1}");
    CHECK_EQ_INT(vhal_button_read(2), 1);
}

static void test_gpio_pwm(void)
{
    setup();
    CHECK_EQ_INT(vhal__gpio_state(0), -1);

    vhal_gpio_write(0, 1);
    CHECK_EQ_INT(vhal__gpio_state(0), 1);
    CHECK_EQ_INT(g_out_lines, 1);
    CHECK(strstr(g_out, "{\"type\":\"gpio\",\"pin\":0,\"val\":1,\"ts\":") == g_out);
    CHECK(g_out_len > 0 && g_out[g_out_len - 1] == '\n');

    vhal_gpio_write(0, 1);                  /* không đổi -> không phát */
    CHECK_EQ_INT(g_out_lines, 1);
    vhal_gpio_write(0, 5);                  /* khác 0 -> 1, vẫn không đổi */
    CHECK_EQ_INT(g_out_lines, 1);

    capture_reset();
    vhal_gpio_write(7, 0);                  /* lần đầu ghi 0 vẫn phải phát */
    CHECK_EQ_INT(g_out_lines, 1);
    CHECK(strstr(g_out, "\"pin\":7,\"val\":0") != NULL);
    CHECK_EQ_INT(vhal__gpio_state(7), 0);

    capture_reset();
    vhal_gpio_write(8, 1);                  /* pin sai -> bỏ qua */
    vhal_gpio_write(255, 1);
    CHECK_EQ_INT(g_out_lines, 0);
    CHECK_EQ_INT(vhal__gpio_state(8), -1);

    capture_reset();
    vhal_pwm_write(2, 128);
    CHECK_EQ_INT(vhal__pwm_state(2), 128);
    CHECK(strstr(g_out, "{\"type\":\"pwm\",\"pin\":2,\"duty\":128,\"ts\":") == g_out);
    vhal_pwm_write(2, 128);
    CHECK_EQ_INT(g_out_lines, 1);
    vhal_pwm_write(2, 255);
    CHECK_EQ_INT(g_out_lines, 2);
    vhal_pwm_write(9, 1);
    CHECK_EQ_INT(g_out_lines, 2);

    /* Đọc input id/ch sai */
    CHECK_EQ_INT(vhal_button_read(200), 0);
    CHECK_EQ_INT(vhal_adc_read(200), 0);
}

static void test_uart_print(void)
{
    setup();
    vhal_uart_print("hello\n");
    CHECK_EQ_INT(g_out_lines, 1);
    CHECK(strstr(g_out, "{\"type\":\"uart_tx\",\"text\":\"hello\\n\",\"ts\":") == g_out);

    capture_reset();
    vhal_uart_print("say \"hi\"\t\\o/\r\n");
    CHECK(strstr(g_out, "\"text\":\"say \\\"hi\\\"\\t\\\\o/\\r\\n\"") != NULL);

    capture_reset();
    vhal_uart_print("");
    vhal_uart_print(NULL);
    CHECK_EQ_INT(g_out_lines, 0);

    /* Chuỗi dài bị chia thành nhiều thông điệp, mỗi dòng 1 JSON */
    capture_reset();
    {
        static char longstr[1000];
        memset(longstr, 'x', sizeof longstr - 1);
        longstr[sizeof longstr - 1] = '\0';
        vhal_uart_print(longstr);
        CHECK(g_out_lines >= 4);
        {
            size_t i, newlines = 0, xs = 0;
            for (i = 0; i < g_out_len; i++) {
                if (g_out[i] == '\n') newlines++;
                if (g_out[i] == 'x') xs++;
            }
            CHECK_EQ_INT(newlines, g_out_lines);
            CHECK_EQ_INT(xs - 2 * (size_t)g_out_lines, 999);  /* trừ 'x' trong "uart_tx" và "text" */
        }
    }
}

static void test_oled_bits(void)
{
    const uint8_t *fb;
    setup();
    fb = vhal__oled_buffer();

    vhal_oled_pixel(0, 0, 1);
    CHECK_EQ_INT(fb[0], 0x80);              /* x=0 -> MSB */
    vhal_oled_pixel(7, 0, 1);
    CHECK_EQ_INT(fb[0], 0x81);              /* x=7 -> LSB */
    vhal_oled_pixel(8, 0, 1);
    CHECK_EQ_INT(fb[1], 0x80);
    vhal_oled_pixel(10, 3, 1);              /* idx = 3*16 + 1 = 49, mask = 1<<5 */
    CHECK_EQ_INT(fb[49], 0x20);
    vhal_oled_pixel(127, 63, 1);            /* byte cuối, LSB */
    CHECK_EQ_INT(fb[1023], 0x01);
    vhal_oled_pixel(0, 63, 1);
    CHECK_EQ_INT(fb[63 * 16], 0x80);

    /* Công thức đúng cho mọi pixel */
    {
        int x, y, ok = 1;
        vhal_oled_clear();
        for (y = 0; y < 64; y++) {
            for (x = 0; x < 128; x++) {
                int idx = y * 16 + (x >> 3);
                uint8_t mask = (uint8_t)(1u << (7 - (x & 7)));
                int i;
                vhal_oled_pixel((uint8_t)x, (uint8_t)y, 1);
                if (fb[idx] != mask) ok = 0;
                for (i = 0; i < 1024; i++) {
                    if (i != idx && fb[i] != 0) { ok = 0; break; }
                }
                vhal_oled_pixel((uint8_t)x, (uint8_t)y, 0);
                if (fb[idx] != 0) ok = 0;
            }
        }
        CHECK(ok);
    }

    /* Tắt pixel không ảnh hưởng bit lân cận */
    vhal_oled_clear();
    vhal_oled_pixel(3, 5, 1);
    vhal_oled_pixel(4, 5, 1);
    vhal_oled_pixel(3, 5, 0);
    CHECK_EQ_INT(fb[5 * 16], 0x08);

    /* Ngoài màn hình -> bỏ qua */
    vhal_oled_clear();
    vhal_oled_pixel(128, 0, 1);
    vhal_oled_pixel(0, 64, 1);
    vhal_oled_pixel(255, 255, 1);
    {
        int i, zero = 1;
        for (i = 0; i < 1024; i++) if (fb[i]) zero = 0;
        CHECK(zero);
    }
}

static void test_oled_text(void)
{
    setup();
    /* 'A' = {0x7E,0x11,0x11,0x11,0x7E}, bit0 = hàng trên */
    vhal_oled_text(0, 0, "A");
    CHECK_EQ_INT(pixel_at(0, 0), 0);
    CHECK_EQ_INT(pixel_at(0, 1), 1);
    CHECK_EQ_INT(pixel_at(0, 6), 1);
    CHECK_EQ_INT(pixel_at(0, 7), 0);
    CHECK_EQ_INT(pixel_at(1, 0), 1);
    CHECK_EQ_INT(pixel_at(2, 0), 1);
    CHECK_EQ_INT(pixel_at(1, 4), 1);
    CHECK_EQ_INT(pixel_at(2, 2), 0);
    CHECK_EQ_INT(pixel_at(4, 3), 1);
    CHECK_EQ_INT(pixel_at(5, 3), 0);        /* cột khoảng cách */

    /* Ký tự thứ 2 bắt đầu tại x=6: 'I' = {0x00,0x41,0x7F,0x41,0x00} */
    vhal_oled_clear();
    vhal_oled_text(10, 20, "AI");
    CHECK_EQ_INT(pixel_at(16, 20), 0);
    CHECK_EQ_INT(pixel_at(17, 20), 1);
    CHECK_EQ_INT(pixel_at(18, 23), 1);

    /* Xuống dòng */
    vhal_oled_clear();
    vhal_oled_text(0, 0, "\n.");            /* '.' = {0,0x60,0x60,0,0} -> hàng 5,6 */
    CHECK_EQ_INT(pixel_at(1, 13), 1);
    CHECK_EQ_INT(pixel_at(1, 5), 0);

    /* Cắt ở mép phải/dưới, ký tự lạ, NULL: không crash */
    vhal_oled_clear();
    vhal_oled_text(124, 60, "WWW\x01\x80");
    vhal_oled_text(0, 0, NULL);
    CHECK_EQ_INT(pixel_at(124, 61), 1);     /* 'W' cột 0 = 0x3F -> hàng 0..5 */
}

static void test_oled_flush(void)
{
    const char *data;
    const char *end;
    size_t i;
    int ok = 1;
    const uint8_t *fb;

    setup();
    fb = vhal__oled_buffer();
    vhal_oled_pixel(0, 0, 1);
    vhal_oled_pixel(127, 63, 1);
    vhal_oled_text(20, 20, "Hi");
    vhal_oled_flush();

    CHECK_EQ_INT(g_out_lines, 1);
    CHECK(strstr(g_out, "{\"type\":\"oled\",\"w\":128,\"h\":64,\"layout\":\"row_major_msb\",\"data\":\"") == g_out);
    CHECK(g_out[g_out_len - 1] == '\n');
    CHECK(strstr(g_out, "\"ts\":") != NULL);

    data = strstr(g_out, "\"data\":\"");
    CHECK(data != NULL);
    if (data == NULL) return;
    data += 8;
    end = strchr(data, '"');
    CHECK(end != NULL);
    if (end == NULL) return;
    CHECK_EQ_INT(end - data, 2048);

    for (i = 0; i < 1024; i++) {
        unsigned v;
        char hex[3];
        hex[0] = data[2 * i];
        hex[1] = data[2 * i + 1];
        hex[2] = '\0';
        if (sscanf(hex, "%2x", &v) != 1 || v != fb[i]) { ok = 0; break; }
    }
    CHECK(ok);
    CHECK(strncmp(data, "80", 2) == 0);
    CHECK(strncmp(data + 2046, "01", 2) == 0);

    /* Không đổi -> không phát lại */
    vhal_oled_flush();
    CHECK_EQ_INT(g_out_lines, 1);

    /* Đổi -> phát lại; clear -> toàn 0 */
    vhal_oled_clear();
    vhal_oled_flush();
    CHECK_EQ_INT(g_out_lines, 2);
    {
        const char *d2 = strstr(strchr(g_out, '\n') + 1, "\"data\":\"");
        int zeros = 1;
        CHECK(d2 != NULL);
        if (d2) {
            d2 += 8;
            for (i = 0; i < 2048; i++) if (d2[i] != '0') { zeros = 0; break; }
            CHECK(zeros);
            CHECK(d2[2048] == '"');
        }
    }
}

static void test_timing(void)
{
    uint32_t t0, t1;
    setup();
    t0 = vhal_millis();
    vhal_delay_ms(50);
    t1 = vhal_millis();
    CHECK(t1 - t0 >= 50);
    CHECK(t1 - t0 < 500);
    vhal_delay_ms(0);
    CHECK(vhal_millis() >= t1);
}

/* ---- Đồng hồ ảo (PROJECT_SPEC 10.2) ------------------------------------- */

static volatile long g_vt_time_seen = -1;     /* t của sự kiện "time" gần nhất */

static void vt_sink(const char *line, size_t len, void *ctx)
{
    const char *p;
    capture_sink(line, len, ctx);
    p = strstr(line, "\"type\":\"time\",\"t\":");
    if (p != NULL) g_vt_time_seen = strtol(p + 18, NULL, 10);
}

static void vt_run(long until_ms)
{
    char msg[64];
    int n = snprintf(msg, sizeof msg, "{\"type\":\"run\",\"until\":%ld}", until_ms);
    vhal__process_line(msg, (size_t)n);
}

/* Đóng vai bridge (luồng KHÔNG đăng ký): khi firmware dừng ở t=50 thì cho chạy tới 200. */
static volatile int g_vt_driver_done;
static void vt_driver(void *arg)
{
    int i;
    (void)arg;
    for (i = 0; i < 4000 && g_vt_time_seen != 50; i++) vhal_sleep_ms(1);
    g_vt_driver_done = 1;          /* đặt TRƯỚC khi cho chạy tiếp: luồng chính có thể thức ngay */
    vt_run(200);
}

static uint32_t g_vt_task_t[2][5];
static volatile int g_vt_task_done;
static void vt_task(void *arg)
{
    int id = (int)(size_t)arg, k;
    for (k = 0; k < 5; k++) {
        vhal_delay_ms(id == 0 ? 30u : 70u);
        g_vt_task_t[id][k] = vhal_millis();
    }
    g_vt_task_done++;
}

static vhal_mutex_t *g_vt_mtx;
static volatile uint32_t g_vt_lock_t;
static volatile int g_vt_lock_done;
static void vt_holder(void *arg)
{
    (void)arg;
    vhal_mutex_lock(g_vt_mtx);
    vhal_sleep_ms(50);             /* ngủ ảo khi đang giữ khóa */
    vhal_mutex_unlock(g_vt_mtx);
    g_vt_lock_done++;
}
static void vt_waiter(void *arg)
{
    (void)arg;
    vhal_sleep_ms(1);              /* để holder lấy khóa trước */
    vhal_mutex_lock(g_vt_mtx);
    g_vt_lock_t = vhal_millis();
    vhal_mutex_unlock(g_vt_mtx);
    g_vt_lock_done++;
}

static void test_virtual_clock(void)
{
    uint64_t real0;
    uint32_t t;
    int k;
    setup();
    vhal__set_sink(vt_sink, NULL);
    g_vt_time_seen = -1;
    vhal_thread_start(vt_driver, NULL);          /* trước khi bật: luồng không đăng ký */
    vhal__vclock_enable();
    CHECK(vhal__vclock_now_us() == 0);

    /* 1. Chạm giới hạn -> phát "time" rồi dừng tới khi bridge cấp thêm. */
    vt_run(50);
    vhal_gpio_write(0, 1);                       /* ts = 0 */
    vhal_delay_ms(100);                          /* dừng ở 50 chờ driver */
    CHECK(g_vt_driver_done == 1);
    CHECK_EQ_INT(vhal__vclock_now_us() / 1000u, 100);
    CHECK(strstr(g_out, "{\"type\":\"gpio\",\"pin\":0,\"val\":1,\"ts\":0}") != NULL);
    CHECK(strstr(g_out, "{\"type\":\"time\",\"t\":50}") != NULL);
    CHECK(strstr(g_out, "\"ts\":0}") < strstr(g_out, "\"type\":\"time\""));
    vhal_gpio_write(0, 0);
    CHECK(strstr(g_out, "{\"type\":\"gpio\",\"pin\":0,\"val\":0,\"ts\":100}") != NULL);

    /* 2. Thời gian ảo không phụ thuộc máy: 10 s ảo chạy trong vài ms thật. */
    vt_run(100000);
    real0 = vhal_micros64();                     /* (ảo) */
    (void)real0;
    t = vhal_millis();
    for (k = 0; k < 20; k++) vhal_delay_ms(500);
    CHECK_EQ_INT(vhal_millis() - t, 10000);

    /* 3. Vòng lặp bận chờ millis vẫn tiến (mỗi lần đọc tốn 1 µs ảo). */
    t = vhal_millis();
    while (vhal_millis() - t < 300) { }
    CHECK_EQ_INT(vhal_millis() - t, 300);
    t = vhal_millis();
    while (!vhal_button_read(0) && vhal_millis() - t < 20) { }   /* poll nút */
    CHECK_EQ_INT(vhal_millis() - t, 20);

    /* 4. Nhiều task: thời điểm thức tất định tuyệt đối. */
    g_vt_task_done = 0;
    t = vhal_millis();
    vhal_thread_start(vt_task, (void *)(size_t)0);
    vhal_thread_start(vt_task, (void *)(size_t)1);
    vhal_delay_ms(1000);
    CHECK_EQ_INT(g_vt_task_done, 2);
    for (k = 0; k < 5; k++) {
        CHECK_EQ_INT(g_vt_task_t[0][k] - t, 30 * (k + 1));
        CHECK_EQ_INT(g_vt_task_t[1][k] - t, 70 * (k + 1));
    }

    /* 5. Chờ mutex khi chủ khóa đang ngủ ảo: không kẹt, thức đúng lúc. */
    g_vt_mtx = vhal_mutex_create();
    g_vt_lock_done = 0;
    t = vhal_millis();
    vhal_thread_start(vt_holder, NULL);
    vhal_thread_start(vt_waiter, NULL);
    vhal_delay_ms(200);
    CHECK_EQ_INT(g_vt_lock_done, 2);
    CHECK(g_vt_lock_t - t >= 50 && g_vt_lock_t - t <= 51);

    vhal__vclock_disable();
    vhal_mutex_destroy(g_vt_mtx);
    vhal__set_sink(capture_sink, NULL);
    t = vhal_millis();                           /* quay lại thời gian thực */
    vhal_delay_ms(20);
    CHECK(vhal_millis() - t >= 20);
}

/* ---- Giai đoạn C: timer, I2C (SSD1306/LM75), TM1637, tone (PROJECT_SPEC 11) */

static volatile int g_tick;
static void tick_cb(void) { g_tick++; }

static void test_timer_virtual(void)
{
    uint64_t t0;
    int k, ok_order = 1;
    setup();
    vhal__set_sink(vt_sink, NULL);
    vhal__vclock_enable();
    vt_run(100000);
    vhal_delay_ms(1);                           /* trả hết chi phí đang nợ */
    g_tick = 0;
    t0 = vhal_now_us();
    CHECK_EQ_INT(vhal_timer_start(0, 10000, tick_cb), 0);
    /* Luồng chính thức ĐÚNG lúc timer kích: ngắt phải chạy trước -> thấy g_tick == k. */
    for (k = 1; k <= 20; k++) {
        vhal_sleep_until_us(t0 + 10000u * (uint64_t)k);
        if (g_tick != k) ok_order = 0;
    }
    CHECK(ok_order);
    CHECK_EQ_INT(g_tick, 20);
    vhal_timer_stop(0);
    vhal_delay_ms(100);
    CHECK_EQ_INT(g_tick, 20);                   /* đã dừng */
    /* 1 kHz trong 1 s ảo: đúng 1000 lần */
    g_tick = 0;
    vhal_timer_start(1, 1000, tick_cb);
    vhal_delay_ms(1000);
    vhal_timer_stop(1);
    CHECK(g_tick == 1000 || g_tick == 999);     /* lần thứ 1000 trùng mốc với lúc thức */
    CHECK(vhal_timer_start(9, 1000, tick_cb) != 0);

    /* Bộ phá kẹt: chờ cờ ISR bằng vòng lặp KHÔNG gọi API (kiểu bare-metal). */
    {
        uint64_t s0;
        vhal_delay_ms(1);
        g_tick = 0;
        s0 = vhal_now_us();
        vhal_timer_start(3, 5000, tick_cb);     /* 200 Hz */
        while (g_tick < 10) { }                 /* chỉ đọc biến volatile */
        CHECK_EQ_INT(g_tick, 10);
        CHECK((vhal_now_us() - s0) / 1000u == 50u);
        vhal_timer_stop(3);
    }
    vhal_delay_ms(2);                           /* để luồng timer cũ thoát */
    vhal__vclock_disable();
    vhal__set_sink(capture_sink, NULL);
}

static void test_timer_real(void)
{
    uint64_t s0, el;
    setup();
    g_tick = 0;
    s0 = vhal_now_us();
    vhal_timer_start(2, 2000, tick_cb);         /* 500 Hz */
    vhal_delay_ms(200);
    vhal_timer_stop(2);
    el = vhal_now_us() - s0;
    /* Windows ngủ theo nhịp ~15,6 ms: delay_ms(200) thường kéo tới 210-215 ms, nên so với thời gian đã trôi.
     * Không bao giờ chạy trước giờ (<= el/2000); chậm nhiều nhất một lần thức trễ (có bù khi trễ). */
    CHECK(el >= 200000u && el < 300000u);
    CHECK((uint64_t)g_tick <= el / 2000u && (uint64_t)g_tick + 12u >= el / 2000u);
}

static void test_lm75(void)
{
    uint8_t b[4], ptr0 = 0x00, ptr1[2] = { 0x01, 0x00 };
    const char *t1 = "{\"type\":\"temp\",\"val\":-12625}";
    const char *t2 = "{\"type\":\"temp\",\"val\":25500}";
    setup();
    CHECK_EQ_INT(vhal_i2c_write(0x50, &ptr0, 1), -1);            /* không có thiết bị */
    CHECK_EQ_INT(vhal_temp_read_mc(), 25000);                    /* mặc định 25 °C */
    vhal__process_line(t2, strlen(t2));
    CHECK_EQ_INT(vhal_i2c_write_read(0x48, &ptr0, 1, b, 2), 0);
    CHECK_EQ_INT(b[0], 0x19);                                    /* 25,5 °C = 204 × 0,125 */
    CHECK_EQ_INT(b[1], 0x80);
    vhal__process_line(t1, strlen(t1));
    vhal_i2c_write_read(0x48, &ptr0, 1, b, 2);
    CHECK_EQ_INT(b[0], 0xF3);                                    /* -12,625 °C -> 0xF360 */
    CHECK_EQ_INT(b[1], 0x60);
    CHECK_EQ_INT(vhal_temp_read_mc(), -12625);
    vhal_i2c_write(0x48, ptr1, 2);                               /* config = 0 */
    vhal_i2c_read(0x48, b, 1);
    CHECK_EQ_INT(b[0], 0x00);
    vhal__process_line(t2, strlen(t2));
}

static int fb_px(const char *json_line, int x, int y)
{
    const char *d = strstr(json_line, "\"data\":\"");
    unsigned v;
    char hx[3];
    int i = y * 16 + (x >> 3);
    if (d == NULL) return -1;
    hx[0] = d[8 + 2 * i];
    hx[1] = d[9 + 2 * i];
    hx[2] = 0;
    v = (unsigned)strtoul(hx, NULL, 16);
    return (int)((v >> (7 - (x & 7))) & 1u);
}

static const char *last_oled(void)
{
    const char *p = g_out, *last = NULL;
    while ((p = strstr(p, "\"type\":\"oled\"")) != NULL) last = p++;
    return last;
}

static void ssd_cmd(uint8_t c)
{
    uint8_t b[2];
    b[0] = 0x00;
    b[1] = c;
    vhal_i2c_write(0x3C, b, 2);                 /* kiểu Adafruit: mỗi byte 1 giao dịch */
}

static void test_ssd1306(void)
{
    static const uint8_t init[] = { 0xAE, 0xD5, 0x80, 0xA8, 0x3F, 0xD3, 0x00, 0x40, 0x8D, 0x14,
                                    0x20, 0x00, 0xA1, 0xC8, 0xDA, 0x12, 0x81, 0xCF, 0xD9, 0xF1,
                                    0xDB, 0x40, 0xA4, 0xA6, 0xAF };
    static uint8_t data[1 + 1024];
    uint8_t win[] = { 0x00, 0x21, 0x00, 0x7F, 0x22, 0x00, 0x07 };
    uint8_t page_mode[] = { 0x80, 0x20, 0x80, 0x02, 0x80, 0xB3, 0x80, 0x05, 0x80, 0x11, 0x40, 0xFF };
    const char *o;
    size_t i;
    setup();
    for (i = 0; i < sizeof init; i++) ssd_cmd(init[i]);
    vhal_i2c_write(0x3C, win, sizeof win);
    memset(data, 0, sizeof data);
    data[0] = 0x40;
    data[1 + 0] = 0x01;                         /* page 0, cột 0, bit0 -> pixel (0,0) */
    data[1 + 7 * 128 + 127] = 0x80;             /* page 7, cột 127, bit7 -> (127,63) */
    vhal_i2c_write(0x3C, data, sizeof data);
    vhal_delay_ms(80);                          /* màn hình tự làm tươi ~40 Hz */
    o = last_oled();
    CHECK(o != NULL);
    if (o) {
        CHECK_EQ_INT(fb_px(o, 0, 0), 1);
        CHECK_EQ_INT(fb_px(o, 127, 63), 1);
        CHECK_EQ_INT(fb_px(o, 1, 0), 0);
    }
    /* Chế độ page + control byte Co=1: page 3, cột 0x15, 8 pixel dọc */
    vhal_i2c_write(0x3C, page_mode, sizeof page_mode);
    vhal_delay_ms(80);
    o = last_oled();
    CHECK(o != NULL && fb_px(o, 0x15, 24) == 1 && fb_px(o, 0x15, 31) == 1 && fb_px(o, 0x16, 24) == 0);
    ssd_cmd(0xA7);                              /* đảo màu */
    vhal_delay_ms(80);
    o = last_oled();
    CHECK(o != NULL && fb_px(o, 1, 0) == 1 && fb_px(o, 0, 0) == 0);
    ssd_cmd(0xA6);
    ssd_cmd(0xAE);                              /* tắt màn hình -> khung trống */
    vhal_delay_ms(80);
    o = last_oled();
    CHECK(o != NULL && fb_px(o, 0, 0) == 0 && fb_px(o, 127, 63) == 0);
    ssd_cmd(0xAF);
}

/* Bit-bang TM1637 đúng như thư viện avishorp/TM1637Display: "thả" chân = mức 1
 * (kéo lên trên module), lái thấp = 0. */
static int s_clk = 1, s_dio = 1, g_ack_ok = 1;
static void tm_set(int clk, int dio) { s_clk = clk; s_dio = dio; vhal_tm1637_lines(s_clk, s_dio); }
static void tm_start(void) { tm_set(1, 0); }
static void tm_stop(void) { tm_set(0, 0); tm_set(1, 0); tm_set(1, 1); }
static void tm_byte(uint8_t b)
{
    int i;
    for (i = 0; i < 8; i++) {
        tm_set(0, s_dio);
        tm_set(0, (b >> i) & 1);
        tm_set(1, s_dio);
    }
    tm_set(0, s_dio);
    tm_set(0, 1);                               /* thả DIO */
    tm_set(1, 1);
    if (vhal_tm1637_dio_read() != 0) g_ack_ok = 0;   /* TM1637 phải kéo DIO xuống */
    tm_set(1, 0);                               /* thư viện lái DIO thấp: KHÔNG được hiểu là START */
    tm_set(0, 0);
}

static void test_tm1637_tone(void)
{
    setup();
    g_ack_ok = 1;
    tm_start(); tm_byte(0x40); tm_stop();
    tm_start(); tm_byte(0xC0); tm_byte(0x3F); tm_byte(0x86); tm_byte(0x5B); tm_byte(0x4F); tm_stop();
    CHECK(strstr(g_out, "seg7") == NULL || strstr(g_out, "\"on\":0") != NULL);   /* chưa bật hiển thị */
    tm_start(); tm_byte(0x8F); tm_stop();
    CHECK(g_ack_ok);
    CHECK(strstr(g_out, "{\"type\":\"seg7\",\"data\":\"3f865b4f\",\"on\":1,") != NULL);
    capture_reset();
    tm_start(); tm_byte(0x80); tm_stop();       /* tắt hiển thị */
    CHECK(strstr(g_out, "\"data\":\"3f865b4f\",\"on\":0") != NULL);

    capture_reset();
    vhal_tone(440);
    vhal_tone(440);
    vhal_tone(0);
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":440,") != NULL);
    CHECK(strstr(strstr(g_out, "440") + 1, "440") == NULL);           /* dedupe */
    CHECK(strstr(g_out, "{\"type\":\"tone\",\"freq\":0,") != NULL);
}

/* E4 (PROJECT_SPEC 15.4/15.5): mô hình HX711 + DS3231 và input weight/rtc */
static int32_t hx_read(vd_hx711_t *h, uint64_t *t, int32_t value, int pulses)
{
    uint32_t v = 0;
    int i;
    for (i = 0; i < pulses; i++) {
        vd_hx711_sck(h, 1, *t, value); *t += 1;
        if (i < 24) v = (v << 1) | (uint32_t)vd_hx711_dout(h, *t);
        vd_hx711_sck(h, 0, *t, value); *t += 1;
    }
    return (int32_t)(v ^ 0x800000u) - 0x800000;     /* bù 2 24 bit -> 32 bit */
}

static void test_hx711_ds3231(void)
{
    vd_hx711_t h;
    vd_ds3231_t d;
    uint8_t r[8];
    char buf[20];
    uint64_t t;
    int64_t s;

    /* HX711 10 mẫu/s: DT lên tới khi có mẫu đầu (100 ms) */
    vd_hx711_init(&h, 10, 0);
    CHECK_EQ_INT(h.pd_us, 60);
    CHECK_EQ_INT(vd_hx711_dout(&h, 99999), 1);
    CHECK_EQ_INT(vd_hx711_dout(&h, 100000), 0);
    t = 100000;
    CHECK_EQ_INT(hx_read(&h, &t, 0x123456, 25), 0x123456);
    CHECK_EQ_INT(vd_hx711_dout(&h, t), 1);                /* đọc xong: chờ mẫu kế */
    CHECK_EQ_INT(vd_hx711_dout(&h, 200000), 0);
    t = 200000;
    CHECK_EQ_INT(hx_read(&h, &t, -1000, 25), -1000);       /* số âm bù 2 */
    t = 300000;
    CHECK_EQ_INT(hx_read(&h, &t, vd_hx711_value(500, 420.0, 150000), 25), 500 + 63000);
    /* SCK cao > 60 µs giữa lần đọc: chip ngủ, DT lên; thức dậy phải chờ đủ 1 chu kỳ */
    t = 400000;
    vd_hx711_sck(&h, 1, t, 7);
    vd_hx711_sck(&h, 0, t + 1, 7);
    vd_hx711_sck(&h, 1, t + 2, 7);
    CHECK_EQ_INT(vd_hx711_dout(&h, t + 100), 1);
    vd_hx711_sck(&h, 0, t + 100, 7);
    CHECK_EQ_INT(vd_hx711_dout(&h, t + 200), 1);
    CHECK_EQ_INT(vd_hx711_dout(&h, t + 100 + 100000), 0);
    /* ngưỡng ngủ nới (thời gian thực): SCK cao 5 ms vẫn đọc tiếp */
    vd_hx711_init(&h, 80, 0);
    h.pd_us = 50000;
    t = 12500;
    vd_hx711_sck(&h, 1, t, 0x800001);
    vd_hx711_sck(&h, 0, t + 5000, 0x800001);
    t += 5001;
    CHECK_EQ_INT(hx_read(&h, &t, 0, 23), 1);                /* 23 bit còn lại của 0x800001 */
    CHECK_EQ_INT(vd_hx711_value(0, 420.0, 100000000), 8388607);   /* kẹp 24 bit */

    /* Lịch */
    CHECK_EQ_INT(vd_time_parse("2000-01-01T00:00:00"), 0);
    s = vd_time_parse("2024-02-29T23:59:59");
    CHECK(s > 0);
    vd_time_format(s + 1, buf);
    CHECK_STR(buf, "2024-03-01T00:00:00");
    CHECK_EQ_INT(vd_time_parse("1999-12-31T23:59:59"), -1);
    CHECK_EQ_INT(vd_time_parse("2026-13-01T00:00:00"), -1);
    CHECK_EQ_INT(vd_time_parse("hôm nay"), -1);

    /* DS3231: khởi động 2000-01-01 + OSF; đặt giờ -> chạy theo đồng hồ; BCD */
    vd_ds3231_init(&d, 0);
    r[0] = 0x0F;
    vd_ds3231_write(&d, r, 1, 0);
    vd_ds3231_read(&d, r, 1, 0, 25000);
    CHECK((r[0] & 0x80) != 0);
    vd_ds3231_set(&d, vd_time_parse("2026-11-21T07:59:58"), 0);
    r[0] = 0x00;
    vd_ds3231_write(&d, r, 1, 2500000);
    vd_ds3231_read(&d, r, 7, 2500000, 25000);
    CHECK_EQ_INT(r[0], 0x00); CHECK_EQ_INT(r[1], 0x00); CHECK_EQ_INT(r[2], 0x08);
    CHECK_EQ_INT(r[4], 0x21); CHECK_EQ_INT(r[5] & 0x1F, 0x11); CHECK_EQ_INT(r[6], 0x26);
    r[0] = 0x0F;
    vd_ds3231_write(&d, r, 1, 2500000);
    vd_ds3231_read(&d, r, 1, 2500000, 25000);
    CHECK_EQ_INT(r[0] & 0x80, 0);                          /* đặt giờ xóa OSF */
    {
        const uint8_t w[] = { 0x00, 0x30, 0x15, 0x12 };    /* firmware đặt 12:15:30 */
        CHECK_EQ_INT(vd_ds3231_write(&d, w, sizeof w, 3000000), 1);
    }
    vd_time_format(vd_ds3231_now(&d, 4000000), buf);
    CHECK_STR(buf, "2026-11-21T12:15:31");
    {
        const uint8_t w[] = { 0x0E, 0x00 };
        CHECK_EQ_INT(vd_ds3231_write(&d, w, sizeof w, 4000000), 0);   /* control: không phải đặt giờ */
    }
    r[0] = 0x11;
    vd_ds3231_write(&d, r, 1, 4000000);
    vd_ds3231_read(&d, r, 2, 4000000, 25250);
    CHECK_EQ_INT(r[0], 25); CHECK_EQ_INT(r[1], 0x40);         /* 25,25 °C */

    /* Input từ UI */
    setup();
    feed("{\"type\":\"weight\",\"ch\":1,\"mg\":150000}");
    CHECK_EQ_INT(vhal_weight_mg(1), 150000);
    feed("{\"type\":\"weight\",\"ch\":0,\"mg\":999999999}");
    CHECK_EQ_INT(vhal_weight_mg(0), 50000000);              /* kẹp 50 kg */
    feed("{\"type\":\"weight\",\"ch\":2,\"mg\":5}");
    CHECK_EQ_INT(vhal_weight_mg(2), 0);
    {
        int64_t secs = 0;
        uint64_t at = 0;
        feed("{\"type\":\"rtc\",\"time\":\"2026-11-21T07:59:58\"}");
        CHECK(strstr(g_out, "{\"type\":\"rtc\",\"time\":\"2026-11-21T07:59:58\",") != NULL);
        CHECK_EQ_INT(vhal__rtc_take_pending(&secs, &at), 1);
        CHECK(secs == vd_time_parse("2026-11-21T07:59:58"));
        CHECK_EQ_INT(vhal__rtc_take_pending(&secs, &at), 0);
        feed("{\"type\":\"rtc\",\"time\":\"bad\"}");
        CHECK_EQ_INT(vhal__rtc_take_pending(&secs, &at), 0);
    }
}

/* Stepper 28BYJ-48 (21.3): thư viện Arduino Stepper 4 dây, nối IN1, IN3, IN2, IN4 (như 10_stepper_keypad_lib), ghi lần
 * lượt từng chân. Chốt MỌI mẫu (kể cả mẫu ghi dở) phải ra đúng 2 nửa bước / bước, hai chiều; lỡ chốt cả một bước
 * (máy bận, nhảy 4 pha) thì đi tiếp theo chiều đang quay thay vì mất 4 nửa bước. */
static const int k_lib_pins[4] = { 0, 2, 1, 3 };                  /* motor_pin_1..4 -> bit IN1, IN3, IN2, IN4 */
static const int k_lib_seq[4][4] = { {1, 0, 1, 0}, {0, 1, 1, 0}, {0, 1, 0, 1}, {1, 0, 0, 1} };

static void lib_step(vd_stepper_t *s, unsigned *mask, int phase, int commit_each_write)
{
    int k;
    for (k = 0; k < 4; k++) {
        unsigned bit = 1u << k_lib_pins[k];
        *mask = k_lib_seq[phase][k] ? (*mask | bit) : (*mask & ~bit);
        if (commit_each_write) vd_stepper_coils(s, *mask);
    }
    if (!commit_each_write) vd_stepper_coils(s, *mask);
}

static void test_stepper(void)
{
    vd_stepper_t s;
    unsigned mask = 0;
    int i, n = 0;
    vd_stepper_init(&s);
    lib_step(&s, &mask, 0, 1);                                    /* cấp điện lần đầu: 0x3 (IN1+IN2) */
    int32_t p0 = s.pos;
    for (i = 1; i <= 512; i++) lib_step(&s, &mask, i & 3, 1);     /* 512 bước thuận, chốt cả mẫu ghi dở */
    CHECK_EQ_INT(s.pos - p0, 1024);
    for (i = 511; i >= 0; i--) lib_step(&s, &mask, i & 3, 1);     /* 512 bước ngược */
    CHECK_EQ_INT(s.pos - p0, 0);
    /* lỡ chốt: cứ 3 bước thì bỏ chốt 1 bước (2 bước gộp thành nhảy 4 pha) -> vẫn đúng nhờ chiều đang quay */
    for (i = 1; i <= 300; i++) {
        int miss = (i % 3) == 0;
        int k;
        for (k = 0; k < 4; k++) {
            unsigned bit = 1u << k_lib_pins[k];
            mask = k_lib_seq[i & 3][k] ? (mask | bit) : (mask & ~bit);
        }
        if (!miss) vd_stepper_coils(&s, mask);
        n++;
    }
    vd_stepper_coils(&s, mask);
    CHECK_EQ_INT(s.pos - p0, 600);
    for (i = 299; i >= 0; i--) {                                  /* ngược lại, cũng lỡ chốt */
        int k;
        for (k = 0; k < 4; k++) {
            unsigned bit = 1u << k_lib_pins[k];
            mask = k_lib_seq[i & 3][k] ? (mask | bit) : (mask & ~bit);
        }
        if (i % 3) vd_stepper_coils(&s, mask);
    }
    vd_stepper_coils(&s, mask);
    CHECK_EQ_INT(s.pos - p0, 0);
    /* chưa quay lần nào mà nhảy 4 pha: không biết chiều -> không đếm */
    vd_stepper_init(&s);
    vd_stepper_coils(&s, 0x3);
    p0 = s.pos;
    vd_stepper_coils(&s, 0xC);
    CHECK_EQ_INT(s.pos - p0, 0);
    (void)n;
}

/* P4.0 (42.4) */
static void m72_word(vd_max7219_t *d, int addr, int v) { vd_max7219_byte(d, (uint8_t)addr); vd_max7219_byte(d, (uint8_t)v); }

static void test_max7219_mcp3008(void)
{
    vd_max7219_t d;
    vd_mcp3008_t a;
    uint8_t rows[8];
    int32_t mv[8] = { 1650, 3300, 0, 5000, 1000, 400, 0, 0 };
    uint8_t r1, r2, r3;
    vd_max7219_init(&d, 1);
    m72_word(&d, 1, 0x81); vd_max7219_latch(&d);
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[0], 0);                         /* bật nguồn: shutdown */
    m72_word(&d, 0x0C, 1); vd_max7219_latch(&d);
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[0], 0x81);                      /* scan limit 0: chỉ hàng 0 */
    CHECK_EQ_INT(rows[1], 0);
    m72_word(&d, 2, 0x18); m72_word(&d, 0x0B, 7); vd_max7219_latch(&d);   /* khung 32 bit, 1 module: chỉ từ cuối có hiệu lực */
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[1], 0);
    vd_max7219_latch(&d);
    m72_word(&d, 2, 0x18); vd_max7219_latch(&d);
    m72_word(&d, 0x0B, 7); vd_max7219_latch(&d);
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[1], 0x18);
    m72_word(&d, 0x09, 0x04); m72_word(&d, 3, 0x85); vd_max7219_latch(&d);   /* chỉ từ cuối: digit 2 */
    m72_word(&d, 0x09, 0x04); vd_max7219_latch(&d);
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[2], 0x80 | 0x5B);               /* Code B '5' + DP */
    m72_word(&d, 0x0F, 1); vd_max7219_latch(&d);
    vd_max7219_rows(&d, 0, rows);
    CHECK_EQ_INT(rows[7], 0xFF);
    /* chuỗi 4 module: từ đầu tiên tới module xa nhất (3), từ cuối ở module 0 */
    vd_max7219_init(&d, 4);
    m72_word(&d, 1, 0x11); m72_word(&d, 1, 0x22); m72_word(&d, 1, 0x33); m72_word(&d, 1, 0x44);
    vd_max7219_latch(&d);
    CHECK_EQ_INT(d.m[3].digit[0], 0x11);
    CHECK_EQ_INT(d.m[0].digit[0], 0x44);
    m72_word(&d, 1, 0x55); vd_max7219_latch(&d);       /* khung ngắn: module 1..3 chốt lại dữ liệu cũ đã dịch */
    CHECK_EQ_INT(d.m[0].digit[0], 0x55);
    CHECK_EQ_INT(d.m[1].digit[0], 0x44);
    CHECK_EQ_INT(d.m[3].digit[0], 0x22);
    /* MCP3008: kiểu 3 byte 0x01, 0x80|ch<<4, 0x00 */
    vd_mcp3008_select(&a);
    r1 = vd_mcp3008_byte(&a, 0x01, mv, 3300);
    r2 = vd_mcp3008_byte(&a, 0x80, mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    (void)r1;
    CHECK_EQ_INT(((r2 & 3) << 8) | r3, 512);
    vd_mcp3008_select(&a);
    vd_mcp3008_byte(&a, 0x01, mv, 3300);
    r2 = vd_mcp3008_byte(&a, 0x90, mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    CHECK_EQ_INT(((r2 & 3) << 8) | r3, 1023);          /* CH1 = Vref -> kẹp 1023 */
    vd_mcp3008_select(&a);                              /* kiểu lệch: start ở bit 2 của byte 1 */
    vd_mcp3008_byte(&a, 0x06 | (4 >> 2), mv, 3300);
    r2 = vd_mcp3008_byte(&a, (uint8_t)((4 & 3) << 6), mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    CHECK_EQ_INT(((r2 & 0x0F) << 6) | (r3 >> 2), 310);   /* 1000 mV * 1024 / 3300 = 310,3 (10 bit lệch 2) */
    vd_mcp3008_select(&a);                              /* vi sai CH0-CH1 âm -> 0; CH4-CH5 = 600 mV */
    vd_mcp3008_byte(&a, 0x01, mv, 3300);
    r2 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    CHECK_EQ_INT(((r2 & 3) << 8) | r3, 0);
    vd_mcp3008_select(&a);
    vd_mcp3008_byte(&a, 0x01, mv, 3300);
    r2 = vd_mcp3008_byte(&a, 0x40, mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    CHECK_EQ_INT(((r2 & 3) << 8) | r3, 186);
    vd_mcp3008_select(&a);                              /* thiếu start bit: đọc 0 ở 10 bit (DOUT Hi-Z = 1 cả khung) */
    r2 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    r3 = vd_mcp3008_byte(&a, 0x00, mv, 3300);
    CHECK_EQ_INT(r2, 0xFF);
    CHECK_EQ_INT(r3, 0xFF);
}

int main(void)
{
    struct { const char *name; void (*fn)(void); } tests[] = {
        { "json_escape",       test_json_escape },
        { "json_unescape",     test_json_unescape },
        { "uart_ring_buffer",  test_uart_ring_buffer },
        { "stdin_parser",      test_stdin_parser },
        { "gpio_pwm",          test_gpio_pwm },
        { "uart_print",        test_uart_print },
        { "oled_bits",         test_oled_bits },
        { "oled_text",         test_oled_text },
        { "oled_flush",        test_oled_flush },
        { "timing",            test_timing },
        { "virtual_clock",     test_virtual_clock },
        { "timer_virtual",     test_timer_virtual },
        { "timer_real",        test_timer_real },
        { "lm75",              test_lm75 },
        { "ssd1306",           test_ssd1306 },
        { "tm1637_tone",       test_tm1637_tone },
        { "hx711_ds3231",      test_hx711_ds3231 },
        { "stepper",           test_stepper },
        { "max7219_mcp3008",   test_max7219_mcp3008 },
    };
    size_t i;
    for (i = 0; i < sizeof tests / sizeof tests[0]; i++) {
        int before = g_failures;
        tests[i].fn();
        printf("[%s] %s\n", g_failures == before ? " OK " : "FAIL", tests[i].name);
    }
    printf("\n%d checks, %d failures\n", g_checks, g_failures);
    return g_failures == 0 ? 0 : 1;
}
