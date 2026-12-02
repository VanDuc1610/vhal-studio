/*
 * test_arduino.cpp — Unit test shim Arduino-ESP32 (board esp32_arduino, -DVHAL_NO_MAIN).
 */
#include "Arduino.h"
#include "Wire.h"
#include "vhal_internal.h"
#include "vhal_port.h"

#include <cstdio>
#include <cstring>
#include <string>

static int g_checks, g_failures;
#define CHECK(c) do { g_checks++; if (!(c)) { g_failures++; std::fprintf(stdout, "  FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)
#define CHECK_EQ(a, b) do { long a_ = (long)(a), b_ = (long)(b); g_checks++; if (a_ != b_) { g_failures++; \
    std::fprintf(stdout, "  FAIL %s:%d: %s == %ld, expected %ld\n", __FILE__, __LINE__, #a, a_, b_); } } while (0)

static std::string g_out, g_warn;
static void sink(const char *l, size_t n, void *) { g_out.append(l, n); }
static void wsink(const char *m, void *) { g_warn += m; g_warn += "\n"; }
static void feed(const char *s) { vhal__process_line(s, std::strlen(s)); }
static void btn(int id, int st) { char b[64]; std::snprintf(b, sizeof b, "{\"type\":\"btn\",\"id\":%d,\"state\":%d}", id, st); feed(b); }
static void setup_test() { vhal__test_init(); vhal__set_sink(sink, nullptr); vhal__set_warn_sink(wsink, nullptr); g_out.clear(); g_warn.clear(); }

/* Ghép các trường "text" của uart_tx (unescape tối giản) */
static std::string uart_text()
{
    vhal_uart_available();   /* xả buffer dòng */
    std::string r;
    size_t p = 0;
    while ((p = g_out.find("\"text\":\"", p)) != std::string::npos) {
        p += 8;
        for (; p < g_out.size() && g_out[p] != '"'; p++) {
            if (g_out[p] == '\\' && p + 1 < g_out.size()) {
                char e = g_out[++p];
                r += e == 'n' ? '\n' : e == 'r' ? '\r' : e == 't' ? '\t' : e;
            } else {
                r += g_out[p];
            }
        }
    }
    return r;
}

void setup() { }
void loop() { }

static void test_digital() {
    setup_test();
    pinMode(LED_BUILTIN, OUTPUT);
    digitalWrite(LED_BUILTIN, HIGH);
    CHECK_EQ(vhal__gpio_state(0), 1);
    CHECK_EQ(digitalRead(LED_BUILTIN), HIGH);            /* OUTPUT của Arduino vẫn bật input */
    digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
    CHECK_EQ(vhal__gpio_state(0), 0);

    digitalWrite(5, HIGH);                               /* quên pinMode */
    CHECK_EQ(vhal__gpio_state(2), -1);
    CHECK(g_warn.find("GPIO5") == std::string::npos);    /* hoãn tới lúc chạy */
    delay(1);
    CHECK(g_warn.find("GPIO5 chua duoc cau hinh OUTPUT") != std::string::npos);

    g_warn.clear();                                      /* digitalWrite trước pinMode: hợp lệ */
    digitalWrite(19, HIGH);
    pinMode(19, OUTPUT);
    CHECK_EQ(vhal__gpio_state(4), 1);
    (void)millis();
    delay(1);
    CHECK(g_warn.find("GPIO19") == std::string::npos);

    pinMode(0, INPUT_PULLUP);
    CHECK_EQ(digitalRead(0), HIGH);
    btn(0, 1);
    CHECK_EQ(digitalRead(0), LOW);
    btn(0, 0);
    pinMode(14, INPUT_PULLDOWN);
    btn(2, 1);
    CHECK_EQ(digitalRead(14), HIGH);
    btn(2, 0);
}

static void test_analog_pwm() {
    setup_test();
    feed("{\"type\":\"adc\",\"ch\":0,\"val\":4000}");
    CHECK_EQ(analogRead(34), 4000);
    CHECK_EQ(analogRead(A6), 4000);
    analogReadResolution(10);
    CHECK_EQ(analogRead(34), 1000);
    analogReadResolution(12);
    CHECK_EQ(analogReadMilliVolts(34), 3223);
    CHECK_EQ(analogRead(32), 0);
    CHECK(g_warn.find("GPIO32") != std::string::npos);

    CHECK(ledcAttach(LED_BUILTIN, 5000, 8));
    ledcWrite(LED_BUILTIN, 128);
    CHECK_EQ(vhal__pwm_state(0), 128);
    CHECK_EQ(ledcRead(LED_BUILTIN), 128);

    CHECK_EQ(ledcSetup(3, 5000, 10), 5000);              /* core 2.x */
    ledcAttachPin(4, 3);
    ledcWrite(3, 1024);
    CHECK_EQ(vhal__pwm_state(1), 255);

    analogWrite(5, 255);
    CHECK_EQ(vhal__pwm_state(2), 255);
    analogWrite(5, 0);
    CHECK_EQ(vhal__pwm_state(2), 0);
}

static volatile int g_hits;
static void isr() { g_hits++; }

static void test_interrupts() {
    setup_test();
    g_hits = 0;
    pinMode(13, INPUT_PULLUP);
    attachInterrupt(digitalPinToInterrupt(13), isr, FALLING);
    btn(1, 1);
    CHECK_EQ(g_hits, 1);
    btn(1, 0);
    CHECK_EQ(g_hits, 1);
    attachInterrupt(13, isr, CHANGE);
    btn(1, 1);
    btn(1, 0);
    CHECK_EQ(g_hits, 3);
    detachInterrupt(13);
    btn(1, 1);
    CHECK_EQ(g_hits, 3);
    btn(1, 0);
    noInterrupts();
    interrupts();
}

static void test_serial() {
    setup_test();
    Serial.begin(115200);
    Serial.print(42);
    Serial.print(' ');
    Serial.print(-7);
    Serial.print(' ');
    Serial.print(255, HEX);
    Serial.print(' ');
    Serial.print(5, BIN);
    Serial.print(' ');
    Serial.print(3.14159);
    Serial.print(' ');
    Serial.println(2.5, 3);
    Serial.printf("v=%d\n", 9);
    printf("p=%s\n", "ok");                              /* macro printf -> UART ảo */
    std::string t = uart_text();
    CHECK(t == "42 -7 ff 101 3.14 2.500\r\nv=9\np=ok\n");
    if (t != "42 -7 ff 101 3.14 2.500\r\nv=9\np=ok\n") std::fprintf(stdout, "  got: [%s]\n", t.c_str());

    feed("{\"type\":\"uart_rx\",\"text\":\"hello\\nworld\"}");
    CHECK_EQ(Serial.available(), 11);
    CHECK_EQ(Serial.peek(), 'h');
    CHECK_EQ(Serial.read(), 'h');
    Serial.setTimeout(30);
    CHECK(Serial.readStringUntil('\n') == "ello");
    CHECK(Serial.readString() == "world");
    CHECK_EQ(Serial.read(), -1);
    feed("{\"type\":\"uart_rx\",\"text\":\"  -123x\"}");
    CHECK_EQ(Serial.parseInt(), -123);
}

static void test_string_utils() {
    String s = "Gia tri: ";
    s += 42;
    s += ',';
    s += String(3.5f, 1);
    CHECK(s == "Gia tri: 42,3.5");
    CHECK_EQ(String("  12abc ").toInt(), 12);
    String t = "  Hello World \r\n";
    t.trim();
    CHECK(t == "Hello World");
    CHECK_EQ(t.indexOf('o'), 4);
    CHECK_EQ(t.indexOf("World"), 6);
    CHECK(t.substring(6) == "World");
    CHECK(t.substring(0, 5) == "Hello");
    CHECK(t.startsWith("Hell") && t.endsWith("ld"));
    CHECK(t.equalsIgnoreCase("hello world"));
    t.replace("World", "ESP32");
    t.toUpperCase();
    CHECK(t == "HELLO ESP32");
    CHECK(String("x") + 5 + "y" == "x5y");
    CHECK(String(255, HEX) == "ff");
    CHECK_EQ(String("1.25").toFloat() * 100, 125);
    CHECK_EQ(map(2048, 0, 4095, 0, 100), 50);
    CHECK_EQ(constrain(300, 0, 255), 255);
    CHECK_EQ(min(3, 4), 3);
    CHECK_EQ(max(3L, 4L), 4);
    CHECK_EQ(bitRead(0x05, 2), 1);
    long r = random(10, 20);
    CHECK(r >= 10 && r < 20);
}

static void test_time() {
    setup_test();
    unsigned long t0 = millis();
    delay(20);
    CHECK(millis() - t0 >= 20);
    unsigned long u0 = micros();
    delayMicroseconds(500);
    CHECK(micros() - u0 >= 500);
}


/* ---- Giai đoạn C ---------------------------------------------------------- */

static void run_until(long ms) { char b[64]; std::snprintf(b, sizeof b, "{\"type\":\"run\",\"until\":%ld}", ms); feed(b); }
static volatile int g_hw3, g_hw2;
static void IRAM_ATTR on_hw3() { g_hw3++; }
static void IRAM_ATTR on_hw2() { g_hw2++; }

static void test_tone_wire() {
    setup_test();
    tone(32, 440);
    CHECK(g_out.find("{\"type\":\"tone\",\"freq\":440,") != std::string::npos);
    noTone(32);
    CHECK(g_out.find("{\"type\":\"tone\",\"freq\":0,") != std::string::npos);
    g_out.clear();
    ledcAttach(32, 2000, 8);
    ledcWriteTone(32, 880);
    CHECK(g_out.find("{\"type\":\"tone\",\"freq\":880,") != std::string::npos);
    ledcWriteTone(32, 0);
    CHECK(g_out.find("{\"type\":\"tone\",\"freq\":0,") != std::string::npos);
    ledcDetach(32);

    /* Wire: đọc LM75 (thanh ghi 0) bằng repeated START */
    Wire.begin();
    Wire.beginTransmission(0x48);
    Wire.write(0x00);
    CHECK_EQ(Wire.endTransmission(false), 0);
    CHECK_EQ(Wire.requestFrom(0x48, 2), 2);
    CHECK_EQ(Wire.available(), 2);
    int msb = Wire.read(), lsb = Wire.read();
    CHECK_EQ(msb, 0x19);
    CHECK_EQ(lsb, 0x00);
    CHECK_EQ(Wire.read(), -1);
    uint8_t addr = 0x48;
    CHECK_EQ(Wire.requestFrom(addr, (uint8_t)2, true), 2);             /* overload kiểu khác: không mơ hồ */
    Wire.beginTransmission(0x50);                                        /* không có thiết bị */
    Wire.write(0);
    CHECK_EQ(Wire.endTransmission(), 2);
    /* SSD1306: lệnh + dữ liệu */
    Wire.beginTransmission(0x3C);
    Wire.write(0x00); Wire.write(0xA1); Wire.write(0xC8); Wire.write(0x20); Wire.write(0x00); Wire.write(0xAF);
    CHECK_EQ(Wire.endTransmission(), 0);
    Wire.beginTransmission(0x3C);
    Wire.write(0x40); Wire.write(0x01);                                 /* pixel (0,0) */
    CHECK_EQ(Wire.endTransmission(), 0);
    delay(80);
    CHECK(g_out.find("\"type\":\"oled\"") != std::string::npos);
    Wire.begin(4, 5);                                                    /* sai chân */
    Wire.beginTransmission(0x48);
    Wire.write(0);
    CHECK_EQ(Wire.endTransmission(), 2);
    CHECK(g_warn.find("GPIO21") != std::string::npos);
    Wire.begin();
}

static void test_tm1637_arduino() {
    /* Đúng cách thư viện avishorp/TM1637Display giả open-drain: INPUT = thả, OUTPUT+LOW = kéo */
    const uint8_t CLK = 16, DIO = 17;
    setup_test();
    pinMode(CLK, INPUT); pinMode(DIO, INPUT);
    digitalWrite(CLK, LOW); digitalWrite(DIO, LOW);
    auto bit_delay = [] { delayMicroseconds(100); };
    auto start = [&] { pinMode(DIO, OUTPUT); bit_delay(); };
    auto stop = [&] { pinMode(DIO, OUTPUT); bit_delay(); pinMode(CLK, INPUT); bit_delay(); pinMode(DIO, INPUT); bit_delay(); };
    int acks = 0;
    auto write_byte = [&](uint8_t b) {
        for (int i = 0; i < 8; i++) {
            pinMode(CLK, OUTPUT); bit_delay();
            pinMode(DIO, (b & 1) ? INPUT : OUTPUT); bit_delay();
            pinMode(CLK, INPUT); bit_delay();
            b >>= 1;
        }
        pinMode(CLK, OUTPUT); pinMode(DIO, INPUT); bit_delay();
        pinMode(CLK, INPUT); bit_delay();
        if (digitalRead(DIO) == 0) { acks++; pinMode(DIO, OUTPUT); }
        bit_delay();
        pinMode(CLK, OUTPUT); bit_delay();
    };
    start(); write_byte(0x40); stop();
    start(); write_byte(0xC0); write_byte(0x7D); write_byte(0xFF); write_byte(0x07); write_byte(0x7F); stop();
    start(); write_byte(0x88 | 7); stop();
    CHECK_EQ(acks, 7);
    CHECK(g_out.find("{\"type\":\"seg7\",\"data\":\"7dff077f\",\"on\":1,") != std::string::npos);   /* "68:78" */
    CHECK(g_warn.empty());
}

static void test_hw_timer_virtual() {
    setup_test();
    vhal__vclock_enable();
    run_until(1000000);
    g_hw3 = g_hw2 = 0;
    hw_timer_t *t3 = timerBegin(1000000);                 /* core 3.x: 1 MHz */
    timerAttachInterrupt(t3, &on_hw3);
    timerAlarm(t3, 250000, true, 0);                      /* 4 Hz, vô hạn */
    hw_timer_t *t2 = timerBegin(0, 80, true);             /* core 2.x: 80 MHz / 80 = 1 MHz */
    timerAttachInterrupt(t2, &on_hw2, true);
    timerAlarmWrite(t2, 100000, true);                    /* 10 Hz */
    timerAlarmEnable(t2);
    delay(2001);
    CHECK_EQ(g_hw3, 8);
    CHECK_EQ(g_hw2, 20);
    CHECK_EQ(timerGetFrequency(t3), 1000000);
    timerAlarmDisable(t2);
    hw_timer_t *t4 = timerBegin(1000);                    /* 1 kHz, chỉ 3 lần nạp lại */
    static volatile int n4;
    n4 = 0;
    timerAttachInterruptArg(t4, [](void *a) { (*(volatile int *)a)++; }, (void *)&n4);
    timerAlarm(t4, 100, true, 3);                         /* mỗi 100 ms */
    delay(1000);
    CHECK_EQ(n4, 3);
    timerEnd(t3);
    delay(500);
    CHECK_EQ(g_hw2, 20);
}

int main() {
    struct { const char *name; void (*fn)(); } t[] = {
        {"digital", test_digital}, {"analog_pwm", test_analog_pwm}, {"interrupts", test_interrupts},
        {"serial", test_serial}, {"string_utils", test_string_utils}, {"time", test_time},
        {"tone_wire", test_tone_wire}, {"tm1637", test_tm1637_arduino}, {"hw_timer_virtual", test_hw_timer_virtual},
    };
    for (auto &x : t) {
        int before = g_failures;
        x.fn();
        std::fprintf(stdout, "[%s] %s\n", g_failures == before ? " OK " : "FAIL", x.name);
    }
    std::fprintf(stdout, "\n%d checks, %d failures\n", g_checks, g_failures);
    return g_failures != 0;
}
