"""Sakuga bridge: 127.0.0.1 TCP/JSON server.

Protocol: newline-delimited JSON. Request  {"id": str, "type": str, ...}
                                  Response {"id": str, "ok": bool, ...}

THREAD SAFETY: the socket daemon thread NEVER touches bpy. It only parses
JSON and pushes work onto ``_queue``; ``_drain`` (a bpy.app.timers callback)
executes it on Blender's main thread.
"""
import contextlib
import io
import json
import queue
import socket
import threading
import traceback

import bpy

HOST_DEFAULT = "127.0.0.1"
PORT_DEFAULT = 9876
UNDO_MESSAGE = "Sakuga Turn"
MUTATING = {"exec", "style", "setup"}
MAX_LINE = 8 * 1024 * 1024

_queue: "queue.Queue[tuple]" = queue.Queue()
_server_sock = None
_thread = None
_stop = threading.Event()
_running = False
_bound = (HOST_DEFAULT, PORT_DEFAULT)


def is_running() -> bool:
    return _running


def bound_address():
    return _bound


# --------------------------------------------------------------------------
# Main-thread command handlers (bpy allowed here)
# --------------------------------------------------------------------------
def _h_ping(_msg):
    return {"pong": True, "blender": bpy.app.version_string}


def _h_inspect(_msg):
    scene = bpy.context.scene
    objs = []
    kf_total = 0
    for o in scene.objects:
        kfs = 0
        ad = o.animation_data
        if ad and ad.action:
            kfs = sum(len(fc.keyframe_points) for fc in ad.action.fcurves) if hasattr(ad.action, "fcurves") else 0
        kf_total += kfs
        objs.append({
            "name": o.name, "type": o.type,
            "location": [round(v, 4) for v in o.location],
            "collections": [c.name for c in o.users_collection],
            "keyframes": kfs,
            "parent": o.parent.name if o.parent else None,
        })
    return {
        "blender": bpy.app.version_string,
        "scene": scene.name,
        "frame_start": scene.frame_start, "frame_end": scene.frame_end,
        "frame_current": scene.frame_current,
        "fps": scene.render.fps,
        "resolution": [scene.render.resolution_x, scene.render.resolution_y],
        "engine": scene.render.engine,
        "camera": scene.camera.name if scene.camera else None,
        "objects": objs,
        "cameras": [o["name"] for o in objs if o["type"] == "CAMERA"],
        "lights": [o["name"] for o in objs if o["type"] == "LIGHT"],
        "rigs": [o["name"] for o in objs if o["type"] == "ARMATURE"],
        "collections": [c.name for c in bpy.data.collections],
        "keyframe_count": kf_total,
        "selected": [o.name for o in bpy.context.selected_objects],
    }


def _h_exec(msg):
    from . import anime_lib
    code = msg.get("code", "")
    out, err = io.StringIO(), io.StringIO()
    ns = {"bpy": bpy, "anime_lib": anime_lib, "__name__": "__sakuga__"}
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exec(compile(code, "<sakuga>", "exec"), ns)
        return {"stdout": out.getvalue(), "stderr": err.getvalue(), "traceback": None}
    except BaseException:  # noqa: BLE001 - report everything to the agent
        tb = traceback.format_exc()
        raise _ExecError(out.getvalue(), err.getvalue(), tb)


class _ExecError(Exception):
    def __init__(self, stdout, stderr, tb):
        super().__init__(tb)
        self.stdout, self.stderr, self.tb = stdout, stderr, tb


def _h_style(msg):
    from . import anime_lib
    helper = msg.get("helper", "")
    if helper not in anime_lib.PUBLIC_HELPERS:
        raise ValueError(f"Unknown helper '{helper}'. Available: {sorted(anime_lib.PUBLIC_HELPERS)}")
    fn = getattr(anime_lib, helper)
    result = fn(**(msg.get("params") or {}))
    return {"helper": helper, "result": result}


def _h_capture(msg):
    from . import viewport_capture
    frames = [int(f) for f in msg.get("frames", [])]
    return {"images": viewport_capture.capture_frames(
        frames, width=int(msg.get("width", 640)), height=int(msg.get("height", 360)))}


def _h_undo(_msg):
    bpy.ops.ed.undo()
    return {"undone": True}


HANDLERS = {
    "ping": _h_ping, "inspect": _h_inspect, "exec": _h_exec,
    "style": _h_style, "capture": _h_capture, "undo": _h_undo,
}


def _process(msg, slot):
    mtype = msg.get("type")
    resp = {"id": msg.get("id"), "ok": False}
    try:
        handler = HANDLERS.get(mtype)
        if handler is None:
            raise ValueError(f"Unknown command type '{mtype}'. Valid: {sorted(HANDLERS)}")
        if mtype in MUTATING:
            try:
                bpy.ops.ed.undo_push(message=UNDO_MESSAGE)
            except Exception:  # undo push can fail without a window context
                pass
        resp.update(ok=True, data=handler(msg))
    except _ExecError as e:
        resp.update(ok=False, error="Python execution failed", stdout=e.stdout,
                    stderr=e.stderr, traceback=e.tb)
    except BaseException:  # noqa: BLE001
        resp.update(ok=False, error=str(traceback.format_exc().strip().splitlines()[-1]),
                    traceback=traceback.format_exc())
    slot["resp"] = resp
    slot["event"].set()


def _drain():
    """bpy.app.timers callback: runs on the main thread."""
    for _ in range(16):
        try:
            msg, slot = _queue.get_nowait()
        except queue.Empty:
            break
        _process(msg, slot)
    return 0.05 if _running else None


# --------------------------------------------------------------------------
# Socket thread (NO bpy here)
# --------------------------------------------------------------------------
def _client_loop(conn):
    conn.settimeout(1.0)
    buf = b""
    with conn:
        while not _stop.is_set():
            try:
                chunk = conn.recv(65536)
            except socket.timeout:
                continue
            except OSError:
                return
            if not chunk:
                return
            buf += chunk
            if len(buf) > MAX_LINE:
                return
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError as e:
                    out = {"id": None, "ok": False, "error": f"Invalid JSON: {e}"}
                else:
                    slot = {"event": threading.Event(), "resp": None}
                    _queue.put((msg, slot))
                    if slot["event"].wait(120):
                        out = slot["resp"]
                    else:
                        out = {"id": msg.get("id"), "ok": False,
                               "error": "Timed out waiting for Blender main thread (is a modal operator open?)"}
                try:
                    conn.sendall((json.dumps(out) + "\n").encode())
                except OSError:
                    return


def _accept_loop(sock):
    while not _stop.is_set():
        try:
            conn, _addr = sock.accept()
        except socket.timeout:
            continue
        except OSError:
            return
        threading.Thread(target=_client_loop, args=(conn,), daemon=True).start()


def start(host: str = HOST_DEFAULT, port: int = PORT_DEFAULT):
    global _server_sock, _thread, _running, _bound
    if _running:
        return
    if host != "127.0.0.1":
        host = "127.0.0.1"  # safety: loopback only
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, int(port)))
    sock.listen(4)
    sock.settimeout(0.5)
    _stop.clear()
    _server_sock, _bound, _running = sock, (host, int(port)), True
    _thread = threading.Thread(target=_accept_loop, args=(sock,), daemon=True)
    _thread.start()
    if not bpy.app.timers.is_registered(_drain):
        bpy.app.timers.register(_drain, first_interval=0.05, persistent=True)


def stop():
    global _server_sock, _thread, _running
    _running = False
    _stop.set()
    if _server_sock:
        try:
            _server_sock.close()
        except OSError:
            pass
    _server_sock = None
    _thread = None
    if bpy.app.timers.is_registered(_drain):
        bpy.app.timers.unregister(_drain)
