# Brief E2 — Codex (`bridge/`)

Giai đoạn E2: Claude thêm DHT + HC-SR04 vào Renode (runtime). Bridge **không** phải đổi gì cho phần đó: khi `api.engines()` của Renode có `dht`, `hcsr04`, luật `requires` hiện có tự cho chấm `lab06_lcd_dht` trên Renode.

Việc của bạn là hai việc phụ, nhỏ. Chỉ sửa `bridge/`.

## 1. Lập plan một lần, không chặn event loop
Hiện tại `/api/run` và `/api/grade` gọi `prepare()` (tức `project.plan`) **đồng bộ trên event loop**, rồi `compile_code` lập plan **lần nữa**. Claude đo: sketch `esp32_arduino/05_thu_vien_lcd_dht_servo.ino` mất 30–80 ms mỗi lần lập plan. Dự án 300 file sẽ lâu hơn; trong lúc đó WebSocket của mọi client bị đứng.
- Chạy bước kiểm/lập plan trong `asyncio.to_thread`.
- Đường native: truyền plan đã lập vào `compile_code`, không lập lại. Đường emulator: `api.build` của runtime tự lập plan, giữ nguyên.
- Thông điệp lỗi giữ y như cũ (test hiện có không được đổi kỳ vọng).
- Test mới: trong lúc `prepare` đang chạy (giả lập chậm 1 s bằng monkeypatch), một request khác (`GET /api/boards`) vẫn trả về dưới 200 ms.

## 2. Test chấm lab06 trên Renode (tự bật khi runtime xong)
- Thêm test chấm lời giải `labs/lab06_lcd_dht/solutions/nucleo.c` trên `nucleo_f446re`, `engine: emulator`.
- `skipif`: `api.engines()["nucleo_f446re"]["features"]` chưa có `dht` (lý do skip ghi rõ "Renode chưa có dht (E2)"). Hiện tại test sẽ skip; Claude xong E2 thì tự chạy.
- Kỳ vọng: 10/10, và từng test `passed` khớp kết quả chấm native cùng file (như cách đã đối chiếu lab05).
- Ghi thời gian chấm vào output (`-s`) để Claude theo dõi.

## Báo cáo
Ghi vào `bridge/REVIEW_E2_REPORT.md`: file đổi, lệnh test + kết quả thật, thời gian lập plan trước/sau. Log để ở TEMP, không để trong `bridge/`.
