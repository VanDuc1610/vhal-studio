# U1 — Biên bản phỏng vấn chủ dự án về UI/UX mới (2026-11-28)

**Chuẩn bị:**
- Codex: `.agent_tmp/u1_interview_codex.md`, 14 câu + 3 bố cục.
- Gemini: `.agent_tmp/u1_interview_gemini.md`, 13 câu + bảng tham khảo 7 tool + 3 bố cục.
- Claude gộp còn 12 câu, hỏi 3 lượt.

**Tham khảo** (học bố cục và luồng, không chép logo/tên/màu thương hiệu): Wokwi, Tinkercad Circuits, Fritzing, Arduino IDE 2, SimulIDE, CircuitJS/Falstad, Figma.

## Câu trả lời
| # | Câu hỏi | Chủ dự án chọn |
| :-- | :-- | :-- |
| 1 | Ưu tiên phục vụ ai | **Sinh viên khá / làm đồ án** (quen C/STM32/ESP32, cần thao tác nhanh, công cụ debug) |
| 2 | Màn hình chuẩn đầu tiên | **Laptop 1366×768** |
| 3 | Bố cục tổng | **A — Bàn mạch trung tâm**: bàn rộng, linh kiện một bên, Code/Serial trượt ra khi cần (cảm hứng Tinkercad / Figma) |
| 4 | Nền | **Theo hệ thống + nút đổi sáng/tối** |
| 5 | Phong cách | **Phẳng tối giản** (nền trung tính, ít viền/trang trí, khoảng thở rộng) |
| 6 | Công cụ sâu (Bus, Nguồn, Mạng, Bảng mạch, Cấu hình H2) | **"Công cụ ▾" + tự gợi ý khi liên quan + ghim được**. Mặc định chỉ Code / Serial / Đấu dây |
| 7 | 2D/3D mặc định | **2D lần đầu, nhớ lựa chọn**; nút 2D/3D luôn dễ thấy |
| 8 | Lấy linh kiện | **Bảng thu gọn được + Ctrl+K** (command palette); tab Hay dùng / Tất cả / Vật liệu |
| 9 | Nối dây chính | **Click chân → chân** trên mạch (chân hợp lệ sáng lên, tên chân khi rê chuột). Thêm: *"nếu được thì có thể thêm ô để code tự động nối chân"* → ô **"Nối theo code"** |
| 10 | Code + Serial | **Ngăn phải**, trượt ra khi bấm `</> Code` hoặc Run; Code trên, Serial dưới; kéo rộng tới ~nửa màn, phóng to toàn màn khi cần |
| 11 | Lần đầu dùng | **Hai nút lớn trên bàn trống** ("Thử dự án mẫu" / "Tự lắp mạch") + **tour ngắn 3–4 bước** (bỏ qua / xem lại) + **sau Run: gợi ý thử cảm biến + Serial tự mở** |
| 12 | Ngôn ngữ | **Tiếng Việt + tooltip tiếng Anh**; giữ thuật ngữ chuẩn (GPIO, UART, PWM, I2C, MQTT) |

## Diễn giải để làm
- Câu 1 và câu 11 kết hợp: đối tượng chính là SV khá, nên công cụ **không bị giấu**, chỉ gọn lại (câu 6). Onboarding nhẹ, bỏ qua được, **không bắt** đi theo từng bước. Không làm thẻ tiến trình 5 bước bắt buộc (chủ dự án không chọn).
- **"Nối theo code"** (diễn giải của Claude, cần chủ dự án xác nhận khi nghiệm thu):
  - đọc hằng chân trong code (`#define PIR_PIN 4`, `const int ledPin = 13;`, `#define LED_Pin GPIO_PIN_5` + `LED_GPIO_Port GPIOA`) → gợi ý / tự nối dây linh kiện tương ứng vào đúng chân;
  - chiều ngược lại: nối dây trên mạch → nút "Chèn #define vào code".
  - Dùng chung bộ đọc cấu hình từ code của H2 (`config_from_code`).
