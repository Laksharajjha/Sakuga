"""Director: turns a prompt into anime beats + a camera/lighting shot list."""
from __future__ import annotations

from llm_providers import LLMSettings, Message, complete, extract_json

SYSTEM = """You are the Director of an anime cut. Plan a short cut (default 24 frames at 24fps, animated 'on twos').
Reply with ONLY JSON:
{"title": str, "summary": str, "frame_start": int, "frame_end": int,
 "beats": [{"frame": int, "action": str}],
 "camera": {"style": "dutch_angle|dolly_zoom|whip_pan|push_in", "target": str|null},
 "lighting": "shonen_rim|sunset_golden|cyber_night|ghibli_day",
 "keyframes": [int], "on_twos": bool, "scene_notes": str, "motion_notes": str}
Use the provided scene summary; refer to real object names when they exist."""


async def plan(settings: LLMSettings, prompt: str, scene: dict, cut: dict | None) -> dict:
    ctx = f"Scene: {scene}\nCurrent cut: {cut}\nUser request: {prompt}"
    plan = extract_json(await complete(settings, [Message("system", SYSTEM), Message("user", ctx)]))
    if not isinstance(plan, dict):
        raise ValueError("Director returned a non-object plan.")
    plan.setdefault("frame_start", (cut or {}).get("start", 1))
    plan.setdefault("frame_end", (cut or {}).get("end", 24))
    plan.setdefault("keyframes", [plan["frame_start"], plan["frame_end"]])
    return plan
