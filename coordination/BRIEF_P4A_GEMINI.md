# Brief P4a — Gemini (`web-ui/`)

P4a thêm màn TFT SPI (`st7735`, `st7789` có `variant`, `ili9341`) và cảm ứng `xpt2046`, dựng trên nền SPI P4.0.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 43 (v2)**. **Mục 43.11 thắng 43.1–43.10** khi khác nhau. Góp ý `web-ui/REVIEW_P4A_CONTRACT.md` của bạn được nhận gần hết, gồm:
- `feature` theo chip;
- `slot_key: "tft"`;
- một ô chọn `bl`;
- `dc` ghép vào cột Thiết bị;
- `tftScreenPos`;
- nhấn/nhả gửi ngay;
- không đảo chạm theo MADCTL.

## Runtime đã có (Claude)
- `/api/parts` v10 (có `slot_key`);
- wiring `spi.tft` / `spi.xpt2046`;
- lỗi `tft_dc_missing`, `tft_pin_shared`, `xpt2046_no_tft`; H1 `tft_5v_logic`;
- tin `tft`;
- `features` theo chip;
- ví dụ `c-runtime/examples/*/18_p4a_tft_touch`.

Ghi chú hiện thực runtime ở **43.12**.

## Việc
1. **Danh mục / Inspector / đấu dây:**
   - đếm `max` theo `slot_key` nếu có;
   - `<select>` `variant` cho ST7789;
   - chân DC/RST/BL. `bl` là **một** ô chọn gồm nhóm "Lưới nguồn (3V3/5V — luôn sáng)" và nhóm "Chân MCU", ghi `vhal.json` `tft.bl` (vắng = luôn sáng);
   - nhãn `PA8 · DC · ili9341`;
   - tô đỏ theo `issues[]` (`code` mới);
   - không ghi khóa `tft` / `xpt2046` khi không lắp part (dự án v9 giống hệt từng byte).
2. **Hiển thị:**
   - 2D: thẻ module đúng tỷ lệ, `<canvas data-tft-inst data-tft-w data-tft-h data-tft-type>`, áp từng rect (không vẽ lại cả khung);
   - RGB565 → RGB888 bằng lặp bit;
   - độ sáng `0.15 + 0.85 × bl/255`;
   - 3D: `CanvasTexture` dùng chung canvas;
   - canvas luôn có trong DOM cả khi ở 3D;
   - vòng đời: `compiling` → đen, `stopped` → giữ.
3. **Chạm:**
   - nhấn/kéo/nhả chuột trên mặt kính 2D/3D → tin `touch` theo tọa độ panel gốc (quy đổi theo `inst.rot` / UV, **không** theo MADCTL);
   - nhấn và mọi lần nhả gửi ngay, kéo ≤ 1 tin/30 ms;
   - nhả khi rời màn / `pointercancel` / `blur` / đổi 2D↔3D / Stop;
   - chỉ khi có XPT2046 và đang chạy; viền PCB vẫn kéo thẻ / xoay camera;
   - hiện chấm vị trí chạm.
4. **Tab Bus:** `dc` ghép vào cột Thiết bị (`ili9341 · CMD 2A` / `DATA` / `MIX`), giữ 7 cột của P4.0.
5. **H1 / thẻ thông tin:**
   - TFT: DC, MADCTL/xoay, RGB565, offset variant, tab đen ST7735, thư viện Adafruit có sẵn offline;
   - XPT2046: lệnh `0xD0` / `0x90`, hằng số 200..3900, IRQ;
   - giải thích `tft_5v_logic`.
6. **Hook:**
   - `__vhalScene3d.tftPixel(instId, x, y)` → `"rrggbb"` (chưa áp `bl`);
   - `tftInfo(instId)` → `{w, h, on, bl, frames}`;
   - `tftScreenPos(instId, x, y)` → `{x, y, visible}` ở cả 2D và 3D.
7. **Hiệu năng:**
   - 20 khung/giây ILI9341 không làm khung hình 3D rơi rõ rệt;
   - click khi đang tải phản hồi ≤ 100 ms;
   - ≤ 1 `texSubImage` / khung.
8. **Test** `web-ui/tests/test_p4a_tft.py`, theo khuôn `test_p4_0_spi.py` (CDP, chuột thật, TEST_LOCK, luôn in `SUMMARY`, xóa profile tạm):
   - thêm ILI9341 + XPT2046 từ thư viện;
   - `variant` ST7789;
   - `bl` nguồn/GPIO;
   - giả tin `tft` → `tftPixel` + canvas;
   - chạm 2D và 3D bằng `tftScreenPos` → tin `touch` đúng tọa độ khi thẻ xoay 90°;
   - nhả khi rời màn;
   - `dc` ở Tab Bus;
   - lỗi `tft_pin_shared` tô đỏ;
   - lưu/mở lại;
   - dự án không có part không ghi khóa.

## Quy tắc
- Chỉ sửa `web-ui/`.
- Chỉ `node --check` và test ngắn; không chạy test UI/CDP dài (Claude chạy). Không git.
- Không phá test cũ, nhất là `test_p4_0_spi`, `test_g3_bus`, `test_p3_onewire_neopixel`.
- Prompt CLI không có dấu nháy kép.
- Bố cục U1a 1366×768, biến `--u-*`, song ngữ VN + EN tooltip.
- Báo cáo `web-ui/REVIEW_P4A_REPORT.md`.
