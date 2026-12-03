# Báo cáo M6 — Codex

Thực hiện theo `.agent_tmp/prompt_m6_codex.md`, `coordination/BRIEF_M6_CODEX.md`, `AGENTS.md` và `PROJECT_SPEC.md` mục 41 (ưu tiên 41.9/41.10). Báo cáo ngày 03/12/2026.

## Tệp đã tạo

- `bridge/tests/test_phase_m6.py`: bộ test M6, tách các hàm `test_fake_*` khỏi `test_real_*`; có nhóm native và nhóm Renode riêng.
- `bridge/REVIEW_M6_REPORT.md`: báo cáo này.

Không sửa mã production: qua đọc mã, đường engine và ADC hiện có đã đáp ứng phần bridge. Không sửa test cũ, runtime, UI hay coordination; không chạy Git, venv, tải gói hoặc đổi cài đặt máy.

## Rà soát bridge

- `EmulatorBackend.validate()` đọc `api.engines()`, kiểm tra `available` và chuyển nguyên `reason`. `/api/run`, `/api/grade` và đường chấm trực tiếp kiểm tra trước prepare/build. H743 có tên emulator nhưng thiếu HAL vẫn bị từ chối; H563 có `emulator:null` cũng dùng cùng cơ chế. Khi H743 sẵn sàng, metadata Renode và `virtual_clock` được dùng như các board STM32 hiện có.
- `runner.validate_input()` giữ ADC 0–4095; cache không đổi đơn vị theo board. Các giới hạn 4096 trong `grade.py` là miền đầu vào kịch bản, phù hợp 41.9. Không thấy bridge truy cập `adc.bits` hoặc dùng 12 bit làm độ phân giải cố định của phần cứng; không mở rộng validator.
- H2 chuyển dữ liệu qua runtime; không thêm whitelist board/family hoặc schema clock riêng cho H7/H5.

## Test đã viết

- Manifest và HTTP `/api/boards`, `/api/examples`, `/api/labs` cho hai board; model `nucleo144`, `specs.adc_bits`, defines, B1, USART3, metadata engine. Import `.ioc` và header H7/H5.
- Engine giả H743 thiếu HAL và H563 không có Renode: kiểm nguyên `reason` ở run/grade, cấm prepare/build/spawn. H743 sẵn sàng dùng Renode; thiếu `virtual_clock` thì không cho chấm.
- Chạy native đủ 7 ví dụ H743 và 6 ví dụ H563; lab01–03 × hai board đạt tối đa; lab04 bị từ chối trước compile.
- B1 kích cao: đọc mức thả/nhấn/thả, callback EXTI tương ứng H7/H5, WS, reconnect và replay khi restart. Ví dụ nút kiểm `PRESS 1`/`PRESS 2`.
- Serial USART3 mặc định và override USART1: TX/RX qua WS, UTF-8 chia đoạn, UART phụ không chen console, stop/restart.
- ADC WS → cache → reconnect → restart → firmware: 0/2048/4095 thành 0/32776/65535 ở H743; H563 và G474 giữ 0/2048/4095. Test fake khóa biên validator 4095, không nhận 4096/65535/bool.
- H2: lưu dự án qua HTTP rồi POST/GET config; giữ apb3/apb4/vos/q, H5 thêm hsidiv và không có apb4; preset tối đa, `clock_vos` từ config/code, `clock_over`; codegen MSP đúng họ và build; WS report/replay giữ trường mở rộng, native in `[clock_vos]`.
- CAN native: H743/H563 HSE 8 MHz prescaler 1 ↔ G474 PCLK1 16 MHz prescaler 2, cùng 500 kbit/s; nhận hai chiều qua transceiver. Có FDCAN2, slot đảo thứ tự, cặp chân sai/trùng controller/quá hai slot; test fake kiểm env khác thứ tự wiring, restart và thay chân sai. FD/BRS/DLC > 8 bị cảnh báo, không phát khung. Firmware thật có dây CAN trả HTTP 409 trước build.
- Test clock nhân FDCAN chưa chạy: yêu cầu `[fdcan_clock_off]` và không phát khung cho cả hai board; xem phát hiện runtime bên dưới.
- Renode thật H743: blink LD1 + USART3; ADC qua WS 0/2048/4095 và replay 4095 sau restart; chấm lab01 `h7.c`, `jobs=1`, đạt tối đa. Chỉ bỏ qua khi runtime báo unavailable hoặc `TEST_LOCK` đang có chủ; trường hợp khóa bận cần chạy lại tuần tự. Fixture giữ/xóa `.agent_tmp/TEST_LOCK`; runner/artifact được dọn trong `finally`, server không mở warm pool.

## Xác minh và bàn giao

- **Chưa chạy pytest/native/Renode — cần Claude chạy**, đúng yêu cầu prompt; không có kết luận test xanh.
- Đã kiểm tra cuối bằng `ast.parse` và `compile(..., 'exec')` với Python hệ thống: **đạt**, 21 hàm test, 723 dòng, không trùng tên test. Chỉ biên dịch cú pháp trong bộ nhớ, không import/chạy test và không sinh `__pycache__`.
- Lệnh đề nghị cho Claude: `bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m6.py -q`. Chạy nhóm Renode tuần tự, không đồng thời với emulator/CDP khác.
- Công cụ shell/apply_patch đôi lúc lỗi sandbox `Access is denied`; các lần ghi thất bại đã thực hiện lại. Một lệnh đọc bị treo đã dừng bằng Ctrl+C; không mở emulator, Chrome hoặc uvicorn trong lượt này.

## Điểm lệch và phát hiện ngoài bridge

Không đổi hợp đồng hay phạm vi brief. Không có thay đổi production cần thiết ở bridge sau rà soát; bổ sung test cho hành vi sẵn có.

**Runtime H7 cần Claude xử lý:** `c-runtime/boards/stm32f4/src/stm32_fdcan.c`, hàm `bitrate_of()`, nhánh `VHAL_STM32H7`, trả HSE cố định `8000000u` mà không kiểm trạng thái HSE. Nhánh H5 có `vhal_stm32_hse_on ? 8000000u : 0u`. Trong `stm32f4_hal.c`, biến theo dõi HSE và cập nhật từ `HSEState` hiện nằm ở nhánh H5. Vì vậy theo đọc mã, H743 normal mode vẫn có thể gửi khi firmware chưa bật HSE, trái quy tắc nguồn chưa chạy ở 41.9/brief. Chưa xác minh bằng chạy thực tế; giữ test `test_real_fdcan_unpowered_kernel_reports_clock_off_without_frames[H7]` theo hợp đồng để Claude xác nhận (dự kiến không đạt với mã hiện tại). Không sửa runtime ngoài phạm vi được giao.

Ví dụ H743 `06_fdcan_loopback.c` hiện cũng không bật HSE; nếu runtime được sửa để kiểm HSE, Claude cần bổ sung bật HSE cho ví dụ này để giữ loopback chạy đúng. Helper dựng dự án CAN trong test M6 đã bật HSE rõ ràng cho H743; không sửa ví dụ gốc.

## Vòng R1

Thực hiện ngày 03/12/2026 theo `.agent_tmp/prompt_m6_codex_r1.md` và `coordination/M6_FAILS_CODEX_R1.md`.

- Tệp sửa: `bridge/tests/test_phase_m6.py` và `bridge/REVIEW_M6_REPORT.md`. Không sửa mã production.
- Test FDCAN mất clock: bỏ HSE khỏi `OscillatorType` cho cả H743/H563; đổi đúng trạng thái `RCC_HSE_BYPASS` (H7) hoặc `RCC_HSE_BYPASS_DIGITAL` (H5) thành `RCC_HSE_OFF`. Kiểm tra trạng thái gốc tồn tại trước khi thay, giữ yêu cầu cảnh báo `[fdcan_clock_off]` và không phát `can_tx`.
- Helper `fdcan_project()` vẫn bật HSE rõ ràng cho H743; thêm assert cho cả lựa chọn oscillator HSE và `HSEState = RCC_HSE_BYPASS` để việc dựng dự án CAN hai node không âm thầm thiếu clock.
- Test H2 VOS: lưu `vos_files` chứa chính code VOS1 qua `/api/project/system`, kiểm phản hồi thành công, rồi dùng cùng bộ tệp để kiểm config trước khi `/api/run` chạy code đó. Giữ kiểm `config_status`, các trường clock mở rộng, replay WS và stderr `[clock_vos]`.
- Xác minh: Python hệ thống chạy `ast.parse` và `compile(..., 'exec')` trong bộ nhớ **đạt**; không import/chạy test, không sinh `__pycache__`. Đã đọc lại các đoạn sửa và xác nhận hai ví dụ runtime hiện bật HSE với đúng tên trạng thái nêu trên.
- **Chưa chạy pytest/native/Renode — cần Claude chạy**: `bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m6.py -q -rfs`. Không chạy venv, Git, emulator, Chrome hay uvicorn trong vòng này.
- Không lệch brief/hợp đồng, không thêm phụ thuộc. Không phát hiện lỗi mới ở phần agent khác. Phát hiện runtime H7 trong phần báo cáo ban đầu phía trên đã được Claude xử lý theo báo cáo lỗi R1; nội dung đó là ghi nhận trước vòng R1.
- Không đề xuất đổi hành vi `/api/run`: test đã đồng bộ code chạy với dự án lưu theo cơ chế `config_status` hiện có.
