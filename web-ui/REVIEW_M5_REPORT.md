# Báo cáo triển khai Giai đoạn M5 — `web-ui/` (Gemini)

> Đối chiếu: `coordination/BRIEF_M5_GEMINI.md`, `PROJECT_SPEC.md` mục 40 (40.6 & 40.8), `web-ui/REVIEW_M5_CONTRACT.md` mục 7.
> Phạm vi sửa: chỉ trong `web-ui/`, không hardcode danh sách board cố định, đọc `family` / `layout` / `uarts` / `cans` / `specs` từ profile `/api/boards`.

---

## 1. Tệp đã sửa và tạo

1. **`web-ui/app.js`**
   - Mở rộng `BOARD_FAMILY_GROUPS` thêm `stm32g0` (`STM32G0`) và `stm32g4` (`STM32G4`) đặt ngay **sau** `stm32f1`; tổng quát hóa `getBoardFamilyGroupKey()` theo bảng `BOARD_FAMILY_GROUPS`.
   - Bổ sung `BOARD_HINTS` và `BOARD_SPECS_TABLE` (nhãn MCU, `clockNote`, `ramDetail` CCM, ghi chú) cho `stm32g0`/`stm32g4` (`nucleo_g071rb`, `nucleo_g431rb`, `nucleo_g474re`); `getBoardSpecsMeta()` tiếp tục đọc động `specs.flash_kb`, `specs.ram_kb`, `specs.clock_mhz`, `specs.adc_bits`, `specs.unsimulated`.
   - Cập nhật `getBlankStarterCode()` theo `family`: sinh `#include "stm32g0xx_hal.h"` / `"stm32g4xx_hal.h"` kèm `SystemClock_Config()` dùng HSI16 16 MHz (`RCC_PLL_NONE`, không PLL, không boost) và `Error_Handler()` khớp mẫu `c-runtime/examples/nucleo_g071rb/01_blink.c` & `nucleo_g431rb/01_blink.c`.
   - Bổ sung từ khóa Ctrl+K (`buildCommandPaletteEntries`): `g0`, `g071`, `stm32g0`, `g4`, `g431`, `g474`, `stm32g4`, `nucleo`, `fdcan`, `lpuart` (tự nhận thêm `lpuart`/`fdcan` từ `prof.uarts`/`prof.cans`).
   - Inspector cho `can_xcvr`: lọc bỏ chân `link: true` / `isExternalBusPin` (`CANH`/`CANL`) khỏi dropdown chân MCU; gắn nhãn chân TXD/RXD từ `prof.cans` (VD `PA12 (FDCAN1_TX)`, `PA11 (FDCAN1_RX)`).

2. **`web-ui/wiring.js`**
   - Cập nhật `boardShortDescVi()`, `boardFamilySubLabel()`, `_thumbMetaForItem("board")` (badge `G0` / `G4`), `stmFamilyRank()` (`stm32g0` = 3, `stm32g4` = 4, xếp sau `stm32f1`) và `extraKeys` tìm kiếm Palette trái (`g0`, `g071`, `stm32g0`, `g4`, `g431`, `g474`, `stm32g4`, `fdcan`, `lpuart`).
   - Lọc bỏ chân `link: true` (`CANH`/`CANL`) ở danh sách chân bảng Đấu dây và `_autoWireDraft()`.
   - `_makePinSelect()`: hiển thị nhãn khối CAN từ `prof.cans` cho `can_xcvr` (VD `PA12 (FDCAN1_TX)`).
   - `_autoWireDraft()`: với `can_xcvr`, ưu tiên chọn cặp `(tx, rx)` đầu tiên của controller CAN còn trống trong `profile.cans` (VD `PA12`/`PA11` của `FDCAN1`, transceiver thứ hai chọn `FDCAN2` trên G474).

3. **`web-ui/config.js`**
   - `inferPeriphFromSignal()`: nhận `LPUART\d+` → `kind: "uart"` và `(FD)?CAN\d+` → `kind: "can"`; thêm ghi chú hiển thị cho thẻ ngoại vi `kind: "can"`.
   - `_renderClockView()`:
     - Nhận diện `stm32g0` / `stm32g4` (theo `prof.family` hoặc `tree.chip`).
     - Ô `#cfg-clock-p` gắn nhãn `PLL R (PLLR)` và `data-pll-role="pllr"` cho L4/G0/G4 (giữ khóa JSON `p`).
     - Mặc định M/N/P/AHB/APB đọc từ `tree.config` với fallback hợp lệ theo chip (G0 `1/8/2`, G4 `4/85/2`, L4 `1/10/2`).
     - Thêm checkbox `#cfg-clock-boost` (chỉ G4) gửi `clock.boost` (và cập nhật ngay khi bật/tắt).
     - Gọi `this.render()` ngay sau `await this.fetchClockTree(...)` ở cả hai nút `#btn-cfg-clock-apply-mhz` và `#btn-cfg-clock-apply-pll`.
     - Ẩn ô `Chia APB2`, thẻ `PCLK2`/`TIMCLK2` và dòng `PCLK2` trong bảng So sánh khi `pclk2 === null` (G0 chỉ có 1 bus APB).
     - Hiển thị `.config-clock-err[data-clock-error="clock_boost"]` đồng nhất với `clock_over` (hỗ trợ class `.is-warn` nếu `level === "warning"`).
   - `_renderPeriphView()`: cập nhật danh sách timer APB2 của STM32G4 gồm `TIM1, TIM8, TIM15, TIM16, TIM17, TIM20`; trên STM32G0 mọi timer dùng `TIMCLK` chung.

4. **`web-ui/board.js`**
   - `_profileOnboardLeds()`: mở rộng fallback nhận `/^LD\d+$/` (bảo vệ `LD4` của G071 kể cả khi thiếu `kind`).
   - `_profileOnboardButtons()`: bổ sung chuỗi fallback `active_low`: `layout.parts[].active_low` → `wiring.buttons[].active_low` → `buttons[].default_active_low`.

5. **`web-ui/scene3d.js`**
   - Mở rộng fallback LED `/^LD\d+$/` khi có `bp.pin` ở cả nhánh 3D (`isLedPart`) và nhánh 2D `onboardLeds()`.
   - Bổ sung chuỗi fallback `active_low` (`bp.active_low` → `wiring.buttons` → `buttons[].default_active_low`) cho nút trên board (`cap.userData.activeLow`, tooltip 3D).
   - `_updatePinHighlights()`: khi kéo dây từ `TXD`/`RXD` của `can_xcvr` trên STM32 có `prof.cans`, tô sáng đúng các chân CAN TX/RX hợp lệ từ `prof.cans`.

6. **`web-ui/projectStore.js`**
   - Thêm phương thức trợ giúp `getCanPinLabels(prof, pinName, role)` đọc động từ `prof.cans` (dùng chung cho Inspector, bảng Đấu dây và highlight 3D).

7. **`web-ui/partinfo.js`**
   - Cập nhật mục `can_xcvr`: bổ sung thông tin STM32G4 FDCAN (`FDCAN1..3`, API `HAL_FDCAN_AddMessageToTxFifoQ`, chỉ khung classic DLC ≤ 8, cảnh báo `fdcan_fd_unsupported`) và ghi rõ `G071 không có bộ CAN`.

8. **`web-ui/tests/test_m5_boards.py`** *(tạo mới)*
   - Kiểm thử CDP tự động 6 nhóm ca (M5-1..M5-6) theo đúng selector/hook mục 7 của `web-ui/REVIEW_M5_CONTRACT.md`:
     - **M5-1:** `<optgroup data-board-family="stm32g0|stm32g4">` sau `stm32f1`, Palette trái (`G0`/`G4`) và Ctrl+K (`g0`, `g071`, `g4`, `g431`, `g474`, `fdcan`, `lpuart`, `nucleo`).
     - **M5-2:** Starter code (`stm32g0xx_hal.h` / `stm32g4xx_hal.h`, `SystemClock_Config` HSI16 `RCC_PLL_NONE`), hook `boardModelId() === "nucleo64"`, `onboardLeds()` (1 LED `LD4`/`LD2` chân `PA5`), B1 `data-active-low` (G071 `"true"`, G4 `"false"`), Modal Thông tin board (`specs`).
     - **M5-3:** Serial mặc định `USART2` (G071) / `LPUART1` (G431/G474) ở Inspector & Wiring; H2 Ngoại vi `#btn-cfg-add-default-uart` (`+ Bật LPUART1`) tạo thẻ `.config-card[data-periph-name="LPUART1"][data-periph-kind="uart"]`.
     - **M5-4:** H2 Clock: `#cfg-clock-p[data-pll-role="pllr"]` nhãn `PLL R (PLLR)`, G0 ẩn APB2/PCLK2/TIMCLK2 (64 MHz hợp lệ, 70 MHz → `clock_over`), G4 `#cfg-clock-boost` (170 MHz tắt boost → `clock_boost`, bật boost → hết lỗi, 180 MHz → `clock_over`).
     - **M5-5:** Chạy `01_blink` trên `nucleo_g071rb` → Serial in `01_blink`, LED `LD4` (`PA5`) sáng nháy.
     - **M5-6:** `can_xcvr` trên `nucleo_g474re`: lọc `CANH`/`CANL` (`link: true`) khỏi dropdown, nhãn `PA12 (FDCAN1_TX)` / `PA11 (FDCAN1_RX)` / `FDCAN2_TX` / `FDCAN3_TX`, auto-wire chọn cặp `PA12`/`PA11`, `formatPinFunction('PA12')` hiện `FDCAN1 TX`, `partinfo` nhắc `FDCAN` và `G071`, và 0 lỗi JS console/runtime.

---

## 2. Kết quả kiểm tra

- `node --check` trên cả 7 tệp JS đã sửa (`app.js`, `wiring.js`, `config.js`, `board.js`, `scene3d.js`, `projectStore.js`, `partinfo.js`): **ĐẠT (0 lỗi cú pháp)**.
- `python -m py_compile web-ui/tests/test_m5_boards.py`: **ĐẠT**.
- Kiểm tra nhanh đối chiếu `c-runtime/boards/boards.json`, `c-runtime/project/config.py` (`clock_tree`, `pin_choices`): xác nhận khớp cấu trúc `cans`, `uarts`, `layout.parts`, `pclk2: null` (G0), `clock_boost` / `clock_over` (G4).
- `web-ui/tests/test_m5_boards.py` (test CDP Chrome dài): **chưa chạy — cần Claude chạy** theo quy tắc `AGENTS.md` mục 5.

---

## 3. Điểm lệch so với brief / hợp đồng

- **Không có điểm lệch.** Mọi selector, hook, nhãn, hành vi đều bám sát `PROJECT_SPEC.md` mục 40.6 & 40.8 và `coordination/BRIEF_M5_GEMINI.md`.

---

## 4. Lưu ý / lỗi nhỏ thấy ở phần của agent khác (không tự sửa)

1. **`c-runtime/project/config.py` (`clock_tree`):** khi gọi `clock_tree("nucleo_g431rb", {"sysclk_mhz": 180})` (không giải được PLL nguyên), dict trả về thiếu khóa `"chip": "g4"` và `"reset_mhz": 16` (các trường hợp hợp lệ đều có). Phía `web-ui/config.js` đã phòng vệ bằng cách đọc `prof.family` trước nên không ảnh hưởng hiển thị, nhưng nên thống nhất trả `"chip"` ở cả nhánh lỗi.
2. **`c-runtime/boards/boards.json`:** 3 board M5 hiện không đặt khóa `clock` cấp board (giá trị `null`); `clock_tree()` vẫn trả `reset_mhz: 16` nên UI hoạt động bình thường.

---

## 5. Vòng sửa R1 (theo `coordination/M5_FAILS_GEMINI_R1.md`)

### Nguyên nhân gốc
1. **M5-3 (`#btn-cfg-add-default-uart` không xuất hiện trên `nucleo_g474re` + `01_blink`):**
   - Trong `web-ui/config.js` (`_renderPeriphView`), nút `#btn-cfg-add-default-uart` (`+ Bật LPUART1 (115200 baud)`) chỉ hiện khi `!periphMap.has(defaultUart)`.
   - Khi test chọn board `nucleo_g474re` qua `#board-select`, UI tự nạp ví dụ `01_blink.c`, mà ví dụ này đã gọi `MX_LPUART1_UART_Init()`, nên `config_report` trả sẵn `LPUART1` trong `nodeRep.periph` → thẻ `LPUART1` đã hiển thị từ code và nút thêm mặc định không hiện (đúng hành vi UI).
   - Ngoài ra, phát hiện thêm nguy cơ race condition nhỏ trong `VhalConfigController.clearForNewProject()` chưa hủy `checkTimer` và chưa tăng `checkSeq` khi chuyển sang dự án trắng mới.
2. **M5-6 (`formatPinFunction(PA12)` trả `can · [OBJECT OBJECT]`):**
   - Chữ ký thật của hàm `ProjectStore.formatPinFunction` (`web-ui/projectStore.js:2089`) là `formatPinFunction(nodeId, pinName, partSlot = null, preferredKind = null)`. Toàn bộ caller trong UI (`app.js`, `scene3d.js`, `wiring.js`, `workbench2d.js`) đều truyền đúng thứ tự tham số và trả đúng `PA12 · FDCAN1 TX` (đã kiểm tra đơn vị trên toàn bộ 23 board × mọi chân trong `boards.json`: 0 lỗi).
   - Lỗi xuất phát từ dòng 676 của `web-ui/tests/test_m5_boards.py` gọi nhầm tham số `st.formatPinFunction('PA12', st.profile, 'can')` (truyền object `st.profile` vào `pinName` và `'can'` vào `partSlot`).

### Thay đổi đã thực hiện (chỉ trong `web-ui/`)
1. **`web-ui/config.js`:**
   - Bổ sung `clearTimeout(this.checkTimer); this.checkSeq += 1;` trong `clearForNewProject()` để tránh phản hồi `/api/project/config` đang bay từ board/ví dụ trước ghi đè trạng thái dự án trắng mới.
2. **`web-ui/tests/test_m5_boards.py`:**
   - **M5-3:** giữ kiểm tra Serial mặc định (`USART2` trên G071, `LPUART1` trên G431/G474) ở Inspector & bảng Đấu dây; kiểm tra thẻ `LPUART1` nhận từ code trên `01_blink.c`; sau đó tạo dự án trắng mới (`#btn-open-menu` → `#btn-project-new` → `placeBoard('nucleo_g474re')`, starter chưa có UART) → mở H2 Ngoại vi kiểm tra nút `#btn-cfg-add-default-uart` (`+ Bật LPUART1`), bấm bật và xác nhận tạo `pinout.json` với `periph.LPUART1.baud === 115200` + thẻ `.config-card[data-periph-name="LPUART1"][data-periph-kind="uart"]`.
   - **M5-6:** sửa lời gọi thành đúng chữ ký `st.formatPinFunction('main', 'PA12', null, 'can')`, bổ sung kiểm tra lời gọi mặc định của tooltip 3D/2D `st.formatPinFunction('main', 'PA12')` (`"PA12 · FDCAN1 TX"`) và `st.formatPinFunction('main', 'PA11', null, 'can')` (`"PA11 · FDCAN1 RX"`).

### Kiểm tra sau R1
- `node --check web-ui/config.js web-ui/projectStore.js web-ui/wiring.js web-ui/app.js web-ui/board.js web-ui/scene3d.js web-ui/partinfo.js`: **ĐẠT (0 lỗi)**.
- `bridge\.venv\Scripts\python.exe -m py_compile web-ui/tests/test_m5_boards.py`: **ĐẠT**.
- Test đơn vị Node trên `web-ui/projectStore.js` với `c-runtime/boards/boards.json` (23 board, mọi chân, mọi `preferredKind`): `PA12` → `PA12 · FDCAN1 TX`, `PA11` → `PA11 · FDCAN1 RX`, `PA2` G474 → `PA2 · LPUART1 TX`, `PA2` G071 → `PA2 · USART2 TX`, 0 chuỗi `object`, `can_xcvr` auto-wire → `PA12`/`PA11`.
- `web-ui/tests/test_m5_boards.py` (test CDP Chrome dài): **chưa chạy — cần Claude chạy lại** theo quy tắc `AGENTS.md` mục 5.

---

## 6. Vòng sửa R2 (theo `coordination/M5_FAILS_GEMINI_R2.md`)

### Nguyên nhân gốc (đã tái hiện 1-1 bằng test Node trên `ProjectStore` + `WiringEditor` với `boards.json`)
1. **Lý do ra đúng `PA12` / `PB1` trên `nucleo_g474re` + `01_blink`:**
   - Khi mở board `nucleo_g474re` (cũng như `nucleo_g431rb`, `nucleo_l476rg`, `nucleo_f446re`, `esp32_*`), bảng đấu dây mặc định `board.wiring` có sẵn 30 kết nối mẫu, trong đó chiếm toàn bộ chân CAN RX của mọi bộ điều khiển (`PA11` bị `servo`, `PB8`/`PB9` bị `I2C1`, `PB12`/`PB13` bị `hcsr04`, `PA15` bị `rgb`, `PB4` bị `buzzer`, `PA8` bị `leds`, `PB3` bị `buttons`).
   - Hàm `pickPair` cũ trong `web-ui/wiring.js:_autoWireDraft` yêu cầu cả TX lẫn RX đều không nằm trong `used`. Do đó cả `pickPair(true)` lẫn `pickPair(false)` đều trả `null`, khiến `_autoWireDraft` rơi xuống vòng fallback `_firstFreePinForNeed` (không biết `profile.cans`) và nhặt 2 chân GPIO trống đầu tiên là `PA12` và `PB1`.
2. **Hai lỗ hổng liên quan trong UI:**
   - `ProjectStore.addInstance('can_xcvr')` (không truyền `pins`, dùng chung cho Part Library / Ctrl+K / Nhân bản) trước đây chưa gán cặp chân CAN mặc định từ `profile.cans`.
   - `ProjectStore.setInstancePinsBatch()` trước đây chỉ ghi vào `inst.draft` rồi gọi `_tryPromoteDraft()`, nên khi linh kiện đã được nối (`inst.slot !== null`, ví dụ bấm nút `⚡ Tự nối tín hiệu` trong Inspector để sửa cặp chân lệch `PA12`/`PB1`) thì lệnh không cập nhật `vhal.wiring`.

### Thay đổi đã thực hiện (chỉ trong `web-ui/`)
1. **`web-ui/projectStore.js`:**
   - Thêm 3 phương thức dùng chung ngay cạnh `getCanPinLabels()`:
     - `findCanControllerForPair(txd, rxd, prof)`: kiểm tra cặp `(txd, rxd)` có thuộc **cùng một** bộ CAN trong `prof.cans` không.
     - `isValidCanPinPair(inst, targetNodeId)`: kiểm tra chân hiện tại của `can_xcvr` có hợp lệ cùng bộ điều khiển trên node tương ứng không.
     - `pickCanPinPair(inst, targetNodeId)`: chọn cặp `{ txd, rxd, controller }` luôn cùng một bộ điều khiển từ `prof.cans`:
       - Nếu `curTxd` thuộc bộ X nhưng `curRxd` không thuộc RX của X (hoặc ngược lại, hoặc 1 chân không phải chân CAN) → coi như chưa nối và chọn lại cặp mới.
       - Nếu đã nối đúng cặp cùng bộ X mà chưa trùng controller với `can_xcvr` khác → giữ nguyên.
       - Xếp hạng ứng viên theo ưu tiên: (1) controller chưa dùng bởi `can_xcvr` khác → (2) không đụng chân của `can_xcvr` khác → (3) ít va chạm nhất với chân đang dùng bởi linh kiện khác (`used`) → (4) thứ tự controller (`FDCAN1` → `FDCAN2` → `FDCAN3`) → (5) cặp theo chỉ số (`tx[0]/rx[0]`, VD `PA12`/`PA11`). Luôn trả về cặp cùng bộ điều khiển, không bao giờ rơi sang chân GPIO thường khi board có `cans`.
   - Cập nhật `addInstance()`: với `can_xcvr` không truyền `pins` (ở chế độ 1 board, hoặc chế độ nhiều board có chỉ định `node`), tự gán cặp mặc định từ `pickCanPinPair()` (`PA12`/`PA11` cho transceiver 1, `PB13`/`PB12` cho transceiver 2 trên G474/F446; trên board không có CAN như G071 giữ draft trống). Giữ draft ở chế độ nhiều board chưa chọn node để tương thích hoàn toàn với G3 (`test_g3_bus.py`).
   - Cập nhật `setInstancePinsBatch()`: hỗ trợ cập nhật trực tiếp vào `vhal.wiring` trong 1 bước Undo/Redo nguyên tử cả khi instance đã promote (`inst.slot !== null`).
2. **`web-ui/wiring.js`:**
   - `_autoWireDraft()`: đọc đúng `liveInst` và `profile` theo node (hỗ trợ cả đa board); với `can_xcvr` khi `profile.cans` không rỗng thì dùng `this.store.pickCanPinPair(liveInst, nid)` và `setInstancePinsBatch(...)`, không rơi xuống `_firstFreePinForNeed`.
   - Hàng bảng Đấu dây: hiển thị nút `Tự nối tín hiệu` (`data-wiring-action="autowire-${inst.id}"`) khi `isDraft || canNeedsFix` (cho phép bấm sửa 1 lần ngay cả khi `can_xcvr` đang bị nối lệch chân).
3. **`web-ui/app.js`:**
   - Nút Inspector `⚡ Tự nối tín hiệu`: truyền `store.getInstance(selInst.id) || selInst` và gắn `data-inspector-action="autowire"`.
4. **`web-ui/tests/test_m5_boards.py`:**
   - Cập nhật **M5-6**: chờ render đầy đủ Inspector & hàng Wiring; kiểm tra đồng thời 3 đường người dùng: (a) `addInstance('can_xcvr')` mặc định → `PA12`/`PA11`, (b) gỡ `rxd` thành draft → chờ và bấm nút `button[data-wiring-action="autowire-<id>"]` → `PA12`/`PA11`, (c) nối sai `rxd = PB1` → bấm nút Inspector `button[data-inspector-action="autowire"]` → sửa lại đúng `PA12`/`PA11`.

### Kiểm tra sau R2
- `node --check web-ui/projectStore.js web-ui/wiring.js web-ui/app.js` + `py_compile web-ui/tests/test_m5_boards.py`: **ĐẠT (0 lỗi)**.
- Test đơn vị Node ngắn (21/21 ca đạt):
  - `nucleo_g474re`, `nucleo_g431rb`, `nucleo_l476rg`, `nucleo_f446re` (cả bảng dây mặc định `01_blink` lẫn dự án trống): `addInstance('can_xcvr')` và `_autoWireDraft` đều ra `PA12`/`PA11`.
  - Transceiver thứ 2 (`addInstance` & `duplicateInstance`) trên G474/F446 → `PB13`/`PB12` (`FDCAN2`/`CAN2`).
  - Sửa cặp lệch trên instance đã nối (`PA12`/`PB1`, `PB1`/`PA11`, `PA12`/`PB12` khác bộ) + Undo/Redo nguyên tử → sửa về `PA12`/`PA11`.
  - Nối dở hợp lệ (`txd=PB13`) → hoàn thiện `PB13`/`PB12`; nối dở không hợp lệ (`txd=PB1`) → bỏ qua và chọn `PA12`/`PA11`.
  - Toàn bộ 12 board có `cans` trong `boards.json` (cả mặc định lẫn trống): 100% ra cặp cùng bộ điều khiển.
  - Board không có CAN (`nucleo_g071rb`): giữ draft trống, không gán chân GPIO bừa.
  - Chế độ đa board (`nucleo_f446re` + `nucleo_g474re`): giữ draft khi chưa chỉ định node (tương thích G3), `_autoWireDraft` nối `PA12`/`PA11` trên node đang chọn.
- `web-ui/tests/test_m5_boards.py` (test CDP Chrome dài): **chưa chạy — cần Claude chạy lại** theo quy tắc `AGENTS.md` mục 5.
