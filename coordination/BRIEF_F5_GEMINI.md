# Brief F5 — Gemini (`web-ui/`)

F5 đợt 1 thêm 11 linh kiện mô phỏng thật và board Blue Pill. Hợp đồng ở **PROJECT_SPEC mục 20** (đọc kỹ 20.2 và 20.7). Chỉ sửa `web-ui/`.

Runtime (Claude) làm song song: danh mục `version` 2 (`GET /api/parts`), LCD 2004/DS1307, board `bluepill_f103`. Trong lúc runtime chưa xong:
- dùng `?mock=1` hoặc dữ liệu giả để dựng giao diện;
- test thật thì `skip` theo `parts.version < 2`.

## Việc
1. **Thư viện:**
   - 11 part mới, chia nhóm: Cảm biến số, Cảm biến analog, Đầu ra, Màn hình, Thời gian;
   - đếm giới hạn **theo `key`**: 2 nút + 1 PIR = 3/8 `buttons`; thông báo chặn lấy `max` từ danh mục;
   - mục chỉ hình cùng loại (`pir_hcsr501`, `mq2`, `soil_moisture`, `relay_1ch`, `bluepill_f103`) rời khỏi nhóm "chưa mô phỏng", nhưng registry vẫn giữ `ref` để cảnh cũ mở được.
2. **Hình 3D và 2D cho từng part mới**, dựng bằng code, theo kích thước module thật:
   - PIR có vòm trắng;
   - TCRT5000 dạng thanh, có cặp LED hồng ngoại;
   - module vật cản có 2 LED và biến trở;
   - reed là ống thủy tinh;
   - LDR, đất (2 chân càng), MQ-2 (lưới kim loại), mưa (tấm mạch răng lược);
   - relay màu xanh, có cầu đấu 3 chân;
   - LCD 2004;
   - DS1307 (module tiny RTC).

   Chân đặt đúng `role` để nối dây 3D như F2.
3. **Điều khiển:**
   - **cảm biến số:**
     - nút bật/tắt theo nhãn `detect`;
     - click lên module trong 3D cũng bật/tắt (giống nút nhấn hiện nay, nhưng **giữ trạng thái** chứ không nhả);
     - đèn báo trên module sáng khi đang phát hiện;
   - **cảm biến analog:** thanh trượt theo `analog` (đơn vị thật). Đổi tuyến tính sang ADC 0–4095 rồi gửi tin `adc` như biến trở. Hiện giá trị ADC nhỏ bên cạnh;
   - **relay:** đóng khi chân ở `active_level` (0); LED báo và tiếp điểm chuyển. Chưa có tin `gpio` nào thì relay mở;
   - **LCD 2004:** màn 4 × 20 trong bảng và trên 3D. Đọc độ dài `rows` của tin `lcd`: 2 hàng là 1602, 4 hàng là 2004;
   - **DS1307:** dùng chung widget giờ của DS3231.
4. **Board `bluepill_f103`:**
   - hình 3D từ `boards.json → layout`: PCB xanh 53 × 22,8 mm, header 2 × 20, nút reset, jumper BOOT, thạch anh;
   - LED PC13 sáng khi chân ở **mức 0** (`leds[i].active_low`);
   - board select có gợi ý cho Blue Pill (giống `BOARD_HINTS`).
5. **Thẻ thông tin linh kiện** (thêm theo đề nghị người dùng: việc nội dung, chỉ ở UI). Mỗi part, cả cũ lẫn mới, có thẻ gồm:
   - mô tả ngắn;
   - sơ đồ chân;
   - nguyên lý (VD PIR: HIGH khi có người; TCRT5000: LOW khi thấy vạch đen);
   - đoạn code mẫu ngắn cho HAL STM32 và Arduino ESP32;
   - lưu ý thực tế (VD relay kích mức thấp; MQ-2 cần làm nóng — mô phỏng bỏ qua).

   Dữ liệu tĩnh trong `web-ui/partinfo.js`, viết bằng `textContent` (không `innerHTML` từ dữ liệu). Mở thẻ bằng nút "i" ở thư viện và ở hàng linh kiện.
6. **Lưu/mở, Undo/Redo, giá trị đặt lúc dừng (16.6):** giống part cũ.
   - `vhal.json` của dự án cũ **không đổi một byte**;
   - PIR ghi vào `buttons` dạng `{pin, active_low}`, LDR vào `adc`, relay vào `leds`.

## Test
`web-ui/tests/test_f5_parts.py`, chạy với bridge thật + Chrome CDP SwiftShader, dùng chuột thật cho thao tác dựng:
- **danh mục:** đủ 25 part; đếm chung key; part thứ 9 của `buttons` bị chặn;
- **mỗi part mới:**
  - thêm từ thư viện, nối dây bằng click chân 3D;
  - `vhal.json` đúng dạng;
  - lưu/mở giữ `type`;
- **điều khiển:**
  - click PIR trong 3D → tin `btn` state 1, click lại → 0;
  - kéo LDR 50 lux → giá trị ADC đúng công thức;
  - relay đổi hình theo `gpio`;
- **khi runtime xong:**
  - Run `08_smart_home` (F446): relay, LCD 2004 4 hàng, DS1307;
  - Blue Pill `01_blink_uart`: LED PC13 nhấp nháy đúng nghĩa kích thấp;
- **hồi quy:** F1–F4 (`coordination/f*_accept_*.py`, test của bạn) và `ui_check`.

**Chạy tuần tự, không chạy cùng lúc với agent khác.** Trước khi chạy test emulator, kiểm không có `pytest`/`*_accept_*`/`ui_check` của agent khác đang chạy.

## Báo cáo
Ghi vào `web-ui/REVIEW_F5_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- ảnh 3D: cụm nhà thông minh trên tấm fomex, Blue Pill, LCD 2004 đang hiện chữ.

## Sau nghiệm thu (Claude, 2026-11-23) — G-F5-1
Nghiệm thu `coordination/f5_accept_final.py`: mọi phần F5 của UI đạt. Có một lỗi luồng tìm ra khi chạy các kịch bản liền nhau:
- Dựng robot dò line (Mạch trống → 2 `line` + 2 `relay`, dự án có `vhal.json` riêng), rồi bấm lab card `lab08_smart_home`, dán lời giải, bấm Chấm bài → **0/10**. Bộ chấm dùng `vhal.json` của mạch cũ (không có LCD). Lỗi hiện ra chỉ là "LCD dòng 0 = ''", sinh viên không biết vì sao.
- Chạy riêng (trang mới) thì 10/10.

Việc (chỉ `web-ui/`, hợp đồng PROJECT_SPEC 15.8, gạch "Chọn lab khi đang mở một dự án khác"):
1. Bấm lab card thì chuyển sang bối cảnh lab: code một file + `lab.wiring` (hoặc mặc định board). Bỏ `vhal.json`/`scene.json` của dự án đang mở khỏi lần chạy/chấm của lab. Có thay đổi chưa lưu thì hỏi trước (như đổi board).
2. Người dùng tự mở dự án sau khi đã chọn lab thì dự án thắng, và khu lab ghi rõ đang chấm theo đấu dây của dự án.
3. Test: dựng mạch khác có `vhal.json` → chọn lab08 → dán lời giải → 10/10; mở zip dự án sau khi chọn lab → có dòng cảnh báo.
4. Chạy lại `coordination/f5_accept_final.py` (toàn bộ, tuần tự) và test của bạn. Báo cáo vào `web-ui/REVIEW_F5_REPORT.md`.
