"""Critic: reviews captured keyframes with a vision LLM and applies fixes."""
from __future__ import annotations

import json

import tools
from llm_providers import LLMSettings, Message, complete, extract_json

from .base import Emit, run_steps

SYSTEM = """You are the Critic of an anime cut. Inspect the frames (framing, silhouette readability, lighting contrast,
cel-shading look, line art). Reply with ONLY JSON:
{"approved": bool, "score": 0-10, "issues": [str], "fixes": [{"tool": "apply_anime_style|execute_bpy", "args": {...}, "note": str}]}
Propose at most 3 minimal fixes. Approve if the cut reads clearly."""


async def run(settings: LLMSettings, director_plan: dict, frames: list[int], emit: Emit) -> dict:
    cap = await tools.capture_frames(frames)
    images = (cap.get("data") or {}).get("images", []) if cap["ok"] else []
    await emit({"type": "frames", "images": images, "mock": bool(cap.get("mock"))})
    if not cap["ok"]:
        await emit({"type": "log", "agent": "critic", "level": "error",
                    "text": f"Capture failed: {cap['error']['message']}"})
        return {"approved": False, "issues": ["capture failed"]}
    if cap.get("mock"):
        await emit({"type": "log", "agent": "critic", "level": "info",
                    "text": "Mock mode: skipping vision review (Blender not connected)."})
        return {"approved": True, "issues": [], "mock": True}
    if settings.skip_critic:
        await emit({"type": "log", "agent": "critic", "level": "info",
                    "text": "Vision Critic skipped (opt-in; disable 'Skip Vision Critic' in Model settings to enable)."})
        return {"approved": True, "issues": [], "skipped": True}
    settings = settings.for_critic()  # Gemini -> dedicated vision model with its own tight quota
    vision = settings.vision
    msg = Message("user", f"Director plan: {json.dumps(director_plan)}\nFrames in order: {frames}"
                  + ("" if vision else "\n(Model has no vision; judge from the plan only.)"), images=images)
    review = extract_json(await complete(settings, [Message("system", SYSTEM), msg]))
    await emit({"type": "review", "approved": bool(review.get("approved")), "score": review.get("score"),
                "issues": review.get("issues", [])})
    fixes = [f for f in review.get("fixes", []) if isinstance(f, dict) and "tool" in f]
    if not review.get("approved") and fixes:
        await run_steps("critic", fixes[:3], settings, emit)
        cap = await tools.capture_frames(frames)
        if cap["ok"]:
            await emit({"type": "frames", "images": cap["data"]["images"], "mock": False})
    return review
