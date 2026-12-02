# Brief U1b — Codex (`bridge/`)

U1 làm lại UI/UX theo phỏng vấn chủ dự án (`coordination/U1_INTERVIEW.md`, **PROJECT_SPEC mục 30**). Phần bridge nhỏ, nằm ở **30.3 → Bridge**. Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi và test cũ.

Runtime (Claude) làm song song:
- `parts()` thêm `group`, `title` (tên thân thiện), `tags`, `popular`; ở gốc thêm `groups`, `popular_boards` (giữ `name`/`type`/`category`). **Đã xong** (t_u1 8/8);
- `project.code_pins(files, node)` → `{"constants":[{"name","pin","file","line","guess":{"type","role"}|null}],"unresolved":[…]}`;
- `project.pin_defines(files, node, style=None)` → `{"style":"arduino|idf|hal","lines":["#define PIR_PIN 4", …],"snippet":"…"}`.

Chưa có thì test bằng `monkeypatch`; test cần runtime thật thì `skipif "runtime U1 chưa có"` (`hasattr(project, "code_pins")`).

## Việc
1. `/api/parts` chuyển nguyên các khóa mới. Kiểm có `group` / `tags` / `popular` khi runtime có; **không** thêm `group` khi runtime chưa có.
2. `POST /api/project/code_pins` `{files, node?}` → `code_pins`. `node` mặc định như `/api/project/system` (dự án một board → node duy nhất). Node lạ → 404 kèm câu tiếng Việt.
3. `POST /api/project/pin_defines` `{files, node?, style?}` → `pin_defines`. `style` ∉ `arduino|idf|hal` → 422.
4. Hàm runtime chạy trong `asyncio.to_thread`; lỗi `ProjectError` / `ValueError` → 4xx kèm câu tiếng Việt, không 500.

## Test
`bridge/tests/test_phase_u1.py`:
- dạng trả về của hai API;
- 404 / 422;
- `/api/parts` có khóa mới (skipif);
- dự án hai board chọn đúng node;
- ca thật (skipif): Arduino có `#define PIR_PIN 4` → `constants[0].pin == "GPIO4"`, `guess.type == "pir"`; HAL có `LED_Pin` / `LED_GPIO_Port` → `"PA5"`.

**Hồi quy:** `pytest bridge/tests` toàn bộ.

Sandbox của bạn không chạy được Python của venv. Viết cẩn thận; Claude sẽ chạy test và gửi lại lỗi.

## Báo cáo
`bridge/REVIEW_U1_REPORT.md`.
