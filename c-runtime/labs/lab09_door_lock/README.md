# Lab 09 — Khóa cửa mật mã

Làm khóa cửa điện tử:
- nhập mã trên **bàn phím 4×4**, kết thúc bằng `#`;
- đúng mã thì **động cơ bước 28BYJ-48** kéo chốt mở 90°, giữ một lúc rồi tự đóng;
- sai mã thì 8 LED qua **74HC595** nháy báo; sai 3 lần liền thì khóa bàn phím 10 giây;
- **encoder** chỉnh thời gian giữ cửa mở.

Board: NUCLEO-F446RE, NUCLEO-F411RE (cùng một code).

## Đấu dây (lab tự gắn sẵn)
| Linh kiện | Chân |
| :--- | :--- |
| Bàn phím 4×4: hàng R1..R4 (ra) | PB0, PB1, PB2, PB10 |
| Bàn phím 4×4: cột C1..C4 (vào, kéo lên) | PC0, PC1, PC2, PC3 |
| ULN2003 IN1..IN4 (28BYJ-48) | PB12, PB13, PB14, PB15 |
| 74HC595 DS / SHCP / STCP | PA7 / PA6 / PC4 |
| Encoder CLK (EXTI0, cạnh xuống) / DT | PA0 / PA1 |
| Log | USART2 (Serial Monitor) |

Bố cục phím:
```
1 2 3 A
4 5 6 B
7 8 9 C
* 0 # D
```

## Yêu cầu
1. **Quét bàn phím**: lần lượt kéo từng hàng xuống 0 (các hàng khác giữ 1); cột nào đọc 0 thì phím ở giao hàng–cột đó đang được nhấn. Mỗi lần nhấn chỉ tính một phím.
2. Phím số ghi vào mã đang nhập (tối đa 4 số); `*` xóa mã đang nhập; `#` kiểm tra mã.
3. Mã đúng là `1234`:
   - in `OPEN`, quay chốt **+1024 nửa bước** (90°), in `OPENED`;
   - chờ **T giây**, in `CLOSE`, quay **−1024 nửa bước** về chỗ cũ, in `CLOSED`.
4. Mã sai: in `SAI n` (n = số lần sai liên tiếp), cho 8 LED nháy 3 lần (`0xFF` 200 ms, `0x00` 200 ms).
5. Sai 3 lần liền: in `KHOA 10s`, 8 LED sáng hết, bỏ qua mọi phím trong 10 giây, rồi tắt LED, in `MO KHOA`. Mở đúng mã thì đếm lại từ 0.
6. **Encoder**: mỗi nấc thuận tăng T, ngược giảm T, T trong 1..9 (mặc định 3). Mỗi khi T đổi thì in `T=<giá trị>` (lúc khởi động in `T=3`).

Gợi ý:
- động cơ bước dùng half-step 8 pha `0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9` (bit 0 = IN1), mỗi pha cách nhau 2 ms; quay xong thì tắt cả 4 cuộn;
- 74HC595: đẩy 8 bit (bit 7 trước) ra DS, mỗi bit một xung SHCP; xong thì một xung STCP để chốt;
- encoder: trong ngắt cạnh xuống của CLK, DT còn 1 nghĩa là quay thuận.

## Chấm điểm (10 đ)
| Test | Điểm |
| :--- | :---: |
| Đúng mã thì mở cửa rồi tự đóng | 3 |
| Sai mật mã thì không mở, nháy 8 LED | 2 |
| Sai 3 lần thì khóa 10 giây | 2 |
| Encoder chỉnh thời gian mở | 2 |
| Phím * xóa mã đang nhập | 1 |
