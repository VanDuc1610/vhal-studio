"""Review giai đoạn A: đối chiếu bridge.grade với tham chiếu + kiểm tra tính tất định.

    python coordination/grade_review.py <repo_root>
"""
import json, os, subprocess, sys, time
from pathlib import Path

ROOT = Path(sys.argv[1])
PY = sys.executable
results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not ok else ""), flush=True)


def bridge(src, board, lab, jobs=4):
    out = ROOT / "coordination" / f".gr_{os.getpid()}.json"
    t = time.monotonic()
    subprocess.run([PY, "-m", "bridge.grade", str(src), "--board", board, "--lab", lab, "--json", str(out),
                    "--jobs", str(jobs)], cwd=ROOT, capture_output=True)
    dt = time.monotonic() - t
    rep = json.loads(out.read_text(encoding="utf-8"))
    out.unlink()
    return rep, dt


def reference(src, board, lab):
    r = subprocess.run([PY, "c-runtime/tests/check_labs.py", "--grade", str(src), "--board", board, "--lab", lab],
                       cwd=ROOT, capture_output=True, encoding="utf-8")
    return json.loads(r.stdout)


def sig(rep):
    return [(t["name"], t["passed"], t["earned"], (t["failure"] or {}).get("step"), t["t_end"])
            for t in rep.get("tests", [])]


cases = []
for lj in sorted((ROOT / "c-runtime/labs").glob("*/lab.json")):
    lab = json.loads(lj.read_text(encoding="utf-8"))
    for m in lab.get("mutants", []):
        cases.append((lj.parent / m["file"], m["board"], lab["id"]))
    cases.append((lj.parent / lab["solutions"]["esp32_idf"], "esp32_idf", lab["id"]))

for src, board, lab in cases:
    b, dt = bridge(src, board, lab)
    r = reference(src, board, lab)
    same = sig(b) == sig(r)
    detail = "" if same else "\n  bridge " + str(sig(b)) + "\n  ref    " + str(sig(r))
    report(f"{lab}/{src.name} [{board}] bridge {b['score']}/{b['max_score']} == ref {r['score']} ({dt:.1f}s)",
           same and b["score"] == r["score"], detail)

# Tính tất định: cùng bài, 5 lần, --jobs 4 (song song) -> chữ ký giống hệt, kể cả t_end và UART
src = ROOT / "c-runtime/labs/lab02_button/wrong/no_debounce.c"
reps = [bridge(src, "generic", "lab02_button", jobs=4)[0] for _ in range(5)]
full = [json.dumps([(t["name"], t["passed"], t["failure"], t["t_end"], t["uart"]) for t in r["tests"]],
                   ensure_ascii=False) for r in reps]
report("tat dinh: 5 lan cham song song cho ket qua giong het (ca message, t_end, uart)", len(set(full)) == 1,
       f"{len(set(full))} bien the")
src = ROOT / "c-runtime/labs/lab02_button/solutions/esp32_idf.c"
reps = [bridge(src, "esp32_idf", "lab02_button", jobs=4)[0] for _ in range(3)]
full = [json.dumps([(t["name"], t["passed"], t["t_end"], t["uart"]) for t in r["tests"]], ensure_ascii=False)
        for r in reps]
report("tat dinh: FreeRTOS (esp32_idf) 3 lan giong het", len(set(full)) == 1, f"{len(set(full))} bien the")

for board in ("nucleo_f446re", "esp32_arduino"):
    ext = "nucleo.c" if board.startswith("nucleo") else "esp32_arduino.ino"
    src = ROOT / "c-runtime/labs/lab05_thermo_alarm/solutions" / ext
    reps = [bridge(src, board, "lab05_thermo_alarm", jobs=4)[0] for _ in range(3)]
    full = [json.dumps([(t["name"], t["passed"], t["t_end"], t["uart"]) for t in r["tests"]], ensure_ascii=False)
            for r in reps]
    report(f"tat dinh: lab05 (ngat timer ISR) {board} 3 lan giong het, {reps[0]['score']}/{reps[0]['max_score']}",
           len(set(full)) == 1 and reps[0]["score"] == reps[0]["max_score"], f"{len(set(full))} bien the")

print(f"\n{sum(results)}/{len(results)} passed")
