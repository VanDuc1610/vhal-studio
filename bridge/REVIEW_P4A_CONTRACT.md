# Góp ý hợp đồng P4a — góc nhìn bridge

Ngày: 05/12/2026. Người góp ý: Codex.

Phạm vi: dự thảo v1 mục 43, đối chiếu nền P4.0 mục 42 và đọc tĩnh `bridge/runner.py`, `bridge/clients.py`, `bridge/server.py`, `bridge/spi.py`, `bridge/grade.py`. Các nội dung dưới đây là đề xuất để Claude chốt; không sửa hợp đồng hoặc code trong lượt này.

## 1. Kết luận

**Đồng ý có điều kiện** với RGB565 little-endian qua JSON/base64, cập nhật rect, một bản sao ảnh/node tại bridge, giới hạn browser 20 tin/giây, snapshot khi kết nối lại và Stop giữ ảnh cuối. Cách này không cần thêm phụ thuộc hay giao thức WS mới.

Cần chốt trước khi giao triển khai:

1. Ảnh truyền là ảnh panel sau biến đổi; đổi INV/MADCTL không thể chỉ gửi metadata nếu pixel quan sát được đổi.
2. Không được bỏ/thay delta như ảnh MAX7219. Phải gộp vùng bẩn dựa trên bản sao hoặc thay bằng khung đầy đủ để client chậm vẫn hội tụ đúng.
3. `expect.tft` cần đường lấy ảnh xác định theo đồng hồ mô phỏng; bộ chấm hiện không đọc trực tiếp được RAM runtime và stdout đã bị giới hạn 30 tin/giây thực.
4. Schema, giới hạn byte/rect, danh tính ảnh, thứ tự snapshot và vòng đời cảm ứng cần được định nghĩa đủ để runtime, bridge và UI viết cùng kỳ vọng.
5. Quyết định phạm vi QEMU và tải thư viện thuộc chủ dự án; `features: ["tft"]` đơn lẻ chưa diễn tả được engine chỉ hỗ trợ ST7735.

## 2. Tin `tft`: schema và ý nghĩa pixel

### 2.1. Đồng ý định dạng, đề nghị kiểm nguyên tử

Giữ schema hiện tại, thêm quy tắc bắt buộc:

- `w`, `h` là số nguyên thật, khớp loại/variant trong wiring đã resolve; không suy danh sách board tại bridge. Runtime nên công bố kích thước panel đã resolve để bridge dùng chung nguồn dữ liệu. Không chấp nhận bool, float hay chuỗi thay số.
- `fmt` đúng `"rgb565"`; `on` là bool thật; `bl` nguyên 0..255; `ts` nguyên không âm, đơn vị ms mô phỏng. Dùng monotonic thực riêng cho timer, không dùng `ts` để giới hạn tần suất hoặc phân biệt Run.
- Mỗi rect có `x`, `y` nguyên không âm, `w`, `h` nguyên dương; `x+w <= panel.w`, `y+h <= panel.h`.
- `data` là base64 chuẩn có padding, không xuống dòng; giải mã nghiêm ngặt. Độ dài giải mã phải đúng **`rect.w × rect.h × 2`**, không phải kích thước toàn panel. Dữ liệu theo hàng từ trên xuống, cột trái sang phải, không padding giữa hàng.
- Giá trị pixel `0xf800` truyền thành hai byte `00 f8` (base64 `APg=`); chuỗi màu trong bài chấm là `"f800"`, không phải thứ tự byte trên dây.
- Kiểm toàn bộ tin trước khi sửa bản sao. Một rect sai → bỏ nguyên tin, giữ nguyên pixel/on/bl/ts cũ, cảnh báo có giới hạn. Không áp vài rect rồi mới phát hiện lỗi.
- Chốt rect được chồng lấn hay không. Đề xuất cho phép, áp theo thứ tự trong mảng; rect sau thắng. Mỗi tin phải chứa đầy đủ `on/bl/ts`, kể cả `rects: []`.

Đề xuất trần bảo vệ: tối đa 64 rect/tin, tổng byte pixel giải mã không quá `2 × panel.w × panel.h`, tối đa 153.600 byte. Khi runtime vượt trần do phân mảnh thì chuyển sang một rect toàn màn. Tổng chiều dài base64 không vượt `4 × ceil(total_raw_bytes/3) + 4 × (rect_count−1)`; cần tính padding riêng cho từng rect hoặc kiểm từng chuỗi trước khi giải mã. Chọn trần JSON sự kiện 256 KiB, đủ cho 204.800 ký tự base64 của khung lớn nhất cùng metadata của tối đa 64 rect. Đây là đề xuất mới cần chốt, không phải giới hạn đã có.

`runner.py` hiện có `LINE_LIMIT = 1 MiB`, nên một khung tối đa hợp lệ vừa đường stdout hiện tại. Không cần tăng giới hạn toàn cục; cần kiểm riêng tin TFT trước cấp phát/giải mã lớn. Giới hạn ở bridge không thay thế trách nhiệm runtime gom và giới hạn trước khi ghi stdout.

### 2.2. Mâu thuẫn giữa ảnh sau biến đổi và tin không có rect

43.3 định nghĩa pixel là ảnh hiển thị sau MADCTL/BGR/INV, và sleep/DISPOFF hiện đen. Nhưng 43.4 cho đổi INV/MADCTL mà không đổi pixel gửi `rects: []`. Nếu lệnh làm đổi màu/vị trí nhìn thấy, bản sao bridge không thể tự suy ảnh mới từ metadata hiện có.

Đề xuất giữ mô hình **runtime tính ảnh panel cuối cùng**, bridge/UI chỉ chép rect:

- INV/BGR/MADCTL/SLPIN/SLPOUT/DISPOFF/DISPON làm ảnh hiển thị thay đổi → đánh dấu vùng ảnh thực sự đổi, an toàn nhất là gửi toàn màn.
- `on` là trạng thái hiển thị hiệu lực; pixel của ảnh khi off/sleep là đen theo 43.3. Runtime vẫn giữ GRAM riêng và gửi lại ảnh tương ứng khi bật.
- `bl` chỉ điều khiển lớp sáng/tối của UI, không nhân vào pixel RGB565 và không làm đổi màu dùng trong `expect.tft`.
- `rects: []` chỉ hợp lệ khi pixel đã biết của bridge không đổi, ví dụ đổi riêng PWM đèn nền.

Nếu Claude chọn truyền GRAM thay vì ảnh hiển thị thì phải đổi định nghĩa, bổ sung metadata biến đổi và thống nhất lại hook/chấm; không thể trộn hai cách. Cần ghi rõ `expect.tft` kiểm ảnh theo lựa chọn này; đề xuất kiểm cùng pixel RGB565 mà UI nhận trước hiệu ứng đèn nền.

## 3. Bản sao, gộp rect, snapshot và client chậm

### 3.1. Hai tầng gộp khác nhau

Runtime ≤30 tin/giây thực để bảo vệ stdout, bridge ≤20 tin/giây thực **mỗi node** để bảo vệ browser là hợp lý. Mọi tin runtime hợp lệ phải được áp ngay vào bản sao, rồi mới gộp đầu ra. Không sleep trong vòng đọc stdout hay giữ khóa input khi đợi socket/timer.

Ở tầng runner, gom các vùng bẩn chưa phát thành hình chữ nhật bao, lấy dữ liệu từ bản sao mới nhất khi phát; giữ metadata mới nhất. Timer phải phát đợt cuối cả khi firmware không còn sinh sự kiện. Không phát nhiều bản sao trung gian để “đuổi kịp” sau khi bị chậm. Tin chỉ đổi metadata cũng phải có đợt cuối.

Ở tầng client, **không thêm `tft` đơn thuần vào danh sách gộp của `Client.enqueue()`**. Mã hiện tại xóa sự kiện cũ cùng loại/node và giữ tin mới nhất, đúng với ảnh độc lập MAX7219/WS2812 nhưng sai với delta. Ví dụ rect A tô đỏ góc trái, rect B tô xanh góc phải: bỏ A rồi chỉ gửi B làm góc trái sai mãi.

Đề xuất khi cần thay/bỏ TFT đang chờ tại client, thay bằng một snapshot đầy đủ, bất biến, lấy từ bản sao hiện tại. Hoặc giữ vùng bẩn riêng từng client và tái dựng rect bao phủ mọi thay đổi chưa gửi; không chỉ giữ rect cuối. Tuyệt đối không thay bộ đệm pixel của tin đang gửi bằng tham chiếu tới bản sao mutable.

Chốt “không quá 2 khung trong hàng đợi mỗi client” ở 43.10 là **mỗi node hay tổng các node, có tính tin đang gửi không**. Đề xuất mỗi `(client, node)` tối đa một tin đang gửi và một tin chờ có thể thay bằng snapshot; thêm trần byte tổng theo số node được hỗ trợ. Batch hiện tại của `Client.run()` lấy ra tới 64 sự kiện vào biến cục bộ trước khi gửi: đếm riêng `pending` là chưa đủ, vì sự kiện trong batch không còn gộp/xóa được.

Nếu quá tải khiến delta không thể được bảo toàn, ngắt client theo cơ chế hiện có để kết nối lại và nhận snapshot; không âm thầm bỏ một delta rồi tiếp tục chuỗi. Client chậm không được cản input của các client khác.

### 3.2. Snapshot và vòng đời

Đề xuất thứ tự kết nối mới: `status` của node → một tin `tft` chứa rect toàn màn + metadata hiện tại → các delta tiếp theo. Chụp snapshot và đăng ký client không có khoảng await để delta chen qua; tránh phát ảnh TFT hai lần từ hai vòng snapshot. Mã hiện có làm điều này riêng cho MAX7219/WS2812 trong `server.py`; TFT cần nhánh tương ứng.

- Run mới: hủy timer/thế hệ cũ, cấp bản sao đen đúng kích thước, đặt metadata reset rõ ràng (`on: false`, `bl` theo trạng thái khởi tạo runtime đã chốt), phát ảnh khởi đầu. Ảnh tổng hợp này không có nghĩa runtime đã sinh khung hợp lệ cho bộ chấm.
- Stop: áp xong các tin hợp lệ đã nhận vào bản sao; hủy timer nhưng không mất vùng chờ cuối. Đề xuất phát một ảnh cuối trước `status: stopped` nếu còn vùng chưa phát, rồi giữ snapshot đó. Nếu chỉ hủy timer, client đang mở có thể giữ ảnh cũ trong khi client kết nối lại thấy ảnh mới.
- Đổi board/bus/SCK/MISO/MOSI/TFT type/variant/CS/DC/RST/BL hoặc bỏ part: hủy ảnh/timer/delta cũ. Metadata `bl_mode` và kích thước đã resolve thuộc danh tính. Bỏ màn phải có tín hiệu để UI xóa ảnh; không để callback cũ hồi sinh ảnh.
- Đổi wiring riêng MCP3008/MAX7219 không xóa TFT nếu danh tính TFT không đổi. Hủy node phải dọn cả trạng thái từng client.

Tin thiếu phần ảnh ban đầu là rủi ro của delta: quy định runtime bắt đầu mỗi Run bằng ảnh đầy đủ, và gửi ảnh cuối khi firmware dừng vẽ tại điểm drain phù hợp. Một tin bị validator loại có thể làm mọi delta sau lệch. Cần cơ chế phục hồi: đề xuất bridge đánh dấu mất đồng bộ và yêu cầu một full snapshot qua đường điều khiển nội bộ được Claude định nghĩa, bỏ delta cho đến snapshot đó; không chỉ cảnh báo rồi coi bản sao là đúng. Nếu chưa muốn thêm yêu cầu snapshot, phải chốt chính sách dừng luồng lỗi hoặc cơ chế phát full định kỳ có giới hạn thay thế.

## 4. Tin `touch` và chống giữ chạm ngoài ý muốn

Đồng ý tin tức thời, không cache/replay như MCP3008, Run mới thả chạm. Cần bổ sung:

- `pressed` bắt buộc bool; `x/y` bắt buộc nguyên thật nằm trong panel gốc, kể cả khi nhả theo schema hiện tại. Tin sai bỏ nguyên, trường lạ bỏ qua, `node` chỉ dùng định tuyến rồi loại trước gửi stdin.
- Chỉ gửi khi runner đang chạy, đã ready và có XPT2046 hợp lệ. Tin nhận khi stopped/compiling bị bỏ, không pending để phát lại sau ready. Thả khởi đầu được gửi sau ready đầu tiên, trước `sync`, dưới khóa input như các thao tác khởi tạo hiện có.
- Nếu có XPT2046 nhưng không có TFT, hiện không có nguồn `w/h` để kiểm miền. Đề xuất P4a chỉ nhận touch khi có TFT đồng node; wiring/capability phải báo rõ trường hợp XPT2046 đứng riêng. Nếu muốn dùng riêng phải chốt nguồn kích thước/tọa độ khác.
- Xác định quy tắc làm tròn raw_x/raw_y, thứ tự swap/invert và giá trị mặc định cụ thể nếu giữ các thuộc tính. Các thuộc tính này chưa xuất hiện trong ví dụ `vhal.json`; cần schema đã resolve đủ để xác định danh tính và test.
- `x/y` luôn là tọa độ panel vật lý gốc. Cần Gemini xác nhận phép đổi click vì 43.3 đã nói runtime trả ảnh sau MADCTL: tránh UI áp MADCTL lần thứ hai. Kiểm bốn góc cùng các hướng xoay.
- Mất pointer capture, rời màn, blur/ẩn tab, disconnect hoặc Stop phải giải phóng chạm. UI gửi release là chưa đủ khi socket đứt. Đề xuất bridge theo dõi client sở hữu lần nhấn; disconnect của chủ sở hữu gửi release nếu process còn chạy. Client khác không tự giải phóng chạm của chủ hiện tại; cần chốt chính sách một người chạm/node, không tự mở rộng sang đa điểm.
- Giới hạn thao tác kéo ở UI không bảo vệ bridge khỏi flood. Nếu bridge gộp move thì không bỏ cạnh nhấn/nhả; release có ưu tiên, không đợi hết cửa sổ move. Không giữ input lock trong lúc chờ timer.

Chưa có yêu cầu hiển thị chấm chạm đồng bộ giữa nhiều browser, nên không đề xuất thêm `input_state.touch`. Trạng thái nội bộ để giải phóng khi mất kết nối không phải cache input xuyên Run.

## 5. `expect.tft`: cần đường đọc ảnh được chốt

### 5.1. Điểm chặn của dự thảo

43.4 viết runtime giữ ảnh để bộ chấm đọc không qua giới hạn, nhưng `grade.Firmware` hiện là process bên host, nhận JSON qua stdout vào queue rồi áp sự kiện. Nó không đọc trực tiếp khung trong bộ nhớ C hoặc mô hình C# của Renode. Nếu chỉ thêm xử lý sự kiện `tft`, bộ chấm vẫn bị giới hạn **30 tin/giây thực tại runtime**. Hai lần vẽ trong một cửa sổ thực có thể bị gộp mất dù cách xa nhau theo giờ ảo.

Đề xuất Claude chốt một giao diện snapshot cho bộ chấm: tại ranh giới đồng bộ của bước chấm, runtime/host emulator flush ảnh và metadata hiện tại **trước phản hồi sync tương ứng**, không chờ timer thực. Bộ chấm áp xong ảnh đó mới đánh giá. Cần ghi chính xác request/response hoặc cơ chế drain có sẵn nào được mở rộng, và cùng ngữ nghĩa cho native, Renode, QEMU. Đây là yêu cầu đường điều khiển cụ thể, không thể thực hiện chỉ bằng cache phía bridge.

Phương án này chấm **trạng thái mới nhất tại mốc kiểm**, không cam kết thấy mọi ảnh thoáng qua giữa các mốc. Nếu mong bắt mọi ảnh trung gian, phải thêm chế độ output cho grading không gộp và xác định thời điểm phát ảnh; không thể suy từ nguồn đã gộp. Không mặc định phát ảnh TFT sau từng byte SPI vì băng thông rất lớn.

### 5.2. Schema điều kiện và input bài chấm

Đồng ý hai dạng điều kiện, đề nghị chốt:

- Chỉ chọn một trong `px` hoặc `region`/`color`; mảng `px` không rỗng, mỗi phần tử đúng ba trường, x/y trong panel; `region` có bốn số nguyên, w/h dương, nằm trọn trong panel. Không coi danh sách rỗng là tự đạt.
- Màu đúng bốn ký tự hex, chuẩn hóa về uint16; so chính xác, không có dung sai ngầm. Pixel ngoài vùng không ảnh hưởng điều kiện region.
- `px` là phép AND toàn bộ điểm, cùng một ảnh mới nhất; không ghép điểm đúng từ nhiều ảnh khác thời điểm. Cùng validator ảnh và phép áp rect với đường runner, nhưng trạng thái grader độc lập.
- Chưa có khung runtime hợp lệ → chưa đạt, kể cả mong màu đen. Khung khởi tạo do bridge dựng không được biến thành bằng chứng chấm. Cần xác định một snapshot runtime ban đầu đen có được tính là khung đầu hay chỉ ảnh sau thao tác firmware; đề xuất snapshot hợp lệ của runtime được tính, độc lập trạng thái cầu nối.
- Bước `touch` dùng cùng validator với WS, process mỗi test bắt đầu thả, không lấy trạng thái người dùng. Chốt có hỗ trợ `initial.touch` không; đề xuất chưa hỗ trợ nếu chỉ cần schema steps đang nêu. Điều kiện `hold`/tổ hợp phải dùng cùng quy tắc `tft` nếu bộ chấm cho phép như các output hiện có.
- Bài cần TFT/XPT2046 hoặc loại TFT không được engine hỗ trợ → báo không hỗ trợ, không chấm sai; kiểm cả metadata `requires`, bước touch và điều kiện lồng nhau.

## 6. Băng thông và SPI log

Khung 240×320 có 153.600 byte thô, 204.800 ký tự base64. 30 khung đầy/giây tương đương khoảng **6,14 MB/s stdout/node**; 20 khung đầy/giây là **4,10 MB/s/client/node**, chưa tính JSON/WS. Giới hạn số tin không tự bảo đảm độ trễ 100 ms, nhất là nhiều node/client và JSON/base64 trên cùng event loop. Không giả định nén WS luôn bật; chưa cần thêm thư viện nén hoặc định dạng mới.

Ngưỡng bẩn >50% của runtime chỉ là chính sách gom: hai rect nhỏ ở hai góc vẫn tạo bounding rect gần toàn màn tại bridge. Cần trần byte hàng đợi, không chỉ trần số sự kiện; snapshot base64 immutable có thể chia sẻ giữa client khi cùng phiên bản để tránh nhân bản không cần thiết. Luồng chuẩn có tối đa một bản sao pixel 153.600 byte/node ở bridge, nhưng runtime/GRAM, bộ đệm serialize, queue, ảnh đang gửi và bản sao client vẫn tốn thêm bộ nhớ; không mô tả “hai khung” như trần tổng RAM.

Đề xuất nghiệm thu 43.10.6 ghi rõ số node/client, loại/kích thước TFT, engine, workload (full-screen và rect nhỏ), cách đo từ click đến input/hiển thị mong đợi. Đo cả thao tác touch/Stop khi tải 60 s, xác nhận đợt cuối/snapshot đúng và queue không tăng theo thời gian. Mốc 100 ms là tiêu chí cần đo, chưa có kết quả chứng minh.

SPI log cần mở rộng validator hiện có: `validate_spi_item()` chỉ nhận `max7219/mcp3008`, và `selected` tối đa hai mục. P4a tối đa bốn thiết bị được lắp đồng bus, nên cập nhật tập dev theo tên runtime đã chốt (`st7735/st7789/ili9341/xpt2046` hay tên `tft` thống nhất), trần selected và bảo toàn `dc`. Nếu không, bridge sẽ loại log mới như dữ liệu sai. Đây là công việc của P4a, không phải lỗi P4.0.

`dc` chỉ áp cho giao dịch có TFT được chọn; `mixed` phải định nghĩa là DC đổi trong cùng lần gọi SPI, không phải gộp nhiều API. Giữ giới hạn log 200 mục/giây và `len/rx/selected/dropped` như P4.0. Câu “một lần ghi pixel lớn = một mục” cần sửa thành “một lần gọi API SPI = một mục”; thư viện gọi nhiều lần thì vẫn nhiều mục, không đổi đơn vị lịch sử đã chốt. Đồng ý ghép DC vào cột Thiết bị để không đổi bố cục chính; Gemini quyết cách hiển thị chi tiết.

## 7. Trả lời các mục đánh dấu hỏi

| Mục | Góp ý từ bridge |
| --- | --- |
| 43.2 swap/invert XPT2046 | Tọa độ WS luôn panel gốc; nếu thuộc tính mô phỏng hướng lắp vật lý là cần thiết thì giữ ở runtime, công bố mặc định và thứ tự biến đổi. Không để bridge tự hiệu chỉnh. Gemini xác nhận nhu cầu UI trước khi chốt. |
| 43.2 AVR 5 V lái TFT | Đồng ý hướng cảnh báo như dự thảo, dùng H1 và giữ hành vi chạy có giải thích; đây là đề xuất, không tự quyết chính sách điện. Claude gom quyết định theo quy trình. |
| 43.3 ST7735 tab xanh | Đề xuất P4a chỉ variant đã nêu, công bố rõ tab đen/đỏ. Thêm tab xanh cần schema variant/offset và test, không đoán từ ảnh tại bridge. Chưa tự thay phạm vi phase. |
| 43.4 cột DC | Ghép vào cột Thiết bị là đủ cho bridge; cần giữ trường `dc` nguyên nghĩa sau ánh xạ. Gemini chốt trình bày. |
| 43.6 QEMU chỉ ST7735 | Khả thi cho bridge nếu capability có dữ liệu máy đọc theo loại/variant, ví dụ trường tùy chọn `tft_types` đi cùng `features`, cùng reason cho loại thiếu. Tên trường này là đề xuất cần Claude chốt. Reason văn bản đơn lẻ không đủ để grader quyết định. Phạm vi ST7735-only/P4a.1 do chủ dự án duyệt. |
| 43.7 tải thư viện | Không tải trong lượt review. Nếu chưa duyệt, giữ đường API SPI thô theo dự thảo. Bridge không tự thêm phụ thuộc hoặc fallback chạy sai engine. |

43.8 đang lấy ILI9341 làm ví dụ ESP32 trong khi phương án QEMU chỉ ST7735: phải chốt fixture ST7735 riêng cho QEMU hoặc hỗ trợ ILI9341 trước nghiệm thu; không dùng cùng tên feature để coi ví dụ không chạy là đã đạt.

`bl` vắng được mô tả là luôn sáng nhưng wiring lại có `bl_mode: none`: cần chốt ý nghĩa ba giá trị và biểu diễn lưới nguồn trong dữ liệu đã resolve. Bridge cần đọc đầy đủ, không suy rail/GPIO từ chuỗi chân hoặc scene.

## 8. Ca kiểm đề xuất cho brief

- Schema: từng kích thước panel/variant, byte order, base64 sai/padding/độ dài, bool giả số, rect ngoài khung, rect chồng lấn, một rect sai không áp bất kỳ phần nào; kiểm trần số rect/byte trước decode.
- Ảnh: delta rời nhau qua nhiều cửa sổ timer, metadata-only, INV/MADCTL/sleep làm ảnh đổi, đợt cuối khi hết output; khung sai không phá trạng thái; phục hồi bằng snapshot sau mất đồng bộ.
- Client: hai client một nhanh/một chậm, không mất góc ảnh cũ khi gộp; giới hạn tính cả batch đang gửi; snapshot sau status khi firmware đứng yên; Stop khi còn delta, restart/đổi variant/xóa node không rò timer cũ.
- Touch: bốn góc và xoay, bool/float/âm/quá miền, không có XPT/TFT, stopped/compiling, nhấn-kéo-nhả, disconnect/blur/rời màn, hai client tranh chạm, release không bị flood move làm mất; release sau ready trước sync.
- Chấm: hai dạng điều kiện, region rỗng/sai, ảnh đen chưa có khung, synthetic reset không tính, initial theo quyết định, feature thiếu theo loại TFT, trạng thái đúng tại mốc sync dù timer thực chưa tới hạn; native và emulator cùng nghĩa.
- Log và hồi quy: dev/selected bốn thiết bị, dc cmd/data/mixed, len/dropped, giữ một mục/API; dự án v9 không TFT giữ byte; MAX7219/MCP3008 và schema I2C/CAN giữ hành vi P4.0.
- Tải: 60 s full-screen và rect nhỏ, số node/client công bố, độ trễ input/Stop, trần byte/queue và snapshot cuối đúng. Chưa chạy các ca này trong lượt review.

## 9. Báo cáo lượt góp ý

- Tệp tạo duy nhất: `bridge/REVIEW_P4A_CONTRACT.md`.
- Không viết hoặc chạy test; đây là review hợp đồng, các ca mục 8 là đề xuất cho brief triển khai. Không chạy venv, emulator hay Chrome.
- Không sửa code/spec/coordination/UI, không chạy Git, không tải hoặc cài phụ thuộc. Không có điểm lệch khỏi prompt review.
- Các điểm runtime/UI cần Claude chuyển xử lý đã nêu: snapshot phục vụ grading, ảnh sau INV/MADCTL, phục hồi delta, tọa độ/chủ sở hữu touch, capability QEMU, fixture ví dụ và bl_mode. Đây là điểm thiếu/mâu thuẫn của dự thảo, chưa kết luận lỗi triển khai của agent khác; không sửa hộ.
