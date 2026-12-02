# Báo cáo G4a — bridge

## Phạm vi và file thay đổi

Chỉ sửa trong `bridge/`. Không sửa runtime, UI, spec, coordination hoặc `power.py` của H1.

- `radio.py` (mới): mạng ESP-NOW ảo; lưu cấu hình mới nhất, MAC chuẩn hóa, trạng thái chạy, bộ đếm và nguyên nhân lỗi từng node; định tuyến unicast/broadcast; so LMK/PMK; khóa theo người gửi để giữ thứ tự.
- `runner.py`: `send_link` nhận hai loại tin ESP-NOW qua validator nội bộ; allowlist browser `validate_input` giữ nguyên, không nhận `espnow_rx`/`espnow_sent`.
- `server.py`: nối vòng đời Runner với radio; reset khi Run lại hoặc đổi/xóa node/dự án; đóng task khi shutdown; trả 409 đúng câu cho Run và Grade, kể cả nguồn một board; gửi snapshot radio cho WebSocket mới; giữ nguyên metadata runtime.
- `clients.py`: coi `radio_status` là sự kiện điều khiển cần giữ khi hàng đợi browser đầy, giống `link_status`.
- `tests/test_phase_g4a.py` (mới): firmware giả qua stdin/stdout thật của Runner và test ví dụ runtime có điều kiện.
- `REVIEW_G4A_REPORT.md` (file này).

## Hành vi đã triển khai

- Trạm nhận phải đang chạy, bật ESP-NOW và cùng kênh. Stop/error rời mạng ngay; giữ cấu hình để báo đúng tên node dừng. Run lại xóa cấu hình, bộ đếm và `last_fail` của node đó.
- Broadcast không quay lại người gửi, fan-out tới các trạm đủ điều kiện; broadcast mã hóa không giao. Broadcast luôn trả thành công như hợp đồng.
- Unicast chỉ giao tới một MAC. Mã hóa yêu cầu peer hai chiều bật `enc`, LMK bằng nhau và PMK bằng nhau. Lỗi nêu board dừng/chưa bật, hai kênh cụ thể, khóa LMK/PMK hoặc MAC không tồn tại.
- Tin `espnow_sent` không đợi WebSocket, log hoặc timer trạng thái. Broadcast trả callback trước fan-out. Mỗi lần ghi pipe có ngân sách chờ 2 ms; unicast nhận + phản hồi có ngân sách I/O danh nghĩa 4 ms. Receiver không nhận được trong ngân sách thì báo thất bại.
- `radio_status` chỉ broadcast khi snapshot thay đổi, cách nhau ít nhất 200 ms. WebSocket mới nhận snapshot trực tiếp, độc lập giới hạn broadcast.
- `bus_log` dùng trực tiếp `router.buses.log`, chung cơ chế G3: tối đa 200 mục/giây/bus, gom 100 ms, đếm `dropped`. Bus `espnow` có `t`, `from`, `dst`, `to`, `hex`, `enc`, `ok`.
- Chặn phát nguyên tin cấu hình/gói radio ra browser; browser xem các trạng thái/log đã giới hạn. Firmware không được giả `radio_status`.
- POST `/api/project/system` giữ nguyên `system` runtime, gồm `mac`, `radio` và `system.radio`. Thêm GET cùng đường dẫn để đọc snapshot metadata từ lần POST system hoặc đồng bộ Run/analyze thành công gần nhất; trước đó trả danh sách node rỗng.

## Test đã viết

10 hàm test, trong đó 9 test dùng firmware giả/đơn vị/API và 1 test runtime có điều kiện:

1. Unicast: đúng payload, MAC nguồn/đích, RSSI −40, không fan-out; đếm tx/rx; đo 20 lần callback, kiểm `< 10 ms`.
2. Node dừng, khác kênh, sai MAC và deinit: callback FAIL, đúng câu `last_fail`, không nhận gói.
3. Broadcast hai receiver, không echo; broadcast mã hóa không giao nhưng callback OK; bỏ qua node tắt/khác kênh.
4. Cùng LMK/PMK nhận được; lệch LMK, PMK hoặc thiếu peer đối ứng đều FAIL.
5. Thứ tự 100 gói và 100 callback; schema log; flood 400 mục xác nhận giữ 200, dropped 200 qua limiter G3.
6. UI/log chậm không cản callback; nhịp trạng thái; reset Run; bỏ node khi đổi dự án.
7. API Run/Grade trả 409 chính xác; POST/GET chuyển metadata; snapshot WebSocket mới; browser allowlist từ chối tin radio.
8. 409 cho dự án một board có `radio: true`.
9. Cấu hình/gói sai kiểu, hex lỗi, gói >250 byte bị bỏ qua; pipe nhận chậm không giữ callback tới hết thời gian chờ ghi thông thường.
10. `examples_multi/05_espnow`: chỉ bật khi runtime cung cấp ví dụ, `radio` và `mac`; chạy các node và xác nhận có rx/log giao thành công. Nếu chưa có thì `skipif` với lý do `runtime G4a chưa có`.

## Kết quả và độ trễ

**Chưa chạy Python hoặc pytest**, đúng yêu cầu trong prompt/brief về sandbox Access denied; không thử lại launcher. Đã rà thủ công cú pháp, nhánh logic, vòng đời và các chỗ tích hợp.

Chưa có số đo thực nghiệm. Test in `ESPNOW_LATENCY_MS` với min/max/mean/samples; không coi ngân sách 4 ms là kết quả đo. Cần Claude chạy:

```text
pytest -s bridge/tests/test_phase_g4a.py
pytest bridge/tests
```

## Điểm cần đối chiếu với spec và chưa tự kiểm

- Mục tiêu callback ≤5 ms đã có đường xử lý không phụ thuộc UI và giới hạn chờ I/O, nhưng chưa chứng minh bằng đo. Asyncio/Windows có thể thức dậy muộn; callback `<10 ms` và tỷ lệ giao gói trong test firmware giả cần được kiểm chứng trên máy chạy test. Timeout có thể xảy ra do pipe nghẽn; chưa kiểm chứng trên firmware thật.
- GET system là snapshot metadata đã biết; POST vẫn là API phân tích files hiện hữu. GET không tự phân tích một dự án chưa được gửi lên bridge.
- Chưa xác nhận runtime G4a sẵn sàng hoặc chạy ví dụ thật; test tự phát hiện khi Claude chạy. Không suy diễn kết quả test có điều kiện.
- Chưa chạy hồi quy G1–G3/H1 hoặc nghiệm thu UI bằng chuột. Không khẳng định test cũ xanh. Phần H1 chỉ giữ nguyên và đi qua server như trước.
