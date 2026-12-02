# M5 — Góp ý hợp đồng từ phía bridge

Ngày: 02/12/2026. Người rà soát: Codex. Căn cứ: `PROJECT_SPEC.md` mục 40 (DỰ THẢO), mục 15.3, 25, 29, 36; mã bridge và các adapter runtime hiện có.

**Kết luận:** hướng manifest + `emu/api.engines()` phù hợp, chưa thấy lý do thêm danh sách board hoặc nhánh `stm32g0`/`stm32g4` vào bridge. Cần chốt các điểm dưới đây trước brief triển khai, nhất là Serial mặc định, feature G071, giới hạn transceiver, giao thức FDCAN classic và dữ liệu boost. Đây là rà soát tĩnh; không xác nhận thông số phần cứng bằng datasheet hay chạy firmware.

## 1. Những giả định hiện có và chủ sở hữu

Các số dòng là vị trí tại thời điểm rà soát, có thể dịch khi Claude triển khai M5.

| Vị trí | Hiện trạng | Tác động / đề nghị |
|---|---|---|
| `bridge/boards.py:10–18`, `bridge/server.py:564–567` | Đọc nguyên manifest, ghép `emulator=engines.get(id)` | Giữ nguyên; profile G0/G4 và trường mới phải đi qua `/api/boards` không mất dữ liệu. `features` của emulator nằm trong metadata engines, không tự thêm vào profile. |
| `bridge/emulator.py:55–72` | Native chỉ cần board tồn tại; emulator theo `available`, `features`, `virtual_clock`; chỉ có ngoại lệ family AVR | G0/G4 đi được theo cơ chế chung. Tuy nhiên thông báo dự phòng vẫn ghi `CMSIS/HAL F4`, thông báo thiếu `virtual_clock` vẫn nói QEMU. Đây là giả định trong câu báo lỗi bridge, nên sửa câu chung trong brief, không thêm điều kiện family. Ưu tiên nguyên `reason` của runtime. |
| `bridge/compiler.py`, `bridge/grade.py`, `bridge/server.py` | Có nhánh AVR phục vụ kiểm tra AVR; không thấy whitelist STM32 F4/L4/F1 trong mã bridge được rà | Không mở rộng nhánh AVR cho M5. Các tên STM32 trong test cũ là fixture/hồi quy, không phải danh sách board được hỗ trợ. |
| `bridge/buses.py:17–33, 53–63, 197–211` | `port` là chuỗi dài 1–32; env tách theo `;` và `:`; không regex `CAN\d` | `FDCAN1`–`FDCAN3` hợp lệ sẵn. Cần test xuyên env → `can_cfg` → `can_tx` → `can_rx` → snapshot/log, tránh chỉ test validator. |
| `bridge/buses.py:80–88` | Gắn port vào `can.i` bằng cặp chân TX/RX, có fallback theo thứ tự port nếu không khớp | Không suy ra slot từ hậu tố `FDCANn`. Cần test slot đảo thứ tự, port cấu hình lại và nhiều FDCAN trên cùng node để tránh giao nhầm transceiver. |
| `bridge/links.py:211–226`, `bridge/configuration.py:11–13, 49–65` | `uart_cfg.port` và khóa measured UART là chuỗi, không hạn chế USART | `LPUART1` được nhận như UART khác; việc chọn console và ánh xạ số ô shim thuộc runtime. |
| `bridge/projects.py` | Delegate prepare/analyze/wiring/H2 sang runtime | Các thiếu sót runtime dưới đây phải giao Claude, không chữa bằng bridge đoán family hoặc sửa manifest. |

### Các chỗ runtime cần Claude mở rộng (không sửa trong lượt này)

- `c-runtime/project/project.py:50–54`: `SERIAL_UARTS` chỉ có `stm32f1`, `stm32f4`, `stm32l4`. Thêm profile G4 mà chưa thêm ánh xạ sẽ làm `wiring.serial="LPUART1"` bị từ chối. Regex `_UART_INIT` đã có `LPUART1`, bản thân tên này không phải điểm thiếu.
- `project.py:2128–2140`: `resolve_serial()` fallback cứng `USART2`; `project.py:2224–2226` sinh `ser=` theo bảng family và ngoại lệ USART2. Cần đồng bộ tên console, số ô shim và firmware Renode.
- `project.py:2397, 2578`: danh sách family F4/L4/F1 dùng khi lọc nguồn STM32 và kiểm `main`. Cần đưa G0/G4 vào chính sách import/build tương ứng; tránh biên dịch cả HAL/startup nhập từ CubeMX vào native.
- `project.py:284–328`: nhận diện `.ioc`/header còn các chip/họ cũ. Header G0/G4 có `HAL_Init()` có thể rơi vào suy đoán F4 nếu không nhận diện trước fallback chung.
- `c-runtime/project/config.py:20–68`: bảng chip, board clock và APB hiện chưa có G0/G4. `config.py:1241, 1700–1705, 1721, 1749` còn mapping F4/L4/F1 cho phân tích HAL, latency, nhãn và sinh header. Chỉ bổ sung clock table chưa đủ để H2 codegen hoạt động.
- `config.py:508`: `.ioc` chỉ nhận tín hiệu CAN bằng `CAN\d?_(TX|RX)`; `config.py:796`: nhận instance chỉ gồm `...|CAN`; `config.py:1282`: measured AF phân loại CAN bằng `startswith("CAN")`. Các điểm này chưa nhận `FDCAN`. Phải mở rộng theo `cans`/tên ngoại vi thật và giữ `CAN`, `CAN1`, `CAN2`, `TWAI` cũ.
- `config.py:1277–1279` dùng `_AF_F4` khi đổi số AF thành tín hiệu; G0/G4 cần mapping đúng chip hoặc phát tên tín hiệu rõ ràng. Không suy AF G4 bằng bảng F4.
- `project.py:56`: `LIMITS["can"] == 2`, khớp mục 25.2 hiện tại. Mục 40 nói G474 có FDCAN1–3 nhưng chưa chốt số transceiver được gắn đồng thời; xem mục 3 dưới đây.

Các mục trên là khoảng trống cần triển khai M5 trong phần Claude quản lý, không phải kết luận hồi quy của phase cũ.

## 2. Serial Monitor với LPUART1: cần chốt thứ tự ưu tiên

Mục 40.2 đặt G4 mặc định `LPUART1`, trong khi mục 15.3 và hàm hiện tại có quy tắc bỏ trống thì chọn UART duy nhất trong code, nếu không chọn `USART2`. Cần mô tả rõ quan hệ giữa mặc định profile và tự chọn theo code, không âm thầm đổi hành vi các board cũ.

Đề xuất chốt cho M5:

1. `vhal.json.wiring.serial` được người dùng đặt rõ luôn thắng; tên phải có trong `uarts` của board.
2. Khi không đặt rõ: giữ khả năng chọn UART duy nhất theo mục 15.3; khi không có hoặc có nhiều UART thì dùng mặc định profile (`USART2` cho G071, `LPUART1` cho G431/G474). Nếu muốn mặc định profile luôn thắng cả quy tắc UART duy nhất, cần ghi rõ thành ngoại lệ M5 trước khi viết test.
3. Chốt ánh xạ `LPUART1` tới ô UART shim; không để số 6 bị nhầm thành USART6. Renode phải dùng đúng instance LPUART và cùng console logic.
4. Giữ WS `uart_rx` dạng `{type,text}` hiện có: bridge không cần thêm `port`. UART console phát `uart_tx` dùng cho Serial Monitor/bộ chấm; UART vật lý khác dùng `link_tx`, không trộn vào văn bản console.

Test phải có TX và RX thật: chương trình echo bằng `HAL_UART_Receive`/API được shim hỗ trợ, nhận chuỗi gửi qua WS rồi trả trên console. In một dòng qua LPUART chỉ kiểm được TX. Thêm UART khác in marker riêng để bắt lẫn console, thử explicit USART khác và chạy lại để bắt cấu hình cũ còn lưu. `uart_cfg`/H2 phải giữ khóa `LPUART1` đầy đủ.

## 3. FDCAN classic qua hợp đồng mục 25

Đồng ý tái sử dụng `can_cfg/can_tx/can_rx/can_err`, env `VHAL_LINK_CAN` và dây `can.i`. Cần bổ sung M5 một cách tương thích, không đổi tên `port` thành `CAN1`.

| Điểm cần chốt | Đề xuất để bridge có thể kiểm được |
|---|---|
| Tên port | `FDCAN1`, `FDCAN2`, `FDCAN3` xuyên toàn tuyến; ví dụ `VHAL_LINK_CAN="FDCAN1:PA12:PA11"`. Profile ghi riêng `tx` và `rx`; cụm PA11/PA12 trong dự thảo phải hiểu RX/TX, không đảo TX thành PA11. |
| Số transceiver | Chốt G474 vẫn tối đa 2 slot theo mục 25, nhưng chọn được bất kỳ controller hợp lệ, hay tăng giới hạn để dùng cả 3. Không tự tăng `LIMITS` hoặc sửa mục đã chốt trong lượt review. Có FDCAN3 trong profile không đồng nghĩa bắt buộc có `can.2`. |
| Ghép controller/slot | Cặp TX/RX phải thuộc cùng controller; hai slot không dùng trùng controller/chân. `can.0` có thể nối FDCAN3, không bắt buộc FDCAN1. |
| Bitrate | FDCAN dùng nominal timing và nguồn kernel clock FDCAN, không áp nguyên công thức PCLK1 của bxCAN mục 25.3. Chốt nguồn/mặc định, prescaler, nominal segment/SJW và thời điểm phát lại `can_cfg` sau đổi clock. |
| Mode | Ánh xạ HAL FDCAN sang `normal/loopback/silent/silent_loopback` đang có. Internal loopback tự nhận tại runtime, không lên bus và không gây `no_ack`; test loopback riêng không thay cho test hai board. |
| Classic frame | Đổi hằng `FDCAN_DLC_BYTES_n` sang số byte `dlc=0..8`; phân biệt standard/extended ID, data/remote, RTR không mang payload. Giữ nguyên giới hạn 8 byte của bridge. |
| Filter / ACK / lỗi | Runtime lọc RX và gọi callback FIFO0 khi bật notification. Bridge phân phối khung và ACK theo mục 25, không chạy bộ lọc HAL. Cần chốt API/cờ lỗi FDCAN phản ánh `no_ack`, TEC, bus-off và restart tương đương phần bxCAN hiện có. |
| FD/BRS không hỗ trợ | Dự thảo mới nói FD >8 byte/BRS: còn khung có cờ FD nhưng DLC ≤8 thì xử lý thế nào? Đề nghị từ chối mọi frame format FD hoặc BRS, cảnh báo và không phát `can_tx`; không âm thầm cắt dữ liệu. Đây là đề xuất cần Claude chốt. |
| Cảnh báo | Chốt `fdcan_fd_unsupported` xuất ở đâu: stderr `[vhal] WARN`, event có schema hay cảnh báo phân tích tĩnh. Tham số header thường chỉ biết lúc chạy; test phải quan sát đúng kênh được chốt, không đòi nó xuất trong response build. |

Cần hồi quy một cặp G4 FDCAN ↔ F446 bxCAN hoặc ESP32 TWAI ở cùng nominal bitrate. Cặp G474 ↔ G474 có thể cùng mắc lỗi đổi tên/timing mà test vẫn xanh. Firmware thật với dây CAN liên node vẫn HTTP 409 theo mục 25; không lấy việc Renode thiếu feature `can` để cho phép chạy dây này.

## 4. Engines/features, nút B1 và chấm lab

- Tên engine trên request vẫn `native` hoặc `emulator`; `renode` là loại emulator trong metadata, không phải giá trị request mới. `/api/boards` giữ nguyên `available`, `reason`, `features` từ runtime; native không phụ thuộc việc Renode đã cài/sẵn sàng.
- `virtual_clock` cần được công bố rõ cho cả ba Renode nếu định chấm bài. `available=true` mà thiếu `virtual_clock` hiện bị bộ chấm từ chối; không được giả lập grade bằng đồng hồ thật để vượt kiểm tra này.
- Câu “features như STM32 khác” chưa đủ làm expected test: cần danh sách chính xác và quyết định cuối cho G071 (`btn`, `exti`). Không để test đóng phase tự thích nghi với bất kỳ danh sách bị thiếu nào rồi vẫn đạt.
- Nếu G071 Renode chưa có EXTI: lab02 có thể chạy polling hay bắt buộc EXTI? Feature `btn` chỉ input nút, `exti` là ngắt ngoài; chỉ lỗi EXTI chưa tự chứng minh phải bỏ cả `btn`. Cần thử đường input/polling rồi ghi lý do của từng feature thiếu.
- `bridge/grade.py:995–998` kiểm `metadata.requires` với engine, nhưng không tự suy feature cần từ code/kịch bản, ngoài xử lý riêng WS2812. Metadata lab01–03 hiện không thấy `requires` cho nút/EXTI. Vì vậy bỏ `btn/exti` khỏi engine chưa bảo đảm lab02 bị từ chối sớm: có thể vào grade rồi timeout hoặc sai điểm.
- Chốt ma trận lab × engine × board: lab01/03 có được chấm trên G071 Renode khi thiếu EXTI không; lab02 bị từ chối với lỗi feature hay có solution polling hợp lệ. Nếu cần metadata yêu cầu riêng theo engine/board, Claude phải chốt schema/default tương thích trước; không thêm nhánh G071 vào bridge cho qua.
- `/api/labs` tiếp tục liệt kê lab chung kèm `boards`, `starters` theo board, không xóa lab04 khỏi toàn bộ response. Ba board mới chỉ có lab01–03; gửi grade lab04 cho các board này phải bị từ chối trước compile. G431/G474 được dùng chung file G4 nhưng cần entry riêng trong metadata.
- B1 luôn là trạng thái logic `btn.state=1` (nhấn); `active_low` do runtime chuyển thành mức điện. Kiểm cả nhấn, giữ, nhả và cạnh rising/falling ở G0 để bắt đảo callback. Giá trị cực tính G4 còn chờ Claude xác minh trong profile, không hard-code giả định trong test.
- Test grade solution đầy đủ 9 cặp native; thêm chương trình biên dịch được nhưng không thực hiện hành vi để chứng minh không đạt tối đa. Renode kiểm theo ma trận đã chốt, dùng `jobs=1` khi chạy emulator để tuân thủ quy tắc chỉ một emulator tại một thời điểm.

## 5. H2: `clock_boost` và dữ liệu clock G0/G4

Bridge đang chuyển tiếp `clock_tree`/`config_report` và gom event `clock` nguyên trường (trừ `type/ts/node`); không có whitelist mã issue. Chỉ thêm tên `clock_boost` chưa đủ: cần dữ liệu nguồn để runtime biết boost có bật hay chưa.

Các điểm cần chốt:

1. Schema hiện tại mục 29 dùng `clock.m/n/p`, không phải object lồng `pll.p`. Sửa cách diễn đạt “trường pll.p” ở mục 40 thành tên trường JSON chính xác; `p` tiếp tục mang PLLR ở G0/G4. Chốt giá trị HSIDIV, dải PLL, giới hạn APB/timer và cách điền `pclk2/timclk2` cho G0 trong schema chung.
2. Đề nghị trường tùy chọn `clock.boost` kiểu boolean cho G4, mặc định `false`; Claude cần chốt tên/default. Tần số >150 MHz thiếu boost trả issue `clock_boost` mức `error`, tại 150 MHz không lỗi này; G0 và board cũ không áp quy tắc boost G4. Cấu hình rút gọn `sysclk_mhz:170` có tự bật boost hay báo thiếu phải ghi rõ.
3. Chốt `clock_boost` xuất trong `clock_tree.errors` và được tổng hợp vào `config_report` tại đâu, có `from=config|code|measured` như H2. Phân biệt thiếu boost trong cấu hình với cấu hình có boost nhưng code không gọi `HAL_PWREx_ControlVoltageScaling(...)`.
4. Phân tích tĩnh nhận lời gọi boost; biểu thức không giải được phải giữ trạng thái chưa biết theo H2 best-effort, không khẳng định đã bật. Nếu lấy measured làm nguồn ưu tiên, event `clock` cần trường boost tùy chọn/default và phải phát lại khi voltage scaling đổi. Chỉ số đo 170 MHz không chứng minh đã bật boost.
5. `clock_over` vẫn báo riêng khi vượt max 64/170 MHz; chốt có trả đồng thời `clock_boost` khi vừa vượt max vừa thiếu boost không. Clock reset của cả ba là 16 MHz, không lấy `specs.clock_mhz` làm reset.
6. “Không chặn chạy” áp cho H2 issue: `/api/run` vẫn được chuẩn bị/chạy nếu code và wiring hợp lệ; không nuốt lỗi biên dịch HAL hoặc lỗi dây thật. `_gen_hal()` hiện từ chối khi `tree.errors` có lỗi: cần chốt codegen từ chối thiếu boost, hay tự sinh boost hợp lệ và báo rõ. Không biến lỗi H2 thành HTTP 400 cho Run.
7. Test codegen HAL phải kiểm header đúng G0/G4, PLLR/HSIDIV, boost G4 và FLASH latency theo cấu hình; biên dịch output bằng runtime tương ứng. Cần kiểm cả LPUART1, I2C Timing, ADC và callback EXTI G0 vì generator hiện còn nhiều giả định F4/L4/F1.

## 6. Bảng test đề xuất cho `bridge/tests/test_phase_m5.py`

Đây là thiết kế test cho brief sau khi hợp đồng chốt, **chưa tạo test Python**. Test transport/failure dùng fake runtime; test tích hợp dùng manifest/runtime thật, không skip vì chưa có board M5. Tách Renode cần tool/khóa khỏi nhóm native; chỉ skip khi môi trường thực sự thiếu tool và báo rõ phần chưa kiểm. Không dùng skip để thay quyết định feature trong hợp đồng.

| Nhóm / tên gợi ý | Dữ liệu / thao tác | Kết quả cần khẳng định |
|---|---|---|
| `manifest_api_profiles` | 3 id qua manifest và GET `/api/boards` | Id duy nhất; family/lang/defines/specs/unsimulated/layout đúng; response bằng profile gốc cộng engines; UART/CAN/cực tính không bị mất. |
| `manifest_added_board` | Fixture id/family mới ngoài danh sách hiện có, fake engines | Board, examples, native và emulator validation hoạt động qua metadata; không có whitelist M5 trong bridge. |
| `engine_metadata_and_errors` | 3 board: available true/false, reason, thiếu virtual_clock, engine sai | `renode` trong metadata; request `emulator`; reason giữ nguyên; native vẫn hợp lệ; grade thiếu virtual_clock từ chối; thông báo fallback không nói riêng HAL F4/QEMU. |
| `examples_catalog` | GET `/api/examples`, từng board | Đúng tập tên 01–05 / 01–05 / 01–06, không chỉ đếm; đủ file dự án và pinout nếu có. |
| `examples_native` | Chạy 5+5+6 example thực | GPIO blink; EXTI nhấn/nhả; ADC/PWM thay theo input; UART + LM75; SYSCLK 64/170 MHz; loopback RX classic không cần bus ngoài. |
| `labs_catalog_rejection` | GET `/api/labs`; grade lab04 trên cả 3 | Đúng lab01–03 và starters; lab04 từ chối trước compiler; lỗi không phải unknown board. |
| `grade_native_solutions` | lab01–03 × 3, solution metadata | 9/9 đủ điểm, không diagnostic AVR, wiring lab/console đúng. |
| `grade_native_mutants` | Code hợp lệ không điều khiển LED/nút/ADC như bài | Có test hành vi thất bại, điểm dưới tối đa; không chỉ assert compile thành công. |
| `button_profile_polarity` | Press/hold/release BTN0, cả ba board | Logic người dùng giống nhau; mức vật lý theo profile; G0 đúng callback cạnh; test hồi quy opposite polarity có sẵn vẫn giữ. |
| `console_tx_rx` | G071 USART2, G431/G474 LPUART1; WS echo và UART phụ | Marker console/echo nhận đủ, UART phụ không lẫn; `uart_cfg` và measured giữ tên LPUART1; reset Run không giữ console cũ. |
| `console_priority` | Không serial + 0/1/2 UART; serial explicit hợp lệ/sai | Đúng thứ tự ưu tiên đã chốt; invalid tên bị từ chối rõ; board cũ giữ mặc định cũ. |
| `import_g0_g4` | 3 `.ioc`, header G0/G4, hint UI, vhal.json mâu thuẫn | Chọn đúng board; header G4 dùng G431 + board_guess; G474 được IOC phân biệt; board_conflict đúng; HAL_Init không làm rơi về F4. |
| `h2_clock_and_boost` | Reset, mẫu PLL 64/170; 150/170 có/không boost; vượt max; thiếu/unknown trạng thái boost | Tần số/timer/APB đúng; clock_boost/clock_over và nguồn issue đúng schema đã chốt, không crash; cấu hình rút gọn có expected rõ. |
| `h2_report_ws_codegen` | HTTP config, event clock/uart_cfg, measured đổi và replay; codegen HAL | H2 giữ issue qua HTTP/WS, theo đúng node; không mất LPUART/FDCAN; output header/clock/latency/callback đúng và compile được; Run không bị chặn chỉ vì issue clock. |
| `fdcan_router_protocol` | Fake nodes FDCAN1/2/3, env và can_cfg; đổi thứ tự slot, restart | Tên port giữ nguyên, mapping can.i theo TX/RX đúng, không fallback giao nhầm; log/status đúng node/port. |
| `fdcan_two_g474_native` | Hai G474 + transceiver + CANH/CANL/GND; frame classic | RX ID/ext/rtr/dlc/hex đúng; callback FIFO0/filter hoạt động; ACK bình thường. Không dùng loopback thay test này. |
| `fdcan_interop` | G4 ↔ bxCAN/TWAI, nominal bitrate giống nhau | Giao khung hai chiều theo schema cũ, không cần alias CAN1 cho FDCAN1. |
| `fdcan_negative` | Sai bitrate, thiếu CANL, chỉ silent receiver, restart; FD/BRS | Trạng thái bitrate_mismatch/incomplete/no_ack đúng; không giao sai; FD/BRS cảnh báo đúng kênh và không phát frame. |
| `fdcan_wiring_limits` | Cặp chân sai, controller trùng, FDCAN3 trong can.0; số slot biên | Theo quyết định giới hạn transceiver; can.i không suy từ số controller; G071 có transceiver báo không có CAN. |
| `unsupported_peripheral_build` | G071 FDCAN, G431 FDCAN2 | Build thất bại với diagnostic, `/api/run` trả ok=false và không có process chạy; kiểm cả native/firmware thật khi có môi trường. |
| `renode_features_grading` | 3 Renode, virtual_clock, lab01–03 theo ma trận đã chốt | Solution đủ điểm cho cặp được hỗ trợ; feature thiếu từ chối trước build; G071 EXTI theo quyết định cuối; không âm thầm bỏ lab02. |
| `renode_can_link_409` | Request firmware thật cho node có dây CAN | HTTP 409 trước build; profile có FDCAN không làm mất kiểm tra link. |
| `cache_profile_isolation` | Chung shim F4 nhưng khác profile/defines/source/headers G0/G4 | Cache không dùng lẫn board; thay header shim liên quan làm key đổi; chạy lại lấy source mới đúng. |

Tái sử dụng mẫu M1 cho manifest/grade/cực tính, G3 cho bus, H2 cho measured/replay, M4 cho console WS và cache. Kiểm timeout hữu hạn, `finally` stop runner + cleanup artifact/app. Các test Renode do Claude chạy tuần tự dưới `.agent_tmp/TEST_LOCK`; không mở emulator hoặc browser trong lượt review.

## 7. Việc cần Claude chốt và báo cáo lượt này

Trước brief: chốt ưu tiên console theo profile; feature/ma trận grade G071; số slot CAN của G474; nominal kernel clock + mode/error FDCAN; hành vi FD ≤8 byte; kênh cảnh báo FD; schema boost + nguồn issue + hành vi codegen. Thông số chân, B1 G4 và bộ nhớ vẫn cần Claude xác minh theo nguồn phần cứng như dự thảo yêu cầu; bridge chỉ dùng profile đã chốt.

- Tệp tạo: `bridge/REVIEW_M5_CONTRACT.md`.
- Không sửa code, không tạo/chạy test Python; bảng trên là đề xuất cho `bridge/tests/test_phase_m5.py` ở bước triển khai. Chưa chạy — cần Claude chạy sau khi triển khai.
- Không thay hợp đồng, không sinh lại manifest, không tải/cài công cụ, không commit/push. Không lệch brief.
- Khoảng trống ở phần runtime đã nêu tại mục 1–5 để Claude xử lý. Không sửa phần agent khác; chưa thực hiện kiểm tra UI nên không kết luận lỗi UI.
