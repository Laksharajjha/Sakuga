# Sakuga Engineering Rules

## Blender safety (non-negotiable)
1. **Never call `bpy` from the socket thread.** The daemon thread only parses JSON and pushes `(command, reply_slot)` onto a `queue.Queue()`. A `bpy.app.timers` callback drains the queue on the main thread.
2. **Bind to `127.0.0.1` only** (default port `9876`). Never `0.0.0.0`.
3. **Undo before mutation.** Call `bpy.ops.ed.undo_push(message="Sakuga Turn")` before every mutating command (`exec`, `style`, anything not `inspect`/`capture`/`ping`).
4. **Dedicated collections.** AI-made cameras, lights, VFX go in `Sakuga_Cameras`, `Sakuga_Lights`, `Sakuga_VFX`. Never delete user data.
5. **`exec()` is always wrapped** with `redirect_stdout`/`redirect_stderr`; return `{ok, stdout, stderr, traceback}` so agents can self-correct.
6. **Version tolerance.** Blender 4.x and 5.x differ (EEVEE engine id, Grease Pencil v3, `use_nodes`). Use feature detection + graceful fallbacks, never version-only assumptions.
7. Captures write to a temp dir that is always cleaned up.

## Backend / MCP
- All tools have typed schemas, docstrings, and return structured JSON: `{ok: bool, data?, error?: {message, traceback?, hint}}`.
- Errors must be actionable (say what to do next). Never raise raw exceptions across the tool boundary.
- Prefer deterministic helpers (`apply_anime_style`) over `execute_bpy`; use the latter as an escape hatch.
- Agent loops: max 3 self-correction retries on traceback.
- API keys are BYOK, supplied by UI settings or `.env`; never logged, never persisted server-side beyond process memory.
- Everything async; no blocking calls in the event loop.

## Frontend
- React + TypeScript (strict) + Tailwind. State in a single reducer/hook; WebSocket events are typed (`types.ts`).
- Palette: bg `#0B0B0D`, surface `#141418`, border `#24242B`, accent `#F5C518`, text `#F4F4F5` / `#9CA3AF`.
- UI sans + monospace for code and frame numbers. Keyboard shortcuts for all primary actions (Space play/pause, ←/→ scrub, ⌘/Ctrl+Enter send, ⌘/Ctrl+Z revert, ⌘/Ctrl+, settings).
- Micro-interactions are subtle (<=200ms), respect `prefers-reduced-motion`.
- API keys live in `localStorage` only.
