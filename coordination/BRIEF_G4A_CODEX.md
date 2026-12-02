# Brief G4a — Codex (`bridge/`)

G4a thêm **ESP-NOW giữa các ESP32** trong một dự án nhiều board. Không cần dây; mỗi node ESP32 có MAC riêng, gửi unicast/broadcast. Hợp đồng ở **PROJECT_SPEC mục 27**, đọc hết 27.1–27.6; phần của bạn là **27.4**. Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi G1–G3, H1 và test cũ.

Phần runtime (Claude, 27.2–27.3) làm song song:
- `system().nodes[i].mac`, `system().nodes[i].radio`, env `VHAL_WIFI_MAC`;
- firmware phát `espnow_cfg` / `espnow_tx`, nhận `espnow_sent` / `espnow_rx`.

Trong lúc chờ, test bằng **firmware giả**: một script Python nhỏ đóng vai firmware, phát đúng các tin ở 27.2 — giống cách bạn làm đầu G2/G3. Test với firmware thật để `skipif "runtime G4a chưa có"`. Claude sẽ ghi "Cập nhật: runtime G4a đã xong" vào brief này khi xong.

**Cập nhật 2026-11-28: runtime G4a đã xong.** Firmware thật `c-runtime/examples_multi/05_espnow/` (hub, remote, sensor) chạy được; `check_project` có `t_g4a` + `t_g4a_native` (15/15).
- Claude đã chạy `bridge/tests/test_phase_g4a.py`: 10/10 qua.
- Ca native ban đầu fail vì `receive_until` chỉ đọc 50 tin WS; Claude đã đổi sang vòng đọc tới 1000 tin.

## Việc
1. **Mạng ESP-NOW ảo** (27.4):
   - giữ `espnow_cfg` mới nhất theo node;
   - node dừng thì rời mạng.
2. **Định tuyến `espnow_tx`:**
   - broadcast → mọi trạm khác cùng kênh, `on`, đang chạy (gói `enc` không broadcast được);
   - unicast → đúng một trạm có MAC đích + cùng kênh + đúng luật mã hóa;
   - luôn trả `espnow_sent {id, ok}` cho người gửi trong ≤ 5 ms;
   - giữ thứ tự gói theo người gửi.
3. **`last_fail`** với câu rõ nguyên nhân như 27.4: board dừng / lệch kênh (nêu cả hai kênh) / lệch LMK hoặc PMK / không có MAC.
4. **`radio_status`** ≤ 5 lần/giây; snapshot gửi cho WebSocket mới kết nối.
5. **`bus_log`** bus `espnow`, dùng chung bộ giới hạn của G3.
6. **409:** node `radio: true` + `engine: emulator` → đúng câu 27.4.
7. Browser không được gửi `espnow_rx` / `espnow_sent` (allowlist như G2/G3).
8. Đổi dự án hoặc Run lại: xóa trạng thái của node đó.

## Test
`bridge/tests/test_phase_g4a.py`, tối thiểu (firmware giả):
- unicast OK, nội dung đúng;
- unicast tới node dừng / khác kênh / sai MAC → `ok:false` + đúng câu `last_fail`;
- broadcast tới 2 node, không về lại người gửi;
- mã hóa: cùng LMK + PMK → nhận; lệch LMK → không nhận, FAIL;
- thứ tự 100 gói giữ nguyên;
- độ trễ `espnow_sent` < 10 ms (đo, ghi vào báo cáo);
- `bus_log` espnow có đủ trường; 409 với `radio: true`;
- runtime thật (khi có): `c-runtime/examples_multi/05_espnow`.

**Hồi quy:** `pytest bridge/tests` toàn bộ (G2/G3/H1 phải xanh nguyên).

**Lưu ý môi trường:**
- Sandbox của bạn trên máy này không chạy được `bridge\.venv\Scripts\python.exe` (Access denied, mã 101).
- Viết code + test cẩn thận, tự rà cú pháp. Claude sẽ chạy test thay bạn và gửi lại lỗi nếu có.
- Không tốn thời gian thử lại launcher.

## Báo cáo
`bridge/REVIEW_G4A_REPORT.md`, gồm:
- file đã đổi;
- test đã viết;
- điểm lệch so với spec;
- những gì chưa tự kiểm được.
