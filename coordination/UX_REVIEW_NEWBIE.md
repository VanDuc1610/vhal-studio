# Review UX — góc nhìn người lần đầu dùng (2026-11-28)

**Người review:**
- Claude: tự đi qua UI thật ở 1366×768, bằng chuột thật trong trình duyệt.
- Codex: đọc code `web-ui/` độc lập. Bản đầy đủ của Codex ở `.agent_tmp/ux_review_codex.md`.

**Vai:** sinh viên năm 2, biết Arduino sơ sơ, chưa dùng CubeMX. Muốn thử ý tưởng "đèn tự bật khi có người + gửi nhiệt độ lên điện thoại" trước khi mua linh kiện.

## Kết luận chung
Đúng như người dùng lo: **tool đủ mạnh nhưng khó làm quen**. Từng phần riêng đều tốt: bàn trống có lời dẫn, thẻ thông tin linh kiện có nguyên lý và code mẫu, nối dây được nhiều cách, cảnh báo có "Vì sao / Cách sửa".

Cái thiếu là **một đường đi liền mạch từ ý tưởng tới kết quả đầu tiên**:
- sau khi đặt board, không còn gì chỉ bước tiếp theo;
- Run với code trống không cho thấy gì;
- 7 tab dock, thuật ngữ kỹ thuật (MAC, `buttons.0`, `WS: Connected`) hiện ra quá sớm.

Chia tab linh kiện là cần, nhưng **một mình nó chưa đủ**.

## Lỗi chặn (Claude tái hiện trên UI thật)
1. **Menu "Mẫu & bài tập" và "Mở" xổ ra nhưng không nhìn thấy.**
   - Ở 1366×768, menu đã ở `display:flex`, nhưng bị cắt vì `body.studio-mode .studio-topbar { overflow: hidden }` (`web-ui/styles.css:5352`, thêm từ G1).
   - Hậu quả: người mới **không mở được bài mẫu**, mà đây lại là lối vào dễ nhất.
   - Script nghiệm thu không bắt được vì nó click mục menu bằng tọa độ/JS. Cần thêm kiểm `elementFromPoint` trong `ui_check`.
2. **"Tự nối" của PIR trên ESP32 chọn GPIO0 (chân BOOT).**
   - Đây là chân strapping: ngoài đời, giữ mức thấp lúc cấp nguồn thì chip vào chế độ nạp.
   - Tự nối phải tránh chân strapping/flash/chỉ-vào khi còn chân khác.
   - Ngoài ra "Tự nối" chỉ nối tín hiệu, VCC/GND vẫn "Chưa nối (giả định)" nhưng tên nút làm tưởng đã nối đủ.

## Top vấn đề theo mức gây khó (gộp Claude + Codex)
| # | Vấn đề | Nguồn | Đề xuất |
| :-- | :-- | :-- | :-- |
| 1 | Hướng dẫn biến mất sau khi đặt board; không có lộ trình "board → linh kiện → nối dây → code → Run → xem kết quả" | cả hai | Thẻ tiến trình 5 bước trên bàn, đổi gợi ý theo trạng thái dự án, tắt/mở lại được |
| 2 | Run với code trống không cho thấy gì. Code mẫu trong thẻ thông tin dùng chân cố định (PIR chân 13) **khác chân vừa nối** (GPIO0), và không có nút chèn | cả hai | Nút "Chèn vào code" dùng **đúng chân đã nối** (`#define PIR_PIN 0`); dự án mẫu hoàn chỉnh cho ý tưởng phổ biến |
| 3 | Chọn board đòi kiến thức có sẵn: tên bị cắt ("NUCLEO-F446RE (STM32F…"), không nói board nào hợp với ai | cả hai | Dòng mô tả trên thẻ: "ESP32 — có Wi-Fi, viết kiểu Arduino" / "STM32 — C/HAL, như ở trường"; gợi ý ESP32 cho người biết Arduino |
| 4 | Danh sách linh kiện là một cột dài ~66 mục (cả "Chỉ hình"); mỗi mục có nhãn "mô phỏng" giống hệt nhau (nhiễu); số "0/8" không giải thích | Claude | Tab + bỏ nhãn lặp (xem mục dưới); "0/8" → tooltip "đã dùng 0 / tối đa 8" hoặc chỉ hiện khi gần đầy |
| 5 | Tìm kiếm không chịu gõ không dấu và không hiểu cách gọi đời thường ("cam bien chuyen dong", "nhiệt độ" không ra DHT) | Codex | Bỏ dấu khi so; thêm `tags` (PIR: người, chuyển động; DHT: nhiệt độ, độ ẩm; relay: rơ-le) |
| 6 | Nguồn "giả định" dễ hiểu nhầm là mạch đã đủ dây | cả hai | Cạnh linh kiện ghi "Chưa nối VCC/GND — đang giả định nguồn"; nút "Nối nguồn" |
| 7 | Dock 7 tab ngang hàng (Code, Serial, Bus, Nguồn, Mạng, Đấu dây, Bảng mạch). Mở Code thì cảnh 3D bị ép còn ~1/3 màn | cả hai | Mặc định Code / Serial / Đấu dây; gom Bus / Nguồn / Mạng / Bảng mạch vào "Công cụ ▾", tự hiện khi liên quan (có cảnh báo điện, mở mẫu IoT) |
| 8 | Thuật ngữ nội bộ lộ ra: `type: pir · key: buttons`, `buttons.0`, `WS: Connected`, `stopped`, `Demo`, file `scene.json` / `vhal.json` trong cây file, "Kích mức thấp", MAC + "Chép (0x…)" là thứ đầu tiên thấy khi đặt ESP32 | Claude (+Codex: running / peer / Payload / Retain) | Ẩn khóa nội bộ; trạng thái tiếng Việt ("Đang chạy", "Đã dừng", "Đã nối bridge"); ẩn file hệ thống trong mục "Nâng cao"; MAC / ESP-NOW gập vào "Nâng cao" |
| 9 | Run xong không biết nhìn đâu: Serial không tự mở, Serial trống không giải thích | Codex | Lần chạy đầu: "Đang chạy — thử click PIR / kéo nhiệt độ" + nút "Xem Serial"; Serial trống nhắc `Serial.println` |
| 10 | Dòng phím tắt trên bàn quá dày ("Shift: 5 mm • R: xoay • Delete…"); thao tác chuột phải / double-click khó tự khám phá | cả hai | Thẻ "Thao tác" nhỏ khi lần đầu chọn vật; nút "⋯" thay chuột phải |
| 11 | Mục tiêu "xem trên điện thoại" chưa có đường đi: tab Mạng có broker / topic nhưng không nói điện thoại thật làm gì | Codex | Mẫu "DHT → ESP32 → MQTT → khung điện thoại mô phỏng"; nói rõ giới hạn mạng ảo |

## Chia tab linh kiện (Claude + Codex thống nhất)
Bảng bên trái chỉ rộng 268 px nên **không nhồi 6–7 tab**. Làm hai tầng:
- **Tầng tab:** `Hay dùng` · `Tất cả` · `Vật liệu` (Chỉ hình gập trong Tất cả).
- **Trong `Tất cả`**, nhóm theo câu hỏi của người mới, không theo giao thức:

| Nhóm | Gồm |
| :-- | :-- |
| Board | STM32 / ESP32, kèm mô tả "viết code kiểu gì, có Wi-Fi không" |
| Cảm nhận | chuyển động, nhiệt / ẩm, ánh sáng, khoảng cách, gas, mưa, đất, cân |
| Nhập liệu | nút, biến trở, encoder, bàn phím |
| Hiển thị | LED, RGB, 7 đoạn, LCD, OLED, 74HC595 |
| Điều khiển | relay, servo, động cơ DC / bước, còi |
| Giao tiếp & thời gian | CAN, DS3231 / DS1307 (thay tên "Module khác" vô nghĩa) |

- **`Hay dùng`:** ESP32, NUCLEO-F446RE, LED, nút, biến trở, PIR, DHT22, relay, servo, LCD 1602, OLED. Thêm "Gần đây" khi đã dùng.
- Ô tìm kiếm luôn ở trên, tìm xuyên mọi tab.
- Thẻ linh kiện: tên chức năng trước, mã sau ("Cảm biến nhiệt độ & độ ẩm — DHT11/DHT22").
- Chỉ là lớp trình bày: runtime thêm `tags` + `group` trong `parts()`, không đổi `category` cũ (tránh vỡ test).

## Luồng "lần đầu dùng" đề xuất
1. Bàn trống: hai nút lớn **"Thử dự án mẫu"** và **"Tự lắp mạch"**, cùng một câu giới thiệu tool.
2. "Thử dự án mẫu" → thẻ theo ý tưởng (ảnh + kết quả mong đợi + độ khó), ví dụ "Đèn khi có người", "Đo nhiệt độ gửi MQTT", "Cửa servo + siêu âm". Menu đầy đủ theo board giữ cho người đã quen.
3. "Tự lắp mạch" → thẻ tiến trình 5 bước. Mỗi linh kiện mới đặt: hiện nghĩa từng chân (OUT = "báo có người → chân đọc số"), "Tự nối" tránh chân nguy hiểm, rồi nhắc nối nguồn.
4. Code: nút "Chèn code mẫu cho linh kiện này" (đúng chân đã nối).
5. Run: tự mở Serial lần đầu, chỉ chỗ click để thử cảm biến.
6. Sau khi chạy được: gợi ý "Kiểm tra khả thi" (H1), sau này "Cấu hình chân" (H2).

## Đã tốt, giữ nguyên
- Bàn trống có lời dẫn; Run khóa khi chưa có board.
- Click-để-thêm song song với kéo thả.
- Thẻ thông tin linh kiện có nguyên lý, code mẫu, lưu ý thực tế.
- Nối dây bằng dropdown trong thuộc tính hoặc click chân trên cảnh.
- Cảnh báo có Vì sao / Cách sửa; điều khiển cảm biến ngay trong bảng thuộc tính.
- Undo/Redo, zip.

## Đề xuất thứ tự
- **U0 (nhỏ, làm ngay):**
  - sửa menu bị cắt;
  - "Tự nối" tránh chân strapping/flash, đổi tên thành "Tự nối tín hiệu";
  - ẩn `type/key/buttons.0`; trạng thái tiếng Việt;
  - thêm kiểm `elementFromPoint` cho menu trong `ui_check`.
- **U1 (một giai đoạn UI trước H2):**
  - tab linh kiện + `tags` / `group` + tìm không dấu;
  - thẻ tiến trình;
  - "Chèn code mẫu" theo chân đã nối;
  - dock gọn;
  - Serial tự mở lần đầu;
  - thẻ "Thử dự án mẫu" theo ý tưởng.
- H2 làm tiếp sau U1. Tab Cấu hình của H2 nên nằm trong "Công cụ ▾", không thêm tab ngang hàng thứ 8.
