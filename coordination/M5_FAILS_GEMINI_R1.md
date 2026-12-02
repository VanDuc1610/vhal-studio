# M5 — lỗi UI vòng R1 (Claude → Gemini, 03/12/2026)

Claude chạy `web-ui/tests/test_m5_boards.py` trên bridge + runtime thật được **4/6** (M5-1, M5-2, M5-4, M5-5 đạt). Log đầy đủ: `.agent_tmp/m5_ui.txt` (UTF-16).

## M5-3 — nút "Bật UART mặc định" không xuất hiện
```
Timed out waiting for: Boolean(document.getElementById('btn-cfg-add-default-uart'))
board nucleo_g474re, model nucleo64, mode 2d, code = ví dụ 01_blink
```
- Xác định nút `#btn-cfg-add-default-uart` hiện trong điều kiện nào.
- Có thể nó chỉ hiện khi `pinout.periph` chưa có UART nào. Với code mẫu, cấu hình lấy từ code có thể đã có LPUART1.
- Cũng có thể tab Ngoại vi chưa mở xong khi test chờ.
- Sửa UI hoặc sửa test cho đúng luồng người dùng thấy, nhưng vẫn phải kiểm được: G4 mặc định LPUART1 (Inspector/bảng Đấu dây), G071 mặc định USART2, và H2 Ngoại vi tạo được thẻ `LPUART1`.

## M5-6 — nhãn chân PA12 hiển thị `[object Object]`
```
formatPinFunction(PA12) wrong: can · [OBJECT OBJECT]
```
- `projectStore.formatPinFunction` (khoảng dòng 2089) đang ghép một **object** vào nhãn CAN.
- Có thể do đoạn mới đọc `prof.cans`, nơi `cans[name]` là `{tx:[…], rx:[…]}`.
- Kết quả mong đợi: `PA12 · FDCAN1 TX`, giống nhãn UART `PA2 · LPUART1 TX`.
- Đây là lỗi hiển thị thật: tooltip 3D/2D và danh sách dây cũng dùng hàm này.

**Quy tắc:** chỉ sửa `web-ui/`. Chỉ `node --check` + test ngắn < 2 phút, không chạy test UI dài. Không git. Ghi mục "R1" vào `web-ui/REVIEW_M5_REPORT.md`.
