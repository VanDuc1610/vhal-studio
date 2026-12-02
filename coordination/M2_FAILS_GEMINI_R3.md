# M2 — lỗi UI vòng 3 (Claude chạy hồi quy toàn bộ 01/12/2026, chạy riêng lại lúc 23:30)

**Đã xanh:** `test_m2_boards` 5/5, `m2_accept_final` 5/5, mọi test UI/nghiệm thu khác trừ dưới đây.

## P2c hồi quy (trước M2: `test_p2c_expanders` 6/6; nay 3/6, lặp lại khi chạy riêng)
`web-ui/tests/test_p2c_expanders.py`: P2C-2, P2C-3, P2C-5 hỏng.
- Sau khi nối dây bằng click 2D, `serializeVhalJson()` cho `wiring.i2c.mcp23017 = 32` (số) thay vì object `{addr: 32, inta: "PA0", ...}` (PROJECT_SPEC 34). Nút nối vào `MCP0:GPA0` không vào `wiring.buttons`; LED nối PCA không sáng (P2C-3); xóa module rồi Undo không trả lại `{addr:32, inta:"PA0"}` (P2C-5).
- Nghi vấn: thay đổi vòng 2 trong `projectStore.js` (`getWiringObject`, `_removeSlotFromVhal`, `replaceBoardProfile`) làm mất cấu hình I2C dạng object / chân expander khi dựng lại wiring. Đối chiếu với hành vi P2c (mục 34) và sửa sao cho **cả** P2c lẫn M2-4 (bus `ws2812` về chân onboard S3/C3) cùng đúng.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI dài.
- Ghi mục "Vòng 3" vào `web-ui/REVIEW_M2_REPORT.md`.
- **Chưa làm M3** trong lượt này; Claude giao M3 sau khi P2c xanh.
