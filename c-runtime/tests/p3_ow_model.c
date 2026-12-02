/* P3 (35.4): kiểm mô hình DS18B20 1-Wire (vd_ow_*) + giải mã WS2812 bằng master bit-bang chuẩn (Maxim AN187). check_project t_p3_models dịch và chạy; dòng cuối phải là ALL OK. */
#include "vhal_devices.h"
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

static vd_ow_t O;
static uint64_t T;
static int32_t temps[4] = { 25000, 30000, -10125, 125000 };
static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL %d: ", __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

static void low(void) { vd_ow_mcu(&O, 1, T, temps); }
static void rel(void) { vd_ow_mcu(&O, 0, T, temps); }
static int rd(void) { return vd_ow_level(&O, T); }

static int ow_reset(void)
{
    int p;
    low(); T += 480; rel(); T += 70; p = !rd(); T += 410;
    return p;
}
static void wbit(int b)
{
    if (b) { low(); T += 10; rel(); T += 55; }
    else { low(); T += 65; rel(); T += 5; }
}
static int rbit(void)
{
    int r;
    low(); T += 3; rel(); T += 10; r = rd(); T += 53;
    return r;
}
static void wbyte(int v) { int i; for (i = 0; i < 8; i++) wbit((v >> i) & 1); }
static int rbyte(void) { int i, v = 0; for (i = 0; i < 8; i++) v |= rbit() << i; return v; }

/* Maxim search (giống thư viện OneWire) */
static uint8_t ROM[8];
static int LastDiscrepancy, LastDeviceFlag;
static int search(uint8_t *out, int cmd)
{
    int id_bit_number = 1, last_zero = 0, rom_byte_number = 0, search_result = 0;
    uint8_t rom_byte_mask = 1;
    if (LastDeviceFlag) return 0;
    if (!ow_reset()) { LastDiscrepancy = 0; return 0; }
    wbyte(cmd);
    do {
        int id_bit = rbit(), cmp_id_bit = rbit(), dir;
        if (id_bit && cmp_id_bit) break;
        if (id_bit != cmp_id_bit) dir = id_bit;
        else {
            if (id_bit_number < LastDiscrepancy) dir = (ROM[rom_byte_number] & rom_byte_mask) > 0;
            else dir = id_bit_number == LastDiscrepancy;
            if (!dir) last_zero = id_bit_number;
        }
        if (dir) ROM[rom_byte_number] |= rom_byte_mask; else ROM[rom_byte_number] &= (uint8_t)~rom_byte_mask;
        wbit(dir);
        id_bit_number++;
        rom_byte_mask <<= 1;
        if (rom_byte_mask == 0) { rom_byte_number++; rom_byte_mask = 1; }
    } while (rom_byte_number < 8);
    if (id_bit_number >= 65) {
        LastDiscrepancy = last_zero;
        if (LastDiscrepancy == 0) LastDeviceFlag = 1;
        search_result = 1;
    }
    if (!search_result || !ROM[0]) { LastDiscrepancy = 0; LastDeviceFlag = 0; return 0; }
    memcpy(out, ROM, 8);
    return 1;
}
static void reset_search(void) { LastDiscrepancy = 0; LastDeviceFlag = 0; memset(ROM, 0, 8); }

static void read_sp(const uint8_t *rom, uint8_t sp[9])
{
    int i;
    ow_reset();
    if (rom) { wbyte(0x55); for (i = 0; i < 8; i++) wbyte(rom[i]); } else wbyte(0xCC);
    wbyte(0xBE);
    for (i = 0; i < 9; i++) sp[i] = (uint8_t)rbyte();
}

int main(void)
{
    uint8_t roms[4][8], sp[9], r[8];
    int n, i, k;
    /* 4 cảm biến: search tìm đủ 4, CRC đúng */
    vd_ow_init(&O, 4, 1);
    reset_search();
    for (n = 0; n < 6 && search(roms[n], 0xF0); n++) { }
    CHECK(n == 4, "search found %d", n);
    for (i = 0; i < n; i++) {
        CHECK(roms[i][0] == 0x28 && vd_crc8_maxim(roms[i], 7) == roms[i][7], "rom crc %d", i);
        printf("rom %d: ", i); for (k = 0; k < 8; k++) printf("%02x", roms[i][k]); printf("\n");
    }
    /* trước Convert: 85 °C */
    read_sp(roms[0], sp);
    CHECK(sp[0] == 0x50 && sp[1] == 0x05 && vd_crc8_maxim(sp, 8) == sp[8], "85C %02x %02x", sp[0], sp[1]);
    /* Convert tất cả: đang chuyển đổi đọc 0, sau 750 ms đọc 1 */
    ow_reset(); wbyte(0xCC); wbyte(0x44);
    CHECK(rbit() == 0, "busy");
    T += 700000; CHECK(rbit() == 0, "busy 700ms");
    T += 60000; CHECK(rbit() == 1, "done 760ms");
    temps[1] = 99000;      /* đổi sau khi bắt đầu Convert: không ảnh hưởng */
    for (i = 0; i < 4; i++) {
        uint8_t rom[8];
        int16_t raw;
        vd_ow_rom(i, rom);
        read_sp(rom, sp);
        raw = (int16_t)(sp[0] | (sp[1] << 8));
        CHECK(vd_crc8_maxim(sp, 8) == sp[8], "sp crc %d", i);
        printf("id %d raw %d (%.4f C)\n", i, raw, raw / 16.0);
    }
    vd_ow_rom(1, r); read_sp(r, sp);
    CHECK((int16_t)(sp[0] | (sp[1] << 8)) == 480, "30C sensor1 got %d", (int16_t)(sp[0] | (sp[1] << 8)));
    vd_ow_rom(2, r); read_sp(r, sp);
    CHECK((int16_t)(sp[0] | (sp[1] << 8)) == -162, "-10.125 -> -162 got %d", (int16_t)(sp[0] | (sp[1] << 8)));
    /* 9 bit: Write scratchpad cfg 0x1F, convert 94 ms */
    temps[0] = 25300;
    vd_ow_rom(0, r);
    ow_reset(); wbyte(0x55); for (i = 0; i < 8; i++) wbyte(r[i]); wbyte(0x4E); wbyte(0x10); wbyte(0x05); wbyte(0x1F);
    ow_reset(); wbyte(0x55); for (i = 0; i < 8; i++) wbyte(r[i]); wbyte(0x44);
    T += 90000; CHECK(rbit() == 0, "9bit busy 90ms");
    T += 6000; CHECK(rbit() == 1, "9bit done 96ms");
    read_sp(r, sp);
    CHECK(sp[2] == 0x10 && sp[3] == 0x05 && sp[4] == 0x1F, "wsp %02x %02x %02x", sp[2], sp[3], sp[4]);
    CHECK((int16_t)(sp[0] | (sp[1] << 8)) == 400, "9bit 25.3 -> 25.0 got %d", (int16_t)(sp[0] | (sp[1] << 8)));
    /* alarm search: sensor0 T=25 >= TH=16 -> alarm; sensor3 125 >= 75 alarm; sensors1 (30<75, >70?) 30 <= 70 TL -> alarm too */
    reset_search();
    for (n = 0; n < 6 && search(roms[n], 0xEC); n++) { }
    printf("alarm devices %d\n", n);
    /* Read ROM with single sensor */
    vd_ow_init(&O, 1, 1);
    CHECK(ow_reset(), "presence");
    wbyte(0x33);
    for (i = 0; i < 8; i++) r[i] = (uint8_t)rbyte();
    CHECK(r[0] == 0x28 && r[1] == 1 && vd_crc8_maxim(r, 7) == r[7], "readrom");
    /* power supply */
    ow_reset(); wbyte(0xCC); wbyte(0xB4); CHECK(rbit() == 1, "power");
    /* no pullup: no presence */
    vd_ow_init(&O, 2, 0);
    CHECK(!ow_reset(), "no pullup presence");
    /* no sensors */
    vd_ow_init(&O, 0, 1);
    CHECK(!ow_reset(), "no sensors presence");
    /* WS2812 */
    {
        vd_ws2812_t w; int nb = 0, rr = 0, b; char s[64];
        uint8_t grb[6] = { 0x00, 0xff, 0x00, 0x80, 0x00, 0x10 };
        vd_ws2812_init(&w);
        for (b = 0; b < 48; b++) {
            int bit = (grb[b / 8] >> (7 - b % 8)) & 1;
            rr = vd_ws2812_pulse(&w, bit ? 800 : 400, b == 47 ? 60000 : 450, &nb);
        }
        CHECK(rr == 1 && nb == 6, "ws rr %d nb %d", rr, nb);
        vd_ws2812_format(w.buf, 2, s);
        CHECK(!strcmp(s, "ff0000 008010"), "ws fmt %s", s);
        vd_ws2812_pulse(&w, 800, 450, &nb);
        rr = vd_ws2812_pulse(&w, 400, 60000, &nb);
        CHECK(rr == -1, "ws bad len %d", rr);
        rr = vd_ws2812_pulse(&w, 1500, 60000, &nb);
        CHECK(rr == -1, "ws bad width %d", rr);
    }
    printf(fails ? "FAILED %d\n" : "ALL OK\n", fails);
    return fails != 0;
}
