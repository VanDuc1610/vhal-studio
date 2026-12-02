# Báo cáo vòng 2 — bridge/

Ngày 2026-11-19. Đã đọc REVIEW_R1_CODEX.md, BRIEF_CODEX.md và PROJECT_SPEC.md.
Chỉ sửa source trong `bridge/`, không sửa runtime, UI, spec hoặc script live điều phối.

## Kết quả

- Pytest: **51 passed, 1 warning**, không skip, có C thật bằng VHAL_CC của User.
- Script live giữ nguyên: **17/19 passed**. Chưa đánh dấu đóng vòng 2: hai assertion cần điều phối xem xét bên dưới.
- Flood: GET 0.01 s, stop 0.01 s; sau 10 lần run/stop và khi script kết thúc: 0 firmware.exe.
- Venv CPython 3.14.3 riêng tại `bridge/.venv`, include-system-site-packages=false.

## File sửa/thêm

- `compiler.py`: VHAL_CC, fallback gcc/clang khi biến chưa đặt, PATH chứa thư mục compiler cho cả build và firmware. Giữ staging runtime/đường dẫn tương đối đã được duyệt.
- `runner.py`: validate strict, cache bốn nút/hai ADC trước run và khi compile/startup; replay giá trị khác 0 khi ready, không replay UART. Bọc raw stdout/stderr, giữ tail stderr 8 KiB, bỏ dòng vượt 1 MiB và tiếp tục đọc. Watchdog ready 3 s, kill/wait và error gợi ý vhal_init(). Stop đóng stdin, terminate, đợi 1 s rồi kill/wait. Fallback Popen/thread khi asyncio subprocess không hỗ trợ.
- `clients.py` (mới): queue riêng 256 event/client, cửa sổ 30 ms, batch tối đa 64; coalesce OLED/GPIO/PWM, gộp UART liên tiếp và giữ 8192 ký tự mới nhất/batch. Giữ status/ready; control overflow hoặc send lỗi/timeout 2 s thì đóng 1013. Không chặn runner/client khác.
- `server.py`: tích hợp queue, warning trong HTTP message/status running, dọn socket/writer task khi disconnect/shutdown và shield cleanup khỏi AnyIO cancellation.
- `requirements.txt`: minimum versions và pydantic theo 8.8.
- `README.md`: PROJECT_SPEC.md, hướng dẫn bridge/.venv, VHAL_CC, server/test và các giới hạn.
- `pytest.ini`, `.gitignore` (mới): cache/tmp/venv trong bridge, được ignore.
- `tests/conftest.py`: fixture compile cả ba lab, cleanup binary.
- `tests/test_compiler.py`, `tests/test_server.py`, `tests/test_headless.py`: cập nhật assertion, VHAL_CC/PATH, skip khi thiếu compiler/runtime.
- `tests/test_review_r2.py` (mới): review 1–7; replay/startup/latest cache, validation, raw log/oversized line, timeout, fallback, warning, bounded queue/coalescing/control events và slow socket đóng 1013.
- `tests/test_e2e_scenario.py` (mới): nguyên ba lab: 01 debounce/toggle/heartbeat/replay nút; 02 RED→GREEN→YELLOW và pedestrian/minimum GREEN; 03 pixel (40,42)/(100,42), ADC/PWM duty255, UART status/bogus, replay sau restart; warning/error có số dòng và printf C thật.
- `pytest-r2.txt`, `live-review-r2.txt`: output thật. Báo cáo này: `REVIEW_R2_REPORT.md`.

`.venv-bridge/`, `.bridge-test-tmp-win/`, `.pytest_cache_bridge_win/` đã không còn khi kiểm tra (điều phối đã dọn theo STATUS.md). Không xóa thêm thư mục root. Cache/tmp mới nằm trong bridge; không dùng `.pytest_cache/` cũ ở root.

## Lệnh từ root vọc_code/

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q --tb=short
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --port 8000
# Script live tự chạy Uvicorn trên 8765:
.\bridge\.venv\Scripts\python.exe coordination/live_review.py (Get-Location).Path
```

## Output pytest nguyên văn

```text
...................................................                      [100%]
============================== warnings summary ===============================
bridge\.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\\Users\\USER\\.gemini\\antigravity-ide\\scratch\\v\u1ecdc_code\\bridge\\.venv\\Lib\\site-packages\\fastapi\\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.\n    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
51 passed, 1 warning in 25.70s
```

Warning duy nhất từ Starlette 1.10 khuyến nghị TestClient dùng httpx2. Không che warning hoặc đổi dependency httpx đã yêu cầu.

## Hai assertion live còn fail

### Replay và khung OLED đầu tiên

Input: ADC ch0=4095 trước Run 03. Live script mong **khung đầu tiên** sau ready có pixel (100,42)=1. Thực tế frame đầu có thể là 0, frame refresh sau thành 1. Test C thật mới yêu cầu hội tụ trong 500 ms và pass.

`vhal_init()` emit ready rồi mới start_reader(); main 03 gọi render ngay sau vhal_init(). Không có ACK để đồng bộ bridge ghi replay với thread C tiêu thụ input. Bridge replay ngay khi nhận ready, trước khi forward ready ra browser, nhưng không thể bảo đảm main C đọc đúng ngay ở render đầu.

Không sửa C hoặc giấu frame đầu để làm assertion pass. Đề nghị điều phối cho live test chờ pixel đúng ≤500 ms như tiêu chí ADC trong brief. Nếu bắt buộc frame đầu, cần thiết kế handshake/ACK startup trong hợp đồng/runtime. Đây là giới hạn đồng bộ; cache/replay đã có và được kiểm thử.

### Client chưa đọc 4 giây phải đã đóng

Live script cho client max_queue=1 không đọc 4 s, rồi yêu cầu close_code!=None. Thực tế close_code=None; client khỏe thu được 152 event khi đọc (bao gồm backlog 4 s trước đó).

UART đã gộp theo cửa sổ 30 ms, nên transport có thể vẫn nhận dữ liệu vào buffer. Chưa có send timeout/lỗi/control overflow thì bridge chưa loại client. Client chưa đọc trong thời gian cố định không đồng nghĩa send thất bại. Close frame cũng có thể nằm sau data frames chưa đọc nên remote close_code chưa phản ánh ngay close của server.

Send timeout đóng 1013 đã có test độc lập `test_slow_socket_is_closed_1013_without_stalling_healthy_socket`. Đề nghị điều phối mô phỏng transport send bị block/throttle thật và kiểm tra close sau timeout. Không ép mọi client chưa đọc 4 s phải đóng khi transport vẫn writable. Muốn phát hiện browser không xử lý dù transport còn nhận cần ACK ứng dụng và phối hợp UI/hợp đồng.

## Điểm cần biết so với spec

- Staging runtime giữ ngoại lệ đã duyệt ở vòng 1.
- Frame đầu chưa bảo đảm C đã tiêu thụ replay; mô tả ở trên.
- Khi flood, dữ liệu được coalesce/evict và UART giữ phần đuôi của batch; không chuyển từng event UART nguyên vẹn dưới tải cao. Control events không bị âm thầm bỏ.
- POST run trả sau spawn/running; thiếu ready thì WS báo error sau 3 s. Schema API giữ nguyên.
- Không sửa module khác/script live. Chưa thể báo 19/19 hoặc đóng vòng 2 theo tiêu chí hiện tại.
