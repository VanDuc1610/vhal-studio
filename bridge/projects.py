"""Thin access to runtime-owned project policy; no file/wiring rules here."""
import importlib.util
import inspect
from functools import lru_cache
from pathlib import Path
from .boards import ROOT


@lru_cache
def runtime():
    path = ROOT / "c-runtime/project/project.py"
    spec = importlib.util.spec_from_file_location("_bridge_project_policy", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def prepare(board, code=None, files=None, *, engine="native", wiring=None):
    project = runtime()
    if (code is None) == (files is None):
        raise project.ProjectError("Cần đúng một trong code hoặc files")
    if files is None:
        files = project.files_from_code(board, code, wiring) if wiring is not None else project.files_from_code(board, code)
    return project.plan(board, files, engine=engine)


def parts():
    return runtime().parts()


class UnknownProjectNode(ValueError):
    """A valid project does not contain the requested node (HTTP 404)."""


def _pin_project(files, node):
    raw = project_files(files)
    if node is not None and (not isinstance(node, str) or not node.strip()):
        raise ValueError("node phải là chuỗi không rỗng")
    info = system(raw)
    if info.get("errors"):
        raise ValueError("Dự án không hợp lệ: " + "; ".join(info["errors"]))
    nodes = [item["id"] for item in info.get("nodes", [])]
    if not nodes:
        raise ValueError("Dự án chưa có board; hãy chọn board trước khi tiếp tục")
    if node is None:
        node = nodes[0]
    if node not in nodes:
        raise UnknownProjectNode(f"Node không tồn tại trong dự án: {node}")
    # Runtime needs the complete project and node id to resolve board-local pins.
    return raw, node


def code_pins(files, node=None):
    raw, node = _pin_project(files, node)
    policy = runtime()
    if not hasattr(policy, "code_pins"):
        raise ValueError("Runtime U1 chưa có chức năng đọc chân từ code")
    return policy.code_pins(raw, node)


def pin_defines(files, node=None, style=None):
    raw, node = _pin_project(files, node)
    policy = runtime()
    if not hasattr(policy, "pin_defines"):
        raise ValueError("Runtime U1 chưa có chức năng tạo khai báo chân")
    return policy.pin_defines(raw, node, style=style)


def electrical(files):
    return runtime().electrical(project_files(files))


def feasibility(files, measured=None):
    return runtime().feasibility(project_files(files), measured)


def feasibility_markdown(report):
    return runtime().feasibility_markdown(report)


def config_report(files, measured=None, node=None):
    raw = project_files(files)
    if node is not None and (not isinstance(node, str) or not node.strip()):
        raise ValueError("node phải là chuỗi không rỗng")
    report = runtime().config_report(raw, measured)
    if node is None:
        return report
    for item in report.get("nodes", []):
        if item["id"] == node:
            return item
    raise UnknownProjectNode(f"Node không tồn tại trong dự án: {node}")


def config_codegen(files, node, style=None):
    if not isinstance(node, str) or not node.strip():
        raise ValueError("Cần node để sinh code cấu hình")
    if style is not None and style not in ("hal", "arduino", "idf", "pico_sdk"):
        raise ValueError("style phải là hal, arduino, idf hoặc pico_sdk")
    raw, node = _pin_project(files, node)
    return runtime().config_codegen(raw, node, style=style)


def pin_choices(board):
    _config_board(board)
    return runtime().pin_choices(board)


def _config_board(board):
    from .boards import get_board, load_manifest
    if not isinstance(board, str) or not board.strip():
        raise ValueError("board phải là chuỗi không rỗng")
    try:
        get_board(load_manifest(), board)
    except ValueError as exc:
        raise UnknownProjectNode(f"Board không tồn tại: {board}") from exc


def clock_tree(board, clock):
    _config_board(board)
    if not isinstance(clock, dict):
        raise ValueError("clock phải là object cấu hình đồng hồ")
    return runtime().clock_tree(board, clock)


def project_files(files):
    """Validate the transport envelope without duplicating runtime policy."""
    if not isinstance(files, (list, dict)):
        raise ValueError("files phải là danh sách file hoặc object")
    raw = runtime()._as_dict(files)
    if any(not isinstance(p, str) or not isinstance(c, str) for p, c in raw.items()):
        raise ValueError("Mỗi file phải có đường dẫn và nội dung là chuỗi")
    return raw


def normalized_files(files):
    return runtime().normalize(project_files(files))[0]


def system(files):
    files = project_files(files)
    policy = runtime()
    if hasattr(policy, "system"):
        try:
            return policy.system(files)
        except RecursionError as exc:
            raise ValueError("JSON dự án lồng quá sâu") from exc
    if "system.json" in files:
        raise ValueError("Runtime G1 chưa có project.system / project.node_files")
    info = policy.analyze(files)
    return {"ok": not info["errors"], "multi": False, "nodes": [dict(
        id="main", name="main", dir="", files=len(files), board=info["board"],
        kind=info.get("kind"), errors=info["errors"])], "links": [],
        "errors": [], "warnings": []}


def select_node(files, node="main"):
    if not isinstance(node, str) or not node:
        raise ValueError("node phải là chuỗi không rỗng")
    if files is None:
        if node != "main":
            raise ValueError(f"Node không tồn tại: {node}; dự án một board chỉ có main")
        return None, None
    raw = project_files(files)
    if "system.json" not in raw and "system.json" not in normalized_files(raw):
        if node != "main":
            raise ValueError(f"Node không tồn tại: {node}; dự án một board chỉ có main")
        return files, None
    info = system(raw)
    if info.get("errors"):
        raise ValueError("system.json: " + "; ".join(info["errors"]))
    if node not in {item["id"] for item in info["nodes"]}:
        raise ValueError(f"Node không tồn tại: {node}")
    if not hasattr(runtime(), "node_files"):
        raise ValueError("Runtime G1 chưa có project.node_files")
    selected = runtime().node_files(raw, node)
    return [{"path": path, "content": content} for path, content in selected.items()], info


def slot_limit(key):
    """Runtime owns the shared capacity of every electrical slot family."""
    policy = runtime()
    if key in policy.LIMITS:
        return policy.LIMITS[key]
    return next((p["max"] for p in policy.parts()["parts"] if p.get("key") == key), 0)


def check_wiring(board, wiring):
    # Validate the HTTP envelope only; all electrical policy stays in runtime.
    if not isinstance(board, str) or not board:
        raise ValueError("board phải là chuỗi không rỗng")
    if not isinstance(wiring, dict):
        raise ValueError("wiring phải là object")
    return runtime().check_wiring(board, wiring)


def analyze(files, board=None):
    project = runtime()
    supports_hint = 'board_hint' in inspect.signature(project.analyze).parameters
    info = project.analyze(files, board_hint=board) if supports_hint else project.analyze(files)
    try:
        if info["errors"]:
            raise project.ProjectError("\n".join(info["errors"]))
        selected = info["board"] if supports_hint else board or info["board"]
        if not selected:
            raise project.ProjectError("Không nhận diện được board; hãy chọn board")
        plan = project.plan(selected, files)
        return {"ok": True, "analysis": info, "plan": {key: value for key, value in plan.items()
                if key not in ('files', 'generated', 'env', 'include_dirs', 'defines')}}
    except project.ProjectError as exc:
        return {"ok": False, "error": str(exc), "analysis": info}
