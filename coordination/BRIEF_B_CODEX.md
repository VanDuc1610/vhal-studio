# Brief giai đoạn B cho Codex — `bridge/`

Đọc `PROJECT_SPEC.md` **mục 9** (hợp đồng mới) và `c-runtime/boards/boards.json`. Chỉ sửa trong `bridge/`. Mục tiêu tổng thể: `coordination/ROADMAP.md`.

## Việc cần làm
1. **Build theo `boards.json` (9.2).**
   - Bỏ cách hardcode `firmware.c` + `vhal.c`.
   - Đọc profile → copy `c-runtime/` cần thiết vào thư mục build tạm (giữ cách staging đã duyệt) → biên dịch từng nguồn thành `.o` → link.
   - Hỗ trợ `lang=cpp`: `CXX` lấy từ `VHAL_CXX`, nếu không có thì suy ra từ `CC` (`gcc.exe`→`g++.exe`, `clang`→`clang++`, cùng thư mục).
   - `-include` chỉ áp dụng cho file người dùng.
   - Trả về log warning/error như cũ. Số dòng lỗi phải trỏ đúng vào file người dùng, tức `firmware.c` / `firmware.cpp`.
2. **API (9.3).**
   - `POST /api/run` nhận `board`.
   - Thêm `GET /api/boards`.
   - `GET /api/examples` thêm trường `board` và quét `examples_dir` của từng board, gồm `*.c`, `*.cpp`, `*.ino`.
   - Ví dụ `generic` vẫn nằm trực tiếp trong `c-runtime/examples/*.c`, nên không làm hỏng chức năng hiện có.
3. **Handshake (9.4).** Sau `ready` thì gửi replay, rồi **luôn** gửi `{"type":"sync"}`.
4. **Status khi chạy** nên ghi rõ board, VD `message: "Firmware running (nucleo_f446re)."` (không bắt buộc).

5. **Sửa `tests/test_e2e_scenario.py::test_lab03_...` (đang fail, đã được điều phối xác minh).**
   - Ví dụ 03 chỉ gửi khung OLED khi hình thay đổi. Sau khi khởi động lại, test chờ `pwm 255` *trước* rồi mới chờ khung OLED, nên đã nuốt mất khung OLED đầu tiên.
   - Trước đây test pass được là nhờ race: khung đầu tiên vẽ với ADC = 0 nên sau đó còn khung khác để bắt. Có `sync` thì thứ tự thật là `ready → oled(đúng) → pwm(255)`, và không còn khung nào sau đó.
   - Cách sửa: gom sự kiện rồi kiểm tra cả hai điều kiện, không phụ thuộc thứ tự.
   - Có thể tái hiện ngay hôm nay: chạy test với `VHAL_SYNC_TIMEOUT_MS=0` thì pass, mặc định thì fail.

## Tham chiếu sẵn có (Claude đã làm xong `c-runtime` phần B)
- `c-runtime/tests/check_boards.py`: **công thức build tham chiếu** (hàm `build()`) và cách chạy firmware có replay + `sync` (lớp `Fw`). Hiện 26/26 pass trên GCC 16, clang 22 và POSIX gcc.
- Toolchain: các board STM32/ESP32 cần mingw-w64 (`VHAL_CC`) hoặc clang. MinGW.org GCC 6.3 không link được hàm weak khi được gọi từ file khác (`HAL_TIM_MspPostInit`). Nếu không có `VHAL_CC` mà chỉ có GCC 6.3, nên báo lỗi rõ ràng cho các board này.

## Lưu ý
- Các thư mục `c-runtime/boards/stm32f4/…`, `boards/esp32/…` và ví dụ của 4 board mới **đã có sẵn**.
- Cần `g++`: MSYS2 có `C:\msys64\ucrt64\bin\g++.exe`, cùng thư mục với `VHAL_CC` đã đặt.

## Test bắt buộc
- Unit: dựng lệnh build cho từng board từ `boards.json` (mock `subprocess`): cờ C/C++ đúng, `-include` chỉ có ở file người dùng, linker là `CXX` khi `lang=cpp`.
- Real (có compiler):
  - Build và chạy **mọi** ví dụ của mọi board: nhận `ready` trong 3 s và không có `status:error` trong 1 s.
  - `nucleo_f446re` nhấn BTN0 (B1, active-low): ví dụ 01 phải đảo LED0 (PA5).
  - `esp32_arduino` gửi `uart_rx "ping\n"`: ví dụ 01 phải trả lời có chứa `pong`.
- `sync`: firmware đặt sẵn ADC0 = 4095 trước khi Run, và **dòng đầu tiên sau `vhal_init()`** đọc ADC phải ra 4095. Viết một chương trình C nhỏ in giá trị đó ra UART để kiểm.

## Báo cáo
Như vòng trước: file thay đổi, output pytest thật, điểm lệch so với spec. Ghi vào `bridge/REVIEW_B_REPORT.md`.
