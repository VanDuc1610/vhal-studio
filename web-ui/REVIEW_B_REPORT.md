# Báo cáo Giai đoạn B — `web-ui/`

## 1. File đã thay đổi / tạo mới (chỉ trong `web-ui/`)
- `web-ui/index.html`:
  - Thêm bộ chọn board `#board-selector-wrap` (`#board-select`) đặt cạnh bộ chọn Lab (`#example-select`), mặc định `hidden` cho đến khi `GET /api/boards` trả về dữ liệu hợp lệ.
  - Thêm nhãn ngôn ngữ `#editor-lang-badge` (`C` / `C++`) và gợi ý theo board `#board-hint` ở thanh footer editor.
  - Gắn ID `#pcb-board-title`, `#pcb-board-sub` cho tiêu đề trên board PCB và `#serial-uart-info` cho dòng phụ Serial Monitor.
- `web-ui/styles.css`:
  - Thêm style cho `.toolbar-group`, `.select-board`, `.lang-badge` (`.is-cpp`), `.board-hint`.
  - Hỗ trợ hiển thị nhãn dài trên PCB mà không vỡ layout hoặc tràn ngang ở 420px: `.led-pin-label` giới hạn tối đa 2 dòng + `overflow-wrap: anywhere`, `.tactile-cap` và `.adc-name` dùng `text-overflow: ellipsis` kèm tooltip `title`, `.pcb-silkscreen-header` chừa lề `padding: 2px 18px 0` tránh đè lỗ bắt vít góc trên.
- `web-ui/board.js`:
  - Thêm `VirtualBoard.applyProfile(profile)` để cập nhật tên board, dòng phụ family/ngôn ngữ, thông tin OLED, 8 nhãn LED (`leds[0..7].label`), 4 nhãn nút nhấn (`buttons[0..3].label` + tooltip active-low nếu có), và 2 nhãn ADC (`adc[0..1].label`) kèm `title` tooltip đầy đủ; khôi phục về nhãn `generic` mặc định nếu `profile` là `null`.
- `web-ui/app.js`:
  - Gọi `GET /api/boards` song song với `GET /api/examples`. Nếu `GET /api/boards` lỗi/404 (bridge cũ), ẩn bộ chọn board và giữ nguyên hành vi vòng 2.
  - Lưu/đọc board đã chọn qua `localStorage` (`vhal_selected_board`, bọc `try/catch`), mặc định `generic`.
  - Lọc danh sách ví dụ theo `ex.board === selectedBoardId`; khi đổi board, hỏi xác nhận nếu editor đã bị sửa (`isEditorDirty`) và nạp bài ví dụ đầu tiên của board mới.
  - `POST /api/run` gửi `{"code", "board"}` khi backend hỗ trợ `/api/boards` (và chỉ gửi `{"code"}` với bridge cũ).
  - Cập nhật nhãn ngôn ngữ `C` / `C++` (`lang === "cpp"`), dòng phụ UART (`profile.uart`), và gợi ý theo board (`stm32f4`, `esp32_arduino`, `esp32_idf`).
  - Giữ nguyên Demo Mode (`?mock=1` / nút Demo Mode) như vòng 2.
- `web-ui/REVIEW_B_REPORT.md`: file báo cáo này.

## 2. Cách đã test & Kết quả thực tế
Thực hiện kiểm tra sau lần sửa cuối cùng:
1. Kiểm tra cú pháp JavaScript:
   - Lệnh: `node --check web-ui/board.js; node --check web-ui/app.js`
   - Kết quả: thoát với mã `0`, không có lỗi cú pháp.
2. Kiểm thử tự động end-to-end với `bridge.server:app` thật + giả lập bridge cũ + Chrome Headless qua CDP (`test_phase_b_ui.py`):
   - **16/16 pass**, không có lỗi JS console/runtime:
     - Hiển thị đủ 5 board từ `GET /api/boards`, mặc định `generic`.
     - Chuyển qua lại cả 5 board (`generic`, `nucleo_f446re`, `nucleo_f411re`, `esp32_arduino`, `esp32_idf`): cập nhật đúng toàn bộ nhãn LED/Button/ADC/tiêu đề board/UART, lọc đúng danh sách bài lab, đổi đúng badge `C` / `C++` và gợi ý board.
     - Bấm **Build & Run** thật trên `nucleo_f446re` (C HAL) và `esp32_arduino` (C++): `POST /api/run` gửi kèm `board`, firmware biên dịch và chạy tới trạng thái `running`, nhận log UART từ firmware.
     - Kiểm tra `localStorage` giữ đúng board đã chọn sau khi reload trang.
     - Kiểm tra `1366×768` trên `nucleo_f446re`: OLED và 8 LED nằm gọn trong viewport, không tràn ngang.
     - Kiểm tra `420×900` trên 2 board có nhãn dài nhất (`nucleo_f446re` với `PA0 · A0 · ADC1_IN0`, `NUCLEO-F446RE (STM32F446RE, 180 MHz)` và `esp32_arduino` với `GPIO2 · LED_BUILTIN`): `scrollWidth <= innerWidth` (405 ≤ 420), ảnh chụp xác nhận không tràn ngang và không đè lỗ vít PCB.
     - Kiểm tra hủy hộp thoại xác nhận khi editor đã sửa: giữ nguyên board đang chọn.
     - Kiểm tra tương thích ngược với bridge cũ (`GET /api/boards` trả `404`, `/api/examples` không có trường `board`): ẩn bộ chọn board và hiển thị bình thường như vòng 2.

*(Ghi chú thêm: trước bước tinh chỉnh 1 dòng padding CSS cho tiêu đề PCB, đã chạy `coordination/ui_check.py`: 14/15 pass; mục duy nhất không đạt là test `printf` cũ do giai đoạn B `vhal_prelude.h` đã chuyển hướng `printf` sang JSON `uart_tx` chuẩn thay vì `raw: true`.)*

## 3. Điểm lệch so với spec
- Không có điểm lệch so với `PROJECT_SPEC.md` mục 9 và `coordination/BRIEF_B_GEMINI.md`.
- Lưu ý cấu trúc file: logic hiển thị board ảo được tách tại `web-ui/board.js` (từ vòng 1/2) và nạp trước `web-ui/app.js` trong `web-ui/index.html`, không dùng bước build Node/bundler.
