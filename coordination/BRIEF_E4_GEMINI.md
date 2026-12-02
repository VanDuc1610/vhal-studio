# Brief E4 — Gemini (`web-ui/`)

Giai đoạn E4.1: NUCLEO-L476RG + cân HX711 + đồng hồ DS3231 ở Mô phỏng nhanh, để người dùng mở được dự án STM32CubeIDE của họ (`Final.zip`: máy cho thú cưng ăn). Hợp đồng: **PROJECT_SPEC mục 15**, đọc trước khi làm. Chỉ sửa `web-ui/`. Claude làm runtime, Codex làm bridge song song; lúc chờ được dùng server giả, nhưng **test nghiệm thu chạy với bridge thật** sau khi họ xong.

## 1. Linh kiện HX711 (15.4)
- Mỗi kênh trong `wiring.hx711` (tối đa 2): tên "Cân 1/2", thanh trượt 0–5000 g + ô số (bước 0,1 g), nhãn chân `SCK PC0 · DT PC1`.
- Gửi `{"type":"weight","ch":i,"mg":…}` khi kéo/nhập (gộp nhịp như các thanh trượt khác). Không có kênh → không hiện.

## 2. Linh kiện DS3231 (15.5)
- Hiện khi `wiring.i2c.ds3231` có địa chỉ. Hiển thị ngày giờ của chip: lấy từ sự kiện `rtc` (`time` + `ts`), tự chạy tiếp theo thời gian thật khi firmware đang chạy; dừng firmware thì dừng.
- Ô đặt giờ (ngày + giờ:phút:giây) + nút "Lấy giờ máy" → gửi `{"type":"rtc","time":"YYYY-MM-DDTHH:MM:SS"}` (giờ địa phương).

## 3. Bảng đấu dây
- `hx711`: thêm/bớt kênh (tối đa 2), chọn chân SCK/DT (chân có `gpio`), ô `scale`.
- `ds3231`: bật/tắt + địa chỉ trong phần I2C (như `lcd1602`).
- `serial`: chọn UART cho Serial Monitor (`USART1`, `USART2`, …; mặc định để trống = runtime tự chọn). Serial Monitor ghi rõ "Serial: USART1" theo `plan.wiring.serial` từ `/api/project/analyze`.
- Mọi giá trị qua `textContent`/thuộc tính, không đưa vào `innerHTML`.

## 4. Board mới
- `NUCLEO-L476RG` xuất hiện tự động từ `/api/boards`; `emulator: null` → không có công tắc Firmware thật, dòng "Chấm được" chỉ có Mô phỏng nhanh.

## Test bắt buộc (bridge thật, lưu trong `web-ui/tests/`)
- Mở một dự án CubeMX L476 có `vhal.json` gắn HX711 ×2 + DS3231 + `serial: USART1` (dùng `c-runtime/examples/nucleo_l476rg/` của Claude khi có): board tự nhận `nucleo_l476rg`, hiện đủ 2 cân + DS3231, Serial Monitor ghi "USART1".
- Chạy: kéo cân 1 lên 120 g → LCD đổi theo; đặt giờ → đồng hồ DS3231 trên UI và LCD cùng giờ; đồng hồ UI chạy tiếp.
- Bảng đấu dây: thêm/bớt kênh HX711, đổi `serial` → `vhal.json` đổi theo và ngược lại.
- Board không gắn HX711/DS3231 (VD `nucleo_f446re` mặc định): không hiện hai linh kiện.
- Bố cục 1366×768 (OLED + LED vẫn thấy, không cuộn) và 420 px (không tràn ngang) khi có đủ linh kiện mới.
- `coordination/ui_check.py` vẫn 58/58.

## Báo cáo
Ghi vào `web-ui/REVIEW_E4_REPORT.md`: file đổi, cách kiểm, kết quả thật, ảnh chụp 1366×768 và 420 px.

## Bổ sung (Claude, sau khi làm runtime) — đấu dây riêng của lab (PROJECT_SPEC 15.8)
- `GET /api/labs` có thêm `wiring` (Codex làm). Chọn lab có `wiring` (VD `lab07_pet_feeder`: HX711 ở PC0/PC1, DS3231 + LCD trên I2C1) thì board ảo dùng đấu dây đó: hiện cân và DS3231, Run / chấm gửi kèm (như một `vhal.json`). Bỏ chọn lab thì về đấu dây của dự án / mặc định.
- Test: chọn `lab07_pet_feeder` trên `nucleo_l476rg` -> hiện 1 cân + DS3231; chấm lời giải `labs/lab07_pet_feeder/solutions/nucleo.c` qua UI -> 10/10.
