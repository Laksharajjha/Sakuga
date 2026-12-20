"""Sakuga MCP server (stdio). Run: python mcp_server.py

Exposes typed Blender tools. All responses are structured JSON:
{"ok": bool, "data"?: ..., "error"?: {"message", "traceback", "hint"}, "mock"?: bool}
"""
from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import FastMCP

import tools

mcp = FastMCP("sakuga")


@mcp.tool()
async def inspect_scene() -> dict:
    """Return objects, collections, rigs, cameras, lights, frame range, fps and total keyframe count."""
    return await tools.inspect_scene()


@mcp.tool()
async def apply_anime_style(params: dict[str, Any]) -> dict:
    """Run a deterministic anime helper.

    params = {"helper": <name>, "params": {...kwargs}} where helper is one of:
      setup_anime_scene(fps=24, resolution=[1280,720])
      apply_cel_shader(obj_name, base_color, shadow_color, rim_strength)
      add_line_art(target_obj_name, thickness, color)
      set_stepped_on_twos(obj_name, step=2)
      setup_anime_camera(style='dutch_angle'|'dolly_zoom'|'whip_pan'|'push_in', start_frame, end_frame, target_obj_name)
      add_dramatic_lighting(preset='shonen_rim'|'sunset_golden'|'cyber_night'|'ghibli_day')
    """
    return await tools.apply_anime_style(params)


@mcp.tool()
async def execute_bpy(code: str) -> dict:
    """Escape hatch: execute Python in Blender's main thread (bpy and anime_lib are pre-imported).
    Put new cameras/lights/VFX in Sakuga_Cameras / Sakuga_Lights / Sakuga_VFX collections.
    On failure the full traceback is returned so you can fix and retry."""
    return await tools.execute_bpy(code)


@mcp.tool()
async def capture_frames(frames: list[int]) -> dict:
    """Capture viewport previews of the given frames (e.g. [1, 6, 12, 18, 24]) as base64 PNGs."""
    return await tools.capture_frames(frames)


@mcp.tool()
async def revert_last_turn() -> dict:
    """Undo the last Sakuga turn in Blender (one undo step)."""
    return await tools.revert_last_turn()


if __name__ == "__main__":
    mcp.run()
