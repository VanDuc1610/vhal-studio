# Brief cho Codex — module `bridge/`

Bạn phụ trách `bridge/` của dự án **Virtual Peripheral Sandbox cho Embedded C**. Đọc `PROJECT_SPEC.md` ở gốc `vọc_code/` trước, **đặc biệt mục 8** (quy ước tích hợp bắt buộc). Chỉ sửa trong `bridge/`.

## Hiện trạng
- `c-runtime/` đã xong và đã test: `vhal.c` chạy qua pipe thật trên Windows, xuất JSON Lines đúng mục 5, kết thúc `\n` thuần.
- `web-ui/` đang được Gemini làm song song. Server phải chạy được kể cả khi `web-ui/` chưa có.

## File cần tạo
`bridge/__init__.py`, `requirements.txt`, `compiler.py`, `runner.py`, `server.py`, `tests/conftest.py`, `tests/test_compiler.py`, `tests/test_runner.py`, `tests/test_e2e_scenario.py`.

## Những điểm dễ sai (đã kiểm chứng trên máy dev)
1. **Unicode path:** GCC trên máy là MinGW.org 6.3 và **lỗi khi gặp đường dẫn tuyệt đối chứa `ọ`**. Bắt buộc: `cwd=<gốc vọc_code>`, `vhal.c` và `-I` dạng tương đối, `main.c` + `fw.exe` nằm trong `tempfile.mkdtemp()` (ASCII). Xem 8.6.
2. **Python:** global site-packages đang hỏng, nên phải tạo `bridge/.venv`. Python là 3.14, nên chọn phiên bản thư viện tương thích (8.8).
3. **Windows asyncio subprocess:** không dùng `--reload`. Có sẵn đường lui `Popen` + thread nếu gặp `NotImplementedError` (8.7).
4. **Replay input khi `ready`** (8.3) và **bọc dòng không phải JSON / stderr** thành `uart_tx` `raw:true` (8.4).
5. Firmware chỉ phát `gpio`/`pwm`/`oled` **khi giá trị đổi** (8.1). Test phải chờ sự kiện, đừng đếm số lần ghi.

## Gợi ý interface (tự do chỉnh, miễn đúng spec)
```python
# compiler.py
@dataclass
class CompileResult: ok: bool; exe_path: Path | None; log: str; build_dir: Path | None
def find_compiler() -> str | None            # gcc rồi clang, qua shutil.which
def compile_firmware(code: str, project_root: Path, timeout: float = 30) -> CompileResult

# runner.py
class FirmwareRunner:
    async def start(self, exe: Path, on_event: Callable[[dict], Awaitable[None]]) -> None  # chờ ready ≤3s
    async def send(self, msg: dict) -> None          # validate + cache (8.3/8.4)
    async def stop(self) -> None                     # idempotent
    @property
    def running(self) -> bool
```

## Yêu cầu test (pytest, chạy từ gốc: `bridge/.venv/Scripts/python -m pytest bridge/tests`)
- Không có gcc/clang → `pytest.skip`, không fail.
- `conftest.py` thêm gốc dự án vào `sys.path` và cung cấp fixture compile sẵn các bài lab.

**test_compiler.py:** compile cả 3 example thành công; code lỗi cú pháp trả `ok=False` kèm log có số dòng; code có warning vẫn `ok=True`, log chứa warning; path dự án chứa `ọ` vẫn chạy được (chính môi trường hiện tại).

**test_runner.py:** start → nhận `ready` đầu tiên với `ts==0`; stop thì process chết hẳn (`returncode` khác None), gọi stop 2 lần không lỗi; dòng rác từ phía test gửi vào không làm firmware chết; dòng `printf` không phải JSON bị bọc thành `uart_tx raw:true` (dùng một chương trình C nhỏ viết ngay trong test).

**test_e2e_scenario.py** (headless). Số liệu dưới đây lấy từ code các bài lab:
- **01_blink_button:** lúc boot phát `gpio pin0 val0`. Gửi `btn id0 state1`, **giữ ≥ 100 ms** (debounce 30 ms, poll 5 ms) thì nhận `gpio pin0 val1`. Nhả rồi nhấn lại thì nhận `val0`. LED1 (pin 1) đảo trạng thái mỗi 500 ms.
- **03_oled_adc_uart:** thanh progress có khung tại `x=4..123, y=38..47`. Phần tô là `x = 6 .. 6+fill-1`, `y = 40..45`, với `fill = adc*116//4095`.
  - Gửi `adc ch0 4095` thì trong ≤ 500 ms có khung `oled` với pixel `(100,42)` **bật**.
  - Gửi `adc ch0 2048` thì `(40,42)` bật, `(100,42)` tắt.
  - Giải mã pixel: `(int(data[2*i:2*i+2],16) >> (7-(x&7))) & 1` với `i = y*16 + (x>>3)`.
- **03 UART:** gửi `uart_rx "status\n"` thì nối các `uart_tx.text` lại phải chứa `ADC0=`. Gửi `"bogus\n"` thì chứa `ERR unknown command 'bogus'`.
- **03 PWM:** gửi `adc ch1 4095` thì nhận `pwm pin0 duty255`.
- **Replay (8.3):** đặt `adc ch0 4095` khi firmware **chưa chạy**, rồi start 03, thì khung OLED đầu tiên sau `ready` có `(100,42)` bật.

## Báo cáo khi xong
Danh sách file, lệnh chạy, output `pytest` thật (dán nguyên), và mọi điểm lệch so với spec. Nếu thấy lỗi ở `c-runtime/` thì mô tả lại (input, output mong đợi, output thực tế) và **không tự sửa**.
