# Review vòng 1 — `web-ui/` (Gemini)

Người review: Claude (điều phối). Kiểm bằng: đọc toàn bộ `index.html`, `app.js`, `board.js`, chụp Chrome headless ở 1440px và 420px, và chạy server thật.

## Điểm tốt (giữ nguyên)
- Giải mã OLED `row_major_msb` đúng công thức.
- Serial Monitor dùng text node, không dùng `innerHTML` nên không có lỗ hổng XSS.
- Nút được nhả khi `pointerleave`/`pointercancel`/blur. Phím tắt 1–4 không kích hoạt khi đang gõ.
- ADC throttle 30 ms và luôn gửi giá trị cuối khi thả.
- WS reconnect có backoff 1 s → 5 s.
- Giao diện desktop đẹp, rõ ràng.
- Dùng nút **Demo Mode** thay cho `?mock=1`: chấp nhận.

## Cần sửa — theo thứ tự ưu tiên

### Trung bình
1. **Treo tab khi firmware xả output liên tục.** Đo thực tế: firmware `while(1) vhal_uart_print(...)` sinh ~37.000 event/giây.
   - `appendSerial` đọc `serialOutput.textContent.length` ở mỗi event, tức chi phí O(n) cho từng lần nối.
   - `renderOled` vẽ đồng bộ ở mỗi khung.

   Cần (brief mục 8–9):
   - Gom text vào buffer, chỉ chèn vào DOM một lần mỗi `requestAnimationFrame`.
   - Tự đếm độ dài thay vì đọc lại `textContent`.
   - OLED chỉ vẽ khung mới nhất mỗi frame.

   (Bridge cũng sẽ giới hạn tốc độ phía server, nhưng UI vẫn phải tự chịu được.)
2. **Log compile/warning có thể bị ghi đè.** Event `ready` gọi `setFirmwareStatus("running", "Firmware đang chạy (ready).")`, và câu này thay luôn nội dung `compiler-log`. Khi bridge bắt đầu trả warning trong `message`, warning sẽ bị xóa tùy theo thứ tự WS/HTTP tới trước. Đề xuất: thông báo trạng thái chỉ cập nhật badge (hoặc một dòng status riêng); `compiler-log` chỉ bị thay bởi kết quả `/api/run` và `status:error`.
3. **Màn hình hẹp (420px) bị tràn ngang.** Tiêu đề header và khung editor vượt ra ngoài viewport. Editor không có chiều cao tối đa nên khu vực board bị đẩy xuống dưới ~80 dòng code. Ảnh chụp: header bị cắt chữ "OLED 12…", và mất viền phải của panel editor.

### Thấp
4. **Ligature trong editor:** font hiện tại vẽ `!=` thành `≠`, `->` thành `→`, `>=` thành `≥`. Sinh viên đang học cú pháp C sẽ bị nhầm. Thêm `font-variant-ligatures: none;` cho editor và serial.
5. **`raw:true`** (bridge sắp gửi cho output `printf`/stderr): hiển thị màu khác. Gợi ý: bọc trong `<span class="raw">`, nhưng vẫn tạo nội dung bằng text node.
6. **Demo Mode khác hành vi bài lab thật.** Trong Demo, BTN0 đảo GPIO3 và `led on` bật GPIO6. Trong bài lab thật, BTN0 đảo LED0 và `led on` bật LED1. Nên khớp theo bài 01/03 để sinh viên không bị bối rối.
7. **`FALLBACK_EXAMPLES` chép nguyên 3 bài lab vào `app.js`**, nên sẽ lệch khi `c-runtime/examples` thay đổi. Chỉ cần giữ cho chế độ `file://`, thêm comment ghi nguồn gốc. Hoặc rút gọn thành một bài demo ngắn.

## Tiêu chí đóng vòng 2
- Firmware flood (bridge chạy thật): tab vẫn cuộn và bấm được; nút Stop phản hồi trong < 1 s.
- Ở 420px không còn tràn ngang. Ở 1366×768 vẫn thấy được OLED và LED mà không phải cuộn trang.
