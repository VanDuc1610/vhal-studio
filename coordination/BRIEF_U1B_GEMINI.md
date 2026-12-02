# Brief U1b — Gemini (`web-ui/`): tìm linh kiện, Nối theo code, người mới

Làm **sau khi U1a đã nghiệm thu** (xem `BRIEF_U1A_FIX_GEMINI.md`: test 3D cũ mở bằng `?view=3d`). Hợp đồng: **PROJECT_SPEC 30.3 → UI**, tiêu chí **30.4 U1b**. Chỉ sửa `web-ui/`. Giữ mọi hợp đồng của U1a: id DOM, hook, `data-state`.

**Runtime + bridge đã xong và đã test:**
- `/api/parts`: mỗi part có `group` (`board|sense|input|display|actuator|comm|material|visual`), `title` (tên thân thiện, **hiển thị cái này**), `tags` (có cả dạng không dấu), `popular`. Ở gốc có `groups` (nhãn nhóm) và `popular_boards` (`esp32_arduino`, `nucleo_f446re`). `name` cũ giữ nguyên cho test.
- `POST /api/project/code_pins {files, node?}` → `{board, constants: [{name, pin, file, line, guess: {type, role} | null}], unresolved: [{name, value, file, line, why}]}`.
- `POST /api/project/pin_defines {files, node?, style?}` → `{style: "arduino|idf|hal", lines: [...], snippet}`.

## Việc
1. **Bảng linh kiện:**
   - ô tìm trên cùng; tab **Hay dùng · Tất cả · Vật liệu**;
   - "Tất cả" nhóm theo `group`; "Chỉ hình" gập cuối;
   - hiện `title`;
   - bỏ nhãn "mô phỏng" lặp lại (chỉ đánh dấu mục chưa mô phỏng);
   - "0/8" → tooltip, chỉ hiện khi ≥ 1;
   - thẻ board có dòng mô tả.
2. **Tìm kiếm không dấu:** chuẩn hóa NFD, bỏ dấu, đ→d, ở cả câu tìm lẫn `title` / `name` / `tags` / `type`.
3. **Ctrl+K:** command palette, tìm linh kiện + lệnh (Chạy, Dừng, Mở mẫu…, công cụ, 2D/3D, sáng/tối); điều khiển hoàn toàn bằng phím.
4. **Nối dây click chân → chân:**
   - chân hợp lệ sáng, chân không hợp lệ mờ;
   - nhãn khi rê chuột (tên chân + chức năng);
   - Esc hủy.
5. **Ô "Nối theo code":**
   - bật → sau khi sửa code (debounce) gọi `code_pins`;
   - hằng có `guess` khớp **đúng một** linh kiện cùng loại chưa nối → đề xuất, có Áp dụng tất cả / từng mục + Undo;
   - dây đã nối khác chân thì chỉ báo lệch, không sửa;
   - nút "Chèn #define chân vào code" (`pin_defines`, xem trước, Undo).
6. **Bàn trống:**
   - hai nút lớn "Thử dự án mẫu" (hộp thẻ theo ý tưởng, dùng ví dụ sẵn có) và "Tự lắp mạch";
   - **tour 4 bước** (Bỏ qua, xem lại từ ☰, nhớ đã xem).
7. **Sau Run đầu tiên:**
   - Serial mở;
   - thẻ gợi ý "thử: bấm PIR · kéo nhiệt độ…" sinh từ linh kiện có điều khiển;
   - Serial trống 3 s thì hiện nhắc lệnh in.
8. **Thẻ thông tin linh kiện:** code mẫu dùng chân đang nối; nút "Chèn vào code".

9. **Sửa còn sót từ nghiệm thu U1a** (Claude xem ảnh 1366×768):
   - 2D: linh kiện mới đặt không được đè lên board. Tìm ô trống cạnh board hoặc đẩy lệch ra.
   - 2D: tên board đè lên nhãn chân. Dời tên lên trên hoặc ra ngoài hàng chân.
   - Thẻ linh kiện 2D không hiện slot id (`leds.0 · #fan0`). Hiện `title` / nhãn người dùng, còn slot đưa vào `title=` tooltip.
   - Góc phải còn chữ tiếng Anh "Firmware stopped." Việt hóa mọi chuỗi trạng thái hiển thị, nhưng giữ nguyên `data-state`.
   - `test_u1a_layout.py` đang chờ `TEST_LOCK` **vô hạn**. Thêm timeout (ví dụ 15 phút, rồi báo lỗi rõ ràng) để không treo hồi quy.

## Test
- **Cập nhật 2026-11-29:** U1a đã đóng. Gemini **chỉ viết code và viết test, không chạy test UI**, vì agy tự thoát và tắt luôn test đang chạy. Claude chạy test rồi gửi lại danh sách lỗi theo vòng, như U1a. Kiểm tĩnh bằng `node --check` và `python -c "import ast…"` được phép.
- `web-ui/tests/test_u1b_newbie.py`: chuột/phím thật theo **30.4 U1b 1–7**, ở 1366×768.
- **Hồi quy:** `test_u1a_layout.py` + toàn bộ `web-ui/tests` + `coordination/ui_check.py`.
  - Chạy với `TEMP` mặc định của Windows, **không** đổi TEMP (đường dẫn có dấu làm hỏng build Firmware thật).
  - Chạy ở tiền cảnh, dùng `.agent_tmp/TEST_LOCK`.

## Báo cáo
`web-ui/REVIEW_U1B_REPORT.md`.
