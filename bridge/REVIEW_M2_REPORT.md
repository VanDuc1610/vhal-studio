# Báo cáo M2 — Bridge

Ngày: 01/12/2026. Phạm vi: `bridge/`, theo `coordination/BRIEF_M2_CODEX.md` và mục 37 của `PROJECT_SPEC.md`.

## Kết quả rà soát

- Không thấy logic production trong `bridge/*.py` suy chip/framework từ id hoặc rẽ nhánh theo `esp32_arduino` / `esp32_idf`.
- `/api/boards` giữ nguyên profile manifest, bổ sung đúng kết quả `EmulatorBackend.engines()` của từng board. Bridge không tự thêm `virtual_clock` và không gom khả dụng theo họ ESP32.
- Compiler lấy sources, defines, include_dirs và ngôn ngữ từ profile; khóa cache chứa toàn bộ profile nên phân biệt cả chip/framework.
- `projects.analyze()` chuyển board đang chọn vào `project.plan()`. Chính sách nhận diện import và lập kế hoạch vẫn thuộc runtime `project.py`.
- `Runner.configure_inputs()` đã reset input và khung WS2812 khi đổi board; `stop()` giữ khung cuối theo hợp đồng.
- Test cũ đã dùng manifest hoặc tập board cần kiểm; không thấy assertion khóa cứng tổng số board cần sửa cho M2. Giữ nguyên test cũ và mã production.

## Kiểm thử đã bổ sung

File `bridge/tests/test_phase_m2.py` gồm 10 hàm test, 45 ca sau tham số hóa:

1. `/api/boards`: bốn id mới, cùng `chip`/`framework` của cả sáu profile ESP32; metadata engine đúng nguyên trạng runtime.
2. API engine giả có khả dụng và tính năng bất đối xứng: thiếu S3 không chặn C3 và ngược lại; QEMU không có `virtual_clock` vẫn chạy được nhưng bị từ chối chấm bài.
3. Board giả `custom_m2_probe` trong manifest: `/api/boards`, `/api/examples`, kiểm tra engine và lệnh compiler dùng đúng profile, không phụ thuộc tên board. Không sửa manifest của runtime.
4. `/api/labs`: mỗi profile M2 hỗ trợ đúng lab01–03, starter không rỗng, solution tồn tại. Có `skipif` khi runtime chưa khai báo đủ board trong các lab, theo brief.
5. Chấm solution thật lab01–03 cho cả bốn profile bằng native; thêm ca QEMU chỉ chạy khi khả dụng và có `virtual_clock`. Từng ca có `skipif` nếu lab chưa khai báo board.
6. Import `.ino` hoặc `main/main.c` có `app_main()` qua `/api/project/analyze`, không có `vhal.json`: plan giữ board được chọn và wiring tương ứng.
7. `/api/examples`: đúng ba ví dụ có nội dung cho mỗi profile mới.
8. Khóa cache phân biệt sáu profile; đổi riêng trường chip/framework cũng đổi khóa.
9. Compiler với tiến trình biên dịch giả: cache lạnh không dùng object của chip khác, cache ấm dùng lại đúng bundle; luôn biên dịch user source và link. Kiểm cả Arduino và IDF qua ESP32 → S3 → C3.
10. Runner với tiến trình echo: đổi ESP32 → S3 → C3 reset input và snapshot WS2812; giữ cache khi cấu hình lại cùng board; giữ khung khi stop. Kiểm cả hai framework và bus WS2812 mặc định count 1 trên S3/C3.

## Xác minh và bàn giao

- Đã đọc và đối chiếu mã bridge, test hiện hữu, manifest và giao diện runtime liên quan. Không chỉnh file ngoài `bridge/`.
- **Chưa chạy pytest hoặc Python venv**: brief xác nhận sandbox không chạy được venv và giao Claude chạy test. Không có kết luận test pass trong báo cáo này.
- Runtime đang bổ sung engines theo chip và lab01–03. Test metadata engine yêu cầu đủ profile QEMU theo hợp đồng; nếu runtime chưa hoàn tất, test này sẽ fail rõ ràng. Các ca lab/QEMU chỉ skip với điều kiện đã nêu, không coi skip là nghiệm thu hoàn tất.
- Claude cần chạy từ gốc dự án: `bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_m2.py -q`, sau đó `bridge/.venv/Scripts/python.exe -m pytest bridge/tests -q`. Khi đóng M2, kiểm tra không còn skip vì thiếu khai báo lab; skip QEMU vẫn phụ thuộc khả dụng và `virtual_clock` thực tế của từng chip.
- Các test dùng engine giả kiểm hợp đồng chuyển tiếp/gating; việc chứng minh `ready.clock == "virtual"`, `run/until` và dừng đúng hạn trên phần cứng giả lập thuộc nghiệm thu runtime. Ca chấm QEMU ở đây bổ sung kiểm tra tích hợp khi runtime công bố hỗ trợ.
