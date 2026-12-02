# Brief U1a — Gemini (`web-ui/`): khung giao diện mới

Chủ dự án vừa chốt hướng UI/UX mới qua phỏng vấn (bạn và Codex soạn câu hỏi). Đọc theo thứ tự:
1. `coordination/U1_INTERVIEW.md` — câu trả lời;
2. `coordination/UX_REVIEW_NEWBIE.md` — lỗi người mới;
3. **PROJECT_SPEC mục 30** — phần của bạn đợt này là **30.2 (U1a)**.

U1b (30.3) giao sau, khi U1a đã nghiệm thu. Chỉ sửa `web-ui/`.

**Đã có từ U0** (Claude, giữ nguyên ý):
- topbar không còn `overflow:hidden` (`styles.css`, rule `body.studio-mode .studio-topbar`);
- "Tự nối tín hiệu" né chân BOOT/strapping (`wiring.js → _pinRisk`);
- ẩn `type/key`, slot nội bộ; nhãn kết nối máy chủ tiếng Việt;
- `ui_check.py` kiểm menu nhìn thấy bằng `elementFromPoint`.

## Việc (30.2)
1. **Bố cục mới ở 1366×768:**
   - topbar 1 hàng: ☰, Dự án ▾, Mẫu ▾, ↶ ↷, Chạy/Dừng + Nhanh|Thật, Công cụ ▾, ◐, ●;
   - bảng linh kiện trái 240 px, thu gọn thành dải 44 px;
   - bàn ở giữa;
   - **ngăn phải** (Thuộc tính · Code · Serial), kéo rộng 300 px – 55 %, ⤢ phóng to, đóng/mở;
   - thanh trạng thái dưới.
2. **Dock dưới cũ bỏ.**
   - Code / Serial / Thuộc tính vào ngăn phải;
   - Bus, Nguồn, Mạng, Đấu dây, Bảng mạch, Khả thi, Bài tập, Demo vào **"Công cụ ▾"**, mở thành panel neo dưới bàn (40 %), có ✕ và 📌 Ghim (ghim → tab nhỏ dưới bàn);
   - chấm/huy hiệu gợi ý khi có cảnh báo hoặc dự án dùng Wi-Fi/bus, không tự mở.
3. **Luồng mở ngăn:**
   - chọn vật → Thuộc tính;
   - `</> Code` / double-click board / lỗi biên dịch → Code (log dưới editor, gập được);
   - Run thành công lần đầu của phiên → Serial.
4. **2D mặc định**, nhớ 2D/3D. Nút phụ của bàn vào "Thao tác ⋯" (kèm danh sách phím tắt). Bỏ dòng phím tắt dài; thay bằng gợi ý theo thao tác đang làm.
5. **Sáng/tối:**
   - biến CSS hai bộ, mặc định `prefers-color-scheme`, ◐ đổi và nhớ;
   - phong cách **phẳng tối giản** (1 màu nhấn, viền 1 px, bo 6 px, chữ 13/14 px, lưới khoảng cách 4/8/12/16);
   - kiểm tương phản chữ (WCAG AA) và độ rõ dây/chân/nhãn 2D/3D ở **cả hai** nền.
6. **Thanh trạng thái:** kết nối · board/node · trạng thái firmware tiếng Việt · số cảnh báo (click → công cụ) · thời gian build.
7. **Ngôn ngữ:**
   - nhãn Việt ngắn, tooltip có tiếng Anh ("Chạy (Run) — Ctrl+Enter");
   - `scene.json` / `vhal.json` vào nhóm "Tệp hệ thống" gập sẵn;
   - MAC / ESP-NOW của ESP32 vào "Nâng cao" gập sẵn.

## Hợp đồng không được phá
- **Giữ mọi id DOM và hook** (`__vhalStudio.*`, `__vhalScene3d`, `__vhalNet`, `__vhalPower`, `__vhalProjectDebug`…).
  - `__vhalStudio.openDockTab(name)` vẫn chạy với tên cũ (`code`, `serial`, `bus`, `power`, `net`, `wiring`, `board`…) và mở đúng chỗ mới (tab ngăn phải hoặc panel công cụ).
  - Phần tử bị ẩn mà test cũ đọc/click (VD `#example-select`, widget Bảng mạch) phải còn trong DOM và hoạt động khi panel tương ứng mở.
- **`#fw-status-text`:** hiển thị tiếng Việt, kèm `data-state="running|stopped|compiling|error"`.
  - Sửa test cũ so `textContent === 'running'` (và `'stopped'`) sang `dataset.state` trong `web-ui/tests/*.py` **và** `coordination/*accept*.py`, `coordination/ui_check.py`.
  - Đây là thay đổi test hàng loạt duy nhất được phép. Mọi sửa test khác phải ghi lý do trong báo cáo.
- Không đổi định dạng file dự án (`vhal.json`, `scene.json`, `system.json`, zip).

## Test
- `web-ui/tests/test_u1a_layout.py`: CDP Chrome headless, **chuột/phím thật**, JS chỉ đọc trạng thái; theo **30.4 U1a 1–5**, ở 1366×768, chạy cả nền sáng lẫn tối (đổi bằng nút ◐). Chụp ảnh màn hình hai nền vào `.agent_tmp/u1a_*.png`.
- **Hồi quy:** toàn bộ `web-ui/tests/test_*.py` + `coordination/ui_check.py`.

Lưu ý: CLI của bạn thoát khi agent rảnh, làm chết test chạy nền. Chạy test **ở tiền cảnh**, từng file một, và dùng khóa `.agent_tmp/TEST_LOCK` (ghi tên mình khi chạy, xóa khi xong; có người giữ thì chờ). Không chạy được thì ghi rõ; Claude sẽ chạy.

## Báo cáo
`web-ui/REVIEW_U1A_REPORT.md`: ảnh chụp, danh sách test đã sửa (và lý do), kết quả hồi quy.
