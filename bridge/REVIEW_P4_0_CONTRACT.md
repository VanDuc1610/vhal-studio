# Góp ý hợp đồng P4.0 — góc nhìn bridge

Ngày: 04/12/2026. Người góp ý: Codex.

Phạm vi: dự thảo v1 mục 42 của `PROJECT_SPEC.md`, đối chiếu mục 25.4, 32.4, 33.4 và 35; đọc tĩnh các đường runner, client, bus router, server và bộ chấm hiện có. Đây là đề xuất để Claude chốt, chưa thay đổi hợp đồng hay code.

## 1. Kết luận

Nền một bus SPI/node, mỗi loại một thiết bị và chuyển nguyên `spis` từ runtime phù hợp với bridge. Cần làm rõ trước khi viết brief: đơn vị giao dịch log; định danh bus không phụ thuộc dây liên board; quy tắc giới hạn và `dropped`; vòng đời/snapshot MAX7219; danh tính cache MCP3008; schema điều kiện chấm.

Hai câu trả lời chính:

- **Q1:** giữ stdout sự kiện, runtime tự gom log SPI; bridge kiểm tra, đổi schema, gắn node tin cậy và bảo vệ giới hạn đầu ra. Bộ gom hiện có chưa tự hỗ trợ `spi_log`.
- **Q3:** P4.0 dùng điều kiện ảnh hex chuẩn, thêm ví dụ minh họa cho lab; chưa cần thêm `bar`. Cần chốt chính xác vị trí điều kiện trong `expect` và cách xử lý chưa có khung.

## 2. Bus log: các điểm cần chốt

### 2.1. SPI local không có `link_status.bus.id`

Mục 25.4 gắn bus log với `link_status.bus.id` của dây liên board. SPI P4.0 chỉ nối linh kiện trong một node, không có dây liên board để `BusRouter.rebuild()` tạo nhóm. `bridge/buses.py` hiện chỉ tạo nhóm I2C/CAN khi có dây phù hợp; không thể đưa SPI qua nguyên cơ chế này rồi chờ có bus.

Đề xuất ghi ngoại lệ riêng cho SPI: id `spi-<node>-<port>` tồn tại độc lập với `link_status`; UI nhận diện bus từ `bus_log` đầu tiên hoặc metadata SPI tùy chọn. Không tạo dây giả hay đổi schema I2C/CAN đã chốt. Chốt bus chưa có giao dịch có cần xuất hiện trong bộ chọn không; nếu có, runtime phải cung cấp port đã resolve trước giao dịch đầu tiên.

`node` và `from` phải do bridge lấy từ runner sở hữu stdout, không tin trường runtime tự khai. Giữ id ổn định trong một Run; hủy buffer cũ khi Run mới/xóa node. Chốt tên port chuẩn cho ESP32 khi wiring chỉ có `sck/miso/mosi`: log vẫn phải có port thật (`VSPI/HSPI/FSPI`), không suy từ danh sách hard-code ở bridge.

### 2.2. Một item là một lần gọi API hay một khung CS?

42.4 định nghĩa khung từ CS xuống đến CS lên, nhưng 42.5 chưa nói item tương ứng khung đó hay từng `vhal_spi_xfer()`. Một firmware có thể giữ CS thấp qua nhiều `SPI.transfer()`; MAX7219 chỉ chốt khi CS lên.

Đề xuất một item cho một lần gọi `vhal_spi_xfer()`; tài liệu nói rõ item log không nhất thiết là khung chốt thiết bị. Nếu chọn một item/khung CS thì phải quy định: dữ liệu gom qua nhiều API, thay mode/hz giữa khung, khi CS không bao giờ lên, và giới hạn bộ nhớ. Dù chọn cách nào, chỉ giữ tối đa 64 byte TX/RX để hiển thị, tiếp tục đếm tổng byte bằng `len`; không tích lũy toàn bộ khung dài trong RAM để rồi mới cắt.

### 2.3. Chuyển schema phải bảo toàn thông tin

Ánh xạ tối thiểu đề xuất:

| Runtime | Browser | Quy tắc |
| --- | --- | --- |
| `bus` | `bus` | Ghép `spi-<node>-<port>` từ port hợp lệ và node của runner |
| `items[].t` | `items[].t` | Giữ mốc ms ảo của runtime; ghi rõ khác log I2C/CAN hiện dùng monotonic thực |
| runner | `items[].from` | Node nguồn tin cậy |
| `dev` | `items[].to` | Giữ `null` khi không có thiết bị được chọn |
| `tx` | `hex` | Hex TX, không đổi nghĩa trường `hex` của I2C/CAN |
| `rx/cs/mode/hz/len` | cùng tên | Giữ `len` khi bị cắt; mẫu hiện tại 42.5 đang bỏ sót `len` |
| `dropped` | `dropped` | Chuyển cả khi `items` rỗng |

Trường hợp hai CS khác nhau cùng thấp ở 42.4 chưa biểu diễn được bằng một `dev` và một `cs`. Cần chốt biểu diễn, ví dụ thêm trường tùy chọn `selected: [{dev, cs}, ...]`, giữ `dev/cs` cho trường hợp một thiết bị. Không dùng `null` chung cho cả không chọn và xung đột mà không có dấu phân biệt. Không cần thay schema I2C/CAN.

Shim có thứ tự bit ở 42.4 nhưng chữ ký `vhal_spi_xfer(..., mode, hz)` và log chưa chỉ ra truyền thứ tự bit ở đâu. Đề nghị chốt nguồn thông tin này, và cân nhắc trường log tùy chọn `bit_order` để giải thích cảnh báo LSB-first. `mode` vẫn chỉ 0..3.

### 2.4. Giới hạn tốc độ, `dropped` và Q1

`Runner._stdout()` hiện phát tiếp sự kiện chưa nhận diện; chỉ WS2812 có validator/timer riêng. `Client.enqueue()` gộp OLED/GPIO/PWM/WS2812; không gộp `bus_log`. `BusRouter.log()/flush_logs()` mới có giới hạn 200 item/giây/bus và nhịp gom 0,1 s cho log I2C/CAN do bridge tự tạo. Vì vậy đổi tên `spi_log` đơn thuần chưa cung cấp cùng cơ chế giới hạn.

Đề xuất phân công:

1. Runtime gom ≤10 tin/giây và ≤200 item/giây/**bus**, dùng thời gian thực monotonic để chương trình native chạy nhanh không làm tràn stdout. `t` của item vẫn là thời gian mô phỏng. Phát đợt cuối khi nguồn ngừng, và khi chỉ có số bỏ tăng.
2. Bridge kiểm schema và áp trần bảo vệ theo `(node, port, thế hệ Run)`. Luồng đúng hợp đồng được chuyển ngay, không cần thêm một tầng luôn chờ 100 ms. Luồng quá mức có buffer hữu hạn và timer đợt cuối; không sleep trong vòng đọc stdout, không giữ khóa input khi chờ timer/socket.
3. Chốt `dropped` là số **item**, tính từ lần phát trước, không phải tổng tích lũy. Nếu bridge cũng bỏ item, cộng số bỏ tại bridge với số runtime báo đúng một lần. Khung chỉ có `dropped > 0` vẫn phải đến UI. Không cộng byte bị cắt vào số item bỏ.
4. Sự kiện log là lịch sử: không gộp kiểu thay bằng tin mới nhất như ảnh LED. Hàng đợi client hiện có thể bỏ sự kiện không critical khi quá tải; phải nói rõ `dropped` tính tới đâu. Nếu yêu cầu phản ánh cả mất tại client thì cần bộ đếm riêng từng client, không thể coi bộ đếm runtime/runner đã bao phủ.

Validator log cần chốt: `items` là mảng có trần; item là object; `t` nguyên không âm; `mode` nguyên 0..3; `hz` nguyên dương; `dropped` nguyên không âm; không nhận bool thay số; `tx/rx` là hex chẵn tối đa 128 ký tự, chiều dài phù hợp; `len` là tổng số byte trước cắt. Quy định bỏ item sai hay bỏ cả batch; đề xuất bỏ item sai, giữ thứ tự item hợp lệ và cảnh báo có giới hạn. Dùng kiểm nguyên tử riêng cho tin input MCP3008, không áp dụng cách bỏ từng item này cho input.

Giữ stdout là hợp lý nếu trần được áp trước khi ghi stdout; không cần kênh truyền mới hoặc phụ thuộc mới. Cần test flood để xác nhận log không làm input tới stdin trễ quá mức đã chọn, có thể dùng mốc ≤100 ms thực như mục 35.5.

## 3. MCP3008: cache, replay và đồng bộ UI

Luật kiểm 42.5 kế thừa 32.4/33.4 là phù hợp: có ít nhất một kênh, số nguyên thật 0..5500, bool/float/chuỗi bị từ chối, một kênh sai bỏ cả tin; trường vắng giữ nguyên. Nên ghi rõ trường lạ bị bỏ hay làm tin sai; đề xuất chỉ lấy trường được hỗ trợ như validator cảm biến I2C hiện tại.

42.5 mới nói xóa khi mất part, còn 42.7/42.9 nói đổi đấu dây. Cần định nghĩa danh tính để hai bên viết test giống nhau. Đề xuất giữ cache khi `(board, port hoặc bộ chân SPI đã resolve, cs)` không đổi; đổi board/bus/chân SCK-MOSI-MISO/CS hoặc bỏ part thì xóa cả 8 kênh và pending của danh tính cũ, phát `input_state` mới. Đổi riêng `count` MAX7219 không reset MCP3008. Chốt thêm việc đổi Vref: đề xuất giữ điện áp mV đã đặt, vì đó là nguồn đo vật lý; runtime tự áp Vref mới khi chuyển đổi. Nếu chọn reset thì ghi riêng vào hợp đồng.

Cache là map thưa chỉ chứa kênh đã đặt, gồm cả giá trị **0** đặt rõ; `{}` biểu thị chưa đặt, runtime mặc định 0. Replay sau `ready` đầu tiên, **trước `sync`**, dưới khóa input như 32.4. Nhận input hợp lệ khi Stop cũng cập nhật cache và broadcast `input_state`, không phụ thuộc ghi stdin thành công. Server bỏ `node` trước khi gửi firmware.

Cần chốt input khi chưa lắp MCP3008. Đề xuất bỏ tin, không tạo cache/pending như DS18B20 mục 35.3; kiểm dựa trên wiring đã resolve, không suy scene. Không đưa MCP3008 vào `I2C_SENSOR_FIELDS` chỉ để tái sử dụng code: các nhánh xóa cache hiện đọc `wiring.i2c`, còn part mới nằm ở `wiring.spi`.

Schema wiring đã resolve nên công bố rõ nơi chứa chân SPI/CS/Vref để bridge so danh tính. `spis` là tùy chọn: thiếu thì chuyển nguyên trạng, không tự thêm `{}`, không hard-code danh sách board/chân. Quy tắc bỏ khóa `spi` rỗng phải nằm trong runtime chuẩn hóa dự án như P3; bridge kiểm byte trên cùng fixture v8 không có SPI, không suy rằng mọi dự án legacy đều tự nhiên bất biến khi thay catalog.

## 4. MAX7219: khác biệt với WS2812 và vòng đời

42.4 ghi runtime gom ≤30 tin/giây “như ws2812”, nhưng 35.3 đã chốt runtime WS2812 **không** giới hạn để bộ chấm thấy mọi khung; bridge mới giới hạn browser. 42.5 ghi “không cache (như ws2812)” cũng không khớp 35.3: WS2812 hiện có snapshot khung cuối trong runner. Đây là hai chỗ cần sửa diễn đạt ở dự thảo P4.0, không thay hành vi WS2812 đã chốt.

Đề xuất MAX7219 theo đường ảnh WS2812: runtime phát mọi ảnh/intensity thay đổi; bridge giữ một khung hợp lệ mới nhất, gộp browser ≤30 khung/giây với timer khung cuối, snapshot sau `status` khi kết nối lại. Đây là trạng thái output theo Run, không phải cache input phát lại firmware. Bộ chấm đọc đường runtime trước giới hạn browser. Nếu Claude chọn runtime tự giới hạn MAX7219 thì cần thừa nhận bộ chấm chỉ quan sát được các ảnh sau gom và quy định giữ ảnh cuối.

Chốt validator: `mods` dài đúng `count` 1..4 của wiring; mỗi module có `rows` đúng 16 hex chữ thường và `intensity` nguyên 0..15; `ts` nguyên không âm theo ms ảo. Khung lỗi bị bỏ toàn bộ, giữ ảnh hợp lệ trước, cảnh báo có giới hạn. Không tự cắt/đệm khung tại bridge.

Vòng đời còn thiếu: Run mới xóa ảnh cũ; đổi board/bus/CS/count hoặc bỏ part xóa snapshot và hủy timer; callback Run cũ không được phát vào Run mới. 42.8 đã chọn Stop tắt hết, khác WS2812 giữ ảnh để xem. Cần Claude/Gemini xác nhận và ghi rõ nếu MAX7219 cố ý khác: khi Stop thì snapshot cho kết nối mới là ảnh đen hay ảnh cuối? Đề xuất thống nhất giữ ảnh cuối như 35.3 để kiểm bài sau Stop, nhưng đây chỉ là góp ý dự thảo, chưa thay UX.

## 5. Bộ chấm và Q3

Đề xuất chốt schema đầy đủ:

```json
{"initial":{"mcp3008":{"ch0":1650}},"steps":[{"mcp3008":{"ch1":825}},{"expect":{"max7219":{"mod":0,"rows":"f0f0f0f0f0f0f0f0"}}}]}
```

`initial.mcp3008` và bước input dùng chung validator với WS, bắt đầu mỗi test bằng process riêng và các kênh 0; không lấy cache UI. Điều kiện dùng `expect.max7219`, không diễn giải object output như một input. `mod` nguyên không bool, 0-based và `< count` của wiring bài; `rows` đúng 16 hex theo thứ tự hàng đã định; so chính xác 8 byte. Chưa có khung hợp lệ thì chưa đạt, kể cả mong ảnh đen. Khi engine thiếu `max7219`/`mcp3008` mà bài cần thì báo không hỗ trợ, không chấm thành sai. `intensity` có cần chấm không phải nói rõ; đề xuất chưa chấm ở P4.0 vì điều kiện hiện chỉ yêu cầu ảnh.

**Q3:** hex đủ xác định cho P4.0 và độc lập hướng vẽ của thư viện. `bar:4` chưa định nghĩa cột trái/phải, hàng nào sáng, module nào và ảnh ngoài thanh có được sáng không; thêm lúc này dễ tạo nghĩa mơ hồ. Trong hướng dẫn lab, minh họa “4 cột trái sáng” = `f0f0f0f0f0f0f0f0` cho module 0 (D7 bên trái). Nếu cần dạng `bar` về sau, mở rộng tùy chọn và chuẩn hóa về cùng ảnh hex; không thay nghĩa điều kiện đã có.

Ca native ở 42.7 cần chỉ rõ Vref=3300 mV, `ch0=1650` → 512, ảnh mong đợi và thời điểm chờ. “4 cột sáng” chưa đủ để assert hex nếu không chốt trái/phải và ảnh có áp scan-limit/shutdown. Nên dùng luôn ảnh chuẩn của ví dụ được runtime công bố.

## 6. Kiểm thử đề xuất cho brief

- MCP3008: biên 0/5500, bool/float/âm/quá trần, tin rỗng, một kênh sai không đổi kênh khác; cập nhật từng phần; 0 đặt rõ được replay trước `sync`; input lúc Stop; node độc lập; đổi danh tính xóa cache/pending và broadcast; thay riêng MAX7219 không xóa ADC.
- Log: hai node cùng port không trùng id; SPI local không cần link liên board; không chọn thiết bị; xung đột hai CS; giữ `len/rx/dropped`; chỉ có dropped; hex sai/batch quá lớn; trần theo bus và thời gian thực; đợt cuối; restart không phát log cũ; hồi quy schema I2C/CAN.
- MAX7219: count 1/4, hex/intensity/ts sai, ảnh cuối sau burst, kết nối lại khi firmware đứng yên, Run/Stop/reset theo quyết định được chốt; bộ chấm thấy ảnh ngắn trước khi bị thay; client chậm không chặn input.
- Chấm: initial/bước input, mod ngoài count, chưa có khung khác ảnh đen, khung sai không ghi đè khung đúng, engine thiếu feature; fixture dự án v8 không SPI giữ byte.

## 7. Báo cáo lượt góp ý

- Tệp tạo/sửa duy nhất: `bridge/REVIEW_P4_0_CONTRACT.md`.
- Test: không viết/chạy trong lượt review; không chạy venv, emulator hay Chrome. Các ca ở mục 6 là đề xuất cho brief triển khai, chưa phải test đã tồn tại.
- Không sửa code, không chạy Git, không tải phụ thuộc. Không có điểm lệch khỏi yêu cầu review.
- Các điểm thuộc runtime/UI đã nêu ở trên để Claude xử lý: schema log/port/wiring đã resolve, giới hạn phát ảnh runtime, vòng đời Stop và hiển thị bus local. Đây là thiếu sót/rủi ro của dự thảo, chưa kết luận là lỗi triển khai của agent khác; không sửa hộ.
