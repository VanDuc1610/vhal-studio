# Góp ý hợp đồng Giai đoạn P2c — MCP23017 & PCA9685 (từ phía `web-ui/`)

Tài liệu rà soát dự thảo `PROJECT_SPEC.md` mục 34 dựa trên kiến trúc thực tế của `web-ui/` (`projectStore.js`, `wiring.js`, `workbench2d.js`, `scene3d.js`, `board.js`, `app.js`). Không sửa mã nguồn; chỉ nêu những gì UI cần, các điểm đang mơ hồ/mâu thuẫn và đề xuất chốt hợp đồng trước khi mở P2c.

---

## 1. Các điểm mơ hồ / mâu thuẫn cần chốt ngay trong mục 34

### 1.1. Số lượng module mở rộng trên mỗi node (`max: 1` hay `max > 1`?)
- Mục 34.1 viết `"MCP0:GPA3"` / `"PCA0:5"` với chú thích *"số 0 là thứ tự module trên node"*, gợi ý có thể gắn nhiều hơn 1 module cùng loại.
- Tuy nhiên toàn bộ thiết bị `shape: "i2c"` hiện nay trong `vhal.json` (`wiring.i2c.<type>`) đều là `max: 1`, lưu 1 giá trị duy nhất và có slot `i2c.<type>`.
- Nếu cho `max > 1` (mảng module), khi người dùng xóa `MCP0` thì chỉ số `MCP1` bị dồn về `MCP0` hoặc để trống khe, dễ làm đứt/lệch toàn bộ chuỗi `"MCP1:GPA0"` của các LED/nút đang nối.
- **Đề xuất:** Ở P2c chốt **`max: 1` cho `mcp23017` và `max: 1` cho `pca9685` trên mỗi node**, nhưng vẫn giữ tiền tố cố định `"MCP0:"` và `"PCA0:"` để sau này nâng lên nhiều module không vỡ schema `vhal.json`. (1 MCP23017 + 1 PCA9685 đã cung cấp 16 GPIO + 16 PWM mỗi node, dư cho ví dụ `16_p2c_expanders`.)

### 1.2. Schema `vhal.json` cho `INTA`/`INTB` (MCP23017) và `V+` (PCA9685)
- Mọi part I2C trước P2c chỉ lưu 1 số thập phân địa chỉ (VD `"bme280": 118`). MCP23017 là thiết bị I2C **đầu tiên** vừa có địa chỉ I2C vừa có 2 chân tín hiệu tùy chọn nối về MCU (`INTA`, `INTB` cho EXTI).
- **Cần chốt rõ trong §34.1–34.2:**
  - `wiring.i2c.mcp23017` chấp nhận cả số nguyên `32` (khi không nối `INTA`/`INTB`) lẫn object `{"addr": 32, "inta"?: "PA0", "intb"?: "PA1"}` (hoặc luôn là object khi có `inta`/`intb`, còn mặc định khi chỉ nối I2C thì giữ số nguyên cho gọn).
  - Trong `GET /api/parts` `version: 7`, `inta` và `intb` cần khai báo `optional: true, need: "in"` (không có `bus: true`, không phải `probe: true`) để UI cho phép nối về chân GPIO/EXTI của MCU mà không bắt buộc nối mới promote slot `i2c.mcp23017`.
- **Với chân nguồn `V+` của PCA9685 (§34.3):**
  - Đề xuất khai báo `{ "role": "vplus", "label": "V+", "power": true }` trên `pca9685` (người dùng nối `V+` vào `5V` hoặc nguồn ngoài/adapter trong `scene.json` `wires`).
  - Cần chốt luật nguồn cho servo nối `PCA0:*`: mặc định servo nối kênh `PCA0:n` ăn nguồn trực tiếp từ rail đang nối `PCA0.vplus` (không bắt người dùng nối thêm dây `vcc` từ 16 servo về chân `5V` của MCU và không sinh cảnh báo H1 quá dòng rail MCU).

### 1.3. Mâu thuẫn giữa khóa `"servo"` và `"servo_ext"` + giới hạn bộ đếm
- Dòng 3625 ghi ví dụ `"servo": ["PCA0:0", "PCA0:1"]`, nhưng dòng 3626 lại viết: *"Giới hạn `leds 8`, `buttons 8`, `servo 2` vẫn giữ. Riêng servo qua PCA9685 có giới hạn **16**, tính theo khóa mới `servo_ext`."*
- Đây là điểm quan trọng nhất cần chốt thống nhất giữa runtime, bridge và UI:
  - **Phương án A (UI khuyến nghị mạnh):** Dùng **chung 1 khóa `"servo"`** trong `vhal.json` (khớp ví dụ dòng 3625), không thêm khóa `servo_ext`. Luật kiểm giới hạn trong `check_wiring` tách 2 hạn mức: tối đa **2** phần tử nối chân MCU và tối đa **16** phần tử nối chân `PCA0:*` (tổng ≤ 18; khi không có PCA9685 giới hạn giữ đúng 2 như cũ).
    - *Lợi ích lớn cho UI:* Giữ nguyên 1 kiểu `slot` là `servo.0 .. servo.17`, không phải nhân đôi logic `attachObjectToHorn`, `anim.follow.inst`, Undo/Redo, Inspector, và `vhal.json` v6 giữ nguyên byte tự nhiên.
  - **Phương án B (tách khóa `"servo_ext"`):** Nếu runtime bắt buộc tách `"servo_ext": ["PCA0:0", ...]` (bỏ qua khóa khi rỗng như `F6_OMIT_WHEN_EMPTY_KEYS`), cần ghi rõ: (i) ví dụ dòng 3625 phải sửa thành `"servo_ext"`, (ii) `slot` của servo nối PCA9685 là `servo_ext.0..15`, và (iii) khi người dùng đổi chân của 1 servo từ `PA11` sang `PCA0:0` trong Inspector, `projectStore.js` sẽ phải chuyển slot giữa 2 mảng `servo` ↔ `servo_ext`.
- **Tổng giới hạn `leds 8` và `buttons 8`:** Cần chốt rõ `8` là **tổng cộng cả MCU + mở rộng** (vừa khớp ví dụ `16_p2c_expanders`: 8 nút GPA + 8 LED GPB).

### 1.4. Định dạng tin WebSocket `gpio`, `pwm`, `servo`, `btn` cho linh kiện nối chân mở rộng
- Hiện tại `board.js`, `app.js` và `scene3d.js` đang nhận:
  - `gpio`: `{"type": "gpio", "pin": <0..7>, "val": 0|1}` (`pin` là **số chỉ số slot `leds.i`**, không phải tên chân `"PA5"`).
  - `pwm`: `{"type": "pwm", "pin": <0..7>, "duty": 0..1}` (`pin` là chỉ số slot `leds.i`).
  - `servo`: `{"type": "servo", "id": <0..1>, "us": 0..2500}` (hiện hard-code 2 servo trong `board.js`, `app.js`, `scene3d.js`).
  - `btn` (UI gửi đi): `{"type": "btn", "id": <0..7>, "state": 0|1}` (`id` là chỉ số slot `buttons.i`).
- Mục 34.2 đang ghi: *"tin `gpio` có `pin: "MCP0:GPB0"`"*, *"kênh nối servo phát tin `servo` (`us`); kênh nối LED phát `pwm`/`gpio`"*.
- **Cần chốt dứt khoát 1 chuẩn chung cho tin WS:**
  - Nếu runtime/bridge phát **`pin` là chuỗi `"MCP0:GPB0"` / `"PCA0:5"`** (thay vì chỉ số `0..7`): hãy ghi rõ cho cả `gpio`, `pwm`, và `servo` (VD `{"type": "servo", "id": 0..17, "us": ...}` hoặc `{"type": "servo", "pin": "PCA0:0", "us": ...}`). UI có thể hỗ trợ **cả hai** (nếu `typeof msg.pin === "number"` thì ánh xạ thẳng `leds[msg.pin]`; nếu `typeof msg.pin === "string"` thì tra bảng `pinName → slot` của node hiện tại), nhưng hợp đồng cần chốt rõ kiểu bridge phát ra để test không lệch.
  - Xác nhận tin vào nút nhấn nối `MCP0:GPA0` (nằm ở `buttons[i]`) vẫn gửi `{"type": "btn", "id": i, "state": 0|1}` như nút nối MCU — để toàn bộ 2D Inspector, 3D click/hold/toggle của nút & 4 part P1 chạy lại y nguyên không phải sửa!

### 1.5. Danh sách loại linh kiện được nối chân mở rộng & định dạng chọn địa chỉ PCA9685
- **Linh kiện F5 dùng chung khóa `buttons`/`leds` (`pir`, `line`, `obstacle`, `reed`, `relay`):** Mục 34.1 nêu *"MCP23017: `led`, `button` và 4 part số của P1; PCA9685: `servo`, `led`"*. Cần chốt rõ các part F5 dùng chung khóa `buttons`/`leds` có được phép nối chân mở rộng không, để bộ lọc danh sách chân ở UI khớp 100% với `check_wiring`.
- **Địa chỉ PCA9685 (0x40–0x7F trừ 0x70 = 63 giá trị):**
  - MCP23017 chỉ có 8 địa chỉ (`0x20–0x27`, decimal `32..39`) → dùng `type: "enum", values: [32..39], default: 32` rất gọn trong `select[data-i2c-addr]`.
  - PCA9685 có 63 địa chỉ → đề xuất dùng `type: "i2c_addr", default: 64, min: 64, max: 127` (ô nhập hex hoặc select có gắn `data-i2c-addr`, cấm `0x70` = 112) thay vì dropdown 63 dòng dài. Nếu vẫn dùng `enum` 63 phần tử, UI vẫn render được `<select data-i2c-addr>` nhưng trải nghiệm sẽ kém hơn ô hex + danh sách gợi ý nhanh (`0x40`, `0x41`, `0x42`, `0x43`).
- **Tương tác với tab Cấu hình H2:** Xác nhận H2 chỉ đối chiếu các chân MCU (`SDA`/`SCL`, `INTA`/`INTB`) và bỏ qua các chuỗi `"MCP0:*"` / `"PCA0:*"` (không báo lỗi "chân không tồn tại trên board").

---

## 2. Những gì `web-ui/` cần thay đổi để nối LED / nút / servo vào chân của module

Hiện tại `web-ui/` mặc định 100% rằng mọi dây tín hiệu nối giữa `1 chân linh kiện (instPin)` và `1 chân trên Board MCU (boardPin)`. Để hỗ trợ chân mở rộng sạch sẽ, UI cần nâng cấp 5 lớp:

### 2.1. Danh mục `GET /api/parts` (`version: 7`) — đề xuất metadata tổng quát
Giống cờ `probe: true` ở P2b giúp UI xử lý đầu đo ảo mà không phải hard-code theo tên loại, đề xuất runtime gắn metadata chuẩn cho chân mở rộng trên `mcp23017` và `pca9685`, ví dụ:
```json
{
  "role": "gpa0",
  "label": "GPA0",
  "ext_pin": true,
  "ext_name": "GPA0",
  "ext_caps": ["in", "out"]
}
```
và ở cấp part: `"ext_prefix": "MCP"` (cho `mcp23017`), `"ext_prefix": "PCA"` (cho `pca9685`).
- Nhờ metadata này, `projectStore.js` tự phân biệt 4 nhóm chân:
  1. `bus: true` (`sda`, `scl`) → nối bus I2C của board;
  2. `need: "in", optional: true` (`inta`, `intb`) → nối GPIO/EXTI tùy chọn về MCU;
  3. `power: true` (`vcc`, `gnd`, `vplus`) → nối đường nguồn;
  4. `ext_pin: true` (`gpa0..gpb7`, `ch0..ch15`) → cấp ra làm chân đích cho linh kiện khác, **không** bắt nối về MCU khi promote slot `i2c.mcp23017`/`i2c.pca9685`!

### 2.2. Bảng chân & Inspector (`projectStore.js`, `wiring.js`, `app.js`)
- Viết hàm tổng hợp `store.getEligiblePinsForInstance(inst, pinDef, nodeId)` trả về 2 nhóm:
  - Nhóm 1 (`<optgroup label="Chân MCU">`): chân hợp lệ của `profile.pins`.
  - Nhóm 2 (`<optgroup label="MCP23017 (MCP0)">` / `<optgroup label="PCA9685 (PCA0)">`): chỉ hiện khi module mở rộng tương ứng **đã được đặt và nối I2C** trên cùng `nodeId`, và chỉ hiện cho loại linh kiện được phép (`led`, `button`, P1, `servo`).
- Cập nhật kiểm tra chân hợp lệ trong `app.js` (dòng ~9281 `validPinNames`) để `"MCP0:GPB0"` / `"PCA0:5"` không bị gán nhãn lỗi `⚠ không có trên board`.
- Xử lý xóa module mở rộng: khi xóa `mcp23017` hoặc `pca9685` đang có LED/nút/servo nối vào, **không tự xóa mất dây/linh kiện con** mà để `check_wiring` báo lỗi thiếu `MCP0`/`PCA0` trên các slot con — nhờ vậy bấm Undo sẽ phục hồi nguyên trạng toàn bộ mạch!

### 2.3. Vẽ dây & nối dây trực tiếp trên 2D (`workbench2d.js`) và 3D (`scene3d.js`)
- **Phân giải đầu dây đích:** Mở rộng `_getBoardPinWorldPos(pinName, ...)` (3D) và `_getBoardPinPos2D(pinName, ...)` (2D) bằng 1 bước kiểm tra trước: nếu `pinName` khớp `/^(MCP|PCA)(\d+):(.+)$/i`, tìm instance module mở rộng trên cùng `nodeId` và lấy trực tiếp tọa độ chốt chân tương ứng (`gpa0`..`gpb7` hoặc `ch0`..`ch15`) trên module đó! Khi di chuyển module mở rộng hoặc LED/servo trên 2D/3D, dây nối giữa chúng tự cập nhật theo thời gian thực.
- **Tương tác click nối dây 2 chiều (linh kiện ↔ chân mở rộng):**
  - Đang chọn chốt `LED.pin` / `Button.pin` / `Servo.pin` → tô sáng xanh (`.is-wire-valid` / cyan glow) cả các chân MCU hợp lệ **lẫn** các chân `ext_pin` trên `MCP23017`/`PCA9685` đã nối I2C; click vào `MCP0:GPB0` sẽ gọi `store.setInstancePin(ledId, "pin", "MCP0:GPB0")`.
  - Chiều ngược lại: click trực tiếp vào chốt `ext_pin` trên `MCP23017`/`PCA9685` → tô sáng các chân tương thích của LED/nút/servo đang có trên bàn để hoàn tất nối dây!
- **Bố cục 2D không bị quá dài ở 1366×768:**
  - Thẻ 2D hiện xếp toàn bộ chân thành 1 cột dọc (`h = 24 + n×9`), với 22 chân sẽ cao ~222 px.
  - Cần bổ sung chế độ **thẻ 2D 2 cột chân** cho module mở rộng:
    - `mcp23017`: cột trái `VCC, GND, SDA, SCL, INTA, INTB` + `GPA0–7` (hoặc chia 2 dãy `GPA0–7` trái / `GPB0–7` phải, I2C+INT ở cạnh trên), chiều cao thẻ gọn ~110–130 px.
    - `pca9685`: cột trái `CH0–7`, cột phải `CH8–15`, cụm `VCC, GND, V+, SDA, SCL` ở cạnh trên/trái, giữ thẻ nhỏ gọn và đọc rõ từng số kênh `0..15`.
- **Mô hình 3D (`parts3d.js`):**
  - `mcp23017`: breakout DIP-28/SOIC-28 (~46 × 26 mm), dãy 8 chân `GPA0–7` một bên, dãy 8 chân `GPB0–7` bên đối diện, dãy `VCC/GND/SDA/SCL/INTA/INTB` một đầu, nhãn sống hiển thị 16 bit A/B (chấm sáng theo mức bit).
  - `pca9685`: board xanh đậm 16 kênh đặc trưng (~62 × 25 mm), cầu đấu xanh lá `V+/GND` ở trên, header I2C cạnh trái, 4 cụm × 4 kênh `0..15` (chân vàng tín hiệu) dọc cạnh dưới, nhãn sống hiển thị tần số PWM & số kênh đang hoạt động.

### 2.4. Bộ đếm giới hạn & Bảng mạch ảo (`wiring.js`, `board.js`)
- **Bộ đếm `servo` trên thư viện (`wiring.js`) & kiểm trần trong `projectStore.js`:**
  - `projectStore.countInstancesForPart` / `addInstance` cần tính giới hạn động cho `servo`: `2` khi chưa có `pca9685`, nâng lên `18` (2 MCU + 16 PCA9685, hoặc `16` nếu tách `servo_ext`) khi trên node đã đặt `pca9685`.
  - Tooltip bộ đếm `servo` khi có PCA9685: hiển thị rõ `"Đã dùng a/2 chân MCU · b/16 kênh PCA9685"`.
  - Bộ đếm `leds` (`n/8`) và `buttons` (`n/8`): cập nhật tooltip ghi rõ `"Đã dùng n / tối đa 8 (gồm cả chân mở rộng MCP23017/PCA9685)"`.
- **Mở rộng `board.js` & `scene3d.js` hỗ trợ tới 16+ servo:**
  - Thay mảng cố định 2 phần tử `servoUnits` / `hwState.servos = [0, 0]` bằng mảng động theo số servo đang đấu dây (tối đa 18), chỉ hiển thị các unit đang dùng để Bảng mạch ảo & Ngăn Thuộc tính phải không bị phình thừa ở 1366×768.
  - Với LED nối `PCA0:*` và `MCP0:*`: hiển thị bình thường trong `#led-bank` và 3D LED (độ sáng theo `duty` khi nối PCA9685, bật/tắt theo `val` khi nối MCP23017).

### 2.5. Hook nghiệm thu đề xuất bổ sung vào §34
Để test CDP P2c (`test_p2c_expanders.py` & `p2c_accept_final.py`) rõ ràng như P1/P2a/P2b:
- Giữ nguyên `window.__vhalScene3d.screenPos({ inst, role })` — tự động trả tọa độ 3D của các chốt `gpa0..gpb7`, `ch0..ch15`, `inta`, `intb`, `vplus` trên module mở rộng.
- Giữ nguyên `partVisualState(ledInstId)` (kiểm LED nối `MCP0:GPB*` / `PCA0:*`) và `hornDeg(servoInstId)` (kiểm góc servo nối `PCA0:*`).
- Đề xuất thêm thuộc tính DOM chuẩn:
  - `select[data-i2c-addr]` cho địa chỉ MCP23017 & PCA9685 (đồng nhất P2a/P2b);
  - `.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPA0"]` cho chốt chân mở rộng trên 2D để test CDP dễ định vị và click nối dây thật bằng chuột.

---

## 3. Tóm tắt danh sách câu hỏi cần chốt trước khi viết code P2c
1. **Số module / node:** Chốt `max: 1` mỗi loại (`MCP0`, `PCA0`) hay hỗ trợ mảng `MCP0..MCP7`?
2. **Schema `wiring.i2c.mcp23017`:** Số nguyên `32` hay object `{"addr": 32, "inta"?: "PA0", "intb"?: "PA1"}`?
3. **Khóa servo trên PCA9685:** Dùng chung mảng `"servo"` (tối đa 2 MCU + 16 PCA, không thêm khóa mới) hay tách khóa `"servo_ext"`?
4. **Định dạng tin WS `gpio`/`pwm`/`servo` cho chân mở rộng:** `pin` là chuỗi `"MCP0:GPB0"` / `"PCA0:5"` hay chỉ số slot `0..7` / `0..17`? Và nút nối MCP23017 vẫn gửi `{"type":"btn","id":i,"state":0|1}`?
5. **Part F5 (`relay`, `pir`, `line`, `obstacle`, `reed`):** Có được nối chân mở rộng MCP23017 không?
6. **Prop `address` của PCA9685:** Dùng `type: "i2c_addr"` (64..127, cấm 112) hay `enum` 63 giá trị?
7. **Metadata `GET /api/parts` v7:** Có gắn `ext_pin: true`, `ext_caps`, `ext_prefix` (tương tự `probe: true` ở P2b) không?
