import { useCallback, useEffect, useMemo, useState } from "react";
import ChatPanel from "./components/ChatPanel";
import FramePreview from "./components/FramePreview";
import SettingsModal from "./components/SettingsModal";
import ShotStrip from "./components/ShotStrip";
import TopBar from "./components/TopBar";
import { loadSettings, saveSettings, useSakuga } from "./useSakuga";
import type { Cut, Settings } from "./types";

export default function App() {
  const { state, status, wsUp, usage, send, cancel, revert, refreshPreview } = useSakuga();
  const [settings, setSettings] = useState<Settings>(loadSettings);
  const [showSettings, setShowSettings] = useState(false);
  const [cuts, setCuts] = useState<Cut[]>([{ id: 1, name: "Cut 01", start: 1, end: 24 }]);
  const [activeId, setActiveId] = useState(1);
  const activeModel = settings.model || (settings.provider === "gemini" ? "gemini-3.5-flash-lite" : "");
  const active = useMemo(() => cuts.find((c) => c.id === activeId) ?? cuts[0], [cuts, activeId]);

  const newCut = useCallback(() => {
    setCuts((cs) => {
      const last = cs[cs.length - 1];
      const id = last.id + 1;
      const c = { id, name: `Cut ${String(id).padStart(2, "0")}`, start: last.end + 1, end: last.end + 24 };
      setActiveId(id);
      return [...cs, c];
    });
  }, []);

  const doRefresh = useCallback(() => {
    const n = 5;
    const fr = Array.from(new Set(Array.from({ length: n }, (_, i) => Math.round(active.start + ((active.end - active.start) * i) / (n - 1)))));
    void refreshPreview(fr);
  }, [active, refreshPreview]);

  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key === ",") { e.preventDefault(); setShowSettings(true); }
      if (mod && e.key.toLowerCase() === "z" && document.activeElement?.tagName !== "TEXTAREA") { e.preventDefault(); void revert(); }
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [revert]);

  return (
    <div className="flex h-full flex-col">
      <TopBar status={status} wsUp={wsUp} providerLabel={`${settings.provider}${settings.model ? ` · ${settings.model}` : ""}`} activeModel={activeModel} usage={usage[activeModel]} onOpenSettings={() => setShowSettings(true)} onRevert={() => void revert()} />
      <main className="grid min-h-0 flex-1 grid-cols-[400px_1fr]">
        <ChatPanel items={state.items} agents={state.agents} running={state.running} onSend={(t) => send(t, active, settings)} onCancel={cancel} />
        <FramePreview frames={state.frames} mock={state.framesMock} fps={24} onRefresh={doRefresh} />
      </main>
      <ShotStrip cuts={cuts} activeId={active.id} playhead={null} onSelect={setActiveId} onNew={newCut} />
      <SettingsModal open={showSettings} settings={settings} onClose={() => setShowSettings(false)} onSave={(s) => { setSettings(s); saveSettings(s); }} />
    </div>
  );
}
