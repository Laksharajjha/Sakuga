"""Per-model rate limiting + persistent daily usage tracking (Google AI Studio free tier).

* RPM / TPM: ``acquire`` sleeps (async) until the sliding 60s window has room — no HTTP 429s.
* RPD: hard stop with an actionable ``QuotaExceeded`` message.
* Daily counts persist in ``backend/.usage.json`` keyed by ``YYYY-MM-DD`` (Pacific time, which is
  when Google resets daily quotas), so restarting the server never resets them.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Awaitable, Callable

try:
    from zoneinfo import ZoneInfo
    _TZ: Any = ZoneInfo("America/Los_Angeles")
except Exception:  # pragma: no cover - tz database missing
    _TZ = None

USAGE_FILE = Path(os.getenv("SAKUGA_USAGE_FILE", Path(__file__).parent / ".usage.json"))
KEEP_DAYS = 7

DEFAULT_TEXT_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODELS = ("gemini-3.1-flash-lite", "gemma-4-31b")
VISION_MODEL = "gemini-3.8-flash"


@dataclass(frozen=True)
class Limit:
    rpm: int
    rpd: int
    tpm: int | None = None


# Configured caps sit below Google's hard ceilings to leave headroom.
LIMITS: dict[str, Limit] = {
    "gemini-3.5-flash-lite": Limit(rpm=12, rpd=450, tpm=200_000),  # ceiling 15 / 500 / 250K
    "gemini-3.1-flash-lite": Limit(rpm=12, rpd=450),
    "gemma-4-31b": Limit(rpm=25, rpd=10_000, tpm=14_000),
    "gemini-3.8-flash": Limit(rpm=4, rpd=18, tpm=200_000),  # ceiling 5 / 20 (vision critic)
}

Listener = Callable[[dict], Awaitable[None]]


class QuotaExceeded(Exception):
    """Raised when a hard cap (RPD, or a single request larger than TPM) would be exceeded."""


def _norm(model: str) -> str:
    return model.removeprefix("models/")


def _today() -> str:
    return (datetime.now(_TZ) if _TZ else datetime.now()).strftime("%Y-%m-%d")


class UsageTracker:
    def __init__(self, path: Path = USAGE_FILE):
        self.path = Path(path)
        self._data: dict[str, dict[str, dict[str, int]]] = self._load()
        # model -> deque of [monotonic_ts, tokens]
        self._win: dict[str, deque[list[float]]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._listeners: list[Listener] = []

    # ---------------------------------------------------------------- persistence
    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        cutoff = (datetime.now(_TZ) if _TZ else datetime.now()) - timedelta(days=KEEP_DAYS)
        self._data = {d: v for d, v in self._data.items() if d >= cutoff.strftime("%Y-%m-%d")}
        tmp = self.path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self._data, indent=2, sort_keys=True))
            tmp.replace(self.path)
        except OSError:
            pass  # read-only FS: keep working in memory

    def _bucket(self, model: str) -> dict[str, int]:
        return self._data.setdefault(_today(), {}).setdefault(model, {"requests": 0, "tokens": 0})

    # ---------------------------------------------------------------- listeners
    def add_listener(self, fn: Listener) -> None:
        self._listeners.append(fn)

    def remove_listener(self, fn: Listener) -> None:
        if fn in self._listeners:
            self._listeners.remove(fn)

    async def _notify(self, event: dict) -> None:
        for fn in list(self._listeners):
            try:
                await fn(event)
            except Exception:  # noqa: BLE001 - a dead socket must not break LLM calls
                self.remove_listener(fn)

    # ---------------------------------------------------------------- core
    def _trim(self, model: str, now: float) -> deque:
        w = self._win.setdefault(model, deque())
        while w and now - w[0][0] >= 60:
            w.popleft()
        return w

    @staticmethod
    def _suggest(model: str) -> str:
        opts = [m for m in (DEFAULT_TEXT_MODEL, "gemma-4-31b") if m != model]
        return " or ".join(f"`{m}`" for m in opts)

    async def acquire(self, model: str, est_tokens: int = 0, enforce: bool = True) -> list[float]:
        """Reserve one request slot (sleeping for RPM/TPM headroom). Returns a handle for ``record``."""
        model = _norm(model)
        lim = LIMITS.get(model) if enforce else None
        lock = self._locks.setdefault(model, asyncio.Lock())
        async with lock:
            if lim and lim.tpm and est_tokens > lim.tpm:
                raise QuotaExceeded(
                    f"Request (~{est_tokens} tokens) exceeds the {lim.tpm} TPM cap of `{model}`. "
                    f"Switch to {self._suggest(model)} in Model settings.")
            while True:
                if lim:
                    used = self._bucket(model)["requests"]
                    if used >= lim.rpd:
                        raise QuotaExceeded(
                            f"Daily request cap reached for `{model}` ({used}/{lim.rpd} today). "
                            f"Switch to {self._suggest(model)} in Model settings, or wait for the reset "
                            f"(midnight Pacific).")
                now = time.monotonic()
                w = self._trim(model, now)
                wait = 0.0
                if lim:
                    if len(w) >= lim.rpm:
                        wait = max(wait, w[0][0] + 60 - now)
                    if lim.tpm:
                        need = sum(t for _, t in w) + est_tokens - lim.tpm
                        if need > 0:
                            tpm_wait, freed = 60.0, 0.0
                            for ts, t in w:
                                freed += t
                                if freed >= need:
                                    tpm_wait = ts + 60 - now
                                    break
                            wait = max(wait, tpm_wait)
                if wait <= 0:
                    break
                await self._notify({"type": "throttle", "model": model, "wait": round(wait, 1)})
                await asyncio.sleep(wait + 0.05)
            entry = [time.monotonic(), float(est_tokens)]
            self._win.setdefault(model, deque()).append(entry)
            self._bucket(model)["requests"] += 1
            self._save()
        return entry

    async def record(self, model: str, entry: list[float], actual_tokens: int | None) -> None:
        """Settle a reservation with real token usage (if the provider reported it) and broadcast."""
        model = _norm(model)
        if actual_tokens is not None:
            entry[1] = float(actual_tokens)
            self._bucket(model)["tokens"] += int(actual_tokens)
        else:
            self._bucket(model)["tokens"] += int(entry[1])
        self._save()
        await self._notify({"type": "usage", "model": model, "usage": self.snapshot()})

    # ---------------------------------------------------------------- reporting
    def snapshot(self) -> dict[str, dict[str, Any]]:
        now = time.monotonic()
        today = self._data.get(_today(), {})
        out: dict[str, dict[str, Any]] = {}
        for model in list(LIMITS) + [m for m in today if m not in LIMITS]:
            lim = LIMITS.get(model)
            w = self._trim(model, now)
            out[model] = {
                "requests_today": today.get(model, {}).get("requests", 0),
                "max_rpd": lim.rpd if lim else None,
                "requests_last_min": len(w),
                "max_rpm": lim.rpm if lim else None,
                "tokens_last_min": int(sum(t for _, t in w)),
                "max_tpm": lim.tpm if lim else None,
                "tokens_today": today.get(model, {}).get("tokens", 0),
            }
        return out


tracker = UsageTracker()
