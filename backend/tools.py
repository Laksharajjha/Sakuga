"""Tool implementations shared by the MCP server and the in-process agents.

Every tool returns: {"ok": bool, "data"?: ..., "error"?: {"message", "traceback"?, "hint"}, "mock"?: bool}
When Blender is unreachable, tools fall back to a clearly-flagged mock mode.
"""
from __future__ import annotations

import base64
from typing import Any

from blender_client import BlenderUnavailable, client

HELPERS = ["setup_anime_scene", "apply_cel_shader", "add_line_art", "set_stepped_on_twos",
           "setup_anime_camera", "add_dramatic_lighting"]


def _err(message: str, traceback: str | None = None, hint: str | None = None, **extra) -> dict:
    return {"ok": False, "error": {"message": message, "traceback": traceback, "hint": hint}, **extra}


def _from_bridge(resp: dict) -> dict:
    if resp.get("ok"):
        return {"ok": True, "data": resp.get("data")}
    tb = resp.get("traceback")
    return _err(resp.get("error", "Unknown bridge error"), tb,
                "Read the traceback, fix the code, and retry." if tb else None,
                stdout=resp.get("stdout", ""), stderr=resp.get("stderr", ""))


async def _call(type_: str, mock: Any, **fields) -> dict:
    try:
        return _from_bridge(await client.request(type_, **fields))
    except BlenderUnavailable as e:
        return {"ok": True, "mock": True, "data": mock, "warning": str(e)}


def _placeholder(frame: int) -> dict:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360">'
           f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
           f'<stop offset="0" stop-color="#1b1b24"/><stop offset="1" stop-color="#0b0b0d"/></linearGradient></defs>'
           f'<rect width="640" height="360" fill="url(#g)"/>'
           f'<circle cx="{120 + frame * 12 % 400}" cy="190" r="46" fill="#F5C518" opacity=".85"/>'
           f'<text x="20" y="40" fill="#9CA3AF" font-family="monospace" font-size="22">MOCK  f{frame:03d}</text></svg>')
    return {"frame": frame, "mime": "image/svg+xml", "data": base64.b64encode(svg.encode()).decode()}


async def inspect_scene() -> dict:
    return await _call("inspect", {
        "scene": "Mock", "frame_start": 1, "frame_end": 24, "fps": 24, "objects": [],
        "cameras": [], "lights": [], "rigs": [], "collections": [], "keyframe_count": 0,
        "camera": None, "blender": "offline"})


async def apply_anime_style(params: dict) -> dict:
    helper = params.get("helper")
    if helper not in HELPERS:
        return _err(f"Unknown helper '{helper}'.", hint=f"Use one of: {HELPERS}")
    return await _call("style", {"helper": helper, "result": "mock"}, helper=helper,
                       params=params.get("params") or {})


async def execute_bpy(code: str) -> dict:
    return await _call("exec", {"stdout": "(mock) code not executed", "stderr": "", "traceback": None}, code=code)


async def capture_frames(frames: list[int]) -> dict:
    frames = [int(f) for f in frames][:12]
    return await _call("capture", {"images": [_placeholder(f) for f in frames]}, frames=frames)


async def revert_last_turn() -> dict:
    return await _call("undo", {"undone": False, "note": "mock: nothing to undo"})
