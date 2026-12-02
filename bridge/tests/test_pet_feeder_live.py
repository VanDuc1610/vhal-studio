"""Live E4 grading enables itself when the runtime's lab07 is installed."""

import json
import subprocess
import sys
import time

import pytest

from bridge.boards import ROOT
from bridge.compiler import find_compiler
from bridge.grade import grade_code


LAB = ROOT / "c-runtime/labs/lab07_pet_feeder"


@pytest.mark.skipif(not LAB.is_dir(), reason="lab07 chưa có (E4)")
@pytest.mark.parametrize("board", ["nucleo_l476rg", "nucleo_f446re"])
def test_pet_feeder_full_score_matches_reference(board):
    metadata = json.loads((LAB / "lab.json").read_text(encoding="utf-8"))
    source = LAB / metadata["solutions"][board]
    start = time.perf_counter()
    actual = grade_code(source.read_text(encoding="utf-8"), board=board, lab=LAB.name)
    print(f"E4 GRADE {board}: {time.perf_counter()-start:.3f}s score={actual.get('score')}/{actual.get('max_score')}", flush=True)
    assert actual["ok"], actual
    result = subprocess.run([sys.executable, str(ROOT / "c-runtime/tests/check_labs.py"),
                             "--cc", find_compiler(), "--grade", str(source), "--board", board, "--lab", LAB.name],
                            capture_output=True, encoding="utf-8", errors="replace", timeout=180)
    assert result.returncode in (0, 1), result.stderr + result.stdout
    expected = json.loads(result.stdout)
    def signature(report):
        return report["score"], [(test["name"], test["passed"], test["t_end"],
                                  test["failure"]["step"] if test["failure"] else None) for test in report["tests"]]
    assert signature(actual) == signature(expected)
    assert actual["score"] == actual["max_score"] == expected["score"] == 10, {"bridge": actual, "reference": expected}
