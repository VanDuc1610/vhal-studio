# Brief G4b — Codex (`bridge/`)

G4b thêm **mạng Wi-Fi ảo**: ESP32 vào AP ảo, nhận IP, mở TCP/UDP với board khác / máy tính / Internet (khi được bật), và dùng **MQTT broker có sẵn trong bridge**. Hợp đồng ở **PROJECT_SPEC mục 28**; phần của bạn là **28.4**. Chỉ sửa `bridge/`. Giữ nguyên mọi hành vi G1–G4a, H1 và test cũ.

Phần runtime (Claude, 28.2–28.3) làm song song:
- `system()["wifi"]` (cấu hình AP đã chuẩn hóa), `nodes[i].ip`, `nodes[i].wifi`;
- firmware phát `wifi_cfg` / `net_*`, nhận `wifi_state` / `net_event` / `net_accept` / `net_recv`.

Trong lúc chờ, test bằng **firmware giả** đúng các tin ở 28.3. Test với runtime thật để `skipif "runtime G4b chưa có"`.

**Cập nhật 2026-11-28 (Claude):**
- Runtime G4b đã có: ví dụ `c-runtime/examples_multi/06_wifi_mqtt`, `system()["wifi"]`, `nodes[i].ip` / `.wifi`.
- Claude đã chạy `test_phase_g4b.py`: 9/9 qua, kể cả ca native với firmware thật.
- Claude đã sửa `NetworkRouter.ephemeral()` trong `bridge/network.py`: công thức cũ `% 15000 + 50000` chỉ quay vòng 3 cổng, làm treo vòng `while True` khi một node mở hơn 3 kết nối.

## Việc
1. **Wi-Fi ảo:**
   - `wifi_cfg` → so cấu hình AP → `wifi_state` (`connected` + IP theo 28.2, hoặc `no_ssid` / `wrong_pass` với `reason` 201/15);
   - không có cấu hình thì nhận mọi SSID;
   - node dừng → rời mạng, đóng socket của nó, đầu kia nhận `closed`.
2. **TCP giữa node:**
   - listen / connect / accept, chuyển dữ liệu theo thứ tự;
   - `refused` khi không ai nghe; `timeout` 3 s khi node đích dừng;
   - `closed` khi một đầu đóng.
3. **UDP:**
   - bind / sendto / recv kèm ip:port nguồn;
   - broadcast `192.168.4.255` tới mọi node bind cổng đó (trừ người gửi).
4. **DNS ảo:** `<node>.local`, `broker.local`, `gateway.local` → IP theo 28.2; `host.local` → máy tính (chỉ khi được phép).
5. **MQTT broker 3.1.1** ở `192.168.4.1:1883` trên dòng TCP ảo, viết trong `bridge/` (không thêm thư viện ngoài):
   - CONNECT / CONNACK, PUBLISH QoS 0/1 + PUBACK, SUBSCRIBE / SUBACK với wildcard `+` / `#`, UNSUBSCRIBE, PINGREQ / PINGRESP, DISCONNECT;
   - retain, will, keep-alive ×1,5;
   - client id trùng thì đá client cũ.
6. **Ra ngoài** (`internet: true` hoặc `allow_host`):
   - TCP/UDP thật qua asyncio, tối đa 16 kết nối/node;
   - không được phép → `net_event blocked` đúng câu 28.4;
   - không mở cổng nghe trên máy thật.
7. **`net_status`** (≤ 2 lần/giây) và **`mqtt_log`** (≤ 10 lần/giây). Nhận `mqtt_publish` từ UI và phát như client `ui`.
8. **409** cho node `wifi: true` hoặc `radio: true` + Firmware thật (câu 28.4). Thêm `wifi_state` / `net_*` vào danh sách browser không được gửi.

## Test
`bridge/tests/test_phase_g4b.py` (firmware giả), tối thiểu:
- vào Wi-Fi: mặc định OK + đúng IP; AP sai SSID / sai mật khẩu;
- TCP node ↔ node: echo 10 KB đúng thứ tự; refused; timeout; closed;
- UDP unicast + broadcast;
- MQTT: 2 client giả nói MQTT thật (tự đóng gói byte), sub `lab/#` nhận pub `lab/temp`, QoS 1 có PUBACK, retain cho client sub sau, will khi client mất kết nối, client id trùng;
- `mqtt_publish` từ UI tới subscriber;
- Internet:
  - bị chặn mặc định;
  - khi bật: kết nối tới một server TCP cục bộ do test mở (không phụ thuộc mạng ngoài);
- 409.

**Hồi quy:** `pytest bridge/tests` toàn bộ.

**Lưu ý môi trường:** sandbox của bạn không chạy được Python của venv; viết cẩn thận, Claude sẽ chạy test và gửi lại lỗi.

## Báo cáo
`bridge/REVIEW_G4B_REPORT.md`.
