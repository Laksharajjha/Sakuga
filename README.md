# Sakuga

Open-source (MIT) AI anime animation studio. A dark web UI where you chat with a Director → Scene → Motion → Critic agent crew that drives your **local Blender** over a localhost TCP/JSON bridge (also exposed as an MCP server).

```mermaid
flowchart LR
  UI["React Studio :5173"] -- "REST + WebSocket" --> API["FastAPI :8000<br/>agents + LLM adapter"]
  MCP["MCP client (Claude Desktop, etc.)"] -- stdio --> M["mcp_server.py"]
  API --> T["tools.py"]
  M --> T
  T -- "TCP/JSON 127.0.0.1:9876" --> B["Blender add-on<br/>queue + bpy.app.timers"]
  API -- BYOK --> LLM["Gemini / OpenAI / Anthropic / Ollama"]
```

## Install the Blender add-on (4.x / 5.x)
```bash
python3 scripts/package_addon.py        # -> dist/sakuga_addon.zip
```
Blender → Edit → Preferences → Add-ons → ▾ → **Install from Disk…** → select the zip → enable **Sakuga Bridge**.
Then in the 3D Viewport press `N` → **Sakuga** tab → **Start Server** (127.0.0.1:9876).

## Run the studio
```bash
./scripts/dev.sh        # backend :8000 + frontend :5173
```
Open http://localhost:5173, click the model button (`⌘,`), paste an API key (or set it in `backend/.env`, see below) or choose Ollama.
Without Blender running, Sakuga works in **offline preview mode** (simulated tools, placeholder frames).

`backend/.env` (optional): `GEMINI_API_KEY=`, `OPENAI_API_KEY=`, `ANTHROPIC_API_KEY=`.

## MCP server
```bash
cd backend && .venv/bin/python mcp_server.py
```
Tools: `inspect_scene`, `apply_anime_style`, `execute_bpy`, `capture_frames`, `revert_last_turn`.

## Safety
Loopback-only, undo step ("Sakuga Turn") before each mutation, `bpy` only on the main thread, AI objects in `Sakuga_Cameras/Lights/VFX`. See [.agent/rules.md](.agent/rules.md).

## Shortcuts
`/` focus prompt · `⌘/Ctrl+Enter` send · `Space` play/pause · `←/→` scrub · `⌘/Ctrl+Z` revert · `⌘/Ctrl+,` settings

License: MIT
