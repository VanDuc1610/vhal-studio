# Quy tắc cho agent — VHAL Studio (`vọc_code`)

> Áp dụng cho mọi agent làm việc trong thư mục này: Claude (điều phối), Codex, Gemini (Antigravity).
> Đọc tệp này trước khi sửa bất cứ thứ gì. Nếu brief/prompt mâu thuẫn với tệp này, **tệp này thắng** — trừ khi chủ dự án nói khác trực tiếp.
> Cập nhật: 02/12/2026.

## 1. Vai trò và phạm vi sửa

| Agent | Được sửa | Không được sửa |
|---|---|---|
| **Claude** | `c-runtime/`, `PROJECT_SPEC.md`, `coordination/`, `examples*/`, `labs/`, tệp này | — (điều phối; sửa `bridge/`/`web-ui/` chỉ khi lỗi nhỏ, chặn đường, và ghi rõ trong STATUS) |
| **Codex** | `bridge/` (code + `bridge/tests/`), `bridge/REVIEW_*.md` | mọi thứ ngoài `bridge/` |
| **Gemini** | `web-ui/` (code + `web-ui/tests/`), `web-ui/REVIEW_*.md` | mọi thứ ngoài `web-ui/` |

- Thấy lỗi ở phần của agent khác: **không sửa hộ**, ghi vào báo cáo cuối (hoặc `REVIEW_*.md`) để Claude chuyển.
- Tệp tạm, prompt, log của agent: chỉ trong `.agent_tmp/`.

## 2. Ranh giới cứng (mọi agent)

1. **Chỉ làm trong workspace `vọc_code`.** Không ghi ra ngoài, trừ `C:\vhal-tools` (xem 2.2).
2. **Không tải gì** (toolchain, SDK, emulator, gói pip/npm mới, model…) khi chưa được chủ dự án đồng ý. Đã đồng ý thì chỉ cài vào `C:\vhal-tools`, đường dẫn ASCII.
3. **Không đổi cài đặt hệ thống** (nguồn điện, Defender/EDR, registry, biến môi trường hệ thống, dịch vụ).
4. **Không xóa** dữ liệu ngoài thư mục tạm của chính mình. Không đụng `C:\vhal-tools\esp32-prime` (không tạo lại được).
5. **Git** (repo private `github.com/VanDuc1610/vhal-studio`, nhánh `main`): chỉ **Claude** commit/push. Codex/Gemini **không** chạy `git commit`, `push`, `reset`, `checkout`, `stash`, `clean` hay đổi nhánh; chỉ được `git status`/`diff`/`log` để xem.
6. Không đưa thông tin cá nhân của chủ dự án vào request ra ngoài.

## 3. Hợp đồng là nguồn sự thật

- `PROJECT_SPEC.md` = hợp đồng giữa runtime ↔ bridge ↔ UI. Mục đã **CHỐT** không tự đổi; cần đổi thì ghi đề xuất vào `REVIEW_*.md`.
- `boards.json` và profile board do runtime sinh; bridge/UI **không hard-code danh sách board**, đọc từ `/api/boards`.
- Trạng thái và lộ trình: `coordination/STATUS.md`, `coordination/ROADMAP.md` (chỉ Claude ghi).

## 4. Quy trình một phase

1. Claude viết **dự thảo** hợp đồng (mục mới trong `PROJECT_SPEC.md`).
2. Codex/Gemini **góp ý** → `bridge/REVIEW_<PHASE>_CONTRACT.md`, `web-ui/REVIEW_<PHASE>_CONTRACT.md`.
3. Claude **chốt** hợp đồng, viết brief `coordination/BRIEF_<PHASE>_<AGENT>.md`.
4. Agent làm theo brief, viết test của phần mình (`bridge/tests/test_phase_<x>.py`, `web-ui/tests/test_<x>_*.py`).
5. Claude chạy test, lỗi ghi vào `coordination/<PHASE>_FAILS_<AGENT>_R<n>.md` → gửi lại.
6. Đóng phase khi: test riêng xanh + `coordination/<phase>_accept_final.py` đạt + **hồi quy toàn bộ** không lỗi mới.
7. Đóng xong: Claude cập nhật STATUS/ROADMAP rồi **tự mở phase kế** theo ROADMAP.

## 5. Chạy test

- **Codex** không chạy được `bridge\.venv\Scripts\python.exe` trong sandbox → viết test, không cần tự chạy; Claude chạy.
- **Gemini** chỉ chạy test ngắn (< 2 phút). Không chạy test UI/CDP dài, không đẩy test xuống nền rồi thoát.
- Test dùng **emulator (QEMU/Renode) hoặc Chrome/CDP**: chỉ một agent tại một thời điểm; giữ khóa `.agent_tmp/TEST_LOCK` (ghi tên agent + giờ, xóa khi xong).
- Script test phải **tự dọn**: tắt uvicorn/Chrome/QEMU mình mở, xóa profile Chrome và thư mục `%TEMP%` mình tạo.
- Chạy qua đêm: giữ máy thức bằng `SetThreadExecutionState` trong suốt lượt chạy (không đổi power plan).

## 6. Quy ước code và tệp

- Tài liệu, brief, báo cáo: **tiếng Việt**. Định danh code, id board, tên trường JSON: tiếng Anh.
- Sửa tệp bằng công cụ sửa có kiểm soát; tránh heredoc chứa `\n`, `\d` (dễ hỏng escape, đổi CRLF).
- UI: chuỗi hiển thị song ngữ VN + EN tooltip; màn hình mục tiêu 1366×768 (xem UI direction U1 trong spec).
- Không đổi tên/ý nghĩa trường JSON đã chốt; thêm trường mới thì tùy chọn và có giá trị mặc định.

## 7. Khi nào phải hỏi chủ dự án (không tự chốt)

Codex/Gemini gặp các việc dưới đây thì **dừng, ghi vào báo cáo**; Claude gom lại hỏi chủ dự án.
Claude cũng không tự chốt những việc này:
- Đổi mục hợp đồng đã **CHỐT** theo hướng phá tương thích (đổi/xóa trường, đổi ý nghĩa, đổi giao thức WS).
- Xóa tính năng, board, lab, ví dụ đang có; đổi hành vi người dùng đã quen.
- Đổi UX lớn: bố cục chính, luồng làm việc, phím tắt, mặc định 2D/3D, theme.
- Thêm phụ thuộc mới (gói pip/npm, thư viện C, tool ngoài) hoặc bất cứ thứ gì phải tải.
- Đổi thứ tự/phạm vi phase so với `ROADMAP.md`, hoặc bỏ tiêu chí đóng phase.
- Đổi quyền repo GitHub (public, mời người), xóa nhánh/tag, ghi đè lịch sử (`push --force`).
- Việc có thể ảnh hưởng ngoài workspace hoặc đến cài đặt máy.

## 8. Giới hạn thời gian và vòng sửa

- **Mỗi lần giao việc** (một lần chạy `codex exec` / `agy -p`): tối đa **60 phút**. Quá giờ → dừng, báo đã làm gì, còn gì.
- **Mỗi brief** tối đa **3 vòng sửa lỗi** (`_FAILS_*_R1..R3`). Sau R3 vẫn lỗi → Claude tự điều tra nguyên nhân gốc hoặc hỏi chủ dự án; không giao tiếp vòng 4 cùng nội dung.
- Một test/lệnh treo quá **2× thời gian bình thường** → coi là treo: dừng, dọn tiến trình, ghi lại, không chạy lại mù quáng.
- Hồi quy toàn bộ chỉ chạy khi đóng phase hoặc sau thay đổi lõi (shim, `vhal.c`, emulator runner); ngày thường chạy test liên quan.

## 9. Sao lưu và commit (git)

- Claude commit **trước khi giao việc** cho agent (để diff phần agent sửa) và **sau mỗi vòng** đã kiểm, rồi push.
- Khi đóng phase: commit + tag `phase-<tên>` (ví dụ `phase-m3`) + push.
- Lời commit tiếng Việt, dạng `<phase>: <việc>` (ví dụ `M4: shim Pico SDK gpio/pwm`).
- Không commit: `.agent_tmp/`, `.venv/`, build, log test, tệp > 5 MB, bí mật (xem `.gitignore`). Tệp nhị phân lớn cần giữ → hỏi chủ dự án.
- Trước khi **sinh lại** tệp bằng script (`boards.json`, shim sinh tự động): cây làm việc phải sạch (đã commit), để `git diff` thấy đúng thay đổi.
- Muốn quay lại bản cũ: Claude dùng `git diff`/`git restore` cho tệp cụ thể; không `reset --hard` khi chưa hỏi.

## 10. Báo cáo cuối của agent

Mỗi lần chạy xong, agent ghi (trong tệp `-o`/log hoặc cuối câu trả lời):
- Tệp đã sửa/tạo.
- Test đã viết; test đã chạy được và kết quả (hoặc "chưa chạy — cần Claude chạy").
- Điểm lệch khỏi brief/hợp đồng và lý do.
- Lỗi thấy ở phần của agent khác (không tự sửa).
