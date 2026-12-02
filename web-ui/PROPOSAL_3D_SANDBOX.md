# Đề xuất: công cụ dựng và mô phỏng dự án điện tử 3D tự do

> Cập nhật theo mục tiêu người dùng: xây dựng một **tool dùng chung** để chọn board,
> thêm/bớt linh kiện, nối dây, sắp xếp và chỉnh sửa dự án của mình.
> Máy cho thú cưng ăn chỉ là một dự án mẫu, không phải giới hạn sản phẩm.
> Đây là đề xuất kiến trúc/lộ trình, không phải cam kết các tính năng đã tồn tại.

## 1. Kết luận lựa chọn

**Khả thi. Chọn nền tảng dựng mạch tự do của Mức 1 làm sản phẩm đầu tiên, thiết kế
để mở rộng lên Mức 2; đầu tư từng năng lực Mức 3 khi có nhu cầu cụ thể.**

Tính tự do chọn board, thêm/bớt linh kiện, nối dây và bố trí phải có ngay từ nền
tảng. Không cần đợi physics engine mới làm được các thao tác đó. Ngược lại,
hiển thị được mô hình 3D không đồng nghĩa chạy được firmware hoặc mô phỏng đúng
thiết bị tương ứng.

Sản phẩm hướng đến quy trình:

1. Tạo dự án trống hoặc mở dự án đã lưu.
2. Chọn board cụ thể: STM32 Nucleo, các biến thể ESP32; lộ trình có ESP32-CAM AI-Thinker.
3. Tìm linh kiện trong thư viện và kéo vào bàn làm việc.
4. Thêm bản sao, xóa, di chuyển, xoay, đổi tên và thuộc tính từng linh kiện.
5. Nối chân, tháo dây, đổi chân nối và kiểm tra cấu hình.
6. Nạp code/nhập dự án, chọn engine được hỗ trợ rồi Run/Stop.
7. Tương tác với nút, cảm biến và quan sát đầu ra trên cảnh.
8. Lưu/mở lại đầy đủ code, cấu hình điện và bố cục.

Đây là công cụ dựng dự án tự do **trong thư viện thiết bị có mô hình hỗ trợ**.
Mô phỏng mọi chip trên thị trường, mạch analog tùy ý và nhiều MCU chạy đồng thời
là các năng lực mở rộng riêng, không phải điều kiện để ra bản đầu.

## 2. Trình dựng phải có gì?

### 2.1 Thư viện board và linh kiện mở rộng được

- Tách board vật lý khỏi framework/engine. `esp32_arduino` và `esp32_idf` hiện
  là hai profile phần mềm, không mặc nhiên là hai board vật lý khác nhau.
- Mỗi loại có tên, mô hình, chân/chức năng chân, thuộc tính, phiên bản và mức hỗ trợ.
- Cho thêm/bớt, nhân bản và đổi tên từng instance; mỗi instance có **ID ổn định**.
  Di chuyển hoặc đổi thứ tự không đổi danh tính hay kênh logic của linh kiện.
- Hiển thị riêng các khả năng: dựng cảnh, kiểm đấu dây, native, firmware thật,
  chấm bài. Chưa hỗ trợ chạy phải báo rõ trước Run.
- Cho mở rộng danh mục bằng registry và adapter, tránh hàng loạt nhánh code
  theo tên board/preset. Registry không tự tạo driver: thiết bị mới vẫn cần
  mô hình hành vi và kiểm thử.

### 2.2 Thao tác biên tập

- Xoay/zoom/pan camera; có góc nhìn từ trên để dễ chọn chân.
- Chọn, kéo, xoay, snap-to-grid, nhân bản, xóa; có Undo/Redo.
- Click chân nguồn/đích để nối; chọn dây để sửa, đổi chân hoặc tháo.
- Bảng thuộc tính riêng: địa chỉ I2C, loại DHT, scale/offset HX711…
- Sửa trong cảnh, form hoặc cấu hình điện phải cập nhật cùng nguồn dữ liệu.
- Di chuyển linh kiện chỉ đổi bố cục, không đổi chân và không restart firmware.
- Xóa linh kiện xử lý cả dây/links liên quan; Undo khôi phục đầy đủ liên kết.
- Bản đầu đổi board/đấu dây khi đang chạy phải Stop rồi build lại; chưa hứa hot-plug.

### 2.3 Dự án mẫu là dữ liệu, không phải màn demo đóng

Luôn có **Dự án trống**. Preset được chỉnh tự do và lưu thành dự án mới.
Không hard-code vị trí, số linh kiện hay logic theo tên ứng dụng trong renderer.

Nghiệm thu độ tổng quát bằng nhiều tổ hợp, chẳng hạn:

- Trạm nhiệt độ: STM32 + LM75/DHT + LCD + buzzer.
- Barie: ESP32 + HC-SR04 + servo + nút.
- Máy cho ăn: STM32 + HX711 + DS3231 + LCD + servo.
- Camera quan sát: ESP32-CAM, sau khi hỗ trợ camera hoàn thành.

Máy cho ăn là một ví dụ dùng tool, không phải kiến trúc riêng mà các dự án khác
phải sửa code UI mới tạo được.

## 3. Hiện trạng và giới hạn cần nói đúng

- `boards.json` hiện có sáu profile: generic, ba Nucleo và hai profile ESP32
  Arduino/IDF. **Chưa có profile ESP32-CAM AI-Thinker chuyên biệt.**
- Ngoại vi/engine có mức hỗ trợ khác nhau. Dùng capability thực tế từ runtime;
  không tuyên bố mọi board/linh kiện tương thích Renode/QEMU 100%.
- Generic là profile linh kiện cố định, không phải board vật lý tự chọn chân.
- Một phiên tương tác hiện chạy một MCU. Runtime còn giới hạn số instance,
  ví dụ hai servo/hai HX711. Editor phải báo trước Run nếu vượt giới hạn.
- `vhal.json` mô tả ánh xạ ngoại vi/chân được hỗ trợ; chưa phải netlist điện
  tổng quát có nguồn, điện áp analog, điện trở, chập mạch hay SPICE.
- `input_state` là **bridge → UI**, không phải input gửi vào firmware. Cache
  hiện dùng chung trong bridge process, chưa phân vùng theo dự án/instance.
- Bộ lọc frontend/backend hiện bỏ JSON khác `vhal.json`; lưu cảnh cần sửa cả
  import/export, bộ lọc dự án và kiểm thử round-trip.

## 4. Dữ liệu và kiến trúc nền tảng

### 4.1 Registry có phiên bản

| Nhóm | Nội dung tối thiểu |
|---|---|
| Danh tính | type ID, version, tên, nguồn và license tài nguyên |
| Chân | tên, vai trò, bus, khả năng nối, chân dành riêng/xung đột |
| Thuộc tính | mặc định, kiểu, khoảng hợp lệ, mục sửa khi chạy được |
| Hiển thị | asset/mesh, kích thước, điểm neo chân, cách thể hiện trạng thái |
| Hoạt động | adapter sự kiện, mô hình runtime, capability theo board/engine |
| Giới hạn | số instance chạy được, các chức năng chưa hỗ trợ |

Bản đầu không cho file dự án tự thực thi JS tùy ý. Thêm model 3D và thêm
mô hình mô phỏng là hai công việc khác nhau, đều cần quản lý phiên bản.

### 4.2 Cấu hình điện và bố cục

- **`vhal.json`** là nguồn chuẩn cấu hình điện hiện có, được runtime kiểm tra.
- **`scene.json`** có `schema_version`, instances/ID, tham chiếu board/kênh
  logic, vị trí, góc xoay, camera, vật thể và cách vẽ dây.
- Code vẫn là các file nguồn bình thường.
- Dây trong cảnh tham chiếu kết nối logic; không giữ một cấu hình điện thứ hai
  trong scene rồi để nó mâu thuẫn với vhal.json.
- Dự án 2D cũ không có scene vẫn mở/chạy được; có thể sinh bố cục mặc định.
- Kết nối vượt khả năng vhal hiện tại cần schema có version và migration riêng;
  không âm thầm thêm netlist mới rồi coi runtime cũ hiểu được.

Bản đầu dùng adapter ánh xạ ID sang slot hiện có như `servo.0`, `hx711.1`.
Mục tiêu dài hạn có thể mở rộng runtime theo instance ID. Không hứa số lượng
chạy được vô hạn chỉ vì editor có thể vẽ thêm đối tượng.

### 4.3 Nối dây có ý nghĩa

Kiểm chân/bus/địa chỉ bằng policy runtime, trả lỗi về editor. Nguồn dùng chung,
nhiều thiết bị trên bus và breadboard cần mô hình kết nối phù hợp; không phải
hai chân bất kỳ nối nhau đều chạy. Dây VCC/GND được vẽ không chứng minh đã mô
phỏng nguồn hay chập mạch; chỉ thông báo những lỗi có mô hình kiểm chứng thật.

## 5. Ba mức phát triển của cùng một công cụ

### Mức 1 — Trình dựng điện tử 3D tự do

**Nên làm trước:** thư viện, chọn board, thêm/bớt/nhân bản, sắp xếp, nối dây,
thuộc tính, Undo/Redo, lưu/mở và chạy với các ngoại vi đã hỗ trợ.
Dùng lại sự kiện cho LED/LCD/OLED/servo… và gửi thao tác nút/cảm biến.
Giữ 2D làm lựa chọn dự phòng khi máy yếu hoặc WebGL không hoạt động.

Nghiệm thu cả dự án dựng từ đầu và nhiều loại tổ hợp. Không chỉ mở được một
preset đẹp. Chưa cần va chạm, mô phỏng từng hạt vật chất hoặc camera.

### Mức 2 — Môi trường và liên kết cơ–điện dùng chung

Thêm các links có thể cấu hình và dùng lại cho nhiều ứng dụng:

- `parent`: gắn vật/cảm biến lên cơ cấu servo.
- `raycast`: vị trí/hướng cảm biến và vật cản → khoảng cách.
- `flow`: trạng thái van/bơm/servo → lưu lượng → khối lượng.
- Thao tác môi trường: đổ rỗng vật chứa, kéo/đổi vật cản…

Máy cho ăn, barie và radar là các tổ hợp instances/links của cùng công cụ.
Phải chốt thêm các hợp đồng:

- Chỉ một chủ điều khiển môi trường mỗi phiên; hai tab không được cùng cộng
  khối lượng rồi gửi cảm biến làm lượng vật chất tăng hai lần.
- Bước tính môi trường tách khỏi FPS vẽ. Giới hạn tần suất gửi, gộp thay đổi
  và dùng ngưỡng sai khác; 20 Hz là điểm bắt đầu cần đo, không phải bảo đảm.
- Quy tắc tab ẩn/đóng, reconnect, Stop, đổi dự án và Run lại. Không lấy dt rất
  lớn khi tab trở lại rồi cộng một lượng vật chất đột biến.
- Cache gắn đúng phiên/dự án/instance: cân mới không được nhận cân cũ chỉ vì
  tái sử dụng kênh 0. Dùng snapshot để đồng bộ trạng thái giữa renderer và bridge.
- Trình duyệt có thể dừng requestAnimationFrame khi tab ẩn [1]. Nếu yêu cầu
  môi trường vẫn chạy khi không có tab, phần tính môi trường cần ở backend.

Chấm bài hiện tại tiếp tục dùng kịch bản/đồng hồ ảo backend. Chấm cả cơ–điện
cần mô hình headless tất định và hợp đồng thời gian riêng; không quyết định
điểm từ một tab 3D phụ thuộc FPS.

### Mức 3 — Các năng lực chuyên sâu theo nhu cầu

Không gom tất cả thành một đợt bắt buộc. Có thể ưu tiên độc lập:

- DC motor/cầu H + encoder; stepper, IMU, dò line, relay/van.
- Tăng số instance khi có bài toán cần.
- Physics rigid-body/joints cho va chạm và cơ cấu robot.
- Đồng bộ bước thời gian firmware–môi trường cho điều khiển chính xác.
- Nhiều MCU: scheduler, bus chung và quản lý nhiều process.
- Camera/xử lý ảnh theo lộ trình riêng ở mục 6.

SPICE là hướng mở rộng khác, không tự có khi thêm physics 3D. Người dùng đã
có tool dựng dự án tự do trước khi các năng lực này hoàn thành.

## 6. ESP32-CAM AI-Thinker: mục tiêu cần tách lớp hỗ trợ

Đưa board này vào danh mục mục tiêu, không coi là generic ESP32 đổi hình vẽ.
Profile cần pinout được xác minh, chân dành cho camera, flash LED, PSRAM/SD
và xung đột khi chọn chức năng. Board vật lý và Arduino/ESP-IDF là hai lựa chọn riêng.

Lộ trình đề nghị:

1. **Dựng thiết kế:** model, chân, thông số và kiểm kết nối trong phạm vi có
   dữ liệu; ghi rõ camera chưa được mô phỏng nếu backend chưa hỗ trợ.
2. **Camera API ở native:** adapter cấp frame/ảnh mẫu, xác định định dạng,
   kích thước, buffer, lỗi và thời gian. Bắt đầu bằng ảnh/video mẫu. Webcam là
   tùy chọn sau, cần quyền truy cập rõ ràng và nguồn ảnh giả cho test headless.
3. **Firmware thật:** khảo sát khả năng mô phỏng ngoại vi camera, DMA/bộ nhớ
   và driver trong engine. Build được không chứng minh camera chạy đúng.
4. **Ứng dụng AI/thị giác:** xác định model, thư viện, nơi thực thi và giới hạn
   tài nguyên. Phân biệt thuật toán trong firmware với thuật toán trên host;
   không gọi là AI chạy trên ESP32 khi máy host đang làm thay.

Driver chính thức `esp32-camera` có các yêu cầu buffer/PSRAM tùy cấu hình [2].
Đây là lý do cần khảo sát driver cụ thể, không phải bằng chứng hệ thống hiện
đã mô phỏng camera, Wi-Fi hoặc AI. Network cũng cần đánh giá riêng theo engine.

## 7. Tác động theo module và thứ tự thực hiện

| Module | Mức 1 | Mức 2 và mở rộng |
|---|---|---|
| c-runtime | Giữ scene qua bộ lọc; kiểm slot/capability, ánh xạ điện; không biên dịch scene | Thiết bị/board mới, instance động, thời gian hoặc camera theo phạm vi |
| bridge | Rà import/build, capability, đồng bộ trạng thái/instance; tái dùng API khi đủ | Chủ môi trường, cache theo phiên/dự án, lifecycle và scheduler nếu cần |
| web-ui | Registry, editor, renderer, dây, thuộc tính, Undo/Redo, import/export, fallback | Editor links/props, presets dữ liệu, môi trường và capability chuyên sâu |

Không chốt runtime “5 dòng” hoặc bridge “0 dòng” trước khi thiết kế/test
round-trip, lifecycle và giới hạn. Mức 1 tái dùng được phần lớn backend;
Mức 2 cần xét phiên và đồng hồ, không chỉ thêm hoạt ảnh.

Thứ tự đề nghị:

1. Chốt registry, ID, scene schema, quyền sửa khi chạy và capability matrix.
2. Ra trình dựng Mức 1: một MCU chạy mỗi phiên, dùng board/ngoại vi hiện có;
   kiến trúc thư viện mở rộng được, không khóa vào một preset.
3. Nghiệm thu ít nhất ba tổ hợp khác nhau và dự án dựng từ đầu.
4. Thêm Mức 2 với links dùng chung và chủ điều khiển/thời gian rõ ràng.
5. Ưu tiên ESP32-CAM hoặc motor theo nhu cầu; camera không phải đợi hoàn thành
   mọi tính năng physics hoặc multi-MCU.

Đây là lộ trình theo năng lực và nghiệm thu, chưa phải ước lượng số ngày.
Camera, physics và multi-MCU cần khảo sát riêng trước khi cam kết tiến độ.

## 8. Tiêu chí nghiệm thu nền tảng

- Dựng từ đầu: chọn board → thêm linh kiện → nối dây → Run, không sửa code UI
  để tạo tổ hợp mới trong thư viện được hỗ trợ.
- Thêm/bớt hai instance cùng loại; ID giữ nguyên khi di chuyển/đổi tên.
- Xóa không để dây/links mồ côi; Undo/Redo khôi phục đủ đối tượng và liên kết.
- Sửa chân/thuộc tính đồng bộ giữa cảnh, form và cấu hình điện.
- Export/import khôi phục đúng code, board, điện, bố cục và links. Scene hỏng
  phải có thông báo, không âm thầm bỏ mất thiết kế.
- Vượt giới hạn hoặc engine thiếu tính năng được báo trước Run.
- Schema có version; mở rộng danh mục không phá dự án cũ, có migration khi cần.
- Nhiều tab không tạo hai nguồn môi trường; reconnect không reset cảm biến
  hoặc lấy cache của instance đã xóa gán cho instance mới.
- Test registry/scene/links không cần GPU; thêm smoke test WebGL trên CI được
  xác minh và kiểm fallback 2D. Chỉ test 2D không chứng minh 3D hoạt động.
- Chấm bài cũ và vòng đời process không bị ảnh hưởng bởi thao tác dựng cảnh.

## 9. Nguồn đối chiếu

- Nội bộ: PROJECT_SPEC, c-runtime/boards/boards.json, c-runtime/project/project.py,
  c-runtime/emu/api.py, bridge/server.py, web-ui/project.js; đối chiếu code lúc sửa.
- [1] [MDN: requestAnimationFrame](https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame)
  — nhịp vẽ phụ thuộc trình duyệt, thường dừng ở tab nền.
- [2] [Espressif: esp32-camera](https://github.com/espressif/esp32-camera)
  — driver chính thức và yêu cầu bộ nhớ theo cấu hình.

## 10. Ghi chú kỹ thuật bổ sung từ phía `web-ui/` (Gemini)

Các điểm cần chốt hợp đồng sớm trước khi triển khai Bước 1 (mục 7):

1. **Dịch chỉ số khi ánh xạ `Instance ID → Slot` (liên quan §4.2):**
   - Trong `vhal.json` hiện tại, `hx711`, `servo`, `leds`, `buttons`, `adc` là mảng theo chỉ số (0, 1, …) không có phần tử rỗng. Nếu xóa phần tử ở đầu mảng (VD xóa `scale_a` ở kênh 0 khi đang có `scale_b` ở kênh 1), `scale_b` sẽ bị tụt về kênh 0 — làm lệch kênh logic với code firmware và có nguy cơ dính cache cũ của kênh 0.
   - Cần chốt một trong hai hướng: (a) cho phép slot trống (`null`) hoặc gắn `id` tường minh trên phần tử trong `vhal.json`/bridge; hoặc (b) ở Mức 1 cảnh báo rõ cho người dùng khi thao tác xóa làm dịch chỉ số mảng trong `vhal.json`.
2. **UX nối dây trên 3D (liên quan §2.2):**
   - Khi kéo dây trên mạch 3D, hỗ trợ chuyển nhanh sang góc nhìn **Orthographic Top-down**, phóng to tooltip tên chân khi hover, và tự **highlight đúng các chân hợp lệ theo `caps`** từ `boards.json` (VD chỉ sáng chân có `adc` khi nối ADC, làm mờ chân `input_only` khi nối ngõ ra) để giảm bấm trượt và báo sai chân ngay lúc thao tác.
3. **Kiến trúc trạng thái & Undo/Redo trong `web-ui/`:**
   - Tách sớm lớp `projectStore.js` thuần ES6 dùng **Command Pattern** cho `{ vhal, scene }` ra khỏi `web-ui/app.js` (hiện đã ~2.800 dòng) để `scene3d.js`, `board.js` (2D fallback) và `wiring.js` cùng nhận cập nhật từ một nguồn duy nhất.
   - Tách riêng **Undo/Redo của cảnh & đấu dây** với **Undo/Redo của Code Editor** (`<textarea>` dùng lịch sử mặc định của trình duyệt).
4. **Chiến lược tài nguyên 3D không Node build / không CDN:**
   - Dùng **Procedural Mesh** (dựng bằng code Three.js đúng tỉ lệ mm + `CanvasTexture` tái dùng từ `<canvas>` OLED/LCD sẵn có) làm mặc định cho Registry để nhẹ, dễ thêm linh kiện và chạy ổn định trên GPU tích hợp / SwiftShader. Model `.glb` chi tiết là lớp mở rộng tùy chọn cho board chính (Nucleo, ESP32-CAM).
   - Vendor đúng bộ tối thiểu cần dùng (VD `three.module.min.js`, `OrbitControls`, `TransformControls`) kèm LICENSE trong `web-ui/vendor/`.
5. **Vị trí chạy vòng lặp môi trường Mức 2 (liên quan §5):**
   - Cân nhắc đặt bộ tính `links` (`flow`, `raycast` hình học cơ bản) ở **`bridge/`** làm nguồn sự thật duy nhất ngay khi lên Mức 2 thay vì bầu tab làm chủ trên trình duyệt — trình duyệt chỉ gửi thao tác người dùng (kéo vật cản, đổ rỗng vật chứa). Cách này xử lý triệt để bài toán đa tab cộng trùng, `requestAnimationFrame` dừng khi tab ẩn, và tái dùng được cho chấm bài cơ–điện headless sau này.
6. **Tương thích bài tập có `lab.wiring` riêng (`PROJECT_SPEC` §15.8):**
   - Khi người dùng chọn lab có `lab.wiring` riêng (VD `lab07_pet_feeder`) mà dự án chưa có `scene.json`, chế độ 3D cần tự sinh bố cục mặc định (auto-layout) từ `lab.wiring` (hoặc nạp `lab.scene` tùy chọn nếu có).
