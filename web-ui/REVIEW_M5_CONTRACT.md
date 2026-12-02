# Góp ý hợp đồng Giai đoạn M5 — STM32 G0 và G4: NUCLEO-G071RB, NUCLEO-G431RB, NUCLEO-G474RE (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 40 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `config.js`, `wiring.js`, `projectStore.js`, `board.js`, `scene3d.js`, `workbench2d.js`, `partinfo.js`) và `c-runtime/boards/boards.json` (mẫu `nucleo_l476rg`). Không sửa mã nguồn, không chạy test; tập trung vào các vị trí UI còn giả định họ `stm32f4`/`stm32l4`/`stm32f1`, khối `FDCAN1..3` trong G3 CAN/transceiver, `LPUART1` làm serial mặc định, cực tính nút `B1` theo profile, H2 Clock (`PLLR` qua trường `p` + lỗi `clock_boost`), các điểm mơ hồ cần chốt và selector/hook nghiệm thu.

---

## 1. Các vị trí `web-ui/` còn giả định họ `stm32f4` / `stm32l4` / `stm32f1` (ảnh hưởng `stm32g0` & `stm32g4`)

### 1.1. `web-ui/app.js`
- **`BOARD_FAMILY_GROUPS` (L748–756) & `getBoardFamilyGroupKey()` (L758–762):**
  - Hiện chỉ liệt kê 6 họ cố định (`avr`, `stm32f4`, `stm32l4`, `stm32f1`, `esp32`, `rp2`); mọi họ khác rơi vào `"other"` (`"Khác"`).
  - Hậu quả: `nucleo_g071rb` (`stm32g0`), `nucleo_g431rb` và `nucleo_g474re` (`stm32g4`) sẽ bị đẩy xuống nhóm `<optgroup label="Khác">` thay vì nhóm riêng **`STM32G0`** (`data-board-family="stm32g0"`) và **`STM32G4`** (`data-board-family="stm32g4"`).
  - Cần bổ sung `stm32g0` và `stm32g4` vào `BOARD_FAMILY_GROUPS` và tổng quát hóa `getBoardFamilyGroupKey()` nhận động mọi `fam` đã khai báo (hoặc tự tạo nhóm theo `family.toUpperCase()` nếu gặp họ STM32 mới).
- **`getBlankStarterCode(boardId)` (L3194–3220) — lỗi trực tiếp với M5:**
  - Hiện chỉ rẽ nhánh `stm32f4`, `stm32l4`, `stm32f1`; với `stm32g0` và `stm32g4` hàm sẽ rơi xuống fallback `#include "vhal.h"` thay vì `#include "stm32g0xx_hal.h"` / `#include "stm32g4xx_hal.h"`.
  - Đồng thời các nhánh STM32 cũ hiện chỉ có `HAL_Init()` + `while (1) { HAL_Delay(100); }` (chưa có `SystemClock_Config()`), trong khi §40.6 yêu cầu starter code cho G0/G4 có `SystemClock_Config` hợp lệ cho chip (xem §6.1).
- **`BOARD_HINTS` (L644–664):**
  - Chưa có gợi ý cho `stm32g0` / `stm32g4` (hoặc từng id `nucleo_g071rb`, `nucleo_g431rb`, `nucleo_g474re` — cần nêu rõ G071 dùng `LD4 = PA5`, `USART2 PA2/PA3`, không có CAN; G431/G474 dùng `LPUART1 PA2/PA3`, `FDCAN`, clock tới 170 MHz).
- **`BOARD_SPECS_TABLE` (L772–839):**
  - Chưa có thông tin bổ sung (`mcu`, `clockNote: "mặc định HSI16 16 MHz"`, `ramDetail` ghi chú CCM RAM nếu cần hiển thị chi tiết như F407) cho `nucleo_g071rb`, `nucleo_g431rb`, `nucleo_g474re`.
  - *(Đã tương thích tốt)*: `getBoardSpecsMeta()` (L851–927) và `openBoardInfoModal()` (L8756–8817) đã đọc động `specs.flash_kb`, `specs.ram_kb`, `specs.clock_mhz`, `specs.adc_bits`, `specs.unsimulated` (nhận cả mảng chuỗi lẫn chuỗi) và `prof.layout.parts` (`MCU.label`).
- **Ctrl+K Command Palette `buildCommandPaletteEntries()` (L11790–11800):**
  - Hiện chỉ có từ khóa cho `f401`, `f407`, `f411`, `f446`, `l476`, `f103`/`bluepill` (`nucleo`/`nucleo64` đã có sẵn ở L11793).
  - Cần bổ sung nhánh cho `stm32g0` / `stm32g4` với từ khóa: `g0`, `g071`, `stm32g0`, `stm32g071`, `mb1360`, `g4`, `g431`, `stm32g4`, `stm32g431`, `g474`, `stm32g474`, `mb1367`, `fdcan`, `lpuart`, `170mhz`, `64mhz`.

### 1.2. `web-ui/wiring.js`
- **`boardShortDescVi(board)` (L53–57):**
  - Trong nhánh `model === "nucleo64"`, mới rẽ `stm32l4` và `stm32f4`; cần bổ sung mô tả ngắn cho `stm32g0` (VD `"STM32G0 C/HAL · NUCLEO-64 (Cortex-M0+, 64 MHz)"`) và `stm32g4` (VD `"STM32G4 C/HAL · NUCLEO-64 (170 MHz, FDCAN)"`).
- **`boardFamilySubLabel(board)` (L80–90):**
  - Dòng L88 có fallback `if (fam.startsWith("stm32")) return fam.toUpperCase()` nên tự trả `"STM32G0"` / `"STM32G4"`; nên khai báo tường minh để nhất quán với `app.js`.
- **`_thumbMetaForItem("board", id)` (L334–338):**
  - Trong nhánh `nucleo64`, mới có badge `"L4"` và `"F4"`; mọi họ STM32 khác rơi về `"STM"`. Cần bổ sung badge `"G0"` và `"G4"` để dễ phân biệt trên Palette trái.
- **`_renderPartLibrary()` (L566–592):**
  - `stmFamilyRank(fam)` (L566–572) chỉ xếp hạng `stm32f4` (0), `stm32l4` (1), `stm32f1` (2), các họ khác cùng hạng `3` → thứ tự giữa `STM32G0` và `STM32G4` phụ thuộc thứ tự mảng `/api/boards`. Cần thêm hạng rõ ràng cho `stm32g0` và `stm32g4`.
  - Danh sách `extraKeys` tìm kiếm trên Palette trái (L580–588) thiếu từ khóa `g0`, `g071`, `g4`, `g431`, `g474`, `fdcan`, `lpuart`.

### 1.3. `web-ui/config.js` (H2 — Cấu hình chân, Clock & Ngoại vi)
- **`inferPeriphFromSignal(signal)` (L107–120) — lỗi với `LPUART1` và thiếu `FDCAN`:**
  - L109 dùng `/^(USART\d+|UART\d+)_/` → **không khớp `LPUART1_TX`/`LPUART1_RX`** (chi tiết ở §3).
  - Chưa có nhánh `^(FD)?CAN\d+_` cho tín hiệu CAN/FDCAN.
- **`_renderClockView()` (L1364–1753):**
  - L1367–1368 mới nhận diện `isL4 = fam === "stm32l4"` và `isF4 = fam === "stm32f4"`; chưa nhận `stm32g0` / `stm32g4` (hoặc đọc `tree?.chip === "g0" | "g4"`).
  - L1619–1628 dùng mặc định `m ?? 8`, `n ?? 180`, `p ?? 2`, `ahb ?? 1`, `apb1 ?? 4`, `apb2 ?? 2` (thông số F446) và L1633 gắn cứng nhãn `"PLL P"` cho mọi STM32 thay vì `"PLL R (PLLR)"` với L4/G0/G4 (chi tiết ở §5).
  - L1627–1642, L1700–1706 và `_renderCompareView()` L2068 luôn hiển thị cả `APB1` lẫn `APB2` (`PCLK1`, `PCLK2`, `TIMCLK1`, `TIMCLK2`), trong khi **STM32G0 chỉ có 1 bus APB duy nhất** (xem §5.3 & §6.2).
  - L1561–1569 (`btnApplyMhz`) và L1650–1666 (`btnApplyPll`) không gọi `this.render()` ngay sau `await this.fetchClockTree(...)` như nhánh `isRangeClock` (L1490), khiến preview cây xung nhịp và lỗi `clock_boost`/`clock_over` bị trễ nếu người dùng chưa có `pinout.json`.
- **`_renderPeriphView()` (L1937):**
  - `const isApb2Tim = /^TIM(1|8|9|10|11)$/i.test(item.name);` — giả định bản đồ timer của STM32F4. Trên STM32G4, các timer trên APB2 gồm **`TIM1, TIM8, TIM15, TIM16, TIM17, TIM20`** (`TIM15/16/17/20` đang bị tính nhầm theo `timclk1`). Trên STM32G0 mọi timer dùng chung một `TIMCLK`.

### 1.4. `web-ui/scene3d.js` & `web-ui/board.js` (LED `LD4` của NUCLEO-G071RB!)
- **`scene3d.js` L2291–2299 (`isLedPart`), L7951–7958 (`onboardLeds` 2D fallback) & `board.js` L3955–3962 (`_profileOnboardLeds`):**
  - Khi phần tử trong `layout.parts[]` không ghi tường minh `"kind": "led"`, nhánh fallback chỉ nhận `nameUpper === "LD2"` (hoặc `LED`, `LED_*`, `PC13*`), **không nhận `"LD4"`**!
  - Trên NUCLEO-G071RB (MB1360), LED người dùng tên là **`LD4`** (`PA5`). Nếu `boards.json` sao chép kiểu cũ của `nucleo_l476rg` (`{"name": "LD4", "pos": ..., "pin": "PA5", "label": "LD4"}` thiếu `"kind": "led"`), **`LD4` sẽ rơi vào nhánh vẽ chip IC đen trong 3D và biến mất khỏi `onboardLeds()` / Bảng mạch ảo!**
  - **Đề xuất 2 lớp bảo vệ:** `boards.json` ghi tường minh `"kind": "led"` cho `LD4`/`LD2` (và `kind` cho mọi phần tử `layout.parts[]`); đồng thời UI mở rộng fallback nhận `/^LD\d+$/` khi có `bp.pin`.

---

## 2. Tên khối CAN `FDCAN1..3` trong G3 CAN / Transceiver (`can_xcvr`)

### 2.1. Các phần UI đã đọc động theo `profile.cans` (không giả định tiền tố `CAN`)
- **`projectStore.js` L2170–2178 (`formatPinFunction`):** duyệt động `Object.entries(prof.cans)` → tự hiển thị đúng `PA12 · FDCAN1 TX`, `PA11 · FDCAN1 RX`, `PB8 · FDCAN1 RX`, `PB9 · FDCAN1 TX`, `PB12 · FDCAN2 RX`, `PB13 · FDCAN2 TX`, `PA15 · FDCAN3 RX`, `PB4 · FDCAN3 TX` trên tooltip 3D (`scene3d.js` L4767), tooltip 2D (`workbench2d.js` L337) và danh sách dây giữa board (`wiring.js` L1564).
- **`app.js` L9728–9737 (Inspector dây CAN):** in trực tiếp `n.port` từ `link_status.bus.nodes` (VD `g474_1 FDCAN1 (500 kbit/s, TEC 0)`).
- **`app.js` L1954–2104 (tab Bus) & `scene3d.js` L4566–4626:** nối `CANH`/`CANL` và hiển thị `bus_log` hoạt động theo `slot` (`can.0`) và `busId` (`can-1`), không giả định tên khối `CAN1`.

### 2.2. Các điểm còn thiếu hoặc lỗi tiềm ẩn cần xử lý cho `FDCAN1..3`
1. **Lọc chân `link: true` (`CANH`/`CANL`) khỏi danh sách chân MCU của `can_xcvr`:**
   - `projectStore.js` L590–597 định nghĩa `can_xcvr.pins` gồm `txd`, `rxd`, `vcc`, `gnd`, `canh (link: true)`, `canl (link: true)`.
   - Tuy nhiên `app.js` L10539 (`signalPins`), `wiring.js` L1830 (`sigPins`) và `wiring.js` L235 (`_autoWireDraft`) hiện mới lọc `!p.power && !p.probe && !p.ext_pin` mà **chưa lọc `!p.link && !store.isExternalBusPin?.(p)`**.
   - Hậu quả: trên Inspector / bảng Đấu dây của `can_xcvr` có thể hiện thừa dropdown chọn chân MCU cho `CANH`/`CANL`, và tự nối dây (`_autoWireDraft`) sẽ gán nhầm chân GPIO vào `CANH`/`CANL`.
2. **Hiển thị nhãn `FDCANx_TX` / `FDCANx_RX` và hỗ trợ nối đúng chân CAN cho `can_xcvr`:**
   - Trong Inspector (`app.js` L10588–10628) và bảng Đấu dây (`wiring.js` L1921): dropdown chọn chân `TXD`/`RXD` hiện liệt kê toàn bộ chân GPIO mà **không gắn nhãn khối CAN từ `prof.cans`** (VD `PA12 (FDCAN1_TX)`, `PA11 (FDCAN1_RX)`), gây khó chọn đúng cặp chân `FDCAN1`/`FDCAN2`/`FDCAN3` trên G431/G474.
   - Trong `scene3d.js` L3763–3774 (`_updatePinHighlights`): khi kéo dây từ `TXD` hoặc `RXD` của `can_xcvr` trên board STM32 có `prof.cans` (không rỗng), nên tô sáng nổi bật đúng các chân thuộc `prof.cans[bus].tx` / `.rx` (tương tự cơ chế tô sáng chân I2C ở L3769); đồng thời nếu `prof.cans` rỗng (như `nucleo_g071rb` hay `nucleo_f411re`) vẫn hiển thị rõ lý do/cảnh báo khi kiểm đấu dây.
   - Trong `wiring.js` L218–252 (`_autoWireDraft`): khi tự nối `can_xcvr` trên board có `prof.cans` (và không rỗng như `FDCAN1`), nên ưu tiên chọn cặp `(tx[0], rx[0])` của khối CAN đầu tiên còn trống (VD `PA12`/`PA11` của `FDCAN1`) thay vì chọn 2 chân GPIO tự do bất kỳ (vốn sẽ phát sinh lỗi đấu dây CAN ngay lập tức).
3. **Giới hạn số transceiver tối đa trên G474 (`max: 2` vs 3 khối `FDCAN1..3`):**
   - `projectStore.js` L588 (`FALLBACK_PARTS_CATALOG`) hiện ghi `max: 2` (theo §25.2 cũ cho STM32 chỉ có tối đa `CAN1/CAN2`). Với `nucleo_g474re` có tới `FDCAN1..3`, cần chốt trong hợp đồng `api/parts` giữ `max: 2` hay nâng lên `max: 3` (xem §6.3).
4. **Modal Thông tin linh kiện `partinfo.js` (L253–260):**
   - Mục `can_xcvr` hiện chỉ ghi chú `"STM32 bxCAN / ESP32 TWAI"`, `"F411 không có bộ CAN"` và đoạn mẫu `HAL_CAN_AddTxMessage(&hcan1, ...)`. Cần bổ sung ghi chú về **`STM32G4 FDCAN`** (`FDCAN1..3`, API `HAL_FDCAN_AddMessageToTxFifoQ`, chỉ khung classic DLC ≤ 8 — khung FD > 8 byte / BRS cảnh báo `fdcan_fd_unsupported`) và nêu thêm `G071 không có bộ CAN`.
5. **H2 Sơ đồ chân (`config.js`):**
   - `inferPeriphFromSignal()` (L107–120) chưa nhận `^(FD)?CAN\d+_`. Nếu `/api/project/pin_choices` trả tín hiệu `FDCAN1_TX`/`FDCAN1_RX`, nên chuẩn hóa nhận diện `kind: "can"` (dù tab Ngoại vi chưa cần form cấu hình CAN ở M5).

---

## 3. `LPUART1` làm Serial mặc định trên G431 / G474

### 3.1. Các phần UI đã tương thích
- `projectStore.js` L2153–2168 (`formatPinFunction`): đọc động `prof.uarts` → hiện `PA2 · LPUART1 TX`, `PA3 · LPUART1 RX`.
- `scene3d.js` L2105–2113 (`uartPinSet`): đọc động `prof.uarts` → giữ PA2/PA3 trên header CN9/CN10 nhận diện là chân UART.
- `app.js` L10093–10119 (Inspector Serial UART) & `wiring.js` L1409–1450 (`_renderSerialRow`): dựng dropdown động từ `Object.keys(prof.uarts)`, có lựa chọn `""` (*"Tự động (mặc định ...)"*) và từng tên cổng bao gồm `"LPUART1"`.
- `config.js` L1781–1791 (`_renderPeriphView` `defaultUart`): đã ưu tiên `prof.wiring?.serial`, sau đó regex `\b((?:LP)?U(?:S)?ART\d+)\b` trên `prof.uart` → nút `+ Bật LPUART1 (115200 baud)` đã sinh đúng tên `"LPUART1"`!

### 3.2. Lỗi & điểm cần đồng bộ cho `LPUART1`
1. **Lỗi regex trong `config.js` L109 (`inferPeriphFromSignal`):**
   ```js
   let m = s.match(/^(USART\d+|UART\d+)_/);
   ```
   - Regex hiện tại **không khớp `LPUART1_TX` / `LPUART1_RX`**!
   - Hậu quả: khi người dùng chọn chức năng `LPUART1_TX` hoặc `LPUART1_RX` trên Sơ đồ chân H2 (`config.js` L1207), `inferPeriphFromSignal()` trả `null` nên `pinout.periph["LPUART1"]` không được tự khởi tạo, và `_renderPeriphView()` (L1774) cũng bỏ sót `LPUART1` khi quét `pinout.pins`.
   - Cách sửa khi triển khai M5: đổi thành `/^(LPUART\d+|USART\d+|UART\d+)_/`.
2. **Định dạng `prof.uart` & `wiring.serial` trong `boards.json`:**
   - Khi đặt board trống, `projectStore.js` không ghi trường `wiring.serial` vào `vhal.json` (để trạng thái `""` = *"Tự động"*), lúc chạy bridge/runtime dùng mặc định từ `boards.json → wiring.serial`.
   - Dropdown Inspector & bảng Đấu dây hiện nhãn `"Tự động (mặc định ${prof.uart || Object.keys(prof.uarts)[0]})"`. Vì vậy cần chốt `prof.uart` của G431/G474 ghi rõ **`"LPUART1 · ST-LINK VCP (PA2/PA3)"`** (và G071 là `"USART2 · ST-LINK VCP (PA2/PA3)"`) để người dùng thấy ngay cổng mặc định là `LPUART1`, không nhầm sang `USART2`.

---

## 4. Cực tính nút `B1` theo profile (`active_low` / `default_active_low`)

### 4.1. Hiện trạng xử lý trong `web-ui/`
- **`board.js`:**
  - `applyProfile()` (L1390–1401) đọc `Boolean(profile.buttons?.[i]?.default_active_low)`, gắn `dataset.activeLow` và tooltip `"kích mức thấp / active-low"` hoặc `"kích mức cao / active-high"`.
  - `applyWiring()` (L4132–4157) ưu tiên `item.active_low !== undefined ? Boolean(item.active_low) : Boolean(profile?.buttons?.[i]?.default_active_low)`.
  - **Điểm hở ở `_profileOnboardButtons()` (L3991–4022):** khi board trống chưa có `vhal.wiring.buttons` và rơi về fallback `layout.parts[]` (L4013 & L4020), hàm chỉ đọc `Boolean(bp.active_low)` từ `layout.parts[]`, **không fallback sang `profile.buttons[0].default_active_low`** nếu `layout.parts[]` bỏ sót trường `active_low`.
- **`scene3d.js`:**
  - L2408 & L2417 (`isBtnPart`) cũng chỉ đọc `bp.active_low` từ `layout.parts[]` (nếu thiếu — như `nucleo_l476rg` hiện tại ở `boards.json` L465 — thì tooltip 3D L4873 không hiển thị `· kích mức thấp` / `· kích mức cao`).
  - L5375–5389 (nhấn nút 3D): gửi `{"type":"btn","id":btnIdx,"state":1|0}` theo chuẩn giao thức, không đoán cực tính theo `boardId`.

### 4.2. Đề xuất chốt hợp đồng cực tính `B1`
- Trong `boards.json`, khai báo **đồng bộ cả 3 nơi** cho cả 3 board M5 (sau khi Claude đối chiếu UM2324 cho MB1360 G071 và UM2505 cho MB1367 G431/G474):
  1. `wiring.buttons[0]`: `{"pin": "PC13", "active_low": true | false}`
  2. `buttons[0]`: `{"label": "PC13 · B1 USER", "default_active_low": true | false}`
  3. `layout.parts[]` mục `B1`: `{"name": "B1", "kind": "button", "pin": "PC13", "color": "#2563eb", "active_low": true | false, "label": "USER", ...}`
- Phía UI (`board.js` + `scene3d.js`): bổ sung chuỗi fallback `bp.active_low` → `wiring.buttons[pin].active_low` → `buttons[0].default_active_low`, đảm bảo Bảng mạch ảo (`data-active-low`, tooltip) và 3D tooltip luôn khớp profile 100%, không đoán theo `id`.
- *(Lưu ý thực tế phần cứng)*: MB1360 (G071) B1 kích **thấp** (`active_low: true`); trên MB1367 (G431/G474 theo UM2505) B1 thường nối pull-down ngoài, nhấn lên VDD → kích **cao** (`active_low: false`) — UI sẽ đọc hoàn toàn từ profile đã chốt trong `boards.json`.

---

## 5. H2 Clock: `PLLR` (trường `p`), lỗi `clock_boost` và khác biệt kiến trúc G0/G4 (`web-ui/config.js`)

### 5.1. Ô `PLLR` đi qua trường `p`
- Hiện `config.js` L1621 & L1633 gắn nhãn cứng `"PLL P"` cho `#cfg-clock-p` trên mọi họ STM32 (kể cả L476).
- Theo §40.2 & §40.6, trường `p` mang hệ số **PLLR** trên L4, G0 và G4.
- **Đề xuất UI:**
  - Khi `fam` thuộc `stm32l4 | stm32g0 | stm32g4` (hoặc `tree?.chip` thuộc `l4 | g0 | g4`), đổi nhãn ô `#cfg-clock-p` thành **`"PLL R (PLLR)"`** kèm thuộc tính `data-pll-role="pllr"` và tooltip giải thích (`"Bộ chia PLLR — lưu qua trường p"`), **giữ nguyên `id="cfg-clock-p"` và khóa JSON `p`** để không phá tương thích H2/L476.
  - Không dùng mặc định `m=8, n=180` của F446 khi `detCfg` chưa có trường chi tiết: đọc giá trị từ `tree.config` (hoặc mặc định hợp lệ theo chip: G0 `m=1, n=8, p=2`; G4 `m=4, n=85, p=2`).
  - Dải `min/max` của `#cfg-clock-p`: giữ `2..8` (khớp cả G0 `2..8` bước 1 lẫn L4/G4 `{2,4,6,8}`; kiểm chi tiết do `/api/project/clock_tree` thực hiện).

### 5.2. Lỗi `clock_boost` trên STM32G4 (> 150 MHz)
- `config.js` L1742–1748 đã tự duyệt `tree.errors[]` và dựng từng phần tử `.config-clock-err[data-clock-error="<err.code>"]` kèm `message` và `fix`.
- Tuy nhiên cần bổ sung & làm rõ 3 điểm phía UI và hợp đồng:
  1. **Hiển thị ngay khi đổi tần số (`config.js` L1565 & L1662):** thêm `this.render()` ngay sau `await this.fetchClockTree(...)` trong handler của `#btn-cfg-clock-apply-mhz` và `#btn-cfg-clock-apply-pll` để lỗi `clock_boost` / `clock_over` hiện tức thì ở cột phải kể cả khi chưa có `pinout.json`.
  2. **Điều khiển `boost` trên form Clock H2 của G4:** hiện `nextClk` (L1651–1661) chỉ gửi `{ source, pll_src, m, n, p, ahb, apb1, apb2 }`, chưa có trường `boost`. Nếu `pinout.json → clock` hỗ trợ `boost: true|false`, UI nên hiển thị thêm checkbox `#cfg-clock-boost` (*"Boost mode (Scale 1 Boost — cần khi > 150 MHz)"*) riêng cho G4 để người dùng vừa có thể thử trường hợp thiếu boost (sinh `clock_boost`) vừa có thể bật boost để hết lỗi ngay trên H2!
  3. **Mức hiển thị `clock_boost` ("không chặn chạy"):** cần phân biệt rõ trên UI (VD class `.is-warn` nếu `err.level === "warning"`, vẫn giữ `.config-clock-err[data-clock-error="clock_boost"]` để selector nghiệm thu thống nhất với `clock_over`).

### 5.3. Khác biệt bus clock trên STM32G0 (`APB` duy nhất & `HSIDIV`)
- **Bus APB duy nhất trên G0:** STM32G071 chỉ có 1 bus APB (`PCLK`, không có `APB2`/`PCLK2` độc lập). Hiện `config.js` luôn vẽ ô `Chia APB2` (L1641), 2 thẻ `PCLK2`/`TIMCLK2` (L1703, L1705) và dòng `PCLK2` trong bảng So sánh (L2068). Nếu `/api/project/clock_tree` trả `pclk2: null` cho G0, UI sẽ ẩn gọn ô `Chia APB2`, thẻ `PCLK2`/`TIMCLK2` và dòng `PCLK2`; ngược lại nếu backend trả `pclk2 = pclk1`, cần ghi rõ để UI không ẩn nhầm.
- **`HSIDIV` trên G0:** §40.2 ghi reset `HSI16 / HSIDIV 1 = 16 MHz`. Cần chốt `HSIDIV` chỉ đọc từ code tĩnh hay có thêm ô chọn trên form H2 G0.

---

## 6. Các điểm mơ hồ cần chốt trước khi mở M5

1. **Nội dung `SystemClock_Config()` trong starter code G0/G4 (§40.6):**
   - §40.6 yêu cầu *"Starter code theo `family` (`#include "stm32g0xx_hal.h"` / `"stm32g4xx_hal.h"`, `SystemClock_Config` hợp lệ cho chip)"*.
   - Cần chốt `SystemClock_Config()` trong `getBlankStarterCode()` dùng **HSI16 16 MHz** (nhẹ, không phụ thuộc boost/latency) hay cấu hình xung tối đa (**64 MHz** cho G0, **170 MHz + boost** cho G4)? Đề xuất Claude chốt một đoạn mẫu chuẩn biên dịch sạch trên cả Mô phỏng nhanh lẫn Renode HAL thật.
2. **Hợp đồng chi tiết H2 Clock cho G0 & G4 (`/api/project/clock_tree`, `pinout.json`, `config_report`):**
   - Chốt tên trường boost trong `pinout.json → clock` (đề xuất **`boost: true|false`**, mặc định `false` khi chỉnh PLL thủ công; xác nhận khi gửi dạng gọn `{"sysclk_mhz": 170}` backend tự giải ra `boost: true` hay để `boost: false` để nhắc `clock_boost`?).
   - Chốt `clock_boost` xuất hiện ở cả `clock_tree().errors[]` lẫn `config_report().nodes[].issues[]` với `level` là `"warning"` hay `"error"` (vẫn không chặn Run), và xác nhận `clock_tree` trả `chip: "g0" | "g4"` + `flash_ws`/`latency` (tùy chọn).
   - Chốt trên G071: `/api/project/clock_tree` trả `pclk2: null` (1 bus APB) hay `pclk2 = pclk1`; có cần trường/ô nhập `hsidiv` trên form H2 hay mặc định `hsidiv = 1`?
   - Chốt `boards.json` có `clock.reset_mhz = 16` cho cả 3 board để `_buildInitialPinoutFromReport()` lấy đúng mặc định.
3. **Số lượng `can_xcvr` trên G474 & kênh hiển thị cảnh báo `fdcan_fd_unsupported`:**
   - G474 có `FDCAN1`, `FDCAN2`, `FDCAN3`: xác nhận giới hạn `max` của `can_xcvr` trong `/api/parts` và `vhal.json → wiring.can` giữ **`2`** (như §25.2) hay nâng lên **`3`**?
   - Xác nhận `boards.json → cans` của G4 dùng đúng schema `{"FDCAN1": {"tx": [...], "rx": [...]}, ...}` như `CAN1` của F446/L476, còn G071 ghi `"cans": {}`.
   - Xác nhận cảnh báo **`fdcan_fd_unsupported`** (§40.3 khi gửi khung FD > 8 byte / BRS) được gửi lên UI qua kênh nào (`ws` message `log`/`warning` hiện trong `#compiler-log` hay `bus_log` / `link_status`)?
4. **Schema `layout.parts[]`, `leds[]`, `buttons[]`, `wiring.buttons` trên 3 board NUCLEO-64:**
   - Chốt 3 board M5 cùng dùng `layout.model: "nucleo64"`, `size: [70.0, 82.5]`, `MCU.label` lần lượt `"STM32G071RB"`, `"STM32G431RB"`, `"STM32G474RE"`.
   - Chốt mọi mục trong `layout.parts[]` ghi rõ `kind` (`"led"`, `"button"`, `"reset"`, `"mcu"`, `"usb"`, `"stlink"`), đặc biệt **`LD4`** trên G071 có `kind: "led", pin: "PA5", color: "#22c55e"` và **`B1`** trên cả 3 board có `kind: "button", pin: "PC13", active_low: true|false` đồng bộ với `wiring.buttons[0].active_low` và `buttons[0].default_active_low`.
5. **Trường `uart`, `uarts` và `wiring.serial` cho `LPUART1` (G4) và `USART2` (G0):**
   - Xác nhận `prof.uart` trên G431/G474 ghi `"LPUART1 · ST-LINK VCP (PA2/PA3)"` và `wiring.serial = "LPUART1"`; trên G071 ghi `"USART2 · ST-LINK VCP (PA2/PA3)"` và `wiring.serial = "USART2"`.
   - Xác nhận `prof.uarts` chứa khóa `"LPUART1"` với cấu trúc `{"tx": [...], "rx": [...]}` giống mọi USART khác.
6. **Thứ tự nhóm họ STM32 trên `#board-select` & Palette trái, cùng danh sách `specs.unsimulated`:**
   - Chốt thứ tự hiển thị 5 họ STM32 trong `<optgroup>` và Palette trái (đề xuất: `STM32F4`, `STM32G4`, `STM32L4`, `STM32G0`, `STM32F1` — hoặc đặt `STM32G0`, `STM32G4` ngay sau `STM32F1` để không đổi vị trí tương đối của test M1).
   - Xác nhận `specs.unsimulated` trong `boards.json` là mảng chuỗi mô tả ngắn (UI `getBoardSpecsMeta()` tự nối bằng `", "` và hiển thị trong Modal Thông tin board + thanh specs H2).
   - Xác nhận trường hợp G071 Renode thiếu `exti`/`btn` (§40.1): nếu chỉ bỏ `"exti"` mà giữ `"btn"`, Bảng mạch ảo vẫn bật nút bấm polling; nếu bỏ `"btn"`, `board.applyFeatureSupport()` và Palette sẽ tự làm mờ nút nhấn như mọi feature thiếu khác.

---

## 7. Đề xuất Selector DOM & Hook nghiệm thu cho M5

Để `web-ui/tests/test_m5_boards.py` và `coordination/m5_accept_final.py` thống nhất ngay từ khi chốt hợp đồng:

1. **Hook JS dùng lại (đã có từ M1–M4, G3, H2):**
   - `window.__vhalStudio.getActiveBoardId()` → `"nucleo_g071rb"`, `"nucleo_g431rb"`, `"nucleo_g474re"`.
   - `window.__vhalScene3d.boardModelId(nodeId?)` → `"nucleo64"` cho cả 3 board (hoạt động cả 2D và 3D, hỗ trợ nhiều board).
   - `window.__vhalScene3d.onboardLeds(nodeId?)`:
     - `nucleo_g071rb` → đúng 1 phần tử `{ name: "LD4", pin: "PA5", role: "gpio", color: "#22c55e", on, brightness }`.
     - `nucleo_g431rb` / `nucleo_g474re` → đúng 1 phần tử `{ name: "LD2", pin: "PA5", role: "gpio", color: "#22c55e", on, brightness }`.
   - `window.__vhalScene3d.screenPos(...)` → hỗ trợ tọa độ chân header (`PA5`, `PC13`, `PA11`, `PA12`, `PB8`, `PB9`), chân transceiver (`{ inst, role: "canh" | "canl" }`) và dây nối (`{ link }`).
   - `window.__vhalStore.links()`, `window.__vhalBus.items(busId)`, `window.__vhalConfig.report()`, `window.__vhalGetBoardSpecsMeta(prof)`.

2. **Selector DOM chuẩn cho CDP (`test_m5_boards.py`):**
   - **Bộ chọn board, Palette trái & Ctrl+K:**
     - `#board-select optgroup[data-board-family="stm32g0"] option[value="nucleo_g071rb"]`
     - `#board-select optgroup[data-board-family="stm32g4"] option[value="nucleo_g431rb"]`
     - `#board-select optgroup[data-board-family="stm32g4"] option[value="nucleo_g474re"]`
     - Palette trái: `.palette-subhead[data-board-family="stm32g0"]`, `.palette-subhead[data-board-family="stm32g4"]`, `.palette-item[data-board-id="nucleo_g071rb"|"nucleo_g431rb"|"nucleo_g474re"]`.
     - Ctrl+K: gõ `g0`, `g071`, `g4`, `g431`, `g474`, `nucleo` lọc đúng 3 board M5.
   - **Starter code & Thông tin board:**
     - Đặt từng board trống → trình soạn thảo chứa `#include "stm32g0xx_hal.h"` (G071) hoặc `#include "stm32g4xx_hal.h"` (G431/G474) và `SystemClock_Config`.
     - Modal Thông tin board (`openBoardInfoModal`) & `#config-board-specs`: hiện đúng Flash (`128 KB` / `512 KB`), SRAM (`36 KB` / `32 KB` / `128 KB`), Clock tối đa (`64 MHz` / `170 MHz`), và `specs.unsimulated`.
   - **Serial mặc định `LPUART1` & `USART2`:**
     - Inspector `[data-inspector-serial]` & bảng Đấu dây `[data-wiring-key="serial"]`: trên G431/G474 chứa `option[value="LPUART1"]` và nhãn mặc định nhắc `LPUART1`; trên G071 mặc định `USART2`.
     - H2 Ngoại vi: nút `#btn-cfg-add-default-uart` ghi `+ Bật LPUART1 (115200 baud)` trên G4; chọn `PA2`/`PA3` là `LPUART1_TX`/`LPUART1_RX` trên Sơ đồ chân H2 tự sinh thẻ `.config-card[data-periph-name="LPUART1"][data-periph-kind="uart"]`.
   - **Nút `B1` cực tính theo profile:**
     - Bảng mạch ảo: `.tactile-btn[data-btn-id="0"][data-active-low]` phản ánh đúng `active_low` của từng profile (`"true"` trên G071; theo UM2505 trên G431/G474).
     - Chạy ví dụ `02_button_exti`: nhấn B1 trên Bảng mạch ảo (hoặc 3D) kích hoạt đúng ngắt EXTI và in phản hồi lên Serial Monitor.
   - **H2 Clock (`PLLR`, `clock_boost`, `clock_over`):**
     - Tab Clock: ô `#cfg-clock-p[data-pll-role="pllr"]` mang nhãn `PLL R (PLLR)` trên cả G071 và G431/G474.
     - Trên G4 đặt > 150 MHz thiếu boost (VD `M=4, N=85, R=2`, tắt `#cfg-clock-boost`): xuất hiện `.config-clock-err[data-clock-error="clock_boost"]` (và `.config-issue-card[data-issue-code="clock_boost"]` ở tab Lệch nếu có `pinout.json`); bật `#cfg-clock-boost` → hết `clock_boost`.
     - Đặt vượt giới hạn chip (> 64 MHz trên G071, > 170 MHz trên G4): xuất hiện `.config-clock-err[data-clock-error="clock_over"]`.
   - **G3 CAN / `FDCAN1` (2 board G474 + transceiver):**
     - Inspector / bảng Đấu dây của `can_xcvr`: chỉ hiện dropdown cho `TXD` và `RXD` (không lẫn `CANH`/`CANL`), option chân gắn nhãn `FDCAN1_TX` / `FDCAN1_RX` (và `FDCAN2`/`FDCAN3` trên G474).
     - Tooltip 3D/2D chân `PA12`/`PA11` trên G431/G474 ghi `FDCAN1 TX` / `FDCAN1 RX`.
     - Dây CAN giữa 2 G474: `#inspector-link-bus` hiển thị `FDCAN1`, bitrate, số khung; tab Bus nhận khung qua `__vhalBus.items()`.

---

## 8. Tóm tắt danh sách điểm cần chốt trước khi mở M5

1. **Mở rộng nhóm họ STM32 & starter code (`app.js`, `wiring.js`):** Thêm `stm32g0` / `stm32g4` vào `BOARD_FAMILY_GROUPS`, Palette trái (`stmFamilyRank`, badge `G0`/`G4`, mô tả ngắn), Ctrl+K (`g0`, `g071`, `g4`, `g431`, `g474`, `nucleo`), `BOARD_HINTS`, `BOARD_SPECS_TABLE`, và `getBlankStarterCode()` — chốt mẫu `SystemClock_Config()` chuẩn cho G0/G4.
2. **Bảo vệ LED `LD4` (G071) & cực tính `B1` theo profile (`boards.json`, `scene3d.js`, `board.js`):** Chốt `boards.json → layout.parts[]` ghi rõ `kind` (`"led"` cho `LD4`/`LD2`, `"button"` cho `B1`) và đồng bộ `active_low` ở cả 3 vị trí (`wiring.buttons`, `buttons[].default_active_low`, `layout.parts[]`); UI mở rộng fallback `/^LD\d+$/` và chuỗi fallback `active_low`.
3. **Sửa regex `LPUART1` & hỗ trợ `FDCAN1..3`:** Sửa `inferPeriphFromSignal()` trong `config.js` L109 khớp `LPUART\d+` (và `^(FD)?CAN\d+_`); chốt `prof.uart` của G4 ghi rõ `LPUART1`; lọc chân `link: true` (`CANH`/`CANL`) khỏi dropdown/auto-wire của `can_xcvr`, gắn nhãn `FDCANx_TX/RX` từ `prof.cans`, chốt `can_xcvr.max` (`2` hay `3`) cho G474 và kênh trả cảnh báo `fdcan_fd_unsupported`.
4. **Chốt H2 Clock cho G0/G4 (`config.js`):** Đổi nhãn `#cfg-clock-p` thành `PLL R (PLLR)` (giữ khóa JSON `p`), sửa re-render preview sau `fetchClockTree()`, cập nhật danh sách timer APB2 của G4 (`TIM1/8/15/16/17/20`), chốt trường `boost` (`#cfg-clock-boost`) + mức/nơi trả mã `clock_boost`, và chốt cách trả `pclk2`/`hsidiv` cho G0.
5. **Chốt hook & selector nghiệm thu:** Giữ `boardModelId() === "nucleo64"`, `onboardLeds()` (1 LED `LD4`/`LD2`), selector `<optgroup>`/`Palette` cho `stm32g0`/`stm32g4`, `LPUART1`, `[data-active-low]`, `[data-clock-error="clock_boost"|"clock_over"]`, và CAN 2 board G474 dùng `FDCAN1`.
