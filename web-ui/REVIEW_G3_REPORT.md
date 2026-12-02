# Báo cáo Giai đoạn G3 — Phần Giao diện (`web-ui/`)

## 1. Phạm vi & Trạng thái nền (Backend Probe)

Chỉ chỉnh sửa và bổ sung tệp trong `web-ui/`, giữ nguyên hành vi G2/G1/F1–F7 và không sửa các script trong `coordination/`, `bridge/`, hay `c-runtime/`.

Kiểm tra thực tế trực tiếp từ `bridge.server:app` trước khi chạy `web-ui/tests/test_g3_bus.py`:
- `GET /api/boards`: đã có `i2cs` và `cans` (`i2cs=True`, `cans=True`).
- `GET /api/parts`: đã có `can_xcvr` (`can_xcvr_api=True`, tổng `31` linh kiện).
- `GET /api/examples`: đã có `03_i2c_slave/` (`ex_03_i2c=True`) và `04_can_bus/` (`ex_04_can=True`).
- `POST /api/project/system`: nhận dạng và kiểm tra dây `can` nối bằng đầu `part` (`runtime_g3=True`).
- Live WebSocket (`link_status` + `bus_log`): hoạt động đầy đủ cho cả I2C và CAN.

---

## 2. Các tệp đã sửa / thêm trong `web-ui/`

1. **`web-ui/projectStore.js`**
   - Bổ sung fallback catalog `can_xcvr` (nhóm `module`, `key: "can"`, `shape: "list"`, `max: 2`, `feature: "can"`, chân `txd/rxd/vcc/gnd/canh/canl`, thuộc tính `chip`: `sn65hvd230` | `tja1050`) và ghép bổ sung trong `setCatalog()` nếu server cũ chưa có.
   - Bổ sung `isExternalBusPin()`, loại `CANH`/`CANL` khỏi danh sách chân nội bộ gắn lên board; thêm `"can"` vào `F6_OMIT_WHEN_EMPTY_KEYS`.
   - Mở rộng `formatPinFunction(nodeId, pinName, partSlot, preferredKind)` để đọc vai trò I2C từ `/api/boards → i2cs` (kèm dự phòng `wiring.i2c` / `i2c_buses`), vai trò CAN từ `cans`, và đầu linh kiện (`partSlot`).
   - Hỗ trợ đầu dây `{"node", "part", "pin"}` qua `_normalizeLinkEnd()`, `_linkEndKey()`, `addBoardLink()`, `serializeSystemJson()`, `syncFromSystemExternal()`, `links()`, `getLinkWarnings()`, và tự xóa/dịch chỉ số `part` khi `removeInstance()`.

2. **`web-ui/partinfo.js`**
   - Bổ sung tài liệu hướng dẫn (`VhalPartInfo.can_xcvr`) cho Transceiver CAN (SN65HVD230 / TJA1050), chân cắm, STM32 CAN1 & ESP32 TWAI và lưu ý điện trở kết thúc 120 Ω / dây chung GND.

3. **`web-ui/parts3d.js`**
   - Thêm `buildCanTransceiver(partDef, inst)` dựng mô hình 3D mạch transceiver CAN (PCB 24×16 mm, IC SOIC-8, điện trở kết thúc 120 Ω, header 4 chân `TXD/RXD/VCC/GND` và cầu đấu vít 2 cực `CANH` vàng / `CANL` xanh lá) và đăng ký `can_xcvr` vào `PARTS3D_REGISTRY`.

4. **`web-ui/scene3d.js`**
   - Tô màu `canh` (`0xeab308`), `canl` (`0x22c55e`) và gắn metadata `isBusPin` / `busPinName`.
   - Nâng cấp dựng dây 3D (`_rebuildWires`), highlight chân (`_updatePinHighlights`), dây xem trước, click nối dây (`_handlePinClick`) hỗ trợ nối `CANH ↔ CANH` và `CANL ↔ CANL` giữa transceiver của hai board (vẫn từ chối nối chéo board cho chân linh kiện thường như LED).
   - Hiển thị tooltip/huy hiệu trạng thái `bitrate_mismatch`, `nack`, `timeout`, `no_ack`, `incomplete` (tô đỏ dây theo tiền tố `dây '<id>'` từ `/api/project/system`) và hỗ trợ `window.__vhalScene3d.screenPos({ inst, role: "canh" })` & `screenPos({ link })`.

5. **`web-ui/workbench2d.js` & `web-ui/wiring.js`**
   - `workbench2d.js`: giải tọa độ đầu `end.part` trên mặt bàn 2D, màu mặc định vàng/xanh lá cho CANH/CANL và trạng thái lỗi/cảnh báo G3.
   - `wiring.js`: hiển thị nhãn `Bus · I2C`, `Bus · CAN`, bộ đếm giao dịch/khung, huy hiệu `bitrate_mismatch`/`nack`/`timeout`/`no_ack`/`incomplete` trong mục `"Dây giữa các board"`.

6. **`web-ui/index.html`, `web-ui/styles.css`, `web-ui/app.js`**
   - Thêm tab **`⇅ Bus`** (`#dock-tab-bus`, `#dock-pane-bus`) cạnh `⌘ Serial` với bộ chọn bus (`#bus-select`), lọc theo node (`#bus-filter-node`), lọc ID/địa chỉ hex (`#bus-filter-addr`), nút `⏸ Tạm dừng` / `▶ Tiếp tục`, `✕ Xóa`, bộ đếm mục và huy hiệu `dropped` (`#bus-dropped-badge`), giới hạn 2000 mục/bus.
   - Trong `app.js`:
     - Xử lý WS `case "bus_log"` (`ingestBusLog` cộng dồn `msg.dropped` theo từng đợt), đồng bộ từ `link_status`, hàm `openBusMonitorFor(busId)`, xóa sạch khi tạo dự án mới (`resetBusLogs()`), và hook `window.__vhalBus` (`items(busId)`, `buses()`, `dropped(busId)`, `selectedBus()`, `isPaused()`, `clear()`).
     - Nâng cấp bảng thuộc tính dây hiển thị chi tiết `link_status.bus` (I2C: `Master`, `Slave (0x42)`, `Giao dịch`, `NACK`; CAN: `Node CAN`, `bitrate`, `TEC`, `Khung CAN`, nút `⇅ Xem <busId> trong tab Bus`) và vai trò chân I2C/CAN từ `/api/boards`.
     - Sửa đồng bộ khởi tạo (`bootReadyPromise` cho `window.__vhalStudio.placeBoard` và giữ board nếu đã đặt trước khi `loadBoardsAndExamples()` hoàn tất).
   - Nâng cấp query cache-buster `?v=g2` → `?v=g3` trong `index.html`.

7. **`web-ui/tests/test_g3_bus.py` & `web-ui/tests/test_f6_parts.py`**
   - Tạo mới `web-ui/tests/test_g3_bus.py` (26 kiểm tra theo §25.5 & §25.6, dùng bridge thật + Chrome CDP SwiftShader + chuột/phím thật).
   - Cập nhật 2 ngưỡng `== 30` → `>= 30` trong `web-ui/tests/test_f6_parts.py` (dòng 321 và 598) do danh mục G3 có `can_xcvr` nâng tổng số lên 31 linh kiện.

---

## 3. Lệnh kiểm thử & Kết quả thực tế (chạy tuần tự)

Tất cả các kiểm tra dưới đây được chạy tuần tự sau khi xác nhận không có tiến trình `uvicorn`/`renode`/`qemu`/`firmware.exe`/`pytest`/`chrome --remote-debugging-port` của agent khác.

### Nhóm 1 — Chạy sau chỉnh sửa cuối cùng (`parts3d.js` + `test_f6_parts.py`)

| Bộ test | Lệnh chạy | Kết quả | Exit |
| --- | --- | --- | --- |
| G3 UI + Bus live | `bridge\.venv\Scripts\python.exe web-ui/tests/test_g3_bus.py . web-ui` | **26/26 PASS (0 FAIL, 0 SKIP)** | `0` |
| F6 parts UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f6_parts.py . web-ui` | **7/7 PASS (0 SKIP)** | `0` |
| F2 3D & GLB | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f2_scene3d.py . web-ui` | **17/17 passed** | `0` |

### Nhóm 2 — Hồi quy `coordination/` & `web-ui/tests/` (chạy ngay trước 1 dòng đăng ký `PARTS3D_REGISTRY` trong `parts3d.js`, sau sửa cuối của `app.js`)

| Bộ test | Lệnh chạy | Kết quả | Exit | Ghi chú |
| --- | --- | --- | --- | --- |
| G2 links UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_g2_links.py . web-ui` | **12/12 PASS (0 SKIP)** | `0` | Toàn bộ ca live UART + GPIO + baud mismatch + GND + 409 |
| G1 multi-board UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_g1_multiboard.py . web-ui` | **18/18 PASS** | `0` | |
| F7 Studio UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f7_studio.py . web-ui` | **25/25 passed** | `0` | |
| F5 parts UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f5_parts.py . web-ui` | **12/12 PASS (0 SKIP)** | `0` | |
| F4 free-form 3D UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f4_workbench.py . web-ui` | **14/15 passed** | `1` | Chỉ `F4-7b` đo `28 FPS` vs ngưỡng `30 FPS` trên CPU SwiftShader (cùng kịch bản ở `coordination/f4_accept_final.py` đạt `40 FPS`, `36/36 passed`) |
| F3 feeder device UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f3_device.py . web-ui` | **10/10 passed** | `0` | |
| F1 workbench UI | `bridge\.venv\Scripts\python.exe web-ui/tests/test_f1_workbench.py . web-ui` | **13/13 passed** | `0` | |
| `g2_accept_final` | `bridge\.venv\Scripts\python.exe coordination/g2_accept_final.py . - "$env:TEMP\g3_reg_g2_v2"` | **24/24 passed** | `0` | Không sửa script `coordination/` |
| `g1_accept_final` | `bridge\.venv\Scripts\python.exe coordination/g1_accept_final.py . - "$env:TEMP\g3_reg_g1_v2"` | **19/19 passed** | `0` | Không sửa script `coordination/` |
| `f7_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f7_accept_final.py . - "$env:TEMP\g3_reg_f7_v2"` | **22/22 passed** | `0` | Không sửa script `coordination/` |
| `f6_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f6_accept_final.py . - "$env:TEMP\g3_reg_f6_v2"` | **18/18 passed** | `0` | Không sửa script `coordination/` |
| `f5_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f5_accept_final.py . - "$env:TEMP\g3_reg_f5"` | **17/17 passed** | `0` | Không sửa script `coordination/` |
| `f4_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f4_accept_final.py . "C:\Users\USER\Downloads\Final.zip" "$env:TEMP\g3_reg_f4"` | **36/36 passed** | `0` | SwiftShader 40 FPS |
| `f3_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f3_accept_final.py . "C:\Users\USER\Downloads\Final.zip" "$env:TEMP\g3_reg_f3"` | **19/19 passed** | `0` | |
| `f2_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f2_accept_final.py . "C:\Users\USER\Downloads\Final.zip" "$env:TEMP\g3_reg_f2"` | **16/16 passed** | `0` | |
| `f1_accept_final` | `bridge\.venv\Scripts\python.exe coordination/f1_accept_final.py . "C:\Users\USER\Downloads\Final.zip" "$env:TEMP\g3_reg_f1"` | **21/21 passed** | `0` | |
| `f1_accept_combos` | `bridge\.venv\Scripts\python.exe coordination/f1_accept_combos.py . - "$env:TEMP\g3_reg_f1c"` | **7/7 passed** | `0` | |
| `ui_check` | `bridge\.venv\Scripts\python.exe coordination/ui_check.py .` | **59/59 passed** | `0` | Đạt 59/59 sau khi sửa `bootReadyPromise` |

Không có script nào trong `coordination/` cần Claude chỉnh sửa cho G3 (tất cả 11 script `coordination/` hiện có đều đạt 100%). Có thể bổ sung `coordination/g3_accept_final.py` ở bước nghiệm thu của Claude.

Kiểm tra tiến trình sau khi hoàn tất toàn bộ bài test: `LEFTOVER_PROCESSES=0`.

---

## 4. Ảnh chụp kiểm tra trực quan

1. `web-ui/ui_g3_can_wiring.png` — Hai board NUCLEO-F446RE gắn transceiver `SN65HVD230` (nhóm `Module khác`), dây `CANH` vàng và `CANL` xanh lá nối giữa hai transceiver bằng click chân 3D thật, kèm nhãn `⚠ Thiếu GND` và tooltip nguyên văn.
2. `web-ui/ui_g3_bus_tab.png` — Tab **`⇅ Bus`** cạnh `⌘ Serial` hiển thị bộ lọc bus, node, địa chỉ/ID hex, nút `Tạm dừng`/`Xóa` và bảng cột rõ ràng không tràn ngang ở `1366×768`.
3. `web-ui/ui_g3_bus_i2c.png` — Ví dụ `03_i2c_slave` đang chạy: bảng thuộc tính dây `w1` hiện `PB9 · I2C1 SDA / CAN1 TX ↔ GPIO21 · I2C0 SDA`, `Trạng thái chạy: ✓ Hoạt động (OK)`, `Bus: i2c-1`, `Master: main`, `Slave: esp32_1 (0x42)`, `Giao dịch: 28 · NACK: 15`; tab Bus hiện dòng `0x42` + `ACK`.
4. `web-ui/ui_g3_bus_can.png` — Ví dụ 3 board `04_can_bus` đang chạy: bảng thuộc tính `SN65HVD230 (can.0) · CANH`, `Bus: can-1`, 3 node CAN + TEC; tab Bus hiện khung `0x100` và heartbeat `0x700`.
5. `web-ui/ui_g3_bitrate_mismatch.png` — Đổi tốc độ `nucleo_2` sang 250 kbit/s: dây đổi màu cảnh báo kèm nhãn `⚠ Lệch bitrate`, bảng thuộc tính và thanh trạng thái hiện nguyên văn `"esp32_1 TWAI 500 kbit/s ≠ nucleo_2 CAN1 250 kbit/s: bus thật sẽ đầy khung lỗi"`.
6. `web-ui/ui_g3_missing_canl.png` — Xóa dây `CANL`: hiển thị nhãn `⚠ Thiếu CANL` trên dây và câu cảnh báo nguyên văn `"Bus CAN giữa main và nucleo_2 thiếu dây CANL: CAN là tín hiệu vi sai, cần đủ hai dây"`.
