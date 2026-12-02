"""Chạy: python -B c-runtime/tests/avr_check_selftest.py (không cần pytest)."""
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location('avr_checker', Path(__file__).resolve().parents[1] / 'project/avr_check.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
avr_check = module.avr_check


def profile(mega=False, nano=False):
    return {'fqbn': 'arduino:avr:' + ('mega:cpu=atmega2560' if mega else 'nano:cpu=atmega328' if nano else 'uno'),
            'avr': {'mcu': 'atmega2560' if mega else 'atmega328p',
                    'variant': 'mega' if mega else 'eightanaloginputs' if nano else 'standard',
                    'board_define': 'ARDUINO_AVR_MEGA2560' if mega else 'ARDUINO_AVR_NANO' if nano else 'ARDUINO_AVR_UNO',
                    'flash_max': 253952 if mega else 30720 if nano else 32256,
                    'ram_max': 8192 if mega else 2048}}


BLINK = 'void setup(){pinMode(13,OUTPUT);}\nvoid loop(){digitalWrite(13,HIGH); delay(500); digitalWrite(13,LOW); delay(500);}\n'


def main():
    failures = []

    def expect(name, condition, result=None):
        print(('[PASS] ' if condition else '[FAIL] ') + name, flush=True)
        if not condition:
            failures.append(name)
            if result is not None:
                print(result, flush=True)

    def build(source, mega=False, nano=False):
        return avr_check(profile(mega, nano), {'firmware.ino': source}, timeout=120)

    def has(result, code, line=None):
        return any(d['code'] == code and (line is None or
                   (d['line'] == line and d['file'] == 'firmware.ino')) for d in result['diagnostics'])

    blink = build(BLINK)
    expect('Blink ok, có số flash/RAM', blink['status'] == 'ok' and
           blink['flash']['used'] is not None and blink['ram']['used'] is not None, blink)
    if blink['status'] == 'unavailable':
        print('Không kiểm được toolchain: ' + str(blink['reason']))
        return 1
    overflow = build('int x = 300 * 200;\nvoid setup(){Serial.begin(9600); Serial.println(x);}\nvoid loop(){}')
    expect('Tràn int16 đúng dòng 1', has(overflow, 'avr_int16', 1), overflow)
    compare = build('void setup(){}\nvoid loop(){int t=analogRead(0); if(t > 40000) digitalWrite(13,1);}')
    expect('So sánh int16 đúng dòng 2', has(compare, 'avr_int16', 2), compare)
    ram_source = 'volatile char buf[3000];\nvoid setup(){buf[0]=1;}\nvoid loop(){buf[2999]++;}'
    uno_ram, mega_ram = build(ram_source), build(ram_source, mega=True)
    expect('Uno tràn RAM', uno_ram['status'] == 'error' and has(uno_ram, 'avr_ram_full'), uno_ram)
    expect('Mega chứa được RAM 3000 byte', mega_ram['status'] in ('ok', 'warn') and
           not has(mega_ram, 'avr_ram_full') and mega_ram['ram']['used'] >= 3000, mega_ram)
    wifi = build('void setup(){WiFi.begin();}\nvoid loop(){}')
    expect('WiFi lỗi AVR', wifi['status'] == 'error' and has(wifi, 'avr_compile', 1), wifi)
    servo = build('#include <Servo.h>\nServo s;\nvoid setup(){s.attach(9);s.attach(9,544,2400);s.write(90);s.writeMicroseconds(1500);s.read();s.readMicroseconds();s.attached();s.detach();}\nvoid loop(){}')
    expect('Servo stub đủ API', servo['status'] in ('ok', 'warn') and has(servo, 'avr_lib_stub'), servo)
    lcd = build('#include <LiquidCrystal_I2C.h>\nLiquidCrystal_I2C lcd(0x27,16,2);\nvoid setup(){lcd.init();lcd.backlight();lcd.print("M3");}\nvoid loop(){}')
    expect('LiquidCrystal_I2C và Wire', lcd['status'] in ('ok', 'warn'), lcd)
    source = BLINK + '// cache test %d\n' % time.time_ns()
    cold, warm = build(source), build(source)
    expect('Cache kết quả, lần hai nhanh hơn và <=3s', not cold['cached'] and warm['cached'] and
           warm['ms'] < cold['ms'] and warm['ms'] <= 3000, (cold, warm))
    nano = build(BLINK, nano=True)
    expect('Nano variant eightanaloginputs', nano['status'] == 'ok', nano)
    multi = avr_check(profile(), {'node2/firmware.ino': 'void setup(){later();}\nvoid loop(){}',
                                 'node2/z.ino': 'void later(){digitalWrite(13,HIGH);}',
                                 'lib/value.h': '#define VALUE 1\n',
                                 'src/a.cpp': '#include "value.h"\nint value(){return VALUE;}',
                                 'vhal.json': '{}', 'sketch.yaml': 'default_fqbn: arduino:avr:uno'}, timeout=120)
    expect('Ghép ino, prototype, cpp và header lồng thư mục', multi['status'] in ('ok', 'warn'), multi)
    low = build('volatile char buf[1600]; void setup(){buf[0]=1;} void loop(){buf[1599]++;}')
    expect('Cảnh báo RAM >75%', has(low, 'avr_ram_low'), low)
    full = build('const char a[16500] PROGMEM={1}; const char b[16500] PROGMEM={2};\n'
                 'void setup(){} void loop(){unsigned int i=analogRead(0); '
                 'digitalWrite(13,pgm_read_byte(a+i)+pgm_read_byte(b+i));}')
    expect('Flash vượt giới hạn Uno', full['status'] == 'error' and has(full, 'avr_flash_full'), full)
    old = os.environ.get('VHAL_AVR_ROOT')
    try:
        with tempfile.TemporaryDirectory(prefix='avr-missing-') as empty:
            os.environ['VHAL_AVR_ROOT'] = empty
            missing = build(BLINK)
            expect('Thiếu toolchain: unavailable, không cache', missing['status'] == 'unavailable' and
                   missing['reason'] and not missing['cached'], missing)
    finally:
        if old is None:
            os.environ.pop('VHAL_AVR_ROOT', None)
        else:
            os.environ['VHAL_AVR_ROOT'] = old
    event = threading.Event()
    event.set()
    stopped = avr_check(profile(), {'firmware.ino': BLINK}, cancel=event)
    expect('Hủy trước khi chạy', stopped['status'] == 'unavailable' and stopped['reason'] == 'cancelled', stopped)
    timed = avr_check(profile(), {'firmware.ino': BLINK}, timeout=0)
    expect('Timeout không cache', timed['reason'] == 'timeout' and not timed['cached'], timed)
    # Set cancellation immediately after a real gcc subprocess starts. Verify it
    # is reaped and the per-sketch TEMP directory is removed on return.
    captured = []
    event.clear()
    original_popen = module.subprocess.Popen

    def cancel_on_spawn(*args, **kwargs):
        process = original_popen(*args, **kwargs)
        captured.append((process, Path(kwargs['cwd'])))
        event.set()
        return process

    try:
        module.subprocess.Popen = cancel_on_spawn
        killed = avr_check(profile(), {'firmware.ino': BLINK + '// cancel %d' % time.time_ns()},
                           cancel=event, timeout=120)
    finally:
        module.subprocess.Popen = original_popen
    expect('Hủy khi gcc đang chạy: reap process và dọn TEMP', killed['reason'] == 'cancelled' and
           captured and all(p.poll() is not None and not folder.exists() for p, folder in captured), killed)
    print('%d kiểm tra thất bại.' % len(failures))
    return bool(failures)


if __name__ == '__main__':
    raise SystemExit(main())
