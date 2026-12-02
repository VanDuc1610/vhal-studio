# Brief G4a + G4b — Gemini (`web-ui/`)

G4 thêm giao tiếp **không dây** giữa các ESP32:
- **G4a — ESP-NOW** (PROJECT_SPEC mục 27): mỗi ESP32 có MAC riêng, gửi unicast/broadcast, gửi lỗi thì báo FAIL như chip.
- **G4b — Wi-Fi ảo + TCP/UDP + MQTT** (PROJECT_SPEC mục 28): ESP32 vào AP ảo, nhận IP 192.168.4.11+, mở TCP/UDP, dùng broker MQTT có sẵn trong bridge ở `broker.local:1883`.

Phần của bạn là **27.5** và **28.5**. Đọc hết mục 27 và 28. Chỉ sửa `web-ui/`. Giữ nguyên mọi hành vi F1–F7, G1–G3, H1 và test cũ.

**Runtime và bridge đã xong và đã kiểm bằng firmware thật** (không cần dữ liệu giả):
- `/api/project/system`:
  - `nodes[i].mac` (ESP32), `nodes[i].radio` (code dùng ESP-NOW), `nodes[i].ip`, `nodes[i].wifi` (code dùng Wi-Fi);
  - `radio: {nodes: [{node, mac, uses_espnow}]}`;
  - `wifi: {default, aps: [{ssid, password, channel, internet}], allow_host}`;
  - cảnh báo MAC sai / SSID lạ / HTTPS nằm trong `warnings`.
- WS từ bridge:
  - `radio_status {nodes: [{node, mac, on, channel, peers, tx, rx, fail, last_fail}]}`;
  - `bus_log` với `bus: "espnow"` (mục `{t, from, dst, to: [nodes], hex, enc, ok}`);
  - `net_status {nodes: [{node, state, ssid, ip, rssi, socks: [{sock, proto, local, remote, state, tx, rx}]}]}`;
  - `mqtt_log {items: [{t, client, node, dir, topic, payload, qos, retain}]}`.
- WS từ UI: `{"type": "mqtt_publish", "topic", "payload", "retain"}` → broker phát như client `ui`.
- 409 khi node dùng ESP-NOW / Wi-Fi mà chọn Firmware thật.
- Ví dụ để thử:
  - `c-runtime/examples_multi/05_espnow/` (hub, remote, sensor);
  - `c-runtime/examples_multi/06_wifi_mqtt/` (sensor, fan, display; AP `PhongLab`).

## Việc
1. **Bảng thuộc tính board ESP32:**
   - dòng "MAC (Wi-Fi STA)" + nút chép MAC, có hai dạng:
     - dạng code `{0x24, 0x0A, 0xC4, 0x65, 0xAC, 0xF0}`;
     - dạng chuỗi `24:0A:C4:65:AC:F0`;
   - khi chạy:
     - ESP-NOW: kênh, số peer, gửi/nhận/lỗi, `last_fail`;
     - Wi-Fi: trạng thái (Chưa vào / Đang vào / Đã vào `PhongLab` · `192.168.4.11` / Sai mật khẩu / Không thấy AP), IP, số socket.
2. **Trên cảnh 3D/2D:**
   - biểu tượng sóng nhỏ trên board đang bật ESP-NOW;
   - biểu tượng Wi-Fi trên board đã vào mạng, màu theo trạng thái;
   - khi có gói ESP-NOW: đường nét đứt mờ nháy từ board gửi tới board nhận (≤ 5 lần/giây, chỉ trang trí).
3. **Tab Bus:**
   - chọn được bus `espnow`;
   - cột từ → tới (node + MAC), dữ liệu hex + ASCII, OK/FAIL;
   - lọc theo node.
4. **Cấu hình mạng** (menu Dự án → "Mạng Wi-Fi"):
   - bảng AP: SSID, mật khẩu, kênh, ô "Cho ra Internet";
   - không có AP nào → dòng "Nhận mọi SSID (mặc định)";
   - ghi vào `system.json → wifi` (dự án một board: `vhal.json → wifi`), một lệnh Undo;
   - lỗi cấu hình (mật khẩu 3 ký tự…) lấy nguyên từ `system().errors`.
5. **Tab "Mạng"** (dock, cạnh Bus / Nguồn):
   - danh sách board + trạng thái Wi-Fi + IP;
   - danh sách kết nối TCP/UDP (từ → tới, trạng thái, byte) từ `net_status`;
   - khung MQTT:
     - luồng tin theo thời gian (topic, payload, client/node), lọc topic;
     - ô publish (topic + payload + retain) → gửi `mqtt_publish`.
6. Lỗi và cảnh báo lấy nguyên từ runtime/bridge, UI không tự suy luận.
7. **Hook:**
   - `__vhalRadio.status(node)`;
   - `__vhalNet.status(node)`, `__vhalNet.mqtt()` (mảng tin), `__vhalNet.publish(topic, payload, retain)`;
   - `__vhalScene3d.screenPos({node, radio: true})`, `screenPos({node, wifi: true})`.

## Test
Viết `web-ui/tests/test_g4_wireless.py` bằng chuột/phím thật qua CDP, giống `web-ui/tests/test_h1_power.py`, gồm:
- **G4a:**
  - mở ví dụ 05 từ menu; bảng thuộc tính hub hiện MAC đúng `system().nodes[i].mac`; nút chép ra đúng hai dạng;
  - Run → nhấn nút remote (click 3D) → tab Bus `espnow` có gói OK; LED hub đổi;
  - Stop hub → nhấn nút remote → `last_fail` có "đang dừng" trong bảng thuộc tính remote.
- **G4b:**
  - mở ví dụ 06; Run → cả 3 board "Đã vào PhongLab" + IP .11/.12/.13;
  - tab Mạng có tin MQTT `lab/temp`;
  - kéo DHT sensor lên 35 °C → relay quạt đóng;
  - publish `lab/fan/cmd` = `OFF` từ ô publish → relay mở;
  - đổi mật khẩu AP trong cấu hình mạng → board báo sai mật khẩu.
- zip → tải lại giữ `system.json → wifi`.

**Hồi quy:** `web-ui/tests/test_h1_power.py`, `web-ui/tests/test_g3_bus.py`, `coordination/ui_check.py` (chỉ chạy, không sửa).

**Lưu ý môi trường (rút từ lần trước):**
- **Chạy test ở foreground**, chờ xong. Ở chế độ CLI `-p`, test nền bị giết khi agent chính rảnh.
- `TMP`/`TEMP` phải là đường dẫn ASCII: dùng dạng 8.3 của `.agent_tmp\gemini`, như bạn đã làm.
- Build ESP32 lần đầu có thể chạm giới hạn 45 s của bridge. Nếu gặp, chạy lại; ghi vào báo cáo nếu lặp lại.
- Bảng thuộc tính mở bên phải có thể che chân/board cần click.
- Khóa `.agent_tmp/TEST_LOCK` trước khi chạy test, xóa khi xong.

## Báo cáo
`web-ui/REVIEW_G4_REPORT.md`, gồm:
- file đã đổi;
- lệnh test + kết quả thật;
- ảnh tab Mạng và bảng thuộc tính MAC;
- điểm lệch so với spec.
