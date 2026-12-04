// vhal_spi.cs — thiết bị SPI cho Renode (P4.0, PROJECT_SPEC 42), nạp lúc chạy bằng `include @vhal_spi.cs`.
// Port từ c-runtime/src/vhal_devices.c (vd_max7219_*, vd_mcp3008_*) và vhal_spi_xfer (vhal_periph.c) để firmware
// THẬT thấy cùng phần cứng như Mô phỏng nhanh:
//   MAX7219 (FC-16, nối chuỗi 1–4 module): chốt ở cạnh lên CS;
//   MCP3008 (10 bit, 8 kênh): bắt đầu khung ở cạnh xuống CS, DOUT Hi-Z đọc 1.
// STM32SPI của Renode gọi Transmit() theo TỪNG BYTE và không mô phỏng NSS, nên CS đến từ hook GPIO
// (vhal_renode.py gọi Cs()). Mode / thứ tự bit / tốc độ đọc từ CR1 của SPI lúc truyền.
using System;
using System.Collections.Generic;
using System.Text;
using Antmicro.Renode.Core;
using Antmicro.Renode.Peripherals.SPI;

namespace Antmicro.Renode.Peripherals.Sensors
{
    public class VhalSPI : ISPIPeripheral
    {
        public VhalSPI(IMachine machine) { this.machine = machine; Reset(); }

        public int M72Count { get; set; } = 0;        // 0 = không lắp MAX7219
        public int M38Vref { get; set; } = 0;         // 0 = không lắp MCP3008; mV
        public long Cr1Address { get; set; } = 0x40013000;
        public long Pclk { get; set; } = 16000000;     // Python đặt lại theo RCC (lúc gắn dây và mỗi lần drain)
        public string BusName { get; set; } = "SPI1";
        public int BusNumber { get; set; } = 1;
        public string M72Name { get; set; } = "";
        public string M38Name { get; set; } = "";

        public void Reset()
        {
            shift = new ushort[4]; digit = new byte[4, 8]; dec = new byte[4]; inten = new byte[4];
            scan = new byte[4]; on = new byte[4]; test = new byte[4];
            csLow = new bool[2]; mv = new int[8];
            m38State = 0; cur = null; items = new List<string>(); warns = new List<string>(); warned = new HashSet<string>();
            dropped = 0; winStart = 0; winItems = 0; frameDirty = false;
        }

        public void SetMv(int ch, int v) { if (ch >= 0 && ch < 8) mv[ch] = v; }

        // SPI của platform (Python gán). STM32SPI của Renode giữ hàng đợi RX không giới hạn, còn chip thật chỉ có một
        // thanh ghi DR (tràn -> byte mới mất, HAL đọc DR để xóa OVR). Sau HAL_SPI_Transmit (MAX7219) hàng đợi còn byte cũ
        // -> HAL_SPI_TransmitReceive kế tiếp nhận lệch 1 byte. Bù: xóa hàng đợi RX ở mỗi cạnh CS.
        public object Host
        {
            get { return host; }
            set
            {
                host = value;
                hostQueues.Clear();
                if (host == null) return;
                for (var t = host.GetType(); t != null; t = t.BaseType)
                    foreach (var f in t.GetFields(System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Public))
                    {
                        var ft = f.FieldType;
                        // Renode 1.17: STM32SPI.receiveBuffer là CircularBuffer<byte>; bản khác có thể là Queue<>
                        if (ft.IsGenericType && (ft.GetGenericTypeDefinition() == typeof(Queue<>) || ft.Name.StartsWith("CircularBuffer"))
                            && ft.GetMethod("Clear", Type.EmptyTypes) != null)
                            hostQueues.Add(f);
                    }
            }
        }

        public int HostQueueCount { get { return hostQueues.Count; } }

        private void ClearHostRx()
        {
            foreach (var f in hostQueues)
            {
                var q = f.GetValue(host);
                if (q != null) q.GetType().GetMethod("Clear", Type.EmptyTypes).Invoke(q, null);
            }
        }

        public void Cs(int dev, bool low)
        {
            if (dev < 0 || dev > 1 || csLow[dev] == low) return;
            ClearHostRx();
            CloseItem();
            csLow[dev] = low;
            if (dev == 1 && low) m38State = 0;
            if (dev == 0 && !low && M72Count > 0) { Latch(); frameDirty = true; }
        }

        public byte Transmit(byte b)
        {
            uint cr1 = machine.SystemBus.ReadDoubleWord((ulong)Cr1Address);
            int mode = (int)(cr1 & 3);                                    // CPOL bit 1, CPHA bit 0
            bool lsb = (cr1 & 0x80) != 0;
            long hz = Pclk >> (int)(((cr1 >> 3) & 7) + 1);
            bool[] sel = new bool[2];
            string dev = null, cs = null, dev2 = null, cs2 = null;
            for (int d = 0; d < 2; d++)
            {
                bool fitted = d == 0 ? M72Count > 0 : M38Vref > 0;
                sel[d] = fitted && csLow[d];
                if (!sel[d]) continue;
                if (dev == null) { dev = Names[d]; cs = d == 0 ? M72Name : M38Name; }
                else { dev2 = Names[d]; cs2 = d == 0 ? M72Name : M38Name; }
                if (mode == 1 || mode == 2)
                {
                    Warn("spi_mode:" + d, string.Format("[spi_mode] SPI mode {0}: {1} lay mau o canh len SCK, can mode 0 (hoac 3) - khung bi bo qua", mode, Names[d]));
                    sel[d] = false; continue;
                }
                if (lsb)
                {
                    Warn("spi_bit_order:" + d, string.Format("[spi_bit_order] {0} nhan MSB truoc, code dat LSB first - khung bi bo qua", Names[d]));
                    sel[d] = false; continue;
                }
                long max = d == 0 ? 10000000 : McpMaxHz(M38Vref);
                if (hz > max)
                    Warn("spi_speed:" + d, string.Format("[spi_speed] SCK {0} Hz vuot toi da cua {1} ({2} Hz): mach that co the doc/ghi sai", hz, Names[d], max));
            }
            if (dev2 != null)
                Warn("spi_cs_conflict", "[spi_cs_conflict] MAX7219 va MCP3008 cung duoc chon (CS cung thap): tren mach that hai chip tranh duong MISO");
            byte r = 0xFF;
            if (sel[0]) M72Byte(b);
            if (sel[1]) r &= M38Byte(b);
            // một mục log = các byte liên tiếp giữa hai lần đổi CS (cùng mode/tốc độ)
            if (cur != null && (cur.Mode != mode || cur.Hz != hz || cur.Lsb != lsb)) CloseItem();
            if (cur == null)
                cur = new Item { T = (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMilliseconds, Dev = dev, Cs = cs, Dev2 = dev2, Cs2 = cs2, Mode = mode, Hz = hz, Lsb = lsb };
            if (cur.N < 64) { cur.Tx.Append(b.ToString("x2")); cur.Rx.Append(r.ToString("x2")); }
            cur.N++;
            return r;
        }

        public void FinishTransmission() { }

        // Python (vhal_renode.py) gọi mỗi lần drain -------------------------------------------------
        public string TakeFrame()
        {
            if (!frameDirty) return null;
            frameDirty = false;
            var sb = new StringBuilder();
            for (int k = 0; k < M72Count; k++)
            {
                if (k > 0) sb.Append(',');
                sb.Append("{\"rows\":\"");
                for (int r = 0; r < 8; r++) sb.Append(Row(k, r).ToString("x2"));
                sb.Append("\",\"intensity\":").Append(inten[k]).Append('}');
            }
            string s = sb.ToString();
            if (s == lastFrame) return null;
            lastFrame = s;
            return s;
        }

        public string TakeLog(bool closeOpen)
        {
            if (closeOpen) CloseItem();
            if (items.Count == 0 && dropped == 0) return null;
            string s = "\"bus\":\"" + BusName + "\",\"items\":[" + string.Join(",", items) + "],\"dropped\":" + dropped;
            items.Clear(); dropped = 0;
            return s;
        }

        public string TakeWarn()
        {
            if (warns.Count == 0) return null;
            string s = string.Join("\n", warns);
            warns.Clear();
            return s;
        }

        // ------------------------------------------------------------------------------------------
        private void CloseItem()
        {
            if (cur == null) return;
            var it = cur; cur = null;
            long now = (long)machine.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds;
            if (now - winStart >= 1000000) { winStart = now; winItems = 0; }
            if (winItems >= 200 || items.Count >= 64) { dropped++; return; }
            winItems++;
            var sb = new StringBuilder();
            sb.Append("{\"t\":").Append(it.T).Append(",\"dev\":").Append(Q(it.Dev)).Append(",\"cs\":").Append(Q(it.Cs));
            sb.Append(",\"tx\":\"").Append(it.Tx).Append("\",\"rx\":\"").Append(it.Rx).Append("\",\"mode\":").Append(it.Mode);
            sb.Append(",\"hz\":").Append(it.Hz);
            if (it.N > 64) sb.Append(",\"len\":").Append(it.N);
            if (it.Lsb) sb.Append(",\"lsb\":true");
            if (it.Dev2 != null)
                sb.Append(",\"selected\":[{\"dev\":\"").Append(it.Dev).Append("\",\"cs\":\"").Append(it.Cs)
                  .Append("\"},{\"dev\":\"").Append(it.Dev2).Append("\",\"cs\":\"").Append(it.Cs2).Append("\"}]");
            sb.Append('}');
            items.Add(sb.ToString());
        }

        private static string Q(string v) { return string.IsNullOrEmpty(v) ? "null" : "\"" + v + "\""; }

        private void Warn(string key, string text)
        {
            if (warned.Add(key)) warns.Add(text);
        }

        private static long McpMaxHz(int vddMv)                // 3,6 MHz @5 V, 1,35 MHz @2,7 V, nội suy tuyến tính
        {
            if (vddMv >= 5000) return 3600000;
            if (vddMv <= 2700) return 1350000;
            return 1350000 + (long)(vddMv - 2700) * 2250000 / 2300;
        }

        // MAX7219 ------------------------------------------------------------------------------------
        private void M72Byte(byte b)
        {
            for (int bit = 7; bit >= 0; bit--)
            {
                int inb = (b >> bit) & 1;
                for (int k = 0; k < M72Count; k++)
                {
                    int outb = (shift[k] >> 15) & 1;
                    shift[k] = (ushort)((shift[k] << 1) | inb);
                    inb = outb;
                }
            }
        }

        private void Latch()
        {
            for (int k = 0; k < M72Count; k++)
            {
                int addr = (shift[k] >> 8) & 0x0F, v = shift[k] & 0xFF;
                if (addr >= 1 && addr <= 8) digit[k, addr - 1] = (byte)v;
                else if (addr == 0x9) dec[k] = (byte)v;
                else if (addr == 0xA) inten[k] = (byte)(v & 0x0F);
                else if (addr == 0xB) scan[k] = (byte)(v & 0x07);
                else if (addr == 0xC) on[k] = (byte)(v & 1);
                else if (addr == 0xF) test[k] = (byte)(v & 1);
            }
        }

        private static readonly byte[] CodeB = { 0x7E, 0x30, 0x6D, 0x79, 0x33, 0x5B, 0x5F, 0x70, 0x7F, 0x7B, 0x01, 0x4F, 0x37, 0x0E, 0x67, 0x00 };

        private byte Row(int k, int r)
        {
            byte v = digit[k, r];
            if ((dec[k] & (1 << r)) != 0) v = (byte)((v & 0x80) | CodeB[v & 0x0F]);
            if (test[k] != 0) return 0xFF;
            if (on[k] == 0 || r > scan[k]) return 0;
            return v;
        }

        // MCP3008 ------------------------------------------------------------------------------------
        private int Sample()
        {
            int v;
            if (m38Sgl) v = mv[m38Ch & 7];
            else { int p = m38Ch & 6; v = (m38Ch & 1) != 0 ? mv[p + 1] - mv[p] : mv[p] - mv[p + 1]; }
            if (v <= 0 || M38Vref <= 0) return 0;
            long c = ((long)v * 1024 + M38Vref / 2) / M38Vref;
            return (int)(c > 1023 ? 1023 : c);
        }

        private byte M38Byte(byte tx)
        {
            int rx = 0;
            for (int bit = 7; bit >= 0; bit--)
            {
                int inb = (tx >> bit) & 1, outb = 1;            // DOUT Hi-Z trước khi có dữ liệu: đọc 1 (kéo lên)
                switch (m38State)
                {
                    case 0: if (inb != 0) m38State = 1; break;
                    case 1: m38Sgl = inb != 0; m38Ch = 0; m38State = 2; break;
                    case 2: case 3: case 4:
                        m38Ch = (m38Ch << 1) | inb; m38State++;
                        if (m38State == 5) m38Code = Sample();
                        break;
                    case 5: m38State = 6; break;
                    case 6: outb = 0; m38State = 7; m38Nout = 0; break;
                    default:
                        if (m38Nout < 10) outb = (m38Code >> (9 - m38Nout)) & 1;
                        else if (m38Nout < 19) outb = (m38Code >> (m38Nout - 9)) & 1;
                        else outb = 0;
                        m38Nout++;
                        break;
                }
                rx = (rx << 1) | outb;
            }
            return (byte)rx;
        }

        private class Item
        {
            public long T, Hz; public string Dev, Cs, Dev2, Cs2; public int Mode, N; public bool Lsb;
            public StringBuilder Tx = new StringBuilder(), Rx = new StringBuilder();
        }

        private object host;
        private readonly List<System.Reflection.FieldInfo> hostQueues = new List<System.Reflection.FieldInfo>();
        private static readonly string[] Names = { "max7219", "mcp3008" };
        private readonly IMachine machine;
        private ushort[] shift;
        private byte[,] digit;
        private byte[] dec, inten, scan, on, test;
        private bool[] csLow;
        private int[] mv;
        private int m38State, m38Ch, m38Code, m38Nout;
        private bool m38Sgl, frameDirty;
        private string lastFrame;
        private Item cur;
        private List<string> items, warns;
        private HashSet<string> warned;
        private long dropped, winStart, winItems;
    }
}
