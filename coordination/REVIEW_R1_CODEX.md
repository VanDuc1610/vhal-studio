# Review vòng 1 — `bridge/` (Codex)

Người review: Claude (điều phối). Kiểm bằng: đọc code, chạy `pytest bridge/tests` (21/21 pass), và một script live gồm 19 kịch bản chạy trên server thật (`uvicorn bridge.server:app`). Kết quả live: 14/19 pass.

## Điểm tốt (giữ nguyên)
- Cách compile **copy `src/` + `include/` vào thư mục tạm rồi dùng đường dẫn tương đối** tốt hơn đề xuất ở 8.6 (không phụ thuộc cwd). Chấp nhận thay đổi này.
- Stop/Run 10 lần không còn `firmware.exe` mồ côi. Tắt server cũng không để lại process.
- Khi firmware xả output liên tục (flood), server vẫn phản hồi: `GET` mất 0.00 s, `stop` mất 1.37 s.
- Lỗi compile trả log có số dòng. Status khi kết nối WS hoạt động đúng. 3 bài lab chạy đúng với nút, ADC và UART.

## Cần sửa — theo thứ tự ưu tiên

### Cao
1. **8.3 Replay input chưa có.** Đặt `adc ch0=4095` trước khi Run, thì firmware mới vẫn đọc 0 (kịch bản live fail). UI đang tự gửi lại ADC khi nhận `ready` nên che được lỗi này, nhưng client headless và trạng thái nút vẫn sai. Cần: cache `btn[4]`, `adc[2]` trong `server`/`Runner` (cập nhật cả khi chưa có firmware), và ghi lại xuống stdin ngay khi thấy event `ready`.
2. **8.4 `printf`/stderr bị nuốt.** Firmware gọi `printf("hello printf\n")` và `fprintf(stderr, ...)` thì UI không nhận được gì. Với sinh viên, `printf` là thứ đầu tiên họ dùng để debug. Cần: dòng stdout không parse được thành JSON object thì gửi `{"type":"uart_tx","text":line+"\n","ts":null,"raw":true}`. Stderr đọc theo dòng và gửi tương tự (vẫn giữ 8 KiB cuối để báo exit code).
3. **8.5 Không có timeout chờ `ready`.** Firmware quên gọi `vhal_init()` (lỗi rất hay gặp) thì hiện `running` mãi mà không có gì xảy ra. Cần: không thấy `ready` trong 3 s thì kill và gửi `status:error` với message gợi ý "Firmware chưa gọi vhal_init()?".

### Trung bình
4. **Warning compile không tới tay người dùng.** `CompiledProgram.stderr` đã có warning, nhưng `/api/run` luôn trả `"Firmware running."`. Cần: nối warning vào `message`.
5. **Client chậm bị bỏ "im lặng".** `broadcast` gọi `clients.discard(client)` nhưng không đóng socket. Tab đó vẫn tưởng mình còn kết nối, đứng hình mãi và không bao giờ reconnect (live: `close_code=None`). Cần: đóng socket (VD `code=1013`) khi loại client.
6. **Chống ngập (8.7) chưa có.** Firmware in liên tục đẩy khoảng **37.000 event/giây** tới mỗi browser, đủ làm treo tab. Đề xuất: mỗi client một hàng đợi có giới hạn. `oled` chỉ giữ khung mới nhất. `uart_tx` liên tiếp gộp lại theo cửa sổ ~30 ms (nối `text`). Không bao giờ bỏ `status`/`ready`.
7. **Không validate input từ WS (8.4).** Hiện mọi JSON object đều được ghi xuống stdin. Cần: chỉ cho qua `btn`/`adc`/`uart_rx` đúng kiểu và phạm vi, `text` ≤ 2048 ký tự.

### Thấp
8. Thêm `bridge/tests/test_e2e_scenario.py` chạy **3 bài lab thật** theo các số liệu trong `BRIEF_CODEX.md` (01 nút→LED0; 03 ADC→thanh OLED tại pixel (40,42)/(100,42); 03 UART `status`; 03 PWM; replay). Bản test hiện tại dùng firmware tự viết nên không bắt được lỗi hồi quy của các bài lab.
9. **(Người dùng đã duyệt)** Cho phép chọn compiler qua biến môi trường `VHAL_CC`. Biến này **đã được đặt** ở mức User: `VHAL_CC=C:\msys64\ucrt64\bin\gcc.exe` (GCC 16.2 64-bit, đã kiểm tra là chạy đúng với path Unicode). Nếu không đặt thì dùng `gcc` rồi tới `clang` như hiện tại. Lưu ý: compiler đó cần `C:\msys64\ucrt64\bin` trong PATH của tiến trình con để tìm DLL, nên hãy thêm thư mục chứa `VHAL_CC` vào `env["PATH"]` khi gọi `subprocess.run`. clang 22 cũng đã có tại `C:\msys64\ucrt64\bin\clang.exe`.
10. Dọn dẹp:
    - README còn nhắc `SPEC.md`, cần đổi thành `PROJECT_SPEC.md`.
    - Ghi phiên bản tối thiểu vào `requirements.txt`. Môi trường đã test: fastapi 0.164, uvicorn 0.54, pydantic 2.14, starlette 1.10, httpx 0.28, pytest 9.2.
    - Thư mục `.venv-bridge/` (dựng trên Python MSYS2, có `include-system-site-packages = true`) bị hỏng và bỏ dở; cần xóa.
    - Test không được để lại thư mục ở gốc repo (`.bridge-test-tmp-win/`, `.pytest_cache_bridge_win/`). Dùng `tmp_path` mặc định, hoặc thêm `.gitignore`.

## Tiêu chí đóng vòng 2
- `pytest bridge/tests` pass, có thêm test cho các mục 1–7.
- Điều phối chạy lại script live và đạt 19/19.
