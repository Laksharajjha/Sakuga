import type { Cut } from "../types";

interface Props {
  cuts: Cut[];
  activeId: number;
  playhead: number | null;
  onSelect: (id: number) => void;
  onNew: () => void;
}

export default function ShotStrip({ cuts, activeId, playhead, onSelect, onNew }: Props) {
  const total = Math.max(...cuts.map((c) => c.end), 24);
  return (
    <footer className="shrink-0 border-t border-line bg-surface">
      <div className="flex items-center justify-between px-3 pt-2">
        <span className="text-[11px] uppercase tracking-wider text-muted">Shot timeline</span>
        <div className="flex items-center gap-2">
          <span className="rounded border border-line px-2 py-0.5 font-mono text-[11px] text-fg">24 FPS</span>
          <span className="rounded border border-accent/40 bg-accent/10 px-2 py-0.5 text-[11px] text-accent">On Twos</span>
        </div>
      </div>
      <div className="relative flex items-stretch gap-2 overflow-x-auto p-3">
        {cuts.map((c) => (
          <button key={c.id} onClick={() => onSelect(c.id)} style={{ minWidth: Math.max(140, ((c.end - c.start + 1) / total) * 520) }}
            className={`rounded-md border px-3 py-2 text-left transition hover:-translate-y-px ${c.id === activeId ? "border-accent bg-accent/10" : "border-line bg-bg hover:border-[#3a3a45]"}`}>
            <div className="text-xs font-medium">{c.name}</div>
            <div className="font-mono text-[11px] text-muted">{c.start}–{c.end}</div>
          </button>
        ))}
        <button onClick={onNew} className="rounded-md border border-dashed border-line px-3 text-xs text-muted transition hover:border-accent hover:text-accent">+ New Cut</button>
        {playhead != null && (
          <div className="pointer-events-none absolute bottom-1 top-1 w-0.5 bg-accent shadow-[0_0_8px_#F5C518]" style={{ left: `calc(12px + ${(playhead / total) * 90}%)` }} />
        )}
      </div>
    </footer>
  );
}
