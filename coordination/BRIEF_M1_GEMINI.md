# Brief M1 — Gemini (`web-ui/`)

M1 thêm hai board: `nucleo_f401re` (dùng lại mô hình NUCLEO-64) và `stm32f407g_disc1` (STM32F4DISCOVERY, mô hình 3D mới).
- Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 36**; đọc kỹ 36.2 và 36.6.
- Gần như mọi đề xuất trong `web-ui/REVIEW_M1_CONTRACT.md` của bạn đã được nhận:
  - `layout.model`, `layout.parts[].kind/color/active_low`;
  - `leds[].color`, `pins[].onboard`;
  - wiring Discovery 4 LED + 1 nút PA0 kích cao, ADC PC1/PC2;
  - PCB dọc `[66, 97]` màu `#0e5a3a`, nguồn đặt tên `3V3` / `5V` / `GND`;
  - `optgroup` theo họ, ô PLL Q;
  - hook `boardModelId(nodeId?)`, `onboardLeds(nodeId?)`.

## Runtime đã có
- `c-runtime/boards/boards.json`: 2 board mới với đủ dữ liệu. Mọi board cũ có `layout.model`.
- Ví dụ `examples/nucleo_f401re` (01–06), `examples/stm32f407g_disc1` (01–05), chạy native.

## Việc (36.6)
1. **Bỏ hardcode theo id:**
   - `getBlankStarterCode` theo `family`;
   - `_renderSerialRow` đọc `profile.uarts`;
   - `boardShortDescVi` / thumb theo `layout.model` / `family`;
   - `config.js` dùng `family` thay `includes("l476")`; `defaultUart` lấy từ `wiring.serial`.
2. **Bộ chọn board / Ctrl+K / thư viện:**
   - nhóm theo họ (STM32F4, STM32L4, STM32F1, ESP32, Khác);
   - từ khóa `f401`, `f407`, `discovery`, `disc1`;
   - ESP32 giữ một mục trong thư viện, không phá test U1b.
3. **3D Discovery theo `layout`:**
   - LED màu thật theo `color`;
   - nút USER xanh dương và RESET đen;
   - 2 cổng USB, jack âm thanh;
   - header P1/P2 2×25.
   NUCLEO-F401 dùng mô hình `nucleo64`, nhãn chip lấy từ `layout.parts`.
4. **2D:** board ~72 chân không tràn khung.
5. **Bảng mạch ảo:** màu LED theo `leds[].color` (không theo chỉ số slot); nút PA0 kích cao hoạt động đúng.
6. **Chân `onboard`:**
   - huy hiệu "trên board có …" ở Inspector, sơ đồ chân H2, tooltip;
   - `_pinRisk` tránh các chân này khi tự nối dây.
7. **H2 và thông tin board:**
   - ô `PLL Q`;
   - thông tin board (Flash/RAM/clock, linh kiện onboard không mô phỏng).
8. **Hook:** `__vhalScene3d.boardModelId(nodeId?)`, `__vhalScene3d.onboardLeds(nodeId?)` → `[{pin, color, on}]`.
9. **Test:** `web-ui/tests/test_m1_boards.py`, theo khuôn test hiện có. Kiểm:
   - chọn từng board mới;
   - `boardModelId`;
   - màu 4 LED;
   - chạy ví dụ `01_blink_leds` native: LED đổi;
   - nhấn nút USER: `DIR=-1` trong ví dụ 02;
   - huy hiệu onboard;
   - `optgroup`;
   - 2D không tràn.

## Quy tắc
- Chỉ sửa `web-ui/`. Không sửa `c-runtime/`, `bridge/`, `coordination/`, `PROJECT_SPEC.md`.
- File tạm chỉ trong `.agent_tmp/`.
- **Không chạy test UI.** Có thể `node --check`.
- Không phá test cũ: U1a/U1b, F2/F4/F7, P1–P3, H2.

## Báo cáo
`web-ui/REVIEW_M1_REPORT.md` (tiếng Việt).
