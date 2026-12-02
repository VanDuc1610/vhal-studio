# Báo cáo Giai đoạn C — `web-ui/`

## 1. File đã thay đổi / tạo mới (chỉ trong `web-ui/`)
- `web-ui/index.html`:
  - Thêm ID `#oled-i2c-label` cạnh tiêu đề OLED để hiển thị nhãn bus I2C (`profile.i2c.label`).
  - Thêm cụm ngoại vi giai đoạn C `#pcb-phase-c-section` (mặc định `hidden`, nằm dưới hàng Buttons/ADC trong `.pcb-board` để không đẩy OLED và 8 LED ra khỏi khung nhìn `1366×768`):
    - `#seg7-module`: khung hiển thị LED 7 đoạn 4 số (`#seg7-display`) + nhãn `#seg7-label`.
    - `#buzzer-module`: biểu tượng loa + tần số (`#buzzer-visual`, `#buzzer-freq`), nút bật/tắt âm thanh `#btn-buzzer-audio` (mặc định tắt) + nhãn `#buzzer-label`.
    - `#temp-module`: thanh trượt cảm biến nhiệt độ `#temp-slider` (`−20 … 60 °C`, bước `0.5`, mặc định `25.0`), readout `#temp-readout` + nhãn `#temp-label`.
- `web-ui/styles.css`:
  - Thêm style cho `.pcb-phase-c-grid`, LED 7 đoạn SVG (`.seg7-seg`, `.seg7-colon`, trạng thái `.on` phát sáng đỏ), buzzer (hiệu ứng `.ringing` khi đang kêu, `.btn-audio.active`), và thanh trượt nhiệt độ (`.temp-slider`, `.temp-readout`).
  - Cho phép `.silk-sub` và `.pin-headers` tự xuống dòng (`overflow-wrap: anywhere`) và chuyển `.pcb-phase-c-grid` về 1 cột dưới `640px` để không tràn ngang ở `420px`.
- `web-ui/board.js`:
  - **LED 7 đoạn 4 số (`_initSeg7`, `setSeg7`):** vẽ trực tiếp từng đoạn `a..g`, dấu chấm `dp` và dấu hai chấm `:` bằng SVG (không dịch sang chữ); giải mã 8 ký tự hex (4 byte trái → phải): `bit0..6 = a..g`, `bit7` byte 1 = dấu hai chấm giữa chữ số 1 và 2, `bit7` các byte còn lại = dấu chấm sau chữ số đó; `on: 0` tắt toàn bộ (vẫn giữ đoạn tối như LED thật).
  - **Buzzer & WebAudio (`_initBuzzer`, `setTone`, `setAudioEnabled`, `muteAudio`):** mặc định tắt âm thanh; khi bật sẽ tạo `AudioContext` + `OscillatorNode` sóng vuông (`square`) + `GainNode` âm lượng nhỏ (`0.05`) và đổi tần số mượt (`setTargetAtTime`); tự động tắt tiếng khi `freq = 0`, `Stop`, `ready`, mất kết nối WS, tắt nút âm thanh hoặc chuyển tab ẩn (`visibilitychange`). Xuất hook `window.__vhalAudioState` cho kiểm thử tự động.
  - **Cảm biến nhiệt độ LM75 (`_initTemp`, `getTempMc`):** thanh trượt `−20 … 60 °C` bước `0.5`, mặc định `25.0 °C`; gửi `{"type":"temp","val": Math.round(°C * 1000)}` qua `/ws` có throttle ~30 ms + gửi giá trị cuối khi thả (hoạt động cả trước khi Run để bridge cache/replay).
  - **`applyProfile` & `resetOutputs`:** hiển thị nhãn `i2c`, `seg7`, `buzzer`, `temp` từ profile; tự ẩn các khối nếu bridge cũ không có khóa tương ứng; `resetOutputs()` tắt LED 7 đoạn và buzzer (kèm tắt tiếng) nhưng **không** reset thanh nhiệt độ.
- `web-ui/app.js`:
  - Xử lý sự kiện `seg7` và `tone` từ `/ws` trong `handleBoardMessage`.
  - Gọi `board.muteAudio()` khi WebSocket đóng kết nối.
  - Cập nhật `DemoSimulator`: kéo thanh nhiệt độ → cập nhật LED 7 đoạn; nhiệt độ `> 30 °C` → phát sự kiện buzzer `2000 Hz` (không kêu loa trừ khi người dùng chủ động bật âm thanh).
- `web-ui/REVIEW_C_REPORT.md`: file báo cáo này.

## 2. Cách đã test & Kết quả thật
Thực hiện sau lần sửa code cuối cùng:
1. Kiểm tra cú pháp JavaScript:
   - Lệnh: `node --check web-ui/markdown.js; node --check web-ui/board.js; node --check web-ui/app.js`
   - Kết quả: thoát mã `0`.
2. Kiểm thử tự động bằng Chrome Headless qua CDP (`test_phase_c_ui.py`) trên cả dữ liệu mẫu `coordination/samples/`, giả lập bridge cũ và `bridge.server:app` thật — **15/15 pass**, `0` lỗi JS console/runtime:
   - **Mock replay `phase_c_events.jsonl`:** hiển thị đúng đoạn LED cho `" 31.5"` (`004f866d`) + buzzer `"2000 Hz"` + LED0 `ON`, sau đó `" 22.0"` (`005bdb3f`) + buzzer `"Im lặng"`.
   - **Giải mã đặc biệt:** `06db4f66` bật đúng 2 chấm dấu hai chấm (`12:34`); `on: 0` tắt sạch mọi đoạn và dấu hai chấm.
   - **Thanh nhiệt độ:** kéo tới `31.5` gửi `{"type":"temp","val":31500}` và hiển thị `"31.5 °C"`.
   - **WebAudio (`window.__vhalAudioState`):** mặc định `enabled: false`; bật âm thanh + `tone 440` → `active: true, freq: 440, oscillatorType: "square"`; `tone 0`, `ready`, và bấm `Stop` đều dừng oscillator (`active: false, hasOscillator: false`).
   - **Demo Mode:** nhiệt độ `31.5 °C` → LED 7 đoạn `" 31.5"`, buzzer `"2000 Hz"`, âm thanh vẫn tắt khi chưa bật loa.
   - **Bridge cũ** (profile không có `seg7` / `buzzer` / `temp`): ẩn hoàn toàn `#pcb-phase-c-section`.
   - **Bridge thật (`bridge.server:app`):**
     - Hiển thị đúng nhãn `i2c`, `seg7`, `buzzer`, `temp` trên `nucleo_f446re`.
     - Chạy ví dụ nhiệt kế trên `generic` (`04_timer_i2c_thermo.c`), `nucleo_f446re` (`04_timer_i2c_thermo.c`) và `esp32_arduino` (`03_thermometer.ino`) với nhiệt độ `31.5 °C` → LED 7 đoạn hiện `" 31.5"` + buzzer `"2000 Hz"`.
     - Chấm `lab05_thermo_alarm` bằng lời giải tham chiếu `c-runtime/labs/lab05_thermo_alarm/solutions/generic.c` → `10 / 10 đ` (`.grade-perfect`).
   - **Layout:**
     - `1366×768`: `oled.bottom = 321.7 <= 768`, `led.bottom = 480.2 <= 768`, không tràn ngang (`1351 <= 1366`).
     - `420×900` trên `nucleo_f446re`: `scrollWidth = 405 <= 420`, không tràn ngang.

## 3. Ảnh chụp kiểm tra layout
- `1366×768` (đang chạy nhiệt kế `nucleo_f446re` ở 31.5 °C): `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_c_1366x768.png`
- `420×900` (cụm 7-seg / Buzzer / Temp + Lab 05 trên `nucleo_f446re`): `C:\Users\USER\.gemini\antigravity\brain\b7517d91-5990-4bbd-926e-c394b662bbd2\scratch\ui_c_420.png`

## 4. Điểm lệch so với spec
- Không có điểm lệch so với `PROJECT_SPEC.md` mục 11.1–11.2 và `coordination/BRIEF_C_GEMINI.md`.
