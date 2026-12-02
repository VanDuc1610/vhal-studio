# Báo cáo Giai đoạn E3 — `web-ui/`

## 1. File thay đổi / thêm mới trong `web-ui/`

1. **`web-ui/index.html`** *(cập nhật)*:
   - Thêm nút **Hủy** (`#btn-grade-cancel`, mặc định `hidden`) ngay cạnh nút **Chấm bài** (`#btn-grade`) trong `.labs-actions`.
   - Thêm khối thanh tiến độ `#grade-progress-wrap` (gồm `#grade-progress-phase`, `#grade-progress-count`, `#grade-progress-track` với `role="progressbar"`, `#grade-progress-bar`) ngay giữa `#grade-summary` và `#lab-tests-list`.

2. **`web-ui/styles.css`** *(cập nhật)*:
   - Bổ sung trạng thái trung tính `.grade-summary.grade-cancelled` (không hiển thị màu đỏ lỗi hay 0 điểm).
   - Bổ sung style cho `.grade-progress-wrap`, thanh tiến độ `.grade-progress-bar` và hiệu ứng `.is-indeterminate` khi đang ở giai đoạn `"Đang chờ…"` / `"Đang biên dịch…"`.

3. **`web-ui/app.js`** *(cập nhật)*:
   - Sinh `grade_id` duy nhất mỗi lượt chấm qua `createGradeId()` (`crypto.randomUUID()` với fallback hợp lệ `[A-Za-z0-9_-]{1,64}`) và gửi kèm trong `POST /api/grade`.
   - Nhận sự kiện `grade_progress` từ WebSocket `/ws` qua `handleGradeProgress(msg)`:
     - Bỏ qua mọi sự kiện không khớp `activeGradeId` hiện tại (tránh lẫn tiến độ từ tab khác).
     - Hiển thị rõ các giai đoạn: `"Đang chờ…"` (`queued`), `"Đang biên dịch…"` (`build`), `"Đang chạy test k/N"` (`tests`) kèm thanh tiến độ.
     - Cập nhật trực tiếp từng dòng test theo `index` (`data-test-index`) trong `#lab-tests-list` (`✓` đạt / `✗` trượt ngay khi từng test xong, hỗ trợ test xong không theo thứ tự). Tên test luôn ghi qua `textContent` (không đưa vào `innerHTML`).
     - Kết quả điểm cuối cùng vẫn lấy từ phản hồi `POST /api/grade`.
   - Nút **Hủy** (`cancelCurrentGrade()`): gọi `POST /api/grade/cancel` với `{ grade_id }`. Khi `POST /api/grade` trả `{ ok: false, cancelled: true }`, hiển thị `"Đã hủy chấm bài"` với style trung tính `.grade-cancelled` (không ghi lỗi compiler, không hiện `0 / 10 đ`), ẩn thanh tiến độ & nút Hủy và mở lại nút **Chấm bài** ngay lập tức.
   - Mất `/ws` giữa chừng vẫn chờ phản hồi cuối của `POST /api/grade` bình thường; Demo Mode (`?mock=1`) không gọi các API chấm bài / hủy.

4. **`web-ui/tests/test_e3_grade_progress.py`** *(mới)*:
   - Bộ kiểm thử nghiệm thu E3 chạy với `bridge.server:app` thật và headless Chrome qua CDP, bao gồm:
     - Native (`generic` + `lab02_button` lời giải): quan sát tiến độ `build` → `tests` tới `N/N` → `10/10`.
     - Renode (`nucleo_f446re` + `lab06_lcd_dht` lời giải `solutions/nucleo.c`): quan sát số test tăng dần trước khi phản hồi cuối về, chụp ảnh `1366×768` & `420 px` lúc đang chấm → `10/10`.
     - Renode hủy giữa lúc đang chạy test → `"Đã hủy chấm bài"` (trung tính), nút Chấm bài mở lại, chấm lại ngay được `10/10`.
     - QEMU (`esp32_arduino` + `lab06_lcd_dht`, `esp32_idf` + `lab01_blink`): tự đọc `features` từ `/api/boards`, đúng cả lúc chưa có `virtual_clock` (khóa + ghi chú `"QEMU: chưa có đồng hồ ảo"`) và khi đã có `virtual_clock` (mở + `"· QEMU"` + chấm `10/10`).

---

## 2. Cách kiểm tra & Kết quả thực tế

### 2.1. Kiểm tra cú pháp JS
```powershell
node --check web-ui/app.js
```
- **Kết quả:** Exit code `0`.

### 2.2. Kiểm thử đầy đủ giao thức §14.4 với server giả lập §14.3 (`test_e3_ui_mock.py`)
```powershell
bridge\.venv\Scripts\python.exe C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\test_e3_ui_mock.py .
```
- **Kết quả:** **4/4 passed**:
  - `[PASS] Mock E3: queued -> build -> tests 0/3..3/3, ignores foreign grade_id, XSS-safe textContent, 10/10 -- {'phases': ['Đang chờ…', 'Đang biên dịch…', 'Đang chạy test 0/3', 'Đang chạy test 1/3', 'Đang chạy test 2/3', 'Đang chạy test 3/3'], 'counts': ['0/3', '1/3', '2/3', '3/3'], 'sawForeign': False, 'hasInjectedImg': False, 'summary': 'Xuất sắc! Đạt điểm tối đa.10 / 10 đ', 'perfect': True}`
  - `[PASS] Mock E3: layout 1366 & 420 while grading + cancel neutral 'Đã hủy chấm bài' + immediate re-grade 10/10 -- {'lay1366': {'oled': 321.671875, 'led': 480.15625, 'sw': 1351, 'vw': 1366, 'vh': 768, 'progVis': True, 'cancelVis': True}, 'w420': {'sw': 405, 'bw': 405, 'vw': 420}, 'cancel': {'sum': 'Đã hủy chấm bài', 'cls': 'grade-summary grade-cancelled', 'canRegrade': True, 'regradePerfect': True}}`
  - `[PASS] Mock E3: QEMU without virtual_clock locked + note; QEMU with virtual_clock unlocked + '· QEMU'`
  - `[PASS] Mock E3: Zero JS runtime errors -- []`

### 2.3. Kiểm thử hồi quy `coordination/ui_check.py` (với `bridge.server:app` thật)
```powershell
bridge\.venv\Scripts\python.exe coordination\ui_check.py .
```
- **Kết quả:** **58/58 passed** (exit code `0`, không còn tiến trình Renode/QEMU sót lại).

### 2.4. Kiểm thử nghiệm thu E3 với bridge, Renode và QEMU thật (`web-ui/tests/test_e3_grade_progress.py`)
```powershell
bridge\.venv\Scripts\python.exe web-ui\tests\test_e3_grade_progress.py . C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch
```
- **Kết quả:** **10/10 passed** (exit code `0`):
  - `[PASS] E3 Native (generic + lab02_button): build -> tests k/N -> 10/10 -- counts=['0/6', '1/6', '2/6', '3/6', '4/6', '5/6'], pass=6/6, 10 / 10 đ`
  - `[PASS] E3 Layout 1366x768 while grading: OLED + LEDs visible, progress + Cancel shown`
  - `[PASS] E3 Layout 420px while grading: no horizontal overflow (405 <= 420)`
  - `[PASS] E3 Renode (nucleo_f446re + lab06_lcd_dht): live progress increments before final response -> 10/10 -- counts=['0/5', '1/5', '2/5', '3/5', '4/5'], livePass=[1, 2, 3, 4, 5], 10 / 10 đ`
  - `[PASS] E3 Renode cancel mid-test -> neutral 'Đã hủy chấm bài' -> immediate re-grade 10/10`
  - `[PASS] E3 QEMU (esp32_arduino + lab06_lcd_dht, has virtual_clock): unlocked + '· QEMU'`
  - `[PASS] E3 QEMU (esp32_arduino + lab06_lcd_dht): grade solution -> 10/10 (44s)`
  - `[PASS] E3 QEMU (esp32_idf + lab01_blink, has virtual_clock): unlocked + '· QEMU'`
  - `[PASS] E3 QEMU (esp32_idf + lab01_blink): grade solution -> 10/10 (32s)`
  - `[PASS] E3: Zero JS runtime errors -- []`

---

## 3. Ảnh chụp lúc đang chấm bài

- **1366×768 lúc đang chấm (Renode thật):** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e3_grading_1366.png`
  - OLED (`bottom = 321.7 px`) và dãy 8 LED (`bottom = 480.2 px`) nằm trọn trong khung nhìn `768 px` không cần cuộn, không tràn ngang (`scrollWidth = 1351 <= 1366`).
- **420×900 lúc đang chấm (Renode thật):** `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_e3_grading_420.png`
  - Hiển thị rõ nút `Đang chấm…` cạnh nút `✕ Hủy`, dòng `Chấm được`, thanh tiến độ và danh sách test điền dần, không tràn ngang (`scrollWidth = 405 <= 420`).
