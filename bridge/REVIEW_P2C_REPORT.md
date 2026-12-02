# Báo cáo P2c — bridge

Đã triển khai theo `coordination/BRIEF_P2C_CODEX.md` và hợp đồng đã chốt tại mục 34 của `PROJECT_SPEC.md`, đặc biệt 34.2, 34.4, 34.6. Chỉ sửa/thêm file trong `bridge/`.

## Thay đổi

- `grade.py`: tin servo có `us <= 0` xóa góc slot tương ứng về `None`. Điều kiện servo thất bại ngay cả khi khoảng yêu cầu là 0..180; xung dương tiếp theo cập nhật lại góc theo công thức cũ. Áp dụng chung cho servo MCU và PCA.
- `runner.py`: so danh tính nút bằng `(pin đã chuẩn hóa, active_low, địa chỉ MCP nếu pin bắt đầu bằng MCP)`. Pin được lấy từ plan runtime đã resolve; bridge không tự phân giải scene hay sao chép quy tắc chuẩn hóa chân.
- Đổi địa chỉ hoặc gỡ MCP làm reset các slot nút MCP, giữ slot MCU. Đổi chân/cực tính chỉ reset slot liên quan. Thay INTA/INTB, địa chỉ PCA hay LED không làm mất trạng thái nút. Tiếp tục dùng mảng `buttons`, khóa input và quy tắc bảo vệ input đặt lúc firmware dừng; không thêm cache module.
- `tests/test_projects_e1.py`: thay ca servo ngoài giới hạn cố định `2` bằng `runtime().LIMITS["servo"]`.

## Các đường đã phù hợp, giữ nguyên

- `projects.slot_limit("servo")` đọc trực tiếp `LIMITS`; cấp phát mảng servo và kiểm điều kiện chấm đã dùng policy này. Runtime P2c hiện công bố sức chứa 18, với giới hạn MCU do runtime kiểm riêng.
- `gpio`/`pwm` trong bộ chấm dùng chỉ số `pin`; trường `endpoint` không tham gia việc chọn slot.
- `Runner._stdout` chuyển nguyên object JSON; `server.get_runner` thêm `node` bằng `dict(event, node=node)`. `endpoint` được giữ nguyên trên đường tới browser.
- `compiler.py` lấy `plan["env"]` từ runtime; runtime sở hữu việc mã hóa chân mở rộng qua `wiring_env`. Không thêm phép đổi chân MCU trong bridge.
- Input `btn` và phạm vi `system.links` giữ hợp đồng hiện có.

## Test mới

`tests/test_phase_p2c.py` có 28 ca sau khi khai triển tham số:

- Servo slot 0, 2, 17: xung hợp lệ → mất xung (`0`, `-1`, `-1500`) → xung trở lại; góc chưa biết không đạt điều kiện.
- Servo ID 17 hợp lệ; ID 18, âm, bool, chuỗi bị loại ở validation/chuyển trạng thái. Mảng trạng thái lấy sức chứa từ policy.
- GPIO/PWM theo slot với hoặc không có `endpoint`; kiểm cả cạnh GPIO và giá trị PWM.
- Cache nút: đổi/gỡ module, đổi ngắt, PCA, LED, cực tính, chân, xóa slot; kiểm giữ slot không liên quan và sao chép wiring.
- Hai cách viết chân MCP được runtime chuẩn hóa về cùng endpoint; thêm dây ngắt cùng địa chỉ vẫn giữ cache.
- Khi đổi địa chỉ MCP, chỉ input được đặt rõ ràng lúc dừng được bảo vệ theo ngoại lệ hiện có.
- Firmware giả lập phát GPIO/PWM/servo có endpoint: browser nhận nguyên payload kèm đúng `node`, cho cả `main` và `esp32_1`.
- Khởi tạo `VFirmware` thật với tiến trình giả lập để kiểm cấp phát mảng theo policy và nhận servo slot 17, GPIO, PWM mở rộng.
- Plan có đủ 18 servo (2 MCU + 16 PCA), giữ thứ tự tới slot 17.
- Native `17_p2c_expanders`: đợi firmware khởi tạo, gửi `btn` ID 0/state 1, kiểm UART có `BTN0=1` và GPIO slot 0 có `endpoint: MCP0:GPB0`, `val: 1`. Có `skipif` khi thư mục ví dụ chưa tồn tại.

## Trạng thái kiểm chứng

Đã rà soát tĩnh các đường giới hạn, xử lý output, truyền tin, cấu hình runtime và cache. Đã kiểm các tham chiếu hàm test với mã hiện có. **Chưa chạy pytest hoặc ca native**: theo brief, Python của venv không chạy được trong sandbox này; Claude sẽ chạy test. Chưa kết luận hồi quy xanh hay P2c đủ điều kiện đóng.

Lệnh đề nghị chạy từ workspace (thư mục tạm/cache nằm trong `.agent_tmp/`):

```powershell
bridge/.venv/Scripts/python.exe -m pytest bridge/tests/test_phase_p2c.py bridge/tests/test_projects_e1.py bridge/tests/test_phase_f1.py bridge/tests/test_stopped_inputs_c1.py bridge/tests/test_phase_p2a.py bridge/tests/test_phase_p2b.py --basetemp=.agent_tmp/pytest-p2c -o cache_dir=.agent_tmp/pytest-p2c-cache
bridge/.venv/Scripts/python.exe -m pytest bridge/tests --basetemp=.agent_tmp/pytest-p2c-all -o cache_dir=.agent_tmp/pytest-p2c-all-cache
```

Không thay đổi `c-runtime/`, `web-ui/`, `coordination/` hay `PROJECT_SPEC.md`; không tải thư viện Arduino.
