/*
 * vhal_devices.c — Mô hình LCD 1602 (PCF8574 + HD44780), DHT11/22, HC-SR04. Xem include/vhal_devices.h.
 * C thuần (chỉ <string.h>): biên dịch được cho native lẫn firmware ESP32.
 */
#include "vhal_devices.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ======================================================================= */
/* LCD 1602                                                                  */
/* ======================================================================= */

#define P_RS 0x01u
#define P_RW 0x02u
#define P_EN 0x04u
#define P_BL 0x08u

void vd_lcd_init(vd_lcd_t *l)
{
    memset(l, 0, sizeof *l);
    memset(l->ddram, 0x20, sizeof l->ddram);     /* sau khi cấp nguồn: toàn khoảng trắng */
    l->inc = 1;
    l->lines2 = 1;
}

static uint8_t ddram_next(const vd_lcd_t *l, uint8_t a, int inc)
{
    if (!l->lines2) return (uint8_t)(inc ? (a >= 0x4F ? 0 : a + 1) : (a == 0 ? 0x4F : a - 1));
    if (inc) {
        if (a == 0x27) return 0x40;
        if (a >= 0x67) return 0x00;
        return (uint8_t)(a + 1);
    }
    if (a == 0x40) return 0x27;
    if (a == 0x00) return 0x67;
    return (uint8_t)(a - 1);
}

static void shift_display(vd_lcd_t *l, int left)
{
    l->shift = (l->shift + (left ? 1 : 39)) % 40;
}

/* Trả 1 nếu là lệnh dài (clear / return home: HD44780 bận 1,52 ms) */
static int lcd_exec(vd_lcd_t *l, uint8_t b, int rs)
{
    int slow = 0;
    if (rs) {
        if (l->ac_cgram) {
            l->cgram[l->ac & 63u] = (uint8_t)(b & 0x1Fu);
            l->ac = (uint8_t)((l->ac + (l->inc ? 1 : 63)) & 63u);
        } else {
            l->ddram[l->ac & 0x7Fu] = b;
            l->ac = ddram_next(l, l->ac, l->inc);
            if (l->shift_on_write) shift_display(l, l->inc);
        }
        l->version++;
        return 0;
    }
    if (b & 0x80u) {                 /* đặt địa chỉ DDRAM */
        l->ac = (uint8_t)(b & 0x7Fu);
        l->ac_cgram = 0;
    } else if (b & 0x40u) {          /* đặt địa chỉ CGRAM */
        l->ac = (uint8_t)(b & 0x3Fu);
        l->ac_cgram = 1;
    } else if (b & 0x20u) {          /* function set: DL, N */
        l->four_bit = !(b & 0x10u);
        l->lines2 = (b & 0x08u) ? 1 : 0;
    } else if (b & 0x10u) {          /* dịch con trỏ / màn hình */
        if (b & 0x08u) shift_display(l, !(b & 0x04u));
        else l->ac = ddram_next(l, l->ac, (b & 0x04u) != 0);
    } else if (b & 0x08u) {          /* bật/tắt hiển thị, con trỏ, nhấp nháy */
        l->display = (b & 0x04u) ? 1 : 0;
        l->cursor = (b & 0x02u) ? 1 : 0;
        l->blink = (b & 0x01u) ? 1 : 0;
    } else if (b & 0x04u) {          /* entry mode */
        l->inc = (b & 0x02u) ? 1 : 0;
        l->shift_on_write = (b & 0x01u) ? 1 : 0;
    } else if (b & 0x02u) {          /* return home */
        l->ac = 0;
        l->ac_cgram = 0;
        l->shift = 0;
        slow = 1;
    } else if (b & 0x01u) {          /* clear display */
        memset(l->ddram, 0x20, sizeof l->ddram);
        l->ac = 0;
        l->ac_cgram = 0;
        l->shift = 0;
        l->inc = 1;
        slow = 1;
    }
    l->version++;
    return slow;
}

void vd_lcd_port_write_at(vd_lcd_t *l, uint8_t port, uint64_t now, int timed)
{
    uint8_t prev = l->port;
    l->port = port;
    if ((prev ^ port) & P_BL) l->version++;
    /* HD44780 chốt dữ liệu ở cạnh xuống của EN (RW = 0: ghi) */
    if ((prev & P_EN) && !(port & P_EN) && !(prev & P_RW)) {
        uint8_t nib = (uint8_t)(prev >> 4);
        int rs = (prev & P_RS) != 0, slow = 0;
        /* Đang bận lệnh dài (clear / home 1,52 ms): chip không nhận gì (datasheet: BF = 1). Mẫu lcd_init phổ biến
         * gửi 0x20 bằng hàm 4 bit (thừa một nửa byte) vẫn chạy trên LCD thật nhờ nửa byte lệch bị nuốt ở đây.
         * Lệnh thường (37 µs) không mô phỏng: I2C ảo nhanh hơn I2C thật nhiều, sẽ báo bận sai. */
        if (timed && now < l->busy_until) {
            return;
        }
        if (!l->four_bit) {
            l->have_hi = 0;
            slow = lcd_exec(l, (uint8_t)(nib << 4), rs);   /* 8 bit: D0..D3 không nối = 0 */
        } else if (!l->have_hi) {
            l->hi = nib;
            l->have_hi = 1;
        } else {
            l->have_hi = 0;
            slow = lcd_exec(l, (uint8_t)((l->hi << 4) | nib), rs);
        }
        if (timed && slow) l->busy_until = now + 1520u;
    }
}

void vd_lcd_port_write(vd_lcd_t *l, uint8_t port)
{
    vd_lcd_port_write_at(l, port, 0, 0);
}

uint8_t vd_lcd_port_read(const vd_lcd_t *l)
{
    return (uint8_t)(l->port & 0x7Fu);              /* D7 (cờ bận) = 0 */
}

void vd_lcd_view_n(const vd_lcd_t *l, int nrows, int ncols, uint8_t *rows, int *bl, int *on, int *cr, int *cc, int *cm)
{
    int r, c;
    for (r = 0; r < nrows; r++) {
        int line = r & 1, off = r >= 2 ? ncols : 0;
        for (c = 0; c < ncols; c++) {
            rows[r * ncols + c] = (line && !l->lines2) ? 0x20
                : l->ddram[(line ? 0x40 : 0x00) + (off + c + l->shift) % 40];
        }
    }
    *bl = (l->port & P_BL) ? 1 : 0;
    *on = l->display;
    *cr = *cc = *cm = 0;
    if (!l->ac_cgram && (l->cursor || l->blink)) {
        int line = l->ac >= 0x40 ? 1 : 0;
        int col = ((int)l->ac - (line ? 0x40 : 0) - l->shift + 80) % 40;
        int row = line;
        if (col >= ncols && nrows > 2) { col -= ncols; row += 2; }
        if (col < ncols) {
            *cr = row;
            *cc = col;
            *cm = (l->cursor ? 1 : 0) | (l->blink ? 2 : 0);
        }
    }
}

void vd_lcd_view(const vd_lcd_t *l, uint8_t rows[2][16], int *bl, int *on, int *cr, int *cc, int *cm)
{
    int r, c;
    for (r = 0; r < 2; r++) {
        for (c = 0; c < 16; c++) {
            if (r == 1 && !l->lines2) {
                rows[r][c] = 0x20;
                continue;
            }
            rows[r][c] = l->ddram[(r ? 0x40 : 0x00) + (c + l->shift) % 40];
        }
    }
    *bl = (l->port & P_BL) ? 1 : 0;
    *on = l->display;
    *cr = 0;
    *cc = 0;
    *cm = 0;
    if (!l->ac_cgram && (l->cursor || l->blink)) {
        int row = l->ac >= 0x40 ? 1 : 0;
        int col = ((int)l->ac - (row ? 0x40 : 0) - l->shift + 80) % 40;
        if (col < 16) {
            *cr = row;
            *cc = col;
            *cm = (l->cursor ? 1 : 0) | (l->blink ? 2 : 0);
        }
    }
}

/* ======================================================================= */
/* DHT11 / DHT22                                                             */
/* ======================================================================= */

void vd_dht_init(vd_dht_t *d, int type)
{
    memset(d, 0, sizeof *d);
    d->type = type == 11 ? 11 : 22;
}

static long round_div(long v, long d) { return v >= 0 ? (v + d / 2) / d : -((-v + d / 2) / d); }

void vd_dht_bytes(int type, int32_t temp_mc, int32_t hum_mpct, uint8_t out[5])
{
    if (type == 11) {
        long h10 = round_div(hum_mpct, 100), t10 = round_div(temp_mc, 100);
        long at = t10 < 0 ? -t10 : t10;
        out[0] = (uint8_t)(h10 / 10);
        out[1] = (uint8_t)(h10 % 10);
        out[2] = (uint8_t)(at / 10);
        out[3] = (uint8_t)((at % 10) | (t10 < 0 ? 0x80 : 0));
    } else {
        long h10 = round_div(hum_mpct, 100), t10 = round_div(temp_mc, 100);
        long at = t10 < 0 ? -t10 : t10;
        out[0] = (uint8_t)(h10 >> 8);
        out[1] = (uint8_t)(h10 & 0xFF);
        out[2] = (uint8_t)(((at >> 8) & 0x7F) | (t10 < 0 ? 0x80 : 0));
        out[3] = (uint8_t)(at & 0xFF);
    }
    out[4] = (uint8_t)(out[0] + out[1] + out[2] + out[3]);
}

void vd_dht_mcu(vd_dht_t *d, int driving_low, uint64_t now, int32_t temp_mc, int32_t hum_mpct)
{
    if (driving_low) {
        if (!d->mcu_low) {
            d->mcu_low = 1;
            d->low_since = now;
            d->active = 0;
        }
        return;
    }
    if (d->mcu_low) {
        /* Tín hiệu bắt đầu: DHT22 >= 1 ms (datasheet 1..10 ms), DHT11 >= 18 ms; chấp nhận 80 % */
        uint64_t need = d->type == 11 ? 14400u : 800u;
        d->mcu_low = 0;
        if (now - d->low_since >= need) {
            uint8_t b[5];
            uint32_t t = 30;            /* cảm biến chờ 20..40 µs rồi mới kéo xuống */
            int i, n = 0;
            vd_dht_bytes(d->type, temp_mc, hum_mpct, b);
            d->edge[n++] = t;           /* -> 0 */
            t += 80;
            d->edge[n++] = t;           /* -> 1 */
            t += 80;
            for (i = 0; i < 40; i++) {
                int bit = (b[i / 8] >> (7 - i % 8)) & 1;
                d->edge[n++] = t;       /* -> 0: 50 µs mở đầu mỗi bit */
                t += 50;
                d->edge[n++] = t;       /* -> 1: 26 µs = bit 0, 70 µs = bit 1 */
                t += bit ? 70u : 26u;
            }
            d->edge[n++] = t;           /* -> 0: 50 µs kết thúc */
            t += 50;
            d->edge[n++] = t;           /* -> 1: nhả dây */
            d->nedge = n;
            d->t0 = now;
            d->active = 1;
        }
    }
}

int vd_dht_level(vd_dht_t *d, uint64_t now)
{
    uint64_t dt;
    int i, level = 1;
    if (!d->active) return 1;
    dt = now - d->t0;
    for (i = 0; i < d->nedge && dt >= d->edge[i]; i++) level = !level;
    if (i >= d->nedge) d->active = 0;
    return level;
}

/* ======================================================================= */
/* HC-SR04                                                                   */
/* ======================================================================= */

void vd_sr04_init(vd_sr04_t *s)
{
    memset(s, 0, sizeof *s);
}

void vd_sr04_trig(vd_sr04_t *s, int level, uint64_t now, int32_t mm)
{
    if (level && !s->trig) {
        s->trig = 1;
        s->trig_rise = now;
    } else if (!level && s->trig) {
        s->trig = 0;
        /* datasheet: xung >= 10 µs; nhận từ 8 µs vì delay đo bằng bộ đếm timer 1 MHz có thể ngắn hơn ~1 tick */
        if (now - s->trig_rise >= 8u && now >= s->echo_end) {   /* đang đo dở thì bỏ qua */
            uint64_t width = mm > 0 ? ((uint64_t)mm * 583u + 50u) / 100u : 38000u;
            s->echo_start = now + 460u;     /* phát 8 xung 40 kHz (~200 µs) + xử lý */
            s->echo_end = s->echo_start + width;
        }
    }
}

int vd_sr04_echo(const vd_sr04_t *s, uint64_t now)
{
    return s->echo_end != 0 && now >= s->echo_start && now < s->echo_end;
}
/* ======================================================================= */
/* LM75                                                                      */
/* ======================================================================= */

void vd_lm75_init(vd_lm75_t *l)
{
    l->ptr = 0;
    l->config = 0;
    l->thyst = 0x4B00;            /* 75 °C / 80 °C như mặc định chip */
    l->tos = 0x5000;
}

void vd_lm75_write(vd_lm75_t *l, const uint8_t *d, size_t n)
{
    if (n == 0) return;
    l->ptr = d[0] & 3u;
    if (n >= 2) {
        if (l->ptr == 1) l->config = d[1];
        else if (n >= 3 && l->ptr == 2) l->thyst = (int16_t)((d[1] << 8) | (d[2] & 0x80u));
        else if (n >= 3 && l->ptr == 3) l->tos = (int16_t)((d[1] << 8) | (d[2] & 0x80u));
    }
}

void vd_lm75_read(vd_lm75_t *l, uint8_t *d, size_t n, int32_t temp_mc)
{
    size_t i;
    uint16_t v;
    if (l->ptr == 1) {
        for (i = 0; i < n; i++) d[i] = l->config;
        return;
    }
    if (l->ptr == 0) {
        /* LM75B: 11 bit bù 2, 0,125 °C/LSB, căn trái trong 16 bit (MSB = phần nguyên °C) */
        long mc = (long)temp_mc;
        long eighths = mc >= 0 ? mc / 125 : -((-mc + 124) / 125);
        v = (uint16_t)(int16_t)(eighths * 32);
    } else {
        v = (uint16_t)(l->ptr == 2 ? l->thyst : l->tos);
    }
    for (i = 0; i < n; i++) d[i] = (i & 1u) ? (uint8_t)(v & 0xFFu) : (uint8_t)(v >> 8);
}

/* ======================================================================= */
/* SSD1306                                                                   */
/* ======================================================================= */

void vd_ssd_init(vd_ssd_t *s)
{
    memset(s, 0, sizeof *s);
    s->mode = 2;                  /* page (mặc định sau reset) */
    s->col_hi = 127;
    s->page_hi = 7;
}

static uint8_t ssd_params(uint8_t c)
{
    switch (c) {
    case 0x81: case 0x8D: case 0x20: case 0xA8: case 0xD3: case 0xD5:
    case 0xD9: case 0xDA: case 0xDB: return 1;
    case 0x21: case 0x22: case 0xA3: return 2;
    case 0x29: case 0x2A: return 5;
    case 0x26: case 0x27: return 6;
    default: return 0;
    }
}

static void ssd_exec(vd_ssd_t *s, const uint8_t *c)
{
    uint8_t op = c[0];
    if (op <= 0x0F) {
        s->col = (uint8_t)((s->col & 0xF0u) | op);
    } else if (op <= 0x1F) {
        s->col = (uint8_t)(((op & 0x07u) << 4) | (s->col & 0x0Fu));
    } else if (op == 0x20) {
        s->mode = c[1] & 3u;
        if (s->mode == 3) s->mode = 2;
    } else if (op == 0x21) {
        s->col_lo = c[1] & 0x7Fu;
        s->col_hi = c[2] & 0x7Fu;
        s->col = s->col_lo;
    } else if (op == 0x22) {
        s->page_lo = c[1] & 7u;
        s->page_hi = c[2] & 7u;
        s->page = s->page_lo;
    } else if (op >= 0xB0 && op <= 0xB7) {
        s->page = op & 7u;
    } else if (op == 0xA0 || op == 0xA1) {
        s->seg_remap = op & 1u;
    } else if (op == 0xC0 || op == 0xC8) {
        s->com_dec = (op == 0xC8);
    } else if (op == 0xA6 || op == 0xA7) {
        s->invert = op & 1u;
    } else if (op == 0xA4 || op == 0xA5) {
        s->all_on = op & 1u;
    } else if (op == 0xAE || op == 0xAF) {
        s->on = op & 1u;
    }
    /* 0x40..0x7F (start line), contrast, charge pump, scroll... : chấp nhận, không mô phỏng */
    s->dirty = 1;
}

static void ssd_command_byte(vd_ssd_t *s, uint8_t b)
{
    if (s->cmd_len == 0) {
        s->cmd[0] = b;
        s->cmd_len = 1;
        s->cmd_need = ssd_params(b);
    } else if (s->cmd_len < sizeof s->cmd) {
        s->cmd[s->cmd_len++] = b;
    }
    if (s->cmd_len > s->cmd_need) {
        ssd_exec(s, s->cmd);
        s->cmd_len = 0;
    }
}

static void ssd_data_byte(vd_ssd_t *s, uint8_t b)
{
    s->ram[s->page & 7u][s->col & 0x7Fu] = b;
    s->dirty = 1;
    if (s->mode == 0) {                     /* ngang: cột tăng, hết cửa sổ thì sang page */
        if (s->col >= s->col_hi) {
            s->col = s->col_lo;
            s->page = s->page >= s->page_hi ? s->page_lo : (uint8_t)(s->page + 1u);
        } else {
            s->col++;
        }
    } else if (s->mode == 1) {              /* dọc */
        if (s->page >= s->page_hi) {
            s->page = s->page_lo;
            s->col = s->col >= s->col_hi ? s->col_lo : (uint8_t)(s->col + 1u);
        } else {
            s->page++;
        }
    } else {                                /* page: chỉ tăng cột, quay về 0 */
        s->col = (uint8_t)((s->col + 1u) & 0x7Fu);
    }
}

void vd_ssd_write(vd_ssd_t *s, const uint8_t *d, size_t n)
{
    size_t i = 0;
    /* Không reset lệnh dở dang: chip thật ghép tham số qua nhiều giao dịch
     * (Adafruit_SSD1306 gửi mỗi byte lệnh trong một giao dịch [0x00, c]). */
    while (i < n) {
        uint8_t ctrl = d[i++];
        int co = (ctrl & 0x80u) != 0, data = (ctrl & 0x40u) != 0;
        if (co) {                           /* đúng 1 byte payload rồi tới control byte mới */
            if (i < n) {
                if (data) ssd_data_byte(s, d[i]); else ssd_command_byte(s, d[i]);
                i++;
            }
        } else {                            /* mọi byte còn lại cùng loại */
            for (; i < n; i++) {
                if (data) ssd_data_byte(s, d[i]); else ssd_command_byte(s, d[i]);
            }
        }
    }
}

uint8_t vd_ssd_status(const vd_ssd_t *s)
{
    return s->on ? 0x00u : 0x40u;
}

int vd_ssd_frame(vd_ssd_t *s, uint8_t fb[1024])
{
    int x, y;
    if (!s->dirty) return 0;
    s->dirty = 0;
    memset(fb, 0, 1024);
    if (s->on) {
        for (y = 0; y < 64; y++) {
            int row = s->com_dec ? y : 63 - y;      /* C8 + A1 = hình đúng chiều */
            for (x = 0; x < 128; x++) {
                int col = s->seg_remap ? x : 127 - x;
                int on = (s->ram[row >> 3][col] >> (row & 7)) & 1;
                if (s->all_on) on = 1;
                if (s->invert) on = !on;
                if (on) fb[y * 16 + (x >> 3)] |= (uint8_t)(0x80u >> (x & 7));
            }
        }
    }
    return 1;
}

/* ======================================================================= */
/* TM1637                                                                    */
/* ======================================================================= */

void vd_tm_init(vd_tm_t *t)
{
    memset(t, 0, sizeof *t);
    t->clk = t->dio = t->eff_dio = 1;
}

static int tm_frame_done(vd_tm_t *t)
{
    uint8_t b0;
    if (t->nframe == 0) return 0;
    b0 = t->frame[0];
    if ((b0 & 0xC0u) == 0x40u) {                    /* lệnh dữ liệu */
        t->fixed_addr = (b0 & 0x04u) != 0;
        return 0;
    }
    if ((b0 & 0xC0u) == 0xC0u) {                    /* lệnh địa chỉ + dữ liệu */
        int a = b0 & 0x0F, i;
        for (i = 1; i < t->nframe; i++) {
            if (a < 6) t->disp[a] = t->frame[i];
            if (!t->fixed_addr) a++;
        }
    } else if ((b0 & 0xC0u) == 0x80u) {             /* điều khiển hiển thị */
        t->on = (b0 & 0x08u) != 0;
    } else {
        return 0;
    }
    return 1;
}

int vd_tm_lines(vd_tm_t *t, int clk, int dio)
{
    int prev_clk = t->clk, prev_eff = t->eff_dio, changed = 0;
    clk = clk != 0;
    dio = dio != 0;
    if (clk != prev_clk) {
        if (!clk) {                                 /* CLK xuống */
            if (t->ack) t->ack = 0;
            else if (t->in_frame && t->bitcnt == 8) t->ack = 1;
        } else if (t->in_frame) {                   /* CLK lên: lấy mẫu */
            if (t->ack) {
                if (t->nframe < (int)sizeof t->frame) t->frame[t->nframe++] = t->cur;
                t->cur = 0;
                t->bitcnt = 0;
            } else if (t->bitcnt < 8) {
                if (prev_eff) t->cur |= (uint8_t)(1u << t->bitcnt);
                t->bitcnt++;
            }
        }
        t->clk = clk;
    }
    t->dio = dio;
    t->eff_dio = dio && !t->ack;
    if (t->clk && clk == prev_clk && t->eff_dio != prev_eff) {
        if (!t->eff_dio) {                          /* START: DIO xuống khi CLK cao */
            t->in_frame = 1;
            t->nframe = 0;
            t->bitcnt = 0;
            t->cur = 0;
        } else if (t->in_frame) {                   /* STOP: DIO lên khi CLK cao */
            t->in_frame = 0;
            changed = tm_frame_done(t);
        }
    }
    return changed;
}

int vd_tm_dio(const vd_tm_t *t)
{
    return t->eff_dio;
}

/* ======================================================================= */
/* HX711 (E4): 24 bit bù 2, MSB trước; DT đổi sau cạnh lên SCK              */
/* ======================================================================= */

void vd_hx711_init(vd_hx711_t *h, int rate_sps, uint64_t now)
{
    memset(h, 0, sizeof *h);
    h->period_us = rate_sps == 80 ? 12500u : 100000u;
    h->pd_us = 60u;
    h->dout = 1;
    h->next_ready = now + h->period_us;      /* mẫu đầu tiên sau một chu kỳ chuyển đổi */
}

static uint64_t hx_next_grid(const vd_hx711_t *h, uint64_t now)
{
    return (now / h->period_us + 1u) * h->period_us;
}

void vd_hx711_sck(vd_hx711_t *h, int level, uint64_t now, int32_t value)
{
    level = level ? 1 : 0;
    if (level == h->sck) return;
    h->sck = level;
    if (level) {                                     /* cạnh lên */
        h->sck_rise = now;
        if (!h->reading) {
            if (now < h->next_ready) return;         /* chưa có mẫu: chip bỏ qua xung */
            h->reading = 1;
            h->npulse = 0;
            h->sample = (uint32_t)value & 0xFFFFFFu;
        }
        h->npulse++;
        if (h->npulse <= 24) {
            h->dout = (int)((h->sample >> (24 - h->npulse)) & 1u);
        } else {                                     /* xung 25..27: chọn kênh/hệ số cho lần sau */
            h->reading = 0;
            h->dout = 1;
            h->next_ready = hx_next_grid(h, now);
        }
    } else if (now - h->sck_rise > h->pd_us) {       /* SCK cao > 60 µs: ngủ; thức dậy đo lại từ đầu */
        h->reading = 0;
        h->dout = 1;
        h->next_ready = now + h->period_us;
    }
}

int vd_hx711_dout(const vd_hx711_t *h, uint64_t now)
{
    if (h->sck && now - h->sck_rise > h->pd_us) return 1;   /* đang ngủ (kể cả giữa lần đọc) */
    if (h->reading) return h->dout;
    return now >= h->next_ready ? 0 : 1;
}

int32_t vd_hx711_value(int32_t offset, double scale, int32_t mg)
{
    double v = (double)offset + (double)mg / 1000.0 * scale;
    v += v < 0 ? -0.5 : 0.5;
    if (v > 8388607.0) v = 8388607.0;
    if (v < -8388608.0) v = -8388608.0;
    return (int32_t)v;
}

/* ======================================================================= */
/* DS3231 (E4): thanh ghi 0x00..0x12, giờ chạy theo đồng hồ firmware         */
/* ======================================================================= */

static int is_leap(int y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
static int mdays(int y, int m)
{
    static const uint8_t d[12] = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    return m == 2 && is_leap(y) ? 29 : d[m - 1];
}

/* ngày kể từ 2000-01-01 */
static int64_t days_from(int y, int m, int d)
{
    int64_t n = 0;
    int yy, mm;
    for (yy = 2000; yy < y; yy++) n += is_leap(yy) ? 366 : 365;
    for (mm = 1; mm < m; mm++) n += mdays(y, mm);
    return n + d - 1;
}

static void civil(int64_t secs, int *y, int *mo, int *d, int *h, int *mi, int *s, int64_t *days_out)
{
    int64_t days = secs / 86400, rem = secs % 86400;
    int yy = 2000, mm = 1;
    if (rem < 0) { rem += 86400; days--; }
    if (days_out) *days_out = days;
    while (days >= (is_leap(yy) ? 366 : 365)) { days -= is_leap(yy) ? 366 : 365; yy++; }
    while (days >= mdays(yy, mm)) { days -= mdays(yy, mm); mm++; }
    *y = yy; *mo = mm; *d = (int)days + 1;
    *h = (int)(rem / 3600); *mi = (int)(rem / 60 % 60); *s = (int)(rem % 60);
}

static int64_t mk(int y, int mo, int d, int h, int mi, int s)
{
    return days_from(y, mo, d) * 86400 + h * 3600 + mi * 60 + s;
}

int64_t vd_time_parse(const char *iso)
{
    int y, mo, d, h, mi, s;
    char tail;
    if (!iso || sscanf(iso, "%4d-%2d-%2dT%2d:%2d:%2d%c", &y, &mo, &d, &h, &mi, &s, &tail) != 6) return -1;
    if (y < 2000 || y > 2099 || mo < 1 || mo > 12 || d < 1 || d > mdays(y, mo) || h < 0 || h > 23
        || mi < 0 || mi > 59 || s < 0 || s > 59) return -1;
    return mk(y, mo, d, h, mi, s);
}

void vd_time_format(int64_t secs, char out[20])
{
    int y, mo, d, h, mi, s;
    civil(secs, &y, &mo, &d, &h, &mi, &s, NULL);
    snprintf(out, 20, "%04d-%02d-%02dT%02d:%02d:%02d", y, mo, d, h, mi, s);
}

static uint8_t bcd(int v) { return (uint8_t)(((v / 10) << 4) | (v % 10)); }
static int unbcd(uint8_t b) { return (b >> 4) * 10 + (b & 0x0F); }

void vd_ds3231_init(vd_ds3231_t *d, uint64_t now)
{
    memset(d, 0, sizeof *d);
    d->base_us = now;
    d->reg[0x0E] = 0x1C;      /* control: INTCN, RS2, RS1 (mặc định khi cấp nguồn) */
    d->reg[0x0F] = 0x88;      /* status: OSF, EN32kHz */
}

void vd_ds1307_init(vd_ds3231_t *d, uint64_t now)
{
    memset(d, 0, sizeof *d);
    d->base_us = now;
    d->kind = 1307;
    d->reg[0x07] = 0x03;      /* control khi cấp nguồn (datasheet) */
}

int64_t vd_ds3231_now(const vd_ds3231_t *d, uint64_t now)
{
    if (d->halted) return d->base_s;
    return d->base_s + (int64_t)((now - d->base_us) / 1000000u);
}

/* Thời gian trong các thanh ghi 0x00..0x06 */
static void time_regs(const vd_ds3231_t *d, int64_t secs, uint8_t r[7])
{
    int y, mo, dd, h, mi, s;
    int64_t days;
    civil(secs, &y, &mo, &dd, &h, &mi, &s, &days);
    r[0] = bcd(s);
    r[1] = bcd(mi);
    if (d->h12) {
        int h12 = h % 12 == 0 ? 12 : h % 12;
        r[2] = (uint8_t)(0x40 | (h >= 12 ? 0x20 : 0) | bcd(h12));
    } else {
        r[2] = bcd(h);
    }
    r[3] = (uint8_t)(((days + d->dow_off) % 7 + 7) % 7 + 1);
    r[4] = bcd(dd);
    r[5] = bcd(mo);
    r[6] = bcd(y - 2000);
}

static int reg_hour(uint8_t r)
{
    if (r & 0x40) {                               /* 12 giờ */
        int h = unbcd(r & 0x1F);
        int pm = (r & 0x20) != 0;
        if (h == 12) h = 0;
        return h + (pm ? 12 : 0);
    }
    return unbcd(r & 0x3F);
}

/* a: thanh ghi báo thức (A1: giây, phút, giờ, ngày; A2: phút, giờ, ngày - khớp ở giây 00) */
static int alarm_match(const uint8_t *a, int has_sec, int64_t t, int dow)
{
    int y, mo, dd, h, mi, s;
    civil(t, &y, &mo, &dd, &h, &mi, &s, NULL);
    if (has_sec) {
        if (!(a[0] & 0x80) && unbcd(a[0] & 0x7F) != s) return 0;
        a++;
    } else if (s != 0) {
        return 0;
    }
    if (!(a[0] & 0x80) && unbcd(a[0] & 0x7F) != mi) return 0;
    if (!(a[1] & 0x80) && reg_hour(a[1] & 0x7F) != h) return 0;
    if (!(a[2] & 0x80)) {
        if (a[2] & 0x40) { if ((a[2] & 0x0F) != dow) return 0; }
        else if (unbcd(a[2] & 0x3F) != dd) return 0;
    }
    return 1;
}

/* Cờ báo thức: xét mọi giây trong (alarm_checked, now] (tối đa 2 ngày) */
static void alarms_update(vd_ds3231_t *d, int64_t now_s)
{
    int64_t t = d->alarm_checked + 1;
    if (now_s - t > 172800) t = now_s - 172800;
    for (; t <= now_s; t++) {
        int dow = (int)(((t / 86400 + d->dow_off) % 7 + 7) % 7 + 1);
        if (alarm_match(&d->reg[0x07], 1, t, dow)) d->reg[0x0F] |= 0x01;
        if (alarm_match(&d->reg[0x0B], 0, t, dow)) d->reg[0x0F] |= 0x02;
    }
    if (now_s > d->alarm_checked) d->alarm_checked = now_s;
}

void vd_ds3231_set(vd_ds3231_t *d, int64_t secs, uint64_t now)
{
    d->halted = 0;
    d->base_s = secs;
    d->base_us = now;
    d->alarm_checked = secs;
    d->reg[0x0F] &= (uint8_t)~0x80;              /* có pin nuôi: giờ hợp lệ */
}

/* ---- DS1307 (F5, PROJECT_SPEC 20.3) dùng chung struct ---- */
static void ds1307_set_time(vd_ds3231_t *d, const uint8_t t[7], uint64_t now)
{
    int y = 2000 + unbcd(t[6]), mo = unbcd(t[5] & 0x1F), dd = unbcd(t[4] & 0x3F);
    int h = reg_hour(t[2]), mi = unbcd(t[1] & 0x7F), s = unbcd(t[0] & 0x7F);
    int64_t days;
    if (mo < 1) mo = 1;
    if (mo > 12) mo = 12;
    if (dd < 1) dd = 1;
    if (dd > mdays(y, mo)) dd = mdays(y, mo);
    if (h > 23) h = 23;
    if (mi > 59) mi = 59;
    if (s > 59) s = 59;
    d->h12 = (t[2] & 0x40) != 0;
    d->base_s = mk(y, mo, dd, h, mi, s);
    d->base_us = now;
    days = d->base_s / 86400;
    d->dow_off = (int)((((t[3] & 0x07) - 1 - days) % 7 + 7) % 7);
}

static int ds1307_write(vd_ds3231_t *d, const uint8_t *data, size_t n, uint64_t now)
{
    uint8_t t[7];
    int touched = 0;
    size_t i;
    int64_t cur;
    d->ptr = (uint8_t)(data[0] % 0x40);
    cur = vd_ds3231_now(d, now);
    time_regs(d, cur, t);
    for (i = 1; i < n; i++) {
        uint8_t p = d->ptr, v = data[i];
        if (p <= 0x06) { t[p] = v; touched = 1; }
        else if (p == 0x07) d->reg[0x07] = (uint8_t)(v & 0x93);     /* OUT, SQWE, RS1..0 */
        else d->ram[p - 0x08] = v;
        d->ptr = (uint8_t)((p + 1) % 0x40);
    }
    if (touched) {
        int halt = (t[0] & 0x80) != 0;
        ds1307_set_time(d, t, now);
        d->halted = halt;            /* CH = 1: giờ đứng; ghi CH = 0: chạy tiếp từ giờ vừa ghi */
    }
    return touched;
}

static void ds1307_read(vd_ds3231_t *d, uint8_t *out, size_t n, uint64_t now)
{
    uint8_t t[7];
    size_t i;
    time_regs(d, vd_ds3231_now(d, now), t);
    if (d->halted) t[0] |= 0x80;
    for (i = 0; i < n; i++) {
        uint8_t p = d->ptr;
        out[i] = p <= 0x06 ? t[p] : p == 0x07 ? d->reg[0x07] : d->ram[p - 0x08];
        d->ptr = (uint8_t)((p + 1) % 0x40);
    }
}

int vd_ds3231_write(vd_ds3231_t *d, const uint8_t *data, size_t n, uint64_t now)
{
    if (d->kind == 1307) return n ? ds1307_write(d, data, n, now) : 0;
    uint8_t t[7];
    int touched = 0;
    size_t i;
    int64_t cur;
    if (n == 0) return 0;
    d->ptr = (uint8_t)(data[0] % 0x13);
    cur = vd_ds3231_now(d, now);
    alarms_update(d, cur);
    time_regs(d, cur, t);
    for (i = 1; i < n; i++) {
        uint8_t p = d->ptr, v = data[i];
        if (p <= 0x06) {
            t[p] = v;
            touched = 1;
        } else if (p == 0x0F) {
            /* OSF (bit 7), A2F, A1F chỉ xóa được (ghi 0); EN32kHz (bit 3) ghi được; BSY (bit 2) chỉ đọc */
            d->reg[0x0F] = (uint8_t)((d->reg[0x0F] & v & 0x83) | (v & 0x08) | (d->reg[0x0F] & 0x04));
        } else if (p <= 0x10) {
            d->reg[p] = v;
        }                                         /* 0x11, 0x12: nhiệt độ, chỉ đọc */
        d->ptr = (uint8_t)((p + 1) % 0x13);
    }
    if (touched) {
        int y = 2000 + unbcd(t[6]), mo = unbcd(t[5] & 0x1F), dd = unbcd(t[4] & 0x3F);
        int h = reg_hour(t[2]), mi = unbcd(t[1] & 0x7F), s = unbcd(t[0] & 0x7F);
        int64_t days;
        if (mo < 1) mo = 1;
        if (mo > 12) mo = 12;
        if (dd < 1) dd = 1;
        if (dd > mdays(y, mo)) dd = mdays(y, mo);
        if (h > 23) h = 23;
        if (mi > 59) mi = 59;
        if (s > 59) s = 59;
        d->h12 = (t[2] & 0x40) != 0;
        d->base_s = mk(y, mo, dd, h, mi, s);
        d->base_us = now;                         /* ghi giờ đặt lại bộ chia: phần lẻ giây = 0 */
        d->alarm_checked = d->base_s;
        days = d->base_s / 86400;
        d->dow_off = (int)((((t[3] & 0x07) - 1 - days) % 7 + 7) % 7);
    }
    return touched;
}

void vd_ds3231_read(vd_ds3231_t *d, uint8_t *out, size_t n, uint64_t now, int32_t temp_mc)
{
    if (d->kind == 1307) { ds1307_read(d, out, n, now); return; }
    uint8_t t[7];
    size_t i;
    int64_t cur = vd_ds3231_now(d, now);
    int32_t q;
    alarms_update(d, cur);
    time_regs(d, cur, t);
    q = (temp_mc >= 0 ? temp_mc + 125 : temp_mc - 125) / 250;    /* bước 0,25 °C */
    d->reg[0x11] = (uint8_t)(int8_t)(q >> 2);
    d->reg[0x12] = (uint8_t)((q & 3) << 6);
    for (i = 0; i < n; i++) {
        out[i] = d->ptr <= 0x06 ? t[d->ptr] : d->reg[d->ptr];
        d->ptr = (uint8_t)((d->ptr + 1) % 0x13);
    }
}

/* ==== F6 (PROJECT_SPEC 21.3) ==== */

int vd_motor_eval(vd_motor_t *m, int in1, int in2, int duty255)
{
    int dir = (in1 && !in2) ? 1 : (!in1 && in2) ? -1 : 0;
    int brake = in1 && in2;
    int duty = duty255 < 0 ? 0 : duty255 > 255 ? 255 : duty255;
    if (dir == 0) duty = 0;
    if (dir == m->dir && duty == m->duty && brake == m->brake) return 0;
    m->dir = dir;
    m->duty = duty;
    m->brake = brake;
    return 1;
}

static const uint8_t k_phase_mask[8] = { 0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9 };

void vd_stepper_init(vd_stepper_t *s)
{
    s->phase = 0;            /* quy ước: rôto lúc bật nằm ở pha IN1; lần cấp điện đầu nhảy về pha gần nhất (±3) */
    s->pos = 0;
    s->dir = 0;              /* chiều của lần quay gần nhất: dùng khi gặp nhảy 4 pha */
    s->energized = 0;
}

int vd_stepper_coils(vd_stepper_t *s, unsigned mask)
{
    int q, d, first;
    mask &= 0xFu;
    for (q = 0; q < 8 && k_phase_mask[q] != mask; q++) { }
    if (q == 8) return 0;                     /* tắt hết hoặc mẫu lạ (lúc ghi dở từng chân): giữ pha */
    if (s->phase < 0) { s->phase = q; return 0; }
    first = !s->energized;                    /* lần cấp điện đầu: rôto nhảy về pha gần nhất, không phải chiều quay */
    s->energized = 1;
    d = (q - s->phase + 8) % 8;
    s->phase = q;
    if (d == 0) return 0;                     /* đứng yên */
    if (d == 4) {                             /* nhảy 4 pha: không biết chiều -> theo chiều đang quay */
        if (s->dir == 0) return 0;
        s->pos += 4 * s->dir;
        return 1;
    }
    d = d <= 3 ? d : d - 8;
    s->pos += d;
    if (!first) s->dir = d > 0 ? 1 : -1;
    return 1;
}

void vd_sr595_init(vd_sr595_t *r)
{
    memset(r, 0, sizeof *r);
}

int vd_sr595_pins(vd_sr595_t *r, int ds, int sh, int st)
{
    uint8_t old = r->q;
    if (sh && !r->sh) r->shift = (uint8_t)((r->shift << 1) | (ds ? 1u : 0u));
    if (st && !r->st) r->q = r->shift;
    r->ds = ds;
    r->sh = sh;
    r->st = st;
    return r->q != old;
}

void vd_encoder_init(vd_encoder_t *e)
{
    memset(e, 0, sizeof *e);
    e->clk = e->dt = 1;
}

void vd_encoder_add(vd_encoder_t *e, int32_t steps, uint64_t now)
{
    if (steps == 0) return;
    if (e->pending == 0 && e->sub == 0) e->t_next = now;      /* đang nghỉ: cạnh đầu ngay */
    e->pending += steps;
    if (e->sub == 0) e->dir = e->pending > 0 ? 1 : -1;
}

int vd_encoder_step(vd_encoder_t *e, uint64_t now, uint64_t *next)
{
    static const uint8_t cw[4][2] = { {0, 1}, {0, 0}, {1, 0}, {1, 1} }, ccw[4][2] = { {1, 0}, {0, 0}, {0, 1}, {1, 1} };
    int changed = 0;
    if ((e->pending == 0 && e->sub == 0) || now < e->t_next) {
        *next = (e->pending == 0 && e->sub == 0) ? 0 : e->t_next;
        return 0;
    }
    {
        const uint8_t (*seq)[2] = e->dir > 0 ? cw : ccw;
        int clk = seq[e->sub][0], dt = seq[e->sub][1];
        changed = (clk != e->clk ? 1 : 0) | (dt != e->dt ? 2 : 0);
        e->clk = clk;
        e->dt = dt;
        e->sub = (e->sub + 1) % 4;
        e->t_next += VD_ENC_EDGE_US;
        if (e->sub == 0) {                    /* hết một nấc */
            e->pending -= e->dir;
            if (e->pending != 0) e->dir = e->pending > 0 ? 1 : -1;
        }
    }
    *next = (e->pending == 0 && e->sub == 0) ? 0 : e->t_next;
    return changed ? changed : 4;             /* 4: có cạnh nhưng mức không đổi (không xảy ra) */
}

int vd_keypad_index(char key)
{
    static const char layout[] = "123A456B789C*0#D";
    int i;
    for (i = 0; i < 16; i++) if (layout[i] == key) return i;
    return -1;
}

int vd_keypad_line(const vd_keypad_t *k, int line, const int low[8])
{
    int i;
    for (i = 0; i < 4; i++) {
        if (line < 4 && low[4 + i] && (k->pressed >> (line * 4 + i)) & 1u) return 0;        /* hàng line, cột i */
        if (line >= 4 && low[i] && (k->pressed >> (i * 4 + (line - 4))) & 1u) return 0;   /* hàng i, cột line */
    }
    return 1;
}

/* ======================================================================= */
/* P2a (PROJECT_SPEC 32.3): BME280                                         */
/* ======================================================================= */

/* Hiệu chỉnh của một con chip thật (giá trị điển hình hay gặp), little-endian như trong thanh ghi */
#define BME_T1 27504
#define BME_T2 26435
#define BME_T3 (-1000)
#define BME_P1 36477
#define BME_P2 (-10685)
#define BME_P3 3024
#define BME_P4 2855
#define BME_P5 140
#define BME_P6 (-7)
#define BME_P7 15500
#define BME_P8 (-14600)
#define BME_P9 6000
#define BME_H1 75
#define BME_H2 370
#define BME_H3 0
#define BME_H4 313
#define BME_H5 50
#define BME_H6 30
#define LE16(v) (uint8_t)((uint16_t)(v) & 0xFFu), (uint8_t)(((uint16_t)(v) >> 8) & 0xFFu)

const uint8_t vd_bme280_calib1[26] = {
    LE16(BME_T1), LE16(BME_T2), LE16(BME_T3),
    LE16(BME_P1), LE16(BME_P2), LE16(BME_P3), LE16(BME_P4), LE16(BME_P5), LE16(BME_P6), LE16(BME_P7), LE16(BME_P8),
    LE16(BME_P9), 0x00 /* 0xA0 */, BME_H1 /* 0xA1 */
};
const uint8_t vd_bme280_calib2[7] = {
    LE16(BME_H2), BME_H3,
    (uint8_t)(BME_H4 >> 4), (uint8_t)((BME_H4 & 0x0F) | ((BME_H5 & 0x0F) << 4)), (uint8_t)(BME_H5 >> 4),
    (uint8_t)BME_H6
};

int32_t vd_bme280_comp_t(int32_t adc_t, int32_t *t_fine)
{
    int32_t var1 = ((((adc_t >> 3) - ((int32_t)BME_T1 << 1))) * (int32_t)BME_T2) >> 11;
    int32_t var2 = (((((adc_t >> 4) - (int32_t)BME_T1) * ((adc_t >> 4) - (int32_t)BME_T1)) >> 12) * (int32_t)BME_T3) >> 14;
    int32_t tf = var1 + var2;
    if (t_fine) *t_fine = tf;
    return (tf * 5 + 128) >> 8;
}

uint32_t vd_bme280_comp_p(int32_t adc_p, int32_t t_fine)
{
    int64_t var1 = (int64_t)t_fine - 128000, var2, p;
    var2 = var1 * var1 * (int64_t)BME_P6;
    var2 = var2 + ((var1 * (int64_t)BME_P5) << 17);
    var2 = var2 + (((int64_t)BME_P4) << 35);
    var1 = ((var1 * var1 * (int64_t)BME_P3) >> 8) + ((var1 * (int64_t)BME_P2) << 12);
    var1 = (((((int64_t)1) << 47) + var1) * (int64_t)BME_P1) >> 33;
    if (var1 == 0) return 0;
    p = 1048576 - adc_p;
    p = (((p << 31) - var2) * 3125) / var1;
    var1 = (((int64_t)BME_P9) * (p >> 13) * (p >> 13)) >> 25;
    var2 = (((int64_t)BME_P8) * p) >> 19;
    p = ((p + var1 + var2) >> 8) + (((int64_t)BME_P7) << 4);
    return (uint32_t)p;
}

uint32_t vd_bme280_comp_h(int32_t adc_h, int32_t t_fine)
{
    int32_t v = t_fine - (int32_t)76800;
    v = (((((adc_h << 14) - (((int32_t)BME_H4) << 20) - (((int32_t)BME_H5) * v)) + (int32_t)16384) >> 15)
         * (((((((v * (int32_t)BME_H6) >> 10) * (((v * (int32_t)BME_H3) >> 11) + (int32_t)32768)) >> 10)
              + (int32_t)2097152) * (int32_t)BME_H2 + 8192) >> 14));
    v = v - (((((v >> 15) * (v >> 15)) >> 7) * (int32_t)BME_H1) >> 4);
    v = v < 0 ? 0 : v;
    v = v > 419430400 ? 419430400 : v;
    return (uint32_t)(v >> 12);
}

/* Tìm dữ liệu thô 20 bit (16 bit với ẩm) cho kết quả bù gần giá trị muốn nhất (hàm bù đơn điệu) */
static int32_t bme_inv_t(int32_t t_mc)
{
    int32_t lo = 0, hi = 0xFFFFF, want = t_mc / 10;          /* 0,01 °C */
    while (lo < hi) {
        int32_t mid = lo + (hi - lo) / 2;
        if (vd_bme280_comp_t(mid, NULL) < want) lo = mid + 1; else hi = mid;
    }
    return lo;
}

static int32_t bme_inv_p(int32_t p_pa, int32_t tf)
{
    int32_t lo = 0, hi = 0xFFFFF, best;                       /* áp suất giảm khi adc_P tăng */
    uint32_t want = (uint32_t)p_pa * 256u + 128u;             /* giữa ô Pa: code chia 256 (cắt) vẫn ra đúng Pa */
    while (lo < hi) {
        int32_t mid = lo + (hi - lo) / 2;
        if (vd_bme280_comp_p(mid, tf) > want) lo = mid + 1; else hi = mid;
    }
    best = lo;
    if (lo > 0) {
        uint32_t a = vd_bme280_comp_p(lo, tf), b = vd_bme280_comp_p(lo - 1, tf);
        if ((b > want ? b - want : want - b) < (a > want ? a - want : want - a)) best = lo - 1;
    }
    return best;
}

static int32_t bme_inv_h(int32_t h_m, int32_t tf)
{
    int32_t lo = 0, hi = 0xFFFF;
    uint32_t want = (uint32_t)(((int64_t)h_m * 1024 + 500) / 1000);
    while (lo < hi) {
        int32_t mid = lo + (hi - lo) / 2;
        if (vd_bme280_comp_h(mid, tf) < want) lo = mid + 1; else hi = mid;
    }
    return lo;
}

static const uint8_t k_bme_os[8] = { 0, 1, 2, 4, 8, 16, 16, 16 };
static const uint32_t k_bme_tsb_us[8] = { 500, 62500, 125000, 250000, 500000, 1000000, 10000, 20000 };

static uint32_t bme_tmeas_us(const vd_bme280_t *b)
{
    uint32_t ot = k_bme_os[(b->ctrl_meas >> 5) & 7], op = k_bme_os[(b->ctrl_meas >> 2) & 7];
    uint32_t oh = k_bme_os[b->ctrl_hum_lat & 7];
    uint32_t us = 1000u + 2000u * ot;                          /* datasheet phụ lục B (điển hình) */
    if (op) us += 2000u * op + 500u;
    if (oh) us += 2000u * oh + 500u;
    return us;
}

static void bme_latch(vd_bme280_t *b, int32_t t_mc, int32_t h_m, int32_t p_pa)
{
    int32_t tf = 0, at = 0x80000, ap = 0x80000, ah = 0x8000;
    if (t_mc < -40000) t_mc = -40000;
    if (t_mc > 85000) t_mc = 85000;
    if ((b->ctrl_meas >> 5) & 7) {
        at = bme_inv_t(t_mc);
        vd_bme280_comp_t(at, &tf);
        if ((b->ctrl_meas >> 2) & 7) ap = bme_inv_p(p_pa, tf);
        if (b->ctrl_hum_lat & 7) ah = bme_inv_h(h_m, tf);
    }
    b->data[0] = (uint8_t)(ap >> 12); b->data[1] = (uint8_t)(ap >> 4); b->data[2] = (uint8_t)((ap & 0xF) << 4);
    b->data[3] = (uint8_t)(at >> 12); b->data[4] = (uint8_t)(at >> 4); b->data[5] = (uint8_t)((at & 0xF) << 4);
    b->data[6] = (uint8_t)(ah >> 8); b->data[7] = (uint8_t)ah;
}

/* Đẩy mô hình tới `now`: kết thúc lần đo forced, chu kỳ normal */
static void bme_advance(vd_bme280_t *b, uint64_t now, int32_t t_mc, int32_t h_m, int32_t p_pa)
{
    int mode = b->ctrl_meas & 3;
    if (!b->measuring || now < b->t_end) return;
    bme_latch(b, t_mc, h_m, p_pa);
    if (mode == 3) {                                           /* normal: đo -> nghỉ t_sb -> đo ... */
        uint64_t period = (uint64_t)bme_tmeas_us(b) + k_bme_tsb_us[(b->config >> 5) & 7];
        while (b->t_end <= now) b->t_end += period;
        /* đang trong pha đo của chu kỳ mới nếu now >= t_end - tmeas */
    } else {
        b->measuring = 0;
        b->ctrl_meas &= (uint8_t)~3u;                          /* forced xong -> sleep */
    }
}

void vd_bme280_init(vd_bme280_t *b)
{
    memset(b, 0, sizeof *b);
    b->data[0] = 0x80; b->data[3] = 0x80; b->data[6] = 0x80;  /* giá trị sau reset */
}

static void bme_reg_write(vd_bme280_t *b, uint8_t reg, uint8_t v, uint64_t now, int32_t t, int32_t h, int32_t p)
{
    if (reg == 0xE0) { if (v == 0xB6) vd_bme280_init(b); return; }
    if (reg == 0xF2) { b->ctrl_hum = v & 7; return; }
    if (reg == 0xF5) { b->config = v & 0xFD; return; }
    if (reg == 0xF4) {
        bme_advance(b, now, t, h, p);
        b->ctrl_meas = v;
        b->ctrl_hum_lat = b->ctrl_hum;                         /* ctrl_hum chỉ có hiệu lực sau khi ghi ctrl_meas */
        if ((v & 3) == 0) { b->measuring = 0; return; }
        b->measuring = 1;
        b->t_end = now + bme_tmeas_us(b);
    }
}

void vd_bme280_write(vd_bme280_t *b, const uint8_t *d, size_t n, uint64_t now, int32_t t_mc, int32_t h_m, int32_t p_pa)
{
    size_t i = 1;
    if (n == 0) return;
    b->ptr = d[0];
    while (i < n) {                                            /* (thanh ghi, dữ liệu), (thanh ghi, dữ liệu)... */
        bme_reg_write(b, b->ptr, d[i++], now, t_mc, h_m, p_pa);
        if (i < n) b->ptr = d[i++];
    }
}

void vd_bme280_read(vd_bme280_t *b, uint8_t *d, size_t n, uint64_t now, int32_t t_mc, int32_t h_m, int32_t p_pa)
{
    size_t i;
    bme_advance(b, now, t_mc, h_m, p_pa);
    for (i = 0; i < n; i++, b->ptr++) {
        uint8_t r = b->ptr, v = 0;
        if (r >= 0x88 && r <= 0xA1) v = vd_bme280_calib1[r - 0x88];
        else if (r >= 0xE1 && r <= 0xE7) v = vd_bme280_calib2[r - 0xE1];
        else if (r == 0xD0) v = 0x60;
        else if (r == 0xF2) v = b->ctrl_hum;
        else if (r == 0xF3) {
            int in_meas = b->measuring && ((b->ctrl_meas & 3) != 3 ? now < b->t_end
                                           : now + bme_tmeas_us(b) >= b->t_end);
            v = (uint8_t)(in_meas ? 0x08 : 0x00);
        }
        else if (r == 0xF4) v = b->ctrl_meas;
        else if (r == 0xF5) v = b->config;
        else if (r >= 0xF7 && r <= 0xFE) v = b->data[r - 0xF7];
        d[i] = v;
    }
}

/* ======================================================================= */
/* P2a (PROJECT_SPEC 32.3): BH1750                                         */
/* ======================================================================= */

static uint32_t bh_tmeas_us(const vd_bh1750_t *b)
{
    uint32_t base = (b->mode & 0x0F) == 0x03 ? 16000u : 120000u;   /* L 16 ms, H/H2 120 ms ở MTreg 69 */
    return base * (uint32_t)b->mtreg / 69u;
}

static uint16_t bh_count(const vd_bh1750_t *b, int32_t lux)
{
    double c;
    if (lux < 0) lux = 0;
    c = (double)lux * 1.2 * (double)b->mtreg / 69.0;
    if ((b->mode & 0x0F) == 0x01) c *= 2.0;                    /* H2: nửa lux mỗi đếm */
    if (c > 65535.0) c = 65535.0;
    if ((b->mode & 0x0F) == 0x03) return (uint16_t)((uint32_t)c & ~3u);   /* L: độ phân giải 4 lx */
    return (uint16_t)c;
}

static void bh_advance(vd_bh1750_t *b, uint64_t now, int32_t lux)
{
    if (!b->measuring || now < b->t_end) return;
    b->result = bh_count(b, lux);
    if (b->mode & 0x20) {                                     /* một lần: xong thì tự power down */
        b->measuring = 0;
        b->on = 0;
    } else {
        uint64_t t = bh_tmeas_us(b);
        while (b->t_end <= now) b->t_end += t;
    }
}

void vd_bh1750_init(vd_bh1750_t *b)
{
    memset(b, 0, sizeof *b);
    b->mtreg = 69;
}

void vd_bh1750_write(vd_bh1750_t *b, const uint8_t *d, size_t n, uint64_t now, int32_t lux)
{
    size_t i;
    for (i = 0; i < n; i++) {
        uint8_t op = d[i];
        bh_advance(b, now, lux);
        if (op == 0x00) { b->on = 0; b->measuring = 0; }
        else if (op == 0x01) b->on = 1;
        else if (op == 0x07) { if (b->on) b->result = 0; }
        else if (op == 0x10 || op == 0x11 || op == 0x13 || op == 0x20 || op == 0x21 || op == 0x23) {
            b->on = 1;
            b->mode = op;
            b->measuring = 1;
            b->t_end = now + bh_tmeas_us(b);
        }
        else if ((op & 0xF8) == 0x40) b->mtreg = (b->mtreg & 0x1F) | ((op & 7) << 5);
        else if ((op & 0xE0) == 0x60) b->mtreg = (b->mtreg & 0xE0) | (op & 0x1F);
        if (b->mtreg < 31) b->mtreg = 31;
        if (b->mtreg > 254) b->mtreg = 254;
    }
}

void vd_bh1750_read(vd_bh1750_t *b, uint8_t *d, size_t n, uint64_t now, int32_t lux)
{
    size_t i;
    bh_advance(b, now, lux);
    for (i = 0; i < n; i++) d[i] = (uint8_t)((i & 1) ? (b->result & 0xFF) : (b->result >> 8));
}

/* ======================================================================= */
/* P2b (PROJECT_SPEC 33.3): ADS1115                                        */
/* ======================================================================= */

static const int32_t k_ads_fs_uv[8] = { 6144000, 4096000, 2048000, 1024000, 512000, 256000, 256000, 256000 };
static const uint32_t k_ads_sps[8] = { 8, 16, 32, 64, 128, 250, 475, 860 };

static uint64_t ads_conv_us(const vd_ads1115_t *a)
{
    return 1000000u / k_ads_sps[(a->config >> 5) & 7] + 25u;    /* 1/DR + thời gian thức dậy */
}

static int16_t ads_sample(const vd_ads1115_t *a, const int32_t mv[4])
{
    static const int8_t pos[8] = { 0, 0, 1, 2, 0, 1, 2, 3 }, neg[8] = { 1, 3, 3, 3, -1, -1, -1, -1 };
    int mux = (a->config >> 12) & 7;
    int64_t uv = (int64_t)mv[pos[mux]] * 1000 - (neg[mux] >= 0 ? (int64_t)mv[neg[mux]] * 1000 : 0);
    int64_t fs = k_ads_fs_uv[(a->config >> 9) & 7];
    int64_t code = (uv * 32768 + (uv >= 0 ? fs / 2 : -fs / 2)) / fs;
    if (code > 32767) code = 32767;
    if (code < -32768) code = -32768;
    return (int16_t)code;
}

static void ads_advance(vd_ads1115_t *a, uint64_t now, const int32_t mv[4])
{
    if (a->converting && now >= a->t_end) {
        a->conv = ads_sample(a, mv);
        if (a->config & 0x0100) {                  /* single-shot: xong -> OS = 1, nghỉ */
            a->converting = 0;
            a->config |= 0x8000;
        } else {
            uint64_t t = ads_conv_us(a);
            while (a->t_end <= now) a->t_end += t;
        }
    }
}

void vd_ads1115_init(vd_ads1115_t *a)
{
    memset(a, 0, sizeof *a);
    a->config = 0x8583;
    a->lo = 0x8000;
    a->hi = 0x7FFF;
}

void vd_ads1115_write(vd_ads1115_t *a, const uint8_t *d, size_t n, uint64_t now, const int32_t mv[4])
{
    if (n == 0) return;
    ads_advance(a, now, mv);
    a->ptr = d[0] & 3;
    if (n >= 3) {                                   /* con trỏ + 2 byte (MSB trước) */
        uint16_t v = (uint16_t)((d[1] << 8) | d[2]);
        if (a->ptr == 1) {
            int start = (v & 0x8000) != 0;
            a->config = (uint16_t)(v & 0x7FFF) | (a->config & 0x8000);
            if (!(v & 0x0100)) {                    /* liên tục: đo ngay và lặp */
                a->converting = 1;
                a->config &= 0x7FFF;
                a->t_end = now + ads_conv_us(a);
            } else if (start) {                     /* single-shot: OS = 1 bắt đầu một lần đo */
                a->converting = 1;
                a->config &= 0x7FFF;                /* đọc OS = 0 khi đang đo */
                a->t_end = now + ads_conv_us(a);
            } else {
                a->config |= a->converting ? 0 : 0x8000;
            }
        } else if (a->ptr == 2) a->lo = v;
        else if (a->ptr == 3) a->hi = v;
    }
}

void vd_ads1115_read(vd_ads1115_t *a, uint8_t *d, size_t n, uint64_t now, const int32_t mv[4])
{
    size_t i;
    uint16_t v;
    ads_advance(a, now, mv);
    v = a->ptr == 0 ? (uint16_t)a->conv : a->ptr == 1 ? a->config : a->ptr == 2 ? a->lo : a->hi;
    for (i = 0; i < n; i++) d[i] = (uint8_t)((i & 1) ? (v & 0xFF) : (v >> 8));
}

/* ======================================================================= */
/* P2b (PROJECT_SPEC 33.3): INA219                                         */
/* ======================================================================= */

void vd_ina219_init(vd_ina219_t *i)
{
    memset(i, 0, sizeof *i);
    i->config = 0x399F;
}

static uint16_t ina_reg(vd_ina219_t *ina, int ptr, int32_t bus_mv, int32_t current_ma, int32_t shunt_mohm)
{
    int32_t shunt_10uv = (int32_t)(((int64_t)current_ma * shunt_mohm + 5) / 10);   /* mA × mΩ = µV; /10 -> LSB 10 µV */
    int32_t lim = (40 << ((ina->config >> 11) & 3)) * 100;                         /* PG ±40/80/160/320 mV, LSB 10 µV */
    int32_t cur, pwr;
    if (shunt_10uv > lim) shunt_10uv = lim;
    if (shunt_10uv < -lim) shunt_10uv = -lim;
    cur = (int32_t)(((int64_t)shunt_10uv * ina->cal) / 4096);
    pwr = (int32_t)(((int64_t)(cur < 0 ? -cur : cur) * (bus_mv / 4)) / 5000);
    switch (ptr) {
    case 0: return ina->config;
    case 1: return (uint16_t)(int16_t)shunt_10uv;
    case 2: {
        int32_t b = bus_mv / 4;
        uint16_t r = (uint16_t)((b > 8191 ? 8191 : b) << 3);
        if (ina->cnvr) r |= 2;
        if (bus_mv > (((ina->config >> 13) & 1) ? 32000 : 16000)) r |= 1;     /* OVF khi vượt dải BRNG */
        return r;
    }
    case 3: ina->cnvr = 0; return (uint16_t)(pwr > 65535 ? 65535 : pwr);
    case 4: return (uint16_t)(int16_t)(cur > 32767 ? 32767 : cur < -32768 ? -32768 : cur);
    case 5: return ina->cal;
    default: return 0;
    }
}

void vd_ina219_write(vd_ina219_t *ina, const uint8_t *d, size_t n, int32_t bus_mv, int32_t current_ma, int32_t shunt_mohm)
{
    (void)bus_mv; (void)current_ma; (void)shunt_mohm;
    if (n == 0) return;
    ina->ptr = d[0];
    if (n >= 3) {
        uint16_t v = (uint16_t)((d[1] << 8) | d[2]);
        if (ina->ptr == 0) {
            if (v & 0x8000) vd_ina219_init(ina);      /* RST */
            else { ina->config = v; ina->cnvr = 1; }
        } else if (ina->ptr == 5) {
            ina->cal = (uint16_t)(v & 0xFFFE);        /* bit 0 luôn 0 */
            ina->cnvr = 1;
        }
    }
}

void vd_ina219_read(vd_ina219_t *ina, uint8_t *d, size_t n, int32_t bus_mv, int32_t current_ma, int32_t shunt_mohm)
{
    size_t i;
    uint16_t v;
    ina->cnvr = 1;                                    /* đo liên tục (mặc định): luôn có kết quả mới */
    v = ina_reg(ina, ina->ptr, bus_mv, current_ma, shunt_mohm);
    for (i = 0; i < n; i++) d[i] = (uint8_t)((i & 1) ? (v & 0xFF) : (v >> 8));
}

/* ======================================================================= */
/* P2c (34.5): MCP23017                                                      */
/* ======================================================================= */

enum { MCP_IODIR = 0x00, MCP_IPOL = 0x02, MCP_GPINTEN = 0x04, MCP_DEFVAL = 0x06, MCP_INTCON = 0x08, MCP_IOCON = 0x0A,
       MCP_GPPU = 0x0C, MCP_INTF = 0x0E, MCP_INTCAP = 0x10, MCP_GPIO = 0x12, MCP_OLAT = 0x14 };

static uint16_t mcp16(const vd_mcp23017_t *m, int r) { return (uint16_t)(m->reg[r] | (m->reg[r + 1] << 8)); }

void vd_mcp23017_init(vd_mcp23017_t *m)
{
    memset(m, 0, sizeof *m);
    m->reg[MCP_IODIR] = m->reg[MCP_IODIR + 1] = 0xFF;
}

uint16_t vd_mcp23017_dir(const vd_mcp23017_t *m) { return mcp16(m, MCP_IODIR); }
uint16_t vd_mcp23017_pullup(const vd_mcp23017_t *m) { return mcp16(m, MCP_GPPU); }

uint16_t vd_mcp23017_pins(const vd_mcp23017_t *m)
{
    uint16_t dir = mcp16(m, MCP_IODIR), in;
    in = (uint16_t)((m->drv & m->ext) | (~m->drv & mcp16(m, MCP_GPPU)));
    return (uint16_t)((dir & in) | (~dir & mcp16(m, MCP_OLAT)));
}

static uint16_t mcp_gpio(const vd_mcp23017_t *m)
{
    return (uint16_t)(vd_mcp23017_pins(m) ^ (mcp16(m, MCP_IPOL) & mcp16(m, MCP_IODIR)));
}

/* Ngắt: chỉ chân vào có GPINTEN; INTF của port còn cờ thì chưa nhận ngắt mới (cờ xóa khi đọc GPIO/INTCAP).
 * update_last = 0: chỉ kiểm lại điều kiện so DEFVAL (sau khi đọc xóa cờ), không coi là thay đổi mức. */
static void mcp_eval(vd_mcp23017_t *m, int update_last)
{
    uint16_t pins = vd_mcp23017_pins(m), en = (uint16_t)(mcp16(m, MCP_GPINTEN) & mcp16(m, MCP_IODIR));
    uint16_t con = mcp16(m, MCP_INTCON), def = mcp16(m, MCP_DEFVAL), gp = mcp_gpio(m);
    uint16_t hit = (uint16_t)(en & ((con & (pins ^ def)) | (update_last ? (~con & (pins ^ m->last)) : 0)));
    int p;
    for (p = 0; p < 2; p++) {
        uint8_t h = (uint8_t)(hit >> (8 * p));
        if (h && m->reg[MCP_INTF + p] == 0) {
            m->reg[MCP_INTF + p] = (uint8_t)(h & (uint8_t)(0u - h));      /* bit thấp nhất gây ngắt */
            m->reg[MCP_INTCAP + p] = (uint8_t)(gp >> (8 * p));
        }
    }
    if (update_last) m->last = pins;
}

void vd_mcp23017_drive(vd_mcp23017_t *m, uint16_t drv, uint16_t ext)
{
    m->drv = drv;
    m->ext = ext;
    mcp_eval(m, 1);
}

static void mcp_next(vd_mcp23017_t *m)
{
    if (m->reg[MCP_IOCON] & 0x20u) m->ptr ^= 1u;            /* SEQOP = 1: đứng ở cặp A/B */
    else m->ptr = (uint8_t)((m->ptr + 1u) % 0x16u);
}

void vd_mcp23017_write(vd_mcp23017_t *m, const uint8_t *d, size_t n)
{
    size_t i;
    if (n == 0) return;
    m->ptr = (uint8_t)(d[0] % 0x16u);
    for (i = 1; i < n; i++) {
        uint8_t r = m->ptr, v = d[i];
        if (r == MCP_IOCON || r == MCP_IOCON + 1) {
            m->reg[MCP_IOCON] = m->reg[MCP_IOCON + 1] = (uint8_t)(v & 0x7Eu);   /* BANK cố định 0 */
        } else if (r == MCP_GPIO || r == MCP_GPIO + 1) {
            m->reg[MCP_OLAT + (r & 1u)] = v;                                     /* ghi GPIO = ghi OLAT */
        } else if (r != MCP_INTF && r != MCP_INTF + 1 && r != MCP_INTCAP && r != MCP_INTCAP + 1) {
            m->reg[r] = v;
        }
        mcp_next(m);
    }
    mcp_eval(m, 1);
}

void vd_mcp23017_read(vd_mcp23017_t *m, uint8_t *d, size_t n)
{
    size_t i;
    int cleared = 0;
    for (i = 0; i < n; i++) {
        uint8_t r = m->ptr;
        if (r == MCP_GPIO || r == MCP_GPIO + 1) {
            d[i] = (uint8_t)(mcp_gpio(m) >> (8 * (r & 1u)));
            m->reg[MCP_INTF + (r & 1u)] = 0;
            cleared = 1;
        } else if (r == MCP_INTCAP || r == MCP_INTCAP + 1) {
            d[i] = m->reg[r];
            m->reg[MCP_INTF + (r & 1u)] = 0;
            cleared = 1;
        } else {
            d[i] = m->reg[r];
        }
        mcp_next(m);
    }
    if (cleared) mcp_eval(m, 0);          /* so DEFVAL: điều kiện còn thì ngắt bật lại ngay */
}

int vd_mcp23017_int(const vd_mcp23017_t *m, int which)
{
    uint8_t io = m->reg[MCP_IOCON];
    int a = m->reg[MCP_INTF] != 0, b = m->reg[MCP_INTF + 1] != 0;
    int act = (io & 0x40u) ? (a || b) : (which ? b : a);              /* MIRROR */
    if (io & 0x04u) return act ? 0 : 1;                                   /* ODR: open-drain, kéo lên ngoài */
    return (io & 0x02u) ? act : !act;                                     /* INTPOL */
}

/* ======================================================================= */
/* P2c (34.5): PCA9685                                                       */
/* ======================================================================= */

void vd_pca9685_init(vd_pca9685_t *p)
{
    memset(p, 0, sizeof *p);
    p->reg[0x00] = 0x11;
    p->reg[0x01] = 0x04;
    p->reg[0x02] = 0xE2;
    p->reg[0x03] = 0xE4;
    p->reg[0x04] = 0xE8;
    p->reg[0x05] = 0xE0;
    p->reg[0xFE] = 0x1E;
}

static void pca_next(vd_pca9685_t *p)
{
    if (!(p->reg[0x00] & 0x20u)) return;                                  /* AI = 0: đứng yên */
    if (p->ptr == 0x45u) p->ptr = 0;
    else if (p->ptr == 0xFFu) p->ptr = 0xFAu;
    else p->ptr++;
}

void vd_pca9685_write(vd_pca9685_t *p, const uint8_t *d, size_t n)
{
    size_t i;
    if (n == 0) return;
    p->ptr = d[0];
    for (i = 1; i < n; i++) {
        uint8_t r = p->ptr, v = d[i];
        if (r == 0x00) {
            p->reg[0] = (uint8_t)(v & 0x7Fu);                                /* RESTART: ghi 1 = xóa (không mô hình) */
        } else if (r == 0xFE) {
            if (p->reg[0] & 0x10u) p->reg[0xFE] = v < 3u ? 3u : v;            /* chỉ khi SLEEP */
        } else if (r >= 0xFA && r <= 0xFD) {
            int ch;
            for (ch = 0; ch < 16; ch++) p->reg[0x06 + 4 * ch + (r - 0xFA)] = v;
        } else if (r != 0xFF) {
            p->reg[r] = v;
        }
        pca_next(p);
    }
}

void vd_pca9685_read(vd_pca9685_t *p, uint8_t *d, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {
        uint8_t r = p->ptr;
        d[i] = (r >= 0xFA && r <= 0xFD) ? 0u : p->reg[r];
        pca_next(p);
    }
}

uint32_t vd_pca9685_hz_x10(const vd_pca9685_t *p)
{
    uint64_t div = 4096ull * (p->reg[0xFE] + 1u);
    return (uint32_t)((250000000ull + div / 2u) / div);
}

int vd_pca9685_channel(const vd_pca9685_t *p, int ch, uint32_t *us, uint32_t *duty255)
{
    const uint8_t *c;
    uint32_t on, off, cnt;
    *us = *duty255 = 0;
    if (ch < 0 || ch > 15) return 0;
    c = p->reg + 0x06 + 4 * ch;
    on = c[0] | ((c[1] & 0x0Fu) << 8);
    off = c[2] | ((c[3] & 0x0Fu) << 8);
    if ((p->reg[0] & 0x10u) || (c[3] & 0x10u)) return 0;                     /* SLEEP / full-OFF thắng */
    if (c[1] & 0x10u) { *duty255 = 255; return 2; }                             /* full-ON */
    cnt = (off - on) & 0x0FFFu;
    if (cnt == 0) return 0;
    /* chu kỳ = 4096 × (PRE_SCALE + 1) / 25 MHz -> độ rộng µs = cnt × (PRE_SCALE + 1) / 25 */
    *us = (uint32_t)((cnt * (p->reg[0xFE] + 1u) * 4u + 50u) / 100u);
    *duty255 = (cnt * 255u + 2048u) / 4096u;
    return 1;
}

/* ======================================================================= */
/* P3: DS18B20 trên 1-Wire (35.4)                                           */
/* ======================================================================= */

enum { OW_IDLE, OW_ROM, OW_MATCH, OW_SEARCH, OW_FUNC, OW_WSP, OW_TX, OW_CONV, OW_ONES };

#define OW_RESET_US   200u     /* datasheet 480 µs; khe ghi dài nhất 120 µs -> nhận reset từ 200 µs (QEMU: đồng hồ
                                * chương trình có lúc chạy x2 khi đuổi kịp giờ thật) */
#define OW_W1_MAX_US  30u      /* khe ghi: thấp < 30 µs = 1 (chip lấy mẫu 15..60 µs) */
#define OW_PRES_WAIT  30u
#define OW_PRES_LEN   120u
#define OW_HOLD0_US   45u      /* khe đọc bit 0: giữ thấp 45 µs từ cạnh xuống (chip thật 15..60 µs) */
#define OW_BUSY_US    70u      /* đang Convert: giữ thấp cả khe -> đọc 0 dù lấy mẫu muộn */

uint8_t vd_crc8_maxim(const uint8_t *d, size_t n)
{
    uint8_t c = 0;
    size_t i;
    int k;
    for (i = 0; i < n; i++) {
        uint8_t b = d[i];
        for (k = 0; k < 8; k++) {
            uint8_t mix = (uint8_t)((c ^ b) & 1u);
            c >>= 1;
            if (mix) c ^= 0x8Cu;
            b >>= 1;
        }
    }
    return c;
}

void vd_ow_rom(int id, uint8_t rom[8])
{
    memset(rom, 0, 8);
    rom[0] = 0x28;
    rom[1] = (uint8_t)(id + 1);
    rom[7] = vd_crc8_maxim(rom, 7);
}

int16_t vd_ds18b20_raw(int32_t temp_mc, int bits)
{
    long v, step;
    if (temp_mc < -55000) temp_mc = -55000;
    if (temp_mc > 125000) temp_mc = 125000;
    v = (long)temp_mc * 16;                                  /* 1/16 °C, làm tròn xuống (về -vô cùng) */
    v = v >= 0 ? v / 1000 : -((-v + 999) / 1000);
    if (bits < 9) bits = 9;
    if (bits > 12) bits = 12;
    step = 1L << (12 - bits);
    v = v >= 0 ? v / step * step : -((-v + step - 1) / step * step);
    return (int16_t)v;
}

static int ow_bits(const vd_ow_t *o, int i) { return 9 + ((o->sp[i][4] >> 5) & 3); }

static void ow_sp_crc(vd_ow_t *o, int i) { o->sp[i][8] = vd_crc8_maxim(o->sp[i], 8); }

void vd_ow_init(vd_ow_t *o, int sensors, int pull_ok)
{
    int i;
    memset(o, 0, sizeof *o);
    o->n = sensors < 0 ? 0 : sensors > VD_OW_MAX ? VD_OW_MAX : sensors;
    o->pull_ok = pull_ok;
    for (i = 0; i < o->n; i++) {
        vd_ow_rom(i, o->rom[i]);
        o->ee[i][0] = 0x4B;    /* TH 75 °C */
        o->ee[i][1] = 0x46;    /* TL 70 °C */
        o->ee[i][2] = 0x7F;    /* 12 bit */
        o->sp[i][0] = 0x50;    /* 85,000 °C sau cấp nguồn */
        o->sp[i][1] = 0x05;
        o->sp[i][2] = o->ee[i][0];
        o->sp[i][3] = o->ee[i][1];
        o->sp[i][4] = o->ee[i][2];
        o->sp[i][5] = 0xFF;
        o->sp[i][6] = 0x0C;
        o->sp[i][7] = 0x10;
        ow_sp_crc(o, i);
    }
}

static void ow_update(vd_ow_t *o, uint64_t now)
{
    int i;
    for (i = 0; i < o->n; i++) {
        if (o->converting[i] && now >= o->conv_end[i]) {
            int16_t raw = vd_ds18b20_raw(o->conv_mc[i], ow_bits(o, i));
            o->sp[i][0] = (uint8_t)(raw & 0xFF);
            o->sp[i][1] = (uint8_t)((uint16_t)raw >> 8);
            ow_sp_crc(o, i);
            o->converting[i] = 0;
        }
    }
}

static int ow_bit_of(const uint8_t *b, int k) { return (b[k >> 3] >> (k & 7)) & 1; }

static int ow_is_tx_state(const vd_ow_t *o)
{
    return o->state == OW_TX || o->state == OW_CONV || o->state == OW_ONES
        || (o->state == OW_SEARCH && o->search_phase < 2);
}

/* Bit chip gửi ở khe đọc hiện tại (AND các cảm biến đang chọn); tiến con trỏ. */
static int ow_tx_bit(vd_ow_t *o, uint64_t now)
{
    int i, bit = 1;
    if (o->state == OW_TX) {
        if (o->txpos < o->txlen) {
            for (i = 0; i < o->n; i++)
                if ((o->sel >> i) & 1u) bit &= ow_bit_of(o->txs[i], o->txpos);
            o->txpos++;
        }
        return bit;
    }
    if (o->state == OW_CONV) {
        for (i = 0; i < o->n; i++)
            if (o->converting[i] && now < o->conv_end[i]) return 0;
        return 1;
    }
    if (o->state == OW_SEARCH && o->search_phase < 2) {
        int any = 0;
        for (i = 0; i < o->n; i++) {
            if ((o->sel >> i) & 1u) {
                int b = ow_bit_of(o->rom[i], o->search_bit);
                bit &= o->search_phase == 0 ? b : !b;
                any = 1;
            }
        }
        o->search_phase++;
        return any ? bit : 1;
    }
    return 1;
}

static unsigned ow_all(const vd_ow_t *o) { return (1u << o->n) - 1u; }

static void ow_start_tx(vd_ow_t *o, int bytes, int rom)
{
    int i;
    for (i = 0; i < o->n; i++) memcpy(o->txs[i], rom ? o->rom[i] : o->sp[i], (size_t)bytes);
    o->txlen = bytes * 8;
    o->txpos = 0;
    o->state = OW_TX;
}

static int ow_alarm(const vd_ow_t *o, int i)
{
    int t = (int16_t)(o->sp[i][0] | (o->sp[i][1] << 8)) >> 4;
    return t >= (int8_t)o->sp[i][2] || t <= (int8_t)o->sp[i][3];
}

static void ow_rx_byte(vd_ow_t *o, uint8_t b, uint64_t now, const int32_t *temps)
{
    int i;
    if (o->state == OW_ROM) {
        switch (b) {
        case 0x33: o->sel = ow_all(o); ow_start_tx(o, 8, 1); break;          /* Read ROM */
        case 0x55: o->rxn = 0; memset(o->match, 0, 8); o->state = OW_MATCH; break;
        case 0xCC: o->sel = ow_all(o); o->state = OW_FUNC; break;
        case 0xF0:
        case 0xEC:
            o->sel = 0;
            for (i = 0; i < o->n; i++)
                if (b == 0xF0 || ow_alarm(o, i)) o->sel |= 1u << i;
            o->search_bit = 0;
            o->search_phase = 0;
            o->state = OW_SEARCH;
            break;
        default: o->state = OW_IDLE; break;
        }
        return;
    }
    if (o->state == OW_FUNC) {
        switch (b) {
        case 0x44:
            for (i = 0; i < o->n; i++) {
                if (!((o->sel >> i) & 1u)) continue;
                o->conv_mc[i] = temps ? temps[i] : 25000;
                o->conv_end[i] = now + (94000ull << (ow_bits(o, i) - 9));
                o->converting[i] = 1;
            }
            o->state = OW_CONV;
            break;
        case 0xBE: ow_start_tx(o, 9, 0); break;
        case 0x4E: o->rxn = 0; o->txpos = 0; o->state = OW_WSP; break;
        case 0x48:
            for (i = 0; i < o->n; i++)
                if ((o->sel >> i) & 1u) memcpy(o->ee[i], o->sp[i] + 2, 3);
            o->state = OW_ONES;
            break;
        case 0xB8:
            for (i = 0; i < o->n; i++)
                if ((o->sel >> i) & 1u) { memcpy(o->sp[i] + 2, o->ee[i], 3); ow_sp_crc(o, i); }
            o->state = OW_ONES;
            break;
        case 0xB4: o->state = OW_ONES; break;      /* nguồn ngoài: đọc 1 */
        default: o->state = OW_IDLE; break;
        }
        return;
    }
    if (o->state == OW_WSP) {
        int k = o->txpos++;               /* đếm byte TH, TL, config */
        for (i = 0; i < o->n; i++) {
            if (!((o->sel >> i) & 1u)) continue;
            o->sp[i][2 + k] = k == 2 ? (uint8_t)((b & 0x60u) | 0x1Fu) : b;
            ow_sp_crc(o, i);
        }
        if (o->txpos >= 3) o->state = OW_IDLE;
    }
}

static void ow_rx_bit(vd_ow_t *o, int bit, uint64_t now, const int32_t *temps)
{
    int i;
    if (o->state == OW_SEARCH && o->search_phase == 2) {
        for (i = 0; i < o->n; i++)
            if (((o->sel >> i) & 1u) && ow_bit_of(o->rom[i], o->search_bit) != bit) o->sel &= ~(1u << i);
        o->search_phase = 0;
        if (++o->search_bit >= 64) o->state = o->sel ? OW_FUNC : OW_IDLE;
        return;
    }
    if (o->state == OW_MATCH) {
        if (bit) o->match[o->rxn >> 3] |= (uint8_t)(1u << (o->rxn & 7));
        if (++o->rxn >= 64) {
            o->sel = 0;
            for (i = 0; i < o->n; i++)
                if (!memcmp(o->match, o->rom[i], 8)) o->sel |= 1u << i;
            o->rxn = 0;
            o->state = o->sel ? OW_FUNC : OW_IDLE;
        }
        return;
    }
    if (o->state == OW_ROM || o->state == OW_FUNC || o->state == OW_WSP) {
        if (bit) o->rx |= (uint8_t)(1u << o->rxn);
        if (++o->rxn >= 8) {
            uint8_t b = o->rx;
            o->rx = 0;
            o->rxn = 0;
            ow_rx_byte(o, b, now, temps);
        }
    }
}

void vd_ow_mcu(vd_ow_t *o, int driving_low, uint64_t now, const int32_t *temps_mc)
{
    if (driving_low) {
        if (!o->mcu_low) {
            o->mcu_low = 1;
            o->low_since = now;
            o->slot_tx = 0;
            if (o->pull_ok && o->n > 0) {
                ow_update(o, now);
                o->slot_tx = ow_is_tx_state(o);
                if (o->slot_tx && !ow_tx_bit(o, now)) {
                    o->hold_start = now;
                    o->hold_end = now + (o->state == OW_CONV ? OW_BUSY_US : OW_HOLD0_US);
                }
            }
        }
        return;
    }
    if (!o->mcu_low) return;
    o->mcu_low = 0;
    if (!o->pull_ok || o->n == 0) return;
    if (now - o->low_since >= OW_RESET_US) {
        ow_update(o, now);
        o->hold_start = now + OW_PRES_WAIT;
        o->hold_end = o->hold_start + OW_PRES_LEN;
        o->state = OW_ROM;
        o->rx = 0;
        o->rxn = 0;
        o->sel = 0;
        o->presences++;
        return;
    }
    if (!o->slot_tx) ow_rx_bit(o, now - o->low_since < OW_W1_MAX_US, now, temps_mc);
}

int vd_ow_waiting(const vd_ow_t *o)
{
    return o->state == OW_CONV;
}

int vd_ow_level(vd_ow_t *o, uint64_t now)
{
    if (o->mcu_low) return 0;
    if (!o->pull_ok) return 1;
    if (now >= o->hold_start && now < o->hold_end) return 0;
    return 1;
}

/* ======================================================================= */
/* P3: WS2812 (35.4)                                                         */
/* ======================================================================= */

void vd_ws2812_init(vd_ws2812_t *w)
{
    memset(w, 0, sizeof *w);
}

int vd_ws2812_pulse(vd_ws2812_t *w, uint32_t high_ns, uint32_t low_ns, int *nbytes)
{
    int bit = -1;
    if (high_ns >= 200u && high_ns <= 550u) bit = 0;
    else if (high_ns >= 650u && high_ns <= 1000u) bit = 1;
    else if (high_ns == 0u) bit = -2;                         /* chỉ có mức thấp (item chốt) */
    if (bit == -1) w->bad = 1;
    if (bit >= 0) {
        if (w->nbits < VD_WS_MAX * 24) {
            if (bit) w->buf[w->nbits >> 3] |= (uint8_t)(0x80u >> (w->nbits & 7));
            else w->buf[w->nbits >> 3] &= (uint8_t)~(0x80u >> (w->nbits & 7));
        } else {
            w->bad = 1;
        }
        w->nbits++;
    }
    if (low_ns >= 50000u) {
        int r;
        if (w->nbits == 0 && !w->bad) return 0;
        r = (!w->bad && w->nbits % 24 == 0) ? 1 : -1;
        if (nbytes) *nbytes = r == 1 ? w->nbits / 8 : 0;
        w->nbits = 0;
        w->bad = 0;
        return r;
    }
    return 0;
}

void vd_ws2812_format(const uint8_t *grb, int n, char *out)
{
    static const char hx[] = "0123456789abcdef";
    int i, k;
    char *p = out;
    for (i = 0; i < n; i++) {
        uint8_t c[3];
        c[0] = grb[3 * i + 1];
        c[1] = grb[3 * i];
        c[2] = grb[3 * i + 2];
        if (i) *p++ = ' ';
        for (k = 0; k < 3; k++) {
            *p++ = hx[c[k] >> 4];
            *p++ = hx[c[k] & 15];
        }
    }
    *p = 0;
}

/* ======================================================================= */
/* P4.0 (42.4): MAX7219 (datasheet Maxim 19-4452)                           */
/* ======================================================================= */

void vd_max7219_init(vd_max7219_t *d, int count)
{
    memset(d, 0, sizeof *d);
    d->count = count < 1 ? 1 : count > VD_MAX7219_MAX ? VD_MAX7219_MAX : count;
}

void vd_max7219_byte(vd_max7219_t *d, uint8_t b)
{
    int k, bit;
    for (bit = 7; bit >= 0; bit--) {        /* dịch từng bit: DOUT của module k vào DIN của module k+1 */
        unsigned in = (b >> bit) & 1u;
        for (k = 0; k < d->count; k++) {
            unsigned out = (d->shift[k] >> 15) & 1u;
            d->shift[k] = (uint16_t)((d->shift[k] << 1) | in);
            in = out;
        }
    }
}

void vd_max7219_latch(vd_max7219_t *d)
{
    int k;
    for (k = 0; k < d->count; k++) {
        unsigned addr = (d->shift[k] >> 8) & 0x0Fu, v = d->shift[k] & 0xFFu;
        if (addr >= 1 && addr <= 8) d->m[k].digit[addr - 1] = (uint8_t)v;
        else if (addr == 0x9) d->m[k].decode = (uint8_t)v;
        else if (addr == 0xA) d->m[k].intensity = (uint8_t)(v & 0x0F);
        else if (addr == 0xB) d->m[k].scan = (uint8_t)(v & 0x07);
        else if (addr == 0xC) d->m[k].on = (uint8_t)(v & 1u);
        else if (addr == 0xF) d->m[k].test = (uint8_t)(v & 1u);
    }
}

/* Code B (bảng 5): 0-9, '-', E, H, L, P, trống -> đoạn D6..D0 = A..G; D7 = DP giữ từ dữ liệu */
static const uint8_t k_codeb[16] = { 0x7E, 0x30, 0x6D, 0x79, 0x33, 0x5B, 0x5F, 0x70,
                                      0x7F, 0x7B, 0x01, 0x4F, 0x37, 0x0E, 0x67, 0x00 };

void vd_max7219_rows(const vd_max7219_t *d, int k, uint8_t rows[8])
{
    int r;
    if (k < 0 || k >= d->count) { memset(rows, 0, 8); return; }
    for (r = 0; r < 8; r++) {
        uint8_t v = d->m[k].digit[r];
        if (d->m[k].decode & (1u << r)) v = (uint8_t)((v & 0x80u) | k_codeb[v & 0x0Fu]);
        if (d->m[k].test) v = 0xFF;
        else if (!d->m[k].on || r > d->m[k].scan) v = 0;
        rows[r] = v;
    }
}

/* ======================================================================= */
/* P4.0 (42.4): MCP3008 (Microchip DS21295, hình 5-1)                       */
/* ======================================================================= */

void vd_mcp3008_select(vd_mcp3008_t *d)
{
    memset(d, 0, sizeof *d);
}

static uint16_t mcp_sample(const vd_mcp3008_t *d, const int32_t mv[8], int32_t vref)
{
    int32_t v;
    long long c;
    if (d->sgl) v = mv[d->ch & 7];
    else {                                   /* vi sai: D0 chọn cặp IN+/IN- (bảng 5-2) */
        int p = d->ch & 6;
        v = (d->ch & 1) ? mv[p + 1] - mv[p] : mv[p] - mv[p + 1];
    }
    if (v <= 0 || vref <= 0) return 0;
    c = ((long long)v * 1024 + vref / 2) / vref;
    return (uint16_t)(c > 1023 ? 1023 : c);
}

uint8_t vd_mcp3008_byte(vd_mcp3008_t *d, uint8_t tx, const int32_t mv[8], int32_t vref_mv)
{
    uint8_t rx = 0;
    int bit;
    for (bit = 7; bit >= 0; bit--) {
        unsigned in = (tx >> bit) & 1u, out = 1u;     /* DOUT ở Hi-Z trước khi có dữ liệu: đọc 1 (kéo lên) */
        switch (d->state) {
        case 0: if (in) d->state = 1; break;
        case 1: d->sgl = (int)in; d->ch = 0; d->state = 2; break;
        case 2: case 3: case 4:
            d->ch = (d->ch << 1) | (int)in;
            d->state++;
            if (d->state == 5) d->code = mcp_sample(d, mv, vref_mv);
            break;
        case 5: d->state = 6; break;                               /* chu kỳ lấy mẫu: DOUT Hi-Z */
        case 6: out = 0; d->state = 7; d->nout = 0; break;         /* null bit */
        default:
            if (d->nout < 10) out = (d->code >> (9 - d->nout)) & 1u;             /* MSB trước */
            else if (d->nout < 19) out = (d->code >> (d->nout - 9)) & 1u;       /* LSB trước (B1..B9) */
            else out = 0;
            d->nout++;
            break;
        }
        rx = (uint8_t)((rx << 1) | out);
    }
    return rx;
}
