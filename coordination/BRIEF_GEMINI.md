# Brief cho Gemini — module `web-ui/`

Bạn phụ trách `web-ui/` của dự án **Virtual Peripheral Sandbox cho Embedded C**. Đọc `PROJECT_SPEC.md` ở gốc `vọc_code/` trước, đặc biệt mục 5, 6 và 8. Chỉ sửa trong `web-ui/`: `index.html`, `styles.css`, `app.js`.

## Ràng buộc
- HTML/CSS/Vanilla ES6, **không build step, không CDN** vì phòng lab có thể offline. Không dùng framework.
- Gọi API bằng URL **tương đối** (`/api/run`). WebSocket: `` `${location.protocol==='https:'?'wss':'ws'}://${location.host}/ws` ``.
- Bridge (Codex) đang làm song song. Hãy thêm **chế độ mock** `?mock=1`: không gọi server, mà tự phát sự kiện giả (ready, gpio nhấp nháy, oled vẽ thử, echo uart). Nhờ vậy bạn tự kiểm tra được UI. Mock nằm gọn trong `app.js`, tắt mặc định.

## Thành phần & hành vi
1. **Lab Selector:** `GET /api/examples` rồi đổ vào dropdown. Chọn bài thì nạp `code` vào editor (hỏi xác nhận nếu editor đã bị sửa).
2. **Code Editor:** `<textarea>` font monospace, phím Tab chèn 4 dấu cách, có số dòng nếu làm được gọn. Ctrl+Enter = Build & Run.
3. **Build & Run / Stop:** `POST /api/run {code}`.
   - `ok:false` → hiện `error` (compiler log) trong khung `<pre>`, giữ nguyên định dạng, cuộn được.
   - `ok:true` kèm `message` có warning → hiện dạng cảnh báo.
   - Stop → `POST /api/stop`.
   - Nút bị disable trong lúc `compiling`.
4. **Status badge:** theo sự kiện `status` (`compiling|running|stopped|error`) cùng `message`.
5. **8 LED (pin 0..7):** theo mục **8.2**, sự kiện mới nhất thắng. `gpio` 0/1 là tắt/sáng hẳn, `pwm` cho độ sáng `duty/255` (dùng opacity/glow). Gợi ý màu cố định: pin0 đỏ, 1 vàng, 2 xanh lá, 3 xanh dương, 4–7 trắng/khác. Bài 02 dùng 0=đỏ, 1=vàng, 2=xanh, 3=đi bộ.
6. **4 nút nhấn (id 0..3):** gửi `{"type":"btn","id":i,"state":1}` khi `pointerdown`, `state:0` khi `pointerup`/`pointerleave`/`pointercancel`/blur cửa sổ, để không bao giờ bị kẹt ở trạng thái nhấn. Không gửi lặp lại khi trạng thái không đổi. Gợi ý thêm phím tắt 1–4 (keydown/keyup, bỏ qua auto-repeat, không kích hoạt khi đang gõ trong editor hoặc ô serial).
7. **2 thanh trượt ADC (ch 0..1, 0..4095):** hiển thị số. Gửi `{"type":"adc","ch":c,"val":v}`, **throttle ~30 ms** khi kéo, và luôn gửi giá trị cuối khi thả. Không cần gửi lại khi firmware restart, vì bridge tự replay (8.3).
8. **OLED 128x64:** `<canvas width=128 height=64>` phóng to bằng CSS (×4, `image-rendering: pixelated`), nền tối, pixel xanh/trắng.
   - Giải mã `row_major_msb` bằng `ImageData`: pixel `(x,y)` bật khi `(byte[y*16+(x>>3)] >> (7-(x&7))) & 1`.
   - `data` có thể là hex hoa hoặc thường. Bỏ qua khung có độ dài `data` khác 2048.
   - Chỉ vẽ khung mới nhất mỗi `requestAnimationFrame`.
9. **Serial Monitor:**
   - Nối `uart_tx.text` **liên tục**, không tự thêm xuống dòng (8.1: một chuỗi có thể đến thành nhiều mảnh).
   - Dùng `textContent`/text node, **không `innerHTML`** (chống XSS từ output firmware).
   - Dòng có `raw:true` hiển thị màu khác (đó là `printf`/stderr).
   - Giới hạn ~2000 dòng, cắt phần cũ. Tự cuộn xuống trừ khi người dùng đã cuộn lên.
   - Ô nhập + Enter gửi `{"type":"uart_rx","text": value + "\n"}` (cho chọn line ending `\n` / `\r\n` / none). Nút Clear.
10. **WebSocket:** tự kết nối lại sau 1 s rồi tăng dần tới 5 s khi rớt; hiện trạng thái kết nối. Bỏ qua tin nhắn không parse được hoặc có `type` lạ.

## Kiểm tra trước khi báo xong
- Mở `web-ui/index.html?mock=1` bằng một static server (`python -m http.server` trong `web-ui/`): mọi thành phần hoạt động, console không có lỗi.
- Bố cục dùng được ở 1366×768 và không vỡ ở màn hình hẹp (~400 px).
- Khi bridge sẵn sàng, chạy kịch bản DoD (PROJECT_SPEC mục 7.3) với `03_oled_adc_uart.c`.

## Báo cáo khi xong
Danh sách file, cách đã test (mock và/hoặc thật), ảnh chụp nếu có, và điểm lệch so với spec. Nếu cần đổi giao thức thì đề xuất lên điều phối, **không tự đặt message mới**.
