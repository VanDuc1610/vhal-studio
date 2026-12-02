"""Manual runtime protocol probe, without bridge runner/grader/process guards.

python -m bridge.tests.probe_renode_protocol --repeat 3 --until 4500
Not collected by pytest. Useful for reporting a runtime monitor disconnect.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import queue
import subprocess
import threading
import time

from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend


def probe(program, until, *, guarded=False):
    env = dict(program.env, VHAL_CLOCK="virtual")
    env.pop("VHAL_RENODE_POOL", None)
    from bridge.process_control import ProcessTree, spawn_options, stop_sync
    tree = ProcessTree() if guarded else None
    process = subprocess.Popen(program.command, stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                               **(spawn_options() if guarded else {}))
    if tree:
        tree.attach(process.pid)
    events, errors = queue.Queue(), []
    def output():
        for line in process.stdout:
            events.put(json.loads(line))
        events.put(None)
    def error():
        for line in process.stderr:
            errors.append(line.decode("utf-8", "replace").rstrip())
    readers = [threading.Thread(target=output, daemon=True), threading.Thread(target=error, daemon=True)]
    for reader in readers:
        reader.start()
    def send(event):
        process.stdin.write((json.dumps(event) + "\n").encode("utf-8"))
        process.stdin.flush()
    last = 0
    started = time.monotonic()
    passed = False
    try:
        ready = events.get(timeout=60)
        if not ready or ready.get("type") != "ready":
            raise RuntimeError(f"Expected ready, received {ready}")
        send({"type": "sync"})
        for target in range(1, until + 1):
            send({"type": "run", "until": target})
            while True:
                event = events.get(timeout=60)
                if event is None:
                    raise RuntimeError("runner stdout EOF")
                if event.get("type") == "time":
                    last = event["t"]
                    break
        passed = True
    except (OSError, RuntimeError, queue.Empty) as exc:
        print(f"PROBE failure: {exc}; t={last}", flush=True)
    finally:
        if tree:
            stop_sync(process, tree)
        else:
            process.stdin.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=10)
                else:
                    process.kill()
                process.wait(timeout=10)
        for reader in readers:
            reader.join(timeout=2)
        process.stdout.close()
        process.stderr.close()
    print(json.dumps(dict(passed=passed, guarded=guarded, t=last, exit_code=process.returncode,
                          seconds=round(time.monotonic()-started, 3), stderr=errors[-30:])), flush=True)
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--until", type=int, default=4500)
    parser.add_argument("--guarded", action="store_true", help="Compare with bridge process guard; default has no guard")
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    code = (ROOT / "c-runtime/labs/lab05_thermo_alarm/solutions/nucleo.c").read_text(encoding="utf-8")
    program = EmulatorBackend().build(code, board="nucleo_f446re")
    try:
        with ThreadPoolExecutor(max_workers=args.jobs) as workers:
            results = list(workers.map(lambda _: probe(program, args.until, guarded=args.guarded), range(args.repeat)))
    finally:
        program.cleanup()
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
