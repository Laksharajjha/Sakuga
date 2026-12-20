"""Sakuga backend: REST + WebSocket agent streaming."""
from __future__ import annotations

import asyncio
import logging
import os
import traceback

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

import tools  # noqa: E402
from agents import critic_agent, director, motion_agent, scene_agent  # noqa: E402
from blender_client import client  # noqa: E402
from agents import base as agent_base  # noqa: E402
from llm_providers import DEFAULT_MODELS, LLMError, LLMSettings  # noqa: E402
from rate_limiter import tracker  # noqa: E402

log = logging.getLogger("sakuga")
app = FastAPI(title="Sakuga", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

# In-memory only; never written to disk or logged.
_settings = LLMSettings(provider=os.getenv("SAKUGA_PROVIDER", "gemini"))


class SettingsIn(BaseModel):
    provider: str = "gemini"
    model: str = ""
    api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    skip_critic: bool = True


def _public_settings() -> dict:
    r = _settings.resolved()
    return {"provider": r.provider, "model": r.model, "ollama_url": r.ollama_url,
            "has_key": bool(r.api_key), "skip_critic": r.skip_critic, "defaults": DEFAULT_MODELS}


@app.get("/api/health")
async def health():
    return {"ok": True, "service": "sakuga", "version": app.version}


@app.get("/api/blender/status")
async def blender_status():
    info = await client.ping()
    return {"connected": info is not None, "mock": info is None,
            "blender": (info or {}).get("blender"), "host": client.host, "port": client.port,
            "hint": None if info else "Start the server from Blender's N-panel > Sakuga. Running in offline preview mode."}


@app.get("/api/usage")
async def usage():
    """Per-model usage: {model: {requests_today, max_rpd, requests_last_min, max_rpm, ...}}."""
    return tracker.snapshot()


@app.get("/api/settings")
async def get_settings():
    return _public_settings()


@app.post("/api/settings")
async def set_settings(body: SettingsIn):
    global _settings
    _settings = LLMSettings(body.provider, body.model, body.api_key, body.ollama_url, body.skip_critic)
    return _public_settings()


@app.post("/api/revert")
async def revert():
    return await tools.revert_last_turn()


class CaptureIn(BaseModel):
    frames: list[int]


@app.post("/api/capture")
async def capture(body: CaptureIn):
    return await tools.capture_frames(body.frames)


def _frames_for(start: int, end: int) -> list[int]:
    n = 5
    if end <= start:
        return [start]
    return sorted({round(start + (end - start) * i / (n - 1)) for i in range(n)})


async def run_turn(ws: WebSocket, prompt: str, settings: LLMSettings, cut: dict) -> None:
    agent_base.start_turn()

    async def emit(ev: dict) -> None:
        await ws.send_json(ev)

    async def step(agent: str, status: str) -> None:
        await emit({"type": "agent_step", "agent": agent, "status": status})

    scene_res = await tools.inspect_scene()
    scene = scene_res.get("data") or {}
    if scene_res.get("mock"):
        await emit({"type": "mode", "mock": True,
                    "text": "Blender not connected: offline preview mode (tools are simulated)."})

    await step("director", "running")
    plan = await director.plan(settings, prompt, scene, cut)
    await emit({"type": "plan", "plan": plan})
    await step("director", "done")

    await step("scene", "running")
    await scene_agent.run(settings, plan, scene, emit)
    await step("scene", "done")

    await step("motion", "running")
    scene2 = (await tools.inspect_scene()).get("data") or scene
    await motion_agent.run(settings, plan, scene2, emit)
    await step("motion", "done")

    await step("critic", "running")
    review = await critic_agent.run(settings, plan, _frames_for(plan["frame_start"], plan["frame_end"]), emit)
    await step("critic", "done")
    await emit({"type": "done", "approved": bool(review.get("approved")), "plan": plan})


@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket):
    await ws.accept()
    task: asyncio.Task | None = None
    try:
        while True:
            msg = await ws.receive_json()
            kind = msg.get("type")
            if kind == "cancel" and task and not task.done():
                task.cancel()
                continue
            if kind != "prompt":
                continue
            if task and not task.done():
                await ws.send_json({"type": "error", "text": "A turn is already running."})
                continue
            s = msg.get("settings") or {}
            settings = LLMSettings(s.get("provider") or _settings.provider, s.get("model", ""),
                                   s.get("api_key", "") or _settings.api_key,
                                   s.get("ollama_url") or _settings.ollama_url,
                                   bool(s.get("skip_critic", True)))
            cut = msg.get("cut") or {"start": 1, "end": 24}

            async def on_usage(ev: dict) -> None:  # usage + throttle events after every LLM call
                await ws.send_json(ev)

            async def guarded():
                tracker.add_listener(on_usage)
                try:
                    await run_turn(ws, msg.get("prompt", ""), settings, cut)
                except asyncio.CancelledError:
                    await ws.send_json({"type": "error", "text": "Turn cancelled."})
                except LLMError as e:
                    await ws.send_json({"type": "error", "text": str(e)})
                except Exception as e:  # noqa: BLE001
                    log.exception("turn failed")
                    await ws.send_json({"type": "error", "text": f"{type(e).__name__}: {e}",
                                        "traceback": traceback.format_exc()})
                finally:
                    tracker.remove_listener(on_usage)
                    try:
                        await ws.send_json({"type": "idle"})
                    except Exception:  # socket closed
                        pass

            task = asyncio.create_task(guarded())
    except WebSocketDisconnect:
        if task and not task.done():
            task.cancel()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
