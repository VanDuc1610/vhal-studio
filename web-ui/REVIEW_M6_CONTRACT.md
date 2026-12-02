# Góp ý hợp đồng Giai đoạn M6 — STM32 H7 và H5: NUCLEO-H743ZI2, NUCLEO-H563ZI (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 41 dựa trên mã nguồn hiện tại của `web-ui/` (`app.js`, `config.js`, `wiring.js`, `board.js`, `scene3d.js`, `workbench2d.js`, `projectStore.js`, `parts3d.js`, `partinfo.js`) và cấu trúc `c-runtime/boards/boards.json` (mẫu `nucleo_g474re`, `stm32f407g_disc1`, `mega2560_r3`), `bridge/runner.py`, `c-runtime/include/vhal.h`. Không sửa mã nguồn, không chạy test, không chạy git; tập trung vào 4 trọng tâm của M6: mô hình 3D/2D `nucleo144`, H2 Clock (`apb3`/`apb4`/`vos`/`clock_vos`/`csi`), ADC 16-bit, và 3 câu hỏi mở cuối mục 41.

---

## 1. Mô hình 3D / 2D mới `nucleo144` (và Câu hỏi mở 1)

### 1.1. Hiện trạng 3D (`web-ui/scene3d.js`) & những điểm cần chốt cho `nucleo144`
`scene3d.js` đã dựng động theo `layout.size`, `layout.color`, `layout.headers[]` (hỗ trợ `style: "female"` / `"male"`) và `layout.parts[]` (`kind: "mcu" | "led" | "button" | "reset" | "usb" | "chip" | "jack"`). Tuy nhiên `nucleo144` dài ~`70 × 133,3 mm` (dài hơn Nucleo-64 `82,5 mm` tới ~51 mm) và có nhiều đặc thù cần đồng bộ giữa `boards.json` và `scene3d.js`:

1. **Vạch phân cách ST-LINK & nhãn silkscreen trên PCB (`scene3d.js` L2039–2079):**
   - Hiện chỉ `layout.model === "stm32f4_discovery"` vẽ đường silkscreen phân tách khối ST-LINK ở trên (L2070–2079), còn nhãn `silkPlane` mặc định đặt ở cạnh dưới `silkZ = H/2 - 6.5` (L2061).
   - Trên Nucleo-144 (MB1364 / MB1404), cạnh dưới có cổng USB OTG / USB User và cổng RJ45 Ethernet → đặt `silkPlane` tại `H/2 - 6.5` sẽ **bị cổng dưới đè lên chữ**.
   - **Đề xuất:** Thêm nhánh nhận diện `layout.model === "nucleo144"` trong `scene3d.js` để vẽ vạch phân cách khối ST-LINK tách được phía trên (giống Discovery), đặt nhãn silkscreen (`NUCLEO-H743ZI2` / `NUCLEO-H563ZI` hoặc `prof.id`) ở vùng trống giữa MCU và hàng nút/USB dưới.
2. **Đầu nối Zio (`female`) + Morpho (`male`) trên 3D:**
   - Trong `boards.json → layout.headers`, đề xuất khai báo rõ **`style: "female"`** cho 4 đầu nối Zio **CN7, CN8, CN9, CN10** (phía trong) và **`style: "male"`** cho 2 đầu nối morpho **CN11, CN12** (dọc hai mép ngoài, giống cách Nucleo-64 hiện tại ở `boards.json` L1570 có cả đầu nối Arduino trong và morpho ngoài).
   - Lưu ý hiệu năng 3D: `scene3d.js` L2187 hiện khởi tạo `MeshStandardMaterial` riêng cho từng chân trong `layout.headers`. Nếu dựng đầy đủ 4 khối Zio (~96 lỗ) + 2 khối morpho 2×36 (~144 chân) = ~240 chân, tổng số mesh/material gấp ~2,2× Nucleo-64 — vẫn chạy ổn, nhưng cần chốt trước danh sách `headers` chính xác trong `boards.json` để tránh thay đổi tọa độ làm lệch test `screenPos()`.
3. **3 LED onboard (`LD1`, `LD2`, `LD3`) & nút `B1` kích cao:**
   - `scene3d.js` (`buildBoard` L2348–2390 & `onboardLeds()` L7932–8017) và `board.js` (`_profileOnboardLeds()` L3946–3974, `applyWiring()` L4104–4147) đã hỗ trợ nhiều LED với màu riêng từng chân.
   - Cần chốt trong `boards.json`:
     - `layout.parts[]` ghi tường minh `kind: "led"`, `role: "gpio"`, `pin`, `color` cho cả 3 LED:
       - `nucleo_h743zi2`: `LD1` (`PB0`, `#22c55e`), `LD2` (`PE1`, `#eab308`), `LD3` (`PB14`, `#ef4444`).
       - `nucleo_h563zi`: `LD1` (`PB0`, `#22c55e`), `LD2` (`PF4`, `#eab308`), `LD3` (`PG4`, `#ef4444`).
     - Đặt 3 chân LED này ở **3 vị trí đầu của `wiring.leds`** và đồng bộ màu trong `leds[0..2].color` để khi đặt board trống (chưa gắn LED ngoài), Bảng mạch ảo hiện đủ 3 LED xanh/vàng/đỏ và ví dụ `01_blink` (LD1) / `02_button_exti` (LD2) sáng đúng màu trên cả 3D lẫn Bảng mạch ảo.
     - Nút `B1` (`PC13`) ghi đồng bộ `active_low: false` (kích cao theo UM2407/UM3115) ở cả 3 vị trí như đã chốt ở M5 §40.8 (`wiring.buttons[0]`, `buttons[0].default_active_low`, `layout.parts[B1].active_low`).
4. **Cổng USB và RJ45 trang trí:**
   - `scene3d.js` đã hỗ trợ sẵn `kind: "usb"` với `variant: "usbc"` (cho H563 MB1404) và micro-USB mặc định (cho H743 MB1364) cùng `side: "top" | "bottom"`.
   - Với khối cổng Ethernet RJ45 (chỉ trang trí nhận diện Nucleo-144, thuộc `specs.unsimulated`): cần chốt `boards.json` có khai báo phần tử này hay không — nếu có, nên dùng `kind: "rj45"` (hoặc `kind: "jack", variant: "rj45"`) để `scene3d.js` vẽ vỏ kim loại bạc hướng cạnh dưới thay vì rơi vào nhánh vẽ chip IC đen.
5. **Khung nhìn 3D & nhiều board (`H743 + G474` nối CAN):**
   - `scene3d.js` L1107, L1574, L1998, L4279, L7706 và `projectStore.js` L3001, L4645 đều đọc `layout.size` động, nên `size: [70.0, 133.3]` tự động giãn khung camera, khoảng cách đặt node mới và bounding box va chạm.

### 1.2. Hiện trạng 2D (`web-ui/workbench2d.js`) & Trả lời Câu hỏi mở (1)
> **Câu hỏi mở (1):** *mô hình `nucleo144` có cần đủ morpho CN11/CN12 ở 2D hay chỉ Zio?*

- **Kiến trúc thực tế của 2D (`workbench2d.js` L971–999):** Khác với 3D (vẽ theo `layout.headers[]`), 2D hiện **không đọc `layout.headers[]`** mà liệt kê **toàn bộ mảng `profile.pins[]`** chia đều 2 cột trái/phải:
  ```js
  const isDense = rows > 24;
  const pitch = isDense ? Math.min(7.2, Math.max(4.6, 178 / rows)) : 7.2;
  const bw = isDense ? 104 : 96;
  const bh = Math.max(96, rows * pitch + 26);
  ```
- **Tác động kích thước ở màn hình mục tiêu `1366×768` (U1):**
  - Nếu `profile.pins[]` gồm nhóm chân **Zio (CN7–CN10) + chân onboard/CAN/UART cần thiết (~64–74 chân)** (tương đương STM32F4DISCOVERY 72 chân / Mega 2560 70 chân): `rows = 32..37`, `pitch ≈ 4.8..5.5`, `bh ≈ 204 px` → vừa gọn màn hình 2D, dễ kéo dây và đọc nhãn chân.
  - Nếu nhồi toàn bộ **morpho CN11/CN12 (~110–114 chân GPIO)** vào `profile.pins[]`: `rows ≈ 57`, `pitch` chạm sàn `4.6`, chiều cao bo mạch 2D phình lên **`bh ≈ 288 px`** (cao hơn Discovery ~45%), kéo giãn dây rối và khó bấm trên `1366×768`. Ngoài ra trong tab **H2 Sơ đồ chân** (`config.js` L983–1016), vẽ thêm 2 bảng 72 chân CN11/CN12 làm trang cuộn rất dài.
- **Đề xuất chốt cho Câu hỏi mở (1):**
  - **2D (`workbench2d.js`):** **Chỉ hiển thị chân Zio (CN7–CN10) + các chân onboard/tín hiệu chính** (tức giới hạn `profile.pins[]` ở nhóm chân Zio + `LD1/LD2/LD3`, `B1`, `FDCAN1/2` — ~64–74 chân, giống cách `nucleo_g474re` chỉ đưa 43 chân hữu dụng vào `profile.pins[]` thay vì toàn bộ 76 chân morpho).
  - **3D (`scene3d.js`):** Dựng **đủ dáng Nucleo-144 gồm cả Zio (`CN7–CN10`, `style: "female"`) và morpho (`CN11–CN12`, `style: "male"`)** trong `layout.headers[]` để người dùng nhận ra ngay bo Nucleo-144 ngoài đời; các chân morpho trùng tên trong `profile.pins[]` vẫn nối dây được bình thường, còn chân morpho ngoài danh sách (hoặc chân Ethernet/USB/SWD) hiển thị màu chân dự trữ (`reserved`) theo cơ chế sẵn có của `scene3d.js` L2178.
  - *(Bổ sung thẩm mỹ 2D)*: 2D giữ `data-board-model="nucleo144"` (`workbench2d.js` L1354) và có thể vẽ thêm thanh nhận diện ST-LINK phía trên hoặc 3 chấm LED màu onboard trong thân bo 2D.

---

## 2. H2 Clock: `apb3` / `apb4` / `vos` / `clock_vos` / `csi` (và Câu hỏi mở 3)

Rà soát `web-ui/config.js` (`_renderClockView` L1368–1803, `_renderPeriphView` L1987–2008, `_renderCompareView` L2118–2175) cho thấy **8 điểm cần mở rộng** để đáp ứng §41.3:

1. **Giới hạn nhập nhanh `SYSCLK` (`config.js` L1553) đang chặn 480 MHz:**
   - Hiện `inpTarget.max = "300"` (cố định) và fallback giá trị mặc định là `16` MHz (L1556).
   - **Cần sửa:** Lấy `max` động theo `Math.max(500, Math.round((tree?.max?.sysclk || 0) / 1e6), Number(prof?.specs?.clock_mhz) || 300)` để nhập được `480 MHz` (và quá `480 MHz` để kiểm tra lỗi `clock_over`); lấy fallback reset theo `tree?.reset_mhz ?? prof?.clock_tree?.reset_mhz ?? 16` (`64` cho H743, `32` cho H563).
2. **Nguồn `csi` (4 MHz) cho `source` và `pll_src` (`config.js` L1598, L1610):**
   - Hiện mới bật `msi` riêng cho L4; chưa có `"csi"` cho H7/H5.
   - **Đề xuất:** Thêm `"csi"` vào `selSrc` (`["hsi", "csi", "hse", "pll"]`) và `selPllSrc` (`["hsi", "csi", "hse"]`) khi `isH7 || isH5` (hoặc tốt hơn: nếu `/api/project/clock_tree` trả kèm `sources` / `pll_sources`, UI đọc động không cần rẽ nhánh).
3. **Dải hệ số PLL1 `m`, `n`, `p` (`DIVP1`) và `q` (`DIVQ1`) (`config.js` L1629–1659):**
   - `inpP` (L1639) hiện giới hạn `min="2" max="8"` → **sai với H7/H5!** Theo §41.3, `DIVP1` trên H7 cho phép **`1` hoặc số chẵn `2..128`** (H5: `1..128`). Cần nới `min="1" max="128"` cho H7/H5, nhãn **`"PLL1 P (DIVP1)"`** (giữ `id="cfg-clock-p"`, `data-pll-role="pllp"`).
   - `inpQ` (L1644) hiện chỉ dựng cho `isF4` (`2..15`) → cần mở thêm cho H7/H5 (`1..128`, nhãn `"PLL1 Q (DIVQ1)"`, tùy chọn cho clock FDCAN) và gửi trường `q` trong `applyPll()`. Nếu `clock_tree` trả `pll1q` (hoặc `qclk`), cột phải hiển thị thêm thẻ `PLL1Q`.
   - `defM / defN / defP / defAhb / defApb1..4` (L1629–1635): hiện rơi về thông số F446 (`8, 180, 2, 1, 4, 2`) → cần ưu tiên đọc từ `tree.config`, kèm fallback hợp lệ cho H7/H5.
4. **Ô chia `apb3` / `apb4` theo `clock_tree.buses` & hiển thị `PCLK3` / `PCLK4`:**
   - **Form bên trái (`config.js` L1649–1666):** Khi `Array.isArray(tree?.buses)` chứa `"apb3"` (hoặc fallback `isH7 || isH5` trước khi `tree` tải xong), hiện thêm ô **`#cfg-clock-apb3`** (`Chia APB3`, tooltip `D1PPRE` trên H7 / `PPRE3` trên H5); khi chứa `"apb4"` (hoặc `isH7`), hiện thêm ô **`#cfg-clock-apb4`** (`Chia APB4`, tooltip `D3PPRE`, chỉ H7). Đề xuất dùng `<select>` các hệ số chia chuẩn `{1, 2, 4, 8, 16}` (hoặc `<input type="number" min="1" max="16">` khớp `apb1`/`apb2`) và gửi `apb3`/`apb4` trong `applyPll()` chỉ khi chip có bus tương ứng.
   - **Cây xung nhịp bên phải (`config.js` L1748–1788):** Bổ sung thẻ **`PCLK3`** (`data-clock-metric="pclk3"`, đọc `tree.pclk3`, ngưỡng `maxMap.pclk3`) và **`PCLK4`** (`data-clock-metric="pclk4"`, đọc `tree.pclk4`, ngưỡng `maxMap.pclk4`) khi bus tương ứng có mặt.
   - **Bảng So sánh (`_renderCompareView` L2142):** Hiện cố định 4 dòng `SYSCLK, HCLK, PCLK1, PCLK2` → cần tự thêm dòng `PCLK3` (`clock:pclk3`) và `PCLK4` (`clock:pclk4`) khi `clkCfg`/`clkCode` có `pclk3`/`pclk4` (hoặc `buses` chứa `apb3`/`apb4`).
5. **Trả lời Câu hỏi mở (3): `clock.vos` nên cho người dùng chọn hay để codegen tự chọn?**
   > **Câu hỏi mở (3):** *`clock.vos` để người dùng chọn hay chỉ báo lỗi và để codegen tự chọn?*
   - **Đề xuất chốt (kết hợp cả hai — thống nhất với cách `clock.boost` của G4 ở M5 §40.8):**
     1. **Trên form H2 chi tiết (Nguồn / PLL):** **Cho người dùng chọn qua `<select id="cfg-clock-vos">`** (`0`..`3`), hiển thị rõ trần SYSCLK ngay trong nhãn tùy chọn (VD H743: `VOS0 (≤ 480 MHz)`, `VOS1 (≤ 400 MHz)`, `VOS2 (≤ 300 MHz)`, `VOS3 (≤ 200 MHz)`). Khi đổi giá trị gọi ngay `applyPll()` giống `#cfg-clock-boost` của G4.
        - *Lý do:* Nếu không có ô chọn `vos` trên UI, người dùng không thể trực quan hiểu quan hệ VOS ↔ trần xung nhịp, không thể tự tạo hay tự sửa lỗi `clock_vos` (`from: "config"`) ngay trên tab Clock, và test UI (`test_m6_boards.py`) khó kiểm chứng cả trạng thái lỗi lẫn trạng thái đã khắc phục.
     2. **Ở ô nhập nhanh `{"sysclk_mhz": N}` và lúc Codegen HAL:** Giữ đúng như §41.3 — runtime tự giải PLL và đặt **`vos` tối thiểu hợp lệ** (VD 480 MHz → `vos: 0`, 400 MHz → `vos: 1`, 64 MHz → `vos: 3` hoặc `1` theo bảng chốt); khi người dùng chỉnh tay PLL với `vos` quá thấp so với `SYSCLK` → trả lỗi `clock_vos` (`level: "error"`, `from: "config"`, không chặn Run).
   - **Đề xuất bổ sung schema `clock_tree`:** Trả kèm trường tùy chọn **`vos_limits`** (VD `{"0": 480, "1": 400, "2": 300, "3": 200}` cho H743 rev V; bảng tương ứng cho H563 theo RM0481) để UI dựng nhãn option động, không phải hardcode ngưỡng MHz từng mức VOS!
   - **Hiển thị lỗi `clock_vos`:** Xác nhận `clock_vos` xuất hiện ở cả `clock_tree().errors[]` (UI tự dựng `.config-clock-err[data-clock-error="clock_vos"]`, L1791–1798) lẫn `config_report().nodes[].issues[]` (UI tự dựng `.config-issue-card[data-issue-code="clock_vos"]`), với `from: "config" | "code"`, mức `error` và không chặn Run.
6. **Bản đồ Timer APB2 trong tab Ngoại vi (`config.js` L1994–1998):**
   - Hiện chỉ rẽ nhánh G0 và G4, còn lại rơi vào F4 (`TIM1/8/9/10/11`).
   - Trên STM32H743 và STM32H563, các timer thuộc APB2 là **`TIM1, TIM8, TIM15, TIM16, TIM17`** (cần xác nhận thêm từ Claude khi chốt; `TIM15/16/17` hiện sẽ bị tính nhầm theo `timclk1` nếu không bổ sung nhánh `isH7 || isH5`).
7. **Làm rõ `HCLK` / `D1CPRE` trên H7:**
   - §41.3 ghi `D1CPRE` cố định 1 trên form, `ahb = HPRE`, HCLK ≤ 240 MHz (nên ở 480 MHz cần `ahb = 2`). Nếu code người dùng có đặt `SYSCLKDivider` (`D1CPRE ≠ 1`), xác nhận `clock_tree` phân tích tĩnh vẫn tính đúng `hclk` và trả `sysclk`/`hclk` bình thường để bảng So sánh hiển thị chuẩn.

---

## 3. ADC 16-bit trên `nucleo_h743zi2` — 2 điểm xung đột schema & giao thức cần chốt

### 3.1. Xung đột tên trường trong `boards.json`: `adc.bits` vs `specs.adc_bits`
- Dự thảo §41.2 ghi *"H743 `adc.bits:16`"* và §41.7 ghi *"hiển thị theo `adc.bits` (0–65535 ở H743)"*.
- **Thực tế trong `boards.json` hiện tại (`c-runtime/boards/boards.json` L1502, L1512):**
  - `profile.adc` đang là **mảng** mô tả các kênh (`[{"label": "PA0 · A0 · ADC1_IN1"}, ...]`), **không phải object**.
  - Độ phân giải ADC đang lưu tại **`profile.specs.adc_bits`** (`10` cho AVR, `12` cho STM32/ESP32/RP2), và đã được đọc thống nhất ở 4 chỗ: `app.js` L884, `board.js` L1313 & L4052, `config.js` L1217 & L2023.
- **Đề xuất chốt:** Giữ nguyên cấu trúc **`specs.adc_bits: 16`** cho `nucleo_h743zi2` và **`specs.adc_bits: 12`** cho `nucleo_h563zi` (giữ `adc` là mảng như mọi board cũ để không phá tương thích ngược).

### 3.2. Giao thức WS `adc` (`0..4095`) vs hiển thị 16-bit (`0..65535`)
- **Hiện trạng xuyên suốt 3 lớp:**
  - `c-runtime/include/vhal.h` L26: `#define VHAL_ADC_MAX 4095u` và `vhal.c` L2739 kẹp `val` về `0..4095`.
  - `bridge/runner.py` L91: `integer("val", 0, 4095)` — **bridge từ chối mọi gói WS `{"type": "adc", "ch": ..., "val": ...}` có `val > 4095`!** `bridge/grade.py` L394 cũng ràng buộc `0..4095`.
  - `web-ui/board.js` L7 (`ADC_MAX = 4095`), L729 (`slider.max = "4095"`), `parts3d.js` L236 & L2487, `scene3d.js` L5857 & L6631 và các cảm biến analog (`ldr`, `soil`, `rain`, `joystick` trong `projectStore.js` L412, L442) đều làm việc trên chuẩn 12-bit `0..4095`.
  - Trong `board.js`:
    - `_syncAdcSubtitle()` (L1303–1309) **đã tự tính đúng** `maxVal = (1 << bits) - 1` → sẽ tự hiện **`16-bit (0..65535 • 3.30V)`** ngay khi `specs.adc_bits = 16`!
    - **Nhưng `_updateAdcVisual()` (L787–799) hiện chỉ rẽ nhánh `if (bits === 10)`**, còn lại in thẳng `val` (`0..4095`) → với `bits === 16`, thanh readout đang bị hiển thị `4095 (3.30V)` thay vì `65535 (3.30V)`!
- **Đề xuất chốt cho hợp đồng M6 (không phá giao thức WS — tuân thủ `AGENTS.md` §7):**
  1. **Giữ nguyên miền giao thức WS `{"type": "adc", "ch": ch, "val": 0..4095}`** (tương tự cách M3 AVR 10-bit giữ WS `0..4095` để tương thích với `grade.py`, cảm biến analog và các board khác).
  2. **Chốt công thức quy đổi 12-bit → 16-bit dùng chung giữa runtime shim H7 và UI `board.js`:**
     - VD `Math.round((val * 65535) / 4095)` hoặc `(val << 4) | (val >> 8)` (cả hai đều đảm bảo `0 → 0`, `4095 → 65535`, độ lệch giữa 2 công thức tối đa ≤ 1 LSB; nên chốt đúng 1 công thức duy nhất để số hiển thị trên UI khớp từng đơn vị với `HAL_ADC_GetValue()`).
  3. **Cập nhật UI `board.js`:**
     - Tổng quát hóa `_updateAdcVisual()` theo `bits`: khi `bits !== 12`, quy đổi `val` (`0..4095`) sang `dispVal` (`0..maxVal`), định dạng độ rộng 5 chữ số cho 16-bit (`65535 (3.30V)`), gắn `dataset.adcBits = String(bits)` và `dataset.adcVal = String(dispVal)` (giữ `dataset.adc10` cho AVR 10-bit để không ảnh hưởng hồi quy M3).
     - Khi gắn cảm biến analog (`meta?.analog`, L779), hiển thị `ADC ${dispVal}` theo độ phân giải thực của board thay vì luôn in `val` 12-bit.
     - **Điểm cần chốt rõ cho test CDP:** Thanh `<input type="range" class="adc-slider">` tiếp tục giữ `max="4095"` (giống AVR 10-bit giữ `max="4095"`, chỉ readout đổi sang `0..65535` — dễ nhất và khớp với `setAdcPhysical()` / `parts3d.js`) hay đổi thuộc tính `max="65535"` trên DOM rồi quy đổi về `0..4095` trước khi gửi WS? **UI đề xuất giữ `slider.max = "4095"` như AVR 10-bit** để đồng nhất toàn bộ `board.js` / `parts3d.js` / `scene3d.js` (0–4095 cho bước ~0,8 mV đủ mịn cho biến trở ảo).
  4. **Sửa dropdown độ phân giải ADC trong H2 Ngoại vi (`config.js` L2028):**
     - Hiện `const bitChoices = isFixedAdc ? [profAdcBits] : [12, 10, 8, 6];` — thiếu **`16`** (và **`14`**)! Khi `profAdcBits === 16`, không có `<option>` nào khớp nên dropdown rơi sai về `12-bit`.
     - Cần sửa thành: nếu `profAdcBits === 16` thì `bitChoices = [16, 14, 12, 10, 8]` (hoặc đọc từ `prof.specs.adc_resolutions` nếu backend muốn cung cấp).
  5. **Hiển thị `ADC 16-bit` nổi bật hơn:** `openBoardInfoModal()` (`app.js` L8797) đã có `ADC: 16-bit`, nhưng thanh `#config-board-specs` (`config.js` L910–917) và `.inspector-board-specs` (`app.js` L10099–10105) hiện chưa đưa `specs.adc_bits` vào — nên bổ sung khi `adc_bits` khác mặc định 12 (hoặc luôn hiển thị `ADC ${adc_bits}-bit`).
  6. **Cập nhật `partinfo.js` (L29–30):** Thêm ghi chú biến trở trên STM32H7 đọc 16-bit `0..65535` (`ADC_RESOLUTION_16B`).

---

## 4. Trả lời Câu hỏi mở (2): H563 không có Renode — UI hiển thị giống Pico là đủ?

> **Câu hỏi mở (2):** *H563 không Renode — UI hiển thị giống Pico là đủ?*

- **Kiểm tra thực tế mã nguồn `web-ui/app.js`:**
  - `applyEngineUI()` (L5563–5597): tự ẩn nút chuyển chế độ `#engine-toggle-wrap` khi `!profile?.emulator?.available`, luôn chạy ở `"native"` (Mô phỏng nhanh).
  - Inspector multi-board (L9862): tự ẩn dropdown chọn engine cho node không có emulator.
  - Nút Chấm bài `updateGradeButtonState()` (L5894): tự hiển thị `"Mô phỏng nhanh"` và chấm qua native.
  - **1 điểm hardcode cho Pico nằm ở `openBoardInfoModal()` (`app.js` L8838–8847):**
    ```js
    if (prof.emulator?.available) { ... }
    else if (prof.emulator && prof.emulator.available === false && prof.emulator.reason) {
      addSec("Firmware thật", String(prof.emulator.reason));
    } else if (String(prof.family || "").toLowerCase() === "rp2") {
      addSec("Firmware thật", "Pico chỉ hỗ trợ Mô phỏng nhanh trong M4; Firmware thật thuộc M4b");
    }
    ```
- **Kết luận & đề xuất chốt cho Câu hỏi mở (2):**
  - **Hiển thị giống Pico là ĐỦ và nhất quán** về mặt luồng sử dụng (ẩn toggle Firmware thật, chạy/chấm thuần Mô phỏng nhanh, không hiển thị nút hỏng).
  - **Để người dùng STM32 không thắc mắc vì sao H743 có nút Firmware thật còn H563 thì không**, đề xuất bridge `/api/boards` (từ `api.engines()`) trả tường minh đối tượng `emulator` khi không có Renode:
    - `nucleo_h563zi`: `{"available": false, "reason": "Renode 1.17 chưa hỗ trợ nền tảng STM32H5 — chỉ chạy Mô phỏng nhanh trong M6."}`
    - `nucleo_h743zi2` (trường hợp chưa tải bộ HAL H7): `{"available": false, "reason": "Chưa có bộ HAL STM32H7 để biên dịch firmware thật cho Renode — tạm dùng Mô phỏng nhanh."}`
  - Nhờ trường `emulator.reason` này, `openBoardInfoModal()` (L8843) **tự hiển thị đúng giải thích mà UI không cần hardcode theo `family`**, và Inspector có thể hiển thị thêm 1 dòng chú thích gọn `"Chế độ chạy: chỉ Mô phỏng nhanh"` kèm `title = prof.emulator.reason`.

---

## 5. Các vị trí khác trong `web-ui/` cần cập nhật cho M6 (rà soát theo mã nguồn hiện tại)

### 5.1. `web-ui/app.js`
- **`BOARD_FAMILY_GROUPS` (L753–763):** Thêm `{ key: "stm32h7", label: "STM32H7" }` và `{ key: "stm32h5", label: "STM32H5" }` **ngay sau `stm32g4`** (đúng §41.7, không đổi vị trí các nhóm cũ).
- **`BOARD_HINTS` (L649–653):** Thêm gợi ý cho `stm32h7`, `stm32h5`, `nucleo_h743zi2` (480 MHz VOS0, ADC 16-bit, LD1 PB0 / LD2 PE1 / LD3 PB14, B1 PC13 kích cao, USART3 PD8/PD9, FDCAN1–2) và `nucleo_h563zi` (250 MHz VOS0, Cortex-M33, LD1 PB0 / LD2 PF4 / LD3 PG4, B1 PC13 kích cao, USART3 PD8/PD9, FDCAN1–2, chỉ Mô phỏng nhanh).
- **`BOARD_SPECS_TABLE` (L779–863):** Thêm thông số bổ sung cho `nucleo_h743zi2` (`mcu: "STM32H743ZIT6 (LQFP144, Cortex-M7F)"`, `ramDetail: "1 MB RAM (DTCM 128 + AXI 512 + SRAM1–3 288 + SRAM4 64 + ITCM 64 KB)"`, `clockNote: "mặc định HSI 64 MHz, HSE 8 MHz"`) và `nucleo_h563zi` (`mcu: "STM32H563ZIT6 (LQFP144, Cortex-M33)"`, `clockNote: "mặc định HSI/2 = 32 MHz, HSE 8 MHz"`). *(Ghi chú: `formatKbSize()` L865–873 đã tự quy đổi `2048 KB → 2 MB`, `1024 KB → 1 MB`, `640 KB → 640 KB`.)*
- **`getBlankStarterCode(boardId)` (L3218–3250):**
  - Hiện chưa có nhánh `stm32h7` / `stm32h5` (sẽ rơi về fallback `#include "vhal.h"`).
  - Cần thêm nhánh `stm32h7` và `stm32h5` (chi tiết cần chốt mẫu C ở §6.1).
- **Ctrl+K `buildCommandPaletteEntries()` (L11829–11852) — phát hiện lỗi gắn nhầm từ khóa `nucleo64`:**
  - L11841 hiện viết `if (model === "nucleo64" || idName.includes("nucleo")) extraKeys.push("nucleo", "nucleo64");` → với `nucleo_h743zi2` / `nucleo_h563zi`, từ khóa `"nucleo64"` sẽ bị gắn nhầm!
  - Cần tách điều kiện: `idName.includes("nucleo")` chỉ gắn `"nucleo"`; `model === "nucleo64"` mới gắn `"nucleo64"`; `model === "nucleo144"` gắn `"nucleo144", "nucleo-144", "zio"`.
  - Bổ sung từ khóa cho H7/H5: `h7`, `h743`, `stm32h7`, `stm32h743`, `mb1364`, `480mhz`, `cortex-m7`, `16bit`, `h5`, `h563`, `stm32h5`, `stm32h563`, `mb1404`, `250mhz`, `cortex-m33`, `fdcan`.

### 5.2. `web-ui/wiring.js`
- **`boardShortDescVi(board)` (L53–59):** Thêm nhánh `model === "nucleo144"` cho `stm32h7` và `stm32h5`.
- **`boardFamilySubLabel(board)` (L82–94):** Khai báo tường minh `stm32h7` → `"STM32H7"`, `stm32h5` → `"STM32H5"`.
- **`_thumbMetaForItem("board", id)` (L355–361):** Thêm nhánh `model === "nucleo144"` với badge `"H7"` và `"H5"` (phân biệt màu sắc với nhóm `nucleo64`).
- **`stmFamilyRank(fam)` (L589–597):** Thêm `stm32h7` → `5`, `stm32h5` → `6` (fallback `7`) để Palette trái khớp thứ tự `<optgroup>` sau `STM32G4`.
- **`extraKeys` tìm kiếm Palette trái (L607–624):** Sửa lỗi `idName.includes("nucleo")` gắn nhầm `"nucleo64"` (tương tự `app.js` L11841), thêm từ khóa `h7`, `h743`, `h5`, `h563`, `nucleo144`.

### 5.3. Các phần đã kiểm tra và đã tương thích tốt với M6
- **Cổng GPIO A–K (`PE1`, `PF4`, `PG4`, `PD0/1/8/9`):** `app.js` L7486–7498 đã dùng regex `GPIO[A-K]` và `P[A-K]\d{1,2}`; `projectStore.js`, `config.js`, `scene3d.js` xử lý tên chân dạng chuỗi động, không giới hạn cổng `A..E`.
- **Serial mặc định `USART3` (`PD8`/`PD9`):** `app.js` L10124–10140 (Inspector), `wiring.js` L1409–1450 (bảng Đấu dây), `config.js` L1831–1841 (`+ Bật USART3 (115200 baud)`) và `scene3d.js` L2105 (`uartPinSet`) đều đọc động từ `prof.wiring.serial`, `prof.uart`, `prof.uarts`.
- **FDCAN1–2 & nhiều board (`H743 + G474` nối CAN):** Từ M5, `projectStore.js`, `wiring.js`, `app.js`, `config.js` (`inferPeriphFromSignal`) đã hỗ trợ `FDCAN\d+`, lọc chân `link: true` (`CANH`/`CANL`) và tô sáng chân CAN theo `prof.cans`. Chỉ cần bổ sung ghi chú `STM32H7/H5 FDCAN1–2` trong `partinfo.js` L257.

---

## 6. Các điểm cần chốt rõ ở mục 41.8 trước khi triển khai

1. **Đoạn starter code chuẩn cho `stm32h7` và `stm32h5` (`app.js` `getBlankStarterCode()`):**
   - Đề nghị Claude chốt đoạn `SystemClock_Config()` mẫu (dùng HSI không PLL, biên dịch sạch cả trên Mô phỏng nhanh lẫn Renode HAL H7 thật):
     - `stm32h7`: gọi `HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)`, `__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE3)` (hoặc `SCALE1`), `RCC_OSCILLATORTYPE_HSI`, `RCC_HSI_DIV1` (64 MHz), `RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2 | RCC_CLOCKTYPE_D3PCLK1 | RCC_CLOCKTYPE_D1PCLK1`, `FLASH_LATENCY_1`.
     - `stm32h5`: `__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE3)` (hoặc mặc định), `RCC_OSCILLATORTYPE_HSI`, `RCC_HSI_DIV2` (32 MHz, đúng trạng thái reset H563), `RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2 | RCC_CLOCKTYPE_PCLK3`, `FLASH_LATENCY_1` (và xác nhận có gọi `HAL_ICACHE_Enable()` hay để trống).
2. **Schema `boards.json` cho `nucleo_h743zi2` & `nucleo_h563zi`:**
   - Chốt `specs.adc_bits: 16 | 12` (sửa lại chỗ ghi `adc.bits:16` ở §41.2 và §41.7, giữ `adc` là mảng).
   - Chốt `layout.model: "nucleo144"`, `size: [70.0, 133.3]`, `color: "#f2f5f8"`, danh sách `headers` (Zio `CN7–CN10` `style: "female"` + morpho `CN11–CN12` `style: "male"` ở 3D; `pins[]` chỉ gồm Zio + chân onboard/CAN ~64–74 chân cho 2D gọn ở 1366×768).
   - Chốt 3 LED trong `layout.parts[]` (`LD1`/`LD2`/`LD3`, có `kind: "led"`, `role: "gpio"`, `pin`, `color`) khớp `wiring.leds[0..2]` và `leds[0..2].color`; chốt `B1` (`PC13`) `active_low: false` đồng bộ cả 3 chỗ; chốt có vẽ khối `RJ45` (`kind: "rj45"`) hay không.
   - Chốt `clock_tree.reset_mhz` (`64` / `32`) và `uart: "USART3 · ST-LINK VCP (PD8/PD9)"`, `wiring.serial: "USART3"`.
3. **Chốt H2 Clock H7/H5 (`/api/project/clock_tree`, `pinout.json`, `config_report`):**
   - Chốt `vos` (`0..3`) có ô `<select id="cfg-clock-vos">` trên form H2 chi tiết (đồng bộ với cơ chế `#cfg-clock-boost` ở M5), còn `{"sysclk_mhz": N}` và codegen tự chọn `vos` tối thiểu hợp lệ.
   - Chốt bảng ngưỡng `VOS0..VOS3` (và đề xuất trả kèm `vos_limits` trong `clock_tree`), dải `DIVP1` (`1` hoặc chẵn `2..128` ở H7; `1..128` ở H5), `DIVQ1`, danh sách `buses` (`["apb1","apb2","apb3","apb4"]` cho H7; `["apb1","apb2","apb3"]` cho H5), và các khóa `pclk3`/`pclk4`/`pll1q` trả về.
   - Chốt danh sách timer thuộc APB2 trên H743 và H563 (`TIM1, TIM8, TIM15, TIM16, TIM17`).
   - Chốt `clock_vos` xuất hiện ở cả `clock_tree().errors[]` lẫn `config_report().nodes[].issues[]` (`level: "error"`, `from: "config" | "code"`, không chặn Run).
4. **Chốt công thức ADC 16-bit & thang thanh trượt:**
   - Giữ WS `{"type": "adc", "ch": ch, "val": 0..4095}` và `slider.max = "4095"` (như AVR 10-bit).
   - Chốt chính xác 1 công thức 12-bit → 16-bit dùng chung giữa shim H7 và `board.js` (VD `Math.round((val * 65535) / 4095)` hoặc `(val << 4) | (val >> 8)`).
5. **Chốt trường `emulator.reason` khi thiếu Renode:**
   - `/api/boards` trả `emulator: { available: false, reason: "..." }` cho `nucleo_h563zi` (và `nucleo_h743zi2` khi chưa có HAL H7) để UI hiển thị lý do rõ ràng trong Modal Thông tin board và Inspector mà không phải hardcode theo `family`.
6. **Ghi nhận 2 mục chờ chủ dự án quyết (AGENTS §7):**
   - Hoãn H750 (không có board Nucleo) và xin phép tải `cmsis-device-h7` + `stm32h7xx-hal-driver` — UI không bị chặn vì mọi đường chọn engine đều đi động qua `/api/boards` (`emulator.available`).

---

## 7. Đề xuất Selector DOM & Hook nghiệm thu cho M6 (`test_m6_boards.py`)

1. **Hook JS dùng lại:**
   - `window.__vhalStudio.getActiveBoardId()` → `"nucleo_h743zi2"`, `"nucleo_h563zi"`.
   - `window.__vhalScene3d.boardModelId(nodeId?)` → `"nucleo144"` cho cả 2 board (cả 2D và 3D).
   - `window.__vhalScene3d.onboardLeds(nodeId?)` → đủ **3 phần tử** `{ name: "LD1"|"LD2"|"LD3", pin, role: "gpio", color: "#22c55e"|"#eab308"|"#ef4444", on, brightness }` cho cả H743 (`PB0`/`PE1`/`PB14`) và H563 (`PB0`/`PF4`/`PG4`).
   - `window.__vhalScene3d.screenPos(...)`, `window.__vhalConfig.report()`, `window.__vhalGetBoardSpecsMeta(prof)`, `window.__vhalBus.items(busId)`.
2. **Selector DOM chuẩn cho CDP:**
   - **Nhóm board, Palette trái & Ctrl+K:**
     - `#board-select optgroup[data-board-family="stm32h7"] option[value="nucleo_h743zi2"]` (đặt sau `stm32g4`)
     - `#board-select optgroup[data-board-family="stm32h5"] option[value="nucleo_h563zi"]` (đặt sau `stm32h7`)
     - `.palette-subhead[data-board-family="stm32h7"]`, `.palette-subhead[data-board-family="stm32h5"]`, `.palette-item[data-board-id="nucleo_h743zi2"|"nucleo_h563zi"]`
     - Ctrl+K lọc đúng với `h7`, `h743`, `h5`, `h563`, `nucleo144` (và gõ `nucleo64` **không** lẫn 2 board M6).
   - **2D / 3D `nucleo144`:**
     - 2D: `.wb2d-board[data-board-model="nucleo144"]`; 3D: `boardModelId() === "nucleo144"`, `onboardLeds().length === 3`.
   - **Starter code & Thông tin board:**
     - Board trống H743 chứa `#include "stm32h7xx_hal.h"`, `HAL_PWREx_ConfigSupply`, `SystemClock_Config`; H563 chứa `#include "stm32h5xx_hal.h"`, `SystemClock_Config`.
     - Modal Thông tin board & `#config-board-specs`: hiện `2 MB` Flash, `1 MB` / `640 KB` RAM, `480 MHz` / `250 MHz`, `ADC: 16-bit` / `12-bit`, `specs.unsimulated`.
   - **Engine H563:** `#engine-toggle-wrap` ẩn (`hidden === true`) trên `nucleo_h563zi`; Modal Thông tin board hiện lý do `emulator.reason`.
   - **Serial `USART3` & nút `B1`:**
     - `[data-inspector-serial]` mặc định nhắc `USART3`; H2 Ngoại vi `#btn-cfg-add-default-uart` ghi `+ Bật USART3 (115200 baud)`.
     - `.tactile-btn[data-btn-id="0"][data-active-low="false"]` trên cả 2 board.
   - **ADC 16-bit (H743):**
     - `#adc-subtitle` chứa `16-bit (0..65535`; kéo biến trở lên cực đại → `.adc-readout[data-adc-bits="16"][data-adc-val="65535"]` hiển thị `65535 (3.30V)`.
     - H2 Ngoại vi ADC: dropdown `[data-periph-field="bits"]` chứa tùy chọn `16` và `14` trên H743.
   - **H2 Clock (`apb3`, `apb4`, `vos`, `csi`, `clock_vos`):**
     - `#cfg-clock-source` và `#cfg-clock-pll-src` chứa `option[value="csi"]`.
     - H743 hiện đủ `#cfg-clock-apb3`, `#cfg-clock-apb4`, `#cfg-clock-vos`, thẻ `[data-clock-metric="pclk3"]` và `[data-clock-metric="pclk4"]`; H563 hiện `#cfg-clock-apb3`, `#cfg-clock-vos`, `[data-clock-metric="pclk3"]` và **không** có `#cfg-clock-apb4` / `pclk4`.
     - Đặt 480 MHz với `VOS1` trên H743 (hoặc 250 MHz với `VOS1` trên H563) → xuất hiện `.config-clock-err[data-clock-error="clock_vos"]`; đổi `#cfg-clock-vos` sang `0` (`VOS0`) → hết lỗi `clock_vos`.
     - Đặt > 480 MHz (H743) / > 250 MHz (H563) → xuất hiện `.config-clock-err[data-clock-error="clock_over"]`.
   - **G3 CAN liên board (`nucleo_h743zi2` + `nucleo_g474re`):**
     - `FDCAN1` ↔ `FDCAN1` qua transceiver hiện đúng trên `#inspector-link-bus` và tab Bus.

---

## 8. Tóm tắt các góp ý chính

1. **Mô hình `nucleo144` (Câu hỏi mở 1):** 3D dựng đủ dáng Nucleo-144 gồm Zio (`CN7–CN10`, `female`) + morpho (`CN11–CN12`, `male`) + vạch phân cách ST-LINK + 3 LED (`LD1/LD2/LD3`) + vị trí silkscreen tránh đè cổng cạnh dưới; **2D chỉ đưa nhóm chân Zio + chân onboard (~64–74 chân vào `profile.pins[]`)** để giữ bố cục gọn và đọc được trên màn hình `1366×768`.
2. **H2 Clock H7/H5 (Câu hỏi mở 3):** Nới trần `inpTarget.max` (đang kẹt `300` MHz), thêm nguồn `csi`, nới `DIVP1` (`1..128`) & `DIVQ1`, dựng động `#cfg-clock-apb3` / `#cfg-clock-apb4` và `PCLK3`/`PCLK4` (cả cây clock lẫn bảng So sánh) theo `clock_tree.buses`, cập nhật timer APB2 (`TIM1/8/15/16/17`). **Cho người dùng chọn `#cfg-clock-vos` (`0..3`)** trên form chi tiết (và tự chọn `vos` ở chế độ nhập nhanh `sysclk_mhz` + codegen), đề xuất `clock_tree` trả kèm `vos_limits`.
3. **ADC 16-bit:** Chốt dùng **`specs.adc_bits: 16`** (không dùng `adc.bits` vì `adc` là mảng); giữ giao thức WS `0..4095` và `slider.max = "4095"` để không phá tương thích ngược, chốt 1 công thức quy đổi 12→16-bit khớp giữa shim H7 và `board.js` (hiển thị `00000..65535`), đồng thời thêm lựa chọn `16`/`14-bit` vào H2 Ngoại vi ADC (`config.js` L2028).
4. **H563 không có Renode (Câu hỏi mở 2):** Hiển thị ẩn toggle giống Pico là đủ; chốt bridge trả tường minh `emulator: { available: false, reason: "..." }` để Modal Thông tin board và Inspector hiển thị lý do tự động không cần hardcode theo `family`.
5. **Danh sách board & tìm kiếm:** Bổ sung `stm32h7`/`stm32h5` sau `stm32g4` trên `#board-select` và Palette trái, sửa lỗi `idName.includes("nucleo")` gắn nhầm từ khóa `"nucleo64"` cho `nucleo144`, và chốt mẫu `SystemClock_Config()` chuẩn cho starter code H7/H5.
