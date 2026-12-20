import { useEffect, useState } from "react";
import type { Frame } from "../types";

interface Props {
  frames: Frame[];
  mock: boolean;
  fps: number;
  onRefresh: () => void;
}

const src = (f: Frame) => `data:${f.mime};base64,${f.data}`;

export default function FramePreview({ frames, mock, fps, onRefresh }: Props) {
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => setIdx(0), [frames]);
  useEffect(() => {
    if (!playing || frames.length < 2) return;
    // Keyframe flipbook: hold each captured pose ~ on twos.
    const t = setInterval(() => setIdx((i) => (i + 1) % frames.length), (1000 / fps) * 6);
    return () => clearInterval(t);
  }, [playing, frames.length, fps]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const tag = (document.activeElement?.tagName ?? "").toLowerCase();
      if (tag === "textarea" || tag === "input") return;
      if (e.code === "Space") { e.preventDefault(); setPlaying((p) => !p); }
      if (e.key === "ArrowRight") setIdx((i) => Math.min(frames.length - 1, i + 1));
      if (e.key === "ArrowLeft") setIdx((i) => Math.max(0, i - 1));
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [frames.length]);

  const cur = frames[idx];

  return (
    <section className="flex min-h-0 flex-col bg-bg">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-line px-3">
        <span className="text-[11px] uppercase tracking-wider text-muted">Contact sheet {mock && frames.length > 0 && <span className="ml-2 text-accent">mock</span>}</span>
        <div className="flex items-center gap-2">
          <span className="font-mono text-xs text-muted">{cur ? `F${String(cur.frame).padStart(3, "0")}` : "F---"}</span>
          <button className="btn" disabled={frames.length < 2} onClick={() => setPlaying(!playing)}>{playing ? "❚❚ Pause" : "▶ Play"} <span className="kbd">Space</span></button>
          <button className="btn" onClick={onRefresh}>⟳ Refresh Preview</button>
        </div>
      </div>

      {frames.length === 0 ? (
        <div className="flex flex-1 items-center justify-center text-xs text-muted">No frames yet. Send a prompt or Refresh Preview.</div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col gap-3 p-3">
          <div className="flex min-h-0 flex-1 items-center justify-center rounded-lg border border-line bg-black">
            <img src={src(cur)} alt={`Frame ${cur.frame}`} className="max-h-full max-w-full object-contain" />
          </div>
          <input
            type="range" min={0} max={frames.length - 1} value={idx}
            onChange={(e) => { setPlaying(false); setIdx(Number(e.target.value)); }}
            className="w-full accent-[#F5C518]" aria-label="Scrub frames"
          />
          <div className="grid grid-cols-5 gap-2">
            {frames.map((f, i) => (
              <button key={f.frame} onClick={() => { setPlaying(false); setIdx(i); }}
                className={`relative overflow-hidden rounded-md border transition hover:scale-[1.03] ${i === idx ? "border-accent" : "border-line"}`}>
                <img src={src(f)} alt="" className="aspect-video w-full object-cover" />
                <span className="absolute bottom-0.5 right-1 rounded bg-black/70 px-1 font-mono text-[10px]">{f.frame}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
