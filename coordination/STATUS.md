# Bảng điều phối

| Module | Agent | Trạng thái | Ghi chú |
| :--- | :--- | :--- | :--- |
| `c-runtime/` | Claude | ✅ F1 runtime (16.2–16.4); ✅ E4.2 runtime | F1: check_project 124/124. E4.2: L476 firmware thật trên Renode + HX711/DS3231/`serial` trên Renode; check_emu 32/32, check_boards 60/60, check_project 85/85, check_labs 120/120, check_devices 20/20 |
| `bridge/` | Codex | ✅ (1 việc nhỏ E4.2) | E4 + live emulator: 100 pass + 1 skip (Claude chạy 2026-11-21 trên runtime E4.2); lab07 Renode = native trên L476/F446 |
| `web-ui/` | Gemini | ✅ (1 test cần sửa kỳ vọng) | `test_e4_l476_hx711_ds3231.py` 9/10: ca "L476 không có Firmware thật" nay sai theo thiết kế E4.2 |

**Giai đoạn F1 (mở 2026-11-22)** — trình dựng dự án tự do: linh kiện theo instance, `scene.json`, danh mục linh kiện từ runtime, giao diện 2D trước, 3D để F2. Hợp đồng ở PROJECT_SPEC mục 16; brief `BRIEF_F1_CODEX.md`, `BRIEF_F1_GEMINI.md`.
- Claude: runtime 16.2–16.4 ✅ (2026-11-22).
  - `project.parts()`, `check_wiring()`, `check_scene()`, `slot_of()`; `analyze` thêm `issues`/`connections`/`scene`; `scene.json` đi qua bộ lọc; `LIMITS` có `hx711`.
  - `resolve_wiring` viết lại trên bộ gom lỗi. So với bản E4 trên 20.000 đấu dây ngẫu nhiên (6 board): trùng 100 % kết quả, cảnh báo và lỗi đầu tiên.
  - `check_project` 124/124 (39 ca F1).
  - `test_phase_f1.py` của Codex chạy với runtime thật: 16/16.
  - `pytest bridge/tests` toàn bộ: 418 pass, 2 fail, 1 skip. Hai ca fail (`test_ten_consecutive_run_stop_no_orphan`, `test_real_temp_replay_first_read_over_http_ws`) qua khi chạy riêng và khi chạy cả file. Nguyên nhân: lúc đó có một lần `pytest bridge/tests` khác của agent khác chạy cùng giờ, và QEMU của nó bị đếm là "sót".
- **Quy tắc:** không chạy test live emulator song song giữa các agent.
- **F1 ĐÓNG ngày 2026-11-22.** Nghiệm thu lần 2 sau khi Codex sửa C1, Gemini sửa G1/G2 (chạy tuần tự): `f1_accept_final` 21/21, `f1_accept_combos` 7/7, `test_f1_workbench` 13/13, `test_e4` 10/10, `ui_check` 58/58, `pytest bridge/tests` 431 pass + 1 skip, `check_project` 124/124. Việc kế tiếp: hợp đồng F2 (renderer 3D) khi người dùng quyết.
- **F2 MỞ ngày 2026-11-22** (bàn làm việc 3D; PROJECT_SPEC 17; brief `BRIEF_F2_GEMINI.md`, `BRIEF_F2_CODEX.md`).
  - Claude: `boards.json → layout` (⏳); nghiệm thu bằng click chuột thật qua `__vhalScene3d.screenPos` khi Gemini xong.
  - Gemini: phần chính. Trong lúc chờ `layout` thật, dùng layout giả đúng định dạng 17.2.
  - Codex: test nhỏ và hồi quy.
  - **Cập nhật 2026-11-22:** Gemini và Codex đã nộp báo cáo F2 (Gemini `test_f2_scene3d` 13/13, fps 41–43 trên SwiftShader). **F2 chưa đóng**, còn ba việc:
    1. ~~Claude chưa làm `boards.json → layout`~~ ✅ xong 2026-11-22: `gen_pins.py` sinh `layout` cho 5 board; `check_project` có `t_f2_layout`, đã thử cố ý làm hỏng 5 kiểu và test đều bắt được. Thay đổi so với layout giả của Gemini: J3 chân 7 của ESP32 là `GND` (không phải `NC`); hai hàng Arduino cách 48,26 mm; hai hàng DevKitC cách 25,4 mm. UI tự ưu tiên `profile.layout`, nên Gemini **nên xóa `FALLBACK_BOARD_LAYOUTS`** để chỉ còn một nguồn dữ liệu;
    2. Gemini chưa làm 17.4b (nạp `.glb`), vì điều khoản thêm sau khi Gemini làm xong;
    3. Claude chưa nghiệm thu bằng chuột thật.
- **F2 ĐÓNG ngày 2026-11-22.** Nghiệm thu bằng chuột/phím thật của CDP (`coordination/f2_accept_final.py` 16/16): dựng `Final` chỉ trong 3D trên layout thật, I2C1_ALT chọn theo chân PB7/PB6, kéo thả + Ctrl+Z/Y, 2D cùng dữ liệu, Run code thật (servo 1500→1000 µs, bơm, LCD trên cảnh), tháo dây SCK bằng click + Delete (B nhận 50 g, không nhận 500 g của A), cảnh đứng yên không vẽ. Đo năng lực vẽ SwiftShader (CPU) khi chạy: 27–34 fps; GPU thật chưa đo. Hồi quy chạy tuần tự: `test_f2_scene3d` 17/17, `f1_accept_final` 21/21, `f1_accept_combos` 7/7, `test_f1_workbench` 13/13, `ui_check` 58/58, `check_project` 137/137, `pytest bridge/tests` 434 pass + 1 skip. Góp ý không chặn cho Gemini: linh kiện mới được xếp khá xa board nên board trông nhỏ khi Vừa khung.
- **F3 ĐÓNG ngày 2026-11-22.** Nghiệm thu bằng chuột/phím thật (`coordination/f3_accept_final.py` 19/19): kéo-để-gắn servo/LCD/2 cân vào mount, board + pivot qua menu, vhal.json giống hệt khi không vỏ, runtime kiểm scene UI ghi = ok, kéo cả thiết bị + Ctrl+Z, Run code thật (cửa xả −45° rồi 0°, Stop giữ góc), chặn trùng mount, chuột phải Gỡ khỏi vỏ giữ X/Z thế giới (hạ xuống bàn), Delete vỏ giữ linh kiện + Ctrl+Z, 2D có vỏ và ghim; SwiftShader 34–40 fps. Hồi quy tuần tự: `test_f3_device` 10/10, F2 16/16 + 17/17, F1 21/21 + 7/7 + 13/13, `ui_check` 58/58, `check_project` 156/156, `pytest bridge/tests` 445 pass + 1 skip (một lượt sạch). Góp ý đã đưa vào F4: vật thể mới đặt đè lên mạch tại gốc; dây có thể che thân linh kiện khi nắm.
- **U1 MỞ ngày 2026-11-28**: làm lại UI/UX (PROJECT_SPEC 30; `BRIEF_U1_GEMINI.md` = U1a, `BRIEF_U1_CODEX.md` = phần bridge của U1b).
  - **H2 hoãn tới sau U1.**
  - Nền:
    - review người mới `UX_REVIEW_NEWBIE.md` (Claude chạy UI thật + Codex đọc code);
    - phỏng vấn `U1_INTERVIEW.md` (Codex + Gemini soạn câu hỏi, Claude hỏi chủ dự án 12 câu).
  - **U0 (Claude) XONG:**
    - menu Mẫu / Mở bị `overflow:hidden` của topbar cắt → `overflow-x: clip`;
    - "Tự nối tín hiệu" xếp chân theo rủi ro (strapping/BOOT 3, LED/nút/SDA/SCL có sẵn 2), PIR trên ESP32 giờ vào GPIO4 thay GPIO0;
    - ẩn `type/key` và slot nội bộ; nhãn máy chủ tiếng Việt;
    - `ui_check` thêm 2 ca menu nhìn thấy.
    - **Hồi quy U0:** `ui_check` 61/61, F1 13/13, E4 10/10, F5 12/12, F7 25/25, G1 18/18, G3 27/27, G4 9/9, H1 12/12.
    - Lưu ý: chạy test UI với `TEMP` mặc định. Đặt TEMP vào `.agent_tmp` thì build Firmware thật lỗi vì đường dẫn có dấu.
  - **Runtime U1b (Claude) XONG:**
    - `parts()` thêm `group` / `title` / `tags` / `popular` + `groups` / `popular_boards` (giữ `name`);
    - `code_pins`, `pin_defines`;
    - `t_u1` 8/8.
  - **Bridge U1b (Codex) XONG:** `/api/project/code_pins`, `/api/project/pin_defines`; `test_phase_u1` + `test_server` 65/65 (Claude chạy).
  - **U1a ĐÓNG ngày 2026-11-29** (Gemini sửa 7 vòng theo `coordination/U1A_FAILS_R2..R7.md`; báo cáo `web-ui/REVIEW_U1A_REPORT.md`). Hồi quy tuần tự, chuột/phím thật:
    - test UI: `test_u1a_layout` 11/11, `ui_check` 61/61, E2 7/7, E3 10/10, E4 10/10, F1 13/13, F2 17/17, F3 10/10, F4 15/15, F5 12/12, F6 7/7, F7 25/25, G1 18/18, G2 12/12, G3 27/27, G4 9/9, H1 12/12;
    - nghiệm thu: F1 21/21 + 7/7, F2 16/16, F3 19/19, F4 36/36, F5 17/17, F6 18/18, F7 22/22, G1 19/19, G2 24/24, G3 34/34, G4 20/20, H1 22/22.
    - Script nghiệm thu dùng `coordination/u1a_nav.py` cho các nút đã chuyển vào menu/ngăn phải, mở trang với `?view=3d`, và lệnh CDP có giới hạn 600 s.
    - Lưu ý: đo khung hình F4-7b trên SwiftShader dao động 28–31 fps theo tải máy (lúc máy bận ban đêm còn 10–12 fps). Chạy lại một mình thì đạt.
    - Việc U1a còn sót chuyển sang U1b (`BRIEF_U1B_GEMINI.md` mục 9).
  - **U1b ĐÓNG ngày 2026-11-29, U1 ĐÓNG** (Gemini sửa 2 vòng theo `coordination/U1B_FAILS_R1.md`, `R2.md`; báo cáo `web-ui/REVIEW_U1B_REPORT.md`). Hồi quy tuần tự:
    - test UI: `test_u1b_newbie` 10/10, `test_u1a_layout` 11/11, `ui_check` 61/61, E2–H1 đều xanh (F5 12/12, F7 25/25 theo thứ tự nhóm 30.3);
    - nghiệm thu: F1–F7, G1–G4, H1 như U1a; **`u1b_accept_final` 6/6** (thẻ mẫu nạp đúng board và Run được, Serial mở sau Run đầu, Chèn #define HAL/Arduino chỉ dòng của linh kiện trên bàn, Ctrl+K bằng phím);
    - `check_project` 420/420; `pytest bridge/tests` 773 xanh + 1 skip (chạy từ gốc workspace).
    - Lỗi vòng 2: thẻ mẫu đầu nạp ví dụ `generic` (bàn trống) → lọc bỏ ví dụ `generic` khỏi thư viện mẫu.
    - Script: F6 s3 chờ `DONE 128` trên Renode tăng 30 → 90 s (stepper chạy theo HAL_Delay thật, chậm khi máy bận).
  - **ĐÓNG P1 và P2a ngày 2026-11-30** (Claude).
    - **Nghiệm thu:** `p1_accept_final.py` 12/12, `p2a_accept_final.py` 9/9; UI `test_p1_parts` 8/8, `test_p2a_sensors` 7/7.
    - **Hồi quy tuần tự:**
      - runtime: check_project 478/478, check_boards 64/64, check_devices 30/30, check_labs 138/138, check_emu 46/46 (gồm p1 3/3, p2a 3/3);
      - bridge: pytest 966 đạt + 1 skip;
      - UI: ui_check 61/61, U1a 11/11, mọi test UI E2–P2a đạt; accept F1–P2a + F1 combos + U1b đạt.
    - **Trượt trong lượt dồn, chạy riêng thì đạt:**
      - F4 fps: test 15/15, accept 36/36;
      - newbie U1b-6a: 10/10.
    - **Sửa test cũ khóa danh mục v3:** `check_project` (F1/F6/H1), `bridge/tests/test_phase_f7.py`, `web-ui/tests/test_f6_parts.py`. Nay kiểm `>= 3` / theo `PARTS_VERSION`.
    - **Thư viện Arduino (người dùng duyệt 30/11):** Adafruit_BME280 2.3.0, BH1750 1.3.0, Adafruit_ADS1X15 2.6.2, Adafruit_INA219 1.2.3 trong `C:hal-toolsrduino-libs`; ví dụ `esp32_arduino/16_p2_thu_vien_i2c` chạy đúng ở native + QEMU.
  - **ĐÓNG P2b ngày 2026-11-30** (Claude; PROJECT_SPEC 33).
    - **Nghiệm thu:** `p2b_accept_final.py` 10/10; UI `test_p2b_measure` 8/8.
    - **Runtime:** check_project 490/490, check_emu 49/49 (gồm ví dụ thư viện `16_p2_thu_vien_i2c` trên QEMU).
    - **Hồi quy tuần tự:** pytest bridge 1140 đạt + 1 skip; UI và accept F1–P2b + U1b đều đạt.
    - **Trượt trong lượt dồn, chạy riêng thì đạt:** pytest `test_api_websocket_headless_mock_shutdown` (7/7 lần), F4 fps (15/15), newbie U1b-6a (10/10), F6 accept QEMU/Renode timing (18/18), U1b collect2 do EDR (6/6).
  - **P2c MỞ ngày 2026-11-30** (PROJECT_SPEC 34 đã chốt từ góp ý `bridge/` + `web-ui/REVIEW_P2C_CONTRACT.md`; `BRIEF_P2C_CODEX.md`, `BRIEF_P2C_GEMINI.md`).
    - **Runtime (Claude):** danh mục v7 (42 part), chân mở rộng `MCP0:GPxn` / `PCA0:n`, servo 2 MCU + 16 PCA, mô hình MCP23017/PCA9685 trong `vhal_devices.c` (native + agent QEMU mailbox v8) và C# Renode; ví dụ `17_p2c_expanders` (3 board).
      - `t_p2c` 6/6, `t_p2c_native` 5/5 (gồm 2 bài sai: quên GPPU, PRE_SCALE khi thức), `t_p2c_models` 1/1 (ca biên thanh ghi);
      - `check_emu --only p2c` 3/3 (Renode F446, QEMU Arduino + IDF); `--only p2b` 4/4 với agent mới.
      - Không đọc tĩnh được GPPU từ code, nên thiếu pull-up là cảnh báo lúc chạy `mcp_no_pullup`, không phải mục H1 (đã ghi vào spec 34.5).
    - **Bridge (Codex) XONG:** `bridge/REVIEW_P2C_REPORT.md`, `test_phase_p2c.py`; pytest P1–P2c 353/353 (Claude chạy).
    - **UI (Gemini) XONG sau vòng 1** (`P2C_FAILS_GEMINI_R1.md`: test đọc ô LED lúc đang nằm trong Inspector + cực tính LED theo board áp nhầm cho chân khác): `test_p2c_expanders` 6/6, `test_p1_parts` 8/8, `test_p2a_sensors` 7/7, `test_p2b_measure` 7/7.
    - **Nghiệm thu** `coordination/p2c_accept_final.py` 9/9 (chuột thật).
    - **P2c ĐÓNG 2026-12-01.** Hồi quy toàn bộ (`.agent_tmp/pc_*`):
      - runtime: check_devices 30/30, check_project 520/520 (gồm P3), check_emu 53/53;
      - bridge: pytest 1173 pass (5 ca QEMU grading lỗi do vhal.c hỏng tạm 3 phút lúc sửa P3; chạy lại 6/6);
      - UI: ui_check 61/61, mọi test UI xanh trừ F2/F5/F6 thiếu 2 part P3 mới (việc P3 của Gemini); u1a 11/11 khi chạy lại; newbie 9/10 (U1b-6a tour, chập chờn đã biết);
      - nghiệm thu: 18 script đạt hết, trừ F4 fps 23–24 trên SwiftShader (chập chờn đã biết).
    - **P3: hợp đồng đã chốt** PROJECT_SPEC 35 (01/12), dùng góp ý `bridge/REVIEW_P3_CONTRACT.md` và `web-ui/REVIEW_P3_CONTRACT.md`; brief `coordination/BRIEF_P3_CODEX.md`, `BRIEF_P3_GEMINI.md`. Đã giao 01/12 03:02: Codex (PID 33712, `bridge/`) và Gemini (PID 14132, `web-ui/`; gồm sửa F2/F5/F6 cho 2 part mới).
    - **Bridge P3 (Codex) xong 03:10:** `bridge/tests/test_phase_p3.py` 67/67 (gồm ca native ví dụ 18); p2a/p2b/p2c vẫn xanh (357). Báo cáo `bridge/REVIEW_P3_REPORT.md`.
    - **UI P3 (Gemini) xong sau 2 vòng** (`P3_FAILS_GEMINI_R1/R2.md`): test_p3 riêng lẻ đã xanh từng ca; F2/F5/F6 xanh lại; nghiệm thu `p3_accept_final.py` 8/8 (e1–e6).
    - **P3 ĐÓNG 2026-12-01.** Hồi quy toàn bộ:
      - runtime: check_devices 30/30, check_project 520/520, check_labs 138/138, check_boards 64/64, check_emu 56/56;
      - bridge: pytest 1233 pass; 9 test cũ so nguyên `input_state` được Codex cập nhật cho khóa `ds18b20` (15/15); G2 7E1 chạy lại qua;
      - UI + nghiệm thu: `test_h1_power` treo 30 phút trong lượt chung (đã giết), sau đó máy quá tải làm f6/p1/p2a/p3 lỗi; chạy riêng: h1 12/12, test_p3 6/6, nghiệm thu p3 9/9, p2a 9/9, p1 12/12, f6 18/18;
      - còn lại chỉ F4 fps trên SwiftShader (chập chờn đã biết).
    - **Thư viện Arduino P3** (OneWire, DallasTemperature, Adafruit_NeoPixel, FastLED) chưa tải: cần người dùng đồng ý.
- **M1 (PROJECT_SPEC 36, chốt 01/12 sau góp ý `bridge/REVIEW_M1_CONTRACT.md`, `web-ui/REVIEW_M1_CONTRACT.md`):**
  - **Runtime (Claude):**
    - `boards.json`: `nucleo_f401re`, `stm32f407g_disc1` (72 chân A–E, `pins[].onboard`, `leds[].color`, layout 66×97 P1/P2), `layout.model` cho mọi board;
    - shim F4: `VHAL_STM32F4_LITE` (F401/F411 thiếu TIM6/7/8/12–14, USART3, CAN…), PWM cổng D/E;
    - H2 `BOARD_CLOCK`;
    - Renode: repl/startup/linker 2 board, `_AFMAP` cổng D/E; DS18B20 Renode hook trước khi ghi GPIO (sửa F1 bỏ sót cạnh);
    - ví dụ: F401 01–06, F407 01–05, F103 thêm 14 (BME280/BH1750) và 18 (DS18B20; WS2812 chỉ native);
    - lab: F401 cả 9 lab, F407 lab01–03 (`disc1.c`). Lab F103: không khai báo vì board mặc định không có nút, LED PC13 kích thấp, lab viết theo chân Nucleo; cần starter riêng sau này.
  - **Kết quả runtime:** check_boards F401 13/13, F407 11/11; check_labs F401 37/37, F407 19/19; check_emu m1 7/7 (gồm F103 14, 18), p3 3/3; check_project 524 + t_m1 8/8.
  - **Bridge (Codex):** `test_phase_m1.py` 20/20 (sau khi thêm `_AFMAP` cổng D/E cho lab03 F407 trên Renode).
  - **UI (Gemini):** `test_m1_boards.py` 7/7 sau vòng 1 (Bảng mạch ảo hiện LED hàn sẵn khi bàn trống); F2/F4/F7/H2/U1a/U1b/G1 vẫn xanh.
  - **Nghiệm thu:** `coordination/m1_accept_final.py` 7/7.
  - **M1 ĐÓNG 2026-12-01.** Hồi quy toàn bộ:
    - runtime: check_devices 30/30, check_project 532/532, check_labs 174/174, check_boards 88/88, check_emu 67/68;
    - bridge: pytest 1291 pass, 0 fail;
    - UI + nghiệm thu: xanh trừ vài ca trong lượt chung. Chạy riêng: p2a 7/7, u1a 11/11, ui_check 61/61 (sửa ca đếm board thành 9), ESP32 emu 6/6 (ca build thư viện lỗi trong lượt chung);
    - còn lại: U1b-6a tour, F4 fps (chập chờn đã biết).
- **M2 mở 2026-12-01** (ESP32-S3, ESP32-C3):
  - người dùng đồng ý tải công cụ vào `C:hal-tools`: `esp32s3-libs` 4.0.0, `esp32c3-libs` 4.0.0, `esp-rv32` 2512, QEMU riscv32 `esp_develop_9.2.2_20261109` (~1,1 GB, đang tải vào `C:hal-tools\m2-downloads`, kiểm SHA-256 theo package index);
  - dự thảo PROJECT_SPEC 37; Codex (PID 24664) và Gemini (PID 6512) đang viết góp ý hợp đồng.
  - **Hợp đồng chốt** (PROJECT_SPEC 37) sau góp ý của Codex và Gemini. Runtime (Claude): 4 id, chip/framework/specs, shim native S3/C3, QEMU theo chip (`esp32s3`, `esp32c3` riscv32), ví dụ 3/id, lab01–03. Bridge (Codex): `test_phase_m2.py`. UI (Gemini): `test_m2_boards.py` 5/5 sau 3 vòng (R1 test, R2 bus `ws2812` về chân onboard, R3 P2c: `workbench2d.render()` xóa SVG giữa click nối dây).
  - **Lỗi thật tìm ra khi hồi quy (01–02/12):**
    - F2 layout S3/C3: `LAYOUT_RESERVED` chỉ theo họ; thêm khóa `esp32s3` (GPIO35–37, 43/44) và `esp32c3` (GPIO20/21), test tra theo `chip`;
    - **Windows 11 bóp timer/CPU của tiến trình nền**: `HAL_Delay(1)` native ~10 ms (2048 bước stepper 21 s thay vì ~2 s). Sửa: `vhal.c` gọi `SetProcessInformation(ProcessPowerThrottling)` trước `timeBeginPeriod`; `tools.no_timer_throttle()` áp cho QEMU (mọi chế độ), Renode và tiến trình cầu nối;
    - QEMU không còn bị bóp thì tràn vòng đệm 256 sự kiện của agent (F6 09_conveyor: stepper 40/128, 595 = 3): agent chờ host rút bớt (≤ 100 ms) ở thời gian thực thay vì bỏ sự kiện;
    - `ui_check` B đếm 13 board.
  - **Kết quả:** runtime check_boards 112/112, check_labs 210/210, check_emu 68/68 + m2 12/12 + esp32 6/6 + p3q 2/2; pytest bridge 1359 + 5 ca hết giờ khi máy tải (chạy lại 9/9 đạt); UI + nghiệm thu xanh (F6 18/18, P2c 6/6, ui_check 61/61), trừ U1b-6a (tour, chập chờn đã biết) và F4 fps SwiftShader (đã biết).
  - **M2 ĐÓNG 2026-12-02.**
- **M3 mở 2026-12-02** (Arduino AVR: Uno R3, Nano, Mega 2560; PROJECT_SPEC 38 chốt sau `bridge/REVIEW_M3_CONTRACT.md`, `web-ui/REVIEW_M3_CONTRACT.md`; brief `BRIEF_M3_CODEX.md`, `BRIEF_M3_GEMINI.md`):
  - chỉ Mô phỏng nhanh; `avr_check` bằng avr-gcc thật (core arduino:avr 1.8.7 + avr-gcc 7.3.0 chép từ Arduino IDE trên máy vào `C:\vhal-tools\avr`, không tải mạng);
  - Codex: bridge xong (`bridge/avr.py`, `test_phase_m3.py`, `REVIEW_M3_REPORT.md`), chờ runtime để chạy test;
  - Gemini: đang làm UI;
  - Claude: runtime (boards.json 3 id, shim AVR, `project.avr_check`, `board_hint`, ví dụ, lab).
  - **Runtime M3 (Claude) XONG 02/12 ~02:30:**
    - `boards.json`: `uno_r3`, `nano_v3`, `mega2560_r3` (family `avr`, `fqbn`, `logic_v` 5 — board khác 3.3, `specs.eeprom_kb/adc_bits`, `avr` {mcu, variant, board_define, flash_max, ram_max}, layout thật có khe 160 mil, `headers[].style/labels`, LED `role`);
    - shim native dùng lại shim Arduino ESP32 với `VHAL_AVR` (`esp32_pin_name` -> `D13`/`A0`; ADC 10 bit theo `analogReference`; `analogWrite` chỉ PWM trên chân PWM; `attachInterrupt` nhận số ngắt; `micros` bước 4 µs; Serial1–3 Mega; clock 16 MHz) + `boards/avr/` (`avr/io.h` PORTx/DDRx/PINx proxy sinh từ `pins_arduino.h` của core, `EEPROM.h`, `Servo.h`, `util/delay.h`);
    - `project.py`: chân `D*`/`A*` (+ alias D14 = A0), Nano A6/A7 chỉ ADC, serial UART0..3, H1 5 V (`level_mismatch`), `analyze(files, board_hint)` + `board_notes` (sketch.yaml FQBN, PlatformIO uno/nano/mega, dấu hiệu AVR), `avr_check` (module `project/avr_check.py` do Codex viết, self-test 17/17), `lab_wiring` + `wiring_by_board` (Lab 03 Uno/Nano LED0 = D10);
    - `config.py`: H2 AVR 16 MHz cố định (`fixed:true`), tín hiệu PWM `TIMER`;
    - `emu/api.py`: engine AVR `available:false` + `reason`;
    - ví dụ 4/id, lab01–03 (`arduino_avr.ino`), kịch bản Lab 03 nhận ADC 10 bit.
  - **Kết quả runtime:** t_m3 10/10, t_m3_import 12/12, t_m3_avrcheck 18/18, t_m3_native 11/11, check_boards AVR 24/24, check_labs AVR 9/9.
  - **Bridge (Codex):** `test_phase_m3.py` 50/53 trên runtime thật → vòng 1 (`M3_FAILS_CODEX_R1.md`: `wiring_by_board` ở grade + `/api/labs`, test đọc WS).
  - **UI (Gemini):** `test_m3_boards.py` 3/5 → vòng 1 (`M3_FAILS_GEMINI_R1.md`: Bảng mạch ảo bàn trống Uno, Run lần 2 không có `avrCheck`, nhãn SDA/SCL, `board_notes`, lab theo board).
  - **Hồi quy toàn bộ 02/12** (máy ngủ 02:50–07:50, chạy tiếp + `stay_awake.py`): runtime check_project 606, check_boards 136, check_labs 237, check_devices 30, check_emu 68/68 + m2 12/12; pytest 1428 + 14 lỗi; UI/nghiệm thu: 13 ca lỗi. Xử lý:
    - runtime: `_effective_board` giữ S3/C3 IDF đang chọn khi import `app_main` (2 ca M2);
    - R2 Codex (`M3_FAILS_CODEX_R2.md`): 10 test bridge cũ nới theo định dạng M3 (`wiring_by_board`, `uart_activity`, `board_hint`, plan deepcopy cố ý) → 364/364;
    - R3 (`M3_FAILS_R3.md`): Codex — `sync_nodes` hủy nhầm lượt Run song song cùng dự án ("Run tất cả" 3 board CAN) → lưu signature cùng revision, 2 test mới; Gemini — LED onboard kích mức thấp (PC13 Blue Pill) bị ép active-high trên 3D, auto-tour đóng menu đang mở; Claude — `f4_accept_final` s5b đổi `arduino_uno` (giờ là board thật) sang `esp32_cam`;
    - chạy lại: g1 19/19, g2 24/24, g3 34/34, f4 35/36, f5 12/12, u1a 11/11, m3_boards 5/5, ui_check 61/61, QEMU lab06 2/2 (chập chờn khi tải), pytest bridge các tệp liên quan 103/103 + 364/364.
    - Còn: U1b-6a (tour, chập chờn đã biết) và F4 fps SwiftShader (đã biết) — như lúc đóng M2.
  - **M3 ĐÓNG 2026-12-02.** Tag git `phase-m3`.
- **M4 mở 2026-12-02** (Raspberry Pi Pico / Pico 2; PROJECT_SPEC 39 chốt sau `bridge/REVIEW_M4_CONTRACT.md`, `web-ui/REVIEW_M4_CONTRACT.md`). Claude làm runtime trước, rồi brief Codex/Gemini.
  - **Runtime M4 (Claude):**
    - shim Pico SDK `boards/rp2/`;
    - Arduino `VHAL_RP2` (Serial = USB, Serial1/2 = UART0/1);
    - 4 board;
    - nhận diện CMake/.ino/FQBN/PlatformIO, cảnh báo core1;
    - H2 `mode:"range"` + codegen `pico_sdk`;
    - ví dụ 3/id, lab01–03 × 4 id;
    - spec 39.7.
  - **Kết quả riêng:** runtime `t_m4*` 43/43, lab Pico 76/76, ví dụ 24/24; bridge `test_phase_m4` 90/90 (Codex); UI `test_m4_boards` 5/5 (Gemini, sau `M4_FAILS_GEMINI_R1.md`); nghiệm thu `coordination/m4_accept_final.py` 6/6.
  - **Hồi quy toàn bộ (02–03/12):**
    - runtime: check_devices 30, check_project 659, check_labs 273, check_boards 160 — không lỗi;
    - emulator: build ESP32 lỗi `Access is denied` (EDR chặn tiến trình con của build); chạy lại `check_emu --only p2a` 3/3, `--only m2` 12/12;
    - pytest bridge 1544 đạt / 18 trượt, toàn test chấm/chạy theo thời gian, lúc máy tải nặng; chạy lại riêng 18/18 đạt;
    - UI + nghiệm thu: mọi tệp đạt sau khi chạy lại p2a_sensors 7/7, f5 17/17, m2 5/5, m3 6/6.
  - **Claude sửa ở test UI** (nhỏ, chặn đường, ghi theo AGENTS 1):
    - `coordination/ui_check.py` danh sách board thêm 4 id Pico → 61/61;
    - `web-ui/tests/test_f2_scene3d.py` tính chân onboard trong `layout.parts` (GP25 Pico không ra header, đúng 39.2) → 17/17.
  - Còn lại: F4 fps SwiftShader (23–25 < 30, chập chờn đã biết từ M2/M3).
  - **M4 ĐÓNG 2026-12-03.** Tag git `phase-m4`.
- **M5 mở 2026-12-02** (STM32 G0/G4: NUCLEO-G071RB, G431RB, G474RE; PROJECT_SPEC 40 chốt sau `bridge/REVIEW_M5_CONTRACT.md`, `web-ui/REVIEW_M5_CONTRACT.md`).
  - Chủ dự án đồng ý tải CubeG0/G4 (4 repo ST) vào `C:\vhal-tools\stm32`.
  - Runtime làm trên nhánh `m5-runtime` (worktree) trong lúc hồi quy M4 chạy, gộp sau khi đóng M4.
  - **Hồi quy đóng M5 (2026-12-03):**
    - runtime: check_emu 83/83 (gồm m5); pytest bridge xanh sau khi sửa (dưới);
    - UI: mọi test đạt, trừ F4 fps SwiftShader (chập chờn đã biết);
    - nghiệm thu f1…u1b, m1…m5: đạt hết, trừ f4_accept mục FPS (cùng nguyên nhân).
  - **Claude sửa nhỏ ở `bridge/`, `web-ui/` (chặn đường, ghi theo AGENTS 1):**
    - `bridge/tests/test_phase_m1.py`, `test_phase_m2.py`, `test_libraries_e13.py`: regex thông báo cũ (`Chấm bài` hoa/thường, "đồng hồ ảo");
    - `bridge/buses.py` `rebuild()`: bus lớn thêm (node cấu hình sau) giữ id của nhóm con cũ → sửa G3-4b (id `can-1` nhảy thành `can-2`); pytest g1/g2/g3/m5 128 đạt, `test_g3_bus` 27/27;
    - `web-ui/tests/test_u1b_newbie.py`: chờ tour bật (≤ 8 s) thay vì ngủ 0,5 s (23 board nạp lâu hơn) → 10/10.
  - **M5 ĐÓNG 2026-12-03.** Tag git `phase-m5`.
- **M6 mở 2026-12-03** (STM32 H7/H5; PROJECT_SPEC 41). H750 hoãn (chủ dự án đồng ý).
  - Runtime H743 xong cả hai engine (Renode H7, HAL H7 đã tải); đã merge `m6-runtime` vào `main`.
  - **NUCLEO-H563ZI** (chỉ Mô phỏng nhanh, Renode 1.17 không có H5) xong trên nhánh `m6-h5`, đã merge: shim H5, profile UM3115 Rev 3, 6 ví dụ, lab01–03 `h5.c`, clock_tree/codegen H5. Lệch hợp đồng ghi ở 41.10: clock nhân FDCAN H5 mặc định HSE (không phải PCLK1).
  - Test H563: `check_boards` 15/15, `check_project t_m6_h5*` 14/14, `check_labs` 19/19.
  - Claude sửa ngoài phần mình (lỗi nhỏ, chặn đường): `coordination/ui_check.py` lên 25 board; test cũ `M6 H743: engine renode chưa khả dụng` đổi theo HAL có/không (hồi quy 719/720 trước khi sửa).
  - Brief Codex (`BRIEF_M6_CODEX.md`) và Gemini (`BRIEF_M6_GEMINI.md`) đã thêm H563. **Tạm dừng 03/12/2026 theo yêu cầu chủ dự án:** Codex/Gemini bị dừng ngay sau khi giao (chưa sửa tệp nào, `git status` sạch) → lần sau giao lại nguyên prompt `.agent_tmp/prompt_m6_{codex,gemini}.md`.
  - Hồi quy sau merge H563 bị dừng giữa chừng. `check_project` lỗi hàng loạt từ G4a native (build native lỗi, log rỗng; rồi TypeError ở `t_h2_native`). Lần chạy trước merge các mục này đều đạt và các test H563 riêng xanh → nghi môi trường (EDR khóa gcc lúc khởi Codex/agy cùng lúc), **chưa xác nhận**: chạy lại `check_project` một mình trước khi kết luận.
    → Đã xác nhận là môi trường: chạy lại một mình xanh.
  - Codex/Gemini giao lại ngày 03/12, xong vòng R1. Nghiệm thu `coordination/m6_accept_final.py` đạt 7/7.
  - **Hồi quy đóng M6 (04/12/2026):**
    - `check_project` 737/737;
    - pytest bridge 1756 đạt, 1 skip;
    - UI: mọi test đạt, `ui_check` 61/61;
    - nghiệm thu f1…u1b, m1…m6, p1…p3, `f1_accept_combos` đạt hết.
    - Trượt trong lượt lớn, chạy lại riêng thì đạt:
      - e4 `single-code`: lượt pytest chạy trước bản sửa a5fe4d7;
      - e13: ping WebSocket hết hạn khi build ESP32 lúc máy tải; chạy riêng 1 passed, build emulator 23,9 s;
      - M3-3, M4-1, M5-1: Ctrl+K/LED TX chập chờn.
    - Còn lại: F4 fps SwiftShader 20–25 < 30 (chập chờn đã biết từ M2/M3).
    - Gợi ý cho bridge (không chặn): `/api/run` engine emulator nên build ngoài event loop, để ping WS không hết hạn khi build ESP32 > 20 s.
  - **Claude sửa nhỏ ở `bridge/` (chặn đường, ghi theo AGENTS 1):** `bridge/tests/test_phase_e4.py` chấp nhận trường `board` trong `vhal.json` (runtime 41.10 luôn ghi `board`).
  - **M6 ĐÓNG 2026-12-04.** Tag git `phase-m6`.
- **P4 mở 2026-12-04** (P4.0 nền SPI: MAX7219 + MCP3008; PROJECT_SPEC 42 v2 đã chốt sau góp ý Codex/Gemini).
  - Runtime (Claude): native + QEMU ESP32 (mailbox v10) + Renode `VhalSPI` (F1/F4/L4/G0/G4; H7 chưa, `features` không có part SPI). `check_emu --only p4_0` 3/3.
  - Bridge (Codex, af22d09): `test_phase_p4_0` 164 đạt.
  - UI (Gemini): hết quota giữa chừng 04/12 (phần dở commit 74ae6d1), làm tiếp 04–05/12 khi quota mở lại; 2 vòng sửa (`P4_0_FAILS_GEMINI_R1/R2.md`: thanh trượt MCP3008 mất bước khi giữ phím, Tạm dừng Tab Bus vẫn vẽ thêm dòng).
  - **Claude sửa nhỏ ngoài phần mình (chặn đường):**
    - `web-ui/app.js`, `wiring.js`: gọi `formatPinFunction` sai thứ tự tham số.
    - `web-ui/projectStore.js`: kiểu `can`/`i2c` không ghép vai trò SPI (giữ như trước P4.0; M5-6 trượt).
    - `web-ui/tests/test_p4_0_spi.py` P4-7: trần số tin tính theo thời gian giữ phím thật.
    - `bridge/tests/test_phase_m3.py`, `test_phase_m4.py`: đếm ví dụ không tính `17_p4_` (P4.0 thêm ví dụ cho Uno/Pico).
    - `check_project`: bỏ qua thư mục `scene/vhal` cạnh tệp `.ino` của AVR.
  - **Nghiệm thu:** `p4_0_accept_final.py` 9/9 bằng chuột/phím thật (k1–k7: ADC → `CH0=512` + ảnh `f0…`, Tab Bus SPI 7 cột, Stop/Run giữ kênh, count 1→4 + Ctrl+Z, zip giữ đấu dây + dự án không SPI không có khóa `spi`, ESP32 Max → `CH0=1023`, giữ phím trên thanh trượt).
  - **Hồi quy toàn bộ (04–05/12):** `check_project` 759/759; `pytest bridge/tests` 1843 đạt + 1 skip (2 ca đếm ví dụ đã sửa, chạy lại 146 đạt); mọi `*_accept_final` đạt; mọi test `web-ui/` đạt (P3-3, M3-3 trượt một lần, chạy lại đạt).
    - Còn lại: F4 fps SwiftShader 19–22, lỗi chập chờn đã biết.
  - **P4.0 ĐÓNG 2026-12-05.** Tag git `phase-p4.0`. Gói kế: P4a (TFT ST7735/ST7789/ILI9341 + XPT2046), cần viết hợp đồng mới.
- **P4a mở 2026-12-05** (TFT ST7735/ST7789/ILI9341 + cảm ứng XPT2046; PROJECT_SPEC 43 v2 CHỐT sau góp ý Codex/Gemini).
  - Chủ dự án duyệt:
    - tải `Adafruit-ST7735-Library` 1.12.0, `Adafruit_ILI9341` 1.7.1, `XPT2046_Touchscreen` v1.4 vào `C:hal-toolsrduino-libs` (git clone đúng tag, 05/12);
    - QEMU làm cả ba màn.
  - Brief `BRIEF_P4A_CODEX.md`, `BRIEF_P4A_GEMINI.md`. Giao sau khi runtime P4a lên `main`.
  - Việc kế: runtime (Claude) — mô hình TFT/XPT2046 native, nhận thư viện 13.7, Renode, QEMU; ví dụ `18_p4a_tft_touch`.
  - Runtime trên nhánh `p4-runtime`:
    - native mọi họ board xong (`t_p4_0` 10/10, `t_p4_0_native` 12/12);
    - QEMU ESP32 (mailbox v10) và Renode F446 (`VhalSPI`, `vhal_spi.cs`) đã viết, đang kiểm.
    - **P3 runtime (Claude) xong phần chính:**
      - mô hình `vd_ow_*` (DS18B20 mức chân: reset/presence, Search/Match/Skip/Read ROM, Alarm Search, Convert 9–12 bit, scratchpad + CRC, Copy/Recall, Read Power, không pull-up) và `vd_ws2812_*` (giải mã xung, định dạng khung);
      - native: wiring `ow=`/`ws=`, tin `ds18b20` vào, `vhal_ws2812_show` + shim `Adafruit_NeoPixel.h`, cảnh báo `ws2812_bitbang`, `gpio_cfg` không ngập khi `pinMode` đổi liên tục;
      - QEMU: mailbox v9, 1-Wire theo giờ ảo giao dịch + bọc `esp_rom_delay_us`, khung WS2812 qua `ws_seq`; Renode: `VhalOneWire` (C#, `vhal_i2c.cs`), WS2812 chưa có;
      - `project.py`: `PARTS_VERSION 8`, part `ds18b20`/`ws2812`, `onewire_roms`, H1 (`no_pullup`/`weak_pullup`, dòng WS2812 × số LED, `weak_high`);
      - ví dụ `18_p3_onewire_neopixel` cho 3 board.
    - **Kết quả P3 runtime:** `check_project` t_p3/t_p3_native/t_p3_models + t_p2c: 23/23; `check_emu` p3: F446 Renode, ESP32 Arduino + IDF QEMU đều PASS.
  - **TẠM DỪNG lần 4 (2026-11-30 ~16:50, người dùng tạm nghỉ, tối gọi lại).** Trạng thái:
    - **P1:**
      - UI 8/8 (`test_p1_parts`, sau vòng `P1_FAILS_GEMINI_R1.md`; Claude sửa 1 lỗi test v3 `schema_version`);
      - nghiệm thu `coordination/p1_accept_final.py` đạt 12/12 (a2 chạy riêng sau khi sửa script).
    - **P2a:**
      - runtime xong: BME280/BH1750 native + Renode (C#) + QEMU (mailbox v6), ví dụ `14_p2a_env_light` ba họ board;
      - bridge xong (Codex);
      - UI 7/7 (sau `P2A_FAILS_GEMINI_R1.md`; Claude sửa 1 lỗi test so file v4);
      - nghiệm thu `coordination/p2a_accept_final.py` 9/9 (b6 chạy riêng sau khi sửa lọc board).
    - **Hồi quy:**
      - check_project 478/478, check_boards 64/64, check_devices 30/30, check_labs 138/138, check_emu 46/46;
      - pytest bridge 965 đạt + 1 skip; 1 hỏng do test F7 khóa version 3, đã sửa (F7 31/31).
    - **Còn lại để đóng P1 + P2a:** hồi quy UI đầy đủ (script scratchpad `run_p_full.ps1`, prefix `pf_`). Đã chạy được newbie 10/10, U1a 11/11; dừng giữa ui_check.
    - **Sau đó:** mở P2b (dự thảo PROJECT_SPEC 33).
  - **TẠM DỪNG lần 3 (2026-11-30 ~11:15, người dùng đóng máy).** Khi chạy tiếp:
    - **Hồi quy runtime sau khi sửa 5 test cũ:** check_boards 64/64, check_project 463/463, check_devices 30/30, check_labs 138/138; check_emu đang chạy dở (dừng ở 06_servo_rgb). Còn chạy lại check_emu và pytest bridge đầy đủ.
    - **Gemini:** đã có `web-ui/REVIEW_P1_REPORT.md` và `web-ui/tests/test_p1_parts.py`. Claude chưa chạy test UI P1.
    - **Codex:** đã làm P2a bridge, có `bridge/REVIEW_P2A_REPORT.md` và `bridge/tests/test_phase_p2a.py`. Claude chưa chạy.
    - **Runtime P2a (Claude):** chưa bắt đầu.
  - **P1 MỞ ngày 2026-11-29, TẠM DỪNG lần 2 lúc ~03:00 ngày 2026-11-30 theo yêu cầu người dùng** (PROJECT_SPEC 31; `BRIEF_P1_CODEX.md`, `BRIEF_P1_GEMINI.md`).
    - **Runtime (Claude):**
      - danh mục v4, `joysticks`, native (ADC 4..7, SW qua F6), H1 `no_pullup` + quá áp từng chân, code_pins, ví dụ `13_p1_inputs_mix` (F446 / ESP32 Arduino / IDF);
      - Renode + QEMU có joystick; `features` thêm `joystick`;
      - `t_p1` + `t_p1_native` 18/18; `check_emu --only p1` 3/3.
      - **Hồi quy lượt 1 (dừng giữa chừng):** `check_project` 459/463, `check_boards` 63/64, `check_devices` 30/30, `check_labs` 138/138; check_emu đang chạy thì dừng.
      - **Còn sửa:** 4 test cũ khóa danh mục v3 / 31 loại / feature F1 / F6; unit `test_vhal.c` `stdin_parser` (có thể do khóa `x`/`y` mới). Rồi chạy lại toàn bộ hồi quy.
    - **Bridge (Codex):** `test_phase_p1` 63/63. Pytest đầy đủ chạy tới 90% thì dừng; chạy lại khi tiếp tục.
    - **UI (Gemini):** chạy lại lúc 00:xx, dừng lúc ~03:00 khi đang sửa `web-ui/tests/test_p1_parts.py` (step ~790). Chưa có `REVIEW_P1_REPORT.md`.
      - Khởi động lại: `agy -c -p` với `.agent_tmp/prompt_p1_gemini.md` + "tiếp tục từ chỗ dừng".
    - **P2a đã chuẩn bị** (chưa giao): hợp đồng PROJECT_SPEC 32, `BRIEF_P2A_CODEX.md`, `BRIEF_P2A_GEMINI.md`. Giao khi P1 đóng.
  - **ĐÓNG H2 ngày 2026-11-29** (Claude). Nghiệm thu `coordination/h2_accept_final.py` (chuột/phím thật CDP, §29.7 mục 1, 2, 4, 5, 6, 8, 10): **14/14**.
    - Hồi quy tuần tự: ui_check 61/61, U1a 11/11, U1b 10/10, UI H2 8/8, test UI E2–H1 đều đạt, accept F1–F7/G1–G4/H1 + F1 combos đều đạt, `pytest bridge/tests` 807 đạt + 1 skip, `check_project` 445/445, `check_boards` 64/64, `check_devices` 30/30, `check_labs` 138/138, `check_emu` 40/40.
    - Trong lượt hồi quy lớn, F4 fps (15–20), F5 Renode `ready` và F6 QEMU `DONE 128` trượt do máy tải nặng; chạy lại riêng: F4 test 15/15, F4 accept 36/36, F5 17/17, F6 18/18. Test UI H2 lượt đầu không chạy vì script của Claude giữ TEST_LOCK; chạy riêng 8/8.
    - Claude sửa 2 lỗi app nhỏ trong web-ui: `openDockTab` thiếu `"config"` (app.js); bộ lọc mở zip/thư mục bỏ `pinout.json` (project.js:88, cùng lỗi đã sửa ở `project.py`).
    - `test_server` từng trượt 1 lần trong pytest đầy đủ trước đó; lượt cuối xanh.
  - **H2 MỞ ngày 2026-11-29** (PROJECT_SPEC 29; §29.5 đã đổi theo bố cục U1: công cụ "🧩 Cấu hình" trong Công cụ ▾).
    - **Runtime (Claude) XONG:**
      - module mới `c-runtime/project/config.py`, được `project.py` nạp;
      - các hàm: `pin_choices`, `clock_tree`, `.ioc` → pinout, kiểm `pinout.json`, đọc code tĩnh HAL/Arduino/IDF, `config_report` (đủ 14 mã issue) và `config_codegen` (HAL 3 file giữ USER CODE; Arduino/IDF dùng khối VHAL CONFIG);
      - firmware native phát `gpio_cfg`, `clock`, `pwm_cfg`, và `uart_cfg` cho cả UART không có dây;
      - ví dụ `nucleo_f446re/11_h2_config_mistakes` và `esp32_arduino/12_h2_pins`;
      - `check_project` có thêm `t_h2` + `t_h2_native`: 25 ca H2 đều đạt;
      - dạng dữ liệu chốt ở §29.3, khối "Dạng dữ liệu đã chốt".
    - **Bridge (Codex) XONG:** `bridge/configuration.py` (`ConfigTracker`) + API `/api/project/config*`, `pin_choices`, `clock_tree`; `test_phase_h2` 32/32 sau vòng 1 (`H2_FAILS_CODEX_R1.md`).
    - **UI (Gemini) XONG:** `web-ui/config.js` (tab Chân/Clock/Ngoại vi/So sánh/Lệch, sinh code có xem trước, Undo); `test_h2_config` 8/8 sau 2 vòng (`H2_FAILS_GEMINI_R1.md`, `_R2.md`).
  - **Mở rộng linh kiện/MCU:** đã chia giai đoạn trong `coordination/EXPANSION_PHASES.md` (P1–P4, M1–M6, sau U1 và H2). Hợp đồng P1 là bản nháp ở PROJECT_SPEC mục 31.
- **H2 MỞ ngày 2026-11-28**: cấu hình kiểu CubeMX (PROJECT_SPEC 29; `BRIEF_H2_CODEX.md`, `BRIEF_H2_GEMINI.md`). Người dùng chọn mở ngay sau khi dọn G4.
  - Claude:
    - `pinout.json` + đọc `.ioc` (29.2);
    - `pin_choices`, `clock_tree`, đọc cấu hình từ code (HAL/Arduino/IDF);
    - tin `gpio_cfg` / `clock` / `pwm_cfg`, `config_report`, `config_codegen`;
    - ví dụ `11_h2_config_mistakes`, `12_h2_pins`; `t_h2` + `t_h2_native`;
    - cuối cùng `h2_accept_final.py`.
  - Codex: API config / codegen / pin_choices / clock_tree, gom số đo → `config_status`, allowlist (29.4).
  - Gemini: tab Cấu hình (sơ đồ chân, clock, ngoại vi, ba cột so sánh, danh sách lệch nhảy dòng, Sinh code), huy hiệu trên cảnh (29.5).
- **G4a + G4b ĐÓNG ngày 2026-11-28** (Claude nghiệm thu `coordination/g4_accept_final.py` **20/20**, chuột/phím thật theo 27.6 + 28.6).
  - **G4a (ESP-NOW):**
    - 2 ESP32 trên bàn trống có MAC khác nhau; nút chép ra `{0x24, …}` và `24:0A:…`;
    - ví dụ 05: `WiFi.macAddress()` đúng MAC; nút remote → LED hub, callback OK, Bus `espnow`; broadcast biến trở → servo, DHT → hub;
    - Stop hub → FAIL "đang dừng"; kênh 6 → FAIL nêu hai kênh; sai MAC → cảnh báo + FAIL;
    - cùng LMK → nhận; đổi LMK → FAIL;
    - Firmware thật → 409.
  - **G4b (Wi-Fi + TCP/UDP + MQTT):**
    - ví dụ 06: 3 board vào `PhongLab` .11–.13; tab Mạng có MQTT;
    - fan `HTTPClient` GET `display.local` → 200 + HTML; UDP hello có IP nguồn; `example.com` bị chặn;
    - Stop display → GET lỗi; Run lại → cùng IP, GET lại được;
    - Firmware thật → 409.
  - **UI (Gemini):** `test_g4_wireless` 9/9 (Claude chạy lại). Gemini chưa viết `web-ui/REVIEW_G4_REPORT.md`: CLI thoát khi đang chờ test nền.
  - **Sửa trong lúc nghiệm thu:**
    1. `web-ui/app.js`: sửa code ở dự án nhiều board giờ gọi lại `scheduleSystemCheck()`. Trước đó cảnh báo phụ thuộc code (MAC ESP-NOW sai, SSID lạ, HTTPS) không hiện.
    2. Script: `paste_code` nhận node ở thư mục gốc theo `dir` (VD `hub`), không cứ tên `main`.
  - **Hồi quy tuần tự:** `test_g4_wireless` 9/9, `test_h1_power` 12/12, `test_g3_bus` 27/27, `ui_check` 59/59, `pytest` G4a + G4b + H1 27/27.
  - **Dọn việc nhỏ G4 (sau khi đóng) — XONG:**
    - `check_project` có `t_g4b` + `t_g4b_native` (12/12). Bài native chạy firmware thật: server ESP-IDF (`esp_event` + socket lwIP) và client Arduino; có thêm mạng mở "Mo".
    - Firmware luôn gửi hash mật khẩu, kể cả với mạng mở. Trước đây gửi `pass: ""` nên bridge từ chối.
    - `net_status` chỉ hiện IP/RSSI khi `connected`; khi `wrong_pass` thì IP rỗng.
    - Giới hạn biên dịch native của bridge tăng 45 s → 120 s (`compiler.py`; test `test_boards` và `test_libraries_e13` sửa theo).
    - Cảnh báo SSID nhận cả hằng như `const char *SSID = "..."` và `#define WIFI_SSID "..."`.
    - Bridge: khi client WS mới vào, chỉ gửi `radio_status`/`net_status` lúc có node (giống `link_status`); `net_status` không phát lại khi không đổi (giống radio). Trước đó ba test cũ (`test_server`, `test_input_sync`, `test_phase_g1`) nhận tin thừa nên lỗi; `test_phase_g1` giờ bỏ qua tin trạng thái chung.
    - Hồi quy:
      - `check_project` 412/412;
      - `pytest bridge/tests` 707 qua + 3 lỗi trên; sau khi sửa, 6 file liên quan 69/69 và 19 file WS còn lại 466 qua, 1 skip;
      - `test_g4_wireless` 9/9;
      - `g4_accept_final` 20/20.
- **H1 ĐÓNG ngày 2026-11-28** (Claude nghiệm thu `coordination/h1_accept_final.py` **22/22**, chuột/phím thật theo 26.8).
  - Kịch bản (dựng từ bàn trống):
    - HC-SR04 trên F446: VCC→3V3 (click chân 3D) → undervolt + huy hiệu vàng; VCC→5V + ECHO PA4 → huy hiệu đỏ, click thấy Vì sao/Cách sửa; ECHO→PA8 → còn info FT. ESP32 ECHO → danger;
    - LCD 5V trên ESP32 → `i2c_pullup_5v`; 3V3 → chữ mờ;
    - F446 + 2 servo + L298N → tab Nguồn đỏ; Run → dòng trực tiếp theo servo, có đỉnh; Stop → về số tĩnh;
    - pin ESP32: Li-ion 1S vào 3V3 → danger; 4×AA vào 5V → `battery_life`; Undo/Redo một bước; Run → giờ còn lại theo số đo;
    - KY-040 trên GPIO12 → `strap_pin`;
    - 5V–5V hai USB → `backfeed`; "Từ board khác" → tải cộng sang F446;
    - báo cáo ví dụ 11: "Sẽ lỗi"; click mục chọn đúng relay; Xuất Markdown (file thật tải về); In;
    - zip → tải lại giống hệt.
  - Hồi quy tuần tự: `test_h1_power` 12/12, `g3_accept_final` 34/34, `ui_check` 59/59, `check_project` 400/400.
  - Sửa runtime trong lúc nghiệm thu: tin `power` dùng peak-hold. Đo mỗi 50 ms, mỗi lần phát báo giá trị lớn nhất của cửa sổ; trước đó đỉnh 200 ms của servo thường lọt giữa hai lần phát, nên tab Nguồn gần như chỉ thấy mức nghỉ.
- **Phiên tự chạy 2026-11-28 (người dùng ngủ, giao Claude điều phối 5–6 giờ; Codex/Antigravity gọi qua CLI, chỉ trong workspace).**
  - **H1 runtime XONG:**
    - `boards.json` có `ft` + `power` (sinh bằng `boards/gen_power.py`); danh mục part có `elec`;
    - `electrical()` / `feasibility()` / `feasibility_markdown()`; firmware native phát `power` (env `VHAL_POWER`);
    - ví dụ `nucleo_f446re/10_h1_power_demo`, `esp32_arduino/11_h1_battery`;
    - `check_project` 385/385 (có `t_h1` 42 + `t_h1_native`), `check_boards` 64/64, `check_devices` 30/30, `check_labs` 138/138.
  - **H1 bridge (Codex):** `power_status`, pin, `measured`, `/api/project/feasibility`. Claude chạy thay (sandbox Codex không chạy được Python): `test_phase_h1` 8/8, sau khi sửa runtime (slot ghi trong `vhal.json` nhưng chưa có trên cảnh vẫn được tính).
  - **H1 UI (Gemini):** lượt 1 `test_h1_power` 8/12 (Claude chạy). Lượt 2 Gemini báo 12/12 (`web-ui/REVIEW_H1_REPORT.md`), Claude **chưa chạy lại**.
    - Hồi quy theo Gemini: `test_g3_bus` 25/27 (G3-4b, G3-5 hết giờ build ESP32); `ui_check` 31/36 (build lạnh vượt timeout của script, máy ngủ giữa chừng).
    - **H1 chưa đóng:** còn `h1_accept_final.py` của Claude (chuột thật theo 26.8).
  - **G4a MỞ + runtime XONG** (PROJECT_SPEC 27, ESP-NOW):
    - MAC theo node, `esp_now.h`/`esp_wifi.h` (Arduino + IDF) như chip, ví dụ `examples_multi/05_espnow`;
    - `t_g4a` + `t_g4a_native` 15/15;
    - bridge (Codex) `test_phase_g4a` 10/10. Claude sửa ca native: đọc tới 1000 tin WS thay vì 50.
  - **G4b MỞ** (PROJECT_SPEC 28, Wi-Fi + TCP/UDP + MQTT):
    - runtime đang làm: `wifi` trong `system.json`/`vhal.json`, IP 192.168.4.11+, `esp32_net.c`, `esp32_lwip.c`, `WiFiClient`/`Server`/`UDP`, `PubSubClient`/`HTTPClient` do vhal viết;
    - bridge (Codex) `test_phase_g4b` 9/9 sau khi Claude sửa `ephemeral()` (cổng tạm chỉ quay vòng 3 giá trị → treo).
    - **Đầu cuối:** ví dụ `examples_multi/06_wifi_mqtt` (sensor/fan/display); 3 firmware thật vào Wi-Fi ảo, nối broker trong bridge và subscribe được (`test_native_wifi_mqtt_when_available` qua).
    - **Còn thiếu:**
      - `t_g4b` riêng trong `check_project`;
      - kiểm sâu bằng firmware thật: DHT → relay, lệnh UI, UDP, HTTP;
      - kiểm đường ESP-IDF (sự kiện + lwIP) bằng firmware thật — mới chỉ biên dịch sạch;
      - UI G4a/G4b (Gemini) chưa giao.
  - **Hồi quy cuối phiên (07:55, sau khi máy ngủ 03:00–07:50):** `check_project` 400/400 (4 ca so env được sửa cho `VHAL_WIFI_MAC`), `check_boards` 64/64.
  - **Việc tiếp theo đề xuất:**
    1. Bridge: giới hạn biên dịch native 45 s (`bridge/compiler.py`) đôi khi bị vượt khi build ESP32 lần đầu, vì G4a/G4b thêm 6 file nguồn. Cần tăng giới hạn hoặc cache object của runtime.
    2. Claude: `h1_accept_final.py` để đóng H1.
    3. Gemini: UI G4a (27.5) + G4b (28.5).
    4. Claude: hoàn tất kiểm runtime G4b.
- **H1 MỞ ngày 2026-11-28** — kiểm điện + báo cáo khả thi (PROJECT_SPEC 26; `BRIEF_H1_CODEX.md`, `BRIEF_H1_GEMINI.md`). Người dùng chọn mở H1 ngay sau khi đóng G3.
  - Claude: dữ liệu 26.2 (`elec` cho mọi part, `boards.json → pins[i].ft` + `power`), kiểm 26.3 (`electrical`, `feasibility`, `feasibility_markdown`), tin `power` của firmware native 26.4, ví dụ 26.7, rồi `h1_accept_final.py`.
  - Codex: `power_status`, tích phân pin, `measured`, `/api/project/feasibility` (+ `?format=md`) (26.5).
  - Gemini: dây nguồn có ý nghĩa, huy hiệu, mục Nguồn của board, tab Nguồn, khung báo cáo + xuất (26.6).
  - Nguyên tắc: số liệu gần đúng theo datasheet và luôn ghi "ước lượng"; lỗi điện không chặn Run; không giả kết quả rác.
- **G3 ĐÓNG ngày 2026-11-28** (Claude nghiệm thu `coordination/g3_accept_final.py` **34/34**, chuột/phím thật theo 25.6; Claude làm nốt phần UI cuối khi người dùng dừng Gemini).
  - Kịch bản: dựng I2C F446 ↔ ESP32 từ bàn trống (LCD, nút, biến trở, LED, 3 dây), SDA↔SCL đúng câu + khóa Run; Run: biến trở → LCD "POT:", nút → ESP32 bật/tắt LED, `link_status` i2c ok + slave 0x42, tab Bus ACK; ESP32 đổi 0x43 → NACK + câu trên dây/bảng thuộc tính, sửa lại chạy lại; Firmware thật → 409; zip → tải lại giống hệt. CAN F446 + L476 + ESP32 với 3 transceiver, màu CANH/CANL, Undo/Redo, CANH→CANL lỗi; ví dụ 04: DHT 40 °C → servo L476, heartbeat 0x700; lệch bitrate 250k → `bitrate_mismatch`; xóa CANL → cảnh báo + `incomplete`; L476 Firmware thật → 409; ví dụ 03/04 từ menu; F411 + transceiver → lỗi không có CAN.
  - Hồi quy tuần tự: `test_g3_bus` 27/27, `g2_accept_final` 24/24, `test_g2_links` 12/12, `ui_check` 59/59.
  - Sửa UI trong lúc nghiệm thu: dây CAN bỏ qua `color` ghi trong `scene.json` (luôn vàng/xanh mặc định) → `scene3d.js`, `workbench2d.js` ưu tiên `lk.color`.
  - Sửa test Gemini `test_g3_bus.py`: G3-UI-2j click CANH bên trái trước thì bảng thuộc tính bật lên che chân CANL bên phải → đảo thứ tự click (dây vẫn CANH–CANL), chỉ Undo khi dây thật sự được tạo; G3-2 chờ NACK 30 → 120 s (ESP32 build lại). Góp ý UX (không chặn): bảng thuộc tính mở khi bắt đầu nối dây có thể che chân đích.
  - Script: `restart_node` chờ board rời trạng thái running rồi chạy lại (Run board này khi đang chạy); chờ câu NACK của main 12 s.
- **G3 MỞ ngày 2026-11-27** — I2C (master ↔ slave) + CAN qua transceiver giữa board (PROJECT_SPEC 25; `BRIEF_G3_CODEX.md`, `BRIEF_G3_GEMINI.md`). Người dùng chọn G3 trước H1.
  - Claude: runtime 25.2–25.3 (`i2cs`/`cans`, `can_xcvr`, kiểm dây `can` + đầu `part`, env `VHAL_LINK_I2C`/`VHAL_LINK_CAN`, I2C slave STM32/Arduino/IDF, bxCAN + TWAI + `CAN.h`), ví dụ `03_i2c_slave`, `04_can_bus`, rồi `g3_accept_final.py`.
  - **Runtime (Claude) XONG 2026-11-27:** lõi `vhal.c` (i2c_cfg/i2c_xfer chờ i2c_done ≤ 50 ms, i2c_req -> handler slave -> i2c_resp; can_cfg/can_tx, can_rx/can_err), STM32 `stm32_bus.c` (I2C slave IT/Seq/Listen/blocking + bxCAN: bitrate từ Prescaler/BS1/BS2, 28 bank lọc 16/32 bit mask/list, FIFO 3 khung + FOV, 3 mailbox, TEC/ESR, callback), master HAL đi qua dây khi bus có dây; ESP32 `esp32_bus.c` (TWAI IDF: lọc SJA1000, hàng đợi, alert, TEC) + Wire slave (`begin(addr)`/`onReceive`/`onRequest`) + IDF I2C slave (`i2c_slave_read/write_buffer`) + `CAN.h` (sandeepmistry); `project.py`: khóa `wiring.can`, part `can_xcvr`, dây `part` CANH/CANL, SDA↔SCL, bus I2C nhiều board, env; ví dụ `03_i2c_slave`, `04_can_bus`. Test mới `t_g3` 16/16, `t_g3_native` 12/12 (×2), `t_g3_native_alt` 7/7 (STM32 slave Listen + master IDF + TWAI IDF -> bộ lọc 16 bit FIFO1). Hồi quy (gcc MSYS2 ucrt64): `check_project` 339/339, `check_boards` 64/64, `check_devices` 30/30, `check_labs` 138/138 — chạy trong lúc pytest của Codex cũng chạy. Chờ Codex (bridge) + Gemini (UI).
  - Codex: bus I2C/CAN, `link_status.bus`, `bus_log`, 409 (25.4), làm song song bằng firmware giả.
  - Gemini: transceiver 3D + dây `can`, vai trò chân I2C, tab Bus (25.5).
- **G2 ĐÓNG ngày 2026-11-27** (`g2_accept_final.py` **24/24** sau G-G2-1) — nối board bằng dây: UART + GPIO + GND (PROJECT_SPEC 24; `BRIEF_G2_CODEX.md`, `BRIEF_G2_GEMINI.md`).
  - Runtime (Claude): `boards.json → uarts`; `system()` kiểm dây + `nodes[i].env` / `node_env()`; firmware native phát `uart_cfg`/`link_tx`/`pin`, nhận `link_rx`/`pin` (STM32 USART1–6 blocking/IT/DMA; ESP32 Arduino Serial1/2, IDF UART1/2 chỉ mới kiểm biên dịch); ví dụ `examples_multi/02_uart_link`; `check_project` 304/304, `check_boards` 64/64, `check_devices` 30/30, `check_labs` 138/138 (gcc MSYS2 ucrt64).
  - Bridge (Codex): `bridge/links.py` định tuyến UART/GPIO, `link_status`, 409; `test_phase_g2.py` 9/9 với firmware thật; `pytest bridge/tests` 672 pass / 1 fail / 1 skip — ca fail `test_qemu_grading_live[lab05_thermo_alarm/esp32_arduino]` là `WinError 5` khi build (EDR khóa .exe); Claude chạy lại riêng ca đó: qua.
  - UI (Gemini): G-G1-1, G-G1-2, nối dây bằng click chân, cáp 3D/2D, via, bảng thuộc tính, tab Đấu dây, link_status; `test_g2_links.py` 11/11 + hồi quy F1–F7, G1 accept 19/19, `ui_check` 59/59 (F4-7b 27 fps SwiftShader như cũ).
  - **Nghiệm thu Claude** `coordination/g2_accept_final.py` (chuột/phím thật, dự án dựng từ bàn trống) **23/24**: thả ESP32 trúng F446 → đặt cạnh; DHT/LED/servo + 4 dây bằng click chân, Undo/Redo; bảng thuộc tính `PA9 · USART1 TX`; 2D, tab Đấu dây, kéo via; lỗi đấu khóa Run + Xóa dây; xóa GND → cảnh báo; Run: UART hai chiều, servo 90°, ngắt GPIO27, link_status ok + byte; lệch baud 9600 đúng câu 24.4, sửa lại chạy lại; Firmware thật → 409; zip → tải lại giống hệt (cả via); ví dụ 02_uart_link chạy.
  - **G-G2-1 (Gemini) ĐÃ SỬA:** `clearSystemCheckFeedback()` xóa đúng câu G2 cũ; `test_g2_links.py` 12/12, `g1_accept_final` 19/19; Claude chạy lại `g2_accept_final` toàn bộ: 24/24. Lỗi cũ: sau khi hết cảnh báo (nối lại GND / Undo), dòng trạng thái `#status-detail` và log biên dịch vẫn giữ "⚠ Thiếu dây GND chung…" — `scheduleSystemCheck` chỉ đặt câu khi có cảnh báo, không xóa khi hết. Gặp cả lúc nối dây bình thường (nối UART trước, GND sau). Chi tiết: cuối `BRIEF_G2_GEMINI.md`.
  - Sửa script trong lúc nghiệm thu: `body()` làm tròn tọa độ — CDP gửi 344.5 thì pointer event thành 345 (trúng thân board) còn click/dblclick thành 344 (trúng cáp đè lên) → double-click không mở code; `paste_code` không dán nếu tab mở không thuộc node.
- **F7 ĐÓNG + G1 ĐÓNG ngày 2026-11-27** (Claude nghiệm thu, chuột/phím thật, Chrome mới mỗi lượt).
  - **F7** `f7_accept_final.py` **22/22** (sau G-F7-1: chân board không dịch khi bảng thuộc tính mở; s6 dùng hộp thoại Thêm/Thay/Hủy của G1).
  - **G1** `coordination/g1_accept_final.py` **19/19** theo 23.8: thêm board (hộp thoại, Undo/Redo một bước), nhãn node, dựng 2 mạch bằng kéo + click chân 3D, từ chối nối chéo đúng câu 23.6, double-click mở đúng thư mục node, Run tất cả chạy song song và độc lập (DHT main ↔ servo ESP32), Stop/Run từng board bằng chuột phải, Serial "Tất cả" + gửi kèm node, F446 Renode + ESP32 native cùng lúc + 409 cho board thứ hai, zip → tải lại → mở giống hệt, ví dụ 01_two_boards, dự án một board giữ nguyên.
  - Hồi quy tuần tự: F1 21/21, combos 7/7, F2 16/16, F3 19/19, F4 36/36, F5 17/17 (s3 chạy riêng sau khi sửa script), F6 18/18 (s1 + s5 chạy riêng), `ui_check` 59/59, `check_project` 267/267; Gemini: test F1–F7 + G1 18/18; Codex: `pytest bridge/tests` 663 pass / 1 fail (build ESP32-IDF "Access is denied" ở vòng Run/Stop thứ 8, khớp lỗi phần mềm bảo mật khóa .exe đã biết — chưa có lượt toàn bộ xanh tuyệt đối).
  - Sửa trong lúc nghiệm thu: (1) ví dụ `examples_multi/01_two_boards/main.c` thiếu `I2C AddressingMode` → HAL thật (Renode) gửi địa chỉ 10 bit, LCD không nhận; đã khởi tạo đủ như CubeMX, Renode hiện `TEMP: 27.5 C`. (2) Script Claude: thêm `uncover` (đóng bảng thuộc tính nếu điểm bấm nằm dưới), `relayState` tìm cả trong bảng thuộc tính (G-F7-2), F6 thu dock trước khi bấm keypad, mọi script từ chối chạy khi PORT/CDP đang bận và `taskkill /T` Chrome cuối lượt. (3) Phát hiện 6 Chrome headless sót từ 26/11 giữ cổng 9468/9469 khiến script F6/F7 nối vào trang cũ (CSS cũ) → đã dừng; kết quả F6/F7 trước đó không tính.
  - **Góp ý cho Gemini (không chặn):** G-G1-1: thả board thứ hai trúng mặt board đầu thì nó bị gắn chồng lên board đó (khó chọn/double-click đúng board); nên thả xuống mặt bàn cạnh đó hoặc không cho gắn board lên board. G-G1-2: bảng thuộc tính của nút không hiện ô `active_low` dù danh mục có prop này (vhal.json ghi `active_low: null`). G-G1-3: `test_g1_multiboard.py` còn làm tắt bằng JS (addInstance, ẩn bảng thuộc tính, gán code, kéo thanh trượt) — nghiệm thu chính thức là `g1_accept_final.py`.
- **2026-11-26: định hướng mới + G1 MỞ.** Người dùng trả lời phỏng vấn: tool để thử khả thi một sản phẩm nhúng (sinh viên), nhiều board giao tiếp UART/I2C/CAN/Wi-Fi/ESP-NOW, kiểm điện, xuất báo cáo; thứ tự giao Claude quyết (ROADMAP "Giai đoạn G, H, I"). **G1 — nhiều board trong một dự án** (PROJECT_SPEC 23; `BRIEF_G1_CODEX.md`, `BRIEF_G1_GEMINI.md`).
  - Claude: nghiệm thu đóng F7 trước; runtime 23.3–23.4 (`system()`, `node_files()`, scene v4) + ví dụ 23.7.
  - Codex: bắt đầu ngay (23.5).
  - Gemini: bắt đầu sau khi F7 đóng (23.6).
  - **Nghiệm thu F7 (Claude, 2026-11-26): 21/22, CHƯA ĐÓNG.** `coordination/f7_accept_final.py` (chuột/phím thật, 1440×900): bàn trống; dựng F446 + DHT22 (trên tấm fomex) + LCD + nút chỉ bằng chuột; nối 4 dây bằng click chân 3D; Run, kéo thanh trượt DHT → LCD đổi, giữ nút 3D; tìm "lcd", 30 part đúng nhóm, max; Esc/thả ngoài; click thêm không đè; kéo/R/Ctrl+Z/Y; Lưu → tải lại → Mở gần đây giống hệt mọi file; thay board ESP32 + đổi ESP-IDF; 09_conveyor chạy; lab09 10/10 qua UI; zip E4 cũ giữ `vhal.json` từng byte.
    - **G-F7-1 (Gemini, chặn):** mở bảng thuộc tính làm khung 3D co lại, cảnh dịch **316 px** giữa hai cú click nối dây → lệnh nối bị hủy im lặng; chuột phải trên Windows đôi khi mở menu của vật bên dưới. Test của Gemini che lỗi bằng `setInstancePin` dự phòng. Chi tiết + cách sửa: `BRIEF_F7_GEMINI.md` mục "Việc sửa sau nghiệm thu".
    - G-F7-2 (không chặn): khi chạy, click linh kiện mở bảng nổi 3D và bảng thuộc tính trống phần điều khiển. G-F7-3: Gemini sửa kỳ vọng test F1/F4/F5 của mình.
    - Claude sửa script: `ui_check.py` cho bàn trống (57/59; trượt E1.3 QEMU, và "không sót renode" vì **server port 8019 do chính `f7_accept_final.py` của Claude để sót** lúc 01:22: venv `python.exe` là trình khởi chạy, `terminate()` không dừng server con + pool Renode. Script F7 giờ dừng cả cây bằng `taskkill /T`; lệnh dừng các tiến trình đang sót bị chặn quyền, cần người dùng tắt). `f6_accept_final.py` mở tab "Bảng mạch" trước khi click widget: s3, s5 qua; s2 `10_stepper_keypad_lib` trượt 2 lần liền (stepper hụt 3–19 nửa bước so với 1024, native và QEMU), cần kiểm lại khi máy sạch tiến trình sót. F3/F5 accept chạy lại sau G-F7-1.
    - Các lượt F7 sau lượt đầu đã nối vào server sót đó (port bận); UI là file tĩnh đọc từ đĩa nên kết quả F7 vẫn đúng.
    - **Kiểm lại trên máy sạch (sau khi Codex xong, 2026-11-26 trưa):**
      - Mọi script nghiệm thu (`f1..f7`, `f1_accept_combos`) giờ dừng cả cây server (`taskkill /T`); `ui_check` tắt cứng đúng tiến trình server thật (không /T) để vẫn kiểm được bridge tự dọn emulator. Trước đó `f6_accept_final.py` cũng để sót server port 8018, nên các lượt F6 sau đó nối vào server cũ; Claude đã dừng nó (cùng loại người dùng đã cho phép).
      - `ui_check.py` **59/59** (E1.3 QEMU và "không sót renode" đều qua).
      - F6 s2 trên server mới: `09_conveyor` qua cả native + QEMU khi xem 2D; ở 3D (SwiftShader 1600×1500 vẽ bằng CPU lúc stepper quay) firmware QEMU panic/rơi kết nối → tải của môi trường test, không phải lỗi mô phỏng.
      - **Lỗi stepper ĐÃ SỬA (Claude, runtime, 2026-11-26):** mô hình chỉ chốt mẫu cuộn khi đã "đứng yên" ≥ 200 µs theo **giờ thật**. Khi luồng firmware bị Windows ngắt quãng (máy bận, như lúc Chrome vẽ 3D bằng SwiftShader), mô hình lỡ chốt cả một bước → nhảy 4 pha → bỏ qua, mất 4 nửa bước mỗi lần (đo bằng trace tạm: `jump4=21` → lệch 84). Không phải lỗi bridge G1 hay UI (chạy trực tiếp và qua bridge không UI đều đúng).
        - Sửa: chốt **mọi** mẫu cuộn ngay trước lần ghi chân kế (bỏ `VD_STEPPER_SETTLE_US`); mẫu ghi dở của mọi kiểu ghi phổ biến là pha giữa hoặc mẫu lạ nên vẫn đúng. Nhảy 4 pha (hiếm) thì đi tiếp theo chiều đang quay; lần cấp điện đầu không tính là chiều. Áp cho cả 3 engine: `vhal_devices.c/.h`, `vhal_periph.c`, `vhal_esp32_agent.c`, `vhal_renode.py`.
        - Test: `test_vhal.c` thêm `stepper` (thứ tự ghi của thư viện Stepper, hai chiều, lỡ chốt 1/3 bước) 248/248; `check_labs` 138/138 (lab09 stepper); `check_emu --only f6` 4/4; QEMU qua bridge lúc 24 tiến trình làm CPU bận: đúng ±1024.
        - `f6_accept_final.py` s2: `10_stepper_keypad_lib` **qua** cả native + QEMU. Test giờ so vị trí **tương đối** với lúc trước khi bấm (lần cấp điện đầu: native +1, QEMU −7).
      - **Còn mở:**
        1. ~~QEMU ESP32 panic "Interrupt wdt timeout on CPU0" trong ISR khi máy chủ quá tải~~ **ĐÃ SỬA (2026-11-26):** agent tắt IWDT ở chế độ thời gian thực, giữ ở đồng hồ ảo (PROJECT_SPEC 14.2). Kiểm bằng sketch tắt ngắt 1 s: thời gian thực in `ALIVE`, không Guru; đồng hồ ảo giữ nguyên hành vi cũ. F6 s2 ở 3D: `09_conveyor` qua cả native + QEMU, không còn panic. Còn lại: dưới tải SwiftShader, QEMU thời gian thực chậm và có thể lỡ phím nhấn 100 ms (`10_stepper` QEMU lỡ phím `A`); đây là giới hạn của môi trường test vẽ 3D bằng CPU, đã ghi ở spec.
        2. ~~`check_devices` chập chờn ở đồng hồ ảo~~ **ĐÃ SỬA (2026-11-26, `src/vhal.c`), hai lỗi có từ trước:**
           - **Mất lần đánh thức ở `vhal_mutex_lock`:** chủ khóa (luồng đọc stdin ghi input) nhả khóa giữa lần `trylock` thất bại và lúc ta đăng ký chờ dưới `VLOCK` → không ai đánh thức → đồng hồ ảo coi mọi luồng đều chờ, chạy thẳng tới mốc `run`, luồng chính kẹt tới input kế tiếp (`06_pet_feeder` chỉ chạy lại khi nhận cân 150 g). Sửa: `trylock` lại sau khi đã đăng ký.
           - **Bộ phá kẹt tính cả vòng chờ `sync` của `vhal_init`:** vòng chờ bắt tay (giờ thật, không chạm đồng hồ ảo) tiêu CPU; `run` tới sớm thì bộ phá kẹt coi là vòng lặp chờ và đẩy giờ ảo lên 1500 ms trước khi code người dùng chạy dòng nào (`05_lcd_dht_sr04` không có LCD; tái hiện 4/50 bằng lệnh chẩn đoán tạm, slot chính `act=1`, `wake=now+1`). Sửa: bộ phá kẹt bỏ qua luồng chính tới hết `vhal_init`, rồi lấy lại mốc CPU; luồng khác như cũ.
           - Kiểm: ca LCD 0/50 kẹt (trước 4/50), máy cho ăn + LCD lặp 5 lượt 45/45; hồi quy tuần tự `check_boards` 64/64 (unit 248+121+130+82), `check_labs` 138/138, `check_devices` 30/30 ×2, `check_project` 267/267.
    - Người dùng cho phép, Claude đã dừng server sót (port 8019) + pool Renode. Ca F6 s2 trượt lần ba, nhưng **không tính**: Codex đang chạy `pytest bridge/tests` toàn bộ từ 09:20 (kèm bridge G1 đang làm dở, sửa lúc 01:14–01:21), chồng với các lượt F6 của Claude (khoảng 09:30–10:07). **Codex: ca trượt trong khoảng giờ đó có thể do Claude chạy song song, hãy chạy lại riêng trước khi kết luận.** Claude chạy lại F6 s2 + `ui_check` khi Codex chạy xong.
  - **Runtime G1 XONG (Claude, 2026-11-26):** `project.system()`, `project.node_files()`, `check_scene` schema 4 (`boards[]`, `instance.node`, slot duy nhất theo node), `system.json` không bị lọc. Ví dụ `c-runtime/examples_multi/01_two_boards/` (F446 DHT+LCD, ESP32 nút+servo). `check_project` 267/267 (+53 ca: `t_g1` gồm 31 ca hỏng, `t_g1_native` build 2 node và chạy cùng lúc).
- **F7 MỞ ngày 2026-11-23** (giao diện "bàn trống": mở ra mặt bàn trống, bảng linh kiện chia nhóm STM32/ESP32/cảm biến/…, kéo vào bàn, click/chuột phải để cấu hình, code, nối dây; lab/ví dụ vào menu; PROJECT_SPEC 22; `BRIEF_F7_GEMINI.md`, `BRIEF_F7_CODEX.md`). Claude: runtime 22.2 XONG — `parts()` có `categories` + `category`, `check_project` 214/214 (`t_f7`). Chờ Gemini (phần chính) và Codex (nhỏ).
- **F6 ĐÓNG ngày 2026-11-23.** Nghiệm thu `coordination/f6_accept_final.py` bằng chuột/phím thật (CDP): băng tải dựng từ thư viện trên tấm fomex (21 dây click chân 3D, lăn/click núm encoder 3D, phím 3D), ESP32 09_conveyor + 10_stepper_keypad_lib (Mô phỏng nhanh + QEMU), Renode F446 09_conveyor, lab09 qua UI (10/10, sai 8/10, Renode 10/10), firmware kiểm điện (full-step/half-step, encoder CW, giữ 2 phím), tương thích ngược. Hồi quy tuần tự 1 lượt: check_boards 64/64, check_devices 30/30, check_project 211/211, check_labs 138/138, check_emu 40/40; F1 21+7, F2 16, F3 19, F4 36, F5 17; test Gemini F1 13, F2 17, F3 10, F4 15, F5, F6 xanh; `ui_check` 58/58; `pytest bridge/tests` 597 pass + 1 skip. F6 trong lượt hồi quy 17/18: s3 (Renode thời gian thực) trượt khi máy đang tải nặng ngay sau check_emu; chạy riêng 3/3 lần qua.
  - Sửa runtime lộ ra khi nghiệm thu: (1) Renode crash "Access denied" do TemporaryFilesManager duyệt `%TEMP%/renode-<pid>` cũ có PID bị tiến trình hệ thống dùng lại → mỗi Renode có TEMP riêng trong thư mục làm việc; (2) Mô phỏng nhanh trên Windows `delay(1)` ≈ 15 ms → `timeBeginPeriod(1)` trong `vhal_init`; (3) Renode thời gian thực nuốt nhấn+nhả trong cùng lát 20 ms → `drain_inputs(split=True)` dời tin chạm lại cùng input sang lát sau; (4) keypad Renode chuyển hook IDR sang C# `VhalKeypad` (STEP→DONE 14 s → 2,3 s).
  - Giới hạn còn lại: Renode thời gian thực chậm hơn giờ thật với firmware bật/tắt GPIO dày (hook Python của stepper/595); encoder trễ ~1 s; máy bận thì chậm hơn nữa.
- (Lịch sử) **F6 MỞ ngày 2026-11-23** (linh kiện mô phỏng thật đợt 2: motor, stepper, sr595, encoder, keypad; PROJECT_SPEC 21; `BRIEF_F6_GEMINI.md`, `BRIEF_F6_CODEX.md`). Claude: runtime XONG (2026-11-23):
  - Danh mục v3 (30 part) + đấu dây; mô hình mức chân trong `vhal_devices.c`, có ở Mô phỏng nhanh, QEMU (mailbox v5) và Renode.
  - Ví dụ `09_conveyor` (F446, ESP32) và `esp32_arduino/10_stepper_keypad_lib` (thư viện Stepper + Keypad thật).
  - `lab09_door_lock`: 10/10 trên Mô phỏng nhanh và Renode; 2 bài sai còn 8/10.
  - `check_labs` nhận bước và điều kiện F6.
  - Test: `check_project` t_f6, `check_devices` t_f6_*, `check_emu --only f6`.
  - Sửa lỗi có từ trước: Renode F4 không kích EXTI trên các chân mà platform nối lại sang timer (PA0, PA1, PA10...). Cách sửa ở spec 21.3.
- **F5 ĐÓNG ngày 2026-11-23** (linh kiện + board mô phỏng thật, đợt 1; PROJECT_SPEC 20). Nghiệm thu `coordination/f5_accept_final.py` 17/17 sau G-F5-1; hồi quy tuần tự: F4 31/31 (5b đổi `bluepill_f103` chỉ hình sang `arduino_uno`), F3 19/19, F2 16/16, F1 21/21 + 7/7, test Gemini F5 12/12 + F4 15/15, `ui_check` 58/58; runtime check_* xanh (64/25/202/129/36); bridge 537 + 1 skip (Codex). Chi tiết ở nhật ký cuối file.
- **F4 ĐÓNG ngày 2026-11-22** (bàn làm việc tự do; PROJECT_SPEC 19). Nghiệm thu `coordination/f4_accept_final.py` 36/36 bằng chuột/phím thật (3 kiểu dựng, lưu/mở, feeder trên tấm, linh kiện chỉ hình, 60 fps); `web-ui/tests/test_f4_workbench.py` 15/15 hai lượt liền (40–41 fps); F1 21+7, F2 16, F3 19, `ui_check` 58, `check_project` 184, bridge 514 + 1 skip. Chi tiết ở mục nhật ký cuối file.
  - **Gộp "linh kiện chỉ hình" vào F4** (19.2b, `prim.type = "visual"`): đặt bất kỳ linh kiện/board chưa mô phỏng lên bàn, có nhãn "chưa mô phỏng". Làm chung một lần thay vì mở thêm một giai đoạn, nên đỡ một vòng nghiệm thu. Linh kiện **mô phỏng thật** (PIR, relay, Blue Pill…) để F5.
  - `check_scene` v3: `prim` (panel/bar/block/visual), `tilt`, attach bề mặt `{object, at, normal, spin}`, vật thể gắn lên vật thể, attach `{inst, mount: "horn"}`; cấm vòng gắn (kể cả vòng qua servo), tối đa 8 tầng, tối đa 200 vật thể. `check_project` có `t_f4_scene` (27 ca).
  - Ví dụ barie native: 15 cm mở, 100 cm đóng, không có vật đóng, nút mở 3 s. Đưa vào `check_boards` (`sc_barrier`).
  - **Sửa 2 lỗi runtime có sẵn**, lộ ra khi làm ví dụ:
    1. `pulseIn` Mô phỏng nhanh bỏ qua timeout khi xung dài hơn timeout (không có vật trả 38 ms thay vì 0), khác QEMU và board thật;
    2. `delay()` ngay sau một phép đo ECHO hết giờ chạy cực chậm (đồng hồ co giãn đọc kẹp 4 µs/lần), nên firmware như treo. `vhal_delay_ms` giờ đọc giờ không kẹp, như `vhal_sleep_until_us`.
- (Lịch sử) **F3 MỞ ngày 2026-11-22.** Model mẫu sẵn ở `coordination/assets/models/` (`feeder.glb` bản 2 có 6 `mount_*` + `pivot_door`, `manifest.json` version 2). Claude: `check_scene` schema 2 ✅ (2026-11-22).
  - `SCENE_VERSION = 2`. Kiểm `objects`, `attach` (instance và board; mỗi mount một thứ), `anim` (`pivot_*` theo servo, `map` µs tăng dần). Dùng objects/attach mà ghi `schema_version: 1` thì báo hỏng.
  - `analyze.scene` có thêm `objects` (số vật thể).
  - `check_project` có `t_f3_scene`: 19 ca, gồm 15 ca hỏng.
  - Scene v2 không đổi điện: `plan.wiring` giống hệt khi không có scene.
  - Codex: test `skipif "runtime F3 chưa có"` giờ sẽ tự chạy.
- **F3 đã viết hợp đồng** (PROJECT_SPEC 18; `BRIEF_F3_GEMINI.md`, `BRIEF_F3_CODEX.md`). Bắt đầu khi F2 đóng. Cần người dùng tạo lại `feeder.glb` có các node `mount_*` (18.6).
- Ghi chú lần nghiệm thu 1 (CHƯA ĐÓNG, đã sửa xong):
  - Codex và Gemini báo xong. Claude kiểm lại bằng UI thật, theo 16.8:
    - (1) Dựng `Final` từ `Final.zip` gốc, chỉ bằng thư viện linh kiện và ô chọn, rồi Run code thật: LCD, đặt giờ, servo 1500→1000 µs, bơm bật→tắt, USART1 đều đúng. ✅
    - (2) Ba tổ hợp dựng từ đầu đều hợp lệ và Run được (`f1_accept_combos.py` 7/7). ✅
    - (3) Xóa cân A: bridge xóa cache đúng, nhưng **UI sai** — widget kênh 0 vẫn hiện 500 g của A và gửi 0 g thay vì 50 g của B. ❌ (G1)
    - Undo/Redo đúng. ✅
    - (4), (5), (6): test của Gemini qua (`test_f1_workbench` 13/13). ✅
    - (7) Hồi quy: `ui_check` 56/58, hỏng 2 ca E2 vì luật xóa cache khi đổi board (lỗi trong hợp đồng do Claude viết, 16.6 đã sửa). ❌ (C1, G2)
    - `test_e4` 10/10, `check_project` 124/124. ✅
  - Việc sửa: Codex C1, Gemini G1 và G2 (cuối brief F1 của mỗi bên).
  - Kịch bản nghiệm thu: `coordination/f1_accept_final.py`, `coordination/f1_accept_combos.py`.
- **Việc nhỏ cho Codex (không chặn):** test "không sót QEMU" nên chỉ đếm tiến trình con của runner trong test, không đếm toàn máy.
- Codex, Gemini: làm song song theo brief; khi chưa có API thật thì dùng danh mục giả đúng định dạng 16.2.

Giai đoạn B, A, C, D đã đóng ngày 2026-11-19; E1 đóng ngày 2026-11-20 (dự án nhiều file, đấu dây, linh kiện và thư viện mới — PROJECT_SPEC mục 13); **E2 đóng ngày 2026-11-21** (DHT + HC-SR04 trên Renode, lab06 chấm được ở Firmware thật trên 2 Nucleo).

## Cách kiểm lại giai đoạn E2
```powershell
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_emu.py --pool                 # có ví dụ 05 + lab06 trên Renode, tất định
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests/test_emulator_live.py -k lab06 -s
.\bridge\.venv\Scripts\python.exe web-ui\tests\test_e2_grade_support.py . $env:TEMP
.\bridge\.venv\Scripts\python.exe coordination/ui_check.py (Get-Location).Path         # 3 ca E2 cuối
```

**Việc tồn đọng sau E1:** ✅ đã xong cả hai (Claude kiểm lại 2026-11-20):
- Codex: firmware native giờ cũng nằm trong Windows Job → kill cứng bridge không còn để sót `firmware.exe` (kiểm: 0 tiến trình sót).
- Gemini: đã bỏ `LAB_REQUIRES_FALLBACK`; UI chỉ đọc `requires` từ `/api/labs`.

**Việc tồn đọng sau E2 (nhỏ, không chặn):**
- Codex: trong `bridge/` còn ~9 MB thư mục test cũ (`.test-e1-*`, `.test-e13-*`, `.test-e2-*`, `.test-native-job*`, `bridge/bridge/.cache-*`) không khớp `.gitignore` (chỉ có `.test-tmp*/`). Xóa đi và để `--basetemp` / cache ở `%TEMP%`. `pytest.ini` có `cache_dir` mà pytest báo "Unknown config option".

**E3 đóng ngày 2026-11-21** (chấm bài ESP32 trên QEMU + tiến độ/hủy chấm bài).

**Giai đoạn E4.1** — NUCLEO-L476RG + HX711 + DS3231 ở Mô phỏng nhanh, để mở được dự án `Final.zip` của người dùng (ROADMAP, PROJECT_SPEC mục 15). **ĐÓNG ngày 2026-11-21.** Claude lái Chrome thật (CDP) trên bridge thật, mở bản sao `Final.zip` (thêm `vhal.json` đấu dây), quay lại thành `demo_final.gif`: board tự nhận, Serial USART1, tare ~6 s, LCD hiện giờ + khối lượng, kéo cân 120 g thì servo về 1000 µs, bơm tắt khi nước 120 g; người dùng xem video và chấp nhận. Final kiểm tra mỗi giây chia hết cho 10 (không riêng 08:00:00). Dòng 2 LCD vẫn chưa đối chiếu mạch thật. E4.2 (Firmware thật cho L476) làm sau, người dùng quyết.

**Ghi chú E4.1:**
- HX711 thời gian thực: chip chỉ coi là ngủ khi SCK cao > 50 ms (đồng hồ ảo giữ 60 µs như datasheet), vì Windows có thể tạm dừng luồng vài ms giữa bit (PROJECT_SPEC 15.4).
- LCD: mô hình HD44780 bận 1,52 ms sau clear/home và bỏ lệnh đến trong lúc bận. Code `Final` gửi `0x28` ngay sau home nên lệnh đó bị bỏ, LCD ở chế độ 1 dòng và dòng 2 trống. Mô phỏng theo datasheet; chưa đối chiếu trên mạch thật.
**Việc nhỏ E4.1:** ✅ xong cả ba của Gemini và việc cache của Codex (Claude kiểm 2026-11-21 bằng `test_e4_l476_hx711_ds3231.py`: Serial có USART6/LPUART1, ô Scale không bị cắt ở 1600 px, tải lại trang đồng bộ cân/giờ với bridge). Nội dung cũ giữ dưới đây để tra cứu.
- **Gemini:** (1) ô chọn Serial trong bảng đấu dây mới có USART1..UART5; spec 15.3 có thêm `USART6` (F4) và `LPUART1` (L4). (2) Khung "Cân HX711" quá hẹp ở màn ~1600 px: ô Scale (sau ô DT) bị cắt, không thấy được; cần cho xuống dòng hoặc cuộn. (3) Cùng với Codex (mục dưới): khi mở/tải lại trang, UI phải khớp giá trị bridge đang nhớ.
- **Codex:** bridge cache `weight`/`rtc` giữa các lần chạy và replay vào firmware mới, trong khi trang mới mở hiện 0. Hậu quả đã tái hiện: Final tare lúc cân 1 bị giữ ở mức cũ, sau đó 120 g đọc ra `F:-1199`. Đề xuất: xoá cache `weight`/`rtc` (và nên cả btn/adc/temp) khi không còn client WS nào, hoặc gửi cho client mới trạng thái cache khi kết nối để UI hiển thị đúng. Chọn cách nào thì ghi vào PROJECT_SPEC mục 14/15 và báo Gemini nếu UI phải đổi.

**Giai đoạn E4.2** — Firmware thật cho L476 trên Renode (người dùng đồng ý tải HAL/CMSIS STM32L4 của ST, 2026-11-21; PROJECT_SPEC 15.9). Phần runtime **xong 2026-11-21**:
- Platform Renode L476 tự viết; build ELF bằng HAL L4 thật. Chạy được blink, ADC/PWM/EXTI (ví dụ mới `examples/nucleo_l476rg/02_exti_adc_pwm.c`), máy cho ăn, và **dự án `Final` của người dùng không sửa code**, khớp Mô phỏng nhanh (LCD, tare ~5,7 s, servo/bơm, USART1).
- HX711 (C#), DS3231 (C#), `serial` chạy trên Renode cho mọi board STM32; `features` Renode có `hx711`, `ds3231`, `serial`.
- lab07 chấm trên Renode = native, từng bài, trên L476 và F446: lời giải 10, `no_tare` 9, `threshold_200` 5, starter 2.
- LCD C# có thêm thời gian bận 1,52 ms như native (F4 không hồi quy: check_emu 32/32, gồm lab05/lab06 tất định).

**Việc nhỏ E4.2:**
- **Gemini:** sửa kỳ vọng ca "NUCLEO-L476RG … no emulator toggle, grade support only 'Mô phỏng nhanh'" trong `web-ui/tests/test_e4_l476_hx711_ds3231.py`: từ E4.2 L476 **có** công tắc Firmware thật và chấm được `Mô phỏng nhanh · Renode` (UI đã tự đúng theo `/api/boards`, không cần sửa UI).
- **Codex:** `bridge/emulator.py:64` báo thiếu công cụ là "CMSIS/HAL F4"; nay L476 cần HAL/CMSIS **L4** (`build_stm32.available(board)`), nên câu báo nên theo dòng chip. Tùy chọn: thêm live test chấm `lab07_pet_feeder` với `engine: emulator` trên `nucleo_l476rg` (Claude đã chạy tay qua `python -m bridge.grade`, 10/10, ~73 s).
- **Người dùng (tùy):** bridge phải **khởi động lại** mới thấy L476 có Firmware thật (bridge đọc `api.engines()` lúc start). Thử Final ở chế độ Firmware thật trên UI.

**Việc tồn đọng E3 (Gemini):** ✅ đã sửa 2026-11-21 (10/10). Ca `E3 Native` trong `web-ui/tests/test_e3_grade_progress.py` đòi thanh tiến độ phải hiện `N/N`. Nhưng sự kiện `/ws` và phản hồi HTTP không bảo đảm thứ tự, và thực tế phản hồi cuối luôn về trước sự kiện test cuối, nên UI (đúng spec 14.4) dừng ở `5/6` rồi hiện kết quả cuối 6/6 đạt, 10/10. Ca Renode cũng chỉ thấy tới `4/5`. Sửa tiêu chí: số đếm tăng dần, có ít nhất một bước `k/N` với 0 < k trước khi phản hồi về, và danh sách cuối đủ N test đạt. **Không** sửa UI để chờ sự kiện cuối.

## Cách kiểm lại giai đoạn E1
```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_project.py               # luật dự án + build/chạy dự án native
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_emu.py --only project    # dự án trên Renode / QEMU
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_devices.py               # LCD/DHT/HC-SR04/servo/RGB + thư viện Arduino thật
.\bridge\.venv\Scripts\python.exe coordination/ui_check.py (Get-Location).Path   # có 8 ca E1: .zip CubeMX, sketch nhiều file, thư viện thật, lab06
.\bridge\.venv\Scripts\python.exe c-runtime/boards/gen_pins.py                   # sinh lại pins/wiring trong boards.json
```

## Cách kiểm lại giai đoạn D
```powershell
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_emu.py --pool          # build + chạy firmware thật (~10 phút)
.\bridge\.venv\Scripts\python.exe c-runtime/emu/build_stm32.py bai.c --board nucleo_f446re -o out.elf
.\bridge\.venv\Scripts\python.exe c-runtime/emu/build_esp32.py bai.ino --board esp32_arduino -o outdir
```
Toolchain: `C:\vhal-tools` (Renode, QEMU, arduino-cli + core ESP32, CMSIS/HAL F4, `esp32-prime` = bản build mồi ESP32) và `C:\msys64\ucrt64\bin\arm-none-eabi-gcc.exe`.

## Cách kiểm lại giai đoạn A
```powershell
.\bridge\.venv\Scripts\python.exe c-runtime/tests/check_labs.py                 # tham chiếu: lời giải, bài sai, code mẫu
.\bridge\.venv\Scripts\python.exe coordination/grade_review.py (Get-Location).Path   # bridge khớp tham chiếu + tất định
.\bridge\.venv\Scripts\python.exe -m bridge.grade bai.c --board generic --lab lab02_button
```

Lộ trình 4 hướng (B → A → C → D): `coordination/ROADMAP.md`.

## Cách kiểm lại (từ gốc `vọc_code/`)
```powershell
$env:VHAL_CC = [Environment]::GetEnvironmentVariable('VHAL_CC','User')
.\bridge\.venv\Scripts\python.exe -m pytest bridge/tests -q
.\bridge\.venv\Scripts\python.exe coordination/live_review.py (Get-Location).Path   # server + firmware thật
.\bridge\.venv\Scripts\python.exe coordination/ui_check.py (Get-Location).Path       # Chrome headless qua CDP
.\bridge\.venv\Scripts\python.exe -m uvicorn bridge.server:app --port 8000           # dùng thật
```

## Checklist tích hợp
- [x] `pytest bridge/tests` pass trên máy dev (Windows, path `vọc_code`)
- [x] `uvicorn bridge.server:app` chạy từ gốc, `GET /` trả UI, `GET /api/examples` trả 3 bài
- [x] Build lỗi cú pháp → UI hiện compiler log; warning không bị xóa khi firmware `ready`
- [x] 01: bấm BTN0 → LED0 đảo; LED1 nhấp nháy
- [ ] 02: đèn chạy đúng chu kỳ, log hiện trên Serial Monitor (bridge pytest có kiểm; chưa kiểm bằng mắt trên UI)
- [x] 03: kéo ADC0 → thanh OLED đổi; ADC1 → PWM LED0; gõ `status` → có phản hồi
- [x] Kéo ADC trước khi Run → firmware mới đọc đúng giá trị trong ≤ 500 ms (replay 8.3)
- [x] Stop / Run liên tục 10 lần → không còn process mồ côi
- [x] Firmware xả output liên tục không delay → tab vẫn 60 fps, độ trễ event loop tối đa 17 ms, Stop hiện trên UI sau 18 ms
- [x] Thiếu `vhal_init()` → báo lỗi kèm gợi ý sau 3 s; `printf`/stderr hiện trên Serial với màu riêng

## Việc còn mở (không chặn)
- Giai đoạn D: `C:\vhal-tools\esp32-prime` là bản build mồi duy nhất cho ESP32. Toolchain RISC-V và thư viện các chip khác đã bị xóa, nên arduino-cli không build mồi lại được nữa. Nếu cần làm lại: cài lại core `esp32:esp32`, rồi chạy `build_esp32.py --adopt-prime <thư mục build arduino-cli đã thành công>`.
- Giai đoạn D: Renode chậm hơn native khi chấm (lab05: ~1,2 s ảo mất ~3,3 s thật, do hook Python cho TM1637 bit-bang). Có thể chuyển bộ giải mã TM1637 sang C# nếu cần nhanh hơn.
- Cache build runtime (`%TEMP%\vhal-runtime-objects-v1`) không bao giờ tự xóa: mỗi lần runtime đổi lại sinh một khóa mới. Nên dọn các mục cũ, VD giữ 20 mục dùng gần nhất.
- Code mẫu chưa làm gì thì `main()` return, nên test báo "Firmware thoát (mã 0)". Thông điệp đúng, nhưng có thể đổi thành "main() đã kết thúc" cho dễ hiểu.
- UI: Serial Monitor không tự xóa khi Run firmware mới, nên log của lần chạy trước còn dính lại. Có thể là chủ ý; cân nhắc thêm một dòng phân cách `── Run (board) ──`.
- Khi firmware xả output liên tục, Serial chỉ giữ phần text mới nhất (bridge cắt bớt theo batch); đây là thiết kế đã chấp nhận.
- Demo Mode: OLED chỉ vẽ chữ hoa (font JS thiếu chữ thường), chỉ ảnh hưởng thẩm mỹ.

## Nhật ký quyết định
- 2026-11-18: Chốt mục 8 trong PROJECT_SPEC (dedupe sự kiện, LED theo sự kiện mới nhất, bridge replay input, bọc printf/stderr, quy tắc compile với path Unicode, venv riêng).
- 2026-11-18: `SPEC.md` cũ được gộp vào `PROJECT_SPEC.md` và đã xóa.
- 2026-11-19: Review vòng 1. Chấp nhận 2 lệch spec: bridge copy runtime vào thư mục build tạm (thay cho cwd=root ở 8.6); UI dùng nút Demo Mode (vòng 2 có thêm cả `?mock=1`).
- 2026-11-19: Môi trường: `python` trong PATH là MSYS2 (không dùng được cho bridge); CPython chính thức có qua `py -3.14`. MSYS2 có sẵn GCC 16.2 64-bit chạy đúng với path Unicode, nhưng `C:\MinGW\bin` (GCC 6.3) đứng trước trong PATH.
- 2026-11-19: Cài thêm (người dùng duyệt): MSYS2 POSIX `gcc` 15.3 và `clang` 22.1.8 (ucrt64). Trước đó phải sửa `ca-bundle.crt` rỗng của MSYS2 bằng `update-ca-trust`. Đặt `VHAL_CC=C:\msys64\ucrt64\bin\gcc.exe` (User). Không đổi PATH.
- 2026-11-19: Đã xóa `.venv-bridge/` (hỏng) và các thư mục test tạm. Riêng `.pytest_cache/` bị khóa quyền (do một tài khoản/sandbox khác tạo), cần quyền admin để xóa.
- 2026-11-19: Review vòng 2. Chấp nhận 2 phản biện của Codex, sau khi đã tự kiểm chứng:
  - (a) Replay không thể áp dụng cho khung đầu tiên vì `vhal_init()` không chờ input. Tiêu chí đổi thành "hội tụ ≤ 500 ms" và đã ghi vào 8.3.
  - (b) Client không đọc dữ liệu thì không quan sát được close frame. Tiêu chí đổi thành "client bị đóng 1013 hoặc vẫn đang nhận dữ liệu, không bao giờ kẹt im lặng".

  Đã cập nhật `live_review.py` theo hai tiêu chí mới và thêm `ui_check.py`.
- 2026-11-19: Người dùng chọn làm cả 4 hướng theo thứ tự B → A → C → D. Board mục tiêu: NUCLEO-F446RE/F411RE; ESP32 hỗ trợ cả Arduino lẫn ESP-IDF; hướng D dùng Renode + QEMU. Hợp đồng giai đoạn B nằm ở PROJECT_SPEC mục 9.
- 2026-11-19: `c-runtime` giai đoạn B đã xong:
  - `boards.json` cho 5 board.
  - Shim STM32F4 HAL: chạy được `main.c` của CubeMX không cần sửa; có EXTI, RCC, USART2, ADC, PWM, bộ đếm TIM.
  - Shim ESP-IDF: GPIO + ISR, LEDC, ADC legacy/oneshot, UART, log; FreeRTOS gồm task, queue, semaphore, notify.
  - Shim Arduino-ESP32: digital/analog, LEDC core 2.x và 3.x, `attachInterrupt`, `Serial`, `String`.
  - Handshake `sync`; `vhal` an toàn đa luồng; `printf` đi qua UART.
- 2026-11-19: Đưa ngắt GPIO lên giai đoạn B (chi phí thấp, nhu cầu cao: bài "nhấn nút → ngắt" là mặc định của CubeMX Nucleo). Ngắt timer giữ ở giai đoạn C.
- 2026-11-19: MinGW.org GCC 6.3 chỉ còn được hỗ trợ cho board `generic` (lỗi link hàm weak).
- 2026-11-19: Phát hiện thêm một `firmware.exe` mồ côi chạy từ 01:04, trước mọi thay đổi giai đoạn B; đã kill. Sau đó live 19/19, 0 process sót.
- 2026-11-19: Review giai đoạn B: Codex và Gemini đều đạt, không có điểm lệch spec.
  - Đã cập nhật `live_review.py` (34 ca) và `ui_check.py` (20 ca) theo mục 9:
    - Khung OLED **đầu tiên** phải đúng ngay, không chỉ hội tụ sau đó.
    - `printf` giờ là `uart_tx` thường; stderr vẫn là raw.
    - Thêm ca chạy mọi ví dụ của 5 board, nhấn B1, ping/pong, đổi board trên UI, nhớ board sau khi reload.
  - Lỗi do chính review phát hiện, nằm trong shim của Claude: code CubeMX chuẩn (ghi mức đầu **trước** `HAL_GPIO_Init`) và Arduino `digitalWrite` trước `pinMode` bị cảnh báo sai "chua duoc cau hinh OUTPUT". Đã sửa bằng cảnh báo hoãn (`vhal_warn_deferred` / `cancel` / `flush`):
    - Mức được chốt sẵn rồi xuất ra khi Init.
    - Chỉ cảnh báo nếu tới `delay` / `HAL_GetTick` / `millis` / `xTaskGetTickCount` mà chân vẫn chưa được cấu hình.
    - `check_boards.py` giờ yêu cầu các ví dụ mẫu không sinh ra `[vhal] WARN` nào.
- 2026-11-19: Bắt đầu giai đoạn A. Chốt **đồng hồ ảo kiểu sự kiện rời rạc** (PROJECT_SPEC 10.2):
  - Thời gian chỉ tiến khi mọi luồng firmware đều đang chờ. Mỗi lần gọi API hoặc đọc thời gian tốn 1 µs ảo, nên vòng lặp bận vẫn tiến.
  - Luồng chờ mutex được người nhả khóa đánh thức trước khi đồng hồ kịp tiến.
  - Không bao giờ ngủ ảo khi đang giữ khóa của vhal.
  - Vòng lặp không gọi API nào thì bridge bắt bằng watchdog thời gian thực.
- 2026-11-19: Kịch bản chấm dùng **chỉ số logic** (LED0/BTN0/ADC0), nên một kịch bản dùng chung cho cả 5 board. Bước `press` dùng tham số `ms` (validator phát hiện `hold` trùng với tên hành động `hold`).
- 2026-11-19: Code mẫu (starter) được **sinh** từ lời giải (`make_starters.py`), nên không bao giờ lệch phần khởi tạo.
- 2026-11-19: Review giai đoạn A: Codex và Gemini đều đạt, không lệch spec.
  - **Bridge:** chấm qua bridge khớp tham chiếu **từng test** (passed / step / `t_end`) trên 11 bài (7 bài sai + 4 lời giải ESP-IDF). Chấm lặp lại với 4 luồng song song cho kết quả giống hệt từng ký tự, kể cả bài FreeRTOS. Sau khi có cache, mỗi bài mất 2,7–4,1 s (mục tiêu ≤ 8 s).
  - **UI:** khi chấm bài, firmware tương tác vẫn chạy (LED vẫn nháy) và Serial không bị xóa.
  - **Chấp nhận 2 lỗi Codex tìm ra trong tham chiếu `check_labs.py`, đã sửa:**
    - Không kill process khi handshake lỗi.
    - Trên Windows, EOF đến trước mã thoát nên chương trình tự thoát bị báo nhầm là "treo"; giờ chờ tối đa 0,5 s để lấy mã thoát.
  - **Chốt 10.4:** watchdog tính theo từng dòng output. Mỗi dòng output đều làm thời gian ảo tiến, nên cách này tương đương "sau một `run`".
  - **Chấp nhận:** validator của bridge chặt hơn tham chiếu với đầu vào sai kiểu. `--scenario` không có lab thì trả `lab: null`.
  - **Thêm để kiểm lại:** `coordination/grade_review.py`, và 8 ca giai đoạn A trong `ui_check.py`.
- 2026-11-19: Giai đoạn C, phần runtime:
  - **Ưu tiên ISR trong đồng hồ ảo:** cùng mốc thì ISR chạy trước luồng thường, nên kết quả tất định.
  - **Bộ phá kẹt** cho vòng lặp quay chờ không gọi API, đo bằng thời gian **CPU** của luồng chứ không phải thời gian thực. Phiên bản đầu dùng mốc CPU = 0 nên nhảy thời gian lúc khởi động; hồi quy lab01 bắt được và đã sửa (lấy mốc lúc gắn luồng, mỗi bước tối đa 1 ms). Hệ quả: `while (1) {}` không còn là "treo" (`hang.c` 0/10 → 3/10).
  - **Thanh ghi STM32:** khóa trang + single-step (Windows VEH / Linux SIGSEGV+SIGTRAP), không lỡ lần ghi `BSRR` nào. Có cổng clock RCC như chip thật. Nền tảng khác dùng thăm dò 1 ms.
  - **Máy dev:** phần mềm bảo mật (không phải Defender, vì Defender đang tắt) đôi khi khóa `.exe` vừa build. Các script kiểm tra đã có thử lại; bridge cần làm tương tự (brief C).
- 2026-11-19: **Phát hiện khi review chính mình:** shell đăng nhập MSYS (`bash -lc`) đặt `MSYSTEM=UCRT64`, nên lệnh `gcc` trong đó là GCC 16 bản Windows, không phải gcc POSIX.
  - Các kết quả "POSIX gcc" ghi ở giai đoạn B và A thực chất đã chạy bằng GCC 16 Windows.
  - Từ giai đoạn C, chạy POSIX thật bằng:
    ```
    PATH="/c/msys64/usr/bin:$PATH" python c-runtime/tests/check_boards.py --cc C:/msys64/usr/bin/gcc.exe --cxx C:/msys64/usr/bin/g++.exe
    ```
    (đích `x86_64-pc-cygwin`, nhánh `pthread` và nhánh thanh ghi thăm dò).
  - Lần chạy thật đầu tiên tìm ra 2 race trong chế độ thăm dò thanh ghi (nuốt lệnh `BSRR`; chụp trang giữa lúc shim đang ghi), đã sửa. Nhánh `pthread` của đồng hồ ảo chạy đúng ngay.
- 2026-11-19: Review giai đoạn C: Codex và Gemini đều đạt, không lệch spec.
  - Bảng giải mã LED 7 đoạn của bridge khớp tham chiếu từng mục.
  - UI đọc trực tiếp các đoạn đang sáng trên DOM, ra đúng `004f866d` / `005bdb3f`.
  - Đặt nhiệt độ trước khi Run thì được replay đúng.
  - WebAudio tắt khi Stop.
- 2026-11-19: Review tìm ra vấn đề hiệu năng của bộ phá kẹt, nằm ở runtime của Claude: chấm chương trình quay vòng (`hang.c`) mất **76 s**, vì `Sleep(1)` của Windows thực tế ~15 ms. Bước `wait 1000` còn có thể vượt watchdog và bị báo "treo" sai. Đã sửa:
  - Khi có luồng đang chạy, luồng giám sát chỉ nhường CPU thay vì ngủ.
  - Khi vòng lặp chờ đã được **xác nhận** (quay ≥ 2 ms CPU không chạm API), các bước sau chỉ cần ~0,2 ms CPU và được nhảy thẳng tới sự kiện kế tiếp. Không có sự kiện nào xảy ra được ở giữa, nên vẫn tất định.

  Kết quả: 76 s → 3,8 s. Mọi lab vẫn khớp tham chiếu và tất định.
- 2026-11-19: Người dùng duyệt cài toolchain giai đoạn D. Đã cài: arm-none-eabi-gcc 16.2 (pacman), Renode 1.17 portable, QEMU-Espressif 9.2.2, arduino-cli 1.6 + core esp32 4.0, CMSIS/HAL F4 (git). Core ESP32 tải về ~10 GB (thư viện mọi dòng chip + toolchain RISC-V); đã xóa phần không dùng, tổng còn ~3,3 GB như đã báo.
- 2026-11-19: Phần mềm bảo mật trên máy dev là **ReasonLabs EDR** (`rsEDRSvc.exe`). Nó giải thích việc khóa `.exe` vừa build (giai đoạn C), và việc chuỗi `arduino-cli → cmd → esptool` có lúc treo 13–30 phút. Vì thế đường build ESP32 hằng ngày **không** gọi arduino-cli: chỉ build mồi một lần, sau đó gọi thẳng xtensa-gcc + esptool (~15 s).
- 2026-11-19: Giai đoạn D, phần runtime (Claude):
  - **STM32 / Renode:** HAL + CMSIS chính hãng ST; phần board cho firmware thật (`targets/stm32f4`: IRQ handler, MSP, printf → USART2 đều weak), nên `main.c` CubeMX build thẳng không cần sửa.
    - Model C# cho LM75 + SSD1306; TM1637 giải mã từ mức dây; PWM/buzzer đọc từ thanh ghi TIM.
    - Renode không suy tần số timer từ RCC, nên runner đọc RCC rồi đặt lại SysTick/timer. Nhờ vậy lab05 (HSI 16 MHz) và ví dụ CubeMX (PLL 180 MHz) đều đúng thời gian.
    - Chế độ đồng hồ ảo dùng `RunFor` của Renode, tất định.
  - **Pool Renode:** khởi động lạnh 17 s (7 s .NET + 4,6 s biên dịch C# + 2,7 s platform); có pool còn 0,4 s.
  - **ESP32 / QEMU:** core Arduino 4.0 (ESP-IDF 5.x build sẵn) dịch được cả sketch lẫn `app_main` (đổi tên + gọi từ `setup()`, bật lại log INFO).
    - Model GPIO của QEMU là vỏ và không có ADC, nên link kèm agent `--wrap`, trao đổi qua RAM bằng qtest.
    - Bẫy đã gặp: stderr của QEMU là pipe không ai đọc, log qtest làm đầy pipe, cả VM đứng.
  - Lab05 trên Renode khớp đường native từng giá trị (`004f866d` + 2000 Hz; `005bdb3f` + im).
- 2026-11-19: Review giai đoạn D. Codex báo 3 test chấm bằng Renode fail (`WinError 10054`), chỉ khi chạy song song hoặc qua pool; Codex đã khoanh đúng vùng và không che lỗi.
  - Nguyên nhân (runtime, Claude): mọi Renode mặc định ghi chung `%APPDATA%\renode\history` sau mỗi lệnh monitor. Hai instance đụng file, gây `IOException` không được bắt, và Renode crash.
  - Sửa: mỗi instance có `--config` riêng, với `history-path` trỏ vào thư mục làm việc của nó. stdout/stderr của Renode ghi ra `renode.log`; khi monitor đứt, runner in phần cuối log ra stderr.
  - Kết quả: probe song song 4/4 (nhanh gấp đôi, 35 s thay vì 75 s); chấm lab05 bằng Renode 10/10 trong 25 s.
  - Đóng giai đoạn D: UI 47/47 trên bridge + emulator thật; live 10/10; check_emu 17/17; tắt bridge không để lại renode/qemu.
- 2026-11-19: Người dùng đồng ý dọn dẹp: đã xóa 23 log `bridge/*.txt`, `bridge/.test-tmp*`, `bridge/.pytest_cache-d-*` và venv cũ `.venv-bridge-win/`. Venv dùng thật: `bridge/.venv`.
- 2026-11-19: Người dùng chốt timeout `ready` cho Run native về **3 s** (phase D từng nâng lên 10 s theo câu chữ spec 12.3). Claude sửa một dòng mặc định trong `bridge/runner.py` (module của Codex, theo yêu cầu trực tiếp của người dùng) và cập nhật spec 12.3. Chấm bài vẫn 10 s, emulator vẫn 60 s.
- 2026-11-19: Sau khi hạ timeout Run, sửa thêm ở runtime (Claude):
  - Pool Renode trả `WARMING` khi đang hâm dở. Chỉ **Run tương tác** chờ instance đó (Run liền sau: ready ~5–7 s thay vì ~9–17 s); chấm bài vẫn khởi động lạnh song song. Đã thử cho chấm bài cũng chờ: các test xếp hàng nối đuôi nhau, mở quá nhiều Renode, có test quá timeout 60 s. Đã bỏ cách đó.
  - `tools.run_tool`: các bước build STM32/ESP32 thử lại khi gặp lỗi khởi chạy tạm thời (`cannot execute ... CreateProcess`, exe bị khóa). Đã gặp thật: khoảng 5 phút `cc1.exe` của ESP32 không khởi chạy được; máy có cả ReasonLabs lẫn Avast.
  - Pool kill Renode nếu `prepare` lỗi (trước đây Renode đó treo tới khi pool tắt). Shutdown pool không còn in cảnh báo giả.
  - Tìm thấy `fw.exe` test bị bỏ sót, chạy vòng lặp bận từ 15:05 và làm chậm mọi số đo thời gian hôm nay. Đã kill.
  - Kiểm lại: live 10/10, check_emu 17/17, ui_check 47/47, không còn renode/qemu/fw. Thời gian chấm Renode lần này 65–72 s vì máy đang tải nặng (native cũng chậm gần gấp đôi).
- 2026-11-19/20: Giai đoạn E1.1, phần runtime (Claude):
  - Mọi luật dự án ở `c-runtime/project/project.py`: chọn file, nhận board, đấu dây. Bridge/UI chỉ gọi API.
  - Đấu dây đi tới firmware qua `VHAL_WIRING` (định dạng nội bộ do `project.wiring_env` sinh); C đọc ở `src/vhal_wiring.c`. Chuỗi mặc định trong C được `check_project.py` đối chiếu với `boards.json`.
  - Renode: pool chỉ làm phần chung (`vhal_setup`); gắn chân (`vhal_wire`) sau khi runner nhận instance. Bus/địa chỉ I2C khác mặc định → sinh platform riêng, khởi động lạnh.
  - Renode: model DMA chép một lần rồi dừng → `HAL_ADC_Start_DMA` ra 0. Bù trong `vhal_renode.py`: mỗi lần drain ghi giá trị kênh vào bộ nhớ đích theo SQR. Giới hạn: callback DMA của ADC không được gọi trên Renode.
  - HAL bản thật (Firmware thật) bật thêm CAN, CRC, DAC, IWDG, RNG, RTC, USART, WWDG, I2S, SMBUS để project CubeMX thật link được.
  - `code` một file của board Arduino giờ là `firmware.ino` (`project.files_from_code`): Mô phỏng nhanh cũng tự sinh prototype; 13 ví dụ/lời giải/bài sai hiện có vẫn build.
- 2026-11-20: Giai đoạn E1.2, phần runtime (Claude):
  - Mô hình thiết bị viết một lần bằng C thuần (`src/vhal_devices.c`: LCD PCF8574 + HD44780, DHT11/22 mức chân, HC-SR04) để dùng lại cho agent ESP32 ở E1.3; Renode dùng bản C# tương đương (`VhalLCD1602`).
  - Đọc chân DHT/ECHO tốn 1 µs ảo: code bit-bang kiểu `while (HAL_GPIO_ReadPin(...))` tất định khi chấm. `DWT->CYCCNT` có, nhưng không tốn thời gian ảo (đang trong bẫy thanh ghi): khi chấm nên đo bằng TIM.
  - Windows tạm dừng luồng 200–1100 µs kể cả khi máy rảnh, làm hỏng bit DHT ở thời gian thực. Thêm đồng hồ co giãn trong lúc giao dịch DHT/ECHO: 3 lượt liền 14/14.
  - Lỗi đã sửa: `VHAL_WIRING` không đọc được danh sách có hậu tố (`rgb=40,41,15:0`), khiến LED RGB không bao giờ được nối; shim `driver/i2c.h` của IDF thiếu `bool`.
  - `lab.json` có thêm `requires` (13.6): Renode chưa có `dht` → chấm lab06 trên Renode bị từ chối rõ ràng thay vì trượt oan.
- 2026-11-20: Giai đoạn E1.3, phần runtime (Claude):
  - Thư viện Arduino thật (Adafruit SSD1306/GFX/BusIO, LiquidCrystal_I2C, TM1637, DHT, ESP32Servo) lấy từ `C:\vhal-tools\arduino-libs`, tự nhận qua `#include` (13.7). Ví dụ `esp32_arduino/05_thu_vien_lcd_dht_servo.ino` chạy được ở cả Mô phỏng nhanh lẫn QEMU.
  - QEMU: agent wrap I2C ở 3 tầng, mô hình TM1637/DHT/HC-SR04 mức chân (dùng chung `vhal_devices.c`). `features` QEMU có thêm `i2c`, `oled`, `temp`, `seg7`, `lcd`, `servo`, `rgb`, `dht`, `hcsr04`.
  - QEMU khựng hàng trăm µs đến vài ms (dịch mã lần đầu, Windows) → ESP32 reset vì Interrupt WDT khi đọc DHT, khoảng cách sai ±30%. Giải pháp: **giờ ảo trong giao dịch** (mỗi lần quan sát thời gian tiến 3 µs; wrap `esp_timer_get_time`, `pulseIn`), hết giao dịch đồng hồ chạy ×2/×½ để khớp lại giờ thật. Kết quả tất định: Arduino 38/38 lần `D:15.0cm`, IDF 14.8–14.9 cm, DHT 100%.
  - Không để `esp_timer` lệch giờ thật lâu dài: `esp_timer.c` của IDF cũng gọi hàm này để đặt alarm.
  - Lỗi đã sửa: CCOUNT chia theo tần số lúc khởi động (160 MHz) → khoảng cách sai đúng 2/3; native: chờ bằng `Sleep(1)` trong lúc đồng hồ co giãn chỉ tiến 4 µs mỗi vòng → `lcd.print` sau đo HC-SR04 mất 2,5 s.
  - Build QEMU có thư viện: cache object thư viện trong `%LOCALAPPDATA%\vhal-emu-cache\esp32-lib` → ~45 s còn ~20 s.
  - `ui_check.py`: ca QEMU đổi kỳ vọng thành OLED/LED 7 đoạn/nhiệt độ dùng được (vẫn khóa chấm bài).
- 2026-11-20: Review và đóng giai đoạn E1 (Claude):
  - Chạy lại toàn bộ: bridge pytest 269/269; `live_review` 48/48; `grade_review` 21/21; `ui_check` 55/55; runtime xanh hết.
  - Bộ test E1 chính của Gemini chạy trên server **giả** (mock `/api/*`), test thật nằm ngoài repo. Đã thêm 8 ca E1 vào `ui_check.py`, chạy với bridge thật, theo đúng tiêu chí đóng:
    - mở .zip CubeMX qua ô chọn file, có `Drivers/` 6 MB → nhận `cubemx` / f446re, `Drivers/` không bị đọc, board ảo đúng 2 LED / 1 nút / 2 ADC;
    - Run dự án CubeMX ở native và Renode → `@ 180 MHz`, nhấn B1 → LED0;
    - sketch nhiều file ở native và QEMU → BOOT → LED0, `ping` → `pong`;
    - thư viện Arduino thật ở native và QEMU → LCD đúng từng ký tự, kéo 30 cm → `D:30.0cm`;
    - chấm lab06 (Arduino, native) qua UI → 10/10.
  - `live_review.py` cập nhật cho ví dụ dạng dự án (chỉ có `files`).
  - Kiểm input lỗi của `/api/project/analyze` và `/api/run` (files sai kiểu, thiếu content, `..`, đường dẫn tuyệt đối, code+files): đều trả `ok: false` có thông điệp, không có lỗi 500. UI không đưa tên file/nội dung dự án vào `innerHTML`.
  - Việc tồn đọng: xem đầu file.
- 2026-11-20: Giai đoạn E2, phần runtime (Claude):
  - Thí nghiệm trước: hook `SetHookAfterPeripheralRead` lên IDR của cổng GPIO, chân = sóng vuông 100 µs theo thời gian ảo → firmware đo bằng TIM được 99–100 µs ổn định. Vậy tính mức chân tại đúng lúc đọc là đủ chính xác, không cần lên lịch sự kiện trong Renode.
  - `vhal_renode.py`: DHT11/22 + HC-SR04 mức chân, port từ `vhal_devices.c`. Runner: gắn chân theo đấu dây (`vhal_wire_dev`), input `dht` / `distance`. `features` Renode thêm `dht`, `hcsr04`.
  - HC-SR04 nhận TRIG từ 8 µs ở mọi engine: `delay_us(10)` đếm bằng TIM 1 MHz thực tế chỉ dài 9,35–9,9 µs nên bị bỏ qua.
  - **Lỗi thật tìm ra:** STM32F411 không có TIM6, nhưng ví dụ F411 và lời giải/starter lab06 (dùng chung 2 Nucleo) lại dùng TIM6. Mô phỏng nhanh vẫn chạy vì shim định nghĩa đủ mọi timer cho cả hai chip; Firmware thật (HAL của ST) thì lỗi biên dịch. Đã sửa: shim không định nghĩa USART3, UART4/5, ADC2/3, TIM6/7/8/12/13/14 khi `STM32F411xE`; code chuyển sang TIM2; `check_boards` thêm ca kiểm âm (F411 + TIM6 phải lỗi biên dịch).
  - Kịch bản lab06: hai bước kiểm dòng 1 ngay khi dòng 0 vừa khớp (`within: 0`, `hold` ngay sau) bắt trúng lúc LCD đang ghi dở (`'O'` của `OK`) trên Renode F411. Đã đổi thành một điều kiện `all` cho cả hai dòng. Lời giải 10/10, bài sai vẫn 9/10 và 8/10.
  - Một lượt chấm F411 mất 5,9 giờ: máy vào Modern Standby (gập máy, chạy pin) từ 18:31 đến 20:43, không phải lỗi.
  - `test_vhal.c` `timer_real` trượt khoảng 1/20 lần: `vhal_delay_ms(200)` trên Windows thường kéo tới 210–215 ms (nhịp ngủ ~15,6 ms), nên timer đếm đúng 106 tick nhưng ngưỡng cứng ≤105 đánh trượt. Đã đổi bài test so số tick với thời gian thực đã trôi (không chạy trước giờ, trễ tối đa 12 tick). 40/40 lần qua.
  - Kiểm lại toàn bộ 2026-11-21: `check_boards` 56/56, `check_emu` 27/27, `ui_check` 55/55; chấm lab06 trên Renode qua `grade_code`: F446 và F411 đều 10/10 × 3 lần, từng test khớp native, tất định.
- 2026-11-21: **Đóng E2** (Claude review):
  - Codex: `/api/run` và `/api/grade` lập plan trong `asyncio.to_thread`, plan truyền thẳng vào compiler (không lập lại). Thông điệp lỗi giữ nguyên. Test lab06 Renode tự bật theo `features`. Claude chạy lại toàn bộ `pytest bridge/tests`: 283/283.
  - Gemini: dòng "Chấm được: …" dưới lab card, dùng chung `getLabGradingSupport` với nút Chấm bài, viết bằng `textContent`. Claude chạy lại `web-ui/tests/test_e2_grade_support.py`: 7/7.
  - `ui_check.py` thêm 3 ca E2 với bridge thật: ví dụ 05 trên Renode F446 và F411 (DHT/khoảng cách đặt trước Run, kéo −5,2 °C + 30 cm → LCD đổi theo), chấm lab06 lời giải Nucleo trên Renode qua UI → 10/10, dòng "Chấm được" có Renode. Tổng 58/58.
  - Tiêu chí đóng (ROADMAP) đạt cả ba.
- 2026-11-21: Review E3 phần làm trước (Claude):
  - Codex: đọc `grading_control.py`, luồng hủy trong `server.py`/`grade.py`: process của lượt chấm đăng ký dưới khóa, hủy giết cả cây, tiến độ gửi từ luồng chấm qua `run_coroutine_threadsafe`. Thư mục test cũ trong `bridge/` đã dọn, cảnh báo `cache_dir` đã hết. Chạy lại toàn bộ: 289 pass, 12 skip (QEMU chưa có đồng hồ ảo), 1 fail = biên dịch quá giờ (`Firmware compilation timed out`) lúc máy bận; chạy lại `test_grade.py` 54/54.
  - Gemini: Gemini chỉ kiểm bằng server giả vì lúc đó bridge chưa xong. Claude chạy test thật `web-ui/tests/test_e3_grade_progress.py`: 7/8. Tiến độ Renode tăng dần trước phản hồi; hủy Renode giữa chừng → "Đã hủy chấm bài", chấm lại ngay 10/10, 0 process sót; QEMU khóa + ghi chú đúng. Ca trượt là tiêu chí test (xem việc tồn đọng).
  - `ui_check.py` 58/58. Kết nối CDP từng đứt 2 lần giữa lượt chạy dài; đã tắt ping giữ kết nối của websockets.
- 2026-11-21: **Đóng E3**, phần runtime QEMU (Claude):
  - `qemu_runner.py`: `VHAL_CLOCK=virtual` -> `-icount shift=3,sleep=off -seed 1 -rtc clock=vm`, gdbstub. Agent dừng cả máy ảo (breakpoint `vhal_vt_bp_at`) ở đầu `setup()` (thời điểm 0), ở mốc `until`, khi hàng đợi gần đầy; chạy tiếp bằng ghi PC + `c` (không gửi ack: byte tới lúc máy ảo chạy bị coi là lệnh ngắt).
  - Mỗi lần dừng tốn ~10 ms thật (gdbstub `tb_flush`), nên runner trả lời ngay các bước yên lặng (đọc danh sách task FreeRTOS, esp_timer kế tiếp, UART qua qtest): lab01 từ 140 s xuống 30 s.
  - Mailbox v3: sự kiện theo µs. Run thời gian thực vẫn như cũ (`check_emu` 27/27).
  - Lỗi tìm ra trên đường: CPU ảo chậm (shift 5) làm thư viện Adafruit DHT lỡ pha rồi watchdog reset -> shift 3; QEMU chạy 2 core lần lượt nên core đọc DHT có thể bị dừng cả quãng -> dùng lại giờ ảo giao dịch (13.8) cả khi chấm; RNG/RTC của QEMU lấy từ máy thật -> `-seed`/`-rtc clock=vm`.
  - Giới hạn còn lại: khi cả 2 core cùng bận, thời điểm có thể lệch ~1 ms giữa các lần (kết quả chấm vẫn giống hệt). Agent chỉ dừng khi core kia rảnh (hoãn tối đa 6 ms).
  - Kiểm: 24 lần chấm lời giải + 8 bài sai khớp native; hủy trên QEMU thật 0 sót; bridge 301 pass; `ui_check` 58/58 (ca QEMU giờ kỳ vọng nút Chấm bài mở).
- 2026-11-21: Gemini sửa tiêu chí ca `E3 Native` (số đếm tăng dần, có bước k/N với 0 < k, danh sách cuối đủ N đạt; không sửa UI). Claude chạy lại với bridge thật: `test_e3_grade_progress.py` 10/10, 0 tiến trình sót. Hết việc tồn đọng E3.
- 2026-11-22: Nghiệm thu F4 (Claude), `coordination/f4_accept_final.py`, chuột/phím thật của CDP, SwiftShader:
  - Lượt chốt **36/36**: trạm nhiệt độ trên tấm 250×180 (kéo board + 4 linh kiện lên mặt, R khi kéo → spin 90, trượt trên mặt, kéo/xoay tấm cả cụm theo, Run có OLED/TM1637); barie ESP32 (thanh gắn `horn`, 15 cm → 180° thanh quay 90°, 100 cm → 90°); hộp 5 mặt (ô nhập kích thước, Dựng đứng, kéo 4 vách lên mép, Nucleo trong, LCD mặt ngoài 3 tầng, Ctrl+Z về mạch trống rồi Ctrl+Y đủ); lưu/mở 3 dự án; Final đấu bằng click chân + feeder trên tấm 420×400, cửa −45° rồi 0°; 30 tấm + feeder + Final đang chạy 60 fps; 8 linh kiện chỉ hình (kể cả `xyz_unknown` hộp xám) có nhãn ở 3D/bảng/2D, vhal.json không đổi.
  - Lỗi tìm ra: xuất zip không kèm `vhal.json` khi đấu dây mặc định → dự án F411 dùng ví dụ chung mở lại thành F446. Spec 19.4 thêm "Board phải đi theo zip"; Gemini sửa (G-F4-1), đạt. Runtime: code nhắc cả F446 lẫn F411 giờ đoán F446 (mặc định), +2 ca `check_project`.
  - Hồi quy tuần tự: f1 21/21, combos 7/7, f2 16/16, f3 19/19, ui_check 58/58, check_project 184/184, bridge 514 + 1 skip (Codex cũng 514 một lượt sạch).
  - G-F4-2 (Gemini, chỉ sửa test): F4-2a do `scene.view` lưu trễ 300 ms sau đổi board (view cố ý không theo Undo) → chờ trước khi chụp; F4-7b in số vật thể/mesh lúc đo (31 vật thể, 30 tấm, 453 mesh). Claude chạy lại 2 lượt liền: 15/15 cả hai, 41 và 40 fps. **Đóng F4.**
- 2026-11-22: F5 đợt 1, phần runtime (Claude). Người dùng duyệt tải STM32CubeF1 (stm32f1xx-hal-driver + cmsis-device-f1, 19 MB) và RTClib 2.1.4 (Adafruit) vào C:hal-tools.
  - Danh mục `version` 2: 25 part. Cảm biến số (pir/line/obstacle/reed) chung khóa `buttons`, analog (ldr/soil/mq2/rain) chung `adc`, relay chung `leds`; `LIMITS` buttons 8, adc 4 (C: VHAL_BUTTON_COUNT 8, VHAL_ADC_COUNT 4). `vhal.json` không đổi định dạng.
  - LCD 2004: cùng DDRAM HD44780, `vd_lcd_view_n` đọc 4×20 (0x00/0x40/0x14/0x54); tin `lcd` 4 hàng + `cols: 20` (1602 giữ đúng từng byte cũ). DS1307: chung mô hình DS3231 (`kind`), CH dừng giờ, RAM 56 byte, control 0x03. Một LCD / một đồng hồ mỗi dự án (check_wiring báo ở cả hai slot). VHAL_WIRING thêm `lcdr=4`, `rtck=1307` chỉ khi có.
  - Cả 3 engine: native; QEMU mailbox v4 (thêm ở cuối: lcd_rows4, rtc_in/out; giờ DS3231 giờ cũng có trên QEMU); Renode (C# `Rows`, `Kind`).
  - Board `bluepill_f103`: boards.json (gen_pins F103_*), shim HAL F1 trong stm32f4xx_hal.h sau VHAL_STM32F1 (RCC PLLMUL, ADC F1, AFIO NOP, IRQn F1), target firmware thật `targets/stm32f1`, platform `renode/bluepill_f103.repl` (ghép từ stm32f103 của Renode, bỏ ApplySVD tải mạng, RCC tự viết, **bit-band** 0x42000000, ADC F1 tự viết `VhalF1ADC`), Serial mặc định USART1.
  - Lỗi tìm ra trên đường: `vhal_setup` móc UART bằng tên mặc định usart2 (UART khác không bao giờ ra Serial ở pool/cold start); chân ghi ODR trước khi Init thành output không báo mức trên Renode (thêm `_led_poll`); F1 RX UART cấu hình input bị cảnh báo "không nối".
  - Ví dụ: `08_smart_home` (F446 dự án, ESP32 .ino dùng LiquidCrystal_I2C 20×4 + RTClib RTC_DS1307), `bluepill_f103/01_blink_uart.c`, `02_pir_relay_ldr/`. Lab `lab08_smart_home` (F446/F411; chỉ Nucleo vì lab.json có một đấu dây chung): native 10/10 cả hai board, bài sai 8/10 + 8/10; Renode 10/10, `no_dark` 8/10 (3 lượt liền; một lượt đầu sau khi sửa `_led_poll` ra 5/10, không lặp lại), `no_gas` 8/10.
  - Hồi quy runtime tuần tự: check_boards 64/64 (sau khi sửa test_vhal stdin_parser theo giới hạn 8/4), check_devices 25/25, check_project 202/202, check_labs 129/129, check_emu 36/36.
  - Test mới: check_project t_f5 (+ firmware thật đọc 8 nút + 4 ADC); check_devices 08_smart_home F446/ESP32 (thực + ảo) + DS1307 CH/RAM/control; check_boards Blue Pill; check_emu `--only f5` 4/4 (F446 Renode, Blue Pill 01/02 Renode, ESP32 QEMU).
  - Còn: 7 tiến trình renode/qemu mồ côi từ script thử của Claude (21:03–21:30), lệnh dừng bị chặn; cần người dùng đóng.
- 2026-11-23: Nghiệm thu F5 (Claude), `coordination/f5_accept_final.py` (chuột/phím thật CDP):
  - Đạt từng kịch bản: nhà thông minh F446 trên tấm fomex (7 part từ thư viện, 9 dây click chân 3D, vhal.json đúng, kéo lên tấm, click PIR trong 3D lúc 20 lux -> relay đóng rồi mở sau ~5 s, MQ-2 2000 ppm -> còi + CANH BAO GAS, scene giữ type) 8/8; ESP32 08_smart_home Mô phỏng nhanh + QEMU; robot dò line (2 line + 2 relay); Blue Pill native + Renode; lab08 qua UI (10/10 native + Renode, no_gas 8/10) khi chạy riêng; giới hạn 8 nút / 4 ADC / 1602+2004 / DS3231+DS1307; vhal.json cũ giữ nguyên byte.
  - Lỗi luồng tìm ra (G-F5-1, Gemini): đang mở dự án có vhal.json riêng rồi chọn lab08 + dán lời giải -> chấm theo đấu dây dự án cũ, 0/10. Spec 15.8 thêm "Chọn lab khi đang mở một dự án khác".
  - Codex: bridge một lượt sạch 537 pass + 1 skip, 13 ca F5. `ui_check.py` cập nhật 7 board.
  - Chưa chạy hồi quy F1–F4/ui_check: còn 7 tiến trình renode/qemu mồ côi (Claude, 21:03–21:30), lệnh dừng bị chặn, chờ người dùng.
- 2026-11-23: **Đóng F5.** Gemini sửa G-F5-1 (chọn lab = bối cảnh lab, hỏi trước nếu dự án đang mở có thay đổi; mở dự án sau khi chọn lab thì hiện cảnh báo chấm theo đấu dây dự án). Claude chạy lại toàn bộ tuần tự (số liệu ở dòng F5 phía trên). Người dùng đã tắt 7 tiến trình renode/qemu mồ côi.
