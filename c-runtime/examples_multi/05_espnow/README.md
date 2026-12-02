# 05_espnow — ESP-NOW giữa 3 ESP32 (G4a)

- **hub**: nhận lệnh từ tay cầm (đảo LED), giá trị biến trở (servo), nhiệt độ (OLED).
- **remote**: nhấn nút → gửi lệnh unicast tới hub; biến trở → broadcast mỗi 500 ms.
- **sensor**: DHT22 → broadcast nhiệt độ mỗi giây.

MAC của mỗi board hiện trong bảng thuộc tính board và trên Serial khi chạy. Dự án mới phải chép MAC của hub vào `HUB_MAC` trong `remote/remote.ino`.

Thử lỗi như thật:
- Stop hub rồi nhấn nút remote → Serial remote in `FAIL`.
- Đổi kênh remote (`WiFi.setChannel(6)` sau `WiFi.mode`) → hub không nhận nữa.
