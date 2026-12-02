# U1a fix — Gemini (`web-ui/` only)

Hồi quy sau U1a (Claude chạy 2026-11-28, TEMP mặc định):
- Xanh: `test_u1a_layout` 11/11, `ui_check` 61/61, E3, E4, F1, F3.
- Đỏ: E2, F2, F4, F5, F6, F7, G1, G2, G3, G4, H1.
- Log: `.agent_tmp/u1a_test_*.txt`.

## Nguyên nhân chính
Bàn giờ mặc định 2D (§30.2) nên `window.__vhalScene3d.ready` không bao giờ true. Hậu quả:
- G2/G3/G4/H1 dừng ở "VHAL Studio failed to become ready".
- F4/F5/F6/F7/G1 kéo thả hoặc click trên cảnh 3D đang ẩn.

## Việc
1. **Tham số URL `?view=3d` / `?view=2d` trong `app.js`:**
   - ép chế độ bàn khi tải trang, **không** ghi vào localStorage;
   - không có tham số thì giữ hành vi U1a (mặc định 2D, nhớ lựa chọn).
2. **Các test cũ cần 3D** (F2, F4, F5, F6, F7, G1, G2, G3, G4, H1 và bất kỳ test nào chờ `__vhalScene3d.ready` hay thao tác 3D):
   - đổi URL điều hướng thành `URL + "?view=3d"`;
   - không đổi logic kiểm tra nào khác.
3. **E2:** chú thích QEMU "chưa có đồng hồ ảo" cho `esp32_arduino` + `lab06_lcd_dht` bị mất trong layout mới (`note` rỗng). Khôi phục chỗ hiển thị chú thích này.
4. **F2 no-WebGL:**
   - với `?view=3d` mà không có WebGL thì phải tự lùi về 2D và hiện banner thông báo như cũ;
   - xem `test_f2_scene3d.py`.
5. Nếu sau bước 2 còn lỗi thật (ví dụ context menu chuột phải trong 3D, ghost khi kéo, popover RTC, Blue Pill `visHasBluepill`), sửa `app.js`/`scene3d.js` cho đúng hành vi cũ. **Không được làm yếu test.**

## Chạy test
- **Tiền cảnh**, TEMP mặc định của Windows (không đổi TEMP).
- Python: `bridge\.venv\Scripts\python.exe`, đặt `PYTHONIOENCODING=utf-8`, `VHAL_CC=C:\msys64\ucrt64\bin\gcc.exe`.
- Đối số: `web-ui\tests\test_X.py . <outdir>`. Riêng `test_f2/f3/f4` thêm `C:\Users\USER\Downloads\Final.zip` làm đối số thứ 3.
- Chạy lại toàn bộ `web-ui/tests` + `coordination/ui_check.py .`. Mỗi lần một test, không chạy song song.

## Báo cáo
`web-ui/REVIEW_U1A_REPORT.md`:
- danh sách đã sửa;
- bảng PASS/FAIL từng file;
- ảnh `.agent_tmp/u1a_*.png` nền sáng và tối.
