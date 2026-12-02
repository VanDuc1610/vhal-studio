# G4b — bridge

## Phạm vi

Đã triển khai phần bridge của mục 28.4. Chỉ sửa/thêm file trong `bridge/`; không sửa runtime, UI, spec hoặc coordination. Không cài thư viện và không gọi Python theo chỉ dẫn trong `.agent_tmp/prompt_codex_g4b.md`.

## Thay đổi

- `network.py`: quản lý Wi-Fi ảo theo cấu hình chuẩn hóa từ `project.system(files)["wifi"]`, cả dự án nhiều node và một board/code trực tiếp. IP theo thứ tự node, ưu tiên `nodes[].ip` runtime trả; fallback bắt đầu `.11`. Mật khẩu đối chiếu digest FNV-1a 32-bit, không đưa mật khẩu vào trạng thái UI. AP mặc định nhận mọi SSID; sai SSID → `no_ssid`/201, sai mật khẩu → `wrong_pass`/15.
- TCP nội bộ: listen/connect/accept (ID bridge từ 1000), thứ tự byte, refused khi không có listener, timeout 3 giây khi node đích chưa vào mạng/đã dừng, closed khi đóng đầu kia hoặc dừng node. Tác vụ connect chạy nền để firmware vẫn có thể đóng socket trong lúc chờ.
- UDP nội bộ: bind, unicast, broadcast `.255` không phản hồi về node gửi; nhận kèm IP/cổng nguồn. Bind/listen chỉ tồn tại trong mạng ảo.
- DNS: `<node>.local`, broker/gateway `.1`, `host.local` ánh xạ loopback. Tên `.local` không tồn tại trả `dns_fail` mà không hỏi DNS thật.
- TCP/UDP thật dùng asyncio, kiểm tra quyền trước khi gọi DNS/mở socket, giới hạn 16 socket ra ngoài/node (tính cả TCP đang kết nối). `internet` thuộc AP cho phép ra ngoài; `allow_host` chỉ cho host.local/loopback. TCP chỉ kết nối ra; UDP dùng cổng tạm để nhận hồi đáp. Không tạo TCP listener trên máy thật.
- `mqtt.py`: broker MQTT 3.1.1 trên TCP ảo `.1:1883`, ghép/tách packet qua nhiều lần `net_send`, CONNECT/CONNACK, QoS 0/1, PUBACK hai chiều, SUBSCRIBE/SUBACK với `+`/`#`, UNSUBSCRIBE/UNSUBACK, PING, DISCONNECT, retain/xóa retain, will, keep-alive ×1,5 và đá client ID trùng. Có kiểm tra packet lỗi và giới hạn packet 1 MiB. Không hỗ trợ QoS 2, TLS hay lưu phiên bền vững qua lần ngắt kết nối.
- `server.py`: nối vòng đời router vào run/stop/đổi dự án/shutdown, trạng thái ban đầu qua WS, nhận UI `mqtt_publish` kể cả khi chưa chạy firmware. Tin firmware mạng được xử lý nội bộ; không phát raw packet lên browser.
- `runner.py`: kiểm tra riêng các reply tin cậy `wifi_state`, `net_event`, `net_accept`, `net_recv` trong `send_link`. Browser tiếp tục dùng allowlist cũ và không gửi được `wifi_cfg`/`wifi_state`/`net_*`.
- `clients.py`: coi `net_status` là tin trạng thái cần giữ. Router gom `net_status` tối đa 2 lần/giây, `mqtt_log` tối đa 10 lần/giây; log MQTT có hàng đợi giới hạn 1000 mục và UI publish mang client `ui`.
- 409 cho `wifi: true` hoặc `radio: true` ở cả run/grade, cả files/code. Cập nhật thông báo chung theo 28.4 thành “Wi-Fi/ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh”; export cũ của radio vẫn giữ để tương thích test/integration.

## Test đã viết

`tests/test_phase_g4b.py` dùng firmware Python giả qua pipe thật của Runner và byte MQTT thật. Bao phủ:

1. Wi-Fi mặc định, IP, gateway/DNS, reconnect, AP đúng/sai SSID/mật khẩu.
2. TCP echo 10 KiB hai chiều đúng thứ tự, accepted ID, refused, timeout 3 s, close thủ công và stop node, DNS lỗi.
3. UDP unicast/broadcast, metadata nguồn, trùng cổng bind.
4. MQTT hai client, QoS 1/PUBACK, retain cho subscriber muộn, UI publish tới subscriber, will khi ID trùng/stop node/keep-alive hết hạn, DISCONNECT không phát will, UNSUBSCRIBE/PING, xóa retain, wildcard và packet remaining-length lỗi.
5. Giới hạn tốc độ status/log, client `ui` trong log.
6. TCP và UDP bị chặn mặc định; TCP/UDP echo tới server cục bộ do test tạo, cả `allow_host` và AP `internet`, giới hạn 16 kết nối và giải phóng slot.
7. Browser allowlist và WS publish, 409 cả run/grade với code/files.
8. Test runtime thật có `skipif` với lý do `runtime G4b chưa có`; khi ví dụ và mã socket xuất hiện sẽ chạy ví dụ, chờ broker có client và subscription.

## Trạng thái kiểm chứng

Đã rà mã nguồn thủ công: luồng event, schema reply, hash mật khẩu, đóng/cancel socket và task, giữ thứ tự dữ liệu, kiểm tra quyền egress và nhịp phát UI. **Chưa chạy Python, pytest, kiểm tra cú pháp bằng Python hay nghiệm thu runtime/UI** vì prompt yêu cầu không thử chạy Python trong sandbox này. Không khẳng định test đã qua.

Claude cần chạy từ gốc dự án:

```text
pytest bridge/tests/test_phase_g4b.py
pytest bridge/tests
```

Kết quả G4a 10/10 và H1 8/8 là kết quả lượt trước do brief cung cấp, không phải kết quả chạy lại của lượt này. Phần runtime/UI đang do Claude/Gemini thực hiện song song; cần xác nhận tích hợp với chúng sau khi có kết quả test.
