# M1 — lỗi UI vòng 1 (Claude chạy 01/12/2026 10:40)

**Đã xanh:**
- `test_m1_boards` 6/7;
- `test_f2_scene3d` 17/17, `test_f7_studio` 25/25, `test_h2_config` 8/8;
- `test_u1b_newbie` 10/10, `test_u1a_layout` 11/11, `test_f4_workbench` 15/15, `test_g1_multiboard` 18/18.

Runtime và bridge M1 cũng đã xanh:
- `check_boards`;
- Renode F401/F407;
- lab F401 9 bài, lab F407 lab01–03;
- `bridge/tests/test_phase_m1.py` 20/20.

## M1-4: Bảng mạch ảo của Discovery không có ô LED nào hiện
Test làm theo thứ tự:
1. `openToolPanel('board')`;
2. tìm `.led-slot:not([hidden])` → **rỗng**.

Phía 3D thì `onboardLeds()` trả đủ 4 LED có màu (LD3/LD4/LD5/LD6). Log: `.agent_tmp/m1ui_test_m1_boards.txt`.

**Cần làm:**
- Tìm đúng nguyên nhân. Ví dụ: bảng mạch ảo ẩn slot khi `wiring.leds` chỉ có 4 phần tử; slot render vào phần tử khác; hoặc panel chưa render xong khi đọc.
- Với Discovery, Bảng mạch ảo phải hiện đúng 4 ô LED, màu theo `leds[].color`.
- Ví dụ `01_blink_leds` chạy native thì các ô sáng lần lượt.
- Nếu lỗi ở test (sai selector, chờ chưa đủ), sửa test và ghi rõ lý do.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Không phá test khác.
- Ghi mục "Vòng 1" vào `web-ui/REVIEW_M1_REPORT.md`.
