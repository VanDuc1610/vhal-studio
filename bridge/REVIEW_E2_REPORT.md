# Báo cáo E2 — bridge

Ngày 2026-11-21. Theo `coordination/BRIEF_E2_CODEX.md`. Chỉ sửa bridge;
không sửa runtime, firmware, lab hay luật chọn file/đấu dây.

## Thay đổi

- `server.py`: Run và Grade chờ `asyncio.to_thread(prepare, ...)`, thay cho gọi
  đồng bộ trên event loop. Truyền chính plan nhận được vào build/grade worker.
  Kiểm tra board/engine và các thông điệp lỗi giữ nguyên; dự án lỗi không dừng
  firmware đang chạy.
- `compiler.py`: thêm `plan` tùy chọn cho plan đã được runtime kiểm đúng board.
  Có plan thì dùng trực tiếp, không gọi prepare lần nữa. Gọi compiler/CLI không
  truyền plan vẫn tự lập plan như cũ.
- `grade.py`: chuyển tiếp plan vào compiler native; vẫn build một lần mỗi bài.
- `emulator.py`: tái sử dụng plan preflight cho env thay vì lập lại trong bridge.
  Runtime `api.build` vẫn nhận nguyên cây file và tự lập plan emulator như trước.
- `tests/test_planning_e2.py`: prepare chậm 1 s ở Run/Grade, cho cả code/files;
  đồng thời kiểm GET boards <200 ms, GET hoàn tất trước prepare, số lần lập plan,
  identity plan chuyển tới compiler và compiler dùng plan có sẵn.
- `tests/test_emulator_live.py`: test lab06 Nucleo native/Renode, 10/10 và cùng
  danh sách test passed; in thời gian cả hai engine. Skip theo features thiếu dht
  với đúng lý do `Renode chưa có dht (E2)`. Runtime hiện đã có dht nên test chạy thật.
- Test hook compiler ở test_server/test_boards nhận thêm đối số plan tùy chọn;
  không đổi các assertion/kỳ vọng cũ. Test thiếu requires trong test_libraries_e13
  dùng backend giả thiếu dht để vẫn kiểm chính xác trường hợp bị từ chối, độc lập
  với việc Renode thật đã hỗ trợ E2. Giữ nguyên kỳ vọng lỗi dht và QEMU.
- README cập nhật luồng lập/tái sử dụng plan.

## Thời gian lập plan

Sketch: `esp32_arduino/05_thu_vien_lcd_dht_servo.ino`, 20 mẫu sau warm-up:

| Luồng benchmark | Median |
|---|---:|
| Cũ: hai lần prepare | 54.532 ms |
| Mới: một prepare qua asyncio.to_thread | 27.621 ms |

Đây là benchmark tổng chi phí lập plan, không tính build/firmware. Benchmark
luồng cũ gọi prepare hai lần tương ứng preflight + compile trước sửa; không đổi
server đang chạy về mã cũ. Trước sửa chỉ lần preflight chặn event loop, lần trong
compiler vốn đã chạy trong worker. Sau sửa cả lần preflight cũng chạy trong worker.
Log benchmark: `%TEMP%/bridge-e2-plan-bench.txt`.

Prepare giả chậm 1 giây, GET /api/boards vẫn hoàn tất trước prepare:

| Request đang lập plan | GET boards |
|---|---:|
| Run/code | 5.97 ms |
| Grade/code | 9.88 ms |
| Run/files | 5.97 ms |
| Grade/files | 6.32 ms |

## Kiểm chứng

Các lệnh chạy từ root, dùng `bridge/.venv/Scripts/python.exe`; VHAL_CC lấy từ
environment User như các lượt trước. Log chỉ ở TEMP.

```powershell
python -m pytest bridge/tests/test_planning_e2.py bridge/tests/test_server.py bridge/tests/test_emulator.py bridge/tests/test_grade_api.py -q -s --tb=short
```

**20 passed, 1 warning in 22.67s** — `%TEMP%/bridge-e2-unit.txt`.

```powershell
python -m pytest bridge/tests/test_compiler.py bridge/tests/test_build_cache.py bridge/tests/test_libraries_e13.py::test_library_flags_absolute_paths_cache_and_invalidation bridge/tests/test_projects_e1.py bridge/tests/test_phase_c.py bridge/tests/test_native_job.py -q -s --tb=short -k 'not emulator_cubemx'
```

**88 passed, 1 deselected, 1 warning in 95.31s** — `%TEMP%/bridge-e2-regression.txt`.

```powershell
python -m pytest bridge/tests/test_boards.py::test_manifest_build_commands_per_board bridge/tests/test_boards.py::test_boards_examples_and_run_api bridge/tests/test_libraries_e13.py::test_lab_requires_and_qemu_clock_checked_first bridge/tests/test_grade.py::test_cli_multiple_reports_and_exit_codes -q --tb=short
```

**8 passed, 1 warning in 16.01s** — `%TEMP%/bridge-e2-compat.txt`.

```powershell
python -m pytest bridge/tests/test_emulator_live.py::test_grade_lab06_renode_matches_native -q -s --tb=short
```

**1 passed in 84.88s** — `%TEMP%/bridge-e2-renode.txt`.
Native **4.054 s**, Renode **39.562 s**, cùng mã `solutions/nucleo.c`, cả hai
**10/10**, từng test passed khớp. Pool fixture hâm nóng 40 s; shutdown không còn
emulator thuộc test chạy sót. Không nới tiêu chí chấm hay chỉnh firmware để pass.

Tổng các nhóm đã chạy: **117 pass**, không fail hay skip; deselect duy nhất là
ca CubeMX emulator ngoài phạm vi các thay đổi này. Warning là Starlette/httpx
deprecation đã có. Không có điểm lệch so với brief E2 cần xử lý thêm.
