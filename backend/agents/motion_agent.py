"""Motion agent: keyframes, stepped on-twos curves, camera rigs."""
from __future__ import annotations

import json

from llm_providers import LLMSettings

from .base import Emit, plan_steps, run_steps

SYSTEM = ("You are the Motion Agent for an anime cut in Blender. Keyframe the subject at the planned key frames "
          "using execute_bpy (obj.keyframe_insert), set camera movement via setup_anime_camera, and finish with "
          "set_stepped_on_twos for each animated object when on_twos is true. Anime favours strong key poses, "
          "smears on extremes and held frames.")


async def run(settings: LLMSettings, director_plan: dict, scene: dict, emit: Emit) -> list[dict]:
    user = f"Director plan:\n{json.dumps(director_plan)}\nScene:\n{json.dumps(scene)[:4000]}"
    steps = await plan_steps(settings, SYSTEM, user)
    await emit({"type": "log", "agent": "motion", "level": "info", "text": f"Planned {len(steps)} motion step(s)."})
    return await run_steps("motion", steps, settings, emit)
