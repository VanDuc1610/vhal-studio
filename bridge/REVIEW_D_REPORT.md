# Báo cáo giai đoạn D — bridge

Ngày 2026-11-19. Thực hiện `coordination/BRIEF_D_CODEX.md` và PROJECT_SPEC mục 12.
Chỉ thay đổi trong `bridge/`; không sửa runtime, toolchain, đề/lời giải, UI hoặc script tham chiếu.

## Triển khai

- `emulator.py`: adapter duy nhất tới `c-runtime/emu/api.py`; kiểm tra engine/board/tools,
  build trong thread vào TEMP ASCII, chuyển nguyên lệnh runner và compiler log. Mặc định native.
- `server.py`: Run/Grade nhận `engine`; `/api/boards` thêm metadata emulator/null.
  Lifespan sở hữu pool Renode, giữ stdin mở, đóng pool sau runner khi shutdown.
  Đợi worker chấm hoàn tất trước khi đóng pool, kể cả HTTP handler bị hủy.
  Không có toolchain vẫn chạy server/native. Build không chặn HTTP/event loop.
- `runner.py`: giao thức/replay/temp/sync/stdout/stderr giống native; emulator ready 60 s.
  Native ready 10 s theo mục 12.3 (thay mức 3 s cũ ở review R1).
- `grade.py`: build một lần; mỗi test một runner với `VHAL_CLOCK=virtual`;
  ready/no-output watchdog 60 s, tối đa hai phiên emulator đang hoạt động trong process,
  dùng chung giới hạn với Run. Lỗi hạ tầng stderr xuất hiện trong failure.message.
  CLI `--engine emulator` tự mở/đóng pool. QEMU bị từ chối chấm với đúng thông báo mục 12.6.
- `process_control.py`: đóng stdin → chờ tối đa 5 s → taskkill `/PID … /T /F`
  và kill/wait khi cần. Windows Job Object có kill-on-close, gắn lúc process còn
  suspended rồi resume qua Win32, tránh venv launcher tạo con trước khi được quản lý.
  Lease proxy theo dõi handle Renode mượn từ pool (khác parent) để dọn khi kill wrapper;
  không kill theo tên toàn cục, không đụng phiên không thuộc bridge.
- Pool hỗ trợ cả Proactor và Selector loop (Popen pipe adapter chạy trong thread),
  bao gồm cấu hình Windows/Uvicorn reload không hỗ trợ asyncio subprocess.
- `README.md`: lệnh server/CLI/API, giới hạn đồng thời, pool, shutdown và test.

## Test

Thêm `test_emulator.py` (mock API/runner, độc lập toolchain) và `test_emulator_live.py`
(Uvicorn HTTP/WebSocket thật, skip theo `api.engines()`). Các test native real-root
không liên quan emulator tắt pool bằng `warm_pool=False`, giữ hành vi kiểm tra cũ.
`test_boards.py` cập nhật metadata emulator/null.

Hai mutant generic được cung cấp dùng `vhal.h`, không build được thành STM32 firmware.
Theo lựa chọn rõ ràng của người dùng, **chỉ trong test** áp cùng lỗi lên `solutions/nucleo.c`:
đọc raw LM75 unsigned và điều kiện ngưỡng `>= 30 °C`. Native/Renode nhận cùng mã HAL;
production không viết lại mã học viên. Native lần lượt đạt 7/10 và 9/10.

Lần kiểm tra live riêng trước lượt hồi quy cuối:

```text
3 failed, 7 passed in 258.17s (0:04:18)
```

Đã pass: Renode blink/UART/button, nhiệt độ 31500 → OLED + tone 2000,
QEMU ADC3000 → PWM≈187, compiler error cả hai engine, QEMU grade rejection,
10 Run/Stop xen kẽ Renode/QEMU. Mọi runner trong vòng lặp thoát 0;
shutdown: `new orphan processes={}`. Log: `pytest-d-live-isolated.txt`.

Đo bằng `perf_counter`, build không gộp thời gian chờ ready:

| Engine | Build | Ready sau HTTP Run |
|---|---:|---:|
| Renode F446RE, pool sẵn | 1.108–1.380 s | 0.363–0.483 s |
| Renode F446RE, pool đang bù | 1.349 s | 5.976 s |
| QEMU ESP-IDF | 13.637–14.408 s | 0.774–0.853 s |

43 test runner/emulator/review R2 pass; sau chỉnh Job Object, 8 test emulator
pass, gồm kiểm tra PID Python thực tế sau venv launcher và owner `os._exit`.
Sau bổ sung kiểm tra shutdown giữa lúc chấm/HTTP cancellation: **9 passed, 1 warning
in 3.71s**; xác nhận thứ tự worker kết thúc rồi mới đóng pool.
Warning còn lại là Starlette/httpx deprecation từ dependency đã có.

## Phần chưa đạt: Renode khi chấm

Ba acceptance test chấm Renode hiện thất bại do runner thoát mã 2 và stderr:

```text
[vhal-renode] [WinError 10054] An existing connection was forcibly closed by the remote host
```

Điểm không ổn định qua nhiều lượt: lời giải 8/10, 5/10, lần live riêng 2/10;
mutant unsigned 5/10 thay vì native 7/10, mutant threshold 4/10 thay vì native 9/10.
Có ca lỗi trước ready, có ca lỗi trong bước đo chu kỳ LED hoặc hold theo ms.
Không hạ tiêu chí/skip/xfailed các test này để tạo báo cáo pass giả.

Đã thử jobs=1, không dùng pool, và trì hoãn toàn bộ cleanup tới cuối bài:
lỗi reset vẫn xuất hiện (`isolate-d.txt`, `emu-debug.txt`). Một probe lạnh trực tiếp
gửi sync rồi run mỗi 1 ms tới 3500 ms từng thành công (`renode-steps-probe.txt`),
nên chưa khẳng định nguyên nhân nằm ở runtime, Renode hay môi trường.
Không có bằng chứng đủ để quy lỗi cho EDR; brief chỉ ghi nhận máy có ReasonLabs.

`python -m bridge.tests.probe_renode_protocol --repeat 3 --until 4500` cung cấp
probe trực tiếp: public API build, Popen/stdin/stdout, không dùng Runner, grader,
pool, lease proxy hoặc Job Object của bridge. Dùng để khoanh vùng với chủ sở hữu runtime.

Lượt hồi quy native trước đó: 217 passed, 1 failed trong 716.97 s. Ca fail là
CLI native timeout 60 s dù report JSON đã được ghi đủ 10/10; chạy lại riêng cùng
test và nhóm emulator: 8 passed trong 16.15 s. Không sửa timeout test để che lỗi.

## Lượt toàn bộ

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q -s --tb=short --basetemp=bridge/.test-tmp-d-complete -o cache_dir=.pytest_cache-d-complete
```

```text
3 failed, 227 passed, 1 warning in 586.55s (0:09:46)
```

Log đầy đủ: `pytest-d-complete.txt`. Ba fail chỉ là:

- `test_grade_lab05_renode_full_score`: Renode 4/10, reset monitor ở t=190/438 ms
  và trước ready; native cùng lời giải 10/10.
- `test_grade_lab05_hal_mutants_match_native[unsigned_temp]`: native 7/10,
  Renode 2/10, khác mask test do lỗi hạ tầng.
- `test_grade_lab05_hal_mutants_match_native[threshold_ge]`: native 9/10,
  Renode 2/10, khác mask test do lỗi hạ tầng.

Toàn bộ regression native pass, gồm 25 lời giải trên 5 board và đối chiếu
`check_labs.py` từng test. Ca CLI timeout ở lượt trước không tái hiện.
Live Run, 10 Stop và shutdown tiếp tục pass; `new orphan processes={}`.
Sau lúc suite đã bắt đầu, bổ sung một test shutdown/cancel worker và kiểm chứng lại
toàn bộ `test_emulator.py`: 9 passed (kết quả riêng ở trên).

## Đối chiếu khoanh vùng sau hồi quy

- Không pool, không Runner/grader/Job Object: 3/3 probe lạnh trực tiếp đạt
  4500/4500 ms, exit 0, stderr rỗng (52.474 / 55.982 / 59.609 s).
  Log: `renode-protocol-probe.txt`.
- Probe lạnh **có** Job Object của bridge: 4500/4500 ms, exit 0, stderr rỗng,
  63.605 s (`renode-guarded-probe.txt`).
- `grade_code(..., engine="emulator", jobs=1, pool_port=None)` chạy riêng,
  không pool nào khác: **10/10**, cả năm test pass; t_end 3500/1/506/405/1000 ms.
  Log: `renode-cold-sequential.txt`.
- Cùng phép chấm lạnh nhưng jobs=2: **6/10**, hai runner lỗi reset trước ready.
- Pool hâm nóng 40 s, jobs=1: **5/10**, reset trong period, buzzer và hold.
  Hai phép so cuối chạy liên tiếp, không có pool/server khác; log `renode-factors.txt`.

Các kết quả này khoanh vùng ảnh hưởng chạy đồng thời/pool; chưa xác định chính xác
cơ chế reset. Không đổi mặc định pool/tiêu chí hoặc tự retry để che lỗi.
Chế độ chấm lạnh tuần tự chứng minh interpreter và mã HAL có thể khớp native,
nhưng acceptance cho API dùng pool chưa đạt. Cần phối hợp chủ sở hữu runtime/Renode
để sửa nguyên nhân, theo ranh giới chỉ sửa `bridge/` trong brief.

**Đã tái hiện ngoài vòng đời bridge:**

```powershell
.\bridge\.venv\Scripts\python.exe -m bridge.tests.probe_renode_protocol --jobs 2 --repeat 2 --until 4500
```

Probe trực tiếp mặc định không dùng grader/Runner/pool/lease proxy/Job Object.
Một runner bị EOF tại t=1 ms, exit 2 sau 14.102 s, stderr chính xác là lỗi
`[vhal-renode] [WinError 10054] ...` ở trên (`renode-parallel-probe.txt`).
Như vậy lỗi không đòi hỏi các lớp quản lý/chấm của bridge để tái hiện;
cần kiểm tra runtime runner, Renode và môi trường khi có nhiều instance.
Runner còn lại trong cùng probe hoàn thành 4500 ms, exit 0, stderr rỗng
sau 74.584 s. Probe kết thúc exit 1 đúng vì có một runner lỗi.
