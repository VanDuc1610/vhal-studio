// vhal_i2c.cs — thiết bị I2C cho Renode (giai đoạn D), nạp lúc chạy bằng `include @vhal_i2c.cs`.
// Port từ model trong c-runtime/src/vhal_periph.c để firmware THẬT thấy cùng phần cứng như shim:
//   VhalLM75     @0x48 : cảm biến nhiệt LM75B (11 bit, 0,125 °C/LSB)
//   VhalSSD1306  @0x3C : OLED 128x64, phân tích lệnh như chip thật, xuất khung row_major_msb
// Bus I2C của Renode (STM32F1_I2C) gọi Write() theo TỪNG BYTE và FinishTransmission() khi STOP,
// nên cả hai đều phân tích theo luồng byte.
using System;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.Bus;
using Antmicro.Renode.Peripherals.I2C;

namespace Antmicro.Renode.Peripherals.Sensors
{
    public class VhalLM75 : II2CPeripheral
    {
        public VhalLM75() { Reset(); }

        public int TemperatureMilli { get; set; } = 25000;

        public void Reset()
        {
            ptr = 0; config = 0; thyst = 0x4B00; tos = 0x5000; idx = 0; ridx = 0;
        }

        public void Write(byte[] data)
        {
            ridx = 0;
            foreach (var b in data)
            {
                if (idx == 0) ptr = b & 3;
                else if (ptr == 1 && idx == 1) config = b;
                else if (ptr == 2) thyst = idx == 1 ? (short)((b << 8) | (thyst & 0xFF)) : (short)((thyst & 0xFF00) | (b & 0x80));
                else if (ptr == 3) tos = idx == 1 ? (short)((b << 8) | (tos & 0xFF)) : (short)((tos & 0xFF00) | (b & 0x80));
                idx++;
            }
        }

        public byte[] Read(int count = 1)
        {
            var r = new byte[count];
            if (ptr == 1)
            {
                for (int i = 0; i < count; i++) r[i] = (byte)config;
                return r;
            }
            // Renode có thể đọc từng byte (Read(1) nhiều lần) -> nhớ vị trí trong giao dịch
            int v = ptr == 0 ? Raw() : ptr == 2 ? thyst : tos;
            for (int i = 0; i < count; i++, ridx++) r[i] = (byte)(((ridx & 1) == 1) ? (v & 0xFF) : ((v >> 8) & 0xFF));
            return r;
        }

        public void FinishTransmission() { idx = 0; ridx = 0; }

        private int Raw()
        {
            long mc = TemperatureMilli;
            long eighths = mc >= 0 ? mc / 125 : -((-mc + 124) / 125);
            return (int)(short)(eighths * 32);
        }

        private int ptr, config, idx, ridx;
        private short thyst, tos;
    }

    public class VhalSSD1306 : II2CPeripheral
    {
        public VhalSSD1306() { Reset(); }

        public void Reset()
        {
            ram = new byte[8, 128];
            mode = 2; col = 0; page = 0; colLo = 0; colHi = 127; pageLo = 0; pageHi = 7;
            on = invert = allOn = segRemap = comDec = false;
            cmdLen = cmdNeed = 0; expectCtrl = true; used = false; dirty = false;
        }

        public void Write(byte[] data)
        {
            used = true;
            foreach (var b in data)
            {
                if (expectCtrl)
                {
                    co = (b & 0x80) != 0; isData = (b & 0x40) != 0; expectCtrl = false;
                    continue;
                }
                if (isData) DataByte(b); else CommandByte(b);
                if (co) expectCtrl = true;
            }
        }

        public byte[] Read(int count = 1) { return new byte[count]; }

        public void FinishTransmission() { expectCtrl = true; }

        // Gọi từ vhal_renode.py: "" nếu không đổi, ngược lại 2048 ký tự hex (row_major_msb).
        public string TakeFrameHex()
        {
            if (!used || !dirty) return "";
            dirty = false;
            var fb = new byte[1024];
            if (on)
            {
                for (int y = 0; y < 64; y++)
                {
                    int row = comDec ? y : 63 - y;
                    for (int x = 0; x < 128; x++)
                    {
                        int c = segRemap ? x : 127 - x;
                        bool px = ((ram[row >> 3, c] >> (row & 7)) & 1) != 0;
                        if (allOn) px = true;
                        if (invert) px = !px;
                        if (px) fb[y * 16 + (x >> 3)] |= (byte)(0x80 >> (x & 7));
                    }
                }
            }
            var sb = new StringBuilder(2048);
            foreach (var b in fb) sb.Append(b.ToString("x2"));
            return sb.ToString();
        }

        private static int Params(int c)
        {
            switch (c)
            {
            case 0x81: case 0x8D: case 0x20: case 0xA8: case 0xD3: case 0xD5:
            case 0xD9: case 0xDA: case 0xDB: return 1;
            case 0x21: case 0x22: case 0xA3: return 2;
            case 0x29: case 0x2A: return 5;
            case 0x26: case 0x27: return 6;
            default: return 0;
            }
        }

        private void CommandByte(byte b)
        {
            if (cmdLen == 0) { cmd[0] = b; cmdLen = 1; cmdNeed = Params(b); }
            else if (cmdLen < cmd.Length) cmd[cmdLen++] = b;
            if (cmdLen > cmdNeed) { Exec(); cmdLen = 0; }
        }

        private void Exec()
        {
            int op = cmd[0];
            if (op <= 0x0F) col = (col & 0xF0) | op;
            else if (op <= 0x1F) col = ((op & 0x07) << 4) | (col & 0x0F);
            else if (op == 0x20) { mode = cmd[1] & 3; if (mode == 3) mode = 2; }
            else if (op == 0x21) { colLo = cmd[1] & 0x7F; colHi = cmd[2] & 0x7F; col = colLo; }
            else if (op == 0x22) { pageLo = cmd[1] & 7; pageHi = cmd[2] & 7; page = pageLo; }
            else if (op >= 0xB0 && op <= 0xB7) page = op & 7;
            else if (op == 0xA0 || op == 0xA1) segRemap = (op & 1) != 0;
            else if (op == 0xC0 || op == 0xC8) comDec = op == 0xC8;
            else if (op == 0xA6 || op == 0xA7) invert = (op & 1) != 0;
            else if (op == 0xA4 || op == 0xA5) allOn = (op & 1) != 0;
            else if (op == 0xAE || op == 0xAF) on = (op & 1) != 0;
            dirty = true;
        }

        private void DataByte(byte b)
        {
            ram[page & 7, col & 0x7F] = b;
            dirty = true;
            if (mode == 0)
            {
                if (col >= colHi) { col = colLo; page = page >= pageHi ? pageLo : page + 1; }
                else col++;
            }
            else if (mode == 1)
            {
                if (page >= pageHi) { page = pageLo; col = col >= colHi ? colLo : col + 1; }
                else page++;
            }
            else col = (col + 1) & 0x7F;
        }

        private byte[,] ram;
        private int mode, col, page, colLo, colHi, pageLo, pageHi;
        private bool on, invert, allOn, segRemap, comDec, used, dirty;
        private readonly byte[] cmd = new byte[8];
        private int cmdLen, cmdNeed;
        private bool expectCtrl, co, isData;
    }

    // LCD 1602 qua PCF8574 (giai đoạn E1.2): port từ c-runtime/src/vhal_devices.c (vd_lcd_*).
    // P0 RS, P1 RW, P2 EN, P3 đèn nền, P4..P7 = D4..D7; HD44780 chốt ở cạnh xuống của EN.
    public class VhalLCD1602 : II2CPeripheral
    {
        public VhalLCD1602(IMachine machine) { this.machine = machine; Reset(); }

        // F5 (PROJECT_SPEC 20.3): 4 = LCD 2004 (hàng 2/3 nối tiếp hàng 0/1 trên DDRAM: 0x14, 0x54), 2 = 1602
        public int Rows { get { return rows; } set { rows = value == 4 ? 4 : 2; version++; } }

        public void Reset()
        {
            for (int i = 0; i < ddram.Length; i++) ddram[i] = 0x20;
            Array.Clear(cgram, 0, cgram.Length);
            ac = 0; acCgram = false; inc = true; shiftOnWrite = false; display = false; cursor = false; blink = false;
            lines2 = true; fourBit = false; haveHi = false; hi = 0; shift = 0; port = 0; version++;
            busyUntil = 0;
        }

        public void Write(byte[] data)
        {
            used = true;
            foreach (var b in data) PortWrite(b);
        }

        public byte[] Read(int count = 1)
        {
            var r = new byte[count];
            for (int i = 0; i < count; i++) r[i] = (byte)(port & 0x7F);    // cờ bận D7 = 0
            return r;
        }

        public void FinishTransmission() { }

        // "rows0hex|rows1hex|cgramhex|bl|on|cr|cc|cm" nếu đổi từ lần lấy trước, ngược lại null
        public string TakeStateHex()
        {
            if (!used || version == taken) return null;
            taken = version;
            var sb = new StringBuilder(360);
            int ncols = rows == 4 ? 20 : 16;
            for (int r = 0; r < rows; r++)
            {
                int line = r & 1, off = r >= 2 ? ncols : 0;
                for (int c = 0; c < ncols; c++)
                {
                    int v = (line == 1 && !lines2) ? 0x20 : ddram[(line == 1 ? 0x40 : 0) + (off + c + shift) % 40];
                    sb.Append(v.ToString("x2"));
                }
                sb.Append('|');
            }
            for (int i = 0; i < 64; i++) sb.Append((cgram[i] & 0x1F).ToString("x2"));
            int cr = 0, cc = 0, cm = 0;
            if (!acCgram && (cursor || blink))
            {
                int row = ac >= 0x40 ? 1 : 0;
                int col = (ac - (row == 1 ? 0x40 : 0) - shift + 80) % 40;
                if (col >= ncols && rows == 4) { col -= ncols; row += 2; }
                if (col < ncols) { cr = row; cc = col; cm = (cursor ? 1 : 0) | (blink ? 2 : 0); }
            }
            sb.AppendFormat("|{0}|{1}|{2}|{3}|{4}", (port & 0x08) != 0 ? 1 : 0, display ? 1 : 0, cr, cc, cm);
            return sb.ToString();
        }

        private void PortWrite(byte p)
        {
            byte prev = port;
            port = p;
            if (((prev ^ p) & 0x08) != 0) version++;
            if ((prev & 0x04) != 0 && (p & 0x04) == 0 && (prev & 0x02) == 0)
            {
                // E4.2: như vd_lcd_port_write_at (native): đang chạy lệnh dài (clear / home 1,52 ms) thì chip
                // không nhận gì. Mẫu lcd_init gửi 0x20 bằng hàm 4 bit (thừa nửa byte) tự đồng bộ lại nhờ vậy.
                double now = machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
                if (now < busyUntil) return;
                int nib = prev >> 4;
                bool rs = (prev & 0x01) != 0;
                bool slow = false;
                if (!fourBit) { haveHi = false; slow = Exec((byte)(nib << 4), rs); }
                else if (!haveHi) { hi = nib; haveHi = true; }
                else { haveHi = false; slow = Exec((byte)((hi << 4) | nib), rs); }
                if (slow) busyUntil = now + 1520;
            }
        }

        private int Next(int a, bool up)
        {
            if (!lines2) return up ? (a >= 0x4F ? 0 : a + 1) : (a == 0 ? 0x4F : a - 1);
            if (up) return a == 0x27 ? 0x40 : a >= 0x67 ? 0 : a + 1;
            return a == 0x40 ? 0x27 : a == 0 ? 0x67 : a - 1;
        }

        private void Shift(bool left) { shift = (shift + (left ? 1 : 39)) % 40; }

        // Trả true với lệnh dài (clear / return home: 1,52 ms)
        private bool Exec(byte b, bool rs)
        {
            version++;
            if (rs)
            {
                if (acCgram) { cgram[ac & 63] = (byte)(b & 0x1F); ac = (ac + (inc ? 1 : 63)) & 63; }
                else { ddram[ac & 0x7F] = b; ac = Next(ac, inc); if (shiftOnWrite) Shift(inc); }
                return false;
            }
            if ((b & 0x80) != 0) { ac = b & 0x7F; acCgram = false; }
            else if ((b & 0x40) != 0) { ac = b & 0x3F; acCgram = true; }
            else if ((b & 0x20) != 0) { fourBit = (b & 0x10) == 0; lines2 = (b & 0x08) != 0; }
            else if ((b & 0x10) != 0) { if ((b & 0x08) != 0) Shift((b & 0x04) == 0); else ac = Next(ac, (b & 0x04) != 0); }
            else if ((b & 0x08) != 0) { display = (b & 4) != 0; cursor = (b & 2) != 0; blink = (b & 1) != 0; }
            else if ((b & 0x04) != 0) { inc = (b & 2) != 0; shiftOnWrite = (b & 1) != 0; }
            else if ((b & 0x02) != 0) { ac = 0; acCgram = false; shift = 0; return true; }
            else if ((b & 0x01) != 0)
            {
                for (int i = 0; i < ddram.Length; i++) ddram[i] = 0x20;
                ac = 0; acCgram = false; shift = 0; inc = true;
                return true;
            }
            return false;
        }

        private readonly IMachine machine;
        private double busyUntil;
        private readonly byte[] ddram = new byte[128], cgram = new byte[64];
        private int ac, shift, hi;
        private bool acCgram, inc, shiftOnWrite, display, cursor, blink, lines2, fourBit, haveHi;
        private byte port;
        private uint version, taken = uint.MaxValue;
        private bool used;
        private int rows = 2;
    }

    // HX711 ×2 (E4.2): port 1-1 từ vd_hx711_* (src/vhal_devices.c, PROJECT_SPEC 15.4). Không nằm trên bus:
    // platform khai báo "hx711: Sensors.VhalHX711 @ sysbus <0x5FF00000, +0x4>". SCK do vhal_renode.py báo (hook đổi mức chân, kèm
    // thời gian chính xác trong quantum); DT trả qua hook đọc IDR bằng delegate C# (IdrHook), vì firmware hay
    // chờ DT bằng vòng ReadPin chặt - hook IronPython cho mỗi lần đọc làm Renode chậm ~15 lần.
    public class VhalHX711 : IDoubleWordPeripheral
    {
        public VhalHX711(IMachine machine) { this.machine = machine; Reset(); }

        // Gắn ở một ô địa chỉ dành riêng (0x5FF00000) chỉ để có tên "sysbus.hx711"; firmware không dùng.
        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }

        public void Reset()
        {
            for (int i = 0; i < 2; i++) ch[i] = new Ch();
        }

        public void Configure(int c, string dtPort, int dtPin, double scale, int offset, int rate, double nowUs)
        {
            var h = ch[c] = new Ch();
            h.used = true; h.port = dtPort; h.pin = dtPin; h.scale = scale; h.offset = offset;
            h.period = rate == 80 ? 12500 : 100000;
            h.next = nowUs + h.period;                 // mẫu đầu tiên sau một chu kỳ
        }

        public void SetWeight(int c, int mg) { if (c >= 0 && c < 2) ch[c].mg = mg; }

        public void Sck(int c, bool level, double now)
        {
            var h = ch[c];
            if (level == h.sck) return;
            h.sck = level;
            if (level)
            {
                h.rise = now;
                if (!h.reading)
                {
                    if (now < h.next) return;          // chưa có mẫu: chip bỏ qua xung
                    h.reading = true; h.n = 0; h.sample = (uint)Value(h) & 0xFFFFFF;
                }
                h.n++;
                if (h.n <= 24) h.dout = (int)((h.sample >> (24 - h.n)) & 1);
                else
                {                                      // xung 25..27: chọn kênh/hệ số cho lần sau
                    h.reading = false; h.dout = 1;
                    h.next = (Math.Floor(now / h.period) + 1) * h.period;
                }
            }
            else if (now - h.rise > PdUs)              // SCK cao > 60 µs: ngủ; thức dậy đo lại từ đầu
            {
                h.reading = false; h.dout = 1;
                h.next = now + h.period;
            }
        }

        public int Dout(int c, double now)
        {
            var h = ch[c];
            if (h.sck && now - h.rise > PdUs) return 1;
            if (h.reading) return h.dout;
            return now >= h.next ? 0 : 1;
        }

        // Hook sau khi đọc thanh ghi cổng GPIO `port`: thay bit DT bằng mức mô hình. Dùng thời gian đồng bộ của máy
        // (luôn <= thời gian thật của CPU) nên không bao giờ báo "ngủ" sai; chỉ trễ nhận biết mẫu mới <= 1 quantum.
        public Func<uint, long, uint> IdrHook(string port)
        {
            return (val, off) =>
            {
                if (off != 0x10) return val;
                double now = machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
                for (int i = 0; i < 2; i++)
                {
                    var h = ch[i];
                    if (!h.used || h.port != port) continue;
                    val = (val & ~(1u << h.pin)) | ((uint)Dout(i, now) << h.pin);
                }
                return val;
            };
        }

        private static int Value(Ch h)
        {
            double v = h.offset + h.mg / 1000.0 * h.scale;
            v += v < 0 ? -0.5 : 0.5;
            if (v > 8388607.0) v = 8388607.0;
            if (v < -8388608.0) v = -8388608.0;
            return (int)v;
        }

        private class Ch
        {
            public bool used, sck, reading;
            public string port = "";
            public int pin, offset, mg, n, dout = 1;
            public double scale = 420, period = 100000, rise, next;
            public uint sample;
        }

        private const double PdUs = 60;
        private readonly IMachine machine;
        private readonly Ch[] ch = new Ch[2];
    }

    // Bàn phím ma trận 4×4 (F6, PROJECT_SPEC 21.3): như vd_keypad trong c-runtime/src/vhal_devices.c — đọc một đường
    // (hàng hoặc cột) đang là INPUT thì ra 0 nếu có phím nhấn nối nó với một đường đang là OUTPUT mức 0; còn lại 1
    // (kéo lên). Đối xứng, nên quét theo hàng hay theo cột đều được. Hook C# thuần: firmware quét phím liên tục
    // (vòng while không delay) nên hook IronPython mỗi lần đọc IDR làm Renode chậm hàng chục lần.
    // platform khai báo "keypad: Sensors.VhalKeypad @ sysbus <0x5FF00010, +0x4>"; vhal_renode.py gọi Configure/SetMask.
    public class VhalKeypad : IDoubleWordPeripheral
    {
        public VhalKeypad(IMachine machine) { this.machine = machine; }

        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { mask = 0; }

        // line i (0..3 hàng, 4..7 cột): địa chỉ gốc cổng + số chân; f1: CRL/CRH thay MODER; idr/odr: offset thanh ghi.
        public void Configure(bool f1, long idr, long odr)
        {
            this.f1 = f1; this.idr = idr; this.odr = odr; n = 0;
        }

        public void AddLine(string port, long portBase, int pin)
        {
            if (n < 8) { linePort[n] = port; lineBase[n] = portBase; linePin[n] = pin; n++; }
        }

        public void SetMask(int m) { mask = m; }

        public Func<uint, long, uint> IdrHook(string port, Func<uint, long, uint> inner)
        {
            return (val, off) =>
            {
                if (inner != null) val = inner(val, off);
                if (off != idr || n < 8) return val;
                bool any = false;
                for (int i = 0; i < 8; i++) if (linePort[i] == port && Mode(i) != 1) { any = true; break; }
                if (!any) return val;
                var low = new bool[8];
                for (int i = 0; i < 8; i++)
                    low[i] = Mode(i) == 1 && ((Read(lineBase[i] + odr) >> linePin[i]) & 1) == 0;
                for (int i = 0; i < 8; i++)
                {
                    if (linePort[i] != port || Mode(i) == 1) continue;
                    uint lv = 1;
                    for (int j = 0; j < 4 && lv == 1; j++)
                    {
                        if (i < 4 && low[4 + j] && ((mask >> (i * 4 + j)) & 1) != 0) lv = 0;
                        if (i >= 4 && low[j] && ((mask >> (j * 4 + (i - 4))) & 1) != 0) lv = 0;
                    }
                    val = (val & ~(1u << linePin[i])) | (lv << linePin[i]);
                }
                return val;
            };
        }

        // 0 = vào, 1 = ra, 2 = AF, 3 = analog (như MODER F4; F1 đổi từ CRL/CRH)
        private int Mode(int i)
        {
            int pin = linePin[i];
            if (f1)
            {
                uint r = (Read(lineBase[i] + (pin < 8 ? 0 : 4)) >> (4 * (pin % 8))) & 0xF;
                if ((r & 3) == 0) return r == 0 ? 3 : 0;
                return (r & 0x8) != 0 ? 2 : 1;
            }
            return (int)((Read(lineBase[i]) >> (2 * pin)) & 3);
        }

        private uint Read(long addr) { return machine.SystemBus.ReadDoubleWord((ulong)addr); }

        private readonly IMachine machine;
        private bool f1;
        private long idr = 0x10, odr = 0x14;
        private int n, mask;
        private readonly string[] linePort = new string[8];
        private readonly long[] lineBase = new long[8];
        private readonly int[] linePin = new int[8];
    }

    // DS18B20 trên một dây 1-Wire (P3, PROJECT_SPEC 35.4): port 1-1 từ vd_ow_* trong c-runtime/src/vhal_devices.c.
    // Hook C# (không qua IronPython): đổi mức chân -> Sync (MCU kéo dây xuống = chân ra mức 0), đọc IDR -> mức dây.
    public class VhalOneWire : IDoubleWordPeripheral
    {
        public VhalOneWire(IMachine machine) { this.machine = machine; Init(0, true); }

        public uint ReadDoubleWord(long offset) { return 0; }
        public void WriteDoubleWord(long offset, uint value) { }
        public void Reset() { Init(n, pullup); }

        public void Configure(bool f1, long portBase, int pin, long idr, long odr, int sensors, bool pullup)
        {
            this.f1 = f1; this.portBase = portBase; this.pin = pin; this.idr = idr; this.odr = odr;
            Init(sensors, pullup);
        }

        public void SetTemp(int id, int mc) { if (id >= 0 && id < 4) temps[id] = mc; }

        // Dùng mức `state` của hook (F1: hook chạy trước khi ODR đổi, đọc ODR ở đây ra giá trị cũ).
        public Action<bool> PinHook()
        {
            return state =>
            {
                pullOk = pullup || InternalPullup();
                Mcu(Mode() == 1 && !state, Now());
            };
        }

        // Hook TRƯỚC khi ghi thanh ghi cổng (Renode 1.17 chỉ có hook trước khi ghi): tự tính mức chân mới từ giá trị
        // đang ghi (ODR / BSRR / BRR / CRL / CRH / MODER) -> biết đúng thời điểm cạnh dây. Hook đổi mức chân của GPIO F1
        // có lúc bỏ sót cạnh đầu tiên sau HAL_GPIO_Init, còn đọc ODR trong hook đó ra giá trị cũ.
        public Func<uint, long, uint> WriteHook()
        {
            return (val, off) =>
            {
                int mode = Mode();
                uint odrv = Read(portBase + odr);
                int level = (int)((odrv >> pin) & 1);
                if (off == odr) level = (int)((val >> pin) & 1);
                else if (off == (f1 ? 0x10 : 0x18))
                {
                    if (((val >> (pin + 16)) & 1) != 0) level = 0;
                    if (((val >> pin) & 1) != 0) level = 1;
                }
                else if (f1 && off == 0x14) { if (((val >> pin) & 1) != 0) level = 0; }
                else if (f1 && off == (pin < 8 ? 0 : 4))
                {
                    uint r = (val >> (4 * (pin % 8))) & 0xF;
                    mode = (r & 3) == 0 ? (r == 0 ? 3 : 0) : ((r & 0x8) != 0 ? 2 : 1);
                }
                else if (!f1 && off == 0) mode = (int)((val >> (2 * pin)) & 3);
                else return val;
                pullOk = pullup || InternalPullup();
                Mcu(mode == 1 && level == 0, Now());
                return val;
            };
        }

        public Func<uint, long, uint> IdrHook(Func<uint, long, uint> inner)
        {
            return (val, off) =>
            {
                if (inner != null) val = inner(val, off);
                if (off != idr) return val;
                bool low = Sync();
                uint lv = low ? 0u : (uint)Level(Now());
                return (val & ~(1u << pin)) | (lv << pin);
            };
        }

        // ---- trạng thái chân MCU ----
        private double Now() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }
        private uint Read(long addr) { return machine.SystemBus.ReadDoubleWord((ulong)addr); }

        private int Mode()
        {
            if (f1)
            {
                uint r = (Read(portBase + (pin < 8 ? 0 : 4)) >> (4 * (pin % 8))) & 0xF;
                if ((r & 3) == 0) return r == 0 ? 3 : 0;
                return (r & 0x8) != 0 ? 2 : 1;
            }
            return (int)((Read(portBase) >> (2 * pin)) & 3);
        }

        private bool InternalPullup()
        {
            if (f1)
            {
                uint r = (Read(portBase + (pin < 8 ? 0 : 4)) >> (4 * (pin % 8))) & 0xF;
                return r == 0x8 && ((Read(portBase + odr) >> pin) & 1) != 0;      // vào, CNF = 10, ODR = 1
            }
            return ((Read(portBase + 0x0C) >> (2 * pin)) & 3) == 1;                 // PUPDR = 01
        }

        // MCU đang kéo dây xuống? Báo mô hình khi đổi (đổi chế độ chân không phát hook nên kiểm cả lúc đọc).
        private bool Sync()
        {
            bool low = Mode() == 1 && ((Read(portBase + odr) >> pin) & 1) == 0;
            pullOk = pullup || InternalPullup();
            Mcu(low, Now());
            return low;
        }

        // ---- mô hình (như vd_ow_*) ----
        private const double ResetUs = 200, W1MaxUs = 30, PresWait = 30, PresLen = 120, Hold0Us = 45, BusyUs = 70;
        private const int IDLE = 0, ROM = 1, MATCH = 2, SEARCH = 3, FUNC = 4, WSP = 5, TX = 6, CONV = 7, ONES = 8;

        private void Init(int sensors, bool pu)
        {
            n = sensors < 0 ? 0 : sensors > 4 ? 4 : sensors;
            pullup = pu; pullOk = pu;
            mcuLow = false; slotTx = false; holdStart = holdEnd = 0; state = IDLE; sel = 0; rx = 0; rxn = 0;
            for (int i = 0; i < 4; i++)
            {
                rom[i] = new byte[8]; sp[i] = new byte[9]; ee[i] = new byte[3]; txs[i] = new byte[9];
                converting[i] = false;
                rom[i][0] = 0x28; rom[i][1] = (byte)(i + 1); rom[i][7] = Crc8(rom[i], 7);
                ee[i][0] = 0x4B; ee[i][1] = 0x46; ee[i][2] = 0x7F;
                sp[i][0] = 0x50; sp[i][1] = 0x05; sp[i][2] = 0x4B; sp[i][3] = 0x46; sp[i][4] = 0x7F;
                sp[i][5] = 0xFF; sp[i][6] = 0x0C; sp[i][7] = 0x10; sp[i][8] = Crc8(sp[i], 8);
            }
        }

        private static byte Crc8(byte[] d, int len)
        {
            int c = 0;
            for (int i = 0; i < len; i++)
            {
                int b = d[i];
                for (int k = 0; k < 8; k++)
                {
                    int mix = (c ^ b) & 1;
                    c >>= 1;
                    if (mix != 0) c ^= 0x8C;
                    b >>= 1;
                }
            }
            return (byte)c;
        }

        private static short Raw(int mc, int bits)
        {
            if (mc < -55000) mc = -55000;
            if (mc > 125000) mc = 125000;
            long v = (long)mc * 16;
            v = v >= 0 ? v / 1000 : -((-v + 999) / 1000);
            long step = 1L << (12 - bits);
            v = v >= 0 ? v / step * step : -((-v + step - 1) / step * step);
            return (short)v;
        }

        private int Bits(int i) { return 9 + ((sp[i][4] >> 5) & 3); }

        private void Update(double now)
        {
            for (int i = 0; i < n; i++)
            {
                if (!converting[i] || now < convEnd[i]) continue;
                short raw = Raw(convMc[i], Bits(i));
                sp[i][0] = (byte)(raw & 0xFF); sp[i][1] = (byte)((raw >> 8) & 0xFF); sp[i][8] = Crc8(sp[i], 8);
                converting[i] = false;
            }
        }

        private static int BitOf(byte[] b, int k) { return (b[k >> 3] >> (k & 7)) & 1; }
        private bool Sel(int i) { return ((sel >> i) & 1) != 0; }
        private bool IsTx() { return state == TX || state == CONV || state == ONES || (state == SEARCH && searchPhase < 2); }

        private int TxBit(double now)
        {
            int bit = 1;
            if (state == TX)
            {
                if (txPos < txLen) { for (int i = 0; i < n; i++) if (Sel(i)) bit &= BitOf(txs[i], txPos); txPos++; }
                return bit;
            }
            if (state == CONV)
            {
                for (int i = 0; i < n; i++) if (converting[i] && now < convEnd[i]) return 0;
                return 1;
            }
            if (state == SEARCH && searchPhase < 2)
            {
                bool any = false;
                for (int i = 0; i < n; i++)
                {
                    if (!Sel(i)) continue;
                    int b = BitOf(rom[i], searchBit);
                    bit &= searchPhase == 0 ? b : 1 - b;
                    any = true;
                }
                searchPhase++;
                return any ? bit : 1;
            }
            return 1;
        }

        private void StartTx(int bytes, bool isRom)
        {
            for (int i = 0; i < n; i++) Array.Copy(isRom ? rom[i] : sp[i], txs[i], bytes);
            txLen = bytes * 8; txPos = 0; state = TX;
        }

        private bool Alarm(int i)
        {
            int t = (short)(sp[i][0] | (sp[i][1] << 8)) >> 4;
            return t >= (sbyte)sp[i][2] || t <= (sbyte)sp[i][3];
        }

        private void RxByte(int b, double now)
        {
            if (state == ROM)
            {
                switch (b)
                {
                    case 0x33: sel = (1 << n) - 1; StartTx(8, true); break;
                    case 0x55: rxn = 0; Array.Clear(match, 0, 8); state = MATCH; break;
                    case 0xCC: sel = (1 << n) - 1; state = FUNC; break;
                    case 0xF0:
                    case 0xEC:
                        sel = 0;
                        for (int i = 0; i < n; i++) if (b == 0xF0 || Alarm(i)) sel |= 1 << i;
                        searchBit = 0; searchPhase = 0; state = SEARCH;
                        break;
                    default: state = IDLE; break;
                }
                return;
            }
            if (state == FUNC)
            {
                switch (b)
                {
                    case 0x44:
                        for (int i = 0; i < n; i++)
                        {
                            if (!Sel(i)) continue;
                            convMc[i] = temps[i];
                            convEnd[i] = now + 94000.0 * (1 << (Bits(i) - 9));
                            converting[i] = true;
                        }
                        state = CONV;
                        break;
                    case 0xBE: StartTx(9, false); break;
                    case 0x4E: rxn = 0; txPos = 0; state = WSP; break;
                    case 0x48: for (int i = 0; i < n; i++) if (Sel(i)) Array.Copy(sp[i], 2, ee[i], 0, 3); state = ONES; break;
                    case 0xB8:
                        for (int i = 0; i < n; i++) if (Sel(i)) { Array.Copy(ee[i], 0, sp[i], 2, 3); sp[i][8] = Crc8(sp[i], 8); }
                        state = ONES;
                        break;
                    case 0xB4: state = ONES; break;
                    default: state = IDLE; break;
                }
                return;
            }
            if (state == WSP)
            {
                int k = txPos++;
                for (int i = 0; i < n; i++)
                {
                    if (!Sel(i)) continue;
                    sp[i][2 + k] = k == 2 ? (byte)((b & 0x60) | 0x1F) : (byte)b;
                    sp[i][8] = Crc8(sp[i], 8);
                }
                if (txPos >= 3) state = IDLE;
            }
        }

        private void RxBit(int bit, double now)
        {
            if (state == SEARCH && searchPhase == 2)
            {
                for (int i = 0; i < n; i++) if (Sel(i) && BitOf(rom[i], searchBit) != bit) sel &= ~(1 << i);
                searchPhase = 0;
                if (++searchBit >= 64) state = sel != 0 ? FUNC : IDLE;
                return;
            }
            if (state == MATCH)
            {
                if (bit != 0) match[rxn >> 3] |= (byte)(1 << (rxn & 7));
                if (++rxn >= 64)
                {
                    sel = 0;
                    for (int i = 0; i < n; i++)
                    {
                        bool eq = true;
                        for (int k = 0; k < 8; k++) if (match[k] != rom[i][k]) { eq = false; break; }
                        if (eq) sel |= 1 << i;
                    }
                    rxn = 0;
                    state = sel != 0 ? FUNC : IDLE;
                }
                return;
            }
            if (state == ROM || state == FUNC || state == WSP)
            {
                if (bit != 0) rx |= 1 << rxn;
                if (++rxn >= 8) { int b = rx; rx = 0; rxn = 0; RxByte(b, now); }
            }
        }

        private void Mcu(bool low, double now)
        {
            if (low)
            {
                if (mcuLow) return;
                mcuLow = true; lowSince = now; slotTx = false;
                if (pullOk && n > 0)
                {
                    Update(now);
                    slotTx = IsTx();
                    if (slotTx && TxBit(now) == 0) { holdStart = now; holdEnd = now + (state == CONV ? BusyUs : Hold0Us); }
                }
                return;
            }
            if (!mcuLow) return;
            mcuLow = false;
            if (!pullOk || n == 0) return;
            if (now - lowSince >= ResetUs)
            {
                Update(now);
                holdStart = now + PresWait; holdEnd = holdStart + PresLen;
                state = ROM; rx = 0; rxn = 0; sel = 0;
                return;
            }
            if (!slotTx) RxBit(now - lowSince < W1MaxUs ? 1 : 0, now);
        }

        private int Level(double now)
        {
            if (mcuLow) return 0;
            if (!pullOk) return 1;
            return (now >= holdStart && now < holdEnd) ? 0 : 1;
        }

        private readonly IMachine machine;
        private bool f1, pullup, pullOk, mcuLow, slotTx;
        private long portBase, idr = 0x10, odr = 0x14;
        private int pin, n, state, sel, rx, rxn, searchBit, searchPhase, txLen, txPos;
        private double lowSince, holdStart, holdEnd;
        private readonly int[] temps = { 25000, 25000, 25000, 25000 };
        private readonly int[] convMc = new int[4];
        private readonly double[] convEnd = new double[4];
        private readonly bool[] converting = new bool[4];
        private readonly byte[][] rom = new byte[4][], sp = new byte[4][], ee = new byte[4][], txs = new byte[4][];
        private readonly byte[] match = new byte[8];
    }

    // DS3231 @0x68 (E4.2): port 1-1 từ vd_ds3231_* trong c-runtime/src/vhal_devices.c (PROJECT_SPEC 15.5).
    // Giờ chạy theo thời gian ẢO của máy (khởi động = 2000-01-01 00:00:00, OSF = 1), nên chấm bài tất định.
    public class VhalDS3231 : II2CPeripheral
    {
        public VhalDS3231(IMachine machine) { this.machine = machine; Reset(); }

        public int TemperatureMilli { get; set; } = 25000;

        // F5 (PROJECT_SPEC 20.3): 1307 = DS1307 (0x00..0x06 giờ, CH = bit 7 của 0x00, 0x07 control, 0x08..0x3F RAM;
        // không báo thức, không nhiệt độ; con trỏ quay vòng ở 0x40). Port từ ds1307_* trong vhal_devices.c.
        public int Kind { get { return kind; } set { kind = value == 1307 ? 1307 : 3231; Reset(); } }

        public void Reset()
        {
            halted = false;
            ram = new byte[56];
            reg = new byte[0x13];
            reg[0x0E] = 0x1C;           // control: INTCN, RS2, RS1
            reg[0x0F] = 0x88;           // status: OSF, EN32kHz
            ptr = 0; baseS = 0; baseUs = NowUs(); h12 = false; dowOff = 0; alarmChecked = 0;
            wbuf.Clear(); setEvent = null;
            if (kind == 1307) { reg[0x0E] = 0; reg[0x0F] = 0; reg[0x07] = 0x03; }
        }

        // Đặt giờ từ ngoài (input {"type":"rtc"}): pin nuôi -> xóa OSF
        public void SetTime(long secs)
        {
            baseS = secs; baseUs = NowUs(); alarmChecked = secs;
            if (kind == 1307) { halted = false; return; }
            reg[0x0F] &= 0x7F;
        }

        // Firmware vừa ghi giờ: "YYYY-MM-DDTHH:MM:SS|µs" (một lần), hoặc "" nếu không
        public string TakeSetEvent()
        {
            var s = setEvent ?? "";
            setEvent = null;
            return s;
        }

        public void Write(byte[] data)
        {
            // Renode gọi Write theo từng byte; gom cả giao dịch, xử lý ở STOP (FinishTransmission)
            // hoặc khi chuyển sang đọc (Read) - giống một giao dịch ghi I2C của native.
            foreach (var b in data) wbuf.Add(b);
        }

        public byte[] Read(int count = 1)
        {
            Flush();
            ulong now = NowUs();
            long cur = Now(now);
            if (kind == 1307)
            {
                var t7 = TimeRegs(cur);
                if (halted) t7[0] |= 0x80;
                var r7 = new byte[count];
                for (int i = 0; i < count; i++)
                {
                    r7[i] = ptr <= 6 ? t7[ptr] : ptr == 7 ? reg[0x07] : ram[ptr - 8];
                    ptr = (byte)((ptr + 1) % 0x40);
                }
                return r7;
            }
            AlarmsUpdate(cur);
            var t = TimeRegs(cur);
            long mc = TemperatureMilli;
            long q = (mc >= 0 ? mc + 125 : mc - 125) / 250;
            reg[0x11] = (byte)(sbyte)(q >> 2);
            reg[0x12] = (byte)((q & 3) << 6);
            var r = new byte[count];
            for (int i = 0; i < count; i++)
            {
                r[i] = ptr <= 6 ? t[ptr] : reg[ptr];
                ptr = (byte)((ptr + 1) % 0x13);
            }
            return r;
        }

        public void FinishTransmission() { Flush(); }

        private void Flush()
        {
            if (wbuf.Count == 0) return;
            var data = wbuf.ToArray();
            wbuf.Clear();
            ulong now = NowUs();
            int wrap = kind == 1307 ? 0x40 : 0x13;
            ptr = (byte)(data[0] % wrap);
            long cur = Now(now);
            if (kind != 1307) AlarmsUpdate(cur);
            var t = TimeRegs(cur);
            bool touched = false;
            for (int i = 1; i < data.Length; i++)
            {
                byte p = ptr, v = data[i];
                if (p <= 6) { t[p] = v; touched = true; }
                else if (kind == 1307) { if (p == 7) reg[0x07] = (byte)(v & 0x93); else ram[p - 8] = v; }
                else if (p == 0x0F) reg[0x0F] = (byte)((reg[0x0F] & v & 0x83) | (v & 0x08) | (reg[0x0F] & 0x04));
                else if (p <= 0x10) reg[p] = v;
                ptr = (byte)((p + 1) % wrap);
            }
            if (!touched) return;
            int y = 2000 + Unbcd(t[6]), mo = Unbcd((byte)(t[5] & 0x1F)), dd = Unbcd((byte)(t[4] & 0x3F));
            int h = RegHour(t[2]), mi = Unbcd((byte)(t[1] & 0x7F)), s = Unbcd((byte)(t[0] & 0x7F));
            mo = Math.Max(1, Math.Min(12, mo));
            dd = Math.Max(1, Math.Min(MDays(y, mo), dd));
            h = Math.Min(23, h); mi = Math.Min(59, mi); s = Math.Min(59, s);
            h12 = (t[2] & 0x40) != 0;
            baseS = Mk(y, mo, dd, h, mi, s);
            baseUs = now;                           // ghi giờ đặt lại bộ chia: phần lẻ giây = 0
            alarmChecked = baseS;
            long days = baseS / 86400;
            dowOff = (int)((((t[3] & 0x07) - 1 - days) % 7 + 7) % 7);
            if (kind == 1307) halted = (t[0] & 0x80) != 0;
            setEvent = Format(baseS) + "|" + now;
        }

        private static string Format(long secs)
        {
            int y, mo, d, h, mi, s; long days;
            Civil(secs, out y, out mo, out d, out h, out mi, out s, out days);
            return string.Format("{0:D4}-{1:D2}-{2:D2}T{3:D2}:{4:D2}:{5:D2}", y, mo, d, h, mi, s);
        }

        private ulong NowUs() { return (ulong)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }
        private long Now(ulong now) { return halted ? baseS : baseS + (long)((now - baseUs) / 1000000UL); }

        private static bool IsLeap(int y) { return (y % 4 == 0 && y % 100 != 0) || y % 400 == 0; }
        private static readonly int[] MD = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
        private static int MDays(int y, int m) { return m == 2 && IsLeap(y) ? 29 : MD[m - 1]; }
        private static byte Bcd(int v) { return (byte)(((v / 10) << 4) | (v % 10)); }
        private static int Unbcd(byte b) { return (b >> 4) * 10 + (b & 0x0F); }

        private static long Mk(int y, int mo, int d, int h, int mi, int s)
        {
            long n = 0;
            for (int yy = 2000; yy < y; yy++) n += IsLeap(yy) ? 366 : 365;
            for (int mm = 1; mm < mo; mm++) n += MDays(y, mm);
            return (n + d - 1) * 86400 + h * 3600 + mi * 60 + s;
        }

        private static void Civil(long secs, out int y, out int mo, out int d, out int h, out int mi, out int s, out long daysOut)
        {
            long days = secs / 86400, rem = secs % 86400;
            if (rem < 0) { rem += 86400; days--; }
            daysOut = days;
            y = 2000; mo = 1;
            while (days >= (IsLeap(y) ? 366 : 365)) { days -= IsLeap(y) ? 366 : 365; y++; }
            while (days >= MDays(y, mo)) { days -= MDays(y, mo); mo++; }
            d = (int)days + 1;
            h = (int)(rem / 3600); mi = (int)(rem / 60 % 60); s = (int)(rem % 60);
        }

        private byte[] TimeRegs(long secs)
        {
            int y, mo, dd, h, mi, s; long days;
            Civil(secs, out y, out mo, out dd, out h, out mi, out s, out days);
            var r = new byte[7];
            r[0] = Bcd(s); r[1] = Bcd(mi);
            if (h12) { int x = h % 12 == 0 ? 12 : h % 12; r[2] = (byte)(0x40 | (h >= 12 ? 0x20 : 0) | Bcd(x)); }
            else r[2] = Bcd(h);
            r[3] = (byte)(((days + dowOff) % 7 + 7) % 7 + 1);
            r[4] = Bcd(dd); r[5] = Bcd(mo); r[6] = Bcd(y - 2000);
            return r;
        }

        private static int RegHour(byte r)
        {
            if ((r & 0x40) != 0)
            {
                int h = Unbcd((byte)(r & 0x1F));
                bool pm = (r & 0x20) != 0;
                if (h == 12) h = 0;
                return h + (pm ? 12 : 0);
            }
            return Unbcd((byte)(r & 0x3F));
        }

        private static bool AlarmMatch(byte[] reg, int off, bool hasSec, long t, int dow)
        {
            int y, mo, dd, h, mi, s; long days;
            Civil(t, out y, out mo, out dd, out h, out mi, out s, out days);
            if (hasSec)
            {
                if ((reg[off] & 0x80) == 0 && Unbcd((byte)(reg[off] & 0x7F)) != s) return false;
                off++;
            }
            else if (s != 0) return false;
            if ((reg[off] & 0x80) == 0 && Unbcd((byte)(reg[off] & 0x7F)) != mi) return false;
            if ((reg[off + 1] & 0x80) == 0 && RegHour((byte)(reg[off + 1] & 0x7F)) != h) return false;
            if ((reg[off + 2] & 0x80) == 0)
            {
                if ((reg[off + 2] & 0x40) != 0) { if ((reg[off + 2] & 0x0F) != dow) return false; }
                else if (Unbcd((byte)(reg[off + 2] & 0x3F)) != dd) return false;
            }
            return true;
        }

        private void AlarmsUpdate(long nowS)
        {
            long t = alarmChecked + 1;
            if (nowS - t > 172800) t = nowS - 172800;
            for (; t <= nowS; t++)
            {
                int dow = (int)(((t / 86400 + dowOff) % 7 + 7) % 7 + 1);
                if (AlarmMatch(reg, 0x07, true, t, dow)) reg[0x0F] |= 0x01;
                if (AlarmMatch(reg, 0x0B, false, t, dow)) reg[0x0F] |= 0x02;
            }
            if (nowS > alarmChecked) alarmChecked = nowS;
        }

        private readonly IMachine machine;
        private readonly System.Collections.Generic.List<byte> wbuf = new System.Collections.Generic.List<byte>();
        private byte[] reg;
        private byte ptr;
        private long baseS, alarmChecked;
        private ulong baseUs;
        private bool h12;
        private int dowOff;
        private string setEvent;
        private int kind = 3231;
        private bool halted;
        private byte[] ram;
    }

    // ADC1 STM32F1 (F5, PROJECT_SPEC 20.4; RM0008 11.12): Renode 1.17 không có model ADC cho F1. Chuyển đổi đơn
    // theo kênh SQR3[4:0] khi ghi SWSTART (bit 22) lúc ADON = 1; CAL (bit 2) và RSTCAL (bit 3) tự xóa ngay
    // (HAL_ADCEx_Calibration_Start không chờ mãi); đọc DR xóa EOC. CONT = 1 thì DR luôn là giá trị mới nhất.
    // Giá trị kênh do runner đặt: "sysbus.adc1 SetChannel <kênh> <0..4095>".
    public class VhalF1ADC : IDoubleWordPeripheral
    {
        public VhalF1ADC(IMachine machine) { Reset(); }

        public void Reset() { regs = new uint[0x100]; values = new int[18]; }

        public void SetChannel(int channel, int value)
        {
            if (channel >= 0 && channel < values.Length) values[channel] = Math.Max(0, Math.Min(4095, value));
        }

        public uint ReadDoubleWord(long offset)
        {
            int i = (int)(offset >> 2) & 0xFF;
            if (offset == 0x4C)
            {
                if ((regs[2] & 0x2) != 0) Convert();     // CONT
                regs[0] &= ~0x2u;                         // đọc DR xóa EOC
                return regs[0x13];
            }
            return regs[i];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            int i = (int)(offset >> 2) & 0xFF;
            if (offset == 0x00) { regs[0] &= value; return; }      // SR: ghi 0 để xóa cờ
            if (offset == 0x08)
            {
                bool on = (regs[2] & 1) != 0;
                regs[2] = value & ~0x0040000Cu;                     // CAL, RSTCAL, SWSTART tự xóa
                if (on && (value & 0x00400000u) != 0) Convert();
                return;
            }
            regs[i] = value;
        }

        private void Convert()
        {
            int ch = (int)(regs[0x0D] & 0x1F);                      // SQR3: kênh thứ nhất
            regs[0x13] = (uint)(ch < values.Length ? values[ch] : 0);
            regs[0] |= 0x12;                                       // EOC + STRT
        }

        private uint[] regs;
        private int[] values;
    }
    // P2a (PROJECT_SPEC 32.3): BME280, port 1-1 từ vd_bme280_* trong c-runtime/src/vhal_devices.c
    // (cùng bộ hiệu chỉnh, cùng phép tính ngược, thời gian đo theo thời gian ẢO của máy).
    public class VhalBME280 : II2CPeripheral
    {
        public VhalBME280(IMachine machine) { this.machine = machine; Reset(); }

        public int TemperatureMilli { get; set; } = 25000;
        public int HumidityMilli { get; set; } = 50000;
        public int PressurePa { get; set; } = 101325;

        const int T1 = 27504, T2 = 26435, T3 = -1000;
        const int P1 = 36477, P2 = -10685, P3 = 3024, P4 = 2855, P5 = 140, P6 = -7, P7 = 15500, P8 = -14600, P9 = 6000;
        const int H1 = 75, H2 = 370, H3 = 0, H4 = 313, H5 = 50, H6 = 30;
        static readonly byte[] Calib1 = {
            (byte)(T1 & 0xFF), (byte)(T1 >> 8), (byte)(T2 & 0xFF), (byte)(T2 >> 8), unchecked((byte)(T3 & 0xFF)), unchecked((byte)((T3 >> 8) & 0xFF)),
            (byte)(P1 & 0xFF), (byte)(P1 >> 8), unchecked((byte)(P2 & 0xFF)), unchecked((byte)((P2 >> 8) & 0xFF)),
            (byte)(P3 & 0xFF), (byte)(P3 >> 8), (byte)(P4 & 0xFF), (byte)(P4 >> 8), (byte)(P5 & 0xFF), (byte)(P5 >> 8),
            unchecked((byte)(P6 & 0xFF)), unchecked((byte)((P6 >> 8) & 0xFF)), (byte)(P7 & 0xFF), (byte)(P7 >> 8),
            unchecked((byte)(P8 & 0xFF)), unchecked((byte)((P8 >> 8) & 0xFF)), (byte)(P9 & 0xFF), (byte)(P9 >> 8), 0x00, (byte)H1 };
        static readonly byte[] Calib2 = {
            (byte)(H2 & 0xFF), (byte)(H2 >> 8), (byte)H3, (byte)(H4 >> 4), (byte)((H4 & 0x0F) | ((H5 & 0x0F) << 4)),
            (byte)(H5 >> 4), (byte)H6 };
        static readonly int[] Os = { 0, 1, 2, 4, 8, 16, 16, 16 };
        static readonly long[] TsbUs = { 500, 62500, 125000, 250000, 500000, 1000000, 10000, 20000 };

        public void Reset()
        {
            ptr = 0; ctrlHum = 0; ctrlHumLat = 0; ctrlMeas = 0; config = 0; measuring = false; tEnd = 0; widx = 0;
            data = new byte[8]; data[0] = 0x80; data[3] = 0x80; data[6] = 0x80;
        }

        static int CompT(int adcT, out int tFine)
        {
            int var1 = ((((adcT >> 3) - (T1 << 1))) * T2) >> 11;
            int var2 = (((((adcT >> 4) - T1) * ((adcT >> 4) - T1)) >> 12) * T3) >> 14;
            tFine = var1 + var2;
            return (tFine * 5 + 128) >> 8;
        }

        static uint CompP(int adcP, int tFine)
        {
            long var1 = (long)tFine - 128000, var2, p;
            var2 = var1 * var1 * P6;
            var2 = var2 + ((var1 * P5) << 17);
            var2 = var2 + (((long)P4) << 35);
            var1 = ((var1 * var1 * P3) >> 8) + ((var1 * P2) << 12);
            var1 = ((((long)1 << 47) + var1) * P1) >> 33;
            if (var1 == 0) return 0;
            p = 1048576 - adcP;
            p = (((p << 31) - var2) * 3125) / var1;
            var1 = (((long)P9) * (p >> 13) * (p >> 13)) >> 25;
            var2 = (((long)P8) * p) >> 19;
            p = ((p + var1 + var2) >> 8) + (((long)P7) << 4);
            return (uint)p;
        }

        static uint CompH(int adcH, int tFine)
        {
            int v = tFine - 76800;
            v = (((((adcH << 14) - (H4 << 20) - (H5 * v)) + 16384) >> 15)
                 * (((((((v * H6) >> 10) * (((v * H3) >> 11) + 32768)) >> 10) + 2097152) * H2 + 8192) >> 14));
            v = v - (((((v >> 15) * (v >> 15)) >> 7) * H1) >> 4);
            v = v < 0 ? 0 : v;
            v = v > 419430400 ? 419430400 : v;
            return (uint)(v >> 12);
        }

        static int InvT(int tMc)
        {
            int lo = 0, hi = 0xFFFFF, want = tMc / 10, tf;
            while (lo < hi) { int mid = lo + (hi - lo) / 2; if (CompT(mid, out tf) < want) lo = mid + 1; else hi = mid; }
            return lo;
        }

        static int InvP(int pPa, int tf)
        {
            int lo = 0, hi = 0xFFFFF;
            uint want = (uint)pPa * 256u + 128u;
            while (lo < hi) { int mid = lo + (hi - lo) / 2; if (CompP(mid, tf) > want) lo = mid + 1; else hi = mid; }
            if (lo > 0)
            {
                long a = CompP(lo, tf), b = CompP(lo - 1, tf);
                if (Math.Abs(b - want) < Math.Abs(a - want)) return lo - 1;
            }
            return lo;
        }

        static int InvH(int hM, int tf)
        {
            int lo = 0, hi = 0xFFFF;
            uint want = (uint)(((long)hM * 1024 + 500) / 1000);
            while (lo < hi) { int mid = lo + (hi - lo) / 2; if (CompH(mid, tf) < want) lo = mid + 1; else hi = mid; }
            return lo;
        }

        long TmeasUs()
        {
            long ot = Os[(ctrlMeas >> 5) & 7], op = Os[(ctrlMeas >> 2) & 7], oh = Os[ctrlHumLat & 7];
            long us = 1000 + 2000 * ot;
            if (op != 0) us += 2000 * op + 500;
            if (oh != 0) us += 2000 * oh + 500;
            return us;
        }

        void Latch()
        {
            int tMc = Math.Max(-40000, Math.Min(85000, TemperatureMilli));
            int tf = 0, at = 0x80000, ap = 0x80000, ah = 0x8000;
            if (((ctrlMeas >> 5) & 7) != 0)
            {
                at = InvT(tMc);
                CompT(at, out tf);
                if (((ctrlMeas >> 2) & 7) != 0) ap = InvP(PressurePa, tf);
                if ((ctrlHumLat & 7) != 0) ah = InvH(HumidityMilli, tf);
            }
            data[0] = (byte)(ap >> 12); data[1] = (byte)(ap >> 4); data[2] = (byte)((ap & 0xF) << 4);
            data[3] = (byte)(at >> 12); data[4] = (byte)(at >> 4); data[5] = (byte)((at & 0xF) << 4);
            data[6] = (byte)(ah >> 8); data[7] = (byte)ah;
        }

        void Advance(long now)
        {
            if (!measuring || now < tEnd) return;
            Latch();
            if ((ctrlMeas & 3) == 3)
            {
                long period = TmeasUs() + TsbUs[(config >> 5) & 7];
                while (tEnd <= now) tEnd += period;
            }
            else { measuring = false; ctrlMeas &= ~3; }
        }

        void RegWrite(int reg, int v, long now)
        {
            if (reg == 0xE0) { if (v == 0xB6) Reset(); return; }
            if (reg == 0xF2) { ctrlHum = v & 7; return; }
            if (reg == 0xF5) { config = v & 0xFD; return; }
            if (reg == 0xF4)
            {
                Advance(now);
                ctrlMeas = v; ctrlHumLat = ctrlHum;
                if ((v & 3) == 0) { measuring = false; return; }
                measuring = true; tEnd = now + TmeasUs();
            }
        }

        public void Write(byte[] bytes)
        {
            long now = NowUs();
            foreach (var b in bytes)
            {
                if (widx == 0 || (widx % 2) == 0) ptr = b;            // byte 0, 2, 4...: địa chỉ thanh ghi
                else RegWrite(ptr, b, now);                          // byte 1, 3, 5...: dữ liệu
                widx++;
            }
        }

        public byte[] Read(int count = 1)
        {
            long now = NowUs();
            Advance(now);
            var r = new byte[count];
            for (int i = 0; i < count; i++, ptr = (ptr + 1) & 0xFF)
            {
                int v = 0;
                if (ptr >= 0x88 && ptr <= 0xA1) v = Calib1[ptr - 0x88];
                else if (ptr >= 0xE1 && ptr <= 0xE7) v = Calib2[ptr - 0xE1];
                else if (ptr == 0xD0) v = 0x60;
                else if (ptr == 0xF2) v = ctrlHum;
                else if (ptr == 0xF3)
                {
                    bool inMeas = measuring && ((ctrlMeas & 3) != 3 ? now < tEnd : now + TmeasUs() >= tEnd);
                    v = inMeas ? 0x08 : 0;
                }
                else if (ptr == 0xF4) v = ctrlMeas;
                else if (ptr == 0xF5) v = config;
                else if (ptr >= 0xF7 && ptr <= 0xFE) v = data[ptr - 0xF7];
                r[i] = (byte)v;
            }
            return r;
        }

        public void FinishTransmission() { widx = 0; }

        private long NowUs() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }

        private readonly IMachine machine;
        private int ptr, ctrlHum, ctrlHumLat, ctrlMeas, config, widx;
        private bool measuring;
        private long tEnd;
        private byte[] data;
    }

    // P2a (PROJECT_SPEC 32.3): BH1750, port 1-1 từ vd_bh1750_* (vhal_devices.c)
    public class VhalBH1750 : II2CPeripheral
    {
        public VhalBH1750(IMachine machine) { this.machine = machine; Reset(); }

        public int Lux { get; set; } = 100;

        public void Reset() { on = false; mode = 0; mtreg = 69; result = 0; measuring = false; tEnd = 0; ridx = 0; }

        long TmeasUs() { return ((mode & 0x0F) == 0x03 ? 16000L : 120000L) * mtreg / 69; }

        int Count()
        {
            double c = Math.Max(0, Lux) * 1.2 * mtreg / 69.0;
            if ((mode & 0x0F) == 0x01) c *= 2.0;
            if (c > 65535.0) c = 65535.0;
            if ((mode & 0x0F) == 0x03) return ((int)c) & ~3;
            return (int)c;
        }

        void Advance(long now)
        {
            if (!measuring || now < tEnd) return;
            result = Count();
            if ((mode & 0x20) != 0) { measuring = false; on = false; }
            else { long t = TmeasUs(); while (tEnd <= now) tEnd += t; }
        }

        public void Write(byte[] bytes)
        {
            long now = NowUs();
            foreach (var op in bytes)
            {
                Advance(now);
                if (op == 0x00) { on = false; measuring = false; }
                else if (op == 0x01) on = true;
                else if (op == 0x07) { if (on) result = 0; }
                else if (op == 0x10 || op == 0x11 || op == 0x13 || op == 0x20 || op == 0x21 || op == 0x23)
                { on = true; mode = op; measuring = true; tEnd = now + TmeasUs(); }
                else if ((op & 0xF8) == 0x40) mtreg = (mtreg & 0x1F) | ((op & 7) << 5);
                else if ((op & 0xE0) == 0x60) mtreg = (mtreg & 0xE0) | (op & 0x1F);
                mtreg = Math.Max(31, Math.Min(254, mtreg));
            }
        }

        public byte[] Read(int count = 1)
        {
            Advance(NowUs());
            var r = new byte[count];
            for (int i = 0; i < count; i++, ridx++) r[i] = (byte)((ridx & 1) == 1 ? (result & 0xFF) : (result >> 8));
            return r;
        }

        public void FinishTransmission() { ridx = 0; }

        private long NowUs() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }

        private readonly IMachine machine;
        private bool on, measuring;
        private int mode, mtreg, result, ridx;
        private long tEnd;
    }
    // P2b (PROJECT_SPEC 33.3): ADS1115, port 1-1 từ vd_ads1115_* (vhal_devices.c); thời gian đo theo thời gian ẢO.
    public class VhalADS1115 : II2CPeripheral
    {
        public VhalADS1115(IMachine machine) { this.machine = machine; Reset(); }

        public int A0Milli { get; set; }
        public int A1Milli { get; set; }
        public int A2Milli { get; set; }
        public int A3Milli { get; set; }

        static readonly long[] FsUv = { 6144000, 4096000, 2048000, 1024000, 512000, 256000, 256000, 256000 };
        static readonly long[] Sps = { 8, 16, 32, 64, 128, 250, 475, 860 };
        static readonly int[] Pos = { 0, 0, 1, 2, 0, 1, 2, 3 }, Neg = { 1, 3, 3, 3, -1, -1, -1, -1 };

        public void Reset() { ptr = 0; config = 0x8583; lo = 0x8000; hi = 0x7FFF; conv = 0; converting = false; tEnd = 0; widx = 0; ridx = 0; }

        long ConvUs() { return 1000000 / Sps[(config >> 5) & 7] + 25; }

        int Mv(int k) { return k == 0 ? A0Milli : k == 1 ? A1Milli : k == 2 ? A2Milli : A3Milli; }

        short Sample()
        {
            int mux = (config >> 12) & 7;
            long uv = (long)Mv(Pos[mux]) * 1000 - (Neg[mux] >= 0 ? (long)Mv(Neg[mux]) * 1000 : 0);
            long fs = FsUv[(config >> 9) & 7];
            long code = (uv * 32768 + (uv >= 0 ? fs / 2 : -fs / 2)) / fs;
            return (short)Math.Max(-32768, Math.Min(32767, code));
        }

        void Advance(long now)
        {
            if (!converting || now < tEnd) return;
            conv = Sample();
            if ((config & 0x0100) != 0) { converting = false; config |= 0x8000; }
            else { long t = ConvUs(); while (tEnd <= now) tEnd += t; }
        }

        public void Write(byte[] bytes)
        {
            long now = NowUs();
            foreach (var b in bytes)
            {
                if (widx == 0) { Advance(now); ptr = b & 3; }
                else if (widx == 1) wbuf = b;
                else if (widx == 2)
                {
                    int v = (wbuf << 8) | b;
                    if (ptr == 1)
                    {
                        bool start = (v & 0x8000) != 0;
                        config = (v & 0x7FFF) | (config & 0x8000);
                        if ((v & 0x0100) == 0 || start) { converting = true; config &= 0x7FFF; tEnd = now + ConvUs(); }
                        else if (!converting) config |= 0x8000;
                    }
                    else if (ptr == 2) lo = v;
                    else if (ptr == 3) hi = v;
                }
                widx++;
            }
            ridx = 0;
        }

        public byte[] Read(int count = 1)
        {
            Advance(NowUs());
            int v = ptr == 0 ? (conv & 0xFFFF) : ptr == 1 ? config : ptr == 2 ? lo : hi;
            var r = new byte[count];
            for (int i = 0; i < count; i++, ridx++) r[i] = (byte)((ridx & 1) == 1 ? (v & 0xFF) : ((v >> 8) & 0xFF));
            return r;
        }

        public void FinishTransmission() { widx = 0; ridx = 0; }

        private long NowUs() { return (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }

        private readonly IMachine machine;
        private int ptr, config, lo, hi, widx, ridx, wbuf;
        private short conv;
        private bool converting;
        private long tEnd;
    }

    // P2b (PROJECT_SPEC 33.3): INA219, port 1-1 từ vd_ina219_* (vhal_devices.c); shunt 100 mΩ (R100 trên module).
    public class VhalINA219 : II2CPeripheral
    {
        public VhalINA219() { Reset(); }

        public int BusMilli { get; set; } = 5000;
        public int CurrentMilli { get; set; }

        const int ShuntMohm = 100;

        public void Reset() { ptr = 0; config = 0x399F; cal = 0; widx = 0; ridx = 0; }

        int Reg(int p)
        {
            int shunt = (int)(((long)CurrentMilli * ShuntMohm + 5) / 10);
            int lim = (40 << ((config >> 11) & 3)) * 100;
            shunt = Math.Max(-lim, Math.Min(lim, shunt));
            int cur = (int)(((long)shunt * cal) / 4096);
            int pwr = (int)(((long)Math.Abs(cur) * (BusMilli / 4)) / 5000);
            switch (p)
            {
                case 0: return config;
                case 1: return shunt & 0xFFFF;
                case 2:
                    {
                        int b = Math.Min(8191, BusMilli / 4);
                        int r = (b << 3) | 2;
                        if (BusMilli > (((config >> 13) & 1) != 0 ? 32000 : 16000)) r |= 1;
                        return r;
                    }
                case 3: return Math.Min(65535, pwr);
                case 4: return Math.Max(-32768, Math.Min(32767, cur)) & 0xFFFF;
                case 5: return cal;
                default: return 0;
            }
        }

        public void Write(byte[] bytes)
        {
            foreach (var b in bytes)
            {
                if (widx == 0) ptr = b;
                else if (widx == 1) wbuf = b;
                else if (widx == 2)
                {
                    int v = (wbuf << 8) | b;
                    if (ptr == 0) { if ((v & 0x8000) != 0) Reset(); else config = v; }
                    else if (ptr == 5) cal = v & 0xFFFE;
                }
                widx++;
            }
            ridx = 0;
        }

        public byte[] Read(int count = 1)
        {
            int v = Reg(ptr);
            var r = new byte[count];
            for (int i = 0; i < count; i++, ridx++) r[i] = (byte)((ridx & 1) == 1 ? (v & 0xFF) : ((v >> 8) & 0xFF));
            return r;
        }

        public void FinishTransmission() { widx = 0; ridx = 0; }

        private int ptr, config, cal, widx, ridx, wbuf;
    }

    // P2c (PROJECT_SPEC 34.5): MCP23017, port 1-1 từ vd_mcp23017_* (vhal_devices.c); IOCON.BANK = 0 cố định.
    // INTA/INTB là GPIO ra nối chân MCU trong platform ("INTA -> gpioPortA@0"); chân bị nối lại sang timer thì
    // thêm "INTA_EXTI -> exti@0". Runner đặt chân do nút lái bằng Drive(drv, ext); vhal_renode.py lấy TakeEvents().
    public class VhalMCP23017 : II2CPeripheral
    {
        public VhalMCP23017(IMachine machine)
        {
            this.machine = machine;
            INTA = new GPIO(); INTB = new GPIO(); INTA_EXTI = new GPIO(); INTB_EXTI = new GPIO();
            Reset();
        }

        public GPIO INTA { get; private set; }
        public GPIO INTB { get; private set; }
        public GPIO INTA_EXTI { get; private set; }
        public GPIO INTB_EXTI { get; private set; }
        public int DriveDefault { get; set; }

        public void Reset()
        {
            Array.Clear(reg, 0, reg.Length);
            reg[0] = reg[1] = 0xFF;
            ptr = 0; widx = 0; last = 0; cleared = false;
            drv = DriveDefault; ext = 0;
            Eval(true);
            Publish();
        }

        public void Drive(int d, int e)
        {
            drv = d & 0xFFFF; ext = e & 0xFFFF;
            Eval(true);
            Publish();
        }

        int R16(int r) { return reg[r] | (reg[r + 1] << 8); }

        public int Pins()
        {
            int dir = R16(0), inp = (drv & ext) | (~drv & R16(0x0C));
            return ((dir & inp) | (~dir & R16(0x14))) & 0xFFFF;
        }

        int Gpio() { return (Pins() ^ (R16(0x02) & R16(0))) & 0xFFFF; }

        void Eval(bool updateLast)
        {
            int pins = Pins(), en = R16(0x04) & R16(0), con = R16(0x08), def = R16(0x06), gp = Gpio();
            int hit = en & ((con & (pins ^ def)) | (updateLast ? (~con & (pins ^ last)) : 0)) & 0xFFFF;
            for (int p = 0; p < 2; p++)
            {
                int h = (hit >> (8 * p)) & 0xFF;
                if (h != 0 && reg[0x0E + p] == 0)
                {
                    reg[0x0E + p] = (byte)(h & -h);
                    reg[0x10 + p] = (byte)(gp >> (8 * p));
                }
            }
            if (updateLast) last = pins;
        }

        int IntLevel(int which)
        {
            int io = reg[0x0A];
            bool a = reg[0x0E] != 0, b = reg[0x0F] != 0;
            bool act = (io & 0x40) != 0 ? (a || b) : (which == 1 ? b : a);
            if ((io & 0x04) != 0) return act ? 0 : 1;
            return (io & 0x02) != 0 ? (act ? 1 : 0) : (act ? 0 : 1);
        }

        // INT ra chân MCU + hàng đợi sự kiện "m,<µs>,<mức chân | IODIR << 16>"
        void Publish()
        {
            int a = IntLevel(0), b = IntLevel(1);
            if (a != intSent[0]) { intSent[0] = a; INTA.Set(a == 1); INTA_EXTI.Set(a == 1); }
            if (b != intSent[1]) { intSent[1] = b; INTB.Set(b == 1); INTB_EXTI.Set(b == 1); }
            long v = (long)Pins() | ((long)R16(0) << 16);
            if (v != sent)
            {
                sent = v;
                events.Append("m,").Append((long)NowUs()).Append(',').Append(v).Append(';');
            }
        }

        void Next()
        {
            if ((reg[0x0A] & 0x20) != 0) ptr ^= 1;
            else ptr = (ptr + 1) % 0x16;
        }

        public void Write(byte[] data)
        {
            foreach (var v in data)
            {
                if (widx++ == 0) { ptr = v % 0x16; continue; }
                int r = ptr;
                if (r == 0x0A || r == 0x0B) reg[0x0A] = reg[0x0B] = (byte)(v & 0x7E);
                else if (r == 0x12 || r == 0x13) reg[0x14 + (r & 1)] = v;
                else if (r != 0x0E && r != 0x0F && r != 0x10 && r != 0x11) reg[r] = v;
                Next();
            }
            Eval(true);
            Publish();
        }

        public byte[] Read(int count = 1)
        {
            var d = new byte[count];
            for (int i = 0; i < count; i++)
            {
                int r = ptr;
                if (r == 0x12 || r == 0x13) { d[i] = (byte)(Gpio() >> (8 * (r & 1))); reg[0x0E + (r & 1)] = 0; cleared = true; }
                else if (r == 0x10 || r == 0x11) { d[i] = reg[r]; reg[0x0E + (r & 1)] = 0; cleared = true; }
                else d[i] = reg[r];
                Next();
            }
            if (cleared) { cleared = false; Eval(false); }
            Publish();
            return d;
        }

        public void FinishTransmission() { widx = 0; }

        public string TakeEvents()
        {
            if (events.Length == 0) return "";
            var s = events.ToString();
            events.Clear();
            return s;
        }

        double NowUs() { return machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds; }

        private readonly IMachine machine;
        private readonly byte[] reg = new byte[0x16];
        private readonly int[] intSent = { -1, -1 };
        private readonly StringBuilder events = new StringBuilder();
        private int ptr, widx, drv, ext, last;
        private long sent = -1;
        private bool cleared;
    }

    // P2c (PROJECT_SPEC 34.5): PCA9685, port 1-1 từ vd_pca9685_* (vhal_devices.c). Không mô hình RESTART/INVRT/OE.
    // Sự kiện "p,<µs>,<kênh>,<trạng thái << 24 | duty255 << 16 | µs>" (0 thấp, 1 xung, 2 cao) khi kênh đổi.
    public class VhalPCA9685 : II2CPeripheral
    {
        public VhalPCA9685(IMachine machine) { this.machine = machine; Reset(); }

        public void Reset()
        {
            Array.Clear(reg, 0, reg.Length);
            reg[0x00] = 0x11; reg[0x01] = 0x04; reg[0x02] = 0xE2; reg[0x03] = 0xE4; reg[0x04] = 0xE8; reg[0x05] = 0xE0;
            reg[0xFE] = 0x1E;
            ptr = 0; widx = 0;
            for (int c = 0; c < 16; c++) sent[c] = 0;
        }

        void Next()
        {
            if ((reg[0] & 0x20) == 0) return;
            if (ptr == 0x45) ptr = 0;
            else if (ptr == 0xFF) ptr = 0xFA;
            else ptr++;
        }

        public long Channel(int ch)
        {
            int b = 0x06 + 4 * ch;
            int on = reg[b] | ((reg[b + 1] & 0x0F) << 8), off = reg[b + 2] | ((reg[b + 3] & 0x0F) << 8);
            if ((reg[0] & 0x10) != 0 || (reg[b + 3] & 0x10) != 0) return 0;
            if ((reg[b + 1] & 0x10) != 0) return (2L << 24) | (255L << 16);
            long cnt = (off - on) & 0x0FFF;
            if (cnt == 0) return 0;
            long us = (cnt * (reg[0xFE] + 1) * 4 + 50) / 100, duty = (cnt * 255 + 2048) / 4096;
            return (1L << 24) | (duty << 16) | (us & 0xFFFF);
        }

        void Publish()
        {
            for (int c = 0; c < 16; c++)
            {
                long v = Channel(c);
                if (v == sent[c]) continue;
                sent[c] = v;
                events.Append("p,").Append((long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds)
                      .Append(',').Append(c).Append(',').Append(v).Append(';');
            }
        }

        public void Write(byte[] data)
        {
            foreach (var v in data)
            {
                if (widx++ == 0) { ptr = v; continue; }
                int r = ptr;
                if (r == 0x00) reg[0] = (byte)(v & 0x7F);
                else if (r == 0xFE) { if ((reg[0] & 0x10) != 0) reg[0xFE] = (byte)(v < 3 ? 3 : v); }
                else if (r >= 0xFA && r <= 0xFD) { for (int c = 0; c < 16; c++) reg[0x06 + 4 * c + (r - 0xFA)] = v; }
                else if (r != 0xFF) reg[r] = v;
                Next();
            }
            Publish();
        }

        public byte[] Read(int count = 1)
        {
            var d = new byte[count];
            for (int i = 0; i < count; i++) { d[i] = (ptr >= 0xFA && ptr <= 0xFD) ? (byte)0 : reg[ptr]; Next(); }
            return d;
        }

        public void FinishTransmission() { widx = 0; }

        public string TakeEvents()
        {
            if (events.Length == 0) return "";
            var s = events.ToString();
            events.Clear();
            return s;
        }

        private readonly IMachine machine;
        private readonly byte[] reg = new byte[256];
        private readonly long[] sent = new long[16];
        private readonly StringBuilder events = new StringBuilder();
        private int ptr, widx;
    }
    // M5 (PROJECT_SPEC 40.4): EXTI của STM32G0 (RM0444 13.5). Platform stm32g0.repl của Renode dùng model EXTI F4
    // (thanh ghi khác G0). Model này: RTSR1 0x00, FTSR1 0x04, SWIER1 0x08, RPR1 0x0C, FPR1 0x10 (ghi 1 để xóa),
    // EXTICR1..4 0x60..0x6C (8 bit/đường = cổng), IMR1 0x80, EMR1 0x84. Đầu vào GPIO: cổng k chân n -> số 16*k + n.
    // Đầu ra: IRQ01 / IRQ23 / IRQ415 -> NVIC 5 / 6 / 7.
    public class VhalG0EXTI : IDoubleWordPeripheral, IGPIOReceiver
    {
        public VhalG0EXTI(IMachine machine)
        {
            IRQ01 = new GPIO(); IRQ23 = new GPIO(); IRQ415 = new GPIO();
            Reset();
        }

        public GPIO IRQ01 { get; private set; }
        public GPIO IRQ23 { get; private set; }
        public GPIO IRQ415 { get; private set; }

        public void Reset()
        {
            rtsr = ftsr = rpr = fpr = emr = 0;
            imr = 0xFFF80000u;
            Array.Clear(cr, 0, cr.Length);
            Array.Clear(level, 0, level.Length);
            Update();
        }

        public void OnGPIO(int number, bool value)
        {
            if (number < 0 || number >= level.Length) return;
            bool old = level[number];
            level[number] = value;
            int port = number / 16, line = number % 16;
            if (old == value || Sel(line) != port) return;
            uint bit = 1u << line;
            if (value && (rtsr & bit) != 0) rpr |= bit;
            if (!value && (ftsr & bit) != 0) fpr |= bit;
            Update();
        }

        int Sel(int line) { return (int)((cr[line / 4] >> (8 * (line % 4))) & 0xFF); }

        public uint ReadDoubleWord(long offset)
        {
            switch (offset)
            {
                case 0x00: return rtsr;
                case 0x04: return ftsr;
                case 0x08: return 0;
                case 0x0C: return rpr;
                case 0x10: return fpr;
                case 0x80: return imr;
                case 0x84: return emr;
            }
            if (offset >= 0x60 && offset <= 0x6C) return cr[(offset - 0x60) >> 2];
            return 0;
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            switch (offset)
            {
                case 0x00: rtsr = value; break;
                case 0x04: ftsr = value; break;
                case 0x08: rpr |= value & 0xFFFF; break;        // SWIER: đặt cờ chờ (như cạnh lên)
                case 0x0C: rpr &= ~value; break;
                case 0x10: fpr &= ~value; break;
                case 0x80: imr = value; break;
                case 0x84: emr = value; break;
                default:
                    if (offset >= 0x60 && offset <= 0x6C) cr[(offset - 0x60) >> 2] = value;
                    break;
            }
            Update();
        }

        void Update()
        {
            uint p = (rpr | fpr) & imr;
            IRQ01.Set((p & 0x0003u) != 0);
            IRQ23.Set((p & 0x000Cu) != 0);
            IRQ415.Set((p & 0xFFF0u) != 0);
        }

        private uint rtsr, ftsr, rpr, fpr, imr, emr;
        private readonly uint[] cr = new uint[4];
        private readonly bool[] level = new bool[16 * 6];
    }
    // M5 (PROJECT_SPEC 40.4): ADC của STM32G0 (RM0444 15.12). Model STM32G0_ADC của Renode hiểu CHSELR là mặt nạ bit,
    // trong khi HAL G0 dùng chế độ sequencer (CFGR1.CHSELRMOD = 1, CHSELR = SQ1..SQ8 4 bit, 0xF = hết) -> đọc nhầm
    // kênh. Model này: ISR 0x00 (ghi 1 để xóa: ADRDY, EOC, EOS, EOCAL, CCRDY), CR 0x08 (ADEN -> ADRDY, ADCAL tự xóa
    // + EOCAL, ADSTART -> chuyển đổi kênh thứ nhất của chuỗi), CFGR1 0x0C, CHSELR 0x28 (ghi -> CCRDY), DR 0x40.
    public class VhalG0ADC : IDoubleWordPeripheral
    {
        public VhalG0ADC(IMachine machine) { Reset(); }

        public void Reset() { regs = new uint[0x100]; values = new int[19]; }

        public void SetChannel(int channel, int value)
        {
            if (channel >= 0 && channel < values.Length) values[channel] = Math.Max(0, Math.Min(4095, value));
        }

        public uint ReadDoubleWord(long offset)
        {
            int i = (int)(offset >> 2) & 0xFF;
            if (offset == 0x40)
            {
                regs[0] &= ~0x4u;                         // đọc DR xóa EOC
                return regs[0x10];
            }
            return regs[i];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            int i = (int)(offset >> 2) & 0xFF;
            if (offset == 0x00) { regs[0] &= ~value; return; }          // ISR: ghi 1 để xóa
            if (offset == 0x08)
            {
                uint cr = value;
                if ((cr & 0x80000000u) != 0) { cr &= ~0x80000000u; regs[0] |= 0x800u; }   // ADCAL xong ngay -> EOCAL
                if ((cr & 0x2u) != 0) { cr &= ~0x3u; regs[0] &= ~0x1u; }                  // ADDIS
                else if ((cr & 0x1u) != 0) regs[0] |= 0x1u;                                // ADEN -> ADRDY
                if ((cr & 0x10u) != 0) cr &= ~0x14u;                                       // ADSTP
                if ((cr & 0x4u) != 0) { Convert(); cr &= ~0x4u; }                          // ADSTART: một lần
                regs[2] = cr;
                return;
            }
            regs[i] = value;
            if (offset == 0x28) regs[0] |= 0x2000u;                     // CHSELR -> CCRDY
        }

        private void Convert()
        {
            uint chsel = regs[0x0A];
            int ch;
            if ((regs[3] & 0x200000u) != 0) ch = (int)(chsel & 0xF);       // sequencer: SQ1
            else
            {
                ch = 0;
                while (ch < 19 && (chsel & (1u << ch)) == 0) ch++;          // mặt nạ bit: kênh thấp nhất
            }
            regs[0x10] = (uint)(ch < values.Length ? values[ch] : 0);
            regs[0] |= 0xCu;                                                // EOC + EOS
        }

        private uint[] regs;
        private int[] values;
    }

    // M6 (PROJECT_SPEC 41): ADC1/ADC2 + thanh ghi chung của STM32H743 (RM0433 25.6). Model STM32H7_ADC của Renode chỉ
    // nhận điện áp từ nguồn mẫu RESD (không đặt trực tiếp được) -> model riêng, đặt giá trị bằng SetChannel(ch, 0..4095).
    // Cửa sổ 0x40022000..0x400223FF: ADC1 @0x000, ADC2 @0x100, chung @0x300 (CCR 0x308).
    // ISR 0x00 (ghi 1 để xóa: ADRDY, EOC, EOS, LDORDY luôn 1), IER 0x04, CR 0x08 (ADEN -> ADRDY, ADCAL tự xóa,
    // ADSTART -> chuyển đổi kênh SQ1 của SQR1; CFGR.CONT giữ ADSTART), CFGR 0x0C (RES bit 2..4), SQR1 0x30, DR 0x40.
    // Mã đọc theo độ phân giải (PROJECT_SPEC 41.9): 16 bit = (v<<4)|(v>>8), 14 bit = (v<<2)|(v>>10), 12/10/8 bit cắt bớt.
    // RES: rev Y 0 = 16, 1 = 14, 2 = 12, 3 = 10, 4 = 8; rev V 5 = 14, 6 = 12, 7 = 8 (HAL chọn theo DBGMCU REV_ID).
    public class VhalH7ADC : IDoubleWordPeripheral
    {
        public VhalH7ADC(IMachine machine) { IRQ = new GPIO(); Reset(); }

        public GPIO IRQ { get; private set; }

        public void Reset() { regs = new uint[0x100]; values = new int[20]; IRQ.Unset(); }

        public void SetChannel(int channel, int value)
        {
            if (channel >= 0 && channel < values.Length) values[channel] = Math.Max(0, Math.Min(4095, value));
        }

        public uint ReadDoubleWord(long offset)
        {
            int i = (int)(offset >> 2) & 0xFF;
            int b = Base(offset);
            if (b >= 0 && (offset & 0xFF) == 0x00) return regs[i] | 0x1000u;          // ISR: LDORDY luôn sẵn sàng
            if (b >= 0 && (offset & 0xFF) == 0x40)
            {
                regs[b] &= ~0x4u;                                                     // đọc DR xóa EOC
                Irq();
                return regs[i];
            }
            return regs[i];
        }

        public void WriteDoubleWord(long offset, uint value)
        {
            int i = (int)(offset >> 2) & 0xFF;
            int b = Base(offset);
            if (b < 0) { regs[i] = value; return; }
            long o = offset & 0xFF;
            if (o == 0x00) { regs[b] &= ~value; Irq(); return; }                       // ISR: ghi 1 để xóa
            if (o == 0x08)
            {
                uint cr = value;
                if ((cr & 0x80000000u) != 0) cr &= ~0x80000000u;                       // ADCAL xong ngay
                if ((cr & 0x2u) != 0) { cr &= ~0x3u; regs[b] &= ~0x1u; }               // ADDIS
                else if ((cr & 0x1u) != 0 && (regs[b + 2] & 0x1u) == 0) regs[b] |= 0x1u;   // ADEN -> ADRDY
                if ((cr & 0x10u) != 0) cr &= ~0x14u;                                   // ADSTP
                regs[b + 2] = cr;
                if ((cr & 0x4u) != 0)
                {
                    Convert(b);
                    if ((regs[b + 3] & 0x2000u) == 0) regs[b + 2] &= ~0x4u;            // không CONT: một lần
                }
                Irq();
                return;
            }
            regs[i] = value;
        }

        private static int Base(long offset)
        {
            long blk = offset & 0x300;
            return blk == 0x300 ? -1 : (int)(blk >> 2);       // chỉ số thanh ghi ISR của ADC1 (0) / ADC2 (0x40)
        }

        private void Convert(int b)
        {
            int ch = (int)((regs[b + 0x0C] >> 6) & 0x1F);                               // SQR1.SQ1
            int v = ch < values.Length ? values[ch] : 0;
            int res = (int)((regs[b + 3] >> 2) & 7);
            int code;
            switch (res)
            {
                case 0: code = (v << 4) | (v >> 8); break;
                case 1: case 5: code = (v << 2) | (v >> 10); break;
                case 3: code = v >> 2; break;
                case 4: case 7: code = v >> 4; break;
                default: code = v; break;
            }
            regs[b + 0x10] = (uint)code;
            regs[b] |= 0xCu;                                                            // EOC + EOS
        }

        private void Irq()
        {
            bool on = ((regs[0] & regs[1]) & 0xCu) != 0 || ((regs[0x40] & regs[0x41]) & 0xCu) != 0;
            IRQ.Set(on);
        }

        private uint[] regs;
        private int[] values;
    }
}
