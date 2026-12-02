# M3 — hồi quy UI/nghiệm thu vòng R3 (Claude → Codex + Gemini, 02/12/2026)

Hồi quy toàn bộ sau M3, chạy lại riêng từng bộ: các lỗi dưới đây **lặp lại 2/2 lần** (không phải chập chờn). Tất cả đạt ở lúc đóng M2, nên là hồi quy do thay đổi M3.

## A. Codex — `bridge/server.py`: "Run tất cả" nhiều board bị hủy lẫn nhau

- **Test:** `coordination/g3_accept_final.py` bước 6 (3 ca). Dán code `04_can_bus` vào 3 board (F446 `main`, L476 `stm32_1`, ESP32 `esp32_1`), bấm Run tất cả.
- **Thấy:** `main` chạy; `esp32_1` và `stm32_1` trả `"Run đã được thay bằng yêu cầu mới"` → không có CAN ACK, tab Bus trống.
- **Nguyên nhân (Claude đọc mã):** UI gửi 3 `/api/run` song song, mỗi yêu cầu mang **cùng** bộ file dự án mới. Yêu cầu đầu tới `sync_nodes` (`server.py` ~dòng 187–215) thấy dự án đổi (`changed_project`) nên `run_revisions.pop(key)` + `item.stop()` cho **mọi** node, kể cả node đang có `/api/run` hợp lệ đang chuẩn bị với đúng bộ file mới. Tới dòng ~597 các yêu cầu đó thấy revision khác → bị coi là cũ.
- **Việc:** `sync_nodes` không được hủy lượt Run đang chuẩn bị của node khác khi lượt đó mang cùng dự án (cùng `signature`) với yêu cầu hiện tại. Vẫn phải hủy khi node bị xóa/đổi thư mục, hoặc lượt đang chạy dùng dự án cũ. Gợi ý: lưu signature dự án cùng revision (`run_revisions[node] = (revision, signature)`), chỉ pop khi signature khác.
- **Test mới** (`bridge/tests/test_phase_m3.py` hoặc tệp G1/G2 phù hợp): 3 node, đổi code cả 3, gửi 3 `/api/run` song song → cả 3 `ok`; và ca cũ: Run node A với dự án cũ đang chuẩn bị, rồi Run node B với dự án mới → A bị hủy như trước.
- Được sửa code `bridge/` vòng này. Không chạy được venv: Claude chạy test.

## B. Gemini — `web-ui/`

### B1. LED PC13 của Blue Pill không sáng trên 3D
- **Test:** `web-ui/tests/test_f5_parts.py` F5-7. Chạy `01_blink_uart` trên `bluepill_f103`, gửi `on` qua Serial → bảng LED ảo sáng đúng (`ledOnActive: true`) nhưng `sc.boardOnboardParts.find(p => p.pin === 'PC13').mat.emissiveIntensity` = **0.05** (cần > 1.5).
- **Dữ liệu không đổi:** `layout.parts` của Blue Pill giống hệt trước M3: `{"name":"LED","pos":[44,6.5],"size":[1.6,0.8],"pin":"PC13","label":"PC13"}` — **không có `kind`, không có `role`**.
- **Nhiều khả năng:** logic LED onboard M3 (`role` gpio/uart_tx/uart_rx/power, `onboardLeds()`) chỉ thắp phần có `kind:"led"`/`role`. Phần có `pin` mà không có `role` phải được coi là `role:"gpio"` (tương thích ngược). Kiểm cả Nucleo (LD2) và ESP32.

### B2. Menu "Dự án" không mở bằng chuột
- **Test:** `web-ui/tests/test_u1a_layout.py` U1a-1b: click `#btn-open-menu` → `#open-menu-dropdown` vẫn `hidden` (`{'open': False}`); 3 menu còn lại mở bình thường.
- Tìm thay đổi M3 trong handler `#btn-open-menu` / `#open-menu-dropdown` (ví dụ mục mới cho AVR/`sketch.yaml`, lỗi JS khi dựng menu, hoặc menu tự đóng ngay do handler click ngoài).

### Ràng buộc
- Chỉ sửa `web-ui/`. Chỉ chạy test ngắn (< 2 phút); **không** chạy `test_f5_parts.py`/`test_u1a_layout.py` đầy đủ — Claude chạy.
- Báo cáo cuối: nguyên nhân từng lỗi, tệp/dòng đã sửa.
