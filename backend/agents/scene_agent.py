"""Scene agent: cel shaders, Line Art, lighting, cameras."""
from __future__ import annotations

import json

from llm_providers import LLMSettings

from .base import Emit, plan_steps, run_steps

SYSTEM = ("You are the Scene Agent for an anime cut in Blender. Prepare the scene: call setup_anime_scene first, "
          "apply cel shading + line art to the main meshes, add the planned lighting preset and camera. "
          "Prefer deterministic helpers; use execute_bpy only when needed (e.g. create a placeholder subject if the scene is empty).")


async def run(settings: LLMSettings, director_plan: dict, scene: dict, emit: Emit) -> list[dict]:
    user = f"Director plan:\n{json.dumps(director_plan)}\nScene:\n{json.dumps(scene)[:4000]}"
    steps = await plan_steps(settings, SYSTEM, user)
    await emit({"type": "log", "agent": "scene", "level": "info", "text": f"Planned {len(steps)} scene step(s)."})
    return await run_steps("scene", steps, settings, emit)
