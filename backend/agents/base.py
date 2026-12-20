"""Shared agent plumbing: event emitter type, tool dispatch, self-correcting executor."""
from __future__ import annotations

from contextvars import ContextVar
from typing import Any, Awaitable, Callable

import tools
from llm_providers import LLMSettings, Message, complete, extract_json

Emit = Callable[[dict], Awaitable[None]]
MAX_RETRIES_PER_TURN = 2  # shared by ALL steps in a turn so a broken bpy script can't drain daily quota
_retries_left: ContextVar[list[int]] = ContextVar("retries_left")


def start_turn() -> None:
    """Reset the per-turn retry budget (call at the start of each turn, inside the turn's task)."""
    _retries_left.set([MAX_RETRIES_PER_TURN])


def _take_retry() -> bool:
    budget = _retries_left.get(None)
    if budget is None:
        budget = [MAX_RETRIES_PER_TURN]
        _retries_left.set(budget)
    if budget[0] <= 0:
        return False
    budget[0] -= 1
    return True

TOOL_DOC = """Tools you may call (each step is {"tool": ..., "args": {...}, "note": "why"}):
- apply_anime_style: args {"helper": <name>, "params": {...}} with helper in
    setup_anime_scene(fps, resolution[w,h]) | apply_cel_shader(obj_name, base_color[rgba], shadow_color[rgba], rim_strength)
    | add_line_art(target_obj_name, thickness, color) | set_stepped_on_twos(obj_name, step)
    | setup_anime_camera(style in dutch_angle|dolly_zoom|whip_pan|push_in, start_frame, end_frame, target_obj_name)
    | add_dramatic_lighting(preset in shonen_rim|sunset_golden|cyber_night|ghibli_day)
- execute_bpy: args {"code": "<python using bpy; anime_lib pre-imported>"}. Put cameras/lights/VFX in collections
  Sakuga_Cameras / Sakuga_Lights / Sakuga_VFX. Keep code short and idempotent-ish.
Reply with ONLY JSON: {"steps": [...]}."""


async def dispatch(tool: str, args: dict[str, Any]) -> dict:
    if tool == "apply_anime_style":
        return await tools.apply_anime_style(args)
    if tool == "execute_bpy":
        return await tools.execute_bpy(args.get("code", ""))
    if tool == "capture_frames":
        return await tools.capture_frames(args.get("frames", [1]))
    if tool == "inspect_scene":
        return await tools.inspect_scene()
    return {"ok": False, "error": {"message": f"Unknown tool '{tool}'", "hint": "Use apply_anime_style or execute_bpy."}}


async def plan_steps(settings: LLMSettings, system: str, user: str) -> list[dict]:
    raw = await complete(settings, [Message("system", system + "\n\n" + TOOL_DOC), Message("user", user)])
    data = extract_json(raw)
    steps = data.get("steps", data) if isinstance(data, dict) else data
    return [s for s in steps if isinstance(s, dict) and "tool" in s]


async def run_steps(agent: str, steps: list[dict], settings: LLMSettings, emit: Emit) -> list[dict]:
    """Execute steps sequentially; on failure ask the LLM to fix the step (max 3 retries)."""
    results = []
    for i, step in enumerate(steps):
        tool, args = step["tool"], step.get("args", {})
        attempt = 0
        while True:
            await emit({"type": "tool_call", "agent": agent, "tool": tool, "args": args,
                        "code": args.get("code") if tool == "execute_bpy" else None,
                        "note": step.get("note", ""), "attempt": attempt, "index": i})
            res = await dispatch(tool, args)
            await emit({"type": "tool_result", "agent": agent, "tool": tool, "ok": res["ok"],
                        "mock": bool(res.get("mock")), "data": _slim(res.get("data")),
                        "error": res.get("error"), "stdout": (res.get("data") or {}).get("stdout") if isinstance(res.get("data"), dict) else res.get("stdout")})
            if res["ok"]:
                results.append(res)
                break
            if not _take_retry():
                await emit({"type": "log", "agent": agent, "level": "error",
                            "text": f"Giving up on step {i + 1}: per-turn retry budget "
                                    f"({MAX_RETRIES_PER_TURN}) is used up to protect your daily LLM quota."})
                results.append(res)
                break
            attempt += 1
            await emit({"type": "log", "agent": agent, "level": "warn",
                        "text": f"Step failed, self-correcting (retry {attempt} this turn, max {MAX_RETRIES_PER_TURN})…"})
            try:
                raw = await complete(settings, [
                    Message("system", "You fix failing Blender tool calls. " + TOOL_DOC.split("Reply with")[0]
                            + 'Reply with ONLY JSON: {"tool": ..., "args": {...}}.'),
                    Message("user", f"Failed call: {tool} {args}\nError: {res['error']}\n"
                                    f"Traceback:\n{res['error'].get('traceback')}\nReturn the corrected call.")])
                fixed = extract_json(raw)
                tool, args = fixed.get("tool", tool), fixed.get("args", args)
            except Exception as e:  # noqa: BLE001
                await emit({"type": "log", "agent": agent, "level": "error", "text": f"Auto-fix failed: {e}"})
                results.append(res)
                break
    return results


def _slim(data: Any) -> Any:
    """Strip huge base64 blobs from events."""
    if isinstance(data, dict):
        return {k: ("<images>" if k == "images" else _slim(v)) for k, v in data.items()}
    return data
