import { useEffect, useState } from "react";
import type { Settings } from "../types";

const MODELS: Record<Settings["provider"], string> = {
  gemini: "gemini-3.5-flash-lite",
  openai: "gpt-4o",
  anthropic: "claude-sonnet-4-5",
  ollama: "llama3.1 (use llava / llama3.2-vision for the Critic)",
};

interface Props {
  open: boolean;
  settings: Settings;
  onClose: () => void;
  onSave: (s: Settings) => void;
}

export default function SettingsModal({ open, settings, onClose, onSave }: Props) {
  const [draft, setDraft] = useState(settings);
  useEffect(() => setDraft(settings), [settings, open]);
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;

  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => setDraft((d) => ({ ...d, [k]: v }));
  const field = "w-full rounded-md border border-line bg-bg px-3 py-2 text-sm text-fg outline-none transition focus:border-accent";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm animate-fadeUp" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label="Model settings" className="w-[440px] rounded-xl border border-line bg-surface p-5 shadow-2xl" onMouseDown={(e) => e.stopPropagation()}>
        <h2 className="mb-1 text-sm font-semibold">Model &amp; API keys</h2>
        <p className="mb-4 text-xs text-muted">Bring your own key. Stored only in this browser's localStorage and sent to your local backend per turn.</p>

        <label className="mb-1 block text-[11px] uppercase tracking-wider text-muted">Provider</label>
        <div className="mb-3 grid grid-cols-4 gap-1">
          {(Object.keys(MODELS) as Settings["provider"][]).map((p) => (
            <button key={p} onClick={() => set("provider", p)} className={`rounded-md border px-2 py-1.5 text-xs capitalize transition ${draft.provider === p ? "border-accent bg-accent/10 text-accent" : "border-line text-muted hover:text-fg"}`}>
              {p}
            </button>
          ))}
        </div>

        <label className="mb-1 block text-[11px] uppercase tracking-wider text-muted">Model</label>
        <input className={`${field} mb-3 font-mono`} placeholder={MODELS[draft.provider]} list={draft.provider === "gemini" ? "gemini-models" : undefined} value={draft.model} onChange={(e) => set("model", e.target.value)} />

        <datalist id="gemini-models">
          <option value="gemini-3.5-flash-lite" />
          <option value="gemini-3.1-flash-lite" />
          <option value="gemma-4-31b" />
        </datalist>

        {draft.provider === "ollama" ? (
          <>
            <label className="mb-1 block text-[11px] uppercase tracking-wider text-muted">Ollama URL</label>
            <input className={`${field} mb-3 font-mono`} value={draft.ollama_url} onChange={(e) => set("ollama_url", e.target.value)} />
          </>
        ) : (
          <>
            <label className="mb-1 block text-[11px] uppercase tracking-wider text-muted">API key</label>
            <input type="password" autoComplete="off" className={`${field} mb-3 font-mono`} placeholder="Leave empty to use backend/.env" value={draft.api_key} onChange={(e) => set("api_key", e.target.value)} />
          </>
        )}

        <label className="mt-1 flex cursor-pointer items-start gap-3 rounded-md border border-line bg-bg p-3">
          <input type="checkbox" className="mt-0.5 h-4 w-4 accent-[#F5C518]" checked={draft.skip_critic} onChange={(e) => set("skip_critic", e.target.checked)} />
          <span>
            <span className="block text-sm">Skip Vision Critic</span>
            <span className="block text-xs text-muted">ON by default. The critic uses a vision model with a very small daily quota (gemini-3.8-flash: 18 requests/day). Turn off to enable it.</span>
          </span>
        </label>

        <div className="mt-4 flex justify-end gap-2">
          <button className="btn" onClick={onClose}>Cancel</button>
          <button className="btn btn-primary" onClick={() => { onSave(draft); onClose(); }}>Save</button>
        </div>
      </div>
    </div>
  );
}
