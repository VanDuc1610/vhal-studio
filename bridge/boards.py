"""Read board/build metadata from the runtime-owned manifest."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_manifest(root: Path = ROOT) -> dict:
    path = Path(root) / "c-runtime" / "boards" / "boards.json"
    return json.loads(path.read_text(encoding="utf-8"))


def get_board(manifest: dict, board_id: str) -> dict:
    for board in manifest["boards"]:
        if board["id"] == board_id:
            return board
    raise ValueError(f"Unknown board {board_id}")


def _example_files(directory: Path) -> list[dict]:
    from .projects import runtime
    project = runtime()
    return [{"path": item.relative_to(directory).as_posix(), "content": item.read_text(encoding="utf-8")}
            for item in sorted(directory.rglob("*"))
            if item.is_file() and not project.ignore_reason(
                # Older runtimes filter unknown JSON; preserve H2 metadata in
                # examples while runtime H2 normalization is developed.
                (item.relative_to(directory).parent / "vhal.json").as_posix()
                if item.name == "pinout.json" else item.relative_to(directory).as_posix())]


def list_examples(root: Path = ROOT) -> list[dict]:
    try:
        manifest = load_manifest(root)
    except FileNotFoundError:
        return []
    examples = []
    board_directories = {(Path(root) / "c-runtime" / b["examples_dir"]).resolve() for b in manifest["boards"]}
    for board in manifest["boards"]:
        directory = Path(root) / "c-runtime" / board["examples_dir"]
        for path in sorted(directory.glob("*")):
            if path.is_dir():
                if path.resolve() in board_directories:
                    continue
                files = _example_files(path)
                if files:
                    examples.append({"name": path.name + "/", "board": board["id"], "files": files})
            if path.is_file() and path.suffix.lower() in (".c", ".cpp", ".ino"):
                examples.append({"name": path.name, "board": board["id"], "code": path.read_text(encoding="utf-8")})
    for path in sorted((Path(root) / "c-runtime/examples_multi").glob("*/")):
        files = _example_files(path)
        if files:
            examples.append({"name": path.name + "/", "board": None, "multi": True, "files": files})
    return examples
