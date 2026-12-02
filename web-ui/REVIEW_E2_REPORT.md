# Báo cáo Giai đoạn E2 — `web-ui/`

## 1. File thay đổi / thêm mới trong `web-ui/`

1. **`web-ui/index.html`** *(cập nhật)*:
   - Thêm thẻ `<div id="lab-grade-support" class="lab-grade-support" hidden></div>` ngay dưới danh sách lab card (`#lab-list`) và phía trên phần đề bài (`#lab-readme`) trong panel Bài tập.
2. **`web-ui/styles.css`** *(cập nhật)*:
   - Bổ sung style `.lab-grade-support`, `.lab-grade-support[hidden]`, `.lab-grade-support-label`, `.lab-grade-support-engines`, `.lab-grade-support-note` nhỏ gọn, tự xuống dòng sạch trên màn hình hẹp `420 px`.
3. **`web-ui/app.js`** *(cập nhật)*:
   - Tách logic kiểm tra khả năng chấm bài dùng chung duy nhất vào hàm `getLabGradingSupport(lab, profile)`:
     - Mô phỏng nhanh: luôn chấm được.
     - Firmware thật: board có `emulator.available`, `features` chứa `"virtual_clock"`, và toàn bộ mục trong `lab.requires` đều có trong `features`.
   - Cả `updateGradeButtonState()` (khóa/mở nút Chấm bài + tooltip) và `renderLabGradeSupport(lab, profile)` (hiển thị dòng trạng thái dưới lab card) cùng gọi `getLabGradingSupport(lab, profile)`.
   - Gọi `renderLabGradeSupport(lab)` trong `selectLab()`, nên khi đổi lab hoặc đổi board (`refreshLabsForBoard` → `selectLab`), dòng này cập nhật tức thời:
     - Board `generic`: `Chấm được: Mô phỏng nhanh`.
     - Board có emulator hỗ trợ đủ (`virtual_clock` + `lab.requires`): `Chấm được: Mô phỏng nhanh · Renode`.
     - Board có emulator nhưng thiếu `virtual_clock`: `Chấm được: Mô phỏng nhanh` kèm ghi chú mờ `QEMU: chưa có đồng hồ ảo`.
     - Board có emulator nhưng thiếu feature trong `lab.requires`: `Chấm được: Mô phỏng nhanh` kèm ghi chú mờ `Renode: thiếu <feature>`.
4. **`web-ui/tests/test_e2_grade_support.py`** *(mới)*:
   - Script kiểm thử tự động chạy với `bridge.server:app` thật và headless Chrome qua CDP, tự đọc `features` từ `GET /api/boards` và `requires` từ `GET /api/labs` để xác minh đúng ở cả hai trạng thái trước/sau khi Renode hỗ trợ `dht`.

---

## 2. Cách kiểm tra & Kết quả thực tế

### 2.1. Kiểm tra cú pháp JS & test E2 với bridge thật
```powershell
node --check web-ui/app.js
bridge\.venv\Scripts\python.exe web-ui\tests\test_e2_grade_support.py . C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch
```
- **Kết quả (`test_e2_grade_support.py`):** **7/7 passed** (exit code `0`):
  - `[PASS] E2: nucleo_f446re + lab06_lcd_dht (Renode supports all lab06 requires) -- {'hidden': False, 'text': 'Chấm được:Mô phỏng nhanh · Renode', 'engines': 'Mô phỏng nhanh · Renode', 'note': ''}`
  - `[PASS] E2: nucleo_f446re + lab01_blink -> 'Mô phỏng nhanh · Renode' -- {'hidden': False, 'text': 'Chấm được:Mô phỏng nhanh · Renode', 'engines': 'Mô phỏng nhanh · Renode', 'note': ''}`
  - `[PASS] E2: 1366x768 OLED + LEDs visible without scrolling -- {'oled': 321.671875, 'led': 480.15625, 'sw': 1351, 'vw': 1366, 'vh': 768}`
  - `[PASS] E2: esp32_arduino + lab06_lcd_dht -> QEMU note 'chưa có đồng hồ ảo' -- {'hidden': False, 'text': 'Chấm được:Mô phỏng nhanhQEMU: chưa có đồng hồ ảo', 'engines': 'Mô phỏng nhanh', 'note': 'QEMU: chưa có đồng hồ ảo'}`
  - `[PASS] E2: generic + lab01_blink -> only 'Mô phỏng nhanh' -- {'hidden': False, 'text': 'Chấm được:Mô phỏng nhanh', 'engines': 'Mô phỏng nhanh', 'note': ''}`
  - `[PASS] E2: 420px no horizontal overflow -- {'sw': 405, 'bw': 405, 'vw': 420}`
  - `[PASS] E2: Zero JS runtime errors -- []`

### 2.2. Kiểm thử hồi quy `coordination/ui_check.py`
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py .
```
- **Kết quả:** **55/55 passed** (exit code `0`, không còn tiến trình Renode/QEMU sót lại sau khi dừng bridge).

---

## 3. Ảnh chụp kiểm tra bố cục

- **1366×768:** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e2_1366.png`
  - OLED (`bottom = 321.7 px`) và dãy 8 LED (`bottom = 480.2 px`) hiển thị trọn trong khung nhìn `768 px` không cần cuộn, không tràn ngang (`scrollWidth = 1351 <= 1366`).
- **420×900:** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e2_420.png`
  - Panel Bài tập hiển thị rõ dòng `Chấm được: Mô phỏng nhanh · Renode` ngay dưới lab card đang chọn (`Lab 06 — Trạm thời tiết LCD`) và trên phần đề bài, không tràn ngang (`scrollWidth = 405 <= 420`).
