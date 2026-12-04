# P4.0 — lỗi UI vòng R2 (Gemini)

Claude đã chạy sau vòng R1:
- `coordination/p4_0_accept_final.py`: **9/9 đạt**, kể cả k7 (giữ phím với runtime thật).
- `web-ui/tests/test_g3_bus.py`: lần 1 được 26/27, lần 2 được 27/27. Ca trượt ở lần 1 xem mục "Lỗi 2".
- `web-ui/tests/test_p4_0_spi.py`: **6/7**. Ca P4-7 (do bạn viết) trượt.

## Lỗi 1 — P4-7: thanh CH1 dừng ở 560 thay vì 600

Thông báo test:
`Expected CH1=600 after 60x ArrowRight, got: {'value': 560, 'sv': {... 'ch1': 560 ...}}`

**Nghi nguyên nhân:** khóa `_mcp3008PendingAck` mở khi nhận `input_state` có giá trị bằng tin **đã gửi gần nhất**. Nhưng lúc đó người dùng có thể vẫn đang bấm phím, hoặc tin cuối (600) chưa gửi vì đang chờ giới hạn 100 ms. Khi đó tiếng vọng của một giá trị trung gian (560) mở khóa sớm, rồi một `input_state` cũ kéo thanh trượt lùi về.

**Hướng sửa:**
- Chỉ mở khóa khi đã hết thao tác: không còn phím điều hướng đang giữ, không còn tin chờ gửi, **và** giá trị echo bằng giá trị hiện tại của thanh trượt (không phải giá trị đã gửi trung gian).
- Trong lúc khóa, bỏ qua mọi `input_state` cho kênh đó.
- Giữ nguyên test P4-7, không nới tiêu chí.

## Lỗi 2 — G3-2 Tạm dừng Tab Bus chập chờn (1/2 lần trượt)

Thông báo test:
`[FAIL] G3-2: I2C wrong addr -> NACK + filter + Pause + Clear -- ed=True, nack=True, paused=154/163, afterClear=9`

Ngay sau khi bấm Tạm dừng có 154 dòng, 0,5 s sau lại có 163 dòng. Nghĩa là bảng vẫn được vẽ lại khi đang tạm dừng.
- Lỗi này mới xuất hiện sau khi R1 đổi cách vẽ Tab Bus: `scheduleBusLogRender`, rAF/timer, `MAX_BUS_RENDER_ROWS`.
- Kiểm mọi đường vẽ lại khi `busPaused`: callback timer/rAF đã hẹn **trước** lúc bấm Tạm dừng, ô lọc địa chỉ, và các chỗ gọi `renderBusLog({force:true})` / `syncBusControlsOptions`. Khi đang tạm dừng, chỉ thao tác của người dùng trên bộ lọc/bộ chọn mới được vẽ lại.

## Kiểm
- Chỉ `node --check`; Claude chạy test.
- Ghi kết quả vào cuối `web-ui/REVIEW_P4_0_REPORT.md`, mục Vòng R2.
