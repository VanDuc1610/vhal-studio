# Brief P1 — Gemini (`web-ui/`)

P1 thêm 5 linh kiện:
- `limit_switch` (công tắc hành trình);
- `joystick` (KY-023, 2 trục + nút);
- `hall_a3144` (Hall);
- `vibration_sw420` (rung);
- `tilt` (nghiêng, SW-520D).

Hợp đồng ở **PROJECT_SPEC mục 31**, đã chốt từ dự thảo v2 (đã gộp góp ý của bạn trong `web-ui/REVIEW_P1_CONTRACT.md`). Phần của bạn là **31.7**; đọc cả 31.2–31.4.

Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–H2, U1 và test cũ.

## Dữ liệu (runtime Claude + bridge Codex làm song song)
- `GET /api/parts` trả `version: 4` với 5 part mới, mỗi part có `title`, `detect`, `detect_mode` (`hold` | `toggle`, vắng thì `toggle`), `category`, `tags`, `elec`.
  - UI đọc `detect_mode`, **không hard-code theo `type`**.
  - Fallback catalog trong `projectStore.js` cũng thêm 5 part này.
- **4 part số:** ghi vào `wiring.buttons` như nút (`{pin, active_low}`) và gửi tin `btn` như cũ. Loại part chỉ nằm trong `scene.json`.
- **Joystick:**
  - `wiring.joysticks = [{x, y, sw?}]`;
  - tin `{"type":"joystick","id",x?,y?,sw?}` với `id` là chỉ số trong `wiring.joysticks` của node;
  - bridge broadcast `input_state.joysticks = {"0": {x, y}}`.
- **Kiểm điện H1:** runtime cảnh báo joystick 5 V trên board 3,3 V và công tắc thiếu pull-up. UI chỉ hiện như các cảnh báo H1 khác.

Trong lúc chờ: dùng fallback catalog và dữ liệu giả **chỉ trong test của bạn**.

## Việc
Làm đúng 31.7:
1. Hình 2D/3D cho 5 part, đúng chân. Tên thẻ 2D không bị cắt (`title` ngắn, tên đầy đủ ở tooltip).
2. **Joystick:**
   - kéo mũ cần trên 3D;
   - click ngắn và giữ để nhấn SW;
   - nhả chuột thì cần về giữa (giữ Shift thì đứng yên);
   - kéo đế thì di chuyển module;
   - bảng Thuộc tính có 2 thanh X/Y, nút "Về giữa" và nút "SW";
   - nhịp gửi tin theo 31.7.
3. **4 part số:**
   - công tắc hành trình: vùng cần gạt;
   - Hall: "Nam châm";
   - SW-420: "Rung";
   - nghiêng: "Nghiêng", chỉ ống cảm biến nghiêng 45°;
   - hold/toggle theo `detect_mode`.
4. **Hook và DOM** đúng danh sách 31.7.
5. Thẻ thông tin, "Chèn vào code" cho cả 3 chân joystick, gợi ý sau Run.
6. **Bố cục U1a 1366×768:**
   - widget joystick ≤ 260 px, dùng biến `--u-*`;
   - tooltip bộ đếm `buttons` "Đã dùng n / tối đa 8 (ngõ vào số)".

## Test
`web-ui/tests/test_p1_parts.py`: CDP Chrome headless, **chuột/phím thật**; JS chỉ đọc trạng thái.
- Thêm 5 part từ thư viện, nối dây; mỗi part bấm trên 3D và trong bảng Thuộc tính ở 2D, kiểm tin `btn`/`joystick` gửi đi.
- Kéo joystick: X tăng khi kéo phải, Y tăng khi kéo lên; nhả thì về 2048; Shift + nhả thì đứng yên; nhịp ≤ 1 tin/30 ms.
- Lưu → tải lại → mở zip; Undo/Redo giữ `type` và đấu dây. Giá trị đầu vào không lưu vào file.
- Dự án v3 cũ mở ra giống hệt.
- 1366×768 không tràn ngang, không lỗi JS.

**Hồi quy:** `ui_check.py`, `test_f5_parts.py`, `test_f6_parts.py`, `test_h1_power.py`, `test_u1b_newbie.py`.

Như U1/H2: bạn chỉ viết code và test, **không chạy test UI**. Claude chạy rồi gửi lỗi.
- Test tự lấy `.agent_tmp/TEST_LOCK` như `test_u1b_newbie.py`.
- Một check lỗi không được làm dừng cả bộ; luôn in `SUMMARY: n/m`.
- Profile Chrome tạm phải xóa sau khi trình duyệt thoát. Test cũ để lại 50 GB rác trong %TEMP%.

**Không sửa `coordination/`.** Ví dụ `c-runtime/examples/*/13_p1_inputs_mix` do Claude viết.

## Báo cáo
`web-ui/REVIEW_P1_REPORT.md`.
