# Góp ý hợp đồng P3 — phía bridge

Ngày: 01/12/2026. Cơ sở: mục 35 của `PROJECT_SPEC.md`, đối chiếu tĩnh `runner.py`, `server.py`, `clients.py`, `grade.py`. Chỉ đề xuất hợp đồng; chưa triển khai, chưa chạy test. P2c tiếp tục hồi quy độc lập.

## 1. Định danh và cấu hình phải chốt

- Giữ `onewire: {pin, sensors}` và `ws2812: {pin, count}`; runtime trả wiring đã resolve, giới hạn và `features` cho bridge. Chốt khóa policy cho giới hạn 4 cảm biến/64 LED; `max: 1` là một bus/dải mỗi node, không phải một cảm biến/LED. Thiếu khóa nghĩa là không lắp; không tự thêm part vào dự án v7.
- `ds18b20.id` là chỉ số 0-based trong **node**, không phải thứ tự tìm thấy trong một lần Search ROM. Câu “ROM tăng dần (giống Search ROM)” chưa xác định cách so byte/bit. Đề xuất id=i gắn cố định serial=1+i; runtime công bố bảng `{id, rom}` dùng chung UI, bridge, bộ chấm. Chốt biểu diễn đủ 8 byte, thứ tự byte và CRC; `28-000000000001` chỉ là nhãn hiển thị, không thay ROM đầy đủ. Không đổi id theo thứ tự firmware duyệt bus.
- Pin hai part tham gia kiểm xung đột wiring; nhiều DS dùng chung một mục `onewire`, không phải nhiều driver MCU. Đổi board cũng làm đổi danh tính cache. Renode thiếu `ws2812` phải được báo rõ khi Run/chấm có yêu cầu tính năng đó, không âm thầm dùng khung giả.

## 2. Tin DS18B20, cache và replay

```json
{"type":"ds18b20","node":"main","id":1,"temp":-10000}
```

- `id`, `temp` phải là số nguyên thực sự, không nhận bool/số thực/chuỗi; miền giao thức id=0..3, temp=−55000..125000 m°C. Khi có wiring đã resolve, chỉ nhận id < sensors; không lắp part thì bỏ tin. Sai tin không đổi cache, pending hay stdin. Server chọn runner rồi bỏ `node`, chỉ chuyển payload đã chuẩn hóa.
- Cache riêng từng id, không dùng cache scalar `temp_mc` hoặc cache I2C. Đề xuất `input_state.ds18b20` chứa đúng `sensors` số nguyên, mặc định 25000; không lắp thì `[]`. Đây là nhiệt độ môi trường, không phải scratchpad 85 °C sau reset. Không lượng tử hóa giá trị browser tại bridge.
- Stop/Run cùng `(board, onewire.pin, sensors)` giữ cache. Đổi pin/số cảm biến/board hoặc bỏ part thì reset **toàn bus** về mặc định như mục 35.3; không giữ phần đầu mảng khi giảm/tăng số cảm biến. Không lẫn cache giữa node.
- Cần chốt ngoại lệ input lúc dừng: Runner hiện giữ input pending qua thay wiring. Đề xuất P3 chỉ giữ pending đã gắn đúng danh tính bus mới; nếu chưa biết cấu hình mới thì reset và để UI gửi lại sau cập nhật cấu hình. Không cho id cũ tự áp sang bus mới. Lỗi build/spawn không tiêu thụ pending hợp lệ.
- Sau `ready` đầu tiên, replay toàn bộ cảm biến đang lắp theo id trước `sync`, dưới cùng khóa input; không chỉ replay giá trị khác mặc định. Broadcast `input_state` sau input được chấp nhận, kể cả khi firmware chưa chạy. Không dùng kết quả ghi stdin để quyết định input có hợp lệ: `send()` hiện có thể cập nhật cache rồi trả False.

## 3. WS2812: payload và tốc độ phát

```json
{"type":"ws2812","pixels":"ff0000 00ff00 000000","ts":120}
```

- Chốt chuỗi chuẩn: hex ASCII chữ thường, mỗi LED đúng 6 ký tự, một dấu cách giữa LED, không khoảng trắng đầu/cuối; đúng `count` LED. Dài tối đa `7*64-1 = 447` ký tự pixels. Bridge kiểm kiểu/độ dài trước khi tách; bỏ nguyên khung sai, giữ khung hợp lệ trước đó; cảnh báo có giới hạn tần suất. Không tự cắt/đệm khung. Tin RGB đã giải GRB, bridge không đảo lại kênh.
- `ts` đề xuất giữ đơn vị ms của đồng hồ mô phỏng, không thay bằng lúc gửi browser. Chốt timestamp là lúc chốt khung; clock mới mỗi Run. Giới hạn **30 fps dùng monotonic thực** ở bridge, độc lập tốc độ mô phỏng. 33 ms cho phép hơn 30 fps: dùng chu kỳ tối thiểu 1/30 giây; chỉ một pending frame/node, thay bằng khung mới nhất.
- Phải có timer phát khung cuối khi firmware ngừng phát, kể cả khung tắt; không chỉ kiểm thời hạn khi nhận khung tiếp. So trùng theo pixels, không theo `ts`. Cập nhật trạng thái khung ngay khi nhận hợp lệ; gộp chỉ tại đường ra browser. Hiện `Client` chỉ gộp OLED/GPIO/PWM: cần thêm WS2812 theo node và giữ ranh giới tin điều khiển.
- Hai tầng runtime/bridge cùng giảm tốc có thể làm chậm thêm một chu kỳ. Chốt ngân sách trễ đầu-cuối; không sleep trong vòng đọc stdout, không giữ khóa input khi chờ timer/socket. Hủy timer và pending theo thế hệ Run khi restart/xóa node để khung cũ không lọt sang Run mới.

## 4. Snapshot và vòng đời output

- Snapshot node dùng cùng tin `ws2812` có `node`, lấy **khung hợp lệ mới nhất**, kể cả còn chờ timer. Tích hợp vào `Runner.output_events()` và snapshot `/ws` hiện có; đăng ký client ngay sau snapshot để không bỏ sót cập nhật.
- Đề xuất mỗi Run reset dải về đen đúng `count`, runtime phát khung khởi tạo trước xác nhận `sync`. Stop giữ khung cuối để xem kết quả, nhưng hủy tác vụ phát trễ; Run mới/đổi pin/count/board phải xóa khung cũ và công bố reset. Bỏ part thì xóa snapshot; UI xóa dải theo cấu hình mới.
- Input snapshot chỉ giữ nhiệt môi trường; output snapshot chỉ giữ dải RGB. Bridge không cache/replay scratchpad, quá trình Convert hay khung LED vào firmware.

## 5. Bộ chấm: tránh mất khung do gộp

```json
{"initial":{"ds18b20":{"0":25000,"1":30000}}}
{"ds18b20":{"id":0,"temp":30000}}
{"expect":{"ws2812":3,"rgb":"ff0000","tol":8}}
```

- Đề xuất `initial.ds18b20` là map id chuỗi → m°C; action và initial cùng validator/đơn vị, kiểm id và LED theo wiring của bài. `ws2812` là chỉ số LED 0-based; `rgb` đúng 6 hex, `tol` nguyên 0..255, mặc định 0; đạt khi sai số tuyệt đối **cả ba kênh** ≤ tol. Khung chưa biết hoặc sai không được coi là đen.
- Mỗi test dùng process/trạng thái riêng: môi trường mặc định 25000 m°C cho mọi cảm biến, dải reset tắt; không lấy cache UI. Gửi initial trước `sync`. Cập nhật đồng thời validation, action, đọc output, đánh giá và mô tả lỗi; `VFirmware` hiện đi đường riêng với Runner.
- Giảm tốc browser không được giảm độ chính xác bộ chấm. Đề xuất runtime cho đường chấm nhận mọi khung đã chốt; nếu vẫn gộp, bắt buộc flush khung cuối trước mọi xác nhận bước thời gian/`sync`, dùng đồng hồ ảo và không chờ timer thực. Cần chốt cơ chế này với runtime trước triển khai: bridge không khôi phục được khung runtime đã bỏ.
- Chốt thời điểm lấy nhiệt: đề xuất chụp môi trường khi bắt đầu Convert, cập nhật scratchpad khi hoàn tất; input giữa Convert áp cho lần kế tiếp. 25 °C môi trường không bỏ qua trạng thái scratchpad 85 °C ban đầu. Bộ chấm phải chờ đủ Convert trước khi so LED phụ thuộc nhiệt.

## 6. Nghiệm thu đề xuất sau khi hợp đồng chốt

Kiểm nhẹ theo nhóm khi P3 mở: id biên/sai kiểu và hai node độc lập; đổi pin/count/board, input offline và ready race; snapshot khi còn pending, khung tắt cuối, restart không rò khung; 64 LED với nguồn phát dồn, client chậm và queue hữu hạn; bộ chấm bắt đúng sai GRB, tol biên và Convert chưa xong. Đề xuất kiểm ưu tiên input bằng nguồn khung có tải cố định: mọi input hợp lệ tới stdin trong ≤100 ms thực ở môi trường test chuẩn, đồng thời đo fps/trễ khung cuối. Đây là ngưỡng cần thống nhất, chưa phải kết quả đo.

Ưu tiên chốt: bảng id/ROM; pending khi đổi bus; clock/flush khung cuối cho bộ chấm; reset và snapshot dải. Bốn điểm này ảnh hưởng trực tiếp cả runtime, bridge và UI.
