import { useEffect, useRef, useState } from "react";
import type { AgentName, AgentStatus, ChatItem } from "../types";

const AGENTS: AgentName[] = ["director", "scene", "motion", "critic"];

function AgentBadges({ agents }: { agents: Record<AgentName, AgentStatus> }) {
  return (
    <div className="flex items-center gap-1 border-b border-line px-3 py-2">
      {AGENTS.map((a, i) => (
        <div key={a} className="flex items-center gap-1">
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] capitalize transition ${
              agents[a] === "running" ? "animate-pulse border-accent bg-accent/15 text-accent" : agents[a] === "done" ? "border-green-500/30 text-green-400" : "border-line text-muted"
            }`}
          >
            {agents[a] === "done" ? "✓ " : ""}
            {a}
          </span>
          {i < AGENTS.length - 1 && <span className="text-muted">→</span>}
        </div>
      ))}
    </div>
  );
}

function Collapsible({ title, children, defaultOpen = false, tone = "muted" }: { title: string; children: React.ReactNode; defaultOpen?: boolean; tone?: "muted" | "error" }) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="mt-1.5">
      <button onClick={() => setOpen(!open)} className={`flex items-center gap-1 text-[11px] hover:text-fg ${tone === "error" ? "text-red-400" : "text-muted"}`}>
        <span className={`inline-block transition-transform ${open ? "rotate-90" : ""}`}>▸</span> {title}
      </button>
      {open && children}
    </div>
  );
}

const Code = ({ text, error }: { text: string; error?: boolean }) => (
  <pre className={`mt-1 max-h-64 overflow-auto rounded-md border border-line bg-bg p-2.5 font-mono text-[11px] leading-relaxed ${error ? "text-red-300" : "text-[#d4d4d8]"}`}>
    {text.split("\n").map((l, i) => (
      <div key={i}>
        <span className="mr-3 select-none text-[#4b4b57]">{String(i + 1).padStart(2, " ")}</span>
        {l}
      </div>
    ))}
  </pre>
);

function Item({ it }: { it: ChatItem }) {
  switch (it.kind) {
    case "user":
      return <div className="ml-6 animate-fadeUp rounded-lg border border-line bg-[#1b1b21] px-3 py-2 text-sm">{it.text}</div>;
    case "note":
      return (
        <div className={`animate-fadeUp whitespace-pre-wrap font-mono text-[11px] ${it.level === "error" ? "text-red-400" : it.level === "warn" ? "text-accent" : "text-muted"}`}>
          {it.agent && <span className="mr-1 uppercase opacity-70">[{it.agent}]</span>}
          {it.text}
        </div>
      );
    case "plan":
      return (
        <div className="animate-fadeUp rounded-lg border border-line bg-surface p-3">
          <div className="text-[11px] uppercase tracking-wider text-accent">Director's plan</div>
          <div className="mt-1 text-sm font-medium">{it.title}</div>
          <div className="text-xs text-muted">{it.summary}</div>
          <Collapsible title="plan.json"><Code text={it.json} /></Collapsible>
        </div>
      );
    case "tool":
      return (
        <div className="animate-fadeUp rounded-lg border border-line bg-surface p-3">
          <div className="flex items-center gap-2 text-xs">
            <span className={`h-1.5 w-1.5 rounded-full ${it.status === "running" ? "animate-pulse bg-accent" : it.status === "ok" ? "bg-green-500" : "bg-red-500"}`} />
            <span className="font-mono text-fg">{it.tool}</span>
            <span className="rounded bg-bg px-1.5 py-0.5 text-[10px] uppercase text-muted">{it.agent}</span>
            {it.attempt > 0 && <span className="text-[10px] text-accent">retry {it.attempt}</span>}
            {it.mock && <span className="text-[10px] text-muted">mock</span>}
          </div>
          {it.note && <div className="mt-1 text-xs text-muted">{it.note}</div>}
          <Collapsible title={it.code ? "bpy code" : "arguments"}>
            <Code text={it.code ?? it.args} />
          </Collapsible>
          {it.stdout && <Collapsible title="stdout"><Code text={it.stdout} /></Collapsible>}
          {it.error && <Collapsible title="error / traceback" tone="error" defaultOpen><Code text={it.error} error /></Collapsible>}
        </div>
      );
    case "review":
      return (
        <div className={`animate-fadeUp rounded-lg border p-3 text-xs ${it.approved ? "border-green-500/30" : "border-accent/40"}`}>
          <div className="font-medium">Critic: {it.approved ? "approved ✓" : "needs fixes"} {it.score != null && <span className="font-mono text-muted">({it.score}/10)</span>}</div>
          <ul className="mt-1 list-disc pl-4 text-muted">{it.issues.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </div>
      );
  }
}

interface Props {
  items: ChatItem[];
  agents: Record<AgentName, AgentStatus>;
  running: boolean;
  onSend: (text: string) => void;
  onCancel: () => void;
}

export default function ChatPanel({ items, agents, running, onSend, onCancel }: Props) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  useEffect(() => end.current?.scrollIntoView({ behavior: "smooth" }), [items]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if (e.key === "/" && document.activeElement?.tagName !== "TEXTAREA" && document.activeElement?.tagName !== "INPUT") {
        e.preventDefault();
        input.current?.focus();
      }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  const submit = () => {
    const t = text.trim();
    if (!t || running) return;
    onSend(t);
    setText("");
  };

  return (
    <section className="flex min-h-0 flex-col border-r border-line bg-bg">
      <AgentBadges agents={agents} />
      <div className="flex-1 space-y-2.5 overflow-y-auto p-3">
        {items.length === 0 && (
          <div className="mt-10 text-center text-xs text-muted">
            Describe a cut.<br />
            <span className="text-fg/70">"Hero turns, wind in hair, dutch angle, shonen rim light."</span>
            <div className="mt-3"><span className="kbd">/</span> focus · <span className="kbd">⌘↵</span> send</div>
          </div>
        )}
        {items.map((it) => <Item key={it.id} it={it} />)}
        <div ref={end} />
      </div>
      <div className="border-t border-line p-3">
        <textarea
          ref={input}
          value={text}
          rows={3}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && submit()}
          placeholder="Describe the cut…"
          className="w-full resize-none rounded-lg border border-line bg-surface p-3 text-sm outline-none transition focus:border-accent"
        />
        <div className="mt-2 flex justify-end gap-2">
          {running && <button className="btn" onClick={onCancel}>Stop</button>}
          <button className="btn btn-primary" disabled={running || !text.trim()} onClick={submit}>{running ? "Working…" : "Send"} <span className="kbd !border-black/20 !bg-black/10 !text-black/60">⌘↵</span></button>
        </div>
      </div>
    </section>
  );
}
