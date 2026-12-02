# P3 — lỗi UI vòng 1 (Claude chạy 01/12/2026 03:30)

**Đã xanh:**
- `test_f2_scene3d` 17/17, `test_f5_parts` 12/12, `test_f6_parts` 7/7 (đã sửa được phần thiếu 2 part mới);
- `test_p2c_expanders` 6/6, `test_p1_parts` 8/8.

**`test_p3_onewire_neopixel` 3/6.** Log đầy đủ: `.agent_tmp/p3ui_test_p3_onewire_neopixel.txt`.

## P3-1: Inspector không mở khi click thẻ 2D
Thêm ds18b20 + ws2812 từ thư viện thì đã có trong scene (`p9gf2` ds18b20 slot onewire, `pxlxh` ws2812). Nhưng `select_part_2d_mouse` click `.wb2d-part[data-inst-id=...]` rồi chờ `#studio-right-drawer` hiện thì hết giờ.

Có thể thẻ 2D của part mới không bắt click chọn, hoặc bị phần tử khác che (ô `.ws2812-pixel`, thanh trượt trong thẻ?). Click thẻ 2D của part mới phải chọn part và mở Inspector như mọi part khác.

## P3-3: kéo thanh nhiệt độ DS18B20 không gửi tin WS nào
`p.ws_sent` rỗng hoàn toàn sau khi kéo `input[data-env-field="temp"][data-sensor-id="1"]` bằng chuột thật.

Kiểm lại:
- listener `input`/`change` có gắn vào thanh trượt đang hiển thị không (có thể đang gắn vào bản render cũ);
- throttle có chạy không;
- tin có đúng `{type:"ds18b20", id, temp}` (m°C nguyên) không.

Bridge (Codex) đã nhận tin này, cả khi firmware chưa chạy: lưu cache và broadcast `input_state`.

## P3-6: lỗi ở fixture của test, không phải ở UI
UI luôn ghi `"serial": "USART2"`; khóa này có từ trước P3, dự án lưu bởi UI v7 đều có. Fixture "v7" trong test thiếu khóa đó nên so byte không khớp.

Sửa fixture: thêm `"serial": "USART2"` vào `v7_vhal_doc`. Mục tiêu vẫn giữ: mở rồi lưu lại thì giống từng byte, không thêm `onewire`/`ws2812`.

## Quy tắc như cũ
- Chỉ sửa `web-ui/`, không chạy test UI.
- Không phá test khác.
- Ghi thêm mục "Vòng 1" vào `web-ui/REVIEW_P3_REPORT.md`.
