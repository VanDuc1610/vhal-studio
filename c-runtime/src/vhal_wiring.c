/*
 * vhal_wiring.c — Đọc đấu dây (VHAL_WIRING) cho shim native. Xem include/vhal_wiring.h.
 * Chuỗi mặc định dưới đây phải trùng project.wiring_env(board mặc định) — check_project.py kiểm.
 */
#include "vhal_wiring.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(VHAL_BOARD_NUCLEO_G071RB)       /* M5 (40.2): header Arduino của NUCLEO-G071RB, B1 kích thấp */
#  define VHAL_WIRING_DEFAULT "v=1;led=5,6,7,16,39,9,8,30;btn=45L,10,19,21;adc=0,1;buz=20;seg=4,17;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;servo=11;sr04=29,31;rgb=40,41,15:0"
#elif defined(VHAL_BOARD_NUCLEO_G431RB) || defined(VHAL_BOARD_NUCLEO_G474RE)   /* B1 kích cao, Serial = LPUART1 */
#  define VHAL_WIRING_DEFAULT "v=1;led=5,6,7,22,39,9,8,26;btn=45H,10,19,21;adc=0,1;buz=20;seg=4,16;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;servo=11;sr04=28,29;rgb=40,41,15:0;ser=6"
#elif defined(VHAL_BOARD_NUCLEO_H563ZI)     /* M6 (41.10): Zio NUCLEO-H563ZI, LD1..3 PB0/PF4/PG4, B1 kích cao, A0 = PA6, Serial = USART3 */
#  define VHAL_WIRING_DEFAULT "v=1;led=16,84,100,73,75,77,63,62;btn=45H,110,78,108;adc=6,32;buz=5;seg=35,17;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;servo=20;sr04=98,99;rgb=40,41,15:0;ser=3"
#elif defined(VHAL_BOARD_NUCLEO_H743ZI2)    /* M6 (41.2): Zio NUCLEO-H743ZI2, LD1..3 PB0/PE1/PB14, B1 kích cao, Serial = USART3 */
#  define VHAL_WIRING_DEFAULT "v=1;led=16,65,30,73,75,77,63,62;btn=45H,110,78,108;adc=3,32;buz=5;seg=35,17;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;servo=6;sr04=98,99;rgb=40,41,15:0;ser=3"
#elif defined(VHAL_BOARD_NUCLEO_F446RE) || defined(VHAL_BOARD_NUCLEO_F411RE) || defined(VHAL_BOARD_NUCLEO_L476RG) || defined(VHAL_BOARD_NUCLEO_F401RE)
#  define VHAL_WIRING_DEFAULT "v=1;led=5,6,7,22,39,9,8,26;btn=45L,10,19,21;adc=0,1;buz=20;seg=4,16;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;servo=11;sr04=28,29;rgb=40,41,15:0"
#elif defined(VHAL_BOARD_STM32F407G_DISC1)  /* M1 (36.2): 4 LED PD12..15, nút PA0 kích cao */
#  define VHAL_WIRING_DEFAULT "v=1;led=60,61,62,63;btn=0H;adc=33,34;buz=38;seg=71,72;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=73:22;servo=20;sr04=74,75;rgb=16,17,77:0"
#elif defined(VHAL_BOARD_BLUEPILL_F103)    /* F5 (PROJECT_SPEC 20.4): LED PC13, Serial USART1 */
#  define VHAL_WIRING_DEFAULT "v=1;led=45;btn=-;adc=0,1;buz=16;seg=4,5;i2c=1:22,23;oled=60;lm75=72;lcd=39;dht=-;servo=8;sr04=-;rgb=-;ser=1"
#elif defined(VHAL_RP2)          /* M4 (39.2): Pico / Pico 2 — chân = GP n, LED GP25, nút GP16 kích thấp */
#  define VHAL_WIRING_DEFAULT "v=1;led=25,15,14,13;btn=16L;adc=26,27;buz=18;seg=10,11;i2c=0:5,4;oled=60;lm75=72;lcd=39;dht=20:22;servo=19;sr04=6,7;rgb=-;ws=22:8"
#elif defined(VHAL_AVR_MEGA)     /* M3 (38.2): Mega 2560 — chân = số Arduino, A0 = 54 */
#  define VHAL_WIRING_DEFAULT "v=1;led=13,12,11,10;btn=2,3;adc=54,55;buz=8;seg=4,5;i2c=0:21,20;oled=60;lm75=72;lcd=39;dht=7:22;servo=9;sr04=22,23;rgb=-;ws=6:8"
#elif defined(VHAL_AVR)          /* M3: Uno R3 / Nano — A0 = 14 */
#  define VHAL_WIRING_DEFAULT "v=1;led=13,12,11,10;btn=2,3;adc=14,15;buz=8;seg=4,5;i2c=0:19,18;oled=60;lm75=72;lcd=39;dht=7:22;servo=9;sr04=16,17;rgb=-;ws=6:8"
#elif defined(VHAL_ESP32_S3)     /* M2 (37.2): ESP32-S3-DevKitC-1, LED RGB GPIO48 */
#  define VHAL_WIRING_DEFAULT "v=1;led=2,4,5,6;btn=0L,7;adc=1,10;buz=14;seg=15,16;i2c=0:9,8;oled=60;lm75=72;lcd=39;dht=17:22;servo=18;sr04=11,12;rgb=-;ws=48:1"
#elif defined(VHAL_ESP32_C3)     /* M2: ESP32-C3-DevKitM-1, LED RGB GPIO8 */
#  define VHAL_WIRING_DEFAULT "v=1;led=3,10;btn=9L;adc=0,1;buz=6;seg=-;i2c=0:5,4;oled=60;lm75=72;lcd=39;dht=-;servo=7;sr04=-;rgb=-;ws=8:1"
#elif defined(VHAL_BOARD_ESP32)
#  define VHAL_WIRING_DEFAULT "v=1;led=2,4,5,18,19,23,25,26;btn=0L,13,14,27;adc=34,35;buz=32;seg=16,17;i2c=0:22,21;oled=60;lm75=72;lcd=39;dht=15:22;servo=33;sr04=12,39;rgb=-"
#else  /* generic: linh kiện gọi qua vhal_* trực tiếp, chỉ có bus I2C ảo (không chân) */
#  define VHAL_WIRING_DEFAULT "v=1;led=-;btn=-;adc=-;buz=-;seg=-;i2c=0:-1,-1;oled=60;lm75=72;lcd=39;dht=-;servo=-;sr04=-;rgb=-"
#endif

static vhal_wiring_t s_w;
static int s_loaded;

static void clear(vhal_wiring_t *w)
{
    int i;
    memset(w, 0, sizeof *w);
    for (i = 0; i < 8; i++) w->led[i] = -1;
    for (i = 0; i < 8; i++) { w->btn[i] = -1; w->btn_low[i] = -1; }
    for (i = 0; i < 4; i++) w->adc[i] = -1;
    w->buzzer = w->seg_clk = w->seg_dio = -1;
    w->i2c_bus = w->i2c_scl = w->i2c_sda = -1;
    w->oled_addr = w->lm75_addr = w->lcd_addr = -1;
    w->dht_pin = -1;
    w->dht_type = 22;
    for (i = 0; i < 18; i++) w->servo[i] = -1;
    w->sr04_trig = w->sr04_echo = -1;
    w->rgb[0] = w->rgb[1] = w->rgb[2] = -1;
    w->hx[0].sck = w->hx[0].dt = w->hx[1].sck = w->hx[1].dt = -1;
    w->rtc_addr = -1;
    w->lcd_rows = 2;
    w->rtc_kind = 3231;
    for (i = 0; i < 4; i++) w->kp_row[i] = w->kp_col[i] = -1;
    for (i = 0; i < 2; i++) w->joy[i].x = w->joy[i].y = w->joy[i].sw = -1;
    w->bme_addr = w->bh_addr = -1;
    w->ads_addr = w->ina_addr = -1;
    w->mcp_addr = w->mcp_inta = w->mcp_intb = w->pca_addr = -1;
    w->ow_pin = w->ws_pin = -1;
    w->ow_sensors = w->ws_count = 0;
    w->ow_pullup = 1;
    w->spi_bus = w->spi_sck = w->spi_miso = w->spi_mosi = -1;
    w->m72_cs = w->m38_cs = -1;
    w->m72_count = 1;
    w->m38_vref = 3300;
}

/* F6: "a,b,c/d,e,f" -> nhóm `per` số nguyên (có thể -1), tối đa `max` nhóm; trả số nhóm hoặc -1 */
static int parse_groups(const char *v, int *out, int per, int max)
{
    int n = 0;
    if (*v == '-' && v[1] == '\0') return 0;
    while (*v && n < max) {
        int k;
        for (k = 0; k < per; k++) {
            char *end;
            long x = strtol(v, &end, 10);
            if (end == v) return -1;
            out[n * per + k] = (int)x;
            v = end;
            if (k < per - 1) {
                if (*v != ',') return -1;
                v++;
            }
        }
        n++;
        if (*v == '/') v++;
        else if (*v) return -1;
    }
    return n;
}

/* "32,33,420,0,10/34,35,438.3,0,10": kênh HX711 SCK, DT, scale, offset, rate */
static int parse_hx(vhal_wiring_t *w, const char *v)
{
    w->nhx = 0;
    if (*v == '-' || *v == '\0') return 0;
    while (*v && w->nhx < 2) {
        int sck, dt, off, rate, used = 0;
        double scale;
        if (sscanf(v, "%d,%d,%lf,%d,%d%n", &sck, &dt, &scale, &off, &rate, &used) != 5) return -1;
        w->hx[w->nhx].sck = sck;
        w->hx[w->nhx].dt = dt;
        w->hx[w->nhx].scale = scale;
        w->hx[w->nhx].offset = off;
        w->hx[w->nhx].rate = rate == 80 ? 80 : 10;
        w->nhx++;
        v += used;
        if (*v == '/') v++;
        else if (*v) return -1;
    }
    return 0;
}

/* "5,6,7" -> mảng; trả số phần tử; '-' = 0. Hậu tố L/H (nút) ghi vào suffix nếu có. */
static int parse_list(const char *v, int *out, int max, signed char *suffix)
{
    int n = 0;
    if (*v == '-' || *v == '\0') return 0;
    while (*v && n < max) {
        char *end;
        long x = strtol(v, &end, 10);
        if (end == v) return -1;
        out[n] = (int)x;
        if (suffix) suffix[n] = (*end == 'L') ? 1 : (*end == 'H') ? 0 : -1;
        if (*end == 'L' || *end == 'H') end++;
        n++;
        if (*end == ',') v = end + 1;
        else if (*end == '\0' || *end == ':') break;     /* ':' = hậu tố (VD rgb=40,41,15:0) */
        else return -1;
    }
    return n;
}

static int parse_one(const char *v) { return (*v == '-' || *v == '\0') ? -1 : atoi(v); }

static int apply(vhal_wiring_t *w, const char *key, const char *v)
{
    int tmp[4];
    if (!strcmp(key, "v")) return atoi(v) == 1 ? 0 : -1;
    if (!strcmp(key, "led")) return (w->nled = parse_list(v, w->led, 8, NULL)) < 0;
    if (!strcmp(key, "btn")) return (w->nbtn = parse_list(v, w->btn, 8, w->btn_low)) < 0;
    if (!strcmp(key, "adc")) return (w->nadc = parse_list(v, w->adc, 4, NULL)) < 0;
    if (!strcmp(key, "servo")) return (w->nservo = parse_list(v, w->servo, 18, NULL)) < 0;
    if (!strcmp(key, "buz")) { w->buzzer = parse_one(v); return 0; }
    if (!strcmp(key, "oled")) { w->oled_addr = parse_one(v); return 0; }
    if (!strcmp(key, "lm75")) { w->lm75_addr = parse_one(v); return 0; }
    if (!strcmp(key, "lcd")) { w->lcd_addr = parse_one(v); return 0; }
    if (!strcmp(key, "rtc")) { w->rtc_addr = parse_one(v); return 0; }
    if (!strcmp(key, "bme")) { w->bme_addr = parse_one(v); return 0; }     /* P2a */
    if (!strcmp(key, "bhl")) { w->bh_addr = parse_one(v); return 0; }
    if (!strcmp(key, "ads")) { w->ads_addr = parse_one(v); return 0; }     /* P2b */
    if (!strcmp(key, "ina")) { w->ina_addr = parse_one(v); return 0; }
    if (!strcmp(key, "pca")) { w->pca_addr = parse_one(v); return 0; }     /* P2c */
    if (!strcmp(key, "ow") || !strcmp(key, "ws")) {                          /* P3: ow=5:2:1, ws=7:8 */
        int pin = parse_one(v), a = 0, b = 1;
        const char *c = strchr(v, ':');
        if (c != NULL) {
            char *end;
            a = (int)strtol(c + 1, &end, 10);
            if (*end == ':') b = (int)strtol(end + 1, NULL, 10);
        }
        if (key[1] == 'w') {
            w->ow_pin = pin;
            w->ow_sensors = pin < 0 ? 0 : a < 1 ? 1 : a > 4 ? 4 : a;
            w->ow_pullup = b != 0;
        } else {
            w->ws_pin = pin;
            w->ws_count = pin < 0 ? 0 : a < 1 ? 1 : a > 64 ? 64 : a;
        }
        return 0;
    }
    if (!strcmp(key, "mcp")) {                                               /* mcp=32:INTA,INTB */
        const char *c = strchr(v, ':');
        w->mcp_addr = parse_one(v);
        if (c != NULL) {
            char *end;
            w->mcp_inta = (int)strtol(c + 1, &end, 10);
            if (*end == ',') w->mcp_intb = (int)strtol(end + 1, NULL, 10);
        }
        return 0;
    }
    if (!strcmp(key, "lcdr")) { w->lcd_rows = parse_one(v) == 4 ? 4 : 2; return 0; }
    if (!strcmp(key, "rtck")) { w->rtc_kind = parse_one(v) == 1307 ? 1307 : 3231; return 0; }
    if (!strcmp(key, "mot") || !strcmp(key, "stp") || !strcmp(key, "sr") || !strcmp(key, "enc")) {
        int buf[8], i, n, per = !strcmp(key, "stp") ? 4 : 3;
        n = parse_groups(v, buf, per, 2);
        if (n < 0) return -1;
        for (i = 0; i < n; i++) {
            const int *g = buf + i * per;
            if (!strcmp(key, "mot")) { w->mot[i].in1 = g[0]; w->mot[i].in2 = g[1]; w->mot[i].en = g[2]; }
            else if (!strcmp(key, "stp")) memcpy(w->stp[i].in, g, sizeof w->stp[i].in);
            else if (!strcmp(key, "sr")) { w->sr[i].ds = g[0]; w->sr[i].sh = g[1]; w->sr[i].st = g[2]; }
            else { w->enc[i].clk = g[0]; w->enc[i].dt = g[1]; w->enc[i].sw = g[2]; }
        }
        if (!strcmp(key, "mot")) w->nmot = n;
        else if (!strcmp(key, "stp")) w->nstp = n;
        else if (!strcmp(key, "sr")) w->nsr = n;
        else w->nenc = n;
        return 0;
    }
    if (!strcmp(key, "joy")) {                /* P1: "x,y,sw/x,y,sw", sw = -1 khi không nối */
        int buf[6], i, n = parse_groups(v, buf, 3, 2);
        if (n < 0) return -1;
        for (i = 0; i < n; i++) { w->joy[i].x = buf[i * 3]; w->joy[i].y = buf[i * 3 + 1]; w->joy[i].sw = buf[i * 3 + 2]; }
        w->njoy = n;
        return 0;
    }
    if (!strcmp(key, "kp")) {                 /* "r1,r2,r3,r4:c1,c2,c3,c4" */
        int r[4], c[4];
        if (sscanf(v, "%d,%d,%d,%d:%d,%d,%d,%d", &r[0], &r[1], &r[2], &r[3], &c[0], &c[1], &c[2], &c[3]) != 8)
            return -1;
        memcpy(w->kp_row, r, sizeof r);
        memcpy(w->kp_col, c, sizeof c);
        return 0;
    }
    if (!strcmp(key, "ser")) { w->serial = parse_one(v) < 0 ? 0 : parse_one(v); return 0; }
    if (!strcmp(key, "hx")) return parse_hx(w, v);
    if (!strcmp(key, "spi")) {            /* P4.0: "1:5,6,7" = bus 1, SCK 5, MISO 6, MOSI 7 (-1 = không nối) */
        const char *c = strchr(v, ':');
        if (*v == '-' || c == NULL) return 0;
        w->spi_bus = atoi(v);
        if (sscanf(c + 1, "%d,%d,%d", &w->spi_sck, &w->spi_miso, &w->spi_mosi) != 3) return -1;
        if ((c = strchr(c + 1, ':')) != NULL) {
            size_t k = 0;
            for (c++; *c && k < 7; c++) w->spi_name[k++] = *c;
            w->spi_name[k] = 0;
        }
        return 0;
    }
    if (!strcmp(key, "m72") || !strcmp(key, "m38")) {   /* P4.0: m72=cs:count, m38=cs:vref_mv */
        int pin = parse_one(v), a = -1;
        const char *c = strchr(v, ':'), *c2 = NULL;
        char *name = key[2] == '2' ? w->m72_name : w->m38_name;
        if (c != NULL) { a = atoi(c + 1); c2 = strchr(c + 1, ':'); }
        if (c2 != NULL) {
            size_t k = 0;
            for (c2++; *c2 && k < 7; c2++) name[k++] = *c2;
            name[k] = 0;
        }
        if (key[2] == '2') { w->m72_cs = pin; w->m72_count = a < 1 ? 1 : a > 4 ? 4 : a; }
        else { w->m38_cs = pin; w->m38_vref = a > 0 ? a : 3300; }
        return 0;
    }
    if (!strcmp(key, "seg")) {
        if (parse_list(v, tmp, 2, NULL) == 2) { w->seg_clk = tmp[0]; w->seg_dio = tmp[1]; }
        return 0;
    }
    if (!strcmp(key, "sr04")) {
        if (parse_list(v, tmp, 2, NULL) == 2) { w->sr04_trig = tmp[0]; w->sr04_echo = tmp[1]; }
        return 0;
    }
    if (!strcmp(key, "i2c")) {            /* "1:24,25" = bus 1, SCL 24, SDA 25 */
        const char *c = strchr(v, ':');
        if (*v == '-' || c == NULL) return 0;
        w->i2c_bus = atoi(v);
        if (sscanf(c + 1, "%d,%d", &w->i2c_scl, &w->i2c_sda) != 2) return -1;
        return 0;
    }
    if (!strcmp(key, "dht")) {            /* "42:22" */
        const char *c = strchr(v, ':');
        w->dht_pin = parse_one(v);
        if (w->dht_pin >= 0 && c) w->dht_type = atoi(c + 1) == 11 ? 11 : 22;
        return 0;
    }
    if (!strcmp(key, "rgb")) {            /* "40,41,15:0" */
        const char *c = strchr(v, ':');
        if (parse_list(v, tmp, 3, NULL) == 3) {
            memcpy(w->rgb, tmp, sizeof w->rgb);
            w->rgb_common_anode = c ? atoi(c + 1) : 0;
        }
        return 0;
    }
    return 0;                              /* khóa lạ (phiên bản mới hơn): bỏ qua */
}

static int parse(vhal_wiring_t *w, const char *spec)
{
    char buf[512], *tok, *next;
    if (strlen(spec) >= sizeof buf) return -1;
    strcpy(buf, spec);
    clear(w);
    for (tok = buf; tok && *tok; tok = next) {
        char *eq, *semi = strchr(tok, ';');
        next = semi ? semi + 1 : NULL;
        if (semi) *semi = '\0';
        if (*tok == '\0') continue;
        eq = strchr(tok, '=');
        if (!eq) return -1;
        *eq = '\0';
        if (apply(w, tok, eq + 1)) return -1;
    }
    return 0;
}

int vhal_wiring__load(const char *spec)
{
    vhal_wiring_t w;
    int rc = parse(&w, spec ? spec : VHAL_WIRING_DEFAULT);
    if (rc == 0) s_w = w;
    else parse(&s_w, VHAL_WIRING_DEFAULT);
    s_loaded = 1;
    return rc;
}

const vhal_wiring_t *vhal_wiring(void)
{
    if (!s_loaded) {
        const char *env = getenv("VHAL_WIRING");
        if (env && *env && vhal_wiring__load(env) != 0) {
            fprintf(stderr, "[vhal] WARN: VHAL_WIRING khong hop le, dung dau day mac dinh cua board\n");
        } else if (!env || !*env) {
            vhal_wiring__load(NULL);
        }
    }
    return &s_w;
}

static int find(const int *a, int n, int pin)
{
    int i;
    if (pin < 0) return -1;
    for (i = 0; i < n; i++) if (a[i] == pin) return i;
    return -1;
}

int vhal_wiring_led(int pin)   { const vhal_wiring_t *w = vhal_wiring(); return find(w->led, w->nled, pin); }
int vhal_wiring_btn(int pin)   { const vhal_wiring_t *w = vhal_wiring(); return find(w->btn, w->nbtn, pin); }
int vhal_wiring_adc(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i = find(w->adc, w->nadc, pin);
    if (i >= 0 || pin < 0) return i;
    for (i = 0; i < w->njoy; i++) {          /* P1 (31.3): trục joystick là kênh ADC 4.. */
        if (pin == w->joy[i].x) return 4 + 2 * i;
        if (pin == w->joy[i].y) return 5 + 2 * i;
    }
    return -1;
}

int vhal_wiring_joy_sw(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i;
    for (i = 0; pin >= 0 && i < w->njoy; i++) if (pin == w->joy[i].sw) return i;
    return -1;
}
int vhal_wiring_servo(int pin) { const vhal_wiring_t *w = vhal_wiring(); return find(w->servo, w->nservo, pin); }
int vhal_wiring_rgb(int pin)   { const vhal_wiring_t *w = vhal_wiring(); return w->rgb[0] < 0 ? -1 : find(w->rgb, 3, pin); }

int vhal_wiring_hx_sck(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i;
    for (i = 0; pin >= 0 && i < w->nhx; i++) if (w->hx[i].sck == pin) return i;
    return -1;
}

int vhal_wiring_hx_dt(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i;
    for (i = 0; pin >= 0 && i < w->nhx; i++) if (w->hx[i].dt == pin) return i;
    return -1;
}

int vhal_wiring_used(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    if (pin < 0) return 0;
    return vhal_wiring_led(pin) >= 0 || vhal_wiring_btn(pin) >= 0 || vhal_wiring_adc(pin) >= 0
        || vhal_wiring_servo(pin) >= 0 || vhal_wiring_rgb(pin) >= 0
        || pin == w->buzzer || pin == w->seg_clk || pin == w->seg_dio
        || (w->i2c_bus >= 0 && (pin == w->i2c_scl || pin == w->i2c_sda))
        || pin == w->dht_pin || pin == w->sr04_trig || pin == w->sr04_echo
        || pin == w->mcp_inta || pin == w->mcp_intb
        || pin == w->ow_pin || pin == w->ws_pin
        || (w->spi_bus >= 0 && (pin == w->spi_sck || pin == w->spi_miso || pin == w->spi_mosi))
        || vhal_wiring_spi_cs(pin) >= 0
        || vhal_wiring_hx_sck(pin) >= 0 || vhal_wiring_hx_dt(pin) >= 0
        || vhal_wiring_f6_out(pin) >= 0 || vhal_wiring_f6_in(pin) >= 0;
}

int vhal_wiring_f6_out(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i, k;
    if (pin < 0) return -1;
    for (i = 0; i < w->nmot; i++) if (pin == w->mot[i].in1 || pin == w->mot[i].in2 || pin == w->mot[i].en) return i;
    for (i = 0; i < w->nstp; i++) for (k = 0; k < 4; k++) if (pin == w->stp[i].in[k]) return i;
    for (i = 0; i < w->nsr; i++) if (pin == w->sr[i].ds || pin == w->sr[i].sh || pin == w->sr[i].st) return i;
    for (k = 0; k < 4; k++) if (pin == w->kp_row[k] || pin == w->kp_col[k]) return k;   /* bàn phím: cả 8 đường */
    return -1;
}

int vhal_wiring_f6_in(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    int i, k;
    if (pin < 0) return -1;
    for (i = 0; i < w->nenc; i++) if (pin == w->enc[i].clk || pin == w->enc[i].dt || pin == w->enc[i].sw) return i;
    for (k = 0; k < 4; k++) if (pin == w->kp_row[k] || pin == w->kp_col[k]) return k;
    if ((i = vhal_wiring_joy_sw(pin)) >= 0) return i;      /* P1: SW joystick */
    return -1;
}

int vhal_wiring_spi_cs(int pin)
{
    const vhal_wiring_t *w = vhal_wiring();
    if (pin < 0 || w->spi_bus < 0) return -1;
    if (pin == w->m72_cs) return 0;
    if (pin == w->m38_cs) return 1;
    return -1;
}

const char *vhal_wiring_i2c_dev(int addr7)
{
    const vhal_wiring_t *w = vhal_wiring();
    if (w->i2c_bus < 0 || addr7 < 0) return NULL;
    if (addr7 == w->oled_addr) return "oled";
    if (addr7 == w->lm75_addr) return "lm75";
    if (addr7 == w->lcd_addr) return "lcd";
    if (addr7 == w->rtc_addr) return "ds3231";
    if (addr7 == w->bme_addr) return "bme280";
    if (addr7 == w->bh_addr) return "bh1750";
    if (addr7 == w->ads_addr) return "ads1115";
    if (addr7 == w->ina_addr) return "ina219";
    if (addr7 == w->mcp_addr) return "mcp23017";
    if (addr7 == w->pca_addr) return "pca9685";
    return NULL;
}
