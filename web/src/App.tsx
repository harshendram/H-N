import { useCallback, useEffect, useState } from "react";
import { api, type World } from "./api";
import adaption from "./logos/adaption.svg";
import { Desk, PROMISE, sceneCode } from "./Desk";
import { Evidence } from "./Evidence";
import { SystemPage } from "./SystemPage";
import { prepare } from "./world/pack";

// The address holds the state, so a recall can be reloaded or shared: #/airline/<recall id> or #/airline/crew/<crew id>
function useRoute(): [string, string | null, string | null, (page: string, recall?: string | null) => void] {
  const read = () => location.hash.replace(/^#\/?/, "").split("/");
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const on = () => setParts(read());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((page: string, recall?: string | null) => { location.hash = `/${page}${recall ? `/${recall}` : ""}`; }, []);
  const crew = parts[1] === "crew" ? parts[2] || null : null;
  return [parts[0] || "airline", crew ? null : parts[1] || null, crew, go];
}

/** Without a graphics chip, the 3D view would be slow. The flat view shows the same. */
function canDraw(): boolean {
  try {
    const gl = document.createElement("canvas").getContext("webgl2", { failIfMajorPerformanceCaveat: true });
    gl?.getExtension("WEBGL_lose_context")?.loseContext();
    return Boolean(gl) && "DecompressionStream" in window;
  } catch { return false; }
}
const able = canDraw();
const keep = (key: string, value: string) => { try { localStorage.setItem(key, value); } catch { /* private window */ } };
const kept = (key: string) => { try { return localStorage.getItem(key); } catch { return null; } };

export type Look = { flat: boolean; able: boolean; note: string | null; setFlat: (v: boolean, note?: string) => void };

function useLook(): Look {
  const [flat, set] = useState(() => !able || kept("view") === "flat"), [note, setNote] = useState<string | null>(null);
  useEffect(() => { const t = note ? window.setTimeout(() => setNote(null), 10_000) : 0; return () => clearTimeout(t); }, [note]);
  return { flat, able, note, setFlat: (v, why) => { set(v); setNote(why ?? null); if (!why) keep("view", v ? "flat" : "3d"); } };
}

const PAGES: Record<string, string> = { airline: "Claims desk", patchdesk: "Patch desk", system: "How it works", evidence: "Evidence" };
const COMPANIES = ["airline", "patchdesk"];

// The scene is large, so its code and models start to load at once, next to the data.
if (able && kept("view") !== "flat" && !/^#\/(evidence|system)/.test(location.hash)) {
  void sceneCode();
  prepare("house.bin", "morning.bin", "robots.bin");
}

export function App() {
  const [asked, recall, crew, go] = useRoute(), page = asked in PAGES ? asked : "airline";
  const [worlds, setWorlds] = useState<World[]>([]);
  const [error, setError] = useState<string | null>(null);
  const look = useLook();
  useEffect(() => {
    let timer = 0;
    const load = () => { api.worlds().then((w) => { setWorlds(w); setError(null); }, (e) => { setError(e.message); timer = window.setTimeout(load, 4000); }); };
    load();
    return () => clearTimeout(timer);
  }, []);
  const world = worlds.find((w) => w.name === page), company = COMPANIES.includes(page);
  return (
    <div className={`page ${company ? "company" : ""} ${company && !look.flat ? "scene" : ""}`}>
      <header className="top">
        <a className="brand" data-glass href="#/airline"><Mark />Amends</a>
        <nav aria-label="Pages" data-glass>
          {Object.entries(PAGES).map(([name, title]) => <a key={name} href={`#/${name}`} aria-current={page === name ? "page" : undefined}>{title}</a>)}
        </nav>
        <Event />
        {company && look.able && <button className="view" data-glass onClick={() => look.setFlat(!look.flat)}>{look.flat ? "3D view" : "Flat view"}</button>}
      </header>
      {error && !company && <p className="error problem" role="alert">{error}</p>}
      {look.note && company && <p className="problem" role="status">{look.note}</p>}
      {company ? world ? <Desk key={world.name} world={world} asked={recall} crew={crew} go={go} look={look} /> : <Waiting flat={look.flat} error={error} />
        : <main className="reading">{page === "system" ? <SystemPage recall={recall} go={go} /> : <Evidence />}<Foot /></main>}
    </div>
  );
}

/** The first words, before the server has answered. They stand where the panel will be. */
function Waiting({ flat, error }: { flat: boolean; error: string | null }) {
  return (
    <div className={`desk ${flat ? "inflat" : "in3d"}`}>
      {!flat && <div className="house" />}
      <main className="sheet glass" data-glass>
        <h1>{PROMISE}</h1>
        {error ? <p className="error" role="alert">{error} This page keeps trying.</p> : <p className="quiet" role="status">Loading the decisions.</p>}
      </main>
    </div>
  );
}

/** What this was built for. The organiser has no logo, so its name is set in type. Adaption Labs is the partner of the event. */
export function Event() {
  return (
    <a className="event" data-glass href="https://zyrelyx-global-ai-hackathon.devpost.com/" target="_blank" rel="noreferrer" aria-label="Built for the Zyrelyx Global AI Hackathon. Event partner: Adaption Labs">
      <span><b>Zyrelyx</b> Global AI Hackathon</span><i /><span className="partner">Partner</span><img src={adaption} alt="Adaption Labs" width="87" height="16" />
    </a>
  );
}

export function Foot() {
  return (
    <footer className="foot">
      <Event />
      <p>Meridian Air is a demo airline, with demo passengers and demo payments. Flights, delays and causes come from the US Department of Transportation, July 2024. Vulnerability records come from the US National Vulnerability Database. This product uses the NVD API but is not endorsed or certified by the NVD.</p>
    </footer>
  );
}

/** A rubber stamp: every decision gets one, and Amends stamps it again. */
export function Mark() {
  return <svg className="mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M16 3a6 6 0 0 0-6 6c0 3.400 2.600 5 2.600 8.500H9a4 4 0 0 0-4 4V24h22v-2.500a4 4 0 0 0-4-4h-3.600C19.400 14 22 12.400 22 9a6 6 0 0 0-6-6Z" /><path className="ink" d="M6 27h20v2.500H6z" /></svg>;
}
