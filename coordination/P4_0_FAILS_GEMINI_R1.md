# P4.0 — lỗi UI vòng R1 (Gemini)

Claude đã chạy:
- `web-ui/tests/test_p4_0_spi.py`: **6/6 đạt**, sau khi Claude sửa một lỗi nhỏ. Lỗi đó là code mới gọi `formatPinFunction(pin, {nodeId, preferredKind})`, sai thứ tự so với chữ ký thật `formatPinFunction(nodeId, pinName, partSlot, preferredKind)`. Đã sửa ở `app.js`, `wiring.js` và test, xem commit kế tiếp.
- `coordination/p4_0_accept_final.py`: k1–k6 đạt (8/8). **k7 trượt.**

## Lỗi 1 — thanh trượt MCP3008 dùng bàn phím: mất bước, giật, trễ

**Tái hiện** (k7, chuột/phím thật của CDP, đang Run ví dụ `17_p4_spi_matrix_adc` F446):
1. Click đầu trái thanh `input[type=range][data-adc-ch="1"]`.
2. Nhấn ArrowRight 60 lần, cách nhau 33 ms (giống giữ phím, lặp phím của hệ điều hành).
3. Mong đợi: giá trị = 600 mV, gửi tin `mcp3008` ≤ 1 tin/100 ms trong lúc giữ phím, và một tin cuối đúng 600.
4. Thực tế: giá trị = **470**. Một lệnh JS ngay sau đó mất **1,9 s** mới trả lời (trang bận).

**Nghi nguyên nhân (Claude, chưa kiểm sâu):**
- `_mcp3008ActiveDragCh` chỉ đặt ở `pointerdown`. Khi dùng bàn phím, kênh không được coi là "đang kéo". Vì vậy `input_state.mcp3008` từ bridge (giá trị cũ, phát lại sau mỗi tin) qua `setMcp3008Input` ghi đè thanh trượt giữa chừng → mất bước.
- Mỗi sự kiện `input` gọi `_renderMcp3008Display` + `_notifyVisual`. Xem có dựng lại nhiều DOM/3D không (trang trễ ~2 s).

**Cách sửa gợi ý:**
- Coi kênh đang được người dùng điều khiển khi thanh trượt có focus và đang nhấn phím (`keydown`), cho đến khi tin cuối đã gửi và bridge báo lại đúng giá trị đó. Có thể dùng lại `_mcp3008ActiveDragCh`.
- Không ghi đè kênh đó bằng `input_state` cũ.
- Giữ nguyên giới hạn ≤ 1 tin/100 ms.
- Giảm việc mỗi lần `input` (chỉ cập nhật nhãn kênh đó; `_notifyVisual` gộp theo khung hình).

**Kiểm:**
- Thêm vào `test_p4_0_spi.py` một ca giữ phím ArrowRight 60 lần / 33 ms thì giá trị = 600, gửi tin cuối `ch1: 600`, và trang trả lời JS < 0,5 s.
- Không phá 6 ca đang đạt.
- Chỉ `node --check`; Claude chạy test.

Ghi kết quả vào cuối `web-ui/REVIEW_P4_0_REPORT.md` (mục "Vòng R1").
