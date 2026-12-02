# Brief P3 — Gemini (`web-ui/`)

P3 thêm 2 part: `ds18b20` (1..4 cảm biến trên một dây 1-Wire) và `ws2812` (dải 1..64 LED).

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 35**. Gần như mọi đề xuất trong `web-ui/REVIEW_P3_CONTRACT.md` của bạn đã được nhận:
- một instance mỗi part, có prop `sensors` / `count`;
- render đủ các hàng nhiệt độ;
- `count` mặc định là 8;
- snapshot là một tin `ws2812` sau `status`;
- hook và selector đúng như bạn đề xuất.

Khác biệt so với đề xuất của bạn:
- `ds18b20` có thêm prop `pullup` (bool, mặc định true);
- khi `stopped`, UI **giữ** khung cuối; chỉ `compiling` mới đặt dải về đen;
- Renode vẫn cho Run khi có `ws2812`, nhưng làm mờ phần đó.

Đọc kỹ 35.1, 35.2, 35.3 và 35.6.

## Runtime đã/đang có (Claude)
- `GET /api/parts` version 8 với `ds18b20` / `ws2812` (props `type:"int"` / `"bool"`);
- wiring có `onewire_roms`;
- ví dụ `c-runtime/examples/*/18_p3_onewire_neopixel` (`vhal.json` + `scene.json`), sẽ có khi runtime xong.

Viết code theo spec, chưa cần chờ.

## Việc
1. **Metadata/Inspector:** prop `int` / `bool`; `data-inspector-prop` cho `sensors`, `count`, `pullup`; bỏ khóa `onewire` / `ws2812` khỏi `vhal.json` khi không lắp.
2. **DS18B20:**
   - 3D cụm đầu dò;
   - widget đủ `sensors` hàng với `data-rom`, thanh trượt `data-env-field="temp"` + `data-sensor-id`, tối đa 1 tin/100 ms;
   - `select[data-ds18b20-rom]`;
   - nhận `input_state.ds18b20` để đồng bộ thanh trượt;
   - thẻ thông tin F7 và `code_pins`.
3. **WS2812:**
   - 2D và Bảng mạch ảo `.ws2812-pixel` (8 LED/hàng, cập nhật theo diff);
   - 3D `InstancedMesh`;
   - gộp theo rAF;
   - làm mờ khi engine thiếu `ws2812`;
   - vòng đời `compiling` / `stopped`.
4. **Hook:** `ws2812Pixels`, `sensorValues` (ds18b20), `partVisualState` (ws2812), đúng 35.6.
5. **Test** `web-ui/tests/test_p3_onewire_neopixel.py`, theo khuôn `test_p2c_expanders.py`:
   - thêm part từ thư viện;
   - Inspector `sensors=2` thì có 2 thanh trượt;
   - kéo thanh trượt gửi tin `ds18b20` đúng id;
   - giả tin `ws2812` thì `ws2812Pixels` và ô 2D đúng màu;
   - Renode làm mờ;
   - lưu/mở lại dự án;
   - dự án không có part thì không ghi khóa.

## Quy tắc
- Chỉ sửa `web-ui/`. Không sửa `c-runtime/`, `bridge/`, `coordination/`, `PROJECT_SPEC.md`.
- File tạm chỉ trong `.agent_tmp/`.
- **Không chạy test UI.** Có thể `node --check`.
- Không phá test cũ: `test_p1_parts`, `test_p2a_sensors`, `test_p2b_measure`, `test_p2c_expanders`.

## Báo cáo
`web-ui/REVIEW_P3_REPORT.md` (tiếng Việt).
