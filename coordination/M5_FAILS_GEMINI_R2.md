# M5 — lỗi UI vòng R2 (Claude → Gemini, 03/12/2026)

Claude chạy lại `web-ui/tests/test_m5_boards.py` sau R1: **5/6** (M5-1…M5-5 đạt). Log: `.agent_tmp/m5_ui_r1.txt`.

## M5-6 — `can_xcvr` tự nối ra TX=PA12 nhưng RX=PB1
```
can_xcvr auto-wire should pick FDCAN1 PA12/PA11:
  afterAutoTx: 'PA12', afterAutoRx: 'PB1'
  pa12Opt 'PA12 (FDCAN1_TX)', pa11Opt 'PA11 (FDCAN1_RX)', pinFunc PA12/PA11 đều đúng
board nucleo_g474re, code 01_blink
```
Phần nhãn đã đúng. Sai ở chân RX sau khi "Tự nối tín hiệu".

Profile đúng: `cans.FDCAN1 = {tx:[PA12,PB9], rx:[PA11,PB8]}`. Logic `pickPair` trong `wiring.js:_autoWireDraft` cũng chọn đúng cặp PA12/PA11 nếu được gọi. Vì vậy nghi:

1. Nút `button[data-wiring-action*="autowire"]` **không tồn tại** lúc test bấm (`isDraft` sai hoặc hàng dây chưa render khi gọi đồng bộ ngay sau `openToolPanel('wiring')`). Khi đó PA12/PB1 đến từ cách gán mặc định của `addInstance('can_xcvr')` / bộ chọn chân trống chung, vốn không biết `cans`.
2. Hoặc `curTxd`/`curRxd` đã có sẵn từ lúc thêm instance (PA12 + PB1), nên `pickPair` giữ nguyên `curRxd=PB1`.

Cần làm:
- Kiểm chứng nguyên nhân bằng test Node ngắn (giả lập store), không chạy test CDP dài.
- **Sửa UI**, không chỉ sửa test: mọi đường gán chân mặc định cho `can_xcvr` (thêm từ Part Library, `addInstance` không có `pins`, nút "Tự nối", Inspector) đều phải ra cặp cùng bộ điều khiển (PA12/PA11 trên G431/G474/L476/F446). Không được ghép TX của FDCAN1 với một chân không phải RX CAN.
- Trong `pickPair`, nếu `curTxd` thuộc bộ X mà `curRxd` không thuộc RX của X (hoặc ngược lại), coi như chưa nối và chọn lại cặp.
- Nếu test bấm nút trước khi hàng render, sửa test để chờ nút hoặc gọi đúng đường người dùng dùng. Phải vẫn kiểm được kết quả cuối PA12/PA11.

**Quy tắc:** chỉ sửa `web-ui/`. Chỉ `node --check` + test ngắn < 2 phút. Không git. Ghi mục "R2" vào `web-ui/REVIEW_M5_REPORT.md`.
