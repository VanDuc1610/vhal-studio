# Báo cáo giai đoạn B — bridge/

Ngày 2026-11-19. Thực hiện `coordination/BRIEF_B_CODEX.md`, PROJECT_SPEC mục 9 và ROADMAP giai đoạn B. Chỉ sửa trong `bridge/`.

## Kết quả

**80 passed, 1 warning**, không fail, không skip. Đã compile và chạy **11 ví dụ của cả 5 board** bằng compiler thật; mỗi ví dụ nhận ready trong 3 s, tiếp tục chạy ít nhất 1 s và không có status:error.

Các kiểm tra riêng đều pass:

- NUCLEO-F446RE: gửi BTN0 theo quy ước đang nhấn=1, shim active-low B1/PC13 đảo LED0/PA5; nhả rồi nhấn lại đảo về 0.
- ESP32 Arduino: sketch `.ino` được lưu thành firmware.cpp, build C++, UART `ping\n` trả `pong`.
- Generic: đặt ADC0=4095 trước start, chương trình C đọc ADC ngay dòng sau vhal_init() rồi in UART; kết quả `first=4095`.
- Không có input cache vẫn gửi sync; có cache thì thứ tự stdin là replay trước, sync cuối.
- Lab03: frame OLED đầu tiên đúng ADC replay với handshake mặc định. Restart gom cả OLED/PWM rồi kiểm tra hai điều kiện, không nuốt event do chờ sai thứ tự.
- Lỗi C/C++ trỏ tới firmware.c/firmware.cpp và số dòng; printf được prelude chuyển thành UART, stderr vẫn là raw log.

## File thay đổi

- **Mới `boards.py`**: đọc manifest runtime; tìm profile; liệt kê trực tiếp .c/.cpp/.ino trong examples_dir, theo thứ tự board rồi tên. Không hardcode danh sách board hoặc công thức build.
- **`compiler.py`**: compile_code nhận board (generic mặc định). Copy src và các thư mục source/include cần thiết vào build tạm; build từng source thành object; C dùng CC/c_std, C++ dùng CXX/cxx_std; warnings/include_dirs/defines áp dụng mọi nguồn. Force-include chỉ file người dùng; linker theo lang của profile. CXX lấy VHAL_CXX hoặc suy ra cùng thư mục CC, giữ target/version suffix. PATH cho build và binary gồm thư mục CC/CXX. Log mọi bước được tích lũy; 30 s là ngân sách toàn build. Windows non-generic dùng GCC <8 nhận lỗi hướng dẫn dùng mingw-w64 GCC mới/clang. Giữ staging Unicode và cleanup đã duyệt.
- **`server.py`**: POST run nhận board; mặc định generic; unknown board trả ok:false trước khi stop/compile, giữ firmware hiện tại. GET boards trả đầy đủ mảng profile. GET examples thêm board và dùng manifest. Message running có board và giữ warning.
- **`runner.py`**: sau ready, ghi replay rồi luôn ghi sync trước khi forward ready ra client. Không cho client WS tự gửi sync; đây là thông điệp nội bộ bridge.
- **`README.md`**: hướng dẫn board API, CXX/toolchain, staging/build theo manifest, handshake và printf retarget; bỏ mô tả giới hạn frame đầu của runtime cũ.
- **`tests/conftest.py`**: helper cài manifest vào runtime giả; mock script bỏ qua sync như firmware cũ.
- **`tests/test_compiler.py`**: cập nhật test cho compile object/link, log tích lũy và manifest trong fixture.
- **`tests/test_server.py`, `tests/test_review_r2.py`**: cập nhật fixture/API mới, vẫn giữ các kiểm tra hồi quy vòng 2.
- **`tests/test_e2e_scenario.py`**: sửa restart OLED/PWM không phụ thuộc thứ tự; assert frame đầu đúng sau sync; printf qua prelude thành UART, stderr giữ raw.
- **Mới `tests/test_boards.py`**: lệnh build cho từng profile, C/C++/include/define/force_include/linker/libs, CXX suy ra/override/lỗi, lỗi GCC 6.3, board API/default/unknown, example ordering/extensions/nonrecursive, handshake có/không cache, mọi ví dụ thật và các scenario bắt buộc của brief.
- **Mới `REVIEW_B_REPORT.md`**: báo cáo này. Không sửa báo cáo lịch sử R2, runtime, UI, spec hay script live của điều phối.

## Lệnh chạy từ root vọc_code/

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q --tb=short
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --port 8000
```

Môi trường: CPython 3.14.3 trong bridge/.venv, compiler VHAL_CC của User là MSYS2 UCRT64 GCC 16.2; CXX suy ra g++.exe cùng thư mục. Các ca C++ thật đã build/link/run thành công. Kiểm tra compiler command có cả mock Windows/Linux/macOS; không tuyên bố đã chạy binary native trên Linux/macOS ở lượt này.

## Output pytest thật

```text
........................................................................ [ 90%]
........                                                                 [100%]
============================== warnings summary ===============================
bridge\.venv\Lib\site-packages\fastapi\testclient.py:1
  C:\\Users\\USER\\.gemini\\antigravity-ide\\scratch\\v\u1ecdc_code\\bridge\\.venv\\Lib\\site-packages\\fastapi\\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.\n    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
80 passed, 1 warning in 82.05s (0:01:22)
```

Trước khi thêm bộ test B, 51 test hồi quy cũng pass sau thay đổi compiler/API/handshake (27.52 s). Warning duy nhất đến từ Starlette TestClient khuyến nghị httpx2; giữ dependency httpx theo yêu cầu, không che warning.

## Điểm lệch / giới hạn

- Không có điểm lệch chức năng với brief B/mục 9 được phát hiện.
- Staging runtime vẫn dùng cách đã được điều phối duyệt ở vòng 1, thay vì cwd=root. Đường dẫn Unicode vẫn được kiểm chứng qua build/run thật tại vọc_code.
- API GET boards giữ các khóa build trong profile; mục 9.3 cho phép giữ hoặc bỏ.
- Bảo đảm input ngay sau init dựa trên sync mặc định; nếu người dùng tự đặt VHAL_SYNC_TIMEOUT_MS=0 thì runtime chủ động bỏ chờ như hợp đồng. Các test B dùng cấu hình sync mặc định.
- Chưa thực hiện DoD bằng UI thật hoặc thay đổi `coordination/STATUS.md`; phần đó thuộc lượt tích hợp của điều phối. Không chạy script live cũ 19 ca ở lượt B vì nó cần cập nhật theo schema examples/boards và printf retarget mới.
