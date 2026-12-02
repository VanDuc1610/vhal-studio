# M5 — Báo cáo triển khai bridge

Ngày: 03/12/2026. Agent: Codex. Căn cứ: `.agent_tmp/prompt_m5_codex.md`, `coordination/BRIEF_M5_CODEX.md`, `PROJECT_SPEC.md` mục 40.1–40.8 và `bridge/REVIEW_M5_CONTRACT.md`.

## Tệp đã sửa/tạo

- `bridge/emulator.py`: bỏ thông báo fallback gắn riêng với HAL F4 hoặc toolchain ESP32; thông báo thiếu `virtual_clock` dùng câu chung. Giữ nguyên `reason` từ runtime, kể cả khi từ chối chấm vì thiếu đồng hồ ảo. Không thêm nhánh family/board.
- `bridge/buses.py`: khi caller đã cung cấp wiring transceiver, ánh xạ `can.i` chỉ theo đúng cặp TX/RX. Controller đổi sang cặp chân không khớp không được thừa hưởng slot theo thứ tự port. Giữ fallback cũ cho caller chưa cung cấp wiring metadata. Không đổi tên `FDCAN1..3`, giao thức hay giới hạn CAN của runtime.
- `bridge/tests/test_phase_m5.py`: tạo bộ kiểm thử M5, tách tên `test_fake_*` và `test_real_*`; Renode có nhóm riêng và khóa riêng.
- `bridge/tests/test_emulator.py`: cập nhật đúng một assertion thông báo thiếu đồng hồ ảo, từ chuỗi cũ “QEMU chưa hỗ trợ” sang thông báo chung mới; giữ nguyên kiểm tra bị từ chối chấm.
- `bridge/REVIEW_M5_REPORT.md`: báo cáo này.

## Test đã viết

**Giao thức fake, không gọi compiler/emulator thật:**

- Metadata engine, engine sai, reason khi unavailable/thiếu virtual_clock, từ chối trước planning/build/spawn.
- Profile với id/family mới qua manifest, `/api/boards`, `/api/examples`, native/emulator validation để kiểm không có whitelist M5.
- `VHAL_LINK_CAN` → `can_cfg` → `can_tx` → `can_rx`, `FDCAN3` ở slot 0 và `FDCAN1` ở slot 1, đổi cặp chân và restart; log và bus membership/counter.
- FDCAN giao tiếp hai chiều với `FDCAN1/2/3`, `CAN1`, `TWAI`; khung extended/data/remote giữ payload; sai bitrate, silent receiver và thiếu CANL. Trạng thái lỗi ở đây là trạng thái router; runtime quyết định xử lý lỗi FDCAN.

**Manifest/runtime và native thật:**

- Ba profile và `/api/boards` giữ metadata, family/defines/layout/serial/cực tính/CAN; engine Renode có feature đã chốt.
- `/api/examples` đúng tập tên 5/5/6; chạy đủ 16 ví dụ, kiểm GPIO blink, nút nhấn/nhả/hold, ADC/PWM, LM75, SYSCLK và loopback classic.
- `/api/labs` chỉ lab01–03 cho ba board; lab04 từ chối trước compiler ở cả API và hàm grade. Chín solution native đủ điểm; chín mutant biên dịch được nhưng không làm bài phải mất điểm.
- B1: mức GPIO vật lý khi nhấn/nhả theo profile; G0 có cả callback cạnh xuống/cạnh lên.
- Console USART2/LPUART1 TX và RX qua WS với chuỗi Unicode chia mảnh, UART phụ không lẫn console; ưu tiên profile/explicit serial, slot shim ser=2/6, invalid serial; measured UART giữ tên và `config_status` được replay khi kết nối lại.
- Import ba `.ioc`, header G0/G4, G474/FDCAN2/FDCAN3, ưu tiên `vhal.json` và `board_conflict`.
- H2 reset/PLL, G0 PCLK2/TIMCLK2 null, G4 150/170 MHz và boost, `clock_over`, nguồn `clock_boost` config/code; codegen tự sinh boost/latency/MSP và output biên dịch được; issue clock không chặn Run.
- Wiring CAN chọn controller theo TX/RX, tối đa hai slot, sai cặp chân/controller trùng/ba transceiver bị từ chối; G071 báo không có bộ CAN.
- Hai G474 nối FDCAN1 qua transceiver và CANH/CANL/GND; thêm ca G474 ↔ L476 bxCAN hai chiều với bitrate 500 kbit/s. Kiểm tên port, frame, console nhận FIFO0 và snapshot/log bus.
- FDFormat FD ở DLC 8, BRS ở DLC 8 và DLC 12: cảnh báo `[fdcan_fd_unsupported]` qua stderr/raw log, không phát `can_tx` dù có link env.
- G071 dùng FDCAN1/G431 dùng FDCAN2: compile thất bại, `/api/run` ok=false và không có process chạy.
- Firmware thật có dây CAN: `/api/run` và `/api/grade` HTTP 409 trước build, dùng dự án được runtime phân giải thật.
- Cache key tách ba profile/defines, thay header shim chung làm key đổi.

**Renode thật:** lab01 trên cả ba board với `jobs=1`, đủ điểm. Chỉ skip nếu engine thật chưa available hoặc `TEST_LOCK` đang có chủ. Fixture tự lấy khóa độc quyền `.agent_tmp/TEST_LOCK` và nhả khi xong; không chạy song song nhóm này. Grader/Runner/artifact/app có cleanup trong các đường thoát.

## Kiểm tra đã thực hiện và bàn giao chạy

- Đã đọc/rá soát tĩnh mã bridge và các adapter runtime liên quan; không có whitelist STM32 F4/L4/F1 cần mở rộng trong bridge. Thông báo watchdog “Renode/QEMU” là mô tả chung hai backend hiện có, được giữ nguyên.
- Đã parse AST Python của các tệp Python sửa/tạo: đạt. Không sinh bytecode.
- Đã kiểm `git diff --check` cho phần bridge với `core.whitespace=cr-at-eol` chỉ áp cho lệnh đọc: đạt; giữ kiểu xuống dòng của các tệp cũ.
- **Pytest, compiler native và Renode: chưa chạy — cần Claude chạy**, theo brief và AGENTS.md. Không kết luận bộ test đã xanh hay phase đã đóng.

Các lệnh đề nghị cho Claude (PowerShell, từ workspace):

```powershell
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m5.py -k 'not renode' -q
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_emulator.py bridge/tests/test_phase_g3.py -q
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m5.py -k renode -q
```

Lệnh cuối tự lấy khóa theo từng test: chạy khi khóa chưa có chủ, không bọc thêm khóa bên ngoài; không dùng pytest workers cho nhóm Renode. Nếu skip vì khóa bận, chạy lại sau khi chủ hiện tại nhả khóa. Acceptance M5 và hồi quy đóng phase do Claude thực hiện.

## Điểm lệch và phần agent khác

- Không đổi hợp đồng, không thêm dependency, không tải/cài công cụ, không sửa runtime/UI/coordination, không commit/push.
- Ngoại lệ so với câu “giữ test cũ”: cần đổi đúng một assertion chuỗi trong `test_emulator.py` vì brief đồng thời yêu cầu bỏ thông báo riêng QEMU. Không xóa hoặc nới hành vi từ chối chấm; các assertion khác giữ nguyên.
- Nhóm Renode triển khai lab01 × 3 theo brief; chưa thêm lab02/03 Renode vào bộ test bridge này. Native đã có lab01–03 × 3. Giao tiếp TWAI được kiểm ở lớp fake; native interop dùng bxCAN thật trên L476.
- Chưa xác nhận lỗi runtime/UI bằng chạy thực tế trong lượt này. Các kỳ vọng đã chốt được giữ trong test để Claude kiểm, không sửa thay agent khác. Cây làm việc có thay đổi đồng thời ở `web-ui/`; đó không phải thay đổi của Codex.

## R1 — sửa lỗi test theo phản hồi Claude (03/12/2026)

Căn cứ: `.agent_tmp/prompt_m5_codex_r1.md` và `coordination/M5_FAILS_CODEX_R1.md`.

### Tệp đã sửa và hành vi

- `bridge/tests/test_phase_m5.py`:
  - Console mặc định USART2: kiểm không có phần tử `ser=…` trong `VHAL_WIRING`, vì shim dùng USART2 khi vắng cấu hình này. LPUART1 vẫn bắt buộc đúng `ser=6`; kiểm explicit USART1 và serial không hợp lệ giữ nguyên.
  - Trước khi chờ `config_status` measured mới, kiểm các tin đã lưu trong `events` khi chờ ready/echo. Nếu chưa có thì vẫn chờ WS trực tiếp. Giữ nguyên kiểm HTTP measured và WS replay trên kết nối mới, không bỏ kiểm phát tin.
  - Khi gọi `/api/run` hoặc `/api/grade` trong test firmware thật có dây CAN, chuyển dict dự án thành danh sách `{path, content}` đúng schema request. Giữ dict cho `projects.system()` và các caller khác của `fdcan_project()`. Giữ kiểm HTTP 409 và chặn build/compile bằng monkeypatch.
- `bridge/REVIEW_M5_REPORT.md`: bổ sung mục R1 này.

### Kiểm tra và bàn giao

- Parse AST của `bridge/tests/test_phase_m5.py` bằng Python ngoài venv với `-B`: đạt, không sinh bytecode.
- Rà tĩnh `bridge/configuration.py`: khi giá trị measured đổi, `receive()` gọi `_dirty()`; `_publish()` tạo và broadcast `config_status` khi báo cáo đổi. Không thấy thiếu đường phát tin trong mã này; chưa xác nhận bằng chạy thực tế.
- Không thêm test mới; sửa ba vị trí kỳ vọng/request trong các test hiện có (ba board console và hai endpoint firmware).
- **Pytest/native/Renode chưa chạy — cần Claude chạy.** Không chạy venv, không chạy lệnh Git, không tải/cài công cụ.

Lệnh đề nghị Claude kiểm lại các ca R1:

```powershell
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m5.py -k 'console_priority_and_ws_tx_rx or firmware_can_wires_http409_before_build' -q
```

### Điểm lệch và phần agent khác

- Không lệch brief/hợp đồng; chỉ sửa hai tệp trong `bridge/`, không sửa code vận hành.
- Không phát hiện thêm lỗi runtime/UI trong lượt rà tĩnh này. Các sửa runtime Claude nêu trong phản hồi R1 không thuộc thay đổi của Codex.
