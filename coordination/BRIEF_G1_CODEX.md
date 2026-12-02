# Brief G1 — Codex (`bridge/`)

G1 cho phép **nhiều board (1–4) trong một dự án**, mỗi board là một **node** có code, đấu dây, Serial và Run riêng, chạy song song. Chưa có dây giữa các board (G2). Hợp đồng ở **PROJECT_SPEC mục 23**, đọc hết 23.1–23.8; phần của bạn là **23.5**. Chỉ sửa `bridge/`.

Định hướng chung của người dùng (để hiểu vì sao làm việc này): `coordination/ROADMAP.md`, mục "Giai đoạn G, H, I".

Runtime (Claude) **đã xong** (2026-11-26): `project.system(files)`, `project.node_files(files, node)`, `check_scene` schema 4, `system.json` không còn bị lọc (23.3). Ví dụ hai board: `c-runtime/examples_multi/01_two_boards/` (23.7).

## Việc
1. **`node` trong request** (`/api/run`, `/api/grade`, `/api/project/analyze`, `/api/wiring/check` nếu cần):
   - có `system.json` trong `files`: lấy file của node qua `project.node_files`, rồi chạy đường cũ;
   - không có `system.json`: chỉ nhận `node` vắng hoặc `"main"`;
   - node không tồn tại, `system.json` hỏng: 4xx, `ok: false`, thông điệp rõ ràng, không bao giờ 500.
2. **`POST /api/project/system`**, và `analyze` thêm `system` + `nodes` khi có `system.json` (23.5).
3. **Runner theo node:**
   - dict node → runner; Run A không dừng B; Run lại A thì dừng A cũ;
   - tối đa 4 node chạy;
   - `/api/stop` có `node` dừng một node, không có thì dừng tất cả;
   - **tối đa một node Firmware thật cùng lúc** → 409 với đúng câu ở 23.5;
   - pool Renode dùng chung; node không lấy được instance ấm thì khởi động lạnh như hiện nay.
   - Tắt server: mọi node dừng, không sót `firmware.exe` / `renode` / `qemu`.
4. **`/ws`:**
   - gắn `"node"` vào **mọi** sự kiện firmware và `status` (kể cả dòng raw bọc thành `uart_tx`);
   - input từ browser có `node` (vắng = `"main"`, lạ = bỏ qua);
   - cache + replay input **theo node**; `input_state` có `node`;
   - frame đầu: một `status` cho mỗi node đã biết, kèm `input_state` của node đó;
   - chống ngập (8.7) áp cho từng node: một node xả output liên tục không được làm mất sự kiện của node kia.
5. **`GET /api/examples`** thêm ví dụ nhiều board từ `c-runtime/examples_multi/*/` (dạng ở 23.7: `board: null`, `multi: true`).
6. **Tương thích:** UI cũ không gửi `node` vẫn chạy như trước (node `main`). Mọi test cũ giữ nguyên.

## Test
Viết `bridge/tests/test_phase_g1.py`, tối thiểu:
- hai node native chạy cùng lúc bằng ví dụ `examples_multi/01_two_boards` (F446 + ESP32 Arduino); sự kiện của mỗi node có đúng `node`; `dht` gửi cho `main` → LCD `TEMP: …`, `btn` gửi cho `esp32_1` → servo đổi;
- `/api/examples` có mục `01_two_boards/` với `multi: true`;
- input `btn` gửi cho `esp32_1` chỉ tới firmware của `esp32_1`;
- Stop một node, node kia vẫn ra sự kiện; Run lại node đã dừng thì replay cache của chính nó;
- node thứ hai xin emulator → 409 đúng câu; node đầu đang chạy emulator không bị ảnh hưởng (test live tự bật khi có Renode);
- node lạ, `system.json` hỏng, `node` khác `main` khi không có `system.json` → 4xx;
- `/api/stop` không `node` dừng tất cả; tắt app không sót tiến trình (đếm tiến trình con của runner trong test, không đếm toàn máy);
- frame đầu `/ws` có `status` của từng node.

**Hồi quy:** `pytest bridge/tests` toàn bộ.

**Chạy tuần tự, không chạy cùng lúc với agent khác.** Trước khi chạy test emulator, kiểm không còn tiến trình `renode`/`qemu` sót lại.

## Việc sửa sau review (Claude, 2026-11-26)
Claude đọc `REVIEW_G1_REPORT.md` và kiểm bridge G1 bằng script riêng (không UI): chạy `10_stepper_keypad_lib` qua `/api/run` + `/ws` (native và QEMU, cả khi đọc WS chậm 30 ms/tin) → đủ sự kiện, vị trí cuối đúng. Phần runner theo node, 409, cleanup: đạt theo báo cáo. Còn:

- **C-G1-1: 5 test cũ so nguyên JSON** (`test_input_sync`, `test_phase_f5`, `test_phase_f6`, `test_projects_e1`, `test_server` liệt kê trong báo cáo). Hợp đồng 23.5 đã đổi: mọi sự kiện firmware có `node`. Đây là test của `bridge/`, nên **sửa expected thêm `"node": "main"`** (không bỏ `node` khỏi sự kiện). Brief cũ "giữ nguyên test cũ" chỉ áp cho test của module khác.
- **C-G1-2: `/api/examples` chưa có ví dụ nhiều board.** Ví dụ ở `c-runtime/examples_multi/01_two_boards/` (không phải `examples/multi/`: thư mục gốc `examples/` là ví dụ của board `generic`). Làm theo 23.7: `{"name": "01_two_boards/", "board": null, "multi": true, "files": [...]}`. Test native G1 nên dùng ví dụ này thay cho ghép hai ví dụ một board.
- **C-G1-3: một lượt `pytest bridge/tests` toàn bộ, sạch, một lượt** sau khi sửa. Trước khi chạy: kiểm không có `uvicorn`/`renode`/`qemu`/`firmware.exe` của agent khác. Lượt 09:20–11:15 chồng với các lượt nghiệm thu của Claude (09:30–10:07), nên các ca trượt timing trong đó (`test_hang_return_missing_ready…` 849 s, `ReadTimeout`) không đủ để kết luận.
- Lưu ý chung (Claude gặp chính lỗi này trong script của mình): trên Windows, `bridge/.venv/Scripts/python.exe` là **trình khởi chạy**, `Popen.terminate()` chỉ dừng nó, server con vẫn sống và giữ port. Test tự mở uvicorn thì dừng cả cây (`taskkill /PID <pid> /T /F`) hoặc dùng tiến trình con.

## Báo cáo
Ghi vào `bridge/REVIEW_G1_REPORT.md`: file đổi, lệnh test, kết quả thật, điểm lệch so với spec (nếu có). Lượt hồi quy toàn bộ có ca trượt thì ghi rõ, không coi lượt chạy lại riêng là "toàn bộ xanh".
