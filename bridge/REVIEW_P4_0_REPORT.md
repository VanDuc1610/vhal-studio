# Báo cáo P4.0 — Codex

## Phạm vi đã thực hiện

Theo `.agent_tmp/prompt_p4_0_codex.md`, `coordination/BRIEF_P4_0_CODEX.md` và PROJECT_SPEC mục 42 v2, gồm ghi chú runtime 42.10. Chỉ sửa trong `bridge/`; không chạy Git, không tải hay thêm phụ thuộc.

### Tệp tạo mới

- `bridge/spi.py`: validator khung MAX7219, validator mục SPI log, danh tính đấu dây, cache MCP3008 và trạng thái ảnh/log theo Runner. Log được chuyển ngay, giữ lịch sử; không có buffer/timer log tồn tại qua Run. Giới hạn cửa sổ trượt 200 mục/giây theo node/port; cộng số mục bị bridge bỏ đúng một lần vào `dropped` của tin tương ứng. Timer ảnh giới hạn 30 FPS dùng monotonic, có thế hệ và hủy cả tác vụ timer đã bắt đầu phát khi đổi vòng đời.
- `bridge/tests/test_phase_p4_0.py`: bộ test P4.0, gồm ca tích hợp native có `skipif` khi chưa có ví dụ runtime.
- `bridge/REVIEW_P4_0_REPORT.md`: báo cáo này.

### Tệp sửa

- `bridge/runner.py`: allowlist/validator MCP3008; cache thưa gồm 0 đặt rõ, kiểm part đã lắp, replay một lần sau `ready` trước `sync` dưới khóa input; `input_state.mcp3008`; vô hiệu cache khi đổi board/bus/SCK/MISO/MOSI/CS hoặc tháo part. Đổi Vref/count MAX7219 giữ nguồn mV. Tích hợp ảnh MAX7219, đen khi Run, giữ ảnh khi Stop, snapshot, hủy timer và xử lý `spi_log` riêng khỏi bus liên board.
- `bridge/server.py`: gắn node sở hữu Runner cho id bus SPI và trường `from`; snapshot MAX7219 ngay sau `status`; broadcast thay đổi MCP3008 qua WebSocket. `/api/boards` đã chuyển nguyên manifest nên không cần sửa đường này; có test xác nhận giữ nguyên `spis` và không tự thêm khóa khi thiếu.
- `bridge/clients.py`: gộp ảnh MAX7219 trong hàng đợi browser giống WS2812, giữ ranh giới sự kiện điều khiển; không gộp lịch sử `bus_log`.
- `bridge/grade.py`: input `initial.mcp3008`/bước MCP3008 dùng chung validator WS; kiểm `expect.max7219 {mod, rows}` theo count wiring và ảnh runtime mới nhất, chưa có ảnh không được xem là ảnh đen; đánh dấu `unsupported` khi emulator thiếu feature cần thiết. Mỗi lượt test vẫn tạo process riêng, không dùng cache UI.
- `bridge/tests/test_input_sync.py`, `bridge/tests/test_stopped_inputs_c1.py`: mỗi tệp chỉ bổ sung trường mới `mcp3008: {}` vào kỳ vọng đầy đủ của `input_state`; giữ nguyên các kiểm tra cũ.

## Test đã viết

`bridge/tests/test_phase_p4_0.py` gồm các nhóm:

- MCP3008: biên 0/5500, bool/float/chuỗi/âm/quá trần, gói rỗng, khóa lạ, một kênh sai bỏ nguyên gói, kiểm part, cập nhật thưa, snapshot không làm biến đổi cache, 0 đặt rõ replay trước sync, ready lặp, tuần tự input đến giữa lúc replay, input khi Stop, hai node và xóa/tạo lại node.
- Danh tính ADC: từng trường board/bus/SCK/MISO/MOSI/CS và tháo part xóa đủ 8 kênh; thay count MAX7219 và Vref không xóa nguồn đo.
- SPI log: id riêng cho hai node cùng SPI1, không tin node trong stdout, `to: null`, `selected`, `len`, `lsb`, `rx`, `dropped`, tin chỉ có dropped, lỗi schema/hex, thứ tự mục hợp lệ, giới hạn cửa sổ trượt, port độc lập, reset Run và không có log chờ phát lại. Hàng đợi giữ nguyên các tin lịch sử SPI/I2C/CAN.
- MAX7219: count 1/4, khung sai bỏ nguyên, cảnh báo có giới hạn, timestamp mô phỏng không chi phối FPS, ảnh cuối burst, intensity, timer thực phát khung cuối, Stop/Run, hủy timer/tác vụ theo thế hệ, thay danh tính, reconnect nhận ảnh mới nhất sau status.
- Bộ chấm: initial/bước dùng validator chung, initial trước sync, process mới, mod ngoài count, khung runtime liên tiếp không qua giới hạn browser, so chính xác byte, chưa có ảnh khác ảnh đen, engine thiếu feature báo không hỗ trợ.
- `/api/boards` giữ nguyên trường SPI tùy chọn; dự án không có SPI giữ nguyên byte qua đường phân tích/chuẩn hóa; version dùng `>= 9`.
- Native F446: ví dụ `17_p4_spi_matrix_adc`, gửi `ch0=1650`, đợi Serial `CH0=512` và ảnh `f0f0f0f0f0f0f0f0`; server/process được đóng qua context và Stop.

## Kiểm tra đã thực hiện

- Kiểm cú pháp AST bằng Python hệ thống, không import/chạy mã ứng dụng và không sinh bytecode: đạt cho 8 tệp Python thay đổi.
- Rà soát tĩnh các chỗ so sánh đầy đủ `input_state`, các đường Run/Stop/reconnect, validator và feature của bộ chấm. Không thấy test cũ khóa cứng version/số part cần đổi.
- **Pytest và native: chưa chạy — cần Claude chạy**, đúng yêu cầu không chạy Python của venv. Chưa có kết luận xanh cho P4.0 hay hồi quy.
- Đề nghị Claude chạy `bridge/tests/test_phase_p4_0.py`, sau đó các test liên quan P3, input sync/stopped inputs và G1/G3; hồi quy toàn bộ khi đóng phase theo AGENTS.md.
- Một lệnh PowerShell đọc/dò tệp ban đầu không trả kết quả và bị treo; đã dừng bằng Ctrl+C, không chạy lại. `rg` không có trong môi trường nên các lượt tìm kiếm tiếp theo dùng `Select-String`/`Get-Content`.

## Điểm lệch và quyết định triển khai

- Không đổi hợp đồng đã chốt, không hard-code danh sách board hoặc chân SPI.
- Cache thưa MCP3008 đồng thời là nguồn replay cho ready kế tiếp; không tạo bản pending riêng. Xóa cache vì đổi danh tính sẽ không còn bản sao nào có thể khôi phục kênh cũ.
- Log SPI không thêm bước gom ở bridge vì runtime đã gom tin; chuyển ngay sau validator/giới hạn để giữ thứ tự lịch sử và tránh buffer cũ qua Run.
- Ngoài tệp test mới được nêu tên trong brief, cập nhật đúng hai kỳ vọng của test cũ để nhận trường `input_state.mcp3008` bắt buộc mới; không bỏ hoặc giảm kiểm tra nào.
- Gợi ý build emulator ngoài event loop đã có sẵn trong `server.py`, không cần sửa thêm.

## Runtime/UI

Chưa phát hiện lỗi cụ thể ở runtime hoặc UI qua việc đọc mã/hợp đồng. Không sửa phần của agent khác. Các giới hạn runtime ở mục 42.10 được giữ nguyên; chưa kiểm chứng bằng chạy tích hợp trong lượt này.
