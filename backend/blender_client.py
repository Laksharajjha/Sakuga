"""Async TCP client for the Sakuga Blender bridge (newline-delimited JSON)."""
from __future__ import annotations

import asyncio
import itertools
import json
import os
from typing import Any

HOST = os.getenv("BLENDER_HOST", "127.0.0.1")
PORT = int(os.getenv("BLENDER_PORT", "9876"))


class BlenderUnavailable(Exception):
    """Raised when the bridge cannot be reached."""


class BlenderClient:
    def __init__(self, host: str = HOST, port: int = PORT, timeout: float = 120.0):
        self.host, self.port, self.timeout = host, port, timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._ids = itertools.count(1)

    async def _connect(self) -> None:
        if self._writer and not self._writer.is_closing():
            return
        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port, limit=64 * 1024 * 1024), 2.0)
        except (OSError, asyncio.TimeoutError) as e:
            self._reader = self._writer = None
            raise BlenderUnavailable(
                f"Cannot reach Blender bridge at {self.host}:{self.port}. In Blender open the 3D "
                f"Viewport sidebar (N) > Sakuga tab and click 'Start Server'. ({e})") from e

    async def close(self) -> None:
        if self._writer:
            self._writer.close()
        self._reader = self._writer = None

    async def request(self, type_: str, **fields: Any) -> dict[str, Any]:
        """Send one command; returns the raw bridge response dict."""
        async with self._lock:
            await self._connect()
            assert self._reader and self._writer
            rid = str(next(self._ids))
            payload = json.dumps({"id": rid, "type": type_, **fields}) + "\n"
            try:
                self._writer.write(payload.encode())
                await self._writer.drain()
                line = await asyncio.wait_for(self._reader.readline(), self.timeout)
            except (OSError, asyncio.TimeoutError, asyncio.LimitOverrunError) as e:
                await self.close()
                raise BlenderUnavailable(f"Bridge connection lost: {e}") from e
            if not line:
                await self.close()
                raise BlenderUnavailable("Blender closed the connection (server stopped?).")
            return json.loads(line)

    async def ping(self) -> dict[str, Any] | None:
        try:
            r = await self.request("ping")
            return r.get("data") if r.get("ok") else None
        except BlenderUnavailable:
            return None


client = BlenderClient()
