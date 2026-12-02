# Góp ý hợp đồng P2c — phía bridge

Ngày: 30/11/2026. Cơ sở: mục 34 (DỰ THẢO) của `PROJECT_SPEC.md`, đối chiếu mã hiện có trong `bridge/runner.py`, `server.py`, `grade.py`, `configuration.py`, `links.py`, `build_cache.py` và phần cấu hình runtime trong `c-runtime/project/project.py`. Đây là rà soát tĩnh và đề xuất hợp đồng; chưa triển khai, chưa chạy test hoặc xác nhận hành vi chip bằng datasheet. Các tên trường mới dưới đây cần Claude/Gemini thống nhất trước khi lập trình.

## 1. Các quyết định cần chốt

1. Phân biệt **slot linh kiện** với **địa chỉ chân điện**. `btn.id`, `servo.id` và `gpio.pin` hiện là chỉ số, không phải tên chân MCU. Không thay trực tiếp `gpio.pin` bằng chuỗi mở rộng.
2. Chỉ đặt servo MCU vào `servo`; chỉ đặt servo PCA vào `servo_ext`. Sửa ví dụ `"servo":["PCA0:0",…]` của mục 34.1 cho thống nhất với khóa mới.
3. Công bố danh sách module MCP/PCA trong `vhal.json` và plan đã resolve, cùng quy tắc đánh số, bus, địa chỉ, giới hạn module. Chuỗi `MCP0:GPA3` một mình chưa đủ để định danh thiết bị.
4. Giữ tin `btn` cho nút và bốn part số P1 nối MCP. Cache giữ trạng thái nhấn logic; firmware giải mức điện, GPPU/IPOL và ngắt.
5. Cache nút phải phụ thuộc cấu hình module được tham chiếu, không chỉ chuỗi chân. Đổi địa chỉ/bus module mà giữ `MCP0:GPA3` vẫn phải làm mất hiệu lực cache cũ theo quy tắc wiring.
6. Mọi slot, module, cache và output đều thuộc một node. Không suy ra node từ tiền tố MCP/PCA.

## 2. Bằng chứng từ bridge hiện tại

| Đường đi | Hiện trạng và hệ quả với P2c |
| --- | --- |
| `runner.validate_input` | `btn` nhận `id` nguyên trong `slot_limit("buttons")`, `state` nguyên 0/1; trả payload đã bỏ `node`. Có thể dùng nguyên giao thức này cho MCP. |
| `Runner.input_state`, `send`, `_stdout` | Nút được lưu trong mảng `buttons`; phát lại các nút có state khác 0 sau `ready`, trước `sync`. Không có cache input riêng cho module mở rộng. |
| `Runner.configure_inputs` | So từng phần tử `buttons` và reset slot đổi; bảo vệ input đặt lúc không có firmware sống. Chưa theo dõi danh tính module MCP mà chuỗi chân tham chiếu tới. |
| `grade.Firmware._apply` | Nhánh `gpio` và `pwm` so sánh `0 <= ev["pin"] < slot_limit("leds")`. Chuỗi pin mới sẽ gây lỗi kiểu dữ liệu. Servo chỉ được lưu nếu `id` nằm trong mảng có kích thước `slot_limit("servo")`. |
| `grade.validate_condition`, `run_step` | Điều kiện GPIO/PWM và action `btn`/`press` dùng chỉ số slot; servo dùng chỉ số và khoảng góc. Chấm bài gửi thẳng qua `Firmware`, không dùng cache của Runner. |
| `server` | Runner riêng từng node; server chọn node rồi chuyển input. Snapshot ban đầu có `input_state`; broadcast sau input hiện không bao gồm `btn`. Cần quyết định rõ nếu P2c yêu cầu đồng bộ nút giữa các tab ngay khi đang thao tác. |
| `ConfigTracker` | Telemetry `gpio_cfg`/`pwm_cfg` dùng khóa pin chuỗi nhưng chuyển tiếp cho runtime làm báo cáo. Nhận được chuỗi không đồng nghĩa runtime đã hiểu chân mở rộng. |
| `links.Router` | Định tuyến tín hiệu giữa node dựa vào cấu hình chân, mức điện và tin `pin`. Không tự động coi output LED theo slot là tín hiệu liên node. |
| `build_cache.runtime_key` | Hash nguồn runtime, profile, rules, compiler và flags. Cache object biên dịch khác cache trạng thái input; không dùng nó để lưu thanh ghi MCP/PCA qua Run. |

## 3. Đề xuất cụ thể cho `vhal.json`

Đề xuất thêm mảng module dưới khóa `i2c` hiện có; dùng lại bus/SDA/SCL chung của node trong P2c. Ví dụ dưới đây là **phần wiring**, các khóa khác của dự án giữ theo schema đang có:

```json
{
  "i2c": {
    "bus": 1,
    "sda": "PB9",
    "scl": "PB8",
    "mcp23017": [
      {"address": 32, "inta": "PA0"},
      {"address": 33}
    ],
    "pca9685": [
      {"address": 64}
    ]
  },
  "leds": ["PA5", "MCP0:GPB0", "PCA0:5"],
  "buttons": [
    {"pin": "MCP0:GPA0", "active_low": true},
    {"pin": "MCP1:GPB7", "active_low": true}
  ],
  "servo": ["PA8"],
  "servo_ext": ["PCA0:0", "PCA0:1"]
}
```

- `MCPn` là phần tử n (0-based) trong `i2c.mcp23017`; `PCAn` tương tự trong `i2c.pca9685`, độc lập nhau và trong node đang xét. Không phải thứ tự toàn scene, địa chỉ I2C hay slot LED/servo. Mảng module không có phần tử rỗng; UI duy trì thứ tự và cập nhật tham chiếu cùng một lần khi xóa/sắp lại module.
- Đề xuất giới hạn P2c: tối đa 8 MCP và 8 PCA mỗi node trên bus chung; runtime công bố `LIMITS` theo key `mcp23017`, `pca9685`, `servo_ext`. Đây là lựa chọn phạm vi phần mềm, không phải giới hạn địa chỉ của PCA. Nếu chọn số khác phải chốt trước; bridge đọc policy, không hardcode.
- Giữ `leds <= 8`, `buttons <= 8` tính tổng chân MCU và chân mở rộng; `servo <= 2` chỉ MCU; đề xuất `servo_ext <= 16` **tổng mỗi node**, không phải 16 cho mỗi module. Nếu muốn 16/module, phải đổi đồng thời policy, mảng runtime, giao thức, UI và bộ chấm.
- `address` là số nguyên địa chỉ 7 bit, ví dụ 32 tương đương 0x20; JSON không dùng literal `0x20`. Không nhận bool/chuỗi/số thực. Hai thiết bị cùng địa chỉ trên cùng bus là lỗi dù khác loại; cùng địa chỉ ở hai node độc lập không phải lỗi.
- Chỉ nhận GPA0..GPA7/GPB0..GPB7 cho MCP, kênh 0..15 cho PCA; chuẩn hóa tên in hoa và dạng số không có số 0 thừa. Module phải tồn tại; không chuyển pin sai thành chân MCU hoặc âm thầm bỏ qua.
- Runtime kiểm năng lực: MCP nhận LED/nút/bốn part số P1; PCA nhận LED/servo. Không suy ra chân ADC, servo trên MCP hoặc nút trên PCA từ việc parser chấp nhận chuỗi.
- `inta`/`intb` tùy chọn là chân MCU hợp lệ, tham gia kiểm xung đột/EXTI. Không đưa INTA/INTB vào mảng `buttons`. `active_low` là cực tính linh kiện, không phải trạng thái thanh ghi IPOL hoặc GPPU.
- Một endpoint PCA không được vừa gán LED vừa gán servo. Chốt quy tắc nhiều linh kiện dùng chung chân: đề xuất P2c từ chối endpoint dùng lặp trong các mảng trên để tránh nhiều driver và mapping slot mơ hồ.
- OE, RESET, VCC/V+ và GND cần được mô tả trong schema điện/scene hoặc quy định mức mặc định nếu chưa hỗ trợ đấu tín hiệu. Không tự thêm chúng vào tin `btn`.
- Cấu hình cũ thiếu module/`servo_ext` được chuẩn hóa thành mảng rỗng; không tự đổi thứ tự servo cũ. `PARTS_VERSION = 7` là phiên bản danh mục; cần nói rõ riêng việc có đổi phiên bản file wiring hay không.

P2c nên giới hạn một bus I2C cho mỗi node như ví dụ. Nếu cho nhiều bus, thay bằng schema bus rõ ràng và thêm bus vào từng danh tính module; không để cùng `MCP0` có hai cách resolve.

Runtime trả `plan.wiring` đã chuẩn hóa và thông tin endpoint cho bridge, tối thiểu gồm loại module, index, bus, SDA/SCL, địa chỉ, kênh/chân. Bridge không đọc scene để tự tìm module hay chạy chân mở rộng qua hàm đổi tên chân MCU sang số. Đường serialize cấu hình xuống native/Renode/QEMU phải mã hóa endpoint có kiểu; không thể đưa nguyên chuỗi mới vào `pid()` hiện dùng cho MCU.

## 4. Tin output: giữ chỉ số slot, thêm endpoint

Đề xuất ưu tiên tương thích: `pin` của `gpio`/`pwm` tiếp tục là **slot LED dạng số**; thêm `endpoint` cho địa chỉ chân. Đây là đề xuất sửa câu “tin gpio có pin: MCP0:GPB0” ở 34.2.

```json
{"type":"gpio","pin":1,"endpoint":"MCP0:GPB0","val":1,"ts":120}
{"type":"pwm","pin":2,"endpoint":"PCA0:5","duty":50,"ts":130}
{"type":"servo","id":0,"us":1500,"ts":140}
{"type":"servo","bank":"ext","id":0,"endpoint":"PCA0:0","us":1500,"ts":140}
```

- Ba slot LED trong ví dụ wiring lần lượt là 0, 1, 2; kênh PCA5 không phải LED slot 5. `val` là mức logic điện 0/1, không phải bool “đang sáng”; cực tính LED do wiring/UI xử lý như hiện tại. `duty` giữ đơn vị giao thức PWM hiện có (phần trăm), không chuyển thành số đếm 0..4095.
- Servo thiếu `bank` là servo MCU, `id` trỏ `servo`; `bank:"ext"` trỏ `servo_ext`, `id` là slot trong mảng đó, không phải kênh PCA. Bank khác bị loại. Có thể thêm `bank:"mcu"` tường minh nhưng phải thống nhất cả bên phát và đọc.
- `endpoint` bắt buộc với output mở rộng; tùy chọn với output MCU cũ. Bridge đối chiếu mapping plan nếu cần định tuyến, không dùng nó thay slot bộ chấm. Không phát hai tin cùng sự kiện với hai kiểu `pin` khác nhau.
- Firmware phát `ts` theo đồng hồ ảo, đơn vị ms như bộ chấm hiện có. Server bổ sung `node` khi gửi browser; firmware không cần biết node. Không dùng thời gian máy chủ thay thời gian mô phỏng.
- MCP chỉ phát mức đầu ra hiệu lực: ghi OLAT khi chân còn input không được tự làm LED sáng. Cần phát lại khi IODIR đổi làm latch có hiệu lực. IPOL không được tự đảo latch output.
- PCA LED dùng PWM cho mức trung gian; `gpio` chỉ biểu diễn trạng thái tĩnh full-ON/full-OFF. Khi đổi chế độ phải cập nhật/xóa trạng thái PWM cũ để UI và bộ chấm không giữ duty lỗi thời. Không phát GPIO theo mọi cạnh PWM.
- Servo chỉ phát `us` khi có xung hợp lệ. Đề xuất mở rộng `servo` với `valid:0` và không có `us` khi đầu ra mất xung; tin cũ có `us` và thiếu `valid` được coi là hợp lệ. Bộ chấm xóa góc đã lưu khi `valid:0`, không biến full-OFF thành góc 0°. Cần cùng một quy tắc cho SLEEP/OE, full-ON/full-OFF và nguồn mất hiệu lực.

Nếu bắt buộc chọn `gpio.pin` là chuỗi, phải công bố đây là thay đổi phá tương thích và thêm trường slot bắt buộc cho mọi consumer. Phương án đó cần sửa đồng thời UI, bộ chấm, emulator, power và mọi bộ lọc output; không thể chỉ cho phép string trong parser.

## 5. Input nút MCP, cache và vòng đời Run

Giữ nguyên tin:

```json
{"type":"btn","node":"main","id":0,"state":1}
```

`id=0` trỏ `buttons[0]` của node, ở ví dụ là MCP0:GPA0. `state=1` là nhấn/kích hoạt, `state=0` là nhả. Bốn part số P1 dùng chung semantics này; không thêm loại input `mcp23017` để ghi thẳng GPIO/OLAT hoặc phát ngắt từ browser. Server chọn runner rồi bỏ `node` trước stdin firmware. Giữ kiểm số nguyên thực sự, không nhận bool; tin sai không đổi cache/pending.

Runtime chuyển trạng thái linh kiện sang driver điện tại chân MCP, xét `active_low`, kiểu tiếp điểm/open-drain và pull-up thực tế; sau đó cập nhật GPIO, IPOL, INTF/INTCAP và INTA/INTB. Đặt input không được sửa IODIR/GPPU thay chương trình. Khi thiếu pull-up, không tự coi nút nhả là mức 1 chắc chắn: cần chốt cách biểu diễn floating và H1 `no_pullup`. Khi chân bị cấu hình output, thay đổi nút không được ghi đè latch; runtime xử lý xung đột điện.

Đề xuất quy tắc cache:

- Dùng mảng `buttons` và snapshot hiện có, không thêm cache MCP song song. Stop/Run cùng cấu hình giữ trạng thái logic; thanh ghi module và output khởi tạo lại theo reset runtime mỗi Run, không phát lại từ cache UI.
- Khi Run, so danh tính slot đã resolve: `(board, pin MCU hoặc loại/index/chân module, bus/SDA/SCL/address, active_low)`. Đổi module/bus/địa chỉ/cực tính, xóa slot hoặc đánh số lại làm endpoint vật lý đổi thì reset slot bị ảnh hưởng; các slot còn nguyên giữ cache. Không chỉ so chuỗi `MCP0:GPA0`.
- GPPU/IPOL/IODIR do firmware ghi không phải wiring, không làm mất cache nút. Đổi đường INTA/INTB cần cập nhật runtime/router nhưng không nhất thiết xóa trạng thái nhấn nếu danh tính nút không đổi.
- Giữ ngoại lệ input đặt khi không có firmware sống: chỉ khôi phục đúng slot được đặt lúc dừng sau khi invalidation; Stop tự nó không tạo pending. Build/spawn lỗi không tiêu thụ pending; spawn thành công tiêu thụ như Runner hiện có. Không chuyển cache theo id instance scene.
- Sau `ready` đầu tiên, replay input trước `sync` dưới khóa input. Hiện chỉ replay state=1; điều đó đúng nếu reset `buttons` luôn là state=0 và runtime giữ driver ngoài trong lúc firmware cấu hình GPPU/IODIR về sau. Cần test cả state=0/active_low, không tự thêm replay mỗi lần ready hoặc tạo cạnh ngắt giả.
- Tab mới nhận snapshot theo node. Nếu muốn nút MCP đồng bộ ngay giữa các tab khi nhấn/nhả hoặc lúc dừng, bổ sung broadcast `input_state` sau `btn` hợp lệ, kể cả `Runner.send` trả False vì không có process. Không lấy boolean ghi stdin làm kết quả validation.
- Cache chỉ trong tiến trình bridge. Lưu/mở dự án, Undo/Redo và restart bridge cần UI gửi lại giá trị theo mapping mới; bridge không tự ghi cache vào `vhal.json`.

## 6. Chấm bài và nhiều node

Nút MCP và LED MCP/PCA giữ cú pháp theo slot hiện có:

```json
{"btn":0,"state":1}
{"press":0,"ms":100}
{"expect":{"gpio":1,"is":1}}
{"expect":{"servo":0,"min":80,"max":100}}
{"expect":{"servo_ext":0,"min":80,"max":100}}
```

Đề xuất thêm điều kiện `servo_ext` với cùng phép đổi `us` sang góc và khoảng 0..180 như servo cũ; `initial` không cần khóa MCP mới vì `initial.btn` đã gửi theo slot. `Firmware` thêm mảng trạng thái servo_ext lấy `slot_limit("servo_ext")`, chọn bank khi nhận output; góc chưa có xung hợp lệ là chưa biết và không đạt `expect`. Validation bước, mô tả báo cáo, đọc output và đánh giá điều kiện phải cập nhật cùng nhau. Không ép id 2..17 vào mảng servo cũ hoặc tự tăng giới hạn servo MCU lên 18.

Chấm bài dùng process riêng, reset trạng thái từng test; không lấy nút/servo từ cache Run đang mở. PWM trên PCA cần kiểm bằng điều kiện PWM hiện có và đơn vị duty thống nhất; `period` của GPIO LED không đại diện tần số PWM, vì không phát mọi cạnh.

`node` được chọn ở API Run/chấm theo cơ chế hiện có, các bước kịch bản chỉ dùng slot trong node đó. Không thêm `node` vào từng bước để ngầm hứa chấm phối hợp nhiều firmware. Node A và B đều có thể có MCP0/PCA0, địa chỉ 0x20/0x40 và id=0 nhưng trạng thái độc lập. Xóa node/thay nguồn dự án hủy runner/cache tương ứng; Run/Stop A không reset B.

Đề xuất P2c chưa mở endpoint MCP/PCA làm đầu nối `system.links` trực tiếp. INTA/INTB nối MCU trong cùng node được hỗ trợ; kết nối liên node tiếp tục qua chân MCU đã có. Nếu muốn mở rộng `system.links`, phải thêm cấu hình driver, open-drain, nguồn, replay và kiểm xung đột cho endpoint mới; tin `gpio` theo slot LED không đủ thay thế giao thức đường dây.

## 7. Các chỗ mô hình cần làm rõ để bridge kiểm được

- PCA tính độ rộng bằng hiệu ON/OFF **modulo 4096**, không dùng phép trừ có thể âm khi OFF < ON. Chốt làm tròn `us`, ưu tiên full-OFF/full-ON, cập nhật ALL_LED, thời điểm phát khi ghi từng byte, và việc đổi PRE_SCALE có tái phát output hiệu lực không.
- Chốt SLEEP/RESTART/OE/MODE2 ảnh hưởng output và tin invalid thế nào; tránh phát servo 1500 µs còn sót sau mất xung. PRE_SCALE bị bỏ qua ngoài SLEEP phải giữ cả tần số lẫn output suy ra nhất quán.
- MCP cần quy định rõ BANK=0 cố định hay hỗ trợ đổi BANK; cách xử lý SEQOP, reset, đọc GPIO/INTCAP xóa cờ theo từng bank, MIRROR/ODR và cực tính ngắt. Nếu bit chưa hỗ trợ, nêu hành vi cụ thể thay vì “như chip thật”.
- Dải địa chỉ PCA trong bản nháp và địa chỉ dành riêng/All Call cần chủ mô hình đối chiếu datasheet, chốt phạm vi chấp nhận, ACK phụ và luật va chạm bus; bridge không nên tự xác nhận `0x40..0x7F trừ 0x70` là toàn bộ miền hợp lệ.
- H1 cần phân biệt nguồn logic VCC của PCA và V+ cấp servo, dòng chân/module MCP và dòng MCU; giới hạn dòng trong dự thảo cần chủ mô hình xác nhận điều kiện áp dụng. Bridge chuyển nguyên báo cáo runtime; không cộng lại dòng LED MCP vào ngân sách chân MCU.

## 8. Kế hoạch kiểm sau khi chốt hợp đồng

Các mục sau là đề xuất nghiệm thu, chưa chạy trong lượt review này:

| Nhóm | Hành vi cần chứng minh |
| --- | --- |
| Schema/tương thích | Dự án v6 cho kết quả cũ; mảng mới thiếu được chuẩn hóa rỗng; kiểm module thiếu, sai loại chân, pin trùng, bank/id sai; giới hạn LED/nút tổng 8, servo MCU 2 và ext 16. |
| Nhiều module/node | MCP0/MCP1 đúng địa chỉ; hai node cùng endpoint/id không trộn; trùng địa chỉ cùng bus báo lỗi, khác node không lỗi; xóa/sắp lại module cập nhật tham chiếu và cache. |
| MCP input/output | Nhấn/nhả qua `btn`, bốn part P1, GPPU/IPOL, IODIR và latch; ngắt tới EXTI, đọc xóa cờ; thiếu pull-up cảnh báo; không phát LED giả khi ghi latch còn input. |
| PCA | Xung có OFF < ON, full-ON/full-OFF, ALL_LED, PRE_SCALE ngoài/trong SLEEP, mất xung/xung trở lại; LED duty và servo_ext đúng slot; không có góc cũ sau invalid. |
| Cache/replay | Stop/Run, input trước Run, ready race; đổi bus/address dù chuỗi chân không đổi; chỉ reset slot liên quan; ngoại lệ offline, lỗi build/spawn; reconnect và snapshot node đúng. |
| Chấm bài | `btn`/`press` và `initial.btn` vào MCP; GPIO/PWM theo slot không lỗi kiểu; servo cũ/ext id=0 độc lập; ext slot 15 hợp lệ/16 bị loại; mỗi test độc lập cache UI. |
| Engine/điện | Cùng trace input cho native/Renode/QEMU cho kết quả và timestamp theo đồng hồ ảo tương đương; INTA/INTB tới MCU; dòng MCP/V+ đúng nguồn; không làm hỏng routing MCU hiện có. |
| Cache build | Sửa nguồn model làm đổi runtime key; wiring mới tới đúng process, không tái dùng cấu hình cũ; runtime cache không chứa trạng thái thanh ghi hoặc nút của lần chạy trước. |

Ưu tiên chốt mục 3–6 trước khi mở triển khai song song: schema endpoint, bank servo_ext, tin output và danh tính cache là các phần bridge không thể tự đoán an toàn từ dự thảo hiện tại.
