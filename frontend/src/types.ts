export type AgentName = "director" | "scene" | "motion" | "critic";
export type AgentStatus = "idle" | "running" | "done";

export interface Frame {
  frame: number;
  mime: string;
  data: string; // base64
}

export interface Cut {
  id: number;
  name: string;
  start: number;
  end: number;
}

export interface Settings {
  provider: "gemini" | "openai" | "anthropic" | "ollama";
  model: string;
  api_key: string;
  ollama_url: string;
  skip_critic: boolean; // Vision Critic is opt-in (ON = skipped)
}

export interface ModelUsage {
  requests_today: number;
  max_rpd: number | null;
  requests_last_min: number;
  max_rpm: number | null;
  tokens_last_min: number;
  max_tpm: number | null;
  tokens_today: number;
}
export type UsageMap = Record<string, ModelUsage>;

export interface BlenderStatus {
  connected: boolean;
  mock: boolean;
  blender?: string | null;
  hint?: string | null;
}

/** Server -> client WebSocket events */
export type ServerEvent =
  | { type: "mode"; mock: boolean; text: string }
  | { type: "agent_step"; agent: AgentName; status: AgentStatus }
  | { type: "plan"; plan: Record<string, unknown> & { title?: string; summary?: string } }
  | { type: "log"; agent: AgentName; level: "info" | "warn" | "error"; text: string }
  | { type: "tool_call"; agent: AgentName; tool: string; args: Record<string, unknown>; code: string | null; note: string; attempt: number; index: number }
  | { type: "tool_result"; agent: AgentName; tool: string; ok: boolean; mock: boolean; data: unknown; error: { message: string; traceback?: string | null; hint?: string | null } | null; stdout?: string | null }
  | { type: "frames"; images: Frame[]; mock: boolean }
  | { type: "review"; approved: boolean; score: number | null; issues: string[] }
  | { type: "done"; approved: boolean }
  | { type: "usage"; model: string; usage: UsageMap }
  | { type: "throttle"; model: string; wait: number }
  | { type: "error"; text: string; traceback?: string }
  | { type: "idle" };

export type ChatItem =
  | { kind: "user"; id: number; text: string }
  | { kind: "note"; id: number; level: "info" | "warn" | "error"; agent?: AgentName; text: string }
  | { kind: "plan"; id: number; title: string; summary: string; json: string }
  | { kind: "tool"; id: number; agent: AgentName; tool: string; note: string; code: string | null; args: string; attempt: number; status: "running" | "ok" | "fail"; stdout?: string | null; error?: string | null; mock?: boolean }
  | { kind: "review"; id: number; approved: boolean; score: number | null; issues: string[] };
