# Báo cáo F3 — bridge

Phạm vi: PROJECT_SPEC mục 18 và coordination/BRIEF_F3_CODEX.md.
Chỉ sửa `bridge/`; không thêm API hoặc luật đọc scene trong production bridge.

## File đổi

- `tests/test_phase_f3.py`:
  - Scene schema 2 hợp lệ có `objects`, `attach` ở board/servo và `anim` theo
    servo; thêm bốn bản hỏng: objects sai kiểu, attach trỏ sai object, map không
    tăng dần, JSON không hợp lệ.
  - Analyze dùng runtime thật, kiểm `scene.ok` và `warnings`, rồi so nguyên
    object scene trả qua HTTP với kết quả runtime.
  - Run biên dịch thật và quan sát GPIO/UART qua WebSocket; chấm bằng native
    thật, so cả danh sách kết quả từng test với baseline không có scene.
  - Các ca scene dùng `skipif` theo `SCENE_VERSION < 2`, đúng lý do
    `runtime F3 chưa có`; không mock runtime để ép chạy.
  - Tạo GLB nhị phân tại `web-ui/models/feeder.glb` trong TEMP; kiểm HTTP 200,
    byte nguyên vẹn (có NUL và byte không phải UTF-8), Content-Length và MIME.
- `REVIEW_F3_REPORT.md`: báo cáo này.

## Kiểm chứng

Đã phát hiện check_project của lượt kiểm tra khác (PID 33012/15760), nên các
lệnh dự kiến bị gate dừng trước pytest (exit 42). Không kill process đó,
không chạy test đồng thời. Runtime ban đầu là schema 1, sau đó đã cập nhật
`SCENE_VERSION = 2` trong lúc chuẩn bị test.

Sau check_project, lượt kiểm tra đó chạy thêm pytest F1/E1/E4; Codex tiếp tục
chờ. Chỉ bắt đầu sau khi danh sách process không còn test đó, rồi kiểm lại
gate trước lượt toàn bộ. Hai lượt của Codex chạy tuần tự.

```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest bridge/tests/test_phase_f3.py bridge/tests/test_phase_f2.py -q -s --tb=short -rs
```

**14 passed, 1 warning in 43.75s**, exit code 0.
Log: `%TEMP%/bridge-f3-targeted.txt`.
Toàn bộ 10 ca scene F3 chạy thật, không skip; runtime đã hỗ trợ schema 2.
GLB: 348 byte, MIME `model/gltf-binary`. Không cần sửa production cho F3.
Cả ba test F2 cũng đạt với layout runtime hiện tại.
Warning duy nhất là Starlette/httpx deprecation hiện có.

Lượt toàn bộ bắt đầu sau lượt trên và sau khi gate không phát hiện test khác:

```powershell
python -m pytest bridge/tests -q -s --tb=short -rs
```

**10 failed, 430 passed, 1 skipped, 1 warning, 5 errors in 2771.85s
(0:46:11)**, exit code 1. Log `%TEMP%/bridge-f3-full.txt`.

Đây là kết quả thật của một lượt toàn bộ; chưa đạt nghiệm thu hồi quy xanh.
Chi tiết:

- 9 failure gặp lỗi khởi chạy compiler/linker hoặc Python: `[WinError 5]
  Access is denied`, GCC không chạy được `collect2.exe`/linker với
  `CreateProcess: No such file or directory`. Gồm 2 mutant lab05, đối chiếu
  tham chiếu wrong_scale, native Job fallback, SysTick HTTP, scene F1 hỏng,
  3 ca đối chiếu QEMU (native build của lab01 ESP-IDF và lab02 cả hai board).
- 1 failure: `test_hang_return_missing_ready_and_old_clock_cleanup`, thời gian
  2.5043s vượt ngưỡng 2.2s của test.
- 5 setup error: fixture baseline của năm ca Run/chấm scene F3 cùng lỗi
  `collect2.exe ... CreateProcess`; test body chưa được chạy trong lượt này.
  Năm ca analyze scene F3 và GLB không có lỗi trong lượt toàn bộ.
- Skip duy nhất là ca từ chối QEMU cũ, vì runtime đã có đồng hồ ảo; nhóm
  QEMU live vẫn được chạy. Warning là Starlette/httpx deprecation.
- Cả 10 lượt Run/Stop đều sạch process. Các lần shutdown pool báo
  `new orphan processes={}`.

Các lỗi CreateProcess là bằng chứng lỗi khởi chạy trên máy Windows; chưa
kết luận phần mềm nào gây ra. Không nới ngưỡng, thêm retry hoặc sửa compiler
ngoài phạm vi F3 để che kết quả này.

Sau khi lượt toàn bộ kết thúc, kiểm lại gate rồi chạy riêng các ca lỗi:

```powershell
python -m pytest bridge/tests --lf --lfnf=none -q -s --tb=short -rs
```

**15 passed, 1 warning in 283.78s (0:04:43)**, exit code 0.
Log `%TEMP%/bridge-f3-failed-rerun.txt`. Đây là lượt chỉ chạy last-failed,
không phải lượt toàn bộ thứ hai và không thay thế kết quả trên.
Không đổi code giữa lượt toàn bộ và lượt kiểm lại; không nới timeout, sửa
assertion hay thêm retry. Cả năm ca Run/chấm scene F3 chạy thật và đạt.
Ba ca QEMU trước đó lỗi build đều khớp native 10/10 khi chạy lại; shutdown
pool sạch process. Những lỗi trước đó không tái hiện trong lượt kiểm lại.

## Kết luận

Đã bổ sung đủ test F3 và giữ bridge không hiểu scene. Nhóm F3/F2 ban đầu
14/14 đạt; file GLB được StaticFiles phục vụ đúng, không cần sửa production.
Đã chạy đúng một lượt toàn bộ tuần tự và ghi nguyên kết quả chưa xanh;
sau đó kiểm tra lại riêng 15 ca lỗi, tất cả đạt. Chưa có một lượt toàn bộ
xanh trong nghiệm thu F3 này, nên không dùng kết quả chạy lại để tuyên bố
toàn bộ suite đạt trong một lượt sạch.
