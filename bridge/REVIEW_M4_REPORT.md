# Báo cáo M4 — Codex / bridge

Ngày: 02/12/2026. Căn cứ: `.agent_tmp/prompt_m4_codex.md`, `coordination/BRIEF_M4_CODEX.md`, `PROJECT_SPEC.md` mục 39.1–39.4 và 39.7, `bridge/REVIEW_M4_CONTRACT.md` mục 7.

## 1. Tệp đã sửa / tạo

- `bridge/projects.py`: bổ sung `pico_sdk` vào kiểm tra style của `config_codegen`; chuyển nguyên style cho runtime, giữ cách trả lỗi hiện có.
- `bridge/server.py`: endpoint `/api/project/pin_defines` nhận `pico_sdk`; style không hợp lệ vẫn HTTP 422, lỗi runtime vẫn HTTP 400 như cũ. Endpoint `/api/project/config/codegen` dùng wrapper đã cập nhật.
- `bridge/tests/test_phase_m4.py`: tạo bộ test giao thức fake và tích hợp runtime/native, chia thành hai phần rõ ràng.
- `bridge/REVIEW_M4_REPORT.md`: báo cáo này.

Đã rà các nhánh `family` trong mã bridge: kiểm AVR tại `server.py` và `grade.py` chỉ chạy với `family == "avr"`; chẩn đoán thanh ghi trong `compiler.py` cũng chỉ cho AVR. Không cần thêm nhánh RP2. Manifest, examples, engine và cache tiếp tục dùng dữ liệu runtime, không có whitelist hoặc bảng định tuyến Pico trong mã production.

## 2. Test đã viết

### Giao thức fake

- Hai endpoint nhận `pico_sdk`, chuyển nguyên files/node/style và trường kết quả chưa biết; lỗi runtime vẫn đi đường lỗi cũ; style sai không tới runtime.
- Bốn board bị từ chối emulator với đúng `reason` runtime qua `/api/run`, `/api/grade` và `grade_code`, trước prepare/build/spawn. Không mở emulator.
- Profile mới có id bất kỳ được thêm vào manifest test vẫn xuất hiện nguyên metadata trong `/api/boards`; engine dùng reason chung.
- Native run/grade trên bốn profile không gọi `avr_check`, không tạo kết quả AVR giả.
- Input console UTF-8 không đòi trường port.
- Khóa cache phân biệt bốn profile; thay riêng chip/framework/defines với cùng id hoặc thay nội dung shim đều đổi khóa.

### Runtime và native thật

- `/api/boards`, `/api/examples`, `/api/labs`: bảo toàn metadata, bốn id, `power_rails`, `specs.unsimulated`, `layout.castellated`, engine M4b, ba ví dụ và ba lab mỗi board.
- Import qua `/api/project/analyze`: CMake comment/nháy/CACHE/PICO_PLATFORM, giữ hint, đoán board, đổi framework cùng chip, `.ino` trơn và dấu hiệu core1, FQBN Pico/Pico 2, mâu thuẫn FQBN/CMake với `vhal.json`; hồi quy hint AVR/ESP32 và CMake ESP-IDF. PlatformIO `pico|rpipico|rpipico2` qua wrapper analyze thật.
- CMake chọn USB qua env `VHAL_RP2_CONSOLE`; metadata build bị bỏ qua không lọt vào defines/include_dirs.
- H2 clock range: mặc định theo chip/framework, đổi sang 48 MHz, vượt max có `clock_over`; pin choices PWM; wiring I2C0/I2C1, khác bus bị từ chối, GP23 bị từ chối.
- H2 codegen SDK trên hai chip: style `pico_sdk`, số chân GP25 → 25, gpio/I2C và lời gọi `vhal_board_init()`.
- H1 pin_defines SDK trên hai chip: yêu cầu runtime nhận style và sinh số chân, không sinh token GPn chưa được khai báo.
- Compile/run cả 12 ví dụ: blink GP25 có hai mức và `tick` không raw; ADC 12/10 bit, PWM, nút GP16 đổi LED GP14; LM75 25 °C không NACK, nhiệt chip ở SDK.
- Chấm solution lab01–03 × bốn profile bằng native đạt điểm tối đa; chương trình mutant không làm GPIO/ADC phải mất điểm.
- Console SDK UART0 / Arduino USB hai chiều qua `/ws`, input UTF-8 chia thành nhiều thông điệp, output không raw và không port; UART vật lý khác không lẫn console.
- Arduino chỉ mở USB console không phát `uart_cfg` hoặc `link_*`.
- Cảnh báo core1 có trong plan và message `/api/run`; core0 tiếp tục chạy, core1 không in ra console, FIFO SDK trả 0.
- Cache native thật: mỗi profile lượt đầu miss, lượt sau hit; source người dùng mới vẫn cho output mới, không dùng nhầm object giữa chip/framework.

Các test native dừng Runner trong `finally`, gọi `/api/stop` trong `finally` cho test qua app, dọn artifact sau khi dừng; TestClient đóng app. Chờ sự kiện có timeout. Không mở uvicorn, Chrome, QEMU hoặc Renode.

## 3. Kiểm tra đã thực hiện

- Đã đọc và đối chiếu mã nguồn bridge/runtime, rà payload HTTP theo schema `RunRequest.files` dạng danh sách, scenario version/steps và CRLF output Arduino.
- `git diff --check -- bridge`: đạt, không báo lỗi whitespace ở các thay đổi tracked.
- **Pytest/native: chưa chạy — cần Claude chạy**, đúng brief và AGENTS.md; không gọi `bridge/.venv/Scripts/python.exe`, không tải hoặc cài công cụ.
- Không tuyên bố test xanh hoặc phase đã đóng. Hai khoảng trống runtime dưới đây được phát hiện bằng đọc mã, chưa tái hiện bằng thực thi.

Claude có thể chạy từ gốc workspace với môi trường compiler native sẵn có:

```powershell
bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_phase_m4.py -q
```

Sau khi xử lý khoảng trống runtime, chạy lại các test liên quan H1/H2/M3 theo quy trình. Hồi quy toàn bộ và acceptance thuộc lượt đóng phase của Claude.

## 4. Điểm lệch brief / hợp đồng

- Không đổi hợp đồng, WS hay hành vi cũ; không sửa ngoài `bridge/`, không thêm phụ thuộc, không commit/push.
- Làm theo ghi chú mới nhất 39.7: console không có port; không dùng yêu cầu cũ ở bảng góp ý về cấm `uart_activity` cho USB không port. Bridge không tự suy luận family để phân biệt console.
- Phần bridge đã chuyển style đúng; chức năng H1 còn phụ thuộc runtime sửa theo mục 5. Test giữ yêu cầu hợp đồng, không `xfail`/skip để che thiếu hỗ trợ.

## 5. Lỗi / khoảng trống phần agent khác để Claude xử lý

1. **Runtime H1 `c-runtime/project/project.py:pin_defines` chưa hỗ trợ Pico SDK.** Hàm vẫn chỉ cho `arduino|idf|hal`, nên style `pico_sdk` bị từ chối dù bridge đã nhận và chuyển nguyên. Nhánh mặc định cũng vẫn chọn Arduino cho SDK. Phần đổi chân chỉ nhận regex `GPIO(\d+)`; chân `GP25` còn nguyên token, chưa ra số 25. Hai ca `test_real_h1_pin_defines_pico_sdk` giữ kỳ vọng hợp đồng và dự kiến chỉ qua sau khi runtime bổ sung style/default/chuyển số. Không đổi sang style Arduino tại bridge vì sẽ che lỗi và đổi ý nghĩa request.
2. **Runtime thiếu ghi chú mâu thuẫn CMake với `vhal.json`.** Trong `_effective_board`, nhánh `cfg_board` chỉ thêm `board_conflict` khi kind Arduino/PlatformIO và reason FQBN/PlatformIO. CMake `set(PICO_BOARD pico2)` kết hợp `vhal.json` chọn `pico_sdk` vẫn giữ board cấu hình nhưng không đi qua điều kiện ghi chú đó. Đã thêm ca import qua HTTP yêu cầu `board_conflict` theo 39.3; cần Claude kiểm/chỉnh ở runtime.

Không sửa các tệp runtime nêu trên. Không phát hiện lỗi UI được xác minh trong lượt này; các thay đổi `web-ui/` xuất hiện đồng thời trong working tree không thuộc lượt sửa của Codex.
