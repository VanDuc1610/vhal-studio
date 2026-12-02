"""Sinh code mẫu (starter) từ lời giải tham chiếu.

Mỗi khối
    /* BEGIN SOLUTION: <việc cần làm> */
    ...
    /* END SOLUTION */
trong solutions/* được thay bằng
    /* TODO: <việc cần làm> */

    python c-runtime/labs/make_starters.py          # ghi starter/
    python c-runtime/labs/make_starters.py --check  # chỉ kiểm tra starter/ còn khớp
"""
import json, re, sys
from pathlib import Path

LABS = Path(__file__).resolve().parent
BLOCK = re.compile(r"^([ \t]*)/\* BEGIN SOLUTION: (.*?) \*/\n.*?^[ \t]*/\* END SOLUTION \*/\n",
                   re.S | re.M)


def starter_text(solution: str) -> str:
    out = BLOCK.sub(lambda m: f"{m.group(1)}/* TODO: {m.group(2)} */\n", solution)
    out = re.sub(r"Lời giải tham chiếu", "Code mẫu", out, count=1)
    return out


def main(check: bool) -> int:
    stale = []
    for lab_json in sorted(LABS.glob("*/lab.json")):
        lab = json.loads(lab_json.read_text(encoding="utf-8"))
        d = lab_json.parent
        for board, rel in lab.get("starters", {}).items():
            sol = d / lab["solutions"][board]
            text = starter_text(sol.read_text(encoding="utf-8"))
            if "BEGIN SOLUTION" in text or "END SOLUTION" in text:
                raise SystemExit(f"{sol}: khoi BEGIN/END SOLUTION khong khop")
            dst = d / rel
            if dst.exists() and dst.read_text(encoding="utf-8") == text:
                continue
            if check:
                stale.append(str(dst.relative_to(LABS)))
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_text(text, encoding="utf-8", newline="\n")
                print("wrote", dst.relative_to(LABS))
    if stale:
        print("starter cu, chay lai make_starters.py:", stale)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
