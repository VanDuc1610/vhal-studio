# Brief giai đoạn C cho Gemini — `web-ui/`

Đọc **PROJECT_SPEC mục 11.1–11.2** trước. Chỉ sửa trong `web-ui/`.

## Bối cảnh
Board ảo có thêm 3 linh kiện, cùng chân trên mọi board (`boards.json` khóa `i2c`, `seg7`, `buzzer`, `temp`):
- **LED 7 đoạn 4 số (TM1637)**, nhận sự kiện `seg7`.
- **Buzzer**, nhận sự kiện `tone`.
- **Cảm biến nhiệt độ LM75**, điều khiển bằng thanh trượt, gửi `temp`.

OLED không đổi về giao thức; giờ nó còn được vẽ bằng lệnh I2C SSD1306 thật.

**Không cần chờ Codex.** Dữ liệu mẫu nằm trong `coordination/samples/`:
- `phase_c_events.jsonl`: luồng sự kiện thật của ví dụ nhiệt kế ESP32. Dùng để làm mock/Demo: phát lại theo `ts`.
- `api_boards.json`: `GET /api/boards` với các khóa mới.
- `api_labs.json`: thêm `lab05_thermo_alarm`.
- `grade_lab05_partial.json`: báo cáo chấm lab 05.

## Việc cần làm
1. **LED 7 đoạn**
   - 4 chữ số, mỗi chữ số 7 đoạn a..g + dấu chấm. Thêm **dấu hai chấm** giữa chữ số 1 và 2 (đếm từ 0).
   - Giải mã `data` (8 hex = 4 byte, trái → phải): bit0..6 = đoạn a..g.
   - **bit7 của byte 1** là dấu hai chấm; **bit7 của các byte còn lại** là dấu chấm ngay sau chữ số đó.
   - `on: 0`: tắt toàn bộ (vẫn thấy đoạn tối như LED thật).
   - Vẽ đúng từng **đoạn** (SVG/CSS), **không** dịch ra chữ, để mã đoạn lạ cũng hiện đúng như phần cứng.
   - Nhãn lấy từ `profile.seg7.label`.
   - Mẫu: `004f866d` → " 31.5", `06db4f66` → "12:34".
2. **Buzzer**
   - Biểu tượng loa + tần số (VD "2000 Hz"), có hiệu ứng khi đang kêu; `freq: 0` = im.
   - Nút **"Bật âm thanh"**, mặc định **tắt**:
     - Khi bật, phát sóng vuông đúng tần số bằng WebAudio, âm lượng nhỏ, và đổi tần số mượt.
     - **Phải tắt tiếng** khi: `freq` = 0, Stop, firmware mới (`ready`), mất kết nối, hoặc chuyển tab ẩn.
   - Nhãn lấy từ `profile.buzzer.label`.
3. **Cảm biến nhiệt độ**
   - Thanh trượt **−20 … 60 °C**, bước 0,5, mặc định **25,0**, hiện giá trị (VD "31.5 °C").
   - Gửi `{"type":"temp","val": Math.round(°C × 1000)}` qua `/ws`, giống cách gửi ADC (throttle như ADC).
   - Gửi cả trước khi Run để bridge replay.
   - Nhãn lấy từ `profile.temp.label`.
4. **Nhãn**: hiện `profile.i2c.label` cạnh OLED (VD "I2C1 · PB8 SCL / PB9 SDA · @0x3C").
5. **Reset khi Run / `ready` / Stop:** LED 7 đoạn tắt, buzzer im (và tắt tiếng). **Không** reset thanh nhiệt độ: đó là input, được replay.
6. **Demo Mode:** thanh nhiệt độ → LED 7 đoạn hiện nhiệt độ; > 30 °C thì buzzer (không phát tiếng trừ khi đã bật âm thanh).
7. **Bridge cũ** (profile không có `seg7` / `buzzer` / `temp`): ẩn các linh kiện này.

## Ràng buộc giữ nguyên
- 1366 × 768: OLED và 8 LED vẫn nằm trong khung nhìn. Linh kiện mới đặt sao cho không đẩy OLED/LED ra ngoài, VD hàng dưới hoặc cột bên.
- 420 px: không tràn ngang.
- Không lỗi console; `node --check` sạch. Không CDN.

## Test bắt buộc (Chrome headless qua CDP)
- **Mock:** phát lại `phase_c_events.jsonl`:
  - LED 7 đoạn hiện "31.5" rồi "22.0" (đọc trạng thái đoạn trong DOM: đoạn nào sáng);
  - buzzer hiện "2000 Hz" rồi im;
  - LED0 nháy.
- **Giải mã:** `06db4f66` hiện dấu hai chấm; `on: 0` tắt.
- **Thanh nhiệt độ:** kéo tới 31,5 thì message gửi đi có `val` 31500.
- **WebAudio:** bật âm thanh + `tone` 440 → có oscillator tần số 440; `tone` 0 / Stop / `ready` → oscillator dừng. Kiểm tra qua một hook test bạn tự thêm, VD `window.__vhalAudioState`.
- **Bridge thật (khi Codex xong):**
  - Chạy ví dụ nhiệt kế của từng board, kéo nhiệt độ 31,5 → "31.5" + buzzer 2000 Hz.
  - Chấm `lab05` bằng lời giải tham chiếu → 10/10.
- Layout 1366 × 768 và 420 px, có ảnh chụp.

## Báo cáo
Ghi vào `web-ui/REVIEW_C_REPORT.md`: file thay đổi, cách test, kết quả thật, ảnh chụp, điểm lệch so với spec.
