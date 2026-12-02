# 06_wifi_mqtt — Wi-Fi + MQTT + TCP + UDP (G4b)

- AP ảo `PhongLab` (mật khẩu `12345678`, kênh 6), khai báo trong `system.json → wifi`.
- **sensor**: DHT22 → publish `lab/temp` mỗi 2 s tới broker có sẵn `broker.local:1883`.
- **fan**: subscribe `lab/temp` (bật relay khi > 30 °C) và `lab/fan/cmd` (`ON`/`OFF`/`AUTO`); nhận UDP cổng 4210.
- **display**: LCD hiện nhiệt độ và trạng thái quạt; web server cổng 80; broadcast UDP `hello` mỗi 5 s.

Thử: kéo DHT lên 35 °C → quạt bật. Ở tab Mạng, publish `lab/fan/cmd` = `OFF` → quạt tắt.
