import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import type { AgentName, AgentStatus, BlenderStatus, ChatItem, Cut, Frame, ServerEvent, Settings, UsageMap } from "./types";

const SETTINGS_KEY = "sakuga.settings.v1";
const DEFAULT_SETTINGS: Settings = { provider: "gemini", model: "", api_key: "", ollama_url: "http://localhost:11434", skip_critic: true };

export function loadSettings(): Settings {
  try {
    return { ...DEFAULT_SETTINGS, ...(JSON.parse(localStorage.getItem(SETTINGS_KEY) ?? "{}") as Partial<Settings>) };
  } catch {
    return DEFAULT_SETTINGS;
  }
}
export function saveSettings(s: Settings) {
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(s)); // keys stay in this browser only
}

interface State {
  items: ChatItem[];
  agents: Record<AgentName, AgentStatus>;
  frames: Frame[];
  framesMock: boolean;
  running: boolean;
  mock: boolean;
}
const idleAgents: Record<AgentName, AgentStatus> = { director: "idle", scene: "idle", motion: "idle", critic: "idle" };
const initial: State = { items: [], agents: idleAgents, frames: [], framesMock: false, running: false, mock: true };

type Action = { t: "user"; text: string } | { t: "event"; e: ServerEvent } | { t: "clear" };
let uid = 0;
const nid = () => ++uid;

function reducer(s: State, a: Action): State {
  if (a.t === "clear") return { ...initial, mock: s.mock };
  if (a.t === "user") return { ...s, running: true, agents: idleAgents, items: [...s.items, { kind: "user", id: nid(), text: a.text }] };
  const e = a.e;
  switch (e.type) {
    case "mode":
      return { ...s, mock: e.mock, items: [...s.items, { kind: "note", id: nid(), level: "warn", text: e.text }] };
    case "agent_step":
      return { ...s, agents: { ...s.agents, [e.agent]: e.status } };
    case "plan":
      return { ...s, items: [...s.items, { kind: "plan", id: nid(), title: e.plan.title ?? "Plan", summary: e.plan.summary ?? "", json: JSON.stringify(e.plan, null, 2) }] };
    case "log":
      return { ...s, items: [...s.items, { kind: "note", id: nid(), level: e.level, agent: e.agent, text: e.text }] };
    case "tool_call":
      return {
        ...s,
        items: [...s.items, { kind: "tool", id: nid(), agent: e.agent, tool: e.tool, note: e.note, code: e.code, args: JSON.stringify(e.args, null, 2), attempt: e.attempt, status: "running" }],
      };
    case "tool_result": {
      const items = [...s.items];
      for (let i = items.length - 1; i >= 0; i--) {
        const it = items[i];
        if (it.kind === "tool" && it.status === "running") {
          items[i] = { ...it, status: e.ok ? "ok" : "fail", stdout: e.stdout, mock: e.mock, error: e.error ? `${e.error.message}\n${e.error.traceback ?? ""}`.trim() : null };
          break;
        }
      }
      return { ...s, items };
    }
    case "frames":
      return { ...s, frames: e.images, framesMock: e.mock };
    case "review":
      return { ...s, items: [...s.items, { kind: "review", id: nid(), approved: e.approved, score: e.score, issues: e.issues }] };
    case "throttle":
      return { ...s, items: [...s.items, { kind: "note", id: nid(), level: "info", text: `Rate limit: waiting ${e.wait}s for ${e.model} (RPM cap)…` }] };
    case "error":
      return { ...s, items: [...s.items, { kind: "note", id: nid(), level: "error", text: e.text + (e.traceback ? `\n${e.traceback}` : "") }] };
    case "idle":
      return { ...s, running: false };
    default:
      return s;
  }
}

export function useSakuga() {
  const [state, dispatch] = useReducer(reducer, initial);
  const [status, setStatus] = useState<BlenderStatus>({ connected: false, mock: true });
  const [wsUp, setWsUp] = useState(false);
  const [usage, setUsage] = useState<UsageMap>({});
  const ws = useRef<WebSocket | null>(null);

  // Blender status polling
  useEffect(() => {
    let alive = true;
    const poll = async () => {
      try {
        const r = await fetch("/api/blender/status");
        if (alive) setStatus((await r.json()) as BlenderStatus);
      } catch {
        if (alive) setStatus({ connected: false, mock: true, hint: "Backend unreachable. Start it with scripts/dev.sh" });
      }
    };
    void poll();
    const t = setInterval(poll, 3000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  // Usage snapshot (also pushed live over the WebSocket after every LLM call)
  useEffect(() => {
    fetch("/api/usage").then((r) => r.json()).then((u) => setUsage(u as UsageMap)).catch(() => undefined);
  }, []);

  // WebSocket with auto-reconnect
  useEffect(() => {
    let closed = false;
    let timer: ReturnType<typeof setTimeout>;
    const connect = () => {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      const sock = new WebSocket(`${proto}://${location.host}/ws/chat`);
      ws.current = sock;
      sock.onopen = () => setWsUp(true);
      sock.onmessage = (m) => {
        const e = JSON.parse(m.data as string) as ServerEvent;
        if (e.type === "usage") setUsage(e.usage);
        dispatch({ t: "event", e });
      };
      sock.onclose = () => {
        setWsUp(false);
        if (!closed) timer = setTimeout(connect, 1500);
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      ws.current?.close();
    };
  }, []);

  const send = useCallback((prompt: string, cut: Cut, settings: Settings) => {
    if (!ws.current || ws.current.readyState !== WebSocket.OPEN) {
      dispatch({ t: "event", e: { type: "error", text: "Not connected to backend (ws://…/ws/chat)." } });
      return;
    }
    dispatch({ t: "user", text: prompt });
    ws.current.send(JSON.stringify({ type: "prompt", prompt, cut: { start: cut.start, end: cut.end }, settings }));
  }, []);

  const cancel = useCallback(() => ws.current?.send(JSON.stringify({ type: "cancel" })), []);

  const refreshPreview = useCallback(async (frames: number[]) => {
    // Re-capture through a tiny REST call so previews refresh without an LLM turn.
    const r = await fetch("/api/capture", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ frames }) });
    const j = (await r.json()) as { ok: boolean; mock?: boolean; data?: { images: Frame[] } };
    if (j.ok && j.data) dispatch({ t: "event", e: { type: "frames", images: j.data.images, mock: !!j.mock } });
  }, []);

  const revert = useCallback(async () => {
    const r = await fetch("/api/revert", { method: "POST" });
    const j = (await r.json()) as { ok: boolean; mock?: boolean; error?: { message: string } };
    dispatch({ t: "event", e: { type: "log", agent: "scene", level: j.ok ? "info" : "error", text: j.ok ? (j.mock ? "Revert skipped (offline mode)." : "Reverted last Sakuga turn.") : (j.error?.message ?? "Revert failed") } });
    return j.ok;
  }, []);

  return { state, status, wsUp, usage, send, cancel, revert, refreshPreview, clear: () => dispatch({ t: "clear" }) };
}
