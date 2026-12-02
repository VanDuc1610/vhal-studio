# Báo cáo triển khai P3 — bridge

Ngày: 01/12/2026. Căn cứ: `coordination/BRIEF_P3_CODEX.md` và `PROJECT_SPEC.md` mục 35 đã chốt, đặc biệt 35.2, 35.3, 35.5.

## Phạm vi thay đổi

Chỉ sửa/thêm trong `bridge/`:

- `runner.py`: validator, cache/replay DS18B20, kiểm khung và điều tiết WS2812.
- `clients.py`: gộp WS2812 theo node, giữ ranh giới tin điều khiển.
- `server.py`: broadcast input DS18B20 hợp lệ; snapshot WS2812 ngay sau status của từng node.
- `grade.py`: initial/action DS18B20, điều kiện WS2812, wiring và kiểm hỗ trợ engine.
- `tests/test_phase_p3.py`: test hợp đồng P3 và ca native có điều kiện.
- `REVIEW_P3_REPORT.md`: báo cáo này.

Không sửa runtime, UI, coordination hoặc PROJECT_SPEC; không tạo file tạm. Không sửa nội dung test cũ. Rà test cũ không thấy phép so bằng khóa cứng `parts().version`; các ngưỡng hiện có dùng `>=` hoặc `<` để skip.

## DS18B20

`validate_input` nhận `ds18b20`, chuẩn hóa chỉ còn type/id/temp; từ chối bool, float, chuỗi và giá trị ngoài miền. Khi có wiring, kiểm id theo sensors; Runner luôn kiểm wiring hiện tại dưới khóa input trước khi đổi cache hoặc ghi stdin. Không có part thì bỏ tin.

Cache riêng là mảng đúng số cảm biến, mặc định 25000 m°C; không lắp là `[]`. Danh tính bus là board/pin/sensors, không gồm pullup. Đổi danh tính reset toàn bus, kể cả input đã đặt lúc dừng; DS18B20 không dùng ngoại lệ `_pending_inputs` của các input cũ, nên giá trị bus cũ không thể được phục hồi sang bus mới. Reset được báo về server ngay cả khi các giá trị trước đó vốn đã là 25000.

Sau ready, replay đủ mọi id theo thứ tự trước sync, dưới khóa input hiện có. Stop/Run cùng bus giữ nhiệt môi trường. Server broadcast input_state dựa vào tính hợp lệ, không dựa vào kết quả ghi stdin; áp dụng cả khi firmware đã dừng. Bridge không lượng tử hóa và không dùng ROM Search làm chỉ số cache.

## WS2812

Validator dùng count từ wiring đã resolve: 1..64 LED, chuỗi đúng độ dài, hex ASCII chữ thường, một dấu cách giữa LED, không khoảng trắng thừa; ts nguyên không âm. Khung sai bị bỏ nguyên, giữ khung hợp lệ trước và phát warning `ws2812_format` tối đa một lần/giây/node. Bridge không đảo RGB/GRB.

Runner lưu khung hợp lệ mới nhất ngay khi nhận; output_events và snapshot có thể lấy cả khung còn chờ. Đường browser dùng khoảng cách tối thiểu 1/30 giây theo monotonic thực, một pending/node, so trùng theo pixels. Timer phát khung cuối dù không có stdout tiếp theo. Timer/pending gắn thế hệ Run, hủy khi Stop, process kết thúc, đổi danh tính dải hoặc xóa node qua stop hiện có. Callback thế hệ cũ không sửa handle của thế hệ mới.

Run mới đặt khung đen đúng count và phát cho browser; Stop giữ snapshot khung hợp lệ cuối, hủy pending phát trễ. Đổi board/pin/count hoặc bỏ part xóa snapshot. Không sleep chờ fps trong vòng stdout; không dùng khóa input cho timer hay broadcast. Client tiếp tục dùng queue hữu hạn, bổ sung gộp WS2812 theo node.

Kết nối mới nhận đúng một tin WS2812 có node ngay sau status của node tương ứng. Không thêm trường WS2812 vào schema status và không gửi trùng từ vòng output_events phía server.

## Bộ chấm

Hỗ trợ `initial.ds18b20` map id chuỗi sang m°C và action `{ds18b20:{id,temp}}`; hai đường dùng cùng validator. Kiểm cấu trúc/miền khi đọc scenario, kiểm id và chỉ số LED theo wiring bài trước build. Với đường gọi grade_code trực tiếp chưa có plan, chỉ bổ sung prepare khi bài dùng P3.

Mỗi VFirmware có cache WS2812 riêng, ban đầu chưa có khung (`None`), không lấy cache UI và không giả định khung đen đã được firmware phát. Mỗi cảm biến đang lắp được gửi mặc định 25000 hoặc initial tương ứng trước sync. Mỗi test vẫn tạo process riêng.

Điều kiện WS2812 kiểm RGB 6 hex và tol nguyên 0..255, mặc định 0; cả ba kênh phải nằm trong sai số cho phép. Điều kiện all/any/hold đi qua cùng kiểm tra. VFirmware đọc và áp dụng từng khung hợp lệ trực tiếp, hoàn toàn không dùng pacing/timer browser.

Nếu engine emulator thiếu feature ws2812 mà test có điều kiện WS2812 (kể cả all/any/hold), hoặc lab requires ws2812, kết quả test có `unsupported: true` cùng thông báo `Engine không hỗ trợ ws2812`; không chạy process test đó. Native được coi có hỗ trợ theo hợp đồng P3; adapter validate native hiện trả None, nên không gọi `.get()` trên kết quả này.

## Test và tình trạng xác minh

Đã viết `tests/test_phase_p3.py` phủ:

- Kiểu/miền id/temp, biên 4 cảm biến, kiểm sensors hiện tại, chưa lắp; tin sai không đổi stdin/cache; stdin lỗi vẫn nhận cache hợp lệ.
- Cache khi dừng, giữ cùng bus, pullup không đổi danh tính, reset toàn bus khi đổi board/pin/sensors/bỏ part; replay đủ id trước sync.
- Pixel sai kiểu/độ dài/ký tự/khoảng trắng; ts sai; khung 64 LED dài 447 ký tự; cảnh báo giới hạn tần suất.
- Pacing monotonic độc lập ts; ghi đè pending, snapshot pending, so trùng pixels; timer thực phát khung tắt cuối; hủy theo thế hệ, Stop và thay danh tính dải.
- Gộp Client theo node và ranh giới status; snapshot đúng thứ tự ngay sau status; Run phát đen, input offline broadcast và cache giữ qua Run.
- Bộ chấm phân biệt đỏ/xanh lá (bắt lỗi GRB), tol đúng biên và vượt biên, chưa có khung không coi là đen; initial trước sync, process riêng, đọc 200 khung cùng ts không gộp; báo rõ engine không hỗ trợ.
- Nguồn 5000 khung 64 LED và 50 input; đo từ thời điểm input dự kiến tới ghi stdin, gồm trễ lập lịch event loop, yêu cầu từng input ≤100 ms.
- Native: skip khi chưa có thư mục ví dụ `18_p3_onewire_neopixel`; gửi id 1 = 30000, đợi Serial `T1=30.00` và khung runtime 8 LED có ts > 0.

**Chưa chạy pytest, native hoặc toàn bộ hồi quy**, đúng chỉ dẫn sandbox không chạy Python venv trong brief. Đã rà tĩnh mã và các điểm tích hợp; chưa có kết quả đo fps/độ trễ hoặc bằng chứng test xanh. Claude cần chạy `bridge/tests/test_phase_p3.py`, sau đó bộ test bridge hiện có và nghiệm thu chung P3. Nếu có lỗi môi trường/runtime hoặc assertion, cần đối chiếu log trước khi đóng P3.

## Vong 1

- Cập nhật dict `input_state` mong đợi trong `tests/test_stopped_inputs_c1.py::test_offline_edit_survives_board_change_only_for_edited_slot` (7 tham số) và helper `input_state` trong `tests/test_input_sync.py`, dùng bởi hai ca `test_snapshot_clock_and_default_channels_do_not_mutate_cache`, `test_tabs_reconnect_and_invalid_input_keep_shared_cache`. Thêm `"ds18b20": []` khi không lắp cảm biến theo PROJECT_SPEC 35.3; giữ phép so sánh toàn bộ dict và các assertion cũ.
- Chỉ sửa hai file test được chỉ định và bổ sung báo cáo này; không sửa code bridge khác.
- Đã đối chiếu tĩnh các dict mong đợi với hợp đồng 35.3. Chưa chạy pytest do giới hạn môi trường nêu trong `coordination/BRIEF_P3_CODEX.md`; Claude cần chạy lại 9 ca trên và bộ test bridge để xác nhận.
