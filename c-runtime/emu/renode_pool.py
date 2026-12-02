"""Pool Renode hâm nóng sẵn: cắt thời gian khởi động firmware STM32 thật từ ~17 s xuống ~1 s.

    python c-runtime/emu/renode_pool.py [--port 0] [--size 1] [--boards nucleo_f446re,nucleo_f411re,nucleo_l476rg]
    -> in "VHAL_RENODE_POOL <port>" khi đã lắng nghe; bridge đặt VHAL_RENODE_POOL=<port> cho runner.

Mỗi board giữ `size` tiến trình Renode đã: biên dịch vhal_i2c.cs, tạo máy, nạp platform, đặt MIPS,
nạp vhal_renode.py (phần chậm, không phụ thuộc firmware). Giao thức TCP một dòng:
    GET <board>   ->  "OK <monitor_port> <pid> <workdir>"  (runner sở hữu instance, tự kill khi xong)
                  ->  "WARMING"                             (đang hâm nóng dở. Run tương tác hỏi lại mỗi
                                                               ~0,3 s: xong sớm hơn khởi động lạnh, không tranh CPU.
                                                               Chấm bài (song song) coi như NONE.)
                  ->  "NONE"                                (không có gì đang hâm -> runner khởi động lạnh)
Pool tự hâm nóng instance thay thế ngay sau khi giao. Thoát (stdin đóng / Ctrl+C) -> kill các instance chưa giao.
"""
import argparse
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import renode_runner as rr  # noqa: E402


_LIVE = set()               # Renode đang sống mà chưa giao cho runner (kể cả đang hâm nóng dở)
_LIVE_LOCK = threading.Lock()


class Warm:
    def __init__(self, board):
        self.board = board
        self.work = Path(tempfile.mkdtemp(prefix="vhal-renode-pool-"))
        rr.stage_files(board, self.work)
        self.proc, self.port = rr.launch_renode(self.work)
        with _LIVE_LOCK:
            _LIVE.add(self)
        try:
            mon = rr.Monitor(self.port)
            rr.prepare(mon, board, self.work)
        except Exception:
            self.kill()
            raise
        mon.s.close()                    # runner nối lại cổng monitor (Renode nhận kết nối mới)

    def kill(self):
        with _LIVE_LOCK:
            _LIVE.discard(self)
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.work, ignore_errors=True)


class Pool:
    def __init__(self, boards, size):
        self.size = size
        self.ready = {b: [] for b in boards}
        self.warming = {b: 0 for b in boards}     # số instance đang hâm nóng dở
        self.lock = threading.Lock()
        self.stop = False
        for b in boards:
            for _ in range(size):
                self.spawn_fill(b)

    def spawn_fill(self, board):
        with self.lock:
            self.warming[board] += 1
        threading.Thread(target=self.fill, args=(board,), daemon=True).start()

    def fill(self, board):
        try:
            for attempt in range(3):
                if self.stop:
                    return
                try:
                    w = Warm(board)
                except Exception as e:  # Renode lỗi khởi động: thử lại vài lần
                    if self.stop:       # shutdown kill instance đang hâm dở -> không phải lỗi
                        return
                    print(f"[pool] {board}: {e}", file=sys.stderr, flush=True)
                    time.sleep(2)
                    continue
                with self.lock:
                    if not self.stop:
                        self.ready[board].append(w)
                        return
                w.kill()
                return
        finally:
            with self.lock:
                self.warming[board] -= 1

    def take(self, board):
        """Instance sẵn sàng; "WARMING" nếu đang có cái hâm dở; None nếu không có gì."""
        with self.lock:
            lst = self.ready.get(board)
            if lst is None:
                return None
            w = lst.pop(0) if lst else None
            warming = self.warming[board]
        if not w:
            return "WARMING" if warming else None
        with _LIVE_LOCK:
            _LIVE.discard(w)        # từ đây runner sở hữu
        self.spawn_fill(board)
        return w

    def shutdown(self):
        with self.lock:
            self.stop = True
            items = [w for lst in self.ready.values() for w in lst]
            for lst in self.ready.values():
                lst.clear()
        with _LIVE_LOCK:
            items = list(_LIVE)     # gồm cả instance đang hâm nóng dở
        for w in items:
            w.kill()


def serve(pool, srv):
    while True:
        try:
            c, _ = srv.accept()
        except OSError:
            return
        with c:
            try:
                c.settimeout(2)
                line = c.makefile("r", encoding="utf-8").readline().split()
                w = pool.take(line[1]) if len(line) == 2 and line[0] == "GET" else None
                if w == "WARMING":
                    c.sendall(b"WARMING\n")
                elif w:
                    c.sendall(f"OK {w.port} {w.proc.pid} {w.work}\n".encode())
                else:
                    c.sendall(b"NONE\n")
            except OSError:
                pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--size", type=int, default=1)
    ap.add_argument("--boards", default="nucleo_f446re,nucleo_f411re,nucleo_l476rg")
    a = ap.parse_args()
    srv = socket.socket()
    srv.bind(("127.0.0.1", a.port))
    srv.listen(8)
    pool = Pool([b for b in a.boards.split(",") if b], a.size)
    print(f"VHAL_RENODE_POOL {srv.getsockname()[1]}", flush=True)
    threading.Thread(target=serve, args=(pool, srv), daemon=True).start()
    try:
        sys.stdin.read() if not os.environ.get("VHAL_POOL_NO_STDIN") else threading.Event().wait()
    except KeyboardInterrupt:
        pass
    finally:
        srv.close()
        pool.shutdown()


if __name__ == "__main__":
    main()
