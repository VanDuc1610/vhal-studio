# Báo cáo sửa lỗi hồi quy M3 vòng R3 — `web-ui/`

> **Phạm vi:** Sửa mục **B1** và **B2** trong `coordination/M3_FAILS_R3.md`. Chỉ chỉnh sửa trong `web-ui/`, không chạy test UI/CDP dài (để Claude chạy nghiệm thu), không chạy lệnh `git commit`/`push`.

---

## 1. Nguyên nhân từng lỗi và cách sửa

### B1. LED PC13 của Blue Pill không sáng trên 3D (`test_f5_parts.py` F5-7)

- **Nguyên nhân gốc:**
  - Trong `c-runtime/boards/boards.json`, mục `layout.parts` của `bluepill_f103` là `{"name":"LED","pos":[44,6.5],"size":[1.6,0.8],"pin":"PC13","label":"PC13"}` (không có trường `active_low` trên `part`), còn cờ kích mức thấp nằm ở `profile.leds[0].active_low = true`.
  - Khi dựng LED onboard 3D trong `web-ui/scene3d.js` (dòng 2338), mã M3 đã gán `activeLow: Boolean(bp.active_low)` → với `bp.active_low === undefined`, giá trị lưu trên `rec` bị ép thành **`false`** (khác với nút nhấn ở dòng 2372 vốn giữ `undefined`).
  - Sau đó, trong `_computeOnboardLedState()` (dòng 6970), phép toán `bp?.activeLow ?? bp?.active_low ?? (idx >= 0 && prof?.leds?.[idx]?.active_low)` bị chặn ngay ở vế đầu vì `bp.activeLow` là `false` (không phải `null`/`undefined`), nên không bao giờ rơi xuống `prof.leds[idx].active_low`.
  - Kết quả: khi gửi lệnh `on` qua Serial, firmware xuất mức thấp `0` ra `PC13` (`hs.leds[0] = 0`, `hs.ledsRaw[0] = 0`, `hs.ledsSeen[0] = true`), nhưng 3D tính theo active-high nên `brightness = 0` → `emissiveIntensity = 0.05`.
- **Đã sửa:**
  - **`web-ui/scene3d.js` dòng 2338:** đổi `activeLow: Boolean(bp.active_low)` thành `activeLow: bp.active_low !== undefined ? Boolean(bp.active_low) : undefined` để không che mất `prof.leds[].active_low`.
  - **`web-ui/scene3d.js` dòng 6969–6976 (`_computeOnboardLedState`):** so khớp tên chân không phân biệt hoa/thường và tra `prof.leds[metaIdx].active_low` theo vị trí chân mặc định trong `prof.wiring.leds` trước khi fallback về `idx` của `wiring.leds` (giữ đúng `active_low` ngay cả khi người dùng đổi thứ tự chân trong `vhal.json`).
- **Tương thích các board khác:** Đã kiểm tra logic với dữ liệu thật từ `c-runtime/boards/boards.json`:
  - `bluepill_f103` (`PC13`, không có `kind`/`role`/`active_low` trên `part`): `role = "gpio"`, chưa thấy sự kiện → tắt (`0`), `val = 1` (`off`) → tắt (`0`), `val = 0` (`on`) → sáng (`brightness = 1` → `emissiveIntensity = 2.55 > 1.5`), kể cả khi `PC13` nằm ở `wiring.leds[1]`.
  - `nucleo_f446re` (`LD2` / `PA5`), `esp32_arduino` (`LED` / `GPIO2`): active-high bình thường (`val = 1` → sáng, `val = 0` → tắt).
  - `uno_r3` (`L`, `TX`, `RX`, `ON`): `gpio`, `uart_tx`, `uart_rx`, `power` hoạt động đúng như thiết kế M3.

---

### B2. Menu "Dự án" không mở bằng chuột (`test_u1a_layout.py` U1a-1b)

- **Nguyên nhân gốc:**
  - Khi trang khởi động lần đầu (profile trình duyệt trống, chưa có `localStorage.vhal_tour_seen`), `web-ui/app.js` dòng 12682–12686 hẹn giờ `setTimeout(..., 350)` gọi tự động `startOnboardingTour(false)`.
  - Trong `startOnboardingTour(force = false)` (dòng 12397 cũ), hàm gọi **`closeAllStudioMenus()` vô điều kiện** kể cả khi tự khởi chạy (`force === false`).
  - Trong `test_u1a_layout.py`, ngay sau khi chụp `u1a_01_initial_dark.png` (lúc tour chưa kịp hiện), test click chuột vào `#btn-open-menu` (ở mốc ~250–300 ms) rồi `sleep(0.2)`. Đúng lúc đó timer 350 ms kích hoạt `startOnboardingTour(false)` → gọi `closeAllStudioMenus()` → lập tức đóng lại `#open-menu-dropdown` vừa mở (`{'open': False}`). Ba menu sau (`Mẫu`, `Công cụ`, `Thao tác`) không bị vì timer 350 ms chỉ chạy một lần.
- **Đã sửa:**
  - **`web-ui/app.js` dòng 12401 (`startOnboardingTour`):** đổi `closeAllStudioMenus();` thành `if (force) closeAllStudioMenus();` — chỉ đóng menu khi người dùng chủ động mở lại hướng dẫn (từ mục *Hướng dẫn nhanh* trong menu `Dự án ▾`, Ctrl+K hoặc `startTour(true)`), không đóng menu người dùng vừa mở khi auto-tour tự kích hoạt lần đầu.
  - **`web-ui/app.js` dòng 7591, 11078, 11089, 11100 & `web-ui/styles.css` dòng 7010–7012:** bổ sung lớp `.studio-topbar.has-open-menu { z-index: 95; }` (tương tự `.studio-stage-bar.has-open-menu` đã có ở dòng 7590), bật khi mở 1 trong 3 menu topbar (`Dự án`, `Mẫu`, `Công cụ`) và gỡ trong `closeAllStudioMenus()`, để dropdown luôn nằm trên `.tour-highlight` (`z-index: 88`) và `.tour-popover` (`z-index: 90`) mà không làm hỏng highlight bước 3–4 của tour khi menu đóng.

---

## 2. Danh sách tệp đã sửa / tạo

- `web-ui/scene3d.js` (dòng 2338, 6969–6976)
- `web-ui/app.js` (dòng 7591, 11078, 11089, 11100, 12401)
- `web-ui/styles.css` (dòng 7010–7012)
- `web-ui/M3_R3_REPORT.md` (tệp báo cáo này)

---

## 3. Kiểm tra đã chạy & test cần Claude chạy

- **Đã chạy kiểm tra nhanh (ngắn < 5 giây):**
  - `node --check web-ui/scene3d.js` và `node --check web-ui/app.js`: **ĐẠT (exit 0)**.
  - Kiểm tra đơn vị nhanh bằng Node trích trực tiếp `_computeOnboardLedState` với dữ liệu thật trong `c-runtime/boards/boards.json` cho `bluepill_f103` (unseen / off / on / rewired), `nucleo_f446re`, `esp32_arduino`, `uno_r3` (`L`, `TX`, `RX`, `ON`): **ĐẠT toàn bộ**.
- **Chưa chạy — cần Claude chạy:**
  - `web-ui/tests/test_f5_parts.py` (kiểm tra lại ca `F5-7`).
  - `web-ui/tests/test_u1a_layout.py` (kiểm tra lại ca `U1a-1b`).
  - `web-ui/tests/test_u1b_newbie.py` và `web-ui/tests/test_m3_boards.py` (xác nhận không hồi quy tour U1b và 4 LED onboard AVR).

---

## 4. Điểm lệch khỏi brief/hợp đồng & lỗi ở phần agent khác

- **Điểm lệch:** Không có. Không thay đổi hợp đồng hay UX hiện có.
- **Lỗi ở phần agent khác:** Không phát hiện thêm (mục A trong `bridge/server.py` do Codex phụ trách, không đụng vào).
