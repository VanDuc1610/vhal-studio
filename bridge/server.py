"""Run from the repository root: python -m uvicorn bridge.server:app."""

import asyncio
import anyio
import mimetypes
import re
from copy import deepcopy
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field, model_validator

from .projects import analyze as analyze_project, prepare, parts as list_parts, check_wiring
from .projects import select_node, normalized_files, system as project_system
from .projects import electrical, feasibility, feasibility_markdown, runtime
from .projects import code_pins, pin_defines, UnknownProjectNode
from .power import PowerTracker
from .configuration import ConfigTracker
from .projects import config_report, config_codegen, pin_choices, clock_tree
from .links import LinkRouter, signal_pins, EMULATOR_LINK_ERROR
from .radio import RadioRouter, EMULATOR_RADIO_ERROR
from .network import NetworkRouter
from .clients import Client
from .boards import get_board, list_examples, load_manifest
from .compiler import ROOT, CompilationError, compile_code
from .runner import I2C_SENSOR_FIELDS, Runner, parse_object, validate_input
from .grade import ScenarioError, grade_code, list_labs, load_lab
from .emulator import EmulatorBackend, EngineError, RenodePool
from .grading_control import GradeControl, GradeCancelled, CANCELLED
from .avr import Checks, UartActivity


def require_board(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Dự án chưa có board; hãy chọn board trước khi tiếp tục")
    return value


BoardId = Annotated[str, BeforeValidator(require_board)]


class RunRequest(BaseModel):
    node: str = "main"
    code: str | None = Field(default=None, min_length=1)
    files: list[dict[str, str]] | None = None
    board: BoardId = "generic"
    engine: str = "native"

    @model_validator(mode="after")
    def has_source(self):
        if self.code is None and self.files is None:
            raise ValueError("Cần code hoặc files")
        return self


class GradeRequest(BaseModel):
    node: str = "main"
    code: str | None = Field(default=None, min_length=1)
    files: list[dict[str, str]] | None = None
    board: BoardId
    lab: str
    engine: str = "native"
    grade_id: object = None


class CancelRequest(BaseModel):
    grade_id: object = None


def valid_grade_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value) is not None


class GradeTicket:
    def __init__(self, control):
        self.control = control
        self.cancelled = asyncio.Event()
        self.done = asyncio.Event()


def create_app(root: Path = ROOT, compiler=compile_code, *, emulator_backend=None, warm_pool=True) -> FastAPI:
    # Windows registry entries may override Python's default for ES modules.
    mimetypes.add_type("text/javascript", ".js")
    root = Path(root)
    clients: set[Client] = set()
    operation_lock = asyncio.Lock()
    grading_slots = asyncio.Semaphore(2)
    active_grades: set[asyncio.Task] = set()
    grade_tickets = {}
    all_tickets = set()
    artifacts = {}
    run_revisions = {}
    backend = emulator_backend or EmulatorBackend(root)
    pool = RenodePool(backend)

    async def broadcast(event: dict) -> None:
        for client in tuple(clients):
            client.enqueue(event)

    checks = Checks(broadcast)
    uart_activity = UartActivity(broadcast)

    runners = {}
    power = PowerTracker(broadcast)
    configuration = ConfigTracker(broadcast)
    project_identity = None
    emulator_grades = {}
    emulator_conflict = "Hiện chỉ một board chạy Firmware thật cùng lúc; board khác hãy dùng Mô phỏng nhanh"

    async def send_link(node, event):
        item = runners.get(node)
        sent = await item.send_link(event) if item is not None else False
        if sent and event.get('type') == 'link_rx' and event.get('port') == 'UART0' and event.get('hex'):
            await uart_activity.emit(node, 'rx')
        return sent

    router = LinkRouter(send_link, broadcast)
    radio = RadioRouter(send_link, broadcast, router.buses)
    network = NetworkRouter(send_link, broadcast)

    async def uses_radio(request, sysinfo):
        if sysinfo is None:
            try:
                files = request.files
                if files is None:
                    files = await asyncio.to_thread(runtime().files_from_code, request.board, request.code)
                sysinfo = await asyncio.to_thread(project_system, files)
            except (ValueError, OSError):
                # The normal backend/prepare path owns invalid board/source
                # errors; this preflight only adds the radio-specific 409.
                return False
        return any(n.get('id') == request.node and (n.get('radio') is True or n.get('wifi') is True)
                   for n in sysinfo.get('nodes', []))

    def get_runner(node):
        if node not in runners:
            async def node_broadcast(event):
                if event.get('type') in ('radio_status', 'net_status', 'mqtt_log', 'mqtt_publish', 'config_status', 'avr_check', 'uart_activity'):
                    return  # Only the bridge may create this event.
                if (event.get('type') == 'uart_tx' and isinstance(event.get('text'), str)
                        and event.get('text') and not event.get('raw')
                        and event.get('port', 'UART0') == 'UART0'):
                    await uart_activity.emit(node, 'tx')
                if not runners[node]._emulator:
                    configuration.receive(node, event)
                if not runners[node]._emulator or event.get('type') == 'status':
                    await radio.handle(node, event)
                    await network.handle(node, event)
                if event.get('type') == 'wifi_cfg' or event.get('type') == 'wifi_state' or str(event.get('type', '')).startswith('net_'):
                    return
                if event.get('type') in ('espnow_cfg', 'espnow_tx', 'espnow_rx', 'espnow_sent'):
                    return
                if event.get('type') == 'power':
                    if not runners[node]._emulator:
                        power.receive(node, event)
                    return
                if event.get('type') == 'power_status':
                    return  # Only the bridge may create this event.
                if event.get('type') == 'status' and event.get('state') in ('stopped', 'error'):
                    power.stop(node)
                    configuration.stop(node)
                if not runners[node]._emulator or event.get("type") == "status":
                    await router.handle(node, event)
                await broadcast(dict(event, node=node))
            runners[node] = Runner(node_broadcast, node=node)
            runners[node].link_inputs = lambda: router.startup_inputs(node)
        return runners[node]

    runner = get_runner("main")  # Compatibility for existing integrations.

    def cleanup(node):
        artifact = artifacts.pop(node, None)
        if artifact is not None:
            artifact.cleanup()

    def emulator_busy(node):
        return any(owner != node for owner in emulator_grades.values()) or any(
            key != node and item._emulator and item.process is not None
            and item.process.returncode is None for key, item in runners.items())

    async def project_signature(files, sysinfo):
        # Source changes identify a new project revision; visual/wiring edits
        # keep cache and continue through Runner.configure_inputs at Run.
        identity = tuple((n["id"], n["dir"]) for n in sysinfo["nodes"]) if sysinfo else (("main", ""),)
        if not 1 <= len(identity) <= 4:
            raise ValueError("Dự án phải có 1–4 node")
        raw = await asyncio.to_thread(normalized_files, files) if files else {}
        return (identity, tuple(sorted((p, c) for p, c in raw.items()
                if not p.endswith(("scene.json", "system.json", "vhal.json", ".md")))))

    async def sync_nodes(files, sysinfo):
        nonlocal project_identity
        signature = await project_signature(files, sysinfo)
        identity = signature[0]
        previous = dict(project_identity[0]) if project_identity else {"main": ""}
        current = dict(identity)
        old_paths = set(project_identity[1]) if project_identity else set()
        new_paths = set(signature[1])
        for key, item in tuple(runners.items()):
            directory = previous.get(key, "")
            prefix = directory + "/" if directory else ""
            others = tuple(d + "/" for k, d in (previous | current).items() if k != key and d)
            def owned(paths):
                return {(p, c) for p, c in paths if p.startswith(prefix) and (prefix or not p.startswith(others))}
            changed_project = project_identity is not None and owned(old_paths) != owned(new_paths)
            changed_node = key not in current or previous.get(key) != current[key]
            if changed_project or changed_node:
                checks.invalidate(key)
                pending = run_revisions.get(key)
                # Stop the old runner, but keep preparations for this same
                # project revision (parallel Run All requests for other nodes).
                if changed_node or (pending is not None and pending[1] != signature):
                    run_revisions.pop(key, None)
                await item.stop()
                cleanup(key)
                await router.begin(key, forget=True)
                radio.begin(key, forget=True)
                await network.begin(key, forget=True)
                configuration.forget(key)
                del runners[key]
        project_identity = signature
        for node, _ in identity:
            get_runner(node)
        app.state.runner = runners.get("main", next(iter(runners.values())))
        await router.configure(sysinfo)
        radio.configure(sysinfo)
        network_info = sysinfo
        if network_info is None and files:
            network_info = await asyncio.to_thread(project_system, files)
        await network.configure(network_info)
        app.state.project_system_info = sysinfo or dict(ok=True, nodes=[], links=[], errors=[], warnings=[])
        app.state.project_files = files
        configuration.configure(files)

    @asynccontextmanager
    async def lifespan(app):
        try:
            if warm_pool:
                await pool.start()
            yield
        finally:
            await checks.close()
            for ticket in tuple(all_tickets):
                ticket.cancelled.set()
                await asyncio.to_thread(ticket.control.cancel)
            if all_tickets:
                await asyncio.gather(*(t.done.wait() for t in tuple(all_tickets)))
            async with operation_lock:
                for node, item in runners.items():
                    await item.stop()
                    cleanup(node)
            # to_thread workers own independent firmware processes. Drain them
            # before closing their pool even if HTTP handlers were cancelled.
            if active_grades:
                await asyncio.gather(*tuple(active_grades), return_exceptions=True)
            await radio.close()
            await network.close()
            await router.close()
            await power.close()
            await configuration.close()
            await pool.close()
            await asyncio.gather(*(client.close(1001) for client in tuple(clients)))

    app = FastAPI(title="Virtual Peripheral Sandbox", lifespan=lifespan)
    app.state.runner = runner
    app.state.runners = runners
    app.state.link_router = router
    app.state.radio_router = radio
    app.state.network_router = network
    app.state.project_system_info = dict(ok=True, nodes=[], links=[], errors=[], warnings=[])
    app.state.emulator_pool = pool
    app.state.power = power
    app.state.configuration = configuration
    app.state.project_files = None
    app.state.avr_checks = checks

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        if request.url.path.startswith(("/api/project/config", "/api/project/pin_choices", "/api/project/clock_tree")):
            return JSONResponse({"ok": False, "error": "Dữ liệu cấu hình không hợp lệ; hãy kiểm tra JSON và các trường đầu vào"}, status_code=422)
        if any("node" in error["loc"] for error in exc.errors()):
            return JSONResponse({"ok": False, "error": "node phải là chuỗi hợp lệ"}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    @app.middleware("http")
    async def limit_body(request, call_next):
        from fastapi.responses import JSONResponse
        if request.method == "POST":
            size, chunks = 0, []
            async for chunk in request.stream():
                size += len(chunk)
                if size > 6 * 1024 * 1024:
                    return JSONResponse({"ok": False, "error": "Request vượt quá 6 MB"}, status_code=413)
                chunks.append(chunk)
            request._body = b"".join(chunks)
        return await call_next(request)

    @app.post("/api/project/feasibility")
    async def feasibility_endpoint(payload: dict, format: str | None = None):
        try:
            report = await asyncio.to_thread(feasibility, payload.get('files'), power.measured())
            if format == 'md':
                markdown = await asyncio.to_thread(feasibility_markdown, report)
                return Response(markdown, media_type='text/markdown', headers={
                    'Content-Disposition': 'attachment; filename="bao_cao_kha_thi.md"'})
            return report
        except ValueError as exc:
            return JSONResponse({'ok': False, 'error': str(exc)}, status_code=400)

    async def config_call(function, *args):
        try:
            return await asyncio.to_thread(function, *args)
        except UnknownProjectNode as exc:
            return JSONResponse({'ok': False, 'error': str(exc)}, status_code=404)
        except (ValueError, TypeError, KeyError) as exc:
            return JSONResponse({'ok': False, 'error': 'Cấu hình không hợp lệ: ' + str(exc)}, status_code=400)
        except AttributeError:
            return JSONResponse({'ok': False, 'error': 'Runtime H2 chưa có chức năng cấu hình này'}, status_code=503)

    @app.post("/api/project/config")
    async def config_endpoint(payload: dict):
        return await config_call(config_report, payload.get('files'), configuration.measured(), payload.get('node'))

    @app.get("/api/project/config")
    async def current_config_endpoint(node: str | None = None):
        return await config_call(config_report, app.state.project_files, configuration.measured(), node)

    @app.post("/api/project/config/codegen")
    async def config_codegen_endpoint(payload: dict):
        return await config_call(config_codegen, payload.get('files'), payload.get('node'), payload.get('style'))

    @app.get("/api/project/pin_choices")
    async def pin_choices_endpoint(board: str | None = None):
        return await config_call(pin_choices, board)

    @app.post("/api/project/clock_tree")
    async def clock_tree_endpoint(payload: dict):
        return await config_call(clock_tree, payload.get('board'), payload.get('clock'))

    @app.get("/api/project/system")
    async def current_system_endpoint():
        info = app.state.project_system_info
        return {"ok": info["ok"], "system": info}

    @app.post("/api/project/system")
    async def system_endpoint(payload: dict):
        try:
            info = await asyncio.to_thread(project_system, payload.get("files"))
            result = {"ok": info["ok"], "system": info}
            if info['ok']:
                if payload.get('files') != app.state.project_files:
                    for key in tuple(checks.current):
                        checks.invalidate(key)
                app.state.project_system_info = info
                app.state.project_files = payload.get('files')
                configuration.configure(app.state.project_files)
            return result if info["ok"] else JSONResponse(result, status_code=400)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/project/analyze")
    async def project_analyze(payload: dict):
        try:
            if "board" in payload:
                require_board(payload["board"])
            files = payload.get("files")
            # Analysis defaults to the first node, which need not be named main.
            default_node = "main"
            if "node" not in payload:
                info = await asyncio.to_thread(project_system, files)
                if not info.get("errors") and info.get("nodes"):
                    default_node = info["nodes"][0]["id"]
            selected, sysinfo = await asyncio.to_thread(select_node, files, payload.get("node", default_node))
            if sysinfo:
                nodes = {}
                for node in sysinfo["nodes"]:
                    nfiles, _ = await asyncio.to_thread(select_node, files, node["id"])
                    nodes[node["id"]] = await asyncio.to_thread(analyze_project, nfiles,
                        payload.get("board") if payload.get("node") == node["id"] else None)
                result = dict(nodes[sysinfo["nodes"][0]["id"]], system=sysinfo, nodes=nodes)
                result["ok"] = sysinfo["ok"] and all(n["ok"] for n in nodes.values())
            else:
                result = await asyncio.to_thread(analyze_project, selected, payload.get("board"))
            if result["ok"]:
                async with operation_lock:
                    await sync_nodes(files, sysinfo)
                    for key, run in tuple(checks.current.items()):
                        view = result.get('nodes', {}).get(key, result)
                        node_files, _ = await asyncio.to_thread(select_node, files, key)
                        source = await asyncio.to_thread(normalized_files, node_files)
                        if view.get('analysis', {}).get('board') != run.board or source != run.files:
                            checks.invalidate(key)
            return result if result["ok"] else JSONResponse(result, status_code=400)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc), "analysis": None}, status_code=400)

    @app.post("/api/project/code_pins")
    async def code_pins_endpoint(payload: dict):
        try:
            return await asyncio.to_thread(code_pins, payload.get("files"), payload.get("node"))
        except UnknownProjectNode as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": "Không đọc được chân từ code: " + str(exc)}, status_code=400)

    @app.post("/api/project/pin_defines")
    async def pin_defines_endpoint(payload: dict):
        style = payload.get("style")
        if style is not None and style not in ("arduino", "idf", "hal", "pico_sdk"):
            return JSONResponse({"ok": False, "error": "style phải là arduino, idf, hal hoặc pico_sdk"}, status_code=422)
        try:
            return await asyncio.to_thread(pin_defines, payload.get("files"), payload.get("node"), style)
        except UnknownProjectNode as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=404)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": "Không tạo được khai báo chân: " + str(exc)}, status_code=400)

    @app.get("/api/labs")
    async def labs():
        return await asyncio.to_thread(list_labs, root=root)

    @app.get("/api/parts")
    async def parts():
        return await asyncio.to_thread(list_parts)

    @app.post("/api/wiring/check")
    async def wiring_check(payload: dict):
        try:
            await asyncio.to_thread(select_node, payload.get("files"), payload.get("node", "main"))
            require_board(payload.get("board"))
            return await asyncio.to_thread(check_wiring, payload.get("board"), payload.get("wiring"))
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)

    @app.post("/api/grade")
    async def grade(request: GradeRequest):
        try:
            selected, sysinfo = await asyncio.to_thread(select_node, request.files, request.node)
            if request.engine == 'emulator' and await uses_radio(request, sysinfo):
                return JSONResponse({'ok': False, 'error': EMULATOR_RADIO_ERROR}, status_code=409)
            if request.engine == "emulator" and signal_pins(sysinfo, request.node):
                return JSONResponse({"ok": False, "error": EMULATOR_LINK_ERROR}, status_code=409)
            progress_node = {"node": request.node} if sysinfo or "node" in request.model_fields_set else {}
            request = request.model_copy(update={"files": selected})
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        grade_id = request.grade_id
        if grade_id is not None and not valid_grade_id(grade_id):
            return {"ok": False, "error": "grade_id phải gồm 1–64 ký tự A-Z, a-z, 0-9, _ hoặc -"}
        if grade_id is not None and grade_id in grade_tickets:
            return {"ok": False, "error": "grade_id đang được dùng"}
        loop = asyncio.get_running_loop()
        def progress(event):
            asyncio.run_coroutine_threadsafe(broadcast(dict(event, type="grade_progress", grade_id=grade_id, **progress_node)), loop).result()
        ticket = GradeTicket(GradeControl(progress if grade_id is not None else None))
        all_tickets.add(ticket)
        if grade_id is not None:
            grade_tickets[grade_id] = ticket
        acquired = False
        worker = None
        try:
            if request.engine == "emulator":
                async with operation_lock:
                    if emulator_busy(request.node):
                        return JSONResponse({"ok": False, "error": emulator_conflict}, status_code=409)
                    emulator_grades[ticket] = request.node
            backend.validate(request.board, request.engine, grading=True)
            if not grading_slots.locked():
                await grading_slots.acquire()
                acquired = True
            elif grade_id is not None:
                await broadcast({"type": "grade_progress", "grade_id": grade_id, "phase": "queued", **progress_node})
            acquire = asyncio.create_task(grading_slots.acquire()) if not acquired else None
            cancelled = asyncio.create_task(ticket.cancelled.wait())
            try:
                if acquire:
                    await asyncio.wait([acquire, cancelled], return_when=asyncio.FIRST_COMPLETED)
                if ticket.cancelled.is_set():
                    raise GradeCancelled()
                if acquire:
                    acquired = await acquire
            finally:
                if acquire and not acquired and acquire.done() and not acquire.cancelled() and acquire.exception() is None:
                    acquired = acquire.result()
                tasks = [t for t in (acquire, cancelled) if t is not None]
                for task in tasks:
                    if not task.done():
                        task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
            ticket.control.check()
            def prepare_grade():
                options = {}
                if request.files is None:
                    wiring = runtime().lab_wiring(load_lab(request.lab, root=root)[1], request.board)
                    if wiring is not None:
                        options["wiring"] = wiring
                plan = prepare(request.board, request.code, request.files, engine=request.engine, **options)
                for node in (sysinfo or {}).get("nodes", []):
                    if node["id"] == request.node:
                        plan["env"].update(node.get("env", {}))
                return plan
            planning = asyncio.create_task(asyncio.to_thread(prepare_grade))
            try:
                plan = await asyncio.shield(planning)
            except asyncio.CancelledError:
                await planning
                raise
            ticket.control.check()
            arguments = dict(board=request.board, lab=request.lab, root=root, plan=plan, control=ticket.control)
            if request.files is not None:
                arguments["files"] = request.files
            if request.engine == "emulator":
                arguments.update(engine=request.engine, emulator_backend=backend, pool_port=pool.port)
            worker = asyncio.create_task(asyncio.to_thread(grade_code, request.code, **arguments))
            active_grades.add(worker)
            worker.add_done_callback(active_grades.discard)
            result = await asyncio.shield(worker)
            ticket.control.check()
            return result
        except asyncio.CancelledError:
            with anyio.CancelScope(shield=True):
                ticket.cancelled.set()
                await asyncio.to_thread(ticket.control.cancel)
                if worker:
                    await worker
            raise
        except GradeCancelled:
            return dict(CANCELLED)
        except (ScenarioError, OSError, ValueError) as exc:
            if ticket.control.cancelled.is_set():
                return dict(CANCELLED)
            return {"ok": False, "error": str(exc)}
        finally:
            if acquired:
                grading_slots.release()
            emulator_grades.pop(ticket, None)
            all_tickets.discard(ticket)
            if grade_id is not None:
                grade_tickets.pop(grade_id, None)
            ticket.done.set()

    @app.post("/api/grade/cancel")
    async def cancel_grade(request: CancelRequest):
        if not valid_grade_id(request.grade_id):
            return {"ok": False, "error": "grade_id không hợp lệ"}
        ticket = grade_tickets.get(request.grade_id)
        if ticket:
            ticket.cancelled.set()
            await asyncio.to_thread(ticket.control.cancel)
            await ticket.done.wait()
        return {"ok": True}

    @app.get("/api/examples")
    async def examples():
        return list_examples(root)

    @app.get("/api/boards")
    async def boards():
        try:
            engines = await asyncio.to_thread(backend.engines)
            return [dict(board, emulator=engines.get(board["id"])) for board in load_manifest(root)["boards"]]
        except FileNotFoundError:
            return []

    @app.post("/api/run")
    async def run(request: RunRequest):
        try:
            selected, sysinfo = await asyncio.to_thread(select_node, request.files, request.node)
            signature = await project_signature(request.files, sysinfo)
            if request.engine == 'emulator' and await uses_radio(request, sysinfo):
                return JSONResponse({'ok': False, 'error': EMULATOR_RADIO_ERROR}, status_code=409)
        except ValueError as exc:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        if request.engine == "emulator" and signal_pins(sysinfo, request.node):
            return JSONResponse({"ok": False, "error": EMULATOR_LINK_ERROR}, status_code=409)
        original_files = request.files
        request = request.model_copy(update={"files": selected})
        check_run = None
        async with operation_lock:
            if request.engine == "emulator" and emulator_busy(request.node):
                return JSONResponse({"ok": False, "error": emulator_conflict}, status_code=409)
            revision = (object(), signature)
            run_revisions[request.node] = revision
            checks.invalidate(request.node)
        try:
            info = backend.validate(request.board, request.engine)
            plan = await asyncio.to_thread(prepare, request.board, request.code, request.files, engine=request.engine)
            plan = deepcopy(plan)
            profile = deepcopy(get_board(load_manifest(root), request.board))
            power_files = original_files if original_files is not None else await asyncio.to_thread(
                runtime().files_from_code, request.board, request.code)
            power_model = (sysinfo or {}).get('electrical')
            if power_model is None:
                power_model = await asyncio.to_thread(electrical, power_files)
            for node in (sysinfo or {}).get("nodes", []):
                if node["id"] == request.node:
                    plan["env"].update(node.get("env", {}))
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}
        async with operation_lock:
            if run_revisions.get(request.node) is not revision:
                return {"ok": False, "error": "Run đã được thay bằng yêu cầu mới"}
            if info and emulator_busy(request.node):
                return JSONResponse({"ok": False, "error": emulator_conflict}, status_code=409)
            await sync_nodes(original_files, sysinfo)
            if sysinfo is None and original_files is None:
                await network.configure(await asyncio.to_thread(project_system, power_files))
            if request.node not in runners:
                return JSONResponse({"ok": False, "error": "Tối đa 4 node"}, status_code=400)
            runner = runners[request.node]
            checks.invalidate(request.node)
            if profile.get('family') == 'avr':
                check_run = checks.start(request.node, request.board, plan['files'], profile)
            await runner.stop()
            configuration.begin(request.node, emulator=bool(info))
            router.buses.set_wiring(request.node, plan.get("wiring"))
            await router.begin(request.node)
            radio.begin(request.node)
            await network.begin(request.node)
            cleanup(request.node)
            await runner.set_status("compiling", f"Đang biên dịch firmware thật ({request.board})…" if info else "Compiling firmware.")
            # Shield the build so request cancellation cannot leak its temporary files.
            source_args = {"plan": plan}
            if request.files is not None:
                source_args["files"] = request.files
            if info:
                build = asyncio.create_task(asyncio.to_thread(backend.build, request.code, board=request.board, pool_port=pool.port, **source_args))
            else:
                build = asyncio.create_task(asyncio.to_thread(compiler, request.code, root=root, board=request.board, **source_args))
            try:
                try:
                    artifact = await asyncio.shield(build)
                    artifacts[request.node] = artifact
                except asyncio.CancelledError:
                    checks.invalidate(request.node, forget=False)
                    result = await build
                    result.cleanup()
                    await runner.set_status("stopped", "Build request cancelled.")
                    raise
                warning = getattr(artifact, "stderr", "").strip()
                message = (f"Đang khởi động {info['emulator']} ({request.board})…" if info else f"Firmware running ({request.board}).")
                message += "\n" + warning if warning else ""
                arguments = dict(env=getattr(artifact, "env", None), message=message)
                if info:
                    arguments["emulator"] = True
                if await runner.configure_inputs(request.board, plan.get("wiring")):
                    await broadcast(dict(type="input_state", node=request.node, **runner.input_state()))
                power.configure(power_model, (sysinfo or {}).get('links', []))
                power.begin(request.node, emulator=bool(info))
                app.state.project_files = power_files
                configuration.configure(power_files)
                await runner.start(artifact.command, **arguments)
                return dict(ok=True, message=message, **(check_run.response() if check_run else
                            dict(build_id=None, avr_check=None, avr_check_state='none')))
            except (CompilationError, OSError, NotImplementedError) as exc:
                cleanup(request.node)
                await runner.set_status("error", str(exc))
                return dict(ok=False, error=str(exc), diagnostics=getattr(exc, 'diagnostics', []),
                            **(check_run.response() if check_run else
                               dict(build_id=None, avr_check=None, avr_check_state='none')))

    @app.post("/api/stop")
    async def stop(payload: dict | None = None):
        node = (payload or {}).get("node")
        async with operation_lock:
            if payload is not None and "node" in payload:
                if not isinstance(node, str) or node not in runners:
                    return JSONResponse({"ok": False, "error": f"Node không tồn tại: {node}"}, status_code=400)
                selected = [node]
            else:
                selected = list(runners)
            for key in selected:
                run_revisions.pop(key, None)
                checks.invalidate(key, forget=False)
                await runners[key].stop()
                cleanup(key)
        return {"ok": True}

    @app.websocket("/ws")
    async def websocket(websocket: WebSocket):
        await websocket.accept()
        client = Client(websocket)
        # No await between the snapshot and subscription: subsequent updates
        # cannot race past this client's initial view of shared inputs.
        for node, runner in runners.items():
            client.enqueue(dict(runner.status(), node=node, input_state=runner.input_state()))
            if runner.ws2812 is not None:
                client.enqueue(dict(runner.ws2812, node=node))
            if runner.max7219 is not None:
                client.enqueue(dict(runner.max7219, node=node))
        for node, runner in runners.items():
            if runner.lcd is not None:
                client.enqueue(dict(runner.lcd, node=node))
            for event in runner.output_events():
                if event.get("type") not in ("ws2812", "max7219"):
                    client.enqueue(dict(event, node=node))
            if node in power.runs and power.runs[node]['active'] and power.runs[node]['seen']:
                client.enqueue(power.snapshot(node))
        if router.wires:
            client.enqueue(router.snapshot())
        for snap in (radio.snapshot(), network.snapshot()):
            if snap['nodes']:  # như link_status: không có node thì không gửi
                client.enqueue(snap)
        for snap in configuration.snapshots():
            client.enqueue(snap)
        for snap in checks.snapshots():
            client.enqueue(snap)
        clients.add(client)
        writer = asyncio.create_task(client.run())
        writer.add_done_callback(lambda task: clients.discard(client))
        try:
            while True:
                message = await websocket.receive()
                if message["type"] == "websocket.disconnect":
                    break
                text = message.get("text")
                if text is None:
                    try:
                        text = message.get("bytes", b"").decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                event = parse_object(text)
                if event is not None and event.get('type') == 'mqtt_publish':
                    await network.ui_publish(event)
                    continue
                node = event.get("node", "main") if event is not None else None
                if isinstance(node, str) and node in runners:
                    runner = runners[node]
                    sent = await runner.send(event)
                    if sent and event.get('type') == 'uart_rx' and event.get('text'):
                        await uart_activity.emit(node, 'rx')
                    if event.get("type") in ("weight", "rtc", "joystick", "ds18b20", "mcp3008", *I2C_SENSOR_FIELDS) and validate_input(event, runner._input_wiring or {}) is not None:
                        await broadcast(dict(type="input_state", node=node, **runner.input_state()))
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            clients.discard(client)
            # Starlette cancels its AnyIO scope during disconnect/shutdown.
            # Finish cleanup even when that cancellation caused this finally.
            with anyio.CancelScope(shield=True):
                await client.close(1000)
                writer.cancel()
                await asyncio.gather(writer, return_exceptions=True)

    web = root / "web-ui"
    if web.is_dir():
        app.mount("/", StaticFiles(directory=str(web), html=True), name="web-ui")
    else:
        @app.get("/", response_class=HTMLResponse)
        async def missing_ui():
            return "<h1>Virtual Peripheral Sandbox</h1><p>web-ui/ is not installed. API and /ws are ready.</p>"

    return app


app = create_app()

