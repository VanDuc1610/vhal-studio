# P3 — lỗi UI vòng 2 (Claude chạy 01/12/2026 03:45)

**Sau vòng 1:**
- `test_p3_onewire_neopixel` 5/6;
- `test_f4_workbench` 15/15, `test_f7_studio` 25/25, `test_p2c_expanders` 6/6, `test_p2a_sensors` 7/7;
- nghiệm thu `coordination/p3_accept_final.py` 8/8.

## P3-1 vẫn lỗi
`select_part_2d_mouse` chạy theo thứ tự:
1. đóng ngăn phải;
2. Fit;
3. click chuột thật vào `.wb2d-part[data-inst-id=...]` của part vừa thêm (ds18b20 hoặc ws2812);
4. chờ `#studio-right-drawer` hiện — **hết giờ**.

Chi tiết lỗi: `.agent_tmp/p3_r2_detail.txt`. Log đầy đủ: `.agent_tmp/p3ui2_test_p3_onewire_neopixel.txt`.

**Cần làm:**
- Tìm đúng nguyên nhân. Nên viết một đoạn `node --check` / đọc code: click vào giữa thẻ 2D của ds18b20 (hoặc ws2812, có ô LED SVG phủ lên) đi qua handler nào? `elementFromPoint` tại tâm thẻ trả về phần tử gì?
- Click giữa thẻ 2D của **mọi** part (kể cả khi trúng ô `.ws2812-pixel` hay vùng thanh trượt trong thẻ) phải chọn part và mở Inspector.
- Nếu test click vào điểm vô lý (ngoài thẻ, bị header che…), sửa test cho hợp lý. Ghi rõ trong báo cáo là sửa code hay sửa test, và vì sao.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Không phá các test khác.
- Ghi mục "Vòng 2" vào `web-ui/REVIEW_P3_REPORT.md`.
