import type { BlenderStatus } from "../types";

interface Props {
  status: BlenderStatus;
  wsUp: boolean;
  providerLabel: string;
  onOpenSettings: () => void;
  onRevert: () => void;
}

export default function TopBar({ status, wsUp, providerLabel, onOpenSettings, onRevert }: Props) {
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
