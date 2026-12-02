# Rà soát hợp đồng P1 — phần bridge

Ngày: 29/11/2026. Phạm vi: bản nháp mục 31 của `PROJECT_SPEC.md`, đối chiếu mục 16.6, 20.6, 21, 23 và `coordination/EXPANSION_PHASES.md`; đọc tĩnh mã nguồn bridge và các test liên quan. Không triển khai P1, không chạy test, Python, server hay emulator. Các test dưới đây là kế hoạch, chưa phải kết quả nghiệm thu.

## Kết luận

Hướng dùng lại `btn` cho bốn part số và thêm `joystick` cho một cụm hai trục cùng SW là phù hợp với bridge hiện tại. Tuy nhiên, cần chốt các điểm dưới đây trước khi triển khai song song runtime/bridge: hợp nhất bản tin một phần, danh tính slot, ngoại lệ input đặt lúc dừng theo từng trường, chính sách SW và schema chấm bài. Câu “cache … như encoder” tại 31.6 sai với code hiện tại: encoder không có cache/replay. Không cần tăng `LIMITS adc` theo thiết kế tách `joysticks` của mục 31, nhưng tài liệu phân giai đoạn vẫn nói theo phương án cũ.

## 1. Hiện trạng và danh sách file/hàm phải đổi

Các vị trí nêu theo tên hàm để vẫn tra được khi các agent khác đang làm U1b. Không có đề xuất sửa các file này trong lượt review này.

| File / hàm hoặc hằng | Hiện trạng | Thay đổi cần cho 31.6 |
| --- | --- | --- |
| `bridge/runner.py::validate_input` | Whitelist nhận `encoder`, `keypad`, `btn`, `adc`…; `joystick` hiện bị loại. `encoder` bắt buộc đúng một trong `steps`/`sw`; số phải có `type(...) is int`. | Nhận `joystick`, kiểm `id` bằng `slot_limit("joysticks")`, kiểm ít nhất một trong `x/y/sw`; kiểm toàn bộ trường trước khi đổi cache. Trả payload firmware chỉ chứa trường giao thức, không chứa `node`. Không áp quy tắc XOR của encoder lên X/Y/SW. |
| `bridge/runner.py::Runner.__init__` | Cache nằm trong từng runner; `buttons` và `adcs` là mảng theo giới hạn runtime. Không có cache encoder. | Thêm trạng thái joystick theo slot, mặc định X/Y = 2048, SW = 0 hoặc biểu diễn thưa tương đương; thêm dấu đánh dấu input đặt lúc dừng theo từng trường joystick. |
| `bridge/runner.py::INPUT_CACHE`, `Runner.send` | Ánh xạ hiện chỉ hỗ trợ cặp `(tên cache, chỉ số)`; `send` cập nhật cache trước khi quyết định có ghi stdin. Input hợp lệ lúc dừng vẫn đổi cache dù trả `False`. | Gộp các trường joystick được gửi vào trạng thái cũ dưới `_input_lock`; không thay cả object bằng patch cuối. Mở rộng theo dõi pending theo trường; thêm riêng joystick thay vì chỉ chèn vào `INPUT_CACHE` rồi kỳ vọng cơ chế cũ đủ dùng. |
| `bridge/runner.py::Runner.input_state` | Snapshot sao chép cache, gồm `buttons`, `adcs`, `weight`, `rtc`…; không có joystick. | Thêm schema `joysticks` đã chốt. Sao chép sâu để snapshot không sửa cache. Đọc snapshot không ghi stdin, không tạo pending. |
| `bridge/runner.py::Runner.configure_inputs` | So `board` và wiring đã resolve từ plan. Xóa theo slot; lưu/khôi phục các pending input để bảo vệ giá trị đặt lúc dừng. Hàm dùng `cached()` để phát hiện snapshot đổi. | Đưa joystick vào so sánh snapshot, xóa khi slot đổi/mất hoặc board đổi; chỉ phục hồi đúng trường pending, không phục hồi cả joystick cũ. So danh tính bằng wiring điện, không dùng scene hay instance id của UI. |
| `bridge/runner.py::Runner._stdout` | Khi nhận `ready` lần đầu: replay cache và phím đang giữ dưới `_input_lock`, ghi `sync`, rồi đặt `_ready`. BTN/ADC chỉ replay giá trị khác 0. | Replay joystick trước `sync`, đúng node/slot, với X/Y = 0 vẫn được gửi. SW xử lý theo chính sách đã chốt. Không thêm replay vào `Runner.start` trước `ready`. |
| `bridge/runner.py::Runner.start` | Sau spawn thành công mới xóa `_pending_inputs`; lỗi build/spawn và Stop không tiêu thụ input cho lần chạy tới. | Nếu tách pending joystick ra cấu trúc riêng, xóa cấu trúc đó ở cùng thời điểm. Nếu dùng chung cấu trúc đã mở rộng thì kiểm lại vòng đời này, không cần đổi quy tắc thành công hiện có. |
| `bridge/server.py::create_app.websocket` | Lấy `node` mặc định `main`; node lạ bị bỏ qua; gọi runner tương ứng. Snapshot đầu đã dùng `runner.input_state()`. Broadcast snapshot sau input chỉ áp cho `weight`/`rtc`. | Thêm broadcast snapshot cho joystick hợp lệ, kể cả khi chưa chạy firmware; không lấy boolean của `send` làm dấu hợp lệ vì nó chỉ báo ghi stdin. Giữ node trên frame gửi browser. |
| `bridge/grade.py::ACTIONS`, `validate_step` | Chỉ nhận bước encoder dạng `{"encoder": 0, "steps": 3}` hoặc `{"encoder_sw": 0, "state": 1}`. Dùng `_keys`, `_idx` và `validate_input`. | Thêm action `joystick`; kiểm object con `{id,x?,y?,sw?}`, trường dư, kiểu và phạm vi. Dùng cùng quy tắc payload với WS, giữ quy tắc một hành động mỗi bước. |
| `bridge/grade.py::describe` | Tạo mô tả encoder và các bước cũ cho báo cáo. | Mô tả id và các trường joystick thật sự được đặt; giữ ưu tiên `desc`. |
| `bridge/grade.py::run_step` | Gửi tin encoder trực tiếp qua `fw.send`; không đi qua `Runner.send`. | Gửi patch joystick xuống firmware, không chèn thời gian chờ ngầm hoặc giá trị mặc định cho trường bị bỏ. Test tiếp theo dùng `wait`/`expect` như cũ. |

Các đường đi đã có, cần kiểm nhưng không mặc nhiên phải sửa:

- `bridge/projects.py::runtime`, `parts`, `slot_limit`: `runtime()` nạp và cache module `c-runtime/project/project.py`; `slot_limit(key)` ưu tiên `policy.LIMITS[key]`, nếu thiếu mới tìm `max` theo `key` trong `parts()["parts"]`, không có thì trả 0. Dùng nguyên accessor này cho joystick; hiện runtime còn version 3 và chưa có `joysticks`. Thay runtime trên đĩa không tự hot reload module đã nạp.
- `bridge/server.py::create_app.get_runner`, `sync_nodes`, `run`: runner riêng từng node đã cung cấp ranh giới cache. `run` gọi `configure_inputs` bằng `plan.wiring` trước `start`, broadcast khi cache bị xóa. `sync_nodes` xóa runner khi node mất/đổi thư mục hoặc nguồn dự án thuộc node thay đổi; chỉ sửa `scene.json`/`vhal.json` không tự tạo runner mới. Cache joystick nằm trong runner sẽ hưởng cơ chế này, không cần thêm cache toàn cục theo node.
- `bridge/server.py::create_app.parts`, `wiring_check`, `project_analyze` và `bridge/projects.py::check_wiring`: giữ vai trò chuyển tiếp runtime; không tự đếm chân ADC hay tự diễn giải điện của năm part.
- `bridge/grade.py::validate_scenario`, `Firmware.__init__`: chỉ phải mở rộng nếu chốt thêm `initial.joystick`. Hiện whitelist `initial` không có joystick; bản nháp mới chỉ yêu cầu bước chấm, chưa bắt buộc initial.
- `bridge/clients.py::Client.enqueue`, `critical`: `input_state` đã là frame quan trọng. Không cần sửa ngay, nhưng broadcast sau mỗi lần kéo cần có thể làm đầy hàng đợi frame quan trọng; cần kiểm tải trước khi quyết định có coalescing theo node.
- Các test hiện có so sánh nguyên snapshot, ví dụ `bridge/tests/test_stopped_inputs_c1.py::test_offline_edit_survives_board_change_only_for_edited_slot`, sẽ cần bổ sung trường joystick khi triển khai. Đây là cập nhật kỳ vọng schema cộng thêm, không được bỏ các assertion bảo vệ input cũ.

## 2. Những chỗ hợp đồng còn mơ hồ hoặc mâu thuẫn

### 2.1 “Như encoder” không mô tả đúng cache hiện tại

`validate_input` nhận encoder nhưng `INPUT_CACHE`, `Runner.send`, `Runner.input_state` và replay trong `_stdout` không lưu encoder, kể cả `sw`. `bridge/tests/test_phase_f6.py::test_only_held_keys_replayed` kiểm không phát lại encoder; chỉ phím keypad đang giữ được phát lại. Mục 21.6 nói encoder/keypad không có giá trị đặt lúc dừng, trong khi code thực tế vẫn giữ `held_keys` keypad. Vì vậy không nên kế thừa mô tả F6 chung chung; P1 phải định nghĩa trạng thái riêng và giữ nguyên hành vi F6.

### 2.2 Patch X/Y/SW và tính nguyên tử

31.3 cho phép chỉ X, chỉ Y hoặc SW nhưng không nói bản tin nhiều trường có hợp lệ không. Ví dụ gửi X = 100, Y = 3000, sau đó `{"type":"joystick","id":0,"x":4095}`: Y phải còn 3000, SW phải còn trạng thái trước. Nếu lưu nguyên tin cuối thì mất Y/SW. Cũng chưa rõ bản tin X hợp lệ nhưng Y sai có cập nhật X không; cần loại cả bản tin để cache và firmware không lệch nhau. Các giá trị bool trong Python cũng không được coi là số nguyên giao thức.

### 2.3 `id` là slot, không phải instance id

Bridge không biết danh tính instance trong scene. `btn.id`, `adc.ch`, `encoder.id` đều là chỉ số slot; node chọn runner ở server. P1 cần nói rõ `id` là chỉ số 0-based trong `plan.wiring.joysticks`. Khi xóa slot 0, joystick cũ ở slot 1 lùi về 0 thì không tự chuyển cache theo instance. Ngay cả hai part khác nhau dùng cùng cấu hình chân cũng không thể phân biệt chỉ bằng wiring; đây là giới hạn của hợp đồng 16.6.

### 2.4 Xóa cache: toàn cụm hay từng trục; ngoại lệ lúc dừng

“Đấu dây joysticks đổi” có thể bị hiểu là xóa tất cả joystick khi bất kỳ slot nào đổi, hoặc chỉ xóa slot đổi. Cần chọn rõ phạm vi khi chỉ thay `sw`, bỏ `sw`, đổi X/Y, xóa slot, đổi board. Đặc biệt, pending hiện tại bảo vệ theo slot. Giả sử lần chạy cũ có Y = 3500 và SW = 1; sau Stop chỉ đặt X = 100 rồi đổi board. Nếu đánh dấu cả joystick là pending, khôi phục cả object sẽ mang Y/SW cũ sang board mới, trái mục 16.6. Phải bảo vệ từng trường X/Y/SW được gửi khi không có process sống, và reset các trường còn lại.

Stop đơn thuần không biến giá trị của lần chạy trước thành “đặt lúc dừng”. Trong code, pending chỉ sinh khi nhận tin hợp lệ mà process vắng/đã thoát; nó bị tiêu thụ sau spawn thành công, không phải sau `ready`. Cần giữ đúng điều kiện này cả khi biên dịch lỗi, spawn lỗi, process thoát tự nhiên và Run bị hủy.

### 2.5 SW chưa có chính sách trạng thái đầy đủ

31.6 nhắc “giá trị cuối” nhưng test chỉ nói giữ trục; 31.7 mô tả click núm mà chưa nói nhấn/nhả qua hai tin hay một xung. Cần chốt SW được giữ qua Stop/Run hay reset về 0. Với slot không có chân `sw`, chưa rõ nhận bản tin SW thì bỏ qua, báo lỗi hay cache. Không nên ánh xạ SW sang `btn.id`: SW thuộc slot joystick, không chiếm ngân sách `buttons` theo thiết kế 31.2.

### 2.6 Nguồn giới hạn và tài liệu phân giai đoạn chưa đồng bộ

31.2 chọn `joysticks = 2` độc lập `adc = 4`, còn EXPANSION_PHASES mục P1 nói joystick chiếm hai kênh ADC và có thể nâng `adc` lên 6–8; phần phân công Codex còn nói input mới cho Hall/rung và nới LIMITS. Theo 31.1/31.4, bốn part số vẫn gửi `btn`, không có loại tin Hall/rung mới. Cần cập nhật diễn giải để runtime/bridge không thực hiện hai phương án khác nhau. `slot_limit` là sức chứa tối đa, không phải số slot đang nối trên một node; validator hiện không kiểm số phần tử thật trong wiring.

### 2.7 Snapshot và lưu/mở là hai cơ chế khác nhau

31.6 chưa định nghĩa `input_state.joysticks`; nếu không bổ sung, tab mới không biết giá trị cache. `websocket` hiện chỉ broadcast sau `weight`/`rtc`, nên chuyển tiếp xuống firmware không đủ đồng bộ các tab. Trong khi đó, cache Runner chỉ ở RAM server, không tự lưu vào zip/dự án. Tiêu chí 31.8.3 “lưu/mở, Undo/Redo giữ … giá trị” cần nêu nơi UI lưu và thời điểm UI gửi lại; không được hiểu bridge tự nhận diện dự án/instance và phục hồi giá trị vĩnh viễn.

### 2.8 Schema bước chấm không cùng cú pháp encoder thực tế

31.3 nêu `{"joystick":{"id":0,"x":4095}}` và gọi là “cùng cú pháp … encoder”; encoder bridge thực tế có id ở action và steps/state ở cấp ngoài. Cú pháp lồng được đề xuất cho joystick dùng được, nhưng phải ghi đây là schema riêng, không suy ra `{"joystick":0,"x":4095}` cũng hợp lệ. Chưa nói `initial`, trộn X/Y/SW trong cùng bước và mặc định đầu mỗi test.

### 2.9 H1 cần runtime nhận diện đủ các chân joystick

31.2 dẫn dữ liệu điện sang “mục 26” nhưng chưa nêu cấu trúc điện thể hiện cả VRx và VRy. Runtime phải kiểm cả hai chân ADC, kể cả khi chỉ một chân chịu quá áp. Bridge không được đoán điện áp từ giá trị X/Y; 4095 là giá trị raw, không phải nguồn cấp 5 V. Tránh biến thay đổi cache thành một nguồn tính điện thứ hai.

## 3. Đề xuất câu chữ thay/bổ sung cho mục 31

Các đoạn sau là đề xuất chốt hợp đồng, chưa phải hành vi đã hỗ trợ.

### A. Thay dòng đầu 31.6: trạng thái, khóa và patch

> Tin `joystick` đi tới runner của `node` (vắng thì `main`); node không tồn tại bị bỏ qua như các input cũ. `id` là chỉ số 0-based trong `plan.wiring.joysticks` của node, không phải instance id của scene. Tin có ít nhất một trường `x`, `y`, `sw`; cho phép kết hợp nhiều trường. X/Y là số nguyên 0–4095, SW là số nguyên 0/1, không nhận bool. Thiếu trường nào thì giữ nguyên trường ấy; khi chưa có trạng thái, mặc định `{x:2048,y:2048,sw:0}`. Bất kỳ trường được khai báo nào sai thì bỏ toàn bộ tin, không đổi cache và không ghi firmware. Bridge chuẩn hóa payload chỉ còn `type`, `id` và các trường trạng thái hợp lệ được gửi.

Lý do: một validator dùng được cho WS và bộ chấm; tránh mất Y khi chỉ gửi X, tránh cập nhật nửa bản tin. Có thể bỏ trường ngoài giao thức khi chuẩn hóa WS như input cũ; schema kịch bản chấm vẫn từ chối trường dư bằng `_keys`.

### B. Bổ sung 31.6: replay và snapshot

> Joystick là trạng thái tuyệt đối, cache trong từng runner theo slot. Sau `ready` lần đầu của mỗi lần Run, bridge phát lại trạng thái đã đặt của từng slot, theo thứ tự id, trước `sync`; X/Y bằng 0 và SW bằng 0 vẫn là giá trị hợp lệ cần bảo toàn. Không phát lại encoder, không thay hành vi keypad. `input_state` thêm `joysticks`, là object có khóa id dạng chuỗi và giá trị `{x,y,sw}` đầy đủ cho các slot đã được đặt; object rỗng nghĩa là chưa đặt slot nào. Slot không có trong snapshot dùng mặc định 2048/2048/0. Snapshot không làm phát sinh input hoặc pending. Mỗi input joystick hợp lệ làm broadcast `input_state` của đúng node, kể cả lúc dừng; khi xóa cache vì wiring đổi cũng broadcast như mục 16.6.

Lý do: schema thưa tránh tạo cache cho linh kiện chưa có; snapshot và replay dùng cùng trạng thái. Nếu tải kéo cần gây quá tải, có thể gộp snapshot mới nhất theo node trong cùng ranh giới sự kiện, nhưng không được đảo thứ tự status/ready hay bỏ input xuống firmware.

### C. Thay dòng xóa cache ở 31.6: danh tính và pending từng trường

> Khi Run, so từng phần tử `plan.wiring.joysticks[i]` đã chuẩn hóa của cùng node bằng bộ chân `(x,y,sw)`; `sw` vắng được coi là không nối. Slot đổi bất kỳ chân nào hoặc biến mất thì xóa toàn bộ trạng thái cũ của slot; đổi board thì xóa toàn bộ joystick của node. Không xóa các slot khác chỉ vì một slot đổi. Sau khi xóa, phục hồi riêng từng trường X/Y/SW nhận hợp lệ lúc không có firmware sống theo ngoại lệ 16.6; trường không được đặt lúc dừng trở về mặc định. Input pending được tiêu thụ khi spawn thành công như runner hiện tại. Thay dự án/xóa node tuân vòng đời runner của 23.5. Không chuyển cache theo instance scene khi slot lùi chỉ số.

Lý do: cụm joystick là một danh tính điện; bảo vệ theo trường tránh đưa Y/SW cũ sang cấu hình mới. Pending của slot không còn nối vẫn chỉ là giá trị chờ cấu hình tới, không được tạo slot hay vượt kiểm wiring runtime.

### D. Bổ sung 31.3 và 31.7: SW

> SW là trạng thái nhấn giữ: nhấn gửi `sw:1`, nhả gửi `sw:0`; bridge không tự sinh timeout hay nhả. SW được cache/replay cùng trục. Runtime bỏ qua tác động lên chân khi slot không có `sw`; bridge vẫn giữ trạng thái hợp lệ theo slot. Thêm/bớt chân SW khi Run được xem là đổi danh tính slot theo 31.6.

Lý do: nhất quán với mức tuyệt đối của `btn`, dễ kiểm nhấn giữ và tránh phát sinh xung không được chỉ định. Nếu muốn SW luôn nhả khi Run lại thì phải chốt phương án khác và sửa đồng thời snapshot/replay/test; bản nháp hiện chưa quyết định điều này.

### E. Thay dòng giới hạn ở 31.6 và làm rõ 31.2

> Bridge lấy sức chứa bằng `projects.slot_limit("joysticks")`: ưu tiên `runtime.LIMITS`, fallback `parts().parts[].max` theo `key`, không có thì 0. Runtime P1 công bố `LIMITS["joysticks"] = 2`; không nâng `LIMITS["adc"] = 4`. Joystick không chiếm slot `adc` hoặc `buttons`; runtime vẫn kiểm năng lực và xung đột chân thật của cả hai trục và SW. Bốn part số chỉ dùng `btn`, tính chung giới hạn `buttons` hiện có. Giới hạn áp theo từng node, thống nhất WS/cache và luật chấm; đây không phải số part thực tế đang nối. Khởi động lại bridge sau khi cập nhật runtime để nạp policy mới.

Lý do: khớp code accessor, tránh hardcode 2 trong bridge, không trộn ngân sách slot với chân phần cứng. Cần điều phối cập nhật EXPANSION_PHASES theo phương án này; review không sửa tài liệu đó.

### F. Thay câu bộ chấm tại 31.3 và bổ sung 31.6

> Bước mới có đúng một action: `{"joystick":{"id":0,"x":4095,"y":2048,"sw":0},"desc":"..."}`; `desc` tùy chọn. Object con có `id` bắt buộc và ít nhất một trong X/Y/SW; cho phép một hoặc nhiều trường, cùng validation và semantics patch như WS. Không nhận dạng `{"joystick":0,"x":4095}`. Bước gửi tin `type:joystick` tại thời điểm ảo hiện tại, không tự chờ hoặc tự nhả; các bước `wait`/`expect` dùng như cũ. Mỗi test bắt đầu với trạng thái runtime 2048/2048/0, độc lập cache Run và test trước. P1 chưa thêm `initial.joystick`; muốn đặt trước `sync` phải bổ sung schema và thứ tự gửi initial bằng một thay đổi hợp đồng riêng.

Lý do: đủ cho yêu cầu bước chấm hiện tại, không tự mở rộng `initial` chưa được yêu cầu. Bộ chấm dùng `Firmware`, không đi qua Runner, nên replay cache của UI không được tham gia điểm số.

### G. Làm rõ tiêu chí 31.8.3 và kiểm điện 31.8.4

> Stop/Run cùng cấu hình giữ trạng thái joystick ở cache bridge. Lưu/mở và Undo/Redo giữ giá trị theo dữ liệu UI lưu; UI gửi lại trạng thái của đúng node/slot sau thao tác và sau khi cấu hình Run mới đã được áp dụng, theo cơ chế 16.7. Bridge không lưu cache vào file dự án. Runtime H1 kiểm quá áp trên cả VRx và VRy theo VCC, mức logic/pull-up và dòng của các part mới; bridge tiếp tục chuyển nguyên kết quả wiring/analyze/feasibility và đo điện như H1.

Lý do: phân định dữ liệu bền của UI và cache theo tiến trình; tránh hứa giữ giá trị sau restart bridge mà không có nguồn phục hồi. Điện phải được suy ra từ cấu hình/runtime, không từ raw input.

## 4. Danh sách test sẽ viết

Đề xuất đặt test P1 mới trong `bridge/tests/test_phase_p1.py`, bổ sung kiểm snapshot cũ tại các file liên quan. Không tạo hoặc chạy các test trong lượt này. Những test phụ thuộc lựa chọn hợp đồng ở mục 3 chỉ viết sau khi chốt.

| Tên test đề xuất | Hành vi kiểm |
| --- | --- |
| `test_joystick_valid_partial_and_combined_inputs` | Chỉ X, chỉ Y, chỉ SW và mọi tổ hợp hợp lệ; biên 0/4095, SW 0/1; payload chuẩn hóa bỏ node trước firmware. |
| `test_joystick_rejects_invalid_patch_atomically` | Id âm/quá giới hạn/bool, thiếu id, không có trường trạng thái, số thực/chuỗi/bool/null, X/Y ngoài biên, SW ngoài 0/1; một trường sai làm cả patch không đổi cache và không tới firmware. |
| `test_joystick_limits_come_from_runtime` | Monkeypatch LIMITS khác 2; kiểm WS, cache và grade cùng nhận biên mới; fallback parts.max khi thiếu LIMITS; thiếu cả hai trả 0 và từ chối. Không tăng số kênh ADC hay nút. |
| `test_joystick_partial_merge_preserves_other_fields` | X rồi Y rồi SW rồi X: giữ các trường trước; X đầu tiên dùng Y = 2048, SW = 0; hai slot không trộn. |
| `test_joystick_stop_run_replays_before_sync` | Trạng thái đang chạy được giữ qua Stop/Run cùng wiring; replay đúng một lần mỗi ready đầu; kiểm thứ tự trước sync, X/Y = 0 không bị lọc. |
| `test_joystick_sw_hold_release_and_optional_pin` | SW giữ/nhả được cache và replay đúng; runtime không tác động chân khi thiếu SW; thêm/bỏ SW làm reset danh tính slot. |
| `test_joystick_rewire_only_invalidates_changed_slot` | Đổi riêng X, Y, SW, bỏ slot, đổi board; slot khác giữ nguyên; so wiring resolve, không dựa scene. |
| `test_joystick_compacted_slots_do_not_inherit_old_identity` | Xóa joystick đầu khiến phần tử sau lùi: cache ở slot có bộ chân đổi bị xóa, không tự di chuyển giá trị theo scene id. |
| `test_joystick_offline_patch_protects_only_edited_fields` | Cũ Y = 3500/SW = 1, Stop chỉ đặt X = 100 rồi đổi board/wiring: X = 100, Y = 2048, SW = 0; test thêm nhiều patch lúc dừng và slot không còn nối. |
| `test_joystick_pending_lifecycle` | Input trước Run đầu, sau thoát tự nhiên; Stop không tạo pending; lỗi build/spawn không tiêu thụ; spawn thành công tiêu thụ như cũ; tin sai không tạo/gỡ bảo vệ. |
| `test_joystick_ready_race_preserves_last_patch` | Gửi patch trước/during ready và sau ready; không mất cập nhật do replay hoặc chồng thứ tự; không ghi vào process đã stop. |
| `test_joystick_snapshot_reconnect_and_live_broadcast` | Tab mới nhận đủ snapshot theo node; tab khác nhận cập nhật lúc chạy và lúc dừng, kể cả `send` trả False vì chưa có firmware; snapshot sao chép sâu, không thay pending/ghi stdin. |
| `test_joystick_nodes_are_isolated` | Hai node cùng id 0 có trạng thái khác; vắng node chọn main; node lạ bị bỏ; Run/Stop A không xóa B. |
| `test_joystick_project_and_node_lifecycle` | Xóa/tạo lại node, đổi thư mục và đổi source theo `sync_nodes` xóa cache đúng node; sửa scene đơn thuần không xóa. |
| `test_joystick_grade_step_validation` | Schema lồng hợp lệ, desc, giới hạn runtime; từ chối schema phẳng, trường dư, patch rỗng/sai và nhiều action trong một bước; lỗi có vị trí test/bước. |
| `test_joystick_grade_protocol_and_description` | `run_step` gửi đúng patch, không tự chờ/nhả; `describe` đọc đủ trường và ưu tiên desc. Dùng firmware giả để kiểm luồng, không chỉ so hàm validator với chính nó. |
| `test_joystick_grade_test_isolation` | Mỗi test bắt đầu mặc định, không kế thừa cache UI/test trước; `initial.joystick` bị từ chối nếu giữ phạm vi đề xuất; expect sau wait dùng đồng hồ ảo hiện có. |
| `test_p1_legacy_v3_project_and_f6_protocol` | Dự án v3 một board và nhiều node vẫn qua analyze/Run/grade; btn 7, adc 3 giữ hợp lệ; encoder không replay, keypad chỉ replay phím đang giữ như test F6 hiện tại. |
| `test_p1_digital_parts_use_existing_btn_path` | Các part số mới qua btn/state và cache cũ; không nhận loại tin Hall/rung riêng. Dùng fixture runtime thật để xác nhận active_low tạo đúng mức/cạnh, không chỉ echo giao thức. |
| `test_joystick_drag_flood_keeps_control_and_node_order` | Kéo nhanh trong lúc UART/GPIO/bus/network phát nhiều; queue vẫn hữu hạn, status/ready không mất, snapshot cuối đúng khi reconnect; input và node khác không bị đói. |
| `test_p1_h1_runtime_results_are_forwarded` | API parts/wiring/analyze/feasibility chuyển dữ liệu v4 nguyên vẹn; VCC 5 V quá áp ở riêng từng trục, thiếu pull-up ở part số; native power và emulator không có live measurement giữ hợp đồng H1. |
| `test_p1_native_and_emulator_input_grade_parity` | Khi runtime P1 sẵn sàng: X/Y/SW được firmware HAL, Arduino và IDF đọc đúng ở native, Renode F446, QEMU Arduino/IDF; SW kích đúng cạnh; chấm bài dùng cùng patch và mặc định. Chạy có điều phối, tách hạ tầng khỏi sai firmware. |

Ngoài test bridge, tiêu chí lưu/mở/Undo/Redo và lò xo joystick phải có nghiệm thu UI P1 sau H2. Bridge không thể chứng minh chúng chỉ bằng test cache. Hồi quy đầy đủ chỉ chạy sau khi U1b kết thúc và tới cửa kiểm được điều phối, không khởi động bridge từ lượt review này.

## 5. Rủi ro hồi quy G1–G4 và H1

| Nhóm | Rủi ro cụ thể | Bằng chứng/kiểm cần giữ |
| --- | --- | --- |
| G1 — node và vòng đời | Dùng cache joystick toàn cục làm id 0 của A ghi đè B; phát snapshot thiếu node; xóa cache mọi node khi Run A; giữ input của node đã xóa. | Giữ `get_runner`/`sync_nodes` và `node_broadcast`; mở rộng `test_parallel_route_replay_stop_and_shutdown`, `test_removed_node_cache_and_unknown_ws_input`, `test_wrapped_project_and_source_cache_identity`. Không đổi chính sách một emulator cùng lúc hay Stop tất cả. |
| G2 — UART/GPIO | Chèn replay sau sync hoặc đổi `_input_lock` có thể làm GPIO từ `link_inputs()` đến sai thứ tự, chậm UART hoặc hồi phục xung đột chân sai. SW bị gửi nhầm qua btn tạo cạnh trên linh kiện khác. | Giữ trusted `send_link`, startup inputs, `router.begin/configure`; hồi quy `test_real_stopped_uart_drop_gpio_cache_and_restart`, `test_real_gpio_conflict_then_input_recovery`. Kiểm runtime coi cả X/Y/SW là chân đã dùng để tránh dây liên board giành chân joystick. |
| G3 — I2C/CAN | Nới whitelist quá rộng để nhận joystick có thể vô tình nhận các tin nội bộ từ browser; snapshot khi kéo cần làm chậm bus log/response. Chuyển joystick thành ADC chung có thể sai ownership chân. | Giữ tách `validate_input` và `send_link`; giữ test `test_api_can_409_metadata_and_browser_guard`, `test_i2c_fast_path_ignores_slow_logs_and_rejects_second_master`, thứ tự CAN và giới hạn log. Không đổi quy tắc native-only/409 của node có bus liên board. |
| G4a — ESP-NOW | Thay đường node hoặc reset runner không đầy đủ có thể để radio cũ sống, hoặc traffic kéo cần làm ảnh hưởng pacing và broadcast. | Giữ `radio.begin/configure`, lọc tin firmware/browser tại `node_broadcast`; hồi quy `test_pacing_reset_project_change_and_slow_ui`, `test_api_409_system_metadata_snapshot_and_browser_guard`. |
| G4b — Wi-Fi/TCP/UDP/MQTT | Broadcast input_state liên tục là frame critical, có thể làm client overflow/reconnect; sửa nhánh WS có thể chặn `mqtt_publish` đặc biệt hoặc mở whitelist tin mạng từ browser. | Giữ thứ tự xử lý `mqtt_publish`, `network.begin/configure`, giới hạn queue; hồi quy `test_browser_allowlist_ui_publish_and_wifi_409`, thứ tự TCP/UDP và MQTT. Kiểm đồng thời kéo joystick với mạng, không chỉ từng tính năng đơn lẻ. |
| H1 — điện và dòng | Thiếu dữ liệu điện v4 hoặc chỉ kiểm VRx sẽ bỏ sót quá áp VRy; bốn part dùng buttons có yêu cầu pull-up/cực tính khác nhau. Nếu bridge tự ánh xạ ADC/SW hoặc tự suy điện từ raw sẽ lệch mô hình runtime và báo cáo. | Giữ chuyển tiếp `parts`, `check_wiring`, `feasibility`; không thay `PowerTracker.configure/begin/receive/stop` để xử lý input. Hồi quy `test_api_real_model_fake_firmware_and_markdown`, `test_battery_integrates_constant_load_and_run_resets`, `test_emulator_has_no_live_measurements`; thêm kiểm v4 cho hai trục và dòng module từ runtime. |

Các rủi ro trên là dự báo từ đường mã đang có, không phải lỗi đã được tái hiện. Lượt này chỉ tạo báo cáo; không có kết luận hồi quy xanh hoặc P1 đã sẵn sàng triển khai.
