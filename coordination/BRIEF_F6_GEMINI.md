# Brief F6 — Gemini (`web-ui/`)

F6 thêm 5 linh kiện mô phỏng thật: động cơ DC + L298N, động cơ bước 28BYJ-48 + ULN2003, 74HC595 + 8 LED, encoder KY-040, bàn phím 4×4. Hợp đồng ở **PROJECT_SPEC mục 21** (đọc kỹ 21.2, 21.3, 21.6). Chỉ sửa `web-ui/`.

Runtime (Claude) làm song song: danh mục `version` 3, tin `motor` / `stepper` / `sr595` (ra), `encoder` / `keypad` (vào). Chưa có thì dựng giao diện với dữ liệu giả; test thật `skip` theo `parts.version < 3`.

## Việc
1. **Thư viện:**
   - 5 part mới. Nhóm "Đầu ra": motor, stepper, sr595. Nhóm "Cảm biến số" hoặc nhóm mới "Nhập liệu": encoder, keypad.
   - Mỗi part có khóa riêng; đếm theo `key`, `max` từ danh mục.
2. **Hình 3D/2D**, dựng bằng code theo kích thước module thật:
   - L298N tản nhiệt đỏ + động cơ DC vàng có trục;
   - 28BYJ-48 + bo ULN2003 có 4 LED pha;
   - 74HC595 DIP-16 + 8 LED;
   - KY-040 có núm vặn;
   - keypad màng 4×4.

   Chân đặt đúng `role` để nối dây 3D. Mục chỉ hình cùng loại (`l298n`, `dc_motor`, `uln2003_28byj48`, `keypad_4x4`, `rotary_encoder`) rời khỏi nhóm "chưa mô phỏng", nhưng registry giữ `ref` cũ để cảnh cũ mở được.
3. **Hiển thị theo tin ra:**
   - `motor`: trục quay đúng chiều, tốc độ tỉ lệ `duty`, `dir: 0` thì đứng;
   - `stepper`: trục quay tới `deg` (mượt ≤ 150 ms), 4 LED pha;
   - `sr595`: 8 LED theo `q` (Q0 = bit 0);
   - widget trên bảng board ảo cho cả 3 (số vòng/giây, góc, dãy LED).
4. **Điều khiển:**
   - encoder:
     - kéo hoặc lăn chuột trên núm 3D, hoặc nút ◀ ▶; mỗi nấc gửi `{"type": "encoder", "id": i, "steps": ±1}`;
     - click núm thì gửi `sw: 1`, nhả thì `sw: 0`;
   - keypad:
     - click phím trên 3D hoặc trên bảng 4×4 (giữ = nhấn giữ), gửi `{"type": "keypad", "key": "5", "state": 1/0}`;
     - phím máy tính `0-9 A-D * #` khi đang trỏ vào keypad;
     - nhấn nhiều phím cùng lúc được.
5. **Thẻ thông tin** (`partinfo.js`) cho 5 part, có code mẫu HAL + Arduino (`Stepper`, `Keypad`).
6. **Lưu/mở, Undo/Redo:** như part cũ. Encoder/keypad không có "giá trị đặt lúc dừng".

## Test
`web-ui/tests/test_f6_parts.py`, chạy với bridge thật + Chrome CDP SwiftShader, dùng chuột thật cho thao tác dựng:
- **danh mục:** 30 part; 5 part mới thêm được, chặn đúng `max`;
- **nối dây:** bằng click chân 3D; `vhal.json` đúng dạng 21.2; lưu/mở giữ `type`;
- **điều khiển:**
  - lăn núm encoder 3 nấc → 3 tin `steps` (hoặc gộp đúng tổng);
  - click phím `5` → tin keypad 1 rồi 0;
- **khi runtime xong:** Run `09_conveyor` F446:
  - encoder đổi duty motor, trục 3D quay;
  - bấm `5 1 2 #` → stepper 45°;
  - LED 595 sáng dần;
- **hồi quy:** F1–F5 (`coordination/f*_accept_*.py`, test của bạn) và `ui_check`.

**Chạy tuần tự, không chạy cùng lúc với agent khác.** Trước khi chạy test emulator, kiểm không còn tiến trình `renode`/`qemu` sót lại.

## Báo cáo
Ghi vào `web-ui/REVIEW_F6_REPORT.md`:
- danh sách file đổi;
- lệnh test và kết quả thật;
- ảnh 3D: băng tải trên tấm fomex đang chạy, keypad + stepper.
