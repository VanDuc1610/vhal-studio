# Brief giai đoạn A cho Codex — `bridge/`

Đọc **PROJECT_SPEC mục 10** (hợp đồng) trước. Chỉ sửa trong `bridge/`. Mục tiêu chung nằm ở `coordination/ROADMAP.md`.

## Claude đã làm xong (dùng, không sửa)
- **Đồng hồ ảo trong runtime** (10.2): `VHAL_CLOCK=virtual`, hai thông điệp `run` / `time`, và `ready` có thêm `"clock":"virtual"`. Đã test trên GCC 16, clang và POSIX gcc, cả trường hợp đa luồng FreeRTOS. Chạy 40 lần liền không lần nào lệch.
- **4 bài lab** trong `c-runtime/labs/` (10.5) cho cả 5 board: đề bài, kịch bản chấm, lời giải, code mẫu và bài sai mẫu.
- **Bộ chấm tham chiếu** `c-runtime/tests/check_labs.py`: validate kịch bản, chạy firmware với đồng hồ ảo, thực thi từng bước và sinh báo cáo đúng schema 10.6. **Đây là định nghĩa chạy được của 10.3.**
  - Chạy thử:
    ```
    python c-runtime/tests/check_labs.py --grade c-runtime/labs/lab02_button/wrong/no_debounce.c --board generic --lab lab02_button
    ```
  - Dữ liệu mẫu đúng schema: `coordination/samples/*.json`.

## Việc cần làm
1. **Cache build runtime (10.6)**, làm trước tiên. Hiện mỗi lần Run board STM32/ESP32 mất 3–5 s, và chấm bài sẽ build rất nhiều lần.
   - Cache `.o` của các nguồn runtime (không cache file người dùng).
   - Khóa cache gồm: board, đường dẫn + `--version` của CC/CXX, cờ build, và hash nội dung toàn bộ nguồn **và header** mà profile dùng.
   - Cache nằm ngoài repo (thư mục tạm của user), an toàn khi chạy song song (ghi file tạm rồi rename).
   - Áp dụng cho cả `/api/run`.
2. **`bridge/grade.py`:** bộ chấm theo 10.2–10.4.
   - Cài lại logic của `check_labs.py` trong `bridge/`. Có thể chép và điều chỉnh, nhưng bridge **không import** từ `c-runtime/tests/`.
   - Build bằng `compile_code(..., board=...)` (có cache). Chạy firmware với `env` của `CompiledProgram` cộng thêm `VHAL_CLOCK=virtual`.
   - Mỗi test là một process mới. Các test độc lập với nhau, nên **được phép chạy song song** (`--jobs`). Báo cáo vẫn giữ đúng thứ tự test.
3. **CLI** `python -m bridge.grade` (10.6), gồm mã thoát 0/1/2 và bảng điểm in ra màn hình. Chấm nhiều file thì xuất một mảng báo cáo.
4. **API** (10.6):
   - `GET /api/labs`: **không** trả `steps`.
   - `POST /api/grade`: hàng đợi tối đa 2 bài chạy cùng lúc. Board không thuộc lab trả `ok:false`. Chấm bài không đụng runner tương tác và không phát gì ra `/ws`.
5. **Thông điệp** `failure.message`, `desc` và lỗi 10.4 viết bằng tiếng Việt có dấu, theo `check_labs.py`. Bước không có `desc` thì tự sinh câu như hàm `describe()` của tham chiếu.

## Hiệu năng tham khảo (máy dev, bộ tham chiếu, chưa có cache)
- Mỗi bước 1 ms mất khoảng 0,3 ms thật (round-trip qua pipe).
- Một lab ≈ 10 s thời gian ảo: generic khoảng 3,5 s, STM32/ESP32 khoảng 8–11 s (trong đó build mất 4–5 s).
- **Mục tiêu sau cache:** chấm một bài bất kỳ ≤ 8 s trên máy dev.

## Test bắt buộc
- **Đối chiếu với tham chiếu:**
  - Với **mọi lab × mọi board** trong `solutions`, bridge chấm đạt điểm tối đa.
  - Với mọi `mutants`, các test trong `must_fail` đều fail.
  - Với ít nhất 3 bài, `score` / `passed` / `failure.step` của từng test phải **giống hệt** output của `check_labs.py --grade`. Không cần so chữ của `message`.
- **Validator:** kịch bản lỗi bị từ chối và nêu đúng test/bước. Phải có các ca:
  - khóa lạ;
  - hai hành động trong cùng một bước;
  - `uart` nằm trong `hold`;
  - chỉ số ngoài phạm vi;
  - `version` sai.
- **Lỗi khi chạy:**
  - `labs/lab01_blink/wrong/hang.c` → báo "treo" và kết thúc trong khoảng `real_timeout_s` + 2 s cho mỗi test.
  - Chương trình tự `return` → báo "thoát".
  - Thiếu `vhal_init` → báo thiếu ready.
- **API:**
  - `/api/labs` không chứa `steps`.
  - Gửi 3 `POST /api/grade` cùng lúc thì cả 3 đều xong và đúng.
  - Đang Run một firmware tương tác mà chấm bài song song: `/ws` vẫn nhận sự kiện của firmware tương tác và **không** có sự kiện `time` nào lọt ra.
- **Cache:**
  - Lần build thứ hai của cùng board nhanh hơn rõ rệt (in ra số giây).
  - Sửa (`touch` + đổi nội dung) một header runtime thì build lại.
  - Hai build song song không làm hỏng cache.

## Báo cáo
Ghi vào `bridge/REVIEW_A_REPORT.md`, theo mẫu vòng trước: file thay đổi, output pytest thật, thời gian chấm đo được, và điểm lệch so với spec. Thấy spec mơ hồ hoặc tham chiếu sai thì **ghi lại và báo**, không tự đoán.
