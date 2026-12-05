# Brief P4a — Codex (`bridge/`)

P4a thêm màn TFT SPI (`st7735`, `st7789`, `ili9341`) và cảm ứng `xpt2046`, dựng trên nền SPI P4.0.

Hợp đồng **đã chốt** ở **PROJECT_SPEC mục 43 (v2)**. **Mục 43.11 thắng 43.1–43.10** khi khác nhau. Góp ý `bridge/REVIEW_P4A_CONTRACT.md` của bạn gần như được nhận hết.

## Runtime đã có (Claude)
Runtime nằm trên `main` trước khi bạn chạy:
- `/api/parts` v10;
- wiring đã resolve có `spi.tft` / `spi.xpt2046`;
- tin `tft` đúng 43.11;
- `spi_log` có trường `dc`;
- runtime nhận tin vào `touch` và `tft_resync`;
- có điểm đồng bộ chấm phát khung toàn màn;
- `features` theo chip;
- ví dụ `18_p4a_tft_touch`.

Ghi chú hiện thực runtime sẽ nằm ở **43.12**. Đọc mục này trước khi viết.

## Việc
1. **Tin `touch`:**
   - allowlist + validator (số nguyên thật, `0..w−1` / `0..h−1` theo TFT của node, `pressed` bool);
   - chỉ nhận khi node có cả TFT và XPT2046;
   - chuyển theo `node`;
   - mỗi node một người chạm: bridge nhớ client đang giữ chạm, client đó mất kết nối thì tự gửi `pressed: false`;
   - Run mới → thả.
2. **Đường `tft`:**
   - kiểm schema chặt (43.11) trước khi áp: sai → bỏ cả tin, đánh dấu node mất đồng bộ, bỏ delta, gửi runtime `{"type": "tft_resync"}` cho tới khi nhận khung đầy đủ;
   - giữ bản sao khung ảnh mỗi node;
   - gộp vùng bẩn; ra browser ≤ 20 tin/giây/node theo giờ thật, kèm timer phát đợt cuối;
   - **không** dùng gộp "giữ tin mới nhất" của `Client.enqueue()` cho `tft`: mỗi `(client, node)` tối đa một tin đang gửi + một tin chờ, khi thay thì thay bằng snapshot đầy đủ bất biến;
   - kết nối lại: `status` → `tft` toàn màn → delta, không có `await` xen giữa;
   - Stop: phát đợt cuối trước `status: stopped`, giữ ảnh;
   - Run mới: bỏ ảnh cũ, chờ khung đầu của runtime;
   - đổi board/bus/CS/loại TFT/variant hoặc bỏ part → xóa ảnh, hủy timer.
3. **Bus log:** chuyển nguyên trường `dc` của `spi_log` sang `bus_log`; `to` là tên chip.
4. **Bước chấm:**
   - `expect.tft` (`px` / `region`) đọc khung toàn màn do runtime phát ở điểm đồng bộ (43.11), không qua giới hạn;
   - `steps` có `touch`;
   - chưa có khung runtime → chưa đạt;
   - engine thiếu feature chip → báo không hỗ trợ.
5. **`features`:** chuyển nguyên `st7735` / `st7789` / `ili9341` / `xpt2046`. Không hard-code danh sách chip ngoài danh mục.
6. **Test** `bridge/tests/test_phase_p4a.py`:
   - schema `tft` (base64 sai / padding, rect tràn, > 64 rect, byte sai, bool thay số, little-endian `f800` → `APg=`);
   - hai rect chồng nhau;
   - resync;
   - client chậm hội tụ đúng (không mất rect);
   - snapshot khi kết nối lại;
   - Stop/Run;
   - `touch` (miền, không TFT, ngắt kết nối thả chạm, hai client);
   - chấm `px` / `region` / chưa có khung;
   - dự án v9 không đổi byte;
   - ca native (`skipif` nếu runtime chưa có): ví dụ 18 F446, chạm ô 2 → Serial `box=2` + pixel ô đổi trắng.

## Quy tắc
- Chỉ sửa `bridge/`. Không chạy venv (Claude chạy). Không git.
- Không phá test cũ, nhất là `test_phase_p4_0`, `test_phase_p3`, `test_phase_g3`.
- Báo cáo `bridge/REVIEW_P4A_REPORT.md` theo AGENTS.md mục 10.
