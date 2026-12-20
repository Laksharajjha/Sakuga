"""Unified BYOK LLM adapter: Gemini, OpenAI, Anthropic, Ollama (all via httpx REST)."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Any

import httpx

from rate_limiter import DEFAULT_TEXT_MODEL, VISION_MODEL, QuotaExceeded, tracker

DEFAULT_MODELS = {
    "gemini": DEFAULT_TEXT_MODEL,
    "openai": "gpt-4o",
    "anthropic": "claude-sonnet-4-5",
    "ollama": "llama3.1",
}
ENV_KEYS = {"gemini": "GEMINI_API_KEY", "openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
VISION_OLLAMA = ("llava", "llama3.2-vision", "minicpm-v", "gemma3", "qwen2.5vl")


class LLMError(Exception):
    pass


@dataclass
class LLMSettings:
    provider: str = "gemini"
    model: str = ""
    api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    skip_critic: bool = True  # Vision Critic is opt-in (tight RPD on the vision model)
    critic_model: str = ""

    def resolved(self) -> "LLMSettings":
        key = self.api_key or os.getenv(ENV_KEYS.get(self.provider, ""), "")
        return LLMSettings(self.provider, self.model or DEFAULT_MODELS.get(self.provider, ""),
                           key, self.ollama_url or "http://localhost:11434",
                           self.skip_critic, self.critic_model)

    def for_critic(self) -> "LLMSettings":
        """Settings for the vision critic: Gemini routes to the dedicated vision model."""
        r = self.resolved()
        if r.provider == "gemini":
            r.model = r.critic_model or VISION_MODEL
        return r

    @property
    def vision(self) -> bool:
        if self.provider == "ollama":
            return any(v in (self.model or "").lower() for v in VISION_OLLAMA)
        return True


@dataclass
class Message:
    role: str  # "system" | "user" | "assistant"
    content: str
    images: list[dict] = field(default_factory=list)  # {"mime","data"(base64)}


def extract_json(text: str) -> Any:
    """Parse JSON from an LLM reply (handles ```json fences and chatter)."""
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    cand = m.group(1) if m else text
    start = min([i for i in (cand.find("{"), cand.find("[")) if i >= 0], default=-1)
    if start < 0:
        raise LLMError(f"No JSON found in model reply: {text[:200]!r}")
    cand = cand[start:]
    end = max(cand.rfind("}"), cand.rfind("]"))
    try:
        return json.loads(cand[: end + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"Model returned invalid JSON: {e}") from e


def _estimate_tokens(messages: list[Message]) -> int:
    return sum(len(m.content) // 4 + 300 * len(m.images) for m in messages) + 512


async def complete(settings: LLMSettings, messages: list[Message], temperature: float = 0.3) -> str:
    s = settings.resolved()
    if s.provider != "ollama" and not s.api_key:
        raise LLMError(f"No API key for {s.provider}. Open Model settings and paste a key "
                       f"(or set {ENV_KEYS.get(s.provider)} in backend/.env).")
    imgs_ok = s.vision
    msgs = [m if imgs_ok else Message(m.role, m.content) for m in messages]
    fn = {"gemini": _gemini, "openai": _openai, "anthropic": _anthropic, "ollama": _ollama}.get(s.provider)
    if fn is None:
        raise LLMError(f"Unknown provider '{s.provider}'. Use gemini, openai, anthropic or ollama.")
    try:  # RPM/TPM: sleeps; RPD: hard stop
        entry = await tracker.acquire(s.model, _estimate_tokens(msgs), enforce=s.provider == "gemini")
    except QuotaExceeded as e:
        raise LLMError(str(e)) from e
    tokens: int | None = None
    try:
        async with httpx.AsyncClient(timeout=180) as http:
            try:
                text, tokens = await fn(http, s, msgs, temperature)
                return text
            except httpx.HTTPStatusError as e:
                raise LLMError(f"{s.provider} API error {e.response.status_code}: {e.response.text[:300]}") from e
            except httpx.HTTPError as e:
                raise LLMError(f"Could not reach {s.provider}: {e}") from e
    finally:
        await tracker.record(s.model, entry, tokens)


async def _openai(http, s, msgs, temp) -> tuple[str, int | None]:
    out = []
    for m in msgs:
        if m.images:
            parts = [{"type": "text", "text": m.content}] + [
                {"type": "image_url", "image_url": {"url": f"data:{i['mime']};base64,{i['data']}"}} for i in m.images]
            out.append({"role": m.role, "content": parts})
        else:
            out.append({"role": m.role, "content": m.content})
    r = await http.post("https://api.openai.com/v1/chat/completions",
                        headers={"Authorization": f"Bearer {s.api_key}"},
                        json={"model": s.model, "messages": out, "temperature": temp})
    r.raise_for_status()
    j = r.json()
    return j["choices"][0]["message"]["content"], (j.get("usage") or {}).get("total_tokens")


async def _anthropic(http, s, msgs, temp) -> tuple[str, int | None]:
    system = "\n\n".join(m.content for m in msgs if m.role == "system")
    out = []
    for m in msgs:
        if m.role == "system":
            continue
        content: Any = m.content
        if m.images:
            content = [{"type": "image", "source": {"type": "base64", "media_type": i["mime"], "data": i["data"]}}
                       for i in m.images] + [{"type": "text", "text": m.content}]
        out.append({"role": m.role, "content": content})
    r = await http.post("https://api.anthropic.com/v1/messages",
                        headers={"x-api-key": s.api_key, "anthropic-version": "2023-06-01"},
                        json={"model": s.model, "system": system, "messages": out,
                              "max_tokens": 4096, "temperature": temp})
    r.raise_for_status()
    j = r.json()
    u = j.get("usage") or {}
    return "".join(b.get("text", "") for b in j["content"]), (u.get("input_tokens", 0) + u.get("output_tokens", 0)) or None


async def _gemini(http, s, msgs, temp) -> tuple[str, int | None]:
    system = "\n\n".join(m.content for m in msgs if m.role == "system")
    contents = []
    for m in msgs:
        if m.role == "system":
            continue
        parts: list[dict] = [{"text": m.content}]
        parts += [{"inline_data": {"mime_type": i["mime"], "data": i["data"]}} for i in m.images]
        contents.append({"role": "model" if m.role == "assistant" else "user", "parts": parts})
    body: dict[str, Any] = {"contents": contents, "generationConfig": {"temperature": temp}}
    if system and s.model.startswith("gemma"):
        # Gemma models reject systemInstruction: fold it into the first user turn.
        contents[0]["parts"][0]["text"] = system + "\n\n" + contents[0]["parts"][0]["text"]
    elif system:
        body["systemInstruction"] = {"parts": [{"text": system}]}
    r = await http.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{s.model}:generateContent",
        headers={"x-goog-api-key": s.api_key}, json=body)
    r.raise_for_status()
    j = r.json()
    cands = j.get("candidates") or []
    if not cands:
        raise LLMError("Gemini returned no candidates (blocked or empty).")
    text = "".join(p.get("text", "") for p in cands[0]["content"]["parts"])
    return text, (j.get("usageMetadata") or {}).get("totalTokenCount")


async def _ollama(http, s, msgs, temp) -> tuple[str, int | None]:
    out = [{"role": m.role, "content": m.content, **({"images": [i["data"] for i in m.images]} if m.images else {})}
           for m in msgs]
    r = await http.post(f"{s.ollama_url.rstrip('/')}/api/chat",
                        json={"model": s.model, "messages": out, "stream": False,
                              "options": {"temperature": temp}})
    r.raise_for_status()
    j = r.json()
    n = (j.get("prompt_eval_count") or 0) + (j.get("eval_count") or 0)
    return j["message"]["content"], n or None
