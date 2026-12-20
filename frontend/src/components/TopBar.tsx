import type { BlenderStatus, ModelUsage } from "../types";

interface Props {
  status: BlenderStatus;
  wsUp: boolean;
  providerLabel: string;
  activeModel: string;
  usage?: ModelUsage;
  onOpenSettings: () => void;
  onRevert: () => void;
}

function UsagePill({ model, u }: { model: string; u: ModelUsage }) {
  const rpdPct = u.max_rpd ? u.requests_today / u.max_rpd : 0;
  const rpmPct = u.max_rpm ? u.requests_last_min / u.max_rpm : 0;
  const hot = Math.max(rpdPct, rpmPct);
  const tone = hot >= 1 ? "border-red-500/40 text-red-400" : hot >= 0.8 ? "border-accent/50 text-accent" : "border-line text-muted";
  return (
    <span
      className={`flex items-center gap-2 rounded-full border px-2.5 py-1 font-mono text-[11px] ${tone}`}
      title={`${model}\nToday: ${u.requests_today}/${u.max_rpd ?? "∞"} requests\nLast min: ${u.requests_last_min}/${u.max_rpm ?? "∞"} RPM · ${u.tokens_last_min}${u.max_tpm ? `/${u.max_tpm}` : ""} tokens`}
    >
      <span className="h-1 w-8 overflow-hidden rounded bg-line"><span className="block h-full bg-current transition-all duration-300" style={{ width: `${Math.min(100, rpdPct * 100)}%` }} /></span>
      {u.requests_today}/{u.max_rpd ?? "∞"} <span className="opacity-50">day</span>
      {u.max_rpm != null && <>· {u.requests_last_min}/{u.max_rpm} <span className="opacity-50">rpm</span></>}
    </span>
  );
}

export default function TopBar({ status, wsUp, providerLabel, activeModel, usage, onOpenSettings, onRevert }: Props) {
  const ok = status.connected;
  return (
    <header className="flex h-12 shrink-0 items-center justify-between border-b border-line bg-surface px-4">
      <div className="flex items-center gap-3">
        <span className="text-[15px] font-semibold tracking-[0.18em] text-fg">
          SAKUGA<span className="text-accent">.</span>
        </span>
        <span
          title={status.hint ?? "Connected to Blender bridge"}
          className={`flex items-center gap-2 rounded-full border px-2.5 py-1 text-[11px] ${
            ok ? "border-green-500/30 text-green-400" : "border-red-500/30 text-red-400"
          }`}
        >
          <span className={`h-2 w-2 rounded-full ${ok ? "animate-pulseDot bg-green-500" : "bg-red-500"}`} />
          {ok ? `Blender ${status.blender ?? ""}`.trim() : "Blender disconnected"}
        </span>
        {!ok && <span className="rounded bg-accent/10 px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider text-accent">Offline preview</span>}
        {usage && <UsagePill model={activeModel} u={usage} />}
        {!wsUp && <span className="text-[11px] text-red-400">backend offline</span>}
      </div>
      <div className="flex items-center gap-2">
        <button className="btn" onClick={onOpenSettings} title="Model & API keys (⌘,)">
          <span className="h-1.5 w-1.5 rounded-full bg-accent" />
          {providerLabel}
          <span className="kbd">⌘,</span>
        </button>
        <button className="btn" onClick={onRevert} title="Undo last Sakuga turn in Blender (⌘Z)">
          ↶ Revert <span className="kbd">⌘Z</span>
        </button>
      </div>
    </header>
  );
}
