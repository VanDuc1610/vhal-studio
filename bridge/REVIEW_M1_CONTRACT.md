# Góp ý hợp đồng M1 — phía bridge

Ngày: 01/12/2026. Cơ sở: `PROJECT_SPEC.md` mục 36 (DỰ THẢO), đối chiếu tĩnh mã bridge, manifest, lab và API emulator hiện tại. P3 đã đóng. Đây là góp ý trước triển khai; không sửa code, không chạy build/pytest và không coi các test đề xuất dưới đây là kết quả nghiệm thu.

## 1. Kết luận và phạm vi cần chốt

Bridge có thể tiếp nhận `nucleo_f401re` và `stm32f407g_disc1` qua dữ liệu hiện có, không cần thêm nhánh chọn theo tên board. Điều kiện là runtime cung cấp đầy đủ profile native, đăng ký emulator, wiring và nội dung lab/ví dụ. Mục 36.5 nên ghi “rà và giữ luồng đọc dữ liệu” thay vì mặc định bridge hiện còn danh sách F446/F411 cứng.

Ưu tiên chốt trước khi viết code:

1. Giữ schema `/api/boards` hiện tại hay mở rộng để công bố capabilities native; ai sở hữu dữ liệu đó.
2. Wiring Discovery đầy đủ: LED slot 4–7, các slot nút còn lại, ADC PC1/PC2, USART2, I2C1 và các part mặc định khác.
3. F401 hỗ trợ cụ thể lab nào; F407 chỉ lab01–03, với starter/solution riêng nhưng cùng scenario theo slot.
4. Phạm vi thật của `features`, đặc biệt Renode thiếu WS2812 và phần cứng onboard Discovery không mô phỏng.
5. Bộ nhớ F407, clock mặc định so với clock tối đa, và tiêu chí kiểm ví dụ F103 có cả DS18B20 lẫn NeoPixel.

## 2. Rà danh sách board: chỗ nào thực sự hardcode

Không thấy literal `nucleo_f446re`/`nucleo_f411re` trong các tệp Python trực tiếp thuộc `bridge/` khi rà mã hiện tại. Các literal trong test là fixture/ca kiểm thử, không phải danh sách hỗ trợ dùng khi chạy ứng dụng.

| Vị trí hiện tại | Hành vi và góp ý M1 |
|---|---|
| `bridge/boards.py:10–19` | `load_manifest()` đọc `c-runtime/boards/boards.json`; `get_board()` tìm theo `id`. Không thêm allowlist tại bridge. |
| `bridge/server.py:528–534` | `/api/boards` duyệt manifest, ghép trường `emulator=engines.get(id)`. Hai profile mới tự xuất hiện khi manifest được cập nhật. |
| `bridge/emulator.py:48–68` | `engines()` gọi runtime `api.engines()`; `validate()` kiểm board trong manifest, tên engine, availability và `virtual_clock` khi chấm. Không chọn Renode theo tiền tố `nucleo_`. |
| `bridge/emulator.py:166–168` | Pool khởi động nếu có bất kỳ engine Renode khả dụng; đã không liệt kê board. Cần kiểm việc mượn máy đúng board mới ở runtime pool. |
| `bridge/compiler.py:97` trở đi | Native dùng `lang`, `sources`, `include_dirs`, `defines` và plan của runtime. Không có nhánh F446/F411; `generic` là ngoại lệ kiểm toolchain, không phải danh sách STM32. |
| `bridge/grade.py:919–937, 973–1023` | Danh sách board lab lấy từ khóa `lab["solutions"]`; chấm kiểm membership và `requires` theo engine. Không có allowlist Nucleo riêng. |
| `bridge/boards.py:34–56`, `bridge/server.py:524–526` | “samples” thực tế là `/api/examples`, lấy từ `examples_dir` từng profile; ví dụ nhiều board có `board: null, multi: true`. Không cần endpoint samples mới. |
| `bridge/runner.py:292–389` | Input identity/reset theo board và wiring đã resolve; Runner không chọn engine hay giải chân MCU. Không đưa bảng PA/PD/PE vào bridge. |

Các danh sách cứng cần runtime cập nhật, không thuộc code bridge:

- `c-runtime/emu/api.py:18–19`: tuple `STM32`/`ESP32`; `engines()` và `build()` đều dùng chúng. Chỉ thêm profile vào manifest chưa đủ để chạy Renode.
- `c-runtime/emu/build_stm32.py:17` trở đi: `BOARDS`, startup, define, CPU và linker theo board; không được để hai board mới vô tình dùng linker F446 mặc định.
- `c-runtime/emu/renode_runner.py:37`: `FAMILY` cần **hai khóa board mới có giá trị `f4`**. Câu “FAMILY thêm f4” ở 36.3 chưa chính xác vì giá trị `f4` đã tồn tại.
- `c-runtime/labs/*/lab.json`: map `solutions` và `starters` là khai báo hỗ trợ có chủ đích, phải bổ sung từng bài. Không suy ra “mọi STM32F4 đều làm được mọi lab”.
- Các fixture ở `bridge/tests/test_emulator.py`, `test_grade_api.py` và ca đặc thù Nucleo trong `test_boards.py` có literal board. Giữ ca đặc thù có ý nghĩa; bổ sung test board mới và test board giả trong manifest/API để bắt việc thêm allowlist về sau. `PROFILES`/`EXAMPLES` của `test_boards.py` vốn đã lấy từ dữ liệu.

## 3. Hợp đồng engine và features

Đề xuất M1 giữ API tương thích: `/api/boards` vẫn trả mảng profile, mỗi profile có `emulator: null | {emulator, available, features}`. Request tiếp tục dùng `engine: "native" | "emulator"`; `renode` là loại backend trong metadata, không phải giá trị engine mới.

- Manifest là nguồn danh tính/profile native; `api.engines()` là nguồn metadata emulator. Board trong manifest nhưng chưa có engine vẫn hiện với `emulator: null`. Có hỗ trợ nhưng thiếu công cụ phải trả bản ghi `available: false`, thay vì làm mất board. Chọn emulator không khả dụng phải báo lỗi; không âm thầm chuyển native.
- Hiện manifest không có trường `features` native, bridge cũng không tự tạo. Yêu cầu “features theo engine” ở 36.5 cần chốt rõ: nếu muốn công bố cả native, runtime cần định nghĩa schema và nguồn trước, bridge chỉ chuyển tiếp. Không lấy `emulator.features` làm capabilities native, không gắn danh sách suy đoán theo họ chip.
- `api.py` hiện dùng chung `FEATURES["renode"]` cho mọi STM32. Runtime cần xác nhận từng tính năng hoạt động trên hai board mới trước khi quảng bá; nếu khác nhau thì trả features riêng theo board trong cùng schema. `available` là trạng thái công cụ, không thay thế bằng chứng chức năng.
- `virtual_clock` bắt buộc cho chấm emulator; giữ handshake `ready.clock == "virtual"`, `run/until`, `time` và `sync` hiện hành. Clock CPU 84/168 MHz không thay đơn vị ms hoặc quy tắc thời gian chấm.
- P3 hiện quảng bá `ds18b20` trên Renode nhưng chưa có `ws2812`. M1 không tự nâng capabilities chỉ vì F407/F401 là F4. Giữ xử lý `unsupported` của bài WS2812 và kiểm hồi quy P3.
- Không công bố LIS3DSH, CS43L22, mic hoặc USB như tính năng mô phỏng. Chú thích pin/cảnh báo H1/H2 không đồng nghĩa thiết bị đã có model. F103 “không có FPU” cần trường mô tả/giới hạn hoặc báo cáo rõ; `features` hiện là danh sách tính năng có hỗ trợ, không chèn chuỗi phủ định rồi mong UI/bộ chấm tự hiểu.

## 4. Bộ chấm và wiring Discovery

Giữ chấm theo slot, không theo mã chân vật lý: `gpio.pin=0`/`pwm.pin=0` và điều kiện scenario `gpio: 0`/`pwm: 0` chỉ LED0; `btn.id=0` chỉ nút 0; `adc.ch=0` chỉ ADC0. Với Discovery, runtime ánh xạ LED0 → PD12, BTN0 → PA0, ADC0 → chân đã chốt. Mã chân `cổng*16+số` thuộc wiring/env runtime, không đưa PD12=60 hoặc PE15=79 vào trường chỉ số LED.

- Tin `btn.state=1` tiếp tục nghĩa là đang nhấn và `0` là nhả. Runtime đổi ra mức điện theo `active_low`; bridge không đảo lần nữa cho Discovery. Manifest `buttons[].default_active_low`, `wiring.buttons[].active_low`, plan đã resolve và firmware phải nhất quán `false` cho PA0.
- Chốt `leds` slot 0–3 lần lượt PD12/PD13/PD14/PD15; slot 4–7 phải có tên chân hợp lệ cụ thể hoặc biểu diễn không lắp theo schema runtime hiện hành. “4 chân trống” chưa đủ để sinh wiring. Chốt cả số slot nút và các part mặc định; không để `leds`/`buttons` dùng cho UI lệch wiring thực.
- Đề xuất chốt ADC mặc định PC1/PC2 như dòng sửa 36.2, đồng thời sửa dòng PA1/PA2 cũ. USART2 PA2/PA3 và I2C1 PB8/PB9 phải xuất hiện nhất quán trong manifest, plan, ví dụ, target và dữ liệu H2. Kiểm cả `funcs` TIM4_CH1/AF của PD12 cho lab03.
- F401: đề xuất khai báo lab01–09 sau khi starter/solution Nucleo và wiring từng bài đều được kiểm. Nếu chưa kiểm đủ thì chỉ khai báo tập đã đạt; 36.3/36.5 cần nêu tập nghiệm thu cụ thể. Không chỉ sửa `solutions` mà thiếu `starters`, hoặc mở bài chứa ngoại vi không có trên F401.
- F407: chỉ thêm vào `solutions` và `starters` của lab01–03, dùng `disc1.c`. `/api/labs` hiện trả tất cả lab cùng trường `boards`; UI lọc theo trường này. Gửi yêu cầu chấm trực tiếp lab04–09 vẫn phải bị từ chối bởi membership trong bộ chấm.
- Lab01–03 hiện không có override `wiring`; chúng có thể dùng wiring mặc định từng board và dùng chung scenario. Sau này nếu có override bằng chân Nucleo, không áp nguyên sang Discovery. Schema hiện chỉ có một `lab.wiring` dùng chung; chỉ thêm override theo board nếu có nhu cầu cụ thể và chốt với runtime/UI.
- Lab03 còn kiểm UART lệnh `adc`, ADC ban đầu và cập nhật PWM đúng hạn. `disc1.c` phải đáp ứng toàn bộ scenario hiện tại, không chỉ làm LED sáng theo biến trở. Lab01 chấm chu kỳ LED0 và yêu cầu LED1–7 luôn tắt, nên ví dụ “4 LED quay vòng” không tự thay lời giải lab01.
- `requires` hiện chỉ được so features khi chấm emulator; riêng WS2812 có nhánh unsupported P3. Không dùng `requires` để thay việc khai báo board của lab. Các thay đổi phải dùng chung đường CLI/API, không tạo logic riêng cho HTTP.

## 5. Samples, bộ nhớ, clock và F103 còn mơ hồ

- Hai profile cần `examples_dir` riêng: `examples/nucleo_f401re`, `examples/stm32f407g_disc1`. F401 lấy sáu ví dụ 01–06 hiện có của F411; F407 năm ví dụ như 36.4. Giữ tên/board/code hoặc files theo `/api/examples`; thư mục nhiều file phải bảo toàn `vhal.json`/`pinout.json` qua bộ lọc runtime. Không nhân đôi ví dụ multi-board hoặc gắn chúng nhầm vào board mới.
- “F401 dùng lại số liệu F411, trừ define/clock/bộ nhớ” cần liệt kê thêm `id`, tên hiển thị, macro `VHAL_BOARD_*`, thư mục ví dụ, nhãn chip và capabilities ngoại vi đúng chip. Không sao chép nguyên profile rồi chỉ đổi `STM32F401xE`.
- Cụm F407 “192 KB (+64 KB CCM)” cần kiểm và chốt lại bằng bảng vùng nhớ/địa chỉ: 192 KB đang tính gồm CCM hay chưa? Không suy ra một khối SRAM liên tục hoặc cộng thêm CCM vào RAM chính từ câu này. Linker, repl, dữ liệu H2 và test biên vùng nhớ phải cùng cách hiểu; ghi riêng giới hạn DMA/CCM nếu có mô hình liên quan.
- Phân biệt clock tối đa và clock lúc reset/mặc định. Chốt nguồn clock F401 của ví dụ, HSI hay HSE từ ST-LINK; chốt cách Renode xử lý nguồn đó. Với ví dụ F407 168 MHz, kiểm giá trị H2 và `SystemCoreClock`, APB/timer clock, độ dài `HAL_Delay` và chu kỳ PWM/ngắt, không chỉ kiểm chuỗi UART “168000000”.
- Ví dụ F103 `18_p3_onewire_neopixel` cần tách tiêu chí: DS18B20 trên Renode có thể kiểm độc lập; WS2812 chưa được Renode quảng bá. Chốt mẫu này chạy native đủ hai part và Renode báo thiếu WS2812, hay tạo biến thể chỉ DS18B20 cho Renode. Không yêu cầu pass nguyên mẫu hai part trên Renode trong khi giữ nguyên capabilities P3.
- Rà lab F103 phải ra danh sách hỗ trợ/không hỗ trợ có lý do; board mặc định chỉ có LED PC13 kích thấp, không có nút mặc định, nên không thêm hàng loạt `bluepill_f103` vào lab Nucleo chỉ dựa vào việc compile thành công.

## 6. Đề xuất test sau khi hợp đồng chốt

Tạo `bridge/tests/test_phase_m1.py` khi triển khai, chia test hợp đồng không cần tool và test tích hợp có công cụ. Bản review này không tạo test/code.

| Nhóm | Điều kiện đạt đề xuất |
|---|---|
| Manifest và `/api/boards` | Có đúng hai id mới, không trùng, không mất board cũ; trường build/wiring đủ; ghép đúng metadata emulator theo id. Dùng manifest có board giả để chứng minh bridge không phụ thuộc tên Nucleo. |
| Availability/engine | Hai board mới đều chọn được native; emulator có bản ghi Renode và `virtual_clock`; kiểm missing API, missing tool, engine sai, board sai. Lỗi Run/chấm không thay process đang chạy hợp lệ và không tự đổi engine. |
| Lab metadata | F401 xuất hiện đúng tập lab đã chốt, đủ starter/solution; F407 đúng lab01–03. Gọi chấm trực tiếp F407 lab04 bị từ chối. `/api/labs` giữ schema hiện tại. |
| Grade thật | Tối thiểu lab01 F401/F407 native như 36.5; mở rộng lab02/03 F407 để bắt sai cực nút, sai chân ADC/PWM/UART. Lời giải đạt toàn điểm, lỗi chu kỳ/cực nút/scale PWM phải bị phát hiện. F401 chạy toàn bộ lab được công bố. |
| Renode thật | Cùng lời giải/scenario trên hai board khi công cụ sẵn sàng; thiếu công cụ thì skip có lý do riêng. Máy nghiệm thu M1 bắt buộc chạy các ca Renode, không tính toàn bộ skip là đạt. Kiểm cả khởi động cold và pool, trả lease/dừng không rò process. |
| Slot và cực tính | Nhấn/nhả PA0 kích cao và PC13 kích thấp cho cùng `btn.state`; LED0 đúng PD12/PA5. PWM slot 0 đúng TIM4_CH1 trên Discovery; ADC0 đọc đúng PC1 nếu hợp đồng chốt PC1. Có ca PE15 qua plan/env để bắt giới hạn cổng/pin cũ. |
| Samples | `/api/examples` đủ 6 F401 + 5 F407 với tên đã chốt, nội dung đúng board; có dự án nhiều file giữ metadata H2. Build/ready và hành vi cơ bản trên cả engine được công bố, giữ ví dụ multi-board cũ. |
| Chuyển board/cache | Nucleo → Discovery reset input theo wiring, không giữ trạng thái nút cũ sai cực; hai node độc lập. Build cache phân biệt F411/F401/F407 và define/profile: `build_cache.runtime_key()` đã hash toàn profile, cần kiểm hồi quy thay vì thêm khóa thủ công theo tên. |
| Tính năng âm | F401 dùng TIM6/7, USART3, CAN hoặc ADC không có phải lỗi compile theo hợp đồng native và HAL thật; không gán lỗi đó thành “board không hỗ trợ engine”. Renode thiếu WS2812 giữ kết quả unsupported P3; onboard Discovery không có model thì không xuất hiện như feature đã hỗ trợ. |
| Hồi quy | Giữ các ca F446/F411/L476/F103/ESP32, grading đồng hồ ảo và P1–P3; test F103 phần được công bố và báo cáo rõ phần chưa hỗ trợ. Chạy nhóm M1 trước, rồi bridge pytest cùng các check runtime/UI ở 36.7 theo điều kiện công cụ. |

Phân công đề xuất: runtime sở hữu board/chân, shim/target/linker/repl, capabilities và nội dung lab/ví dụ; bridge giữ adapter dữ liệu, validation, đường chấm và test hợp đồng; UI lọc board/lab, hiển thị layout, màu LED và cực nút theo dữ liệu. Mục 36 chỉ nên chuyển sang hợp đồng chốt sau khi các lựa chọn ở phần 1 được ghi cụ thể vào spec.
