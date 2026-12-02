# Báo cáo Giai đoạn M2 — `web-ui/` (ESP32-S3 & ESP32-C3)

Hoàn thành phần `web-ui/` cho Giai đoạn M2 theo **PROJECT_SPEC mục 37** (37.1, 37.2, 37.5) và `coordination/BRIEF_M2_GEMINI.md`. Chỉ sửa các file trong `web-ui/`, không đụng `c-runtime/`, `bridge/`, `coordination/` hay `PROJECT_SPEC.md`, không chạy test UI.

---

## 1. Danh sách file đã sửa / tạo

| File | Nội dung thay đổi |
| :--- | :--- |
| `web-ui/app.js` | Bỏ hardcode `esp32_arduino` / `esp32_idf` bằng các hàm tra `chip` / `framework` / `layout.model` (`getBoardChipKey`, `getBoardFrameworkKey`, `getSiblingEsp32Boards`, `getEsp32ShortChipTitle`); sửa `getDefaultUserFile` (`firmware.ino` cho mọi board `framework === "arduino"`), `getBlankStarterCode`, `openPartInfoModal`, `updateStudioChrome`, `openBoardInfoModal`, `switchEsp32Language`, Inspector `#inspector-esp32-lang` (động theo từng chip); đọc `specs` (`clock_mhz`, `flash_kb`, `ram_kb`, `psram_kb`) từ `boards.json` trong `getBoardSpecsMeta`; thêm `BOARD_HINTS` theo `chip:framework`; bổ sung từ khóa Ctrl+K (`s3`, `c3`, `esp32s3`, `esp32c3`, `riscv`, `devkitc`, `devkitm`, `ws2812`, `rgb`); xóa snapshot `ws2812` khi `compiling` và khi đổi board. |
| `web-ui/wiring.js` | Gom nhóm ESP32 trong thư viện linh kiện theo từng `chip` (1 mục mỗi chip: `esp32` → `ESP32 DevKitC`, `esp32s3` → `ESP32-S3-DevKitC-1`, `esp32c3` → `ESP32-C3-DevKitM-1`), giữ `data-board-item="esp32"` duy nhất để bảo toàn hồi quy U1b & M1; cập nhật mô tả ngắn `boardShortDescVi` và badge thumbnail (`ESP`, `S3`, `C3`); thêm từ khóa tìm kiếm `s3`, `c3`, `riscv`, `ws2812`, `rgb`. |
| `web-ui/projectStore.js` | Thay alias cứng `TX0/RX0` → `GPIO1/GPIO3` bằng đọc động từ `prof.uarts.UART0`; bổ sung `getOnboardWs2812Spec` và `isOnboardWs2812Wiring` để không tự sinh dải LED `ws2812` rời trên mặt bàn khi `wiring.ws2812` chính là LED RGB onboard (`count === 1` trên chân onboard); dọn `ws2812` onboard cũ khi đổi board bằng `replaceBoardProfile`; xóa khóa `ws2812`/`onewire` khỏi `vhal.wiring` khi xóa linh kiện rời (`F6_OMIT_WHEN_EMPTY_KEYS`) để tự quay lại LED RGB onboard. |
| `web-ui/scene3d.js` | Dựng 3D DevKitC-1 (S3) và DevKitM-1 (C3) theo `layout`: (a) LED RGB onboard `kind: "ws2812"` dạng SMD 5050/3535 sáng màu thật theo pixel 0 của khung `ws2812`; (b) cổng USB `kind: "usb"` phân biệt `variant: "usbc"` (2 cổng USB-C bo tròn có lõi giữa trên S3) và `variant: "micro"` (trên C3); (c) module RF ESP32 (`WROOM`/`MINI`) có nắp chắn kim loại bạc + ăng-ten PCB vàng (không vẽ chân LQFP); thay alias `TX0/RX0` cứng bằng `_resolveUart0Alias(pinName, profile)` ở cả 3 chỗ (`_buildBoardMesh`, `_getBoardPinWorldPos`, `screenPos`); sửa menu chuột phải `switchEsp32Lang` động theo cặp `chip`/`framework`; mở rộng `onboardLeds(nodeId?)` (cả 2D và 3D) trả thêm `{ name, pin, color, on, brightness, kind: "ws2812" }` (tắt = `#000000`, tắt khi `ws2812` nối sang chân khác, giữ khung khi `stopped`, xóa khi `compiling`). |
| `web-ui/board.js` | Bổ sung `_profileOnboardWs2812(profile)` cho Bảng mạch ảo: `#ws2812-module` luôn hiển thị 1 ô LED RGB onboard (`data-onboard-rgb="true"`, nhãn `1 LED RGB trên board · DIN=GPIO48/GPIO8`) khi không bị ghi đè sang dải ngoài; tự chuyển sang số LED & chân mới khi nối dải ngoài và khôi phục khi xóa. |
| `web-ui/workbench2d.js` | Hiển thị chấm LED RGB onboard trực tiếp giữa PCB 2D (`wb2d-onboard-ws2812`) và cập nhật theo diff trong `_flushWs2812Diff()`, tắt về tối khi `ws2812` đổi sang chân khác. |
| `web-ui/config.js` | Bỏ hardcode `240 MHz` cho ESP32: thêm `_getEsp32ClockInfo(prof, tree)` đọc từ `tree.cpu` / `tree.max.sysclk` / `prof.specs.clock_mhz` để C3 chỉ hiển thị `[80, 160]` (mặc định `160 MHz`), S3 & ESP32 hiển thị `[80, 160, 240]` (mặc định `240 MHz`); hiển thị thêm `psram` (VD `không PSRAM` cho S3) trong thanh thông số `#config-board-specs`; tiêu đề thẻ Clock ghi đúng tên board. |
| `web-ui/visualparts.js` | Bổ sung `esp32_s3_devkit: "esp32s3_arduino"` vào `VISUAL_TO_SIMULATED_BOARD` để ẩn mục trang trí trùng lặp trong *"Chỉ hình (chưa mô phỏng)"* mà vẫn mở được scene cũ. |
| `web-ui/tests/test_m2_boards.py` | **File mới** — kịch bản kiểm thử CDP cho M2 (M2-1 đến M2-5): nhóm board & Palette & Ctrl+K (`s3`, `c3`, `riscv`), chọn cả 4 board mới & `boardModelId()` & đổi Arduino/IDF, chạy native `01_blink_rgb` trên S3/C3 kiểm `onboardLeds` (`#40…`, giữ khung khi `stopped`, xóa khi `compiling`, chạy cả 2D/3D), đổi `ws2812` sang `GPIO12` tắt LED onboard và xóa để phục hồi, kiểm `specs`, `pins[].onboard`, H2 Clock C3 160 MHz và 0 lỗi JS. Dùng `TEST_LOCK`, dọn profile Chrome tạm, luôn in `SUMMARY`. |

---

## 2. Kết quả kiểm tra cú pháp (không chạy test UI)

- **`node --check` cho cả 8 file JS đã sửa:** PASS toàn bộ:
  - `web-ui/app.js` — OK
  - `web-ui/board.js` — OK
  - `web-ui/config.js` — OK
  - `web-ui/projectStore.js` — OK
  - `web-ui/scene3d.js` — OK
  - `web-ui/visualparts.js` — OK
  - `web-ui/wiring.js` — OK
  - `web-ui/workbench2d.js` — OK
- **Kiểm cú pháp Python (`ast.parse`) cho `web-ui/tests/test_m2_boards.py`:** OK.
- **Rà soát hardcode `esp32_arduino` / `esp32_idf` trên toàn `web-ui/*.js`:** Chỉ còn 3 chỗ mặc định cho danh sách board phổ biến / fallback bàn trống (`FALLBACK_POPULAR_BOARDS`, Ctrl+K thêm linh kiện lên bàn trống); toàn bộ logic ngôn ngữ, tên file, starter code, thư viện linh kiện, menu chuột phải, alias `TX0/RX0` đều chạy động theo `chip` / `framework` / `layout.model` / `uarts`.

---

## 3. Lưu ý tương thích & phản hồi cho điều phối

1. **Tương thích hồi quy (U1a/U1b, F2/F4/F7, P1–P3, H2, M1):**
   - `#board-select optgroup[data-board-family="esp32"]` chứa đủ 6 board ESP32; `#part-library .palette-item[data-board-item="esp32"]` giữ đúng 1 mục cho ESP32 DevKitC gốc (bảo toàn `test_m1_boards.py` M1-1 và `test_u1b_newbie.py`).
   - `getBoardSpecsMeta` giữ nguyên chi tiết RAM `128 KB SRAM + 64 KB CCM (không DMA)` của `stm32f407g_disc1` để không ảnh hưởng M1-7.
   - `onboardLeds()` giữ nguyên định dạng cho `kind: "led"` cũ và bổ sung `kind: "ws2812"` cho LED RGB onboard; khi đang ở chế độ 2D hoặc vừa đổi board, luôn đọc đúng `prof.layout.parts` hiện hành để tránh dính trạng thái board cũ.
2. **Ghi chú nhỏ phía runtime (`c-runtime/project/config.py`):**
   - Trong `c-runtime/project/config.py` hiện tại, `BOARD_CLOCK` chưa có mục cho `esp32s3_*` / `esp32c3_*`. Phía `web-ui/config.js` đã xử lý phòng thủ bằng cách ưu tiên đọc `tree.cpu` / `tree.max.sysclk` rồi fallback về `prof.specs.clock_mhz` trong `boards.json` (160 MHz cho C3, 240 MHz cho S3), nên dropdown `#cfg-clock-esp-mhz` hiển thị đúng ngay cả trước khi `BOARD_CLOCK` được bổ sung.

---

## 4. Vòng 1 (sửa theo `coordination/M2_FAILS_GEMINI_R1.md`)

Cả 3 lỗi vòng 1 đều nằm ở kịch bản kiểm thử (không phát sinh lỗi phía giao diện `web-ui/*.js`; hồi quy `test_m1_boards` 7/7, `test_f2_scene3d` 17/17, `test_h2_config` 8/8, `test_g1_multiboard` 18/18, `test_p3_onewire_neopixel` 6/6 đều xanh):

1. **M2-3 (`web-ui/tests/test_m2_boards.py`):**
   - Nguyên nhân: test chờ sai phần tử trạng thái `#status-badge` thay vì `#fw-status-text[data-state="running"]` (dù firmware đã chạy và `onboardLeds()` đã cho thấy `#004000`, `on: true`).
   - Đã sửa cả 2 chỗ chờ trạng thái chạy (S3 và C3) sang `document.getElementById('fw-status-text')?.dataset.state === 'running'`.
2. **M2-4 (`web-ui/tests/test_m2_boards.py`):**
   - Nguyên nhân: script test gọi nhầm `st.deleteInstance(inst.id)` trong khi phương thức của `ProjectStore` là `removeInstance(inst.id)` (`TypeError: st.deleteInstance is not a function`).
   - Đã sửa thành `st.removeInstance(inst.id)`, giữ nguyên kiểm tra: nối `ws2812` sang `GPIO12` tắt LED onboard (`#000000`, `on: false`) và xóa dải ngoài để phục hồi LED RGB onboard trên `GPIO48`.
3. **F7 T2a (`web-ui/tests/test_f7_studio.py`):**
   - Nguyên nhân: kiểm tra cũ kỳ vọng `espCount == 1` trên `[data-board-id^="esp32"]`; sau M2 (§37.5), thư viện có 3 mục đại diện 3 chip ESP32 (`esp32`, `esp32s3`, `esp32c3`), mỗi mục gộp Arduino/IDF.
   - Đã cập nhật T2a kỳ vọng `espCount == 3`, `espItems == ["esp32", "esp32s3", "esp32c3"]`, vẫn giữ nguyên kiểm tra thứ tự nhóm §30.3 và nhãn `"ESP32 DevKitC"`.

### Kiểm cú pháp sau Vòng 1 (không chạy test UI)
- `ast.parse` cho `web-ui/tests/test_m2_boards.py`: PASS.
- `ast.parse` cho `web-ui/tests/test_f7_studio.py`: PASS.

---

## 5. Vòng 2 (sửa theo `coordination/M2_FAILS_GEMINI_R2.md`)

Ghi nhận `test_f7_studio` 25/25 và `coordination/m2_accept_final.py` 5/5 đã xanh; hoàn tất điểm cuối ở **M2-4**:

1. **`web-ui/projectStore.js` — khôi phục bus `ws2812` về chân onboard trên S3/C3 khi xóa dải ngoài:**
   - Trong `_removeSlotFromVhal(slot, nodeId)`: khi xóa slot `ws2812` trên board có LED RGB onboard (`getOnboardWs2812Spec(prof)` trả `GPIO48` trên S3, `GPIO8` trên C3), đặt lại `w.ws2812 = { pin: onboardWs.pin, count: 1 }` thay vì xóa mất khóa; các board không có LED RGB onboard vẫn bỏ khóa `ws2812` như P3.
   - Trong `getWiringObject(nodeId)` và `replaceBoardProfile(...)`: bảo đảm `vhal.json` (`wiring.ws2812`) trên S3/C3 luôn giữ `{"pin": "GPIO48", "count": 1}` / `{"pin": "GPIO8", "count": 1}` khi không có dải `ws2812` ngoài, để firmware gọi `rgbLedWrite(RGB_BUILTIN, …)` luôn chạy đúng.
2. **`web-ui/tests/test_m2_boards.py` — sửa kiểm tra M2-4:**
   - Sau khi xóa dải ngoài (`GPIO12`), kiểm `st.getWiringObject().ws2812` và `vhal.json` (`wiring.ws2812`) trở lại `{"pin": "GPIO48", "count": 1}`, `onboardLeds()` có phần tử `pin: "GPIO48", kind: "ws2812"` (không đòi `on: true` khi firmware đang dừng), và `#ws2812-label` trở lại `GPIO48`.
   - Sau đó bấm Run `01_blink_rgb` lần nữa để xác nhận LED RGB onboard sáng lại (`on: true`, màu `#40…`) khi firmware chạy lại.

### Kiểm cú pháp sau Vòng 2 (không chạy test UI)
- `node --check web-ui/projectStore.js`: PASS.
- `ast.parse` cho `web-ui/tests/test_m2_boards.py`: PASS.

---

## 6. Vòng 3 (sửa theo `coordination/M2_FAILS_GEMINI_R3.md`)

### Phân tích nguyên nhân gốc (P2C-2 → P2C-3 → P2C-5)
- Đối chiếu log `.agent_tmp/m2q_test_p2c_expanders.txt` và kiểm tra trực tiếp `ProjectStore` bằng Node.js cho thấy:
  - `web-ui/projectStore.js` (`getWiringObject`, `_removeSlotFromVhal`, `replaceBoardProfile`, `setInstancePin`, `undo`) vẫn hoạt động chính xác cho **cả** P2c (`i2c.mcp23017 = {"addr": 32, "inta": "PA0"}`, `buttons`, `leds`, xóa module giữ linh kiện con và Undo khôi phục đủ `{addr: 32, inta: "PA0"}`) lẫn M2-4 (khôi phục `wiring.ws2812` về `GPIO48` trên S3 và `GPIO8` trên C3).
  - Nguyên nhân thực làm hỏng cả 3 mục (P2C-2, P2C-3, P2C-5) là **lỗi xung đột vẽ lại SVG giữa cú click** trong `web-ui/workbench2d.js`:
    1. Sau khi P2C-2 nối chiều 1 (`LED0 → MCP0:GPB0`), `setInstancePin` lập lịch 3 yêu cầu nền (`/api/project/system` sau 150 ms, `/api/wiring/check` sau 180 ms, `/api/project/config` sau 260 ms), mỗi yêu cầu trả về đều gọi `workbench2d.render()`.
    2. `workbench2d.render()` xóa trắng `this.svg.textContent = ""` vô điều kiện. Khi lời gọi này rơi đúng vào giữa `pointerdown` và `pointerup`/`click` của thao tác nối chiều 2 (`MCP0:GPA0 → Button0`), phần tử `<circle class="wb2d-pin-hit">` vừa nhận `pointerdown` bị gỡ khỏi DOM nên trình duyệt hủy sự kiện `click` (hoặc bắn `click` về `this.svg` làm hủy `wiringStart`).
    3. Do chiều 2 timeout ở P2C-2, các bước tiếp theo trong P2C-2 (`LED1 → PCA0:5` và `MCP23017.inta → PA0`) không kịp chạy, dẫn tới `vhal.wiring.i2c.mcp23017` vẫn là `32`, LED1 vẫn chưa nối nên không sáng ở P2C-3, và Undo ở P2C-5 không có `inta: "PA0"`.

### Sửa đổi trong `web-ui/workbench2d.js`
1. **Hoãn `render()` khi đang giữ chuột trên chốt chân hoặc đang kéo thả:**
   - Thêm `_beginPinPress`, `_schedulePinPressRelease`, `_finishPinPress`, `_runPinClick` cùng cờ `_activePinPress` / `_renderDeferred` / `_renderSeq` (có ngưỡng an toàn 1500 ms và dọn cờ khi `pointerup` / `pointercancel` / `blur` / `setActive(false)`).
   - Áp dụng cho cả 4 loại điểm nối 2D: chốt nguồn `railHit`, chốt chân board `pinHit`, chốt linh kiện/chân mở rộng `pinCircle` và `pinHit`.
   - Trong `render()`: nếu đang có `_activePinPress` (hoặc `this.dragState`) thì đánh dấu `_renderDeferred = true` và quay lại ngay, không xóa `this.svg.textContent = ""` giữa cú click/kéo; ngay sau khi `_runPinClick` hoặc `endDrag` hoàn tất (hoặc qua `setTimeout(..., 0)` sau `pointerup` nếu nhả chuột ngoài chốt), bản vẽ hoãn sẽ tự động được dựng lại đầy đủ.
2. **Tránh nhãn chân che vùng bấm:** thêm `pointer-events="none"` cho `<text class="wb2d-inst-pin-lbl">` để nhãn không chắn mép trong của vùng bấm `.wb2d-pin-hit`.

### Kiểm tra sau Vòng 3 (không chạy test UI dài)
- `node --check web-ui/workbench2d.js` — PASS.
- `node --check web-ui/projectStore.js` — PASS.
- Kiểm tra nhanh bằng Node.js (không mở trình duyệt): xác nhận trọn bộ luồng P2c (`MCP0:GPB0`, `MCP0:GPA0`, `PCA0:5`, `i2c.mcp23017 = {"addr":32,"inta":"PA0"}`, xóa module + Undo), luồng M2-4 (`ws2812` S3/C3 khôi phục chân onboard + đổi board), và cơ chế hoãn/xả `render()` khi nhấn chốt trên `Workbench2D` đều PASS.
- Chưa đụng ngoài `web-ui/`, chưa làm M3.



