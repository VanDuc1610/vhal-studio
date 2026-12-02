# Báo cáo Giai đoạn D — `web-ui/`

## 1. File đã thay đổi / tạo mới (chỉ trong `web-ui/`)
- `web-ui/index.html`:
  - Thêm công tắc chế độ `#engine-toggle-wrap` (**"Mô phỏng nhanh"** `#btn-engine-native` / **"Firmware thật"** `#btn-engine-emulator`, mặc định `hidden`) đặt ngay cạnh nút **Build & Run**.
  - Thêm nhãn emulator `#pcb-emu-badge` (`Renode` / `QEMU`, mặc định `hidden`) cạnh đèn `PWR 3V3` trên header của board PCB ảo.
  - Gắn ID `#oled-module`, `#leds-module`, `#buttons-module`, `#adc-module` cho các khối ngoại vi để đồng bộ làm mờ khi emulator không hỗ trợ.
- `web-ui/styles.css`:
  - Style cho `.engine-toggle` / `.engine-btn` (highlight xanh cho "Mô phỏng nhanh", hổ phách cho "Firmware thật"), `.pcb-emu-badge`, và trạng thái `.pcb-module.is-unsupported` (làm mờ `opacity: 0.42`, `filter: grayscale(0.75)`, viền nét đứt, `cursor: not-allowed` cho slider bị khóa).
  - Khắc phục mục còn mở từ giai đoạn C: tách `.seg7-colon` khi tắt xuống `rgba(239, 68, 68, 0.025)` để `" 31.5"` không bị nhìn nhầm thành `"3:1.5"`, đồng thời vẫn sáng rõ `#ff3b30` khi có lớp `.on`.
- `web-ui/board.js`:
  - Thêm `setEmulatorBadge(emuLabel)` hiển thị/ẩn nhãn `Renode` / `QEMU` trên board ảo.
  - Thêm `applyFeatureSupport(features, emulatorLabel)` làm mờ các linh kiện không có trong `profile.emulator.features`, gắn tooltip `"Chưa hỗ trợ trên <emulator>"`, và khóa `#temp-slider` (cũng như `.adc-slider` nếu không hỗ trợ); khôi phục toàn bộ khi truyền `features = null` (chế độ native hoặc Demo Mode).
- `web-ui/app.js`:
  - Hiển thị công tắc chế độ chỉ khi `profile.emulator?.available` đúng (ẩn ở board `generic` và trên bridge cũ chưa có khóa `emulator`).
  - Lưu lựa chọn `"native" | "emulator"` **theo từng board** vào `localStorage` (`vhal_selected_engines`, bọc `try/catch`), mặc định `"native"`.
  - Gửi `"engine": "native" | "emulator"` trong cả `POST /api/run` và `POST /api/grade`.
  - Trạng thái chờ ở chế độ firmware thật:
    - Trong lúc `/api/run` chưa trả lời: hiện `"Đang biên dịch firmware thật…"`.
    - Sau khi `/api/run` trả `ok` nhưng chưa nhận `ready`: hiện `"Đang khởi động Renode…"` / `"Đang khởi động QEMU…"`.
    - Khi nhận `ready` có trường `emulator`: hiện nhãn `Renode` / `QEMU` trên board (ẩn nhãn ở chế độ native, Stop, compiling, error, Demo Mode).
  - Nút **"Chấm bài"** ở chế độ firmware thật: chỉ bật khi `profile.emulator.features` có `"virtual_clock"`; nếu không (QEMU) thì khóa kèm tooltip `"Chấm bài trên QEMU chưa hỗ trợ — dùng Mô phỏng nhanh"`.
  - Serial Monitor giữ nguyên hiển thị toàn bộ luồng `uart_tx` không lọc (bao gồm log ROM/bootloader ESP32 trên QEMU).
- `web-ui/REVIEW_D_REPORT.md`: file báo cáo này.

## 2. Cách đã test & Kết quả thật
Thực hiện sau lần sửa code cuối cùng:
1. Kiểm tra cú pháp JavaScript:
   - Lệnh: `node --check web-ui/markdown.js; node --check web-ui/board.js; node --check web-ui/app.js`
   - Kết quả: thoát mã `0`.
2. Kiểm thử tự động bằng Chrome Headless qua CDP (`test_phase_d_ui.py`) với mock Phase D API (lấy cấu trúc `emulator` thật từ `c-runtime/emu/api.py`) + `bridge.server:app` thật — **17/17 pass**, `0` lỗi JS console/runtime:
   - Board `generic`: công tắc chế độ ẩn (`hidden: true`).
   - Board `nucleo_f446re`: công tắc hiện, mặc định `"Mô phỏng nhanh"`; chuyển `"Firmware thật"` và bấm Run:
     - Hiện `"Đang biên dịch firmware thật…"` trong lúc `/api/run` chưa trả lời;
     - Hiện `"Đang khởi động Renode…"` sau khi `/api/run` trả `ok` trước khi có `ready`;
     - Khi nhận `ready` (`emulator: "renode"`): hiện nhãn `Renode` trên board, Serial có `NUCLEO-F446RE`, nhấn B1 → LED0 `ON`, nút Chấm bài bật (`virtual_clock` có trong `features`), `POST /api/run` và `POST /api/grade` gửi đúng `"engine": "emulator"`.
   - Reload trang: `localStorage` giữ đúng lựa chọn `"Firmware thật"` cho `nucleo_f446re`.
   - Board `esp32_arduino` ở chế độ `"Firmware thật"` (QEMU):
     - OLED, LED 7 đoạn, cảm biến nhiệt độ bị làm mờ kèm tooltip `"Chưa hỗ trợ trên QEMU"`, thanh trượt nhiệt độ bị khóa (`disabled: true`), LED/Buzzer vẫn bình thường.
     - Nút **"Chấm bài"** bị khóa kèm tooltip `"Chấm bài trên QEMU chưa hỗ trợ — dùng Mô phỏng nhanh"`.
     - Khi Run: hiện `"Đang khởi động QEMU…"` → nhận `ready` hiện nhãn `QEMU` và log ROM `ets Jul 29 2019…` hiển thị bình thường trong Serial Monitor.
     - Chuyển về `"Mô phỏng nhanh"`: toàn bộ linh kiện, thanh nhiệt độ và nút Chấm bài trở lại bình thường.
   - Dấu hai chấm LED 7 đoạn khi tắt: alpha đo thực tế = `0.024` (ẩn mịn, `" 31.5"` rõ ràng không nhầm thành `"3:1.5"`).
   - Layout `1366×768`: `oled.bottom = 321.7 <= 768`, `led.bottom = 480.2 <= 768`, không tràn ngang (`1351 <= 1366`).
   - Layout `420×900`: `scrollWidth = 405 <= 420`, không tràn ngang khi hiện công tắc chế độ.
   - Chạy chế độ native trên `bridge.server:app` thật: biên dịch & chạy ổn định, không hiện nhãn emulator, `0` lỗi console.

## 3. Ảnh chụp các trạng thái
- `1366×768` (`nucleo_f446re`, Firmware thật, nhãn `Renode`, LED0 sáng, LED 7 đoạn `" 31.5"` đã làm mờ dấu hai chấm tắt):
  `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_d_1366_renode.png`
- `1366×768` (`esp32_arduino`, Firmware thật, nhãn `QEMU`, làm mờ OLED & 7-SEG chưa hỗ trợ):
  `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_d_1366_qemu.png`
- `420×900` (`esp32_arduino`, công tắc chế độ + nhãn `QEMU`, không tràn ngang):
  `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_d_420.png`

## 4. Điểm lệch so với spec
- Không có điểm lệch so với `PROJECT_SPEC.md` mục 12.4, 12.7 và `coordination/BRIEF_D_GEMINI.md`.
- Lưu ý test: phần emulator trên `bridge/server.py` (Codex) chưa tích hợp `engine`/`emulator` tại thời điểm kiểm thử, nên luồng emulator được kiểm thử với mock API đúng schema `c-runtime/emu/api.py`, còn luồng native được kiểm thử trực tiếp trên `bridge.server:app` thật.
