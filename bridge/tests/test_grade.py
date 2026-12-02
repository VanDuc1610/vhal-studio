from concurrent.futures import ThreadPoolExecutor
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

from bridge import grade as grader
from bridge.boards import ROOT
from bridge.compiler import CompilationError, compile_code, find_compiler


LAB_DIR = ROOT / "c-runtime" / "labs"
LABS = [grader.load_lab(path.name) for path in sorted(LAB_DIR.glob("*")) if (path / "lab.json").is_file()]
SOLUTIONS = [(directory, lab, board, filename) for directory, lab, _ in LABS for board, filename in lab["solutions"].items()]
MUTANTS = [(directory, lab, mutant) for directory, lab, _ in LABS for mutant in lab.get("mutants", [])]


@pytest.fixture(scope="module", autouse=True)
def compiler_available():
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("directory,lab,board,filename", SOLUTIONS,
                         ids=[f"{lab['id']}/{board}" for _, lab, board, _ in SOLUTIONS])
def test_every_lab_solution_full_score(directory, lab, board, filename):
    start = time.perf_counter()
    report = grader.grade_code((directory / filename).read_text(encoding="utf-8"), board=board, lab=lab["id"])
    elapsed = time.perf_counter() - start
    print(f"GRADE BENCH {lab['id']}/{board}: {elapsed:.3f}s score={report['score']}/{report['max_score']}")
    assert report["ok"] and report["score"] == report["max_score"], report
    assert all(test["failure"] is None for test in report["tests"])


@pytest.mark.parametrize("directory,lab,mutant", MUTANTS,
                         ids=[f"{lab['id']}/{m['file']}" for _, lab, m in MUTANTS])
def test_every_mutant_fails_required_tests(directory, lab, mutant):
    report = grader.grade_code((directory / mutant["file"]).read_text(encoding="utf-8"),
                              board=mutant["board"], lab=lab["id"])
    assert report["ok"], report
    failed = {test["name"] for test in report["tests"] if not test["passed"]}
    assert set(mutant["must_fail"]) <= failed, report
    if mutant["file"].endswith("hang.c"):
        assert report["score"] == 3
        assert all("treo" not in test["failure"]["message"] for test in report["tests"] if test["failure"])


@pytest.mark.parametrize("lab_id,filename", [
    ("lab02_button", "wrong/no_debounce.c"),
    ("lab03_adc_pwm", "wrong/wrong_scale.c"),
    ("lab04_uart_cmd", "wrong/naive_parser.c"),
    ("lab05_thermo_alarm", "solutions/generic.c"),
    ("lab05_thermo_alarm", "wrong/unsigned_temp.c"),
    ("lab05_thermo_alarm", "wrong/threshold_ge.c"),
    ("lab06_lcd_dht", "solutions/generic.c"),
    ("lab06_lcd_dht", "wrong/threshold_ge.c"),
    ("lab06_lcd_dht", "wrong/no_negative.c"),
])
def test_results_match_reference_per_test(lab_id, filename):
    source = LAB_DIR / lab_id / filename
    actual = grader.grade_code(source.read_text(encoding="utf-8"), board="generic", lab=lab_id)
    result = subprocess.run([sys.executable, str(ROOT / "c-runtime" / "tests" / "check_labs.py"),
                             "--grade", str(source), "--board", "generic", "--lab", lab_id],
                            capture_output=True, encoding="utf-8", errors="replace", timeout=90)
    assert result.returncode in (0, 1), result.stderr + result.stdout
    expected = json.loads(result.stdout)
    def signature(report):
        return report["score"], [(test["name"], test["passed"], test["failure"]["step"] if test["failure"] else None, test["t_end"])
                                 for test in report["tests"]]
    assert signature(actual) == signature(expected)
    print(f"REFERENCE MATCH {lab_id}/{filename}: {json.dumps(signature(actual), ensure_ascii=True)}")


def test_hang_return_missing_ready_and_old_clock_cleanup(tmp_path):
    script = tmp_path / "silent_firmware.py"
    script.write_text('import sys\nprint(\'{"type":"ready","ts":0,"clock":"virtual"}\',flush=True)\nfor line in sys.stdin: pass\n', encoding="utf-8")
    start = time.perf_counter()
    result = grader.run_test([sys.executable, "-u", str(script)], dict(os.environ),
                            {"name": "Watchdog", "steps": [{"wait": 1}]}, 0.2)
    assert not result["passed"] and "treo" in result["failure"]["message"]
    assert time.perf_counter() - start < 2.2
    sources = [
        ('#include "vhal.h"\nint main(void) {vhal_init();return 7;}', "thoát"),
        ('int main(void) {for(;;){}}', "ready"),
        ('int main(void) {fprintf(stdout,"{\\\"type\\\":\\\"ready\\\",\\\"ts\\\":0}\\n");fflush(stdout);for(;;){}}', "đồng hồ ảo"),
    ]
    test = {"name": "Lỗi chạy", "steps": [{"wait": 1}]}
    for code, message in sources:
        program = compile_code(code)
        try:
            start = time.perf_counter()
            result = grader.run_test(program.executable, program.env, test, 0.2)
            elapsed = time.perf_counter() - start
            assert not result["passed"] and message in result["failure"]["message"], result
            assert elapsed < (grader.READY_TIMEOUT_S if message == "ready" else 0.2) + 2
            print(f"RUNTIME ERROR {ascii(message)}: {elapsed:.3f}s {ascii(result['failure']['message'])}")
        finally:
            program.cleanup()


def test_parallel_tests_preserve_order_and_match_sequential():
    directory, lab, scenario = grader.load_lab("lab02_button")
    code = (directory / lab["solutions"]["generic"]).read_text(encoding="utf-8")
    scenario = copy.deepcopy(scenario)
    scenario["tests"] = scenario["tests"][:3]
    sequential = grader.grade_code(code, scenario=scenario, jobs=1)
    parallel = grader.grade_code(code, scenario=scenario, jobs=3)
    assert parallel["tests"] == sequential["tests"]


def test_build_failure_report_schema():
    report = grader.grade_code("int main(void) { invalid C syntax }", lab="lab01_blink")
    assert report["ok"] is False
    assert report["score"] == 0 and report["max_score"] == 10 and report["tests"] == []
    assert "firmware.c:" in report["error"]


def test_cli_multiple_reports_and_exit_codes(tmp_path):
    directory, lab, _ = grader.load_lab("lab02_button")
    valid = directory / lab["solutions"]["generic"]
    wrong = directory / "wrong" / "no_debounce.c"
    output = tmp_path / "report.json"
    def run(*args):
        return subprocess.run([sys.executable, "-m", "bridge.grade", *map(str, args)], cwd=ROOT,
                              capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    result = run(valid, "--lab", "lab02_button", "--jobs", 2, "--json", output)
    assert result.returncode == 0, result.stderr + result.stdout
    assert isinstance(json.loads(output.read_text(encoding="utf-8")), dict)
    result = run(valid, wrong, "--lab", "lab02_button", "--json", output)
    assert result.returncode == 1, result.stderr + result.stdout
    reports = json.loads(output.read_text(encoding="utf-8"))
    assert len(reports) == 2 and reports[0]["score"] == 10 and reports[1]["score"] == 8
    assert "điểm" in result.stdout and "Chống dội" in result.stdout
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps({"version": 1, "tests": [{"name": "Đúng", "steps": [{"wait": 1}]}]}), encoding="utf-8")
    result = run(valid, "--scenario", scenario, "--json", output)
    assert result.returncode == 0, result.stderr + result.stdout
    assert json.loads(output.read_text(encoding="utf-8"))["lab"] is None
    scenario.write_text('{"version":2}', encoding="utf-8")
    assert run(valid, "--scenario", scenario).returncode == 2
    assert run(valid, "--lab", "lab02_button", "--jobs", 0).returncode == 2
