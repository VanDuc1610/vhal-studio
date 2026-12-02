# Báo cáo nghiệm thu G-G1-1, G-G1-2 và Giai đoạn G2 — Nối dây giữa các board (UART + GPIO + GND)

- **Phạm vi:** Chỉ chỉnh sửa/tạo file trong `web-ui/` theo `coordination/BRIEF_G2_GEMINI.md` và `PROJECT_SPEC.md` mục 24 (24.1–24.6). Không chỉnh sửa `bridge/`, `c-runtime/`, `coordination/`.
- **Trạng thái tích hợp đầy đủ (live end-to-end):**
  - **Runtime (Claude):** đã có `boards.json → uarts`, `project.system()` kiểm dây G2 (`kind`, `errors`, `warnings`, `nodes[i].env`), firmware native hỗ trợ `uart_cfg`/`link_tx`/`link_rx`/`pin`, và ví dụ `c-runtime/examples_multi/02_uart_link/`.
  - **Bridge (Codex):** đã có `bridge/links.py`, sự kiện WebSocket `link_status`, và HTTP 409 `EMULATOR_LINK_ERROR`.
  - **UI (Gemini):** toàn bộ `kind`, `errors`, `warnings` đọc từ `/api/project/system`, chức năng chân đọc từ `GET /api/boards → uarts`, và trạng thái chạy đọc từ `/ws → link_status`. Đã chạy xác minh live end-to-end **11/11 PASS (0 SKIP, 0 lỗi JS)** bằng chuột/bàn phím thật.

---

## 1. Danh sách file đã đổi / tạo trong `web-ui/`

| File | Thay đổi chính |
| --- | --- |
| `web-ui/projectStore.js` | **G-G1-1:** Trong `addBoardNode()`, kiểm tra vùng chiếm chỗ của tất cả board hiện có — nếu vị trí thả trùng lên mặt board đã có, tự chuyển sang `findFreeTablePos()` đặt board mới xuống mặt bàn ngay bên cạnh (không gắn board lên board). **G2:** Bổ sung `selectedLinkId`, `systemReport`, `linkStatusById`; hook `__vhalStore.links()`, `formatPinFunction(nodeId, pin)` (đọc trực tiếp `profile.uarts` từ `GET /api/boards`, hỗ trợ cả dạng object map lẫn array, alias `TX0`/`RX0` ↔ `GPIO1`/`GPIO3` trên ESP32 và không lặp tên chân), `getLinkErrors(linkId)` khớp nghiêm ngặt theo tiền tố `dây '<id>'` của runtime (không để lỗi của dây chập làm đỏ nhầm dây hợp lệ khác), `addBoardLink()`, `removeBoardLink()`, `setBoardLinkStyle()` (tất cả trong 1 lệnh Undo/Redo); xuất `system.json → links` sạch theo §24.2, `vhal.json` ghi đủ khóa rỗng/`false` cho linh kiện không dùng (tránh lỗi trùng chân mặc định như `PA9`/`leds.5`), và `scene.json` (schema 4) → `links: [{id, color?, via?}]` (chỉ ghi khi có kiểu vẽ/via để dự án G1 không dây giữ nguyên); dọn dây khi xóa board; tách lỗi đấu dây G2 vào `systemReport.errors`. |
| `web-ui/scene3d.js` | Bổ sung `VIN` vào `CONNECTABLE_POWER_RAILS` (`GND`, `3V3`, `5V`, `VIN` đều click được trên header), mở khóa click/nối các chân chỉ nằm trong `profile.uarts` (`PA2`/`PA3`, `GPIO9`/`GPIO10`, `TX0`/`RX0`) và ánh xạ alias `GPIO1`/`GPIO3` ↔ `TX0`/`RX0` trong `_getBoardPinWorldPos()`. Click chân board A rồi click chân board B (khác node) tạo dây trong `system.json → links` (linh kiện nối sang board khác vẫn bị chặn đúng câu G1 §23.6); làm sáng chân hợp lệ trên các board khác khi bắt đầu kéo dây từ chân board. Vẽ cáp giữa các board (`_rebuildWires()`) dày nổi rõ hơn dây cục bộ, màu theo loại (GND đen `#1e293b`, nguồn đỏ `#dc2626`, tín hiệu theo màu chọn, lỗi đỏ phát sáng, cảnh báo vàng hổ phách kèm nhãn nổi trên dây `⚠ Thiếu GND` / `⚠ Lệch baud` / `✕ Lỗi nối dây`). Hỗ trợ kéo chỉnh điểm uốn `via` bằng chuột trong 3D (1 lệnh Undo), click mở Inspector, menu chuột phải (`Thông tin dây`, `Đặt lại điểm uốn`, `Xóa dây`), phím `Delete`/`Esc`, tooltip chức năng chân & trạng thái dây, và hook `__vhalScene3d.screenPos({ link: id })`. |
| `web-ui/workbench2d.js` | Vẽ cáp giữa các board (`.wb2d-board-link`) ở mặt bàn 2D với màu theo loại/lỗi/cảnh báo, click chọn dây, và kéo chỉnh điểm uốn `via` (`.wb2d-link-via-handle`) trực tiếp trong 2D. |
| `web-ui/wiring.js` | Bổ sung mục `"Dây giữa các board"` (`#wiring-board-links`) trong tab `Đấu dây` ở chế độ nhiều board: banner lỗi/cảnh báo từ runtime, liệt kê mọi dây kèm chức năng hai đầu, loại, huy hiệu trạng thái (`OK · N B`, `Lệch baud`, `Chập ngõ ra`, `Thiếu GND`, `Lỗi nối`, ...), click chọn dây và nút xóa. |
| `web-ui/index.html` | Thêm huy hiệu cảnh báo/lỗi dây trên thanh trạng thái (`#system-link-status-pill` ngay cạnh `#status-detail`) và nâng tham số cache-buster lên `?v=g2`. |
| `web-ui/styles.css` | Bổ sung style cho `#system-link-status-pill`, mục `"Dây giữa các board"` trong tab Đấu dây, bảng thuộc tính dây (`.inspector-link-box`, `.link-color-swatches`), và tay cầm `via` 2D. |
| `web-ui/app.js` | **G-G1-2:** Bảng thuộc tính phải hiển thị ô `<select data-inspector-prop="active_low">` 3 trạng thái (`Mặc định (theo pull của board)` = `null` / `Kích mức thấp (true)` / `Kích mức cao (false)`) cho prop `bool` có `nullable: true`, đồng thời gắn `data-inspector-prop` cho mọi loại prop. **G2:** Bổ sung `scheduleSystemCheck()` gọi `POST /api/project/system` ngay sau khi thêm/xóa dây hoặc đổi đấu dây (cập nhật `systemReport`, khóa nút `Run` khi có lỗi hệ thống, hiện lỗi/cảnh báo ngay ở thanh trạng thái và trên dây); xử lý tin WebSocket `case "link_status"` cập nhật trực tiếp 3D/2D/Inspector/Đấu dây/thanh trạng thái; dựng bảng thuộc tính chi tiết khi click dây (Đầu A/B + tên node + chức năng chân theo `uarts`, loại dây, màu cáp, trạng thái khi chạy `OK / lệch baud + câu / chập / thiếu GND / số byte`, nút đặt lại `via` và nút `Xóa dây` `#btn-inspector-delete-link`). |
| `web-ui/tests/test_g2_links.py` | Bộ test tự động mới (bridge thật + Chrome CDP SwiftShader, **toàn bộ thao tác bằng chuột/phím thật**, không làm tắt bằng JS) kiểm chứng `G-G1-1`, `G-G1-2`, `G2-1..G2-9` và chụp 4 ảnh nghiệm thu. |
| `web-ui/ui_g2_links.png`, `web-ui/ui_g2_running_ok.png`, `web-ui/ui_g2_baud_mismatch.png`, `web-ui/ui_g2_no_gnd.png` | 4 ảnh chụp nghiệm thu giao diện G2. |

---

## 2. Lệnh kiểm tra và kết quả thực tế (chạy tuần tự trên máy sạch)

### 2.1 Kiểm tra cú pháp JS
```powershell
foreach ($f in @("web-ui/project.js","web-ui/projectStore.js","web-ui/workbench2d.js","web-ui/scene3d.js","web-ui/wiring.js","web-ui/app.js")) { node --check $f }
```
- **Kết quả:** `ALL 6 JS SYNTAX OK` (exit `0`).

### 2.2 Bộ test mới G-G1-1, G-G1-2 & G2 live đầy đủ (`web-ui/tests/test_g2_links.py`)
```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g2_links.py . web-ui
```
- **Kết quả:** **`INFO: has_uarts=True, has_02_uart_link=True, has_runtime_g2=True` — 11/11 PASS (0 SKIP)**, exit `0`, **0 lỗi JS**:
  - `G-G1-1` (`PASS`): Kéo chuột thật thả `ESP32 DevKitC` trúng tâm `NUCLEO-F446RE` → `esp32_1` đặt xuống mặt bàn ngay bên cạnh (`b0=[0, 0]`, `b1=[67, 0]`, `dist=67 mm`, `b1Attach=None`).
  - `G-G1-2` (`PASS`): Thêm nút nhấn bằng click chuột thật → bảng thuộc tính hiện `<select data-inspector-prop="active_low">` đủ 3 chọn (`['', 'true', 'false']`, mặc định `''`) → đổi bằng click + phím thật sang `true` ghi `buttons: [{active_low: true, pin: "GPIO0"}]` vào `vhal.json`.
  - `G2-1` (`PASS`): Nối 4 dây bằng **click chân 3D thật** (`main.PA9 → esp32_1.GPIO16`, `esp32_1.GPIO17 → main.PA10`, `main.GND → esp32_1.GND`, `main.PB0 → esp32_1.GPIO27`) → `system.json` có 4 dây, runtime trả `kinds: ["signal", "signal", "gnd", "signal"]` → click dây `w1` qua `screenPos({link:'w1'})` mở Inspector hiện đủ 2 đầu theo `uarts` (`PA9 · USART1 TX`, `GPIO16 · UART2 RX`) → 2D vẽ đủ 4 `.wb2d-board-link` → tab `Đấu dây` hiện mục `"Dây giữa các board 4/32 dây"` (4 dòng) → kéo chuột thật điểm uốn `via` lưu `via: [[76, -56]]` vào `scene.json → links`.
  - `G2-8a` (`PASS`): Xuất `.zip` → tải lại trang → mở `.zip` qua `#input-open-zip` khôi phục đúng 4 dây và điểm uốn `via` (`[('w1', [[76, -56]]), ('w2', []), ('w3', []), ('w4', [])]`).
  - `G2-2` (`PASS`): Mở ví dụ `02_uart_link/` từ **Mẫu & bài tập** → bấm **Run** chạy song song cả 2 firmware thật (`main` NUCLEO-F446RE + `esp32_1` ESP32) → Serial nhận `T=25.0` → click DHT 3D kéo thanh trượt lên `36.0 °C` bằng chuột thật → servo trên `esp32_1` quay tới **`88.56°`** → `main` nhận `ACK` → click dây `w1` hiện live `link_status`: `state: "ok"`, `bytes: 35`, `Tuyến: main USART1 → esp32_1 UART2`, `Baud: 115200 ↔ 115200`.
  - `G2-3` (`PASS`): Sửa `esp32_1/esp32_1.ino` đổi `Serial2.begin(115200` → `Serial2.begin(9600` → chuột phải board `esp32_1` → **Run board này** → xuất hiện live `baud_mismatch` đúng câu `'main USART1 115200 8N1 ≠ esp32_1 UART2 9600 8N1: mạch thật sẽ nhận sai ký tự'` (`bytes: 0, dropped: 21`), hiện đồng thời trên dây 3D (`⚠ Lệch baud`), Inspector và pill thanh trạng thái; đổi lại `115200` và Run lại board → hết cảnh báo (`cleared=True`).
  - `G2-4` (`PASS`): Dây GPIO `w4` (`main.PB0 → esp32_1.GPIO27`) ở trạng thái `kind: "gpio", state: "ok"` và kích ngắt `attachInterrupt` trên ESP32 in `BAO DONG` ra Serial.
  - `G2-5` (`PASS`): Click dây `w3` (GND) → bấm **Xóa dây** → runtime báo ngay cảnh báo `Thiếu dây GND chung giữa esp32_1 và main: tín hiệu không có mốc điện áp chung, mạch thật có thể không chạy` trên dây 3D (`⚠ Thiếu GND`) và pill thanh trạng thái → bấm **Undo** hết cảnh báo.
  - `G2-6` (`PASS`): Nối dây lỗi `main.GND → esp32_1.5V` (runtime báo `dây 'w5': chập — GND nối 5V (main GND ↔ esp32_1 5V)`, xác nhận chỉ tô đỏ đúng `w5`, dây `w3` GND-GND hợp lệ không bị tô đỏ nhầm: `iso={'bad': ['w5'], 'w3Err': None}`) và `main.PA5 → esp32_1.GPIO4` (runtime báo `dây 'w5': PA5 của main đang nối leds.0 (pin)`) → cả hai đều báo lỗi đỏ tức thời và khóa nút **Run** (`disabled=True`), Undo khôi phục sạch.
  - `G2-7` (`PASS`): Chọn `Firmware thật (Renode)` cho `main` (đang có dây tín hiệu) và bấm **Run board này** → bridge trả HTTP 409 hiển thị rõ `[main] Dây nối giữa các board hiện chỉ chạy ở Mô phỏng nhanh`.
  - `G2-9` (`PASS`): 0 lỗi JS.

### 2.3 Hồi quy toàn bộ `coordination/` và `web-ui/tests/` (chạy tuần tự)

| Bộ test | Lệnh chạy | Kết quả | Ghi chú |
| --- | --- | --- | --- |
| **G1 accept (Claude)** | `bridge\.venv\Scripts\python.exe -u coordination\g1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g2_reg\g1_accept_final` | **19/19 PASS** (exit 0) | Xác nhận trực tiếp **G-G1-1** (2 board đặt rời nhau) & **G-G1-2** (ô `active_low` của nút) bằng chuột thật, 0 lỗi JS |
| **F7 accept (Claude)** | `bridge\.venv\Scripts\python.exe -u coordination\f7_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g2_reg\f7_accept_final` | **22/22 PASS** (exit 0) | `s1`–`s8` toàn xanh, 0 lỗi JS |
| **ui_check (Claude)** | `bridge\.venv\Scripts\python.exe -u coordination\ui_check.py . $env:TEMP\vhal_g2_reg\ui_check` | **59/59 PASS** (exit 0) | Renode/QEMU + `no renode/qemu left: {}` |
| **F1 accept (Claude)** | `bridge\.venv\Scripts\python.exe -u coordination\f1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g2_reg\f1_accept_final` | **21/21 PASS** (exit 0) | 0 lỗi JS |
| **F1 combos (Claude)** | `bridge\.venv\Scripts\python.exe -u coordination\f1_accept_combos.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal_g2_reg\f1_accept_combos` | **7/7 PASS** (exit 0) | 0 lỗi JS |
| **G2 Links live (Gemini)** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g2_links.py . web-ui` | **11/11 PASS (0 SKIP)** (exit 0) | Full live với runtime G2 (Claude) + bridge G2 (Codex), 0 lỗi JS |
| **G1 Multi-board** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g1_multiboard.py . web-ui` | **18/18 PASS** (exit 0) | 0 lỗi JS |
| **F7 Studio** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f7_studio.py . web-ui` | **25/25 PASS** (exit 0) | 0 lỗi JS |
| **F1 Workbench** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f1_workbench.py . $env:TEMP\vhal_g2_reg` | **13/13 PASS** (exit 0) | 0 lỗi JS |
| **F2 Scene 3D** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f2_scene3d.py . $env:TEMP\vhal_g2_reg` | **17/17 PASS** (exit 0) | 30 FPS SwiftShader, 0 lỗi JS |
| **F3 Device** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f3_device.py . $env:TEMP\vhal_g2_reg` | **10/10 PASS** (exit 0) | 0 lỗi JS |
| **F5 Parts** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f5_parts.py . $env:TEMP\vhal_g2_reg` | **12/12 PASS** (exit 0) | 0 lỗi JS |
| **F6 Parts** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f6_parts.py . $env:TEMP\vhal_g2_reg` | **7/7 PASS** (exit 0) | `09_conveyor` stepper 45° + 74HC595 `0xFF`, 0 lỗi JS |
| **F4 Workbench** | `bridge\.venv\Scripts\python.exe -u web-ui\tests\test_f4_workbench.py . $env:TEMP\vhal_g2_reg` | **14/15 PASS** (exit 1) | 0 lỗi JS; chỉ `F4-7b` đo 27 FPS SwiftShader trên canvas 1280×720 toàn chiều cao (ghi chú sẵn từ F7). |

- **Kiểm tra tiến trình sau chạy:** 0 tiến trình dư (`uvicorn`, `qemu`, `firmware`, `pytest`, `chrome --remote-debugging-port`).

---

## 3. Ghi chú script `coordination/` (gửi Claude)
- Không có script nào trong `coordination/` bị hỏng do thay đổi G2 (`g1_accept_final.py` **19/19**, `f7_accept_final.py` **22/22**, `ui_check.py` **59/59**, `f1_accept_final.py` **21/21**, `f1_accept_combos.py` **7/7** đều PASS tuyệt đối).
- Lưu ý cũ từ G-F7-1 cho `f2`–`f6_accept_final.py` (đóng Inspector phủ nổi mép phải trước khi click các linh kiện sát mép phải) giữ nguyên như đã ghi ở `web-ui/REVIEW_G1_REPORT.md`.

---

## 4. Ảnh chụp nghiệm thu G2 live (đã kiểm tra trực quan ở `1366×768`)

1. **Nối 4 dây giữa 2 board (`NUCLEO-F446RE` ↔ `ESP32 DevKitC`) bằng click chân 3D thật, bảng thuộc tính dây `w1` hiển thị `PA9 · USART1 TX` và `GPIO16 · UART2 RX`:**
   - `web-ui/ui_g2_links.png`
2. **Ví dụ `02_uart_link/` đang chạy live song song 2 board, bảng thuộc tính dây `w1` trạng thái `✓ Hoạt động (OK)` (`Tuyến: main USART1 → esp32_1 UART2`, `Baud: 115200 ↔ 115200`, `Đã truyền: 35 byte`):**
   - `web-ui/ui_g2_running_ok.png`
3. **Cảnh báo lệch baud live (`115200 ≠ 9600` sau khi đổi `Serial2.begin(9600)` trên ESP32) hiển thị đồng thời trên cáp 3D (`⚠ Lệch baud`), trong bảng thuộc tính dây, và trên thanh trạng thái dưới:**
   - `web-ui/ui_g2_baud_mismatch.png`
4. **Cảnh báo thiếu dây GND chung live sau khi xóa dây `w3` hiển thị đồng thời trên cáp 3D (`⚠ Thiếu GND`) và trên thanh trạng thái dưới:**
   - `web-ui/ui_g2_no_gnd.png`

---

## 5. Sửa sau nghiệm thu — G-G2-1 (2026-11-27)

### Nguyên nhân & Thay đổi
- **File sửa:** `web-ui/app.js`, `web-ui/tests/test_g2_links.py`.
- Theo dõi đúng chuỗi cảnh báo/lỗi do kiểm tra hệ thống G2 ghi vào `#compiler-log` (`lastSystemCheckLogText` qua tùy chọn `{ fromSystemCheck: true }` của `setCompilerLog()`) và `#status-detail` (`lastSystemCheckStatusText`).
- Khi `/api/project/system` trong `scheduleSystemCheck()` (hoặc `analyzeProject()` / quay về 1 board) trả về không còn lỗi và không còn cảnh báo, `clearSystemCheckFeedback()` chỉ xóa/đặt lại đúng thông điệp G2 cũ đã ghi trước đó trên `#status-detail` và `#compiler-log` (gỡ luôn class `has-warning`/`has-error`), tuyệt đối không xóa log build hay các thông điệp khác do `/api/run` ghi.

### Lệnh kiểm tra & Kết quả thực tế (tuần tự, 0 tiến trình dư)
```powershell
node --check web-ui/app.js
bridge\.venv\Scripts\python.exe -m py_compile web-ui\tests\test_g2_links.py
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
bridge\.venv\Scripts\python.exe -u web-ui\tests\test_g2_links.py . web-ui
bridge\.venv\Scripts\python.exe -u coordination\g1_accept_final.py . C:\Users\USER\Downloads\Final.zip $env:TEMP\vhal-g2-fix1
```
- `node --check web-ui/app.js` & `py_compile`: `SYNTAX OK` (exit `0`).
- `web-ui/tests/test_g2_links.py`: **12/12 PASS (0 SKIP)**, exit `0`, 0 lỗi JS:
  - `G-G2-1` (`PASS`): Nối 2 dây UART trước (`PA9 → GPIO16`, `GPIO17 → PA10`) → hiện `"Thiếu dây GND"` ở `#status-detail`, `#compiler-log`, và `#system-link-status-pill` (`before=True`) → nối `PB0 → GPIO27` rồi nối **GND sau cùng** → `after={'sd': '', 'cl': 'Hệ thống nhiều board và dây nối hợp lệ.', 'pillHidden': True, 'hasWarnCls': False}`.
  - `G2-5` (`PASS`): Xóa dây GND → cảnh báo thiếu GND → bấm **Undo** → xóa sạch ở cả 3 chỗ (`cleared={'sd': '', 'cl': 'Hệ thống nhiều board và dây nối hợp lệ.', 'pillHidden': True}`).
- `coordination/g1_accept_final.py`: **19/19 passed** (exit `0`), 0 lỗi JS.
- Tiến trình dư sau chạy: **0** (`uvicorn`, `renode`, `qemu`, `firmware`, `chrome --remote-debugging-port`).
