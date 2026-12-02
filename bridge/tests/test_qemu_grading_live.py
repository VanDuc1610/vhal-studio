"""Automatically enabled when the runtime advertises QEMU virtual_clock."""
import json
import time

import httpx
import pytest

from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend
from bridge.tests.test_emulator_live import live, require


CASES = []
features = EmulatorBackend().engines()
for lab in sorted((ROOT / "c-runtime/labs").iterdir()):
    if not (lab / "lab.json").is_file():
        continue
    metadata = json.loads((lab / "lab.json").read_text(encoding="utf-8"))
    for board in ("esp32_arduino", "esp32_idf"):
        if board not in metadata["solutions"]:
            continue
        CASES.append(pytest.param(lab, board, metadata["solutions"][board], id=f"{lab.name}/{board}",
            marks=pytest.mark.skipif("virtual_clock" not in features.get(board, {}).get("features", []),
                                    reason="QEMU chưa có đồng hồ ảo (E3)")))


@pytest.mark.parametrize("lab,board,source", CASES)
def test_qemu_lab_solution_matches_native(live, lab, board, source):
    require(live, board)
    code = (lab / source).read_text(encoding="utf-8")
    reports = []
    for engine in ("native", "emulator"):
        began = time.perf_counter()
        report = httpx.post(live["base"] + "/api/grade", json={"board": board, "lab": lab.name,
                            "code": code, "engine": engine}, timeout=1800).json()
        print(f"E3 GRADE {lab.name}/{board}/{engine}: {time.perf_counter()-began:.3f}s score={report.get('score')}/{report.get('max_score')}", flush=True)
        assert report["ok"] and report["score"] == report["max_score"], report
        reports.append(report)
    signature = lambda report: [(t["name"], t["passed"]) for t in report["tests"]]
    assert signature(reports[0]) == signature(reports[1]), reports
