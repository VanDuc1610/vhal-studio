# M6 — Góp ý hợp đồng từ phía bridge

Ngày: 03/12/2026. Người rà soát: Codex. Căn cứ: `AGENTS.md`, `PROJECT_SPEC.md` mục 41 (DỰ THẢO), đối chiếu mục 2–4, 25, 29, 38, 40.8 và mã adapter bridge/runtime hiện tại.

**Kết luận:** cơ chế manifest + `emu/api.engines()` phù hợp với hai board mới; không cần danh sách board hoặc nhánh family mới trong bridge. Chưa nên chốt nguyên văn mục 41: cần giải quyết thang ADC, chuẩn hóa metadata engine, hoàn thiện clock/VOS và nguồn clock FDCAN. Các ý dưới đây là đề xuất hợp đồng, không phải quyết định thay chủ dự án. Chỉ rà soát tĩnh trong workspace; không xác nhận thông số phần cứng bằng tài liệu ngoài, không chạy firmware/test.

## 1. Điểm chặn: ADC 16 bit khác thang đầu vào WS

**Căn cứ:** mục 41.2 cho `adc.bits:16`, 41.4 yêu cầu firmware đọc 65535, 41.7 cho thanh ADC hiển thị 0–65535. Nhưng mục 3 quy định `adc.val` 0–4095, mục 4 quy định runtime kẹp ADC vào miền đó; mục 38 giữ giao thức 12 bit khi thêm ADC AVR. `bridge/runner.py:91` cũng chỉ nhận `val` nguyên 0–4095. Vì vậy, nếu UI gửi giá trị hiển thị 65535 trực tiếp thì bridge loại sự kiện; chỉ sửa profile không đủ.

**Đề xuất tương thích:** giữ WS `{type:"adc",ch,val}` và thang 0–4095. Runtime H743 quy đổi tín hiệu đầu vào sang độ phân giải HAL đang chọn; ví dụ ở 16 bit: `raw = round(val * 65535 / 4095)`, ở 12 bit giữ nguyên. UI có thể hiển thị mã tương đương 16 bit nhưng phải quy đổi về thang WS trước khi gửi. Cần nói rõ cách làm tròn và việc đầu vào chỉ có 4096 mức, không quảng bá là điều khiển đủ 65536 mức độc lập.

Phân biệt `specs.adc_bits`/`adc.bits` (độ phân giải phần cứng hoặc mặc định) với `ADC_RESOLUTION_*` trong chương trình. Chốt độ phân giải mặc định khi `Init.Resolution` bỏ trống, và xử lý khi người dùng chuyển 16 → 12 → 8 bit. Không dùng `adc.bits` để âm thầm đổi ý nghĩa `val` của joystick, soil/rain, lab hoặc trạng thái input đã lưu.

Nếu muốn WS thực sự truyền 0–65535 theo board, đó là thay đổi giao thức đã chốt: Claude cần tổng hợp hỏi chủ dự án theo AGENTS §7. Hợp đồng phải có cách nhận biết thang, mặc định cho client cũ, quy tắc cache/replay khi đổi board, và cập nhật bộ chấm. Không tự mở rộng validator toàn cục lên 65535.

**Kiểm thử cần thêm vào 41.6:** WS → input cache/replay → runtime → UART ở đầu vào 0, giữa thang, 4095; endpoint cuối phải ra 65535/4095 tương ứng độ phân giải đã chọn. Hồi quy board cũ và tín hiệu analog/joystick vẫn giữ thang cũ.

## 2. Engine: phân biệt chưa hỗ trợ với thiếu công cụ, chốt ma trận chấm

41.1 nói H563 không được liệt kê Renode, 41.6 nói xử lý như Pico. Hiện `c-runtime/emu/api.py:49` trả Pico bằng một entry `{emulator:null, available:false, features:[], reason:...}`, chứ không bỏ board khỏi dictionary. `bridge/emulator.py:55` nhận tên engine công khai là `native` hoặc `emulator`; `renode` là metadata backend, không phải tên mới của request.

Đề nghị chốt rõ:

| Trạng thái | Metadata `engines()[board]` | Hành vi bridge |
|---|---|---|
| H563 chưa hỗ trợ firmware thật | `{emulator:null, available:false, features:[], reason:<tiếng Việt>}` như Pico | Native dùng được; chọn `engine:"emulator"` bị từ chối trước build, chuyển nguyên lý do |
| H743 có hỗ trợ nhưng chưa đủ HAL/toolchain | `{emulator:"renode", available:false, features:[...], reason:...}` | Không tải hay fallback native ngầm; trả lỗi chọn engine trước build |
| H743 đã đủ điều kiện | `{emulator:"renode", available:true, features:[...]}` | Run/chấm theo capability thực đã kiểm |

`/api/boards` ghép entry trên vào `emulator`; không thêm các khóa `native`/`renode` ngang hàng để mô tả engine. `bridge/boards.py` đọc nguyên manifest; API phải giữ nguyên profile mới.

41.5 cho phép bỏ `btn`/`exti`/`adc`/`i2c`/`tim` khi Renode thiếu mô hình, nhưng 41.6 yêu cầu chấm lab01–03 Renode “khi có”. Chỉ `available:true` chưa bảo đảm các lab chấm được. Đề nghị chốt feature tối thiểu cho từng lab và yêu cầu `virtual_clock` khi chấm; `bridge/emulator.py:74` hiện kiểm cờ này. Nếu bỏ feature mà lab cần, phải ghi rõ lab đó không khả dụng trên engine ấy và dùng cơ chế báo thiếu feature hiện có, không coi skip toàn bộ nhóm là đã đạt ma trận chấm.

Điều kiện nghiệm thu cần ghi riêng hai trạng thái: chưa được đồng ý tải HAL H7 và đã được đồng ý/đã cài. Không để “khi có” biến thành skip vô thời hạn; Claude ghi trạng thái và phần chưa nghiệm thu. Hoãn H750 vẫn là quyết định phạm vi chờ chủ dự án, không được coi review này là phê duyệt.

## 3. H2 clock/VOS: thiếu mặc định, miền giá trị và quy tắc codegen

### 3.1 Chuẩn hóa dữ liệu trả về

`bridge/projects.py:118` delegate `clock_tree()` thẳng sang runtime; `bridge/server.py:342` nhận payload dạng dictionary, không lọc riêng các trường M/N/P. `bridge/configuration.py:49` giữ các trường telemetry clock ngoài `type/ts/node`. Vì vậy cần hoàn chỉnh hợp đồng runtime, không thêm công thức H7/H5 vào bridge.

- Giữ các khóa cũ `sysclk`, `hclk`, `pclk1`, `pclk2`, `timclk1`, `timclk2`, `max`, `errors`, `config`; tần số vẫn là Hz. `pclk3`/`pclk4` là trường mới, không phải “như cũ” trong schema mục 29.
- Chốt H5 `pclk4:null` hay bỏ khóa; đề xuất `null` để nhất quán bus không tồn tại của G0. `buses` H5 chính xác là `["apb1","apb2","apb3"]`; H7 có thêm `apb4`. `max` cũng cần giới hạn `pclk3/pclk4` tương ứng.
- `config` phải là clock đầy đủ sau chuẩn hóa, chứa các mặc định đã giải (`apb3`, `apb4` nếu có, `vos`, `q` nếu dùng), để lưu/đọc lại và codegen không tự đoán khác lần trước.
- Chốt xử lý `apb4` trên H5 và khóa H7/H5 trong dự án board cũ: bỏ qua có thông báo hay báo lỗi cấu hình; không âm thầm thay clock của board cũ.
- Chốt `clock` telemetry có bổ sung `pclk3/pclk4/vos` hay chỉ có cây phân tích tĩnh; nếu bổ sung thì đều tùy chọn, giữ tên và đơn vị cũ. Test HTTP config và WS `config_status`/replay, không chỉ test hàm adapter.

### 3.2 HSI, D1CPRE và PLL

41.1 nói H5 reset 32 MHz do HSI64 chia 2, nhưng schema 41.3 không có HSIDIV. Cần tách rõ tần số dao động HSI, hệ số chia lúc reset và đầu vào PLL. Chốt kết quả của `clock:null`, `{}`, `{source:"hsi"}` và starter/codegen không PLL; nếu H2 cố định HSIDIV thì ghi giá trị cố định và cho parser đọc HSIDIV trong code. Tránh suy HSI luôn 32 MHz từ `reset_mhz:32` rồi tính PLL sai.

D1CPRE cố định 1 trên form H7 không có nghĩa code nhập ngoài cũng luôn 1. Cần chốt phân tích code `.ioc`/HAL có D1CPRE khác 1: tính đúng hoặc báo chưa phân tích được, không báo HCLK/timer sai như dữ liệu chắc chắn.

Ghi đầy đủ miền M/N/P/Q, chia AHB/APB, dải đầu vào/VCO và quy tắc lựa chọn PLLRGE/VCOSEL theo chip; quy định `q` mặc định khi không dùng và khi FDCAN dùng PLL1Q. Có preset đầy đủ hợp lệ cho 480/250 MHz, các bus và VOS, kèm `clock_tree.config` kỳ vọng. Dạng rút gọn không giải được tần số phải báo lỗi rõ, không làm tròn âm thầm. Bảng ánh xạ timer → bus và quy tắc nhân clock timer cũng cần chốt cho H7/H5.

### 3.3 VOS và `clock_vos`

Câu “`vos`: 0..3 ... mặc định 1 khi >64 MHz ở dạng rút gọn; H5 tương tự” chưa đủ, và có thể xung đột với câu “dạng rút gọn ... đặt vos tối thiểu hợp lệ”. “Tối thiểu” là số VOS nhỏ nhất hay mức điện áp thấp nhất đủ chạy? Cần quy định bằng bảng:

- Các mức VOS hợp lệ từng chip và ngưỡng SYSCLK/HCLK/PCLK của từng mức, đặc biệt VOS2/3 đang cho nhập nhưng chưa có giới hạn.
- Mặc định lúc reset, khi clock đầy đủ bỏ `vos`, và khi chỉ có `sysclk_mhz`. Không dùng ngưỡng 64 MHz để suy toàn bộ bảng VOS.
- Parser nhận lệnh scale đúng từng HAL H7/H5, không chỉ dò một chuỗi macro của H7. Thiếu cấu hình, cấu hình không hợp lệ và không phân tích được phải phân biệt.
- `clock_vos` là issue mức `error`, có `from:"config"|"code"`; trong `clock_tree.errors`, `config_report.issues` và WS report phải nhất quán. Xác định biên đúng 400/480 và 200/250 MHz, lỗi bus, cùng quy tắc có thể đồng thời có `clock_over` và `clock_vos` như M5.
- Không chặn Run do issue H2; lỗi schema/kiểu dữ liệu vẫn theo cơ chế validate hiện tại. Ghi rõ có cảnh báo runtime `[clock_vos]` hay chỉ báo phân tích tĩnh.

**Đề xuất chính sách codegen:** dạng gọn được tự chọn VOS đủ chạy; cấu hình đầy đủ có `vos` rõ ràng phải được tôn trọng. Nếu VOS không hợp lệ với tần số, codegen trả lỗi/notes theo chính sách cần chốt, không âm thầm nâng điện áp rồi để config và code lệch. Nếu muốn codegen luôn tự sửa như boost M5 thì phải ghi rõ việc chuẩn hóa lại `config`, trường hợp explicit VOS và kết quả `config_report`; mục 29 yêu cầu code sinh biên dịch được và không lệch.

## 4. FDCAN: giữ giao thức M5, bổ sung nguồn clock thật sự đủ dữ liệu

Đồng ý dùng lại tên `FDCAN1/2`, `VHAL_LINK_CAN`, `can_cfg/can_tx/can_rx`, wiring `can.i` và tối đa 2 transceiver. Mục 41.4 cần nói rõ kế thừa toàn bộ 40.8: mode/filter/global filter, DLC 0–8, data/remote, ID chuẩn/mở rộng, cảnh báo stderr và không gửi mọi khung `FDFormat=FDCAN_FD_CAN` kể cả DLC ≤8, không mô phỏng bus-off/TEC như đã giới hạn ở M5. Cụm “khung CAN-FD >8 byte/BRS” ở 41.1 có thể bị hiểu là FD ≤8 byte được hỗ trợ, nên sửa cho khớp quy tắc classic-only.

Điểm thiếu chính là clock nhân:

- H7 cho chọn HSE/PLL1Q/PLL2P, nhưng schema H2 chỉ có PLL1 và Q; không có hệ số PLL2P. Cần chốt đọc PLL2 từ code/`.ioc`, dữ liệu cần lưu, và báo chưa biết nếu không suy được. Không dùng PCLK1 hoặc PLL1Q thay thế PLL2P.
- H5 mặc định PLL1Q: chốt Q mặc định, trạng thái PLL/nhánh Q được enable và xử lý code không khởi tạo nguồn đó. Không tạo bitrate từ một PLL chưa chạy.
- Quy định macro/field cấu hình nguồn nhận được, `ClockDivider` theo từng chip và thời điểm phát/cập nhật `can_cfg` khi RCC thay đổi sau `HAL_FDCAN_Start`. Nếu không hỗ trợ đổi clock khi đang chạy thì ghi giới hạn cụ thể.
- Test H743 ↔ G474 phải cố ý cấu hình hai nguồn kernel khác nhau nhưng cùng nominal bitrate, xác nhận `can_cfg.bitrate`, payload và hai chiều. Chỉ lấy hai ví dụ loopback đổi mode chưa bảo đảm bitrate khớp: G4 mặc định PCLK1, H7 dự thảo mặc định HSE.
- Giữ firmware thật có dây CAN liên node bị HTTP 409 trước build theo mục 25/40.8; không bỏ chặn chỉ vì platform Renode H743 có một controller CAN.

Ma trận 41.6 hiện chỉ có H743 ↔ G474, trong khi 41.4 quảng bá FDCAN cho H5. Cần thêm H563 loopback và ít nhất một đường FDCAN H563 qua transceiver; thêm ánh xạ FDCAN2/slot đảo thứ tự, cặp chân sai hoặc trùng controller bị từ chối. Không gắn `can.0` cứng với FDCAN1.

## 5. Profile, Serial, import và dữ liệu phần cứng cần Claude chốt

| Nội dung | Yêu cầu để bridge kiểm được |
|---|---|
| Serial USART3 | Kế thừa ưu tiên 40.8: explicit `vhal.json.wiring.serial` → profile → suy UART duy nhất khi profile không có mặc định. `ser=3` phải đúng cả khi code dùng nhiều UART. Test TX và RX echo qua WS, console không lẫn UART phụ, explicit override, measured UART và restart. Không thêm `port` vào WS `uart_rx`. |
| B1 kích cao | Chốt đồng bộ `wiring.buttons[0].active_low`, `buttons[0].default_active_low`, `layout.parts[B1].active_low` đều false. WS `btn.state` vẫn là nhấn/thả logic, không đổi thành điện áp chân. Test thả → nhấn → thả, EXTI và replay, không chỉ so ba trường manifest. |
| Chân ngoại vi | Profile phải có đúng khả năng `link`, `onboard`, analog/PWM, TX/RX và các cặp controller hợp lệ; API pin choices và wiring phải cùng nguồn. Không chỉ thêm tên PA–PK rồi cho mọi chân cùng capability. |
| Ví dụ ADC/PWM | 41.4 yêu cầu PWM LD1 PB0; cần Claude xác nhận timer/channel/AF thật, wiring LED và ADC A0 hợp lệ, cùng output `DUTY=999`. Kiểm cả ba LED độc lập, không kế thừa nhầm LED D13/PA5 của Nucleo-64. Đây là yêu cầu kiểm chứng, chưa kết luận chân sai. |
| `specs` | `clock_mhz` là tối đa như M5; `unsimulated` mảng chuỗi. H743 ghi “RAM 1 MB” nhưng cộng các vùng liệt kê là 1056 KB; cần định nghĩa `ram_kb` có tính ITCM không và phân biệt tổng RAM với vùng linker AXI 512 KB. Không để UI/manifest/test dùng ba tổng khác nhau. |
| Cache/MPU chỉ API | Không thêm feature mô phỏng timing. Danh sách no-op cần giữ đúng chữ ký/kiểu trả về từng HAL/CMSIS; câu “trả HAL_OK” không áp chung cho hàm void. Ví dụ `CACHE OK` chứng minh gọi API, không chứng minh mô hình cache hoạt động. |
| Import | Thêm H7/H5 vào `STM32_FAMILIES`, `SERIAL_UARTS`, nhận diện `.ioc`/header, lọc nguồn CubeMX và H2 parser/codegen ở runtime. Không chỉ thêm hai id vào manifest. |

Ở thời điểm đọc, `c-runtime/project/project.py:51–57` mới có F4/L4/F1/G0/G4; nhận diện chip/header quanh dòng 296–338 chưa có H7/H5. `c-runtime/project/config.py` còn mapping chip/family ở các dòng 1299, 1816, 1844 và codegen clock cũ quanh 1933. Đây là khoảng trống triển khai M6 thuộc Claude, không phải lỗi hồi quy đã chứng minh. Bridge không chữa bằng suy đoán family.

Import cũng cần chốt thứ tự bằng chứng `.ioc` cụ thể so với header họ và `vhal.json`: giữ explicit board và phát `board_conflict` theo cơ chế hiện có. Test header đơn lẻ không có `board_guess`, `.ioc` đơn lẻ, `.ioc` + header nhất quán, mâu thuẫn `vhal.json`, và trường hợp nhiều `.ioc`/header hai họ. Không vì “mỗi họ chỉ một board” mà nhận mọi chip H7/H5 chưa hỗ trợ thành hai Nucleo này mà không ghi giới hạn suy đoán.

## 6. Trả lời ba câu hỏi mở cuối mục 41

1. **Morpho CN11/CN12 ở 2D:** từ bridge, cần profile chứa đầy đủ chân có thể nối và ánh xạ header đúng; không buộc mọi header phải luôn hiện cùng lúc. Đề xuất profile khai báo đủ Zio + morpho, UI có thể thu gọn theo quyết định thiết kế. Nếu chỉ khai báo Zio thì phải chỉ rõ chân nào thực sự có thể dùng; không để validator nhận dây mà người dùng không thể tìm/nhìn thấy. Quyết định phạm vi hiển thị và thay đổi UX lớn thuộc Claude/chủ dự án theo AGENTS §7.
2. **H563 giống Pico:** đủ về luồng chọn engine nếu giữ cùng metadata `emulator:null`, `available:false`, `features:[]`, `reason` và cùng đường từ chối trước build. Chỉ giống giao diện nhưng thiếu lý do hoặc vẫn cho gửi chấm firmware thật thì chưa đủ. Không cần nhánh H563 trong bridge.
3. **Cho chọn VOS hay tự chọn:** đề xuất giữ `clock.vos` tùy chọn và hỗ trợ explicit trong dữ liệu chuẩn; dạng rút gọn tự chọn mức đủ chạy rồi trả mức đã giải trong `config.vos`. UI có thể để lựa chọn nâng cao. Phải chốt chính sách explicit VOS sai như §3.3; không vừa báo sai một mức vừa sinh code âm thầm dùng mức khác.

## 7. Đề nghị bổ sung tiêu chí kiểm thử và bàn giao

- Manifest/API không mất các khối mới, đúng 2 id và 7/6 ví dụ; kiểm chính xác tên/đường dẫn và tải nội dung ví dụ, không chỉ đếm. Lab01–03 khai báo starter/solution đầy đủ, lab04 bị từ chối trước compile.
- Native chấm lab01–03 × hai board; Renode H743 chỉ nghiệm thu theo ma trận capability đã chốt. H563 và H743 thiếu công cụ phải bị từ chối trước build khi chọn emulator, không fallback.
- Bổ sung ADC xuyên WS, Serial RX/TX, B1 EXTI/replay, H5 FDCAN như các mục trên. H2 kiểm config lưu/đọc lại, codegen biên dịch và không lệch, `clock_vos` từ config lẫn code, lỗi bus và trường tùy chọn qua HTTP/WS.
- Khi có Renode H743: kiểm ADC input theo thang đã chốt, console USART3, B1/EXTI, clock và lab theo feature; giữ khóa `.agent_tmp/TEST_LOCK`, tự dọn tiến trình. Không nghiệm thu firmware thật chỉ bằng metadata `available`.

**Báo cáo lượt rà soát:** chỉ tạo `bridge/REVIEW_M6_CONTRACT.md`. Không sửa code/spec/profile/UI; không viết hay chạy test, không chạy venv, không chạy git, không tải gì. Không lệch phạm vi yêu cầu. Các điểm runtime/UI cần chuyển Claude đã ghi trong báo cáo; chưa tự sửa hoặc kết luận chúng là lỗi đã tái hiện. Một số lệnh đọc PowerShell nhiều biểu thức không trả kết quả đã được ngắt; đã đọc lại bằng lệnh đơn, không mở emulator/server hay chạy tác vụ nền.
