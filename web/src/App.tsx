import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { api, type World } from "./api";
import { Desk, hallCode, PROMISE } from "./Desk";
import { Evidence } from "./Evidence";
import { prepare } from "./world/pack";

// The address holds the state, so a recall can be reloaded or shared: #/airline/<recall id>
function useRoute(): [string, string | null, (page: string, recall?: string | null) => void] {
  const read = () => location.hash.replace(/^#\/?/, "").split("/");
  const [parts, setParts] = useState(read);
  useEffect(() => {
    const on = () => setParts(read());
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  const go = useCallback((page: string, recall?: string | null) => { location.hash = `/${page}${recall ? `/${recall}` : ""}`; }, []);
  return [parts[0] || "airline", parts[1] || null, go];
}

/** Without a graphics chip, the hall would be slow. The plain view shows the same. */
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
const dark = matchMedia("(prefers-color-scheme: dark)");

export type Look = { plain: boolean; night: boolean; able: boolean; note: string | null; setPlain: (v: boolean, note?: string) => void; setNight: (v: boolean) => void };

function useLook(): Look {
  const [plain, set] = useState(() => !able || kept("view") === "plain"), [note, setNote] = useState<string | null>(null);
  const system = useSyncExternalStore((f) => { dark.addEventListener("change", f); return () => dark.removeEventListener("change", f); }, () => dark.matches);
  const [chosen, choose] = useState(() => kept("light")), night = chosen ? chosen === "night" : system;
  useEffect(() => { document.documentElement.style.colorScheme = night ? "dark" : "light"; }, [night]);
  return {
    plain, night, able, note,
    setPlain: (v, why) => { set(v); setNote(why ?? null); if (!why) keep("view", v ? "plain" : "hall"); },
    setNight: (v) => { choose(v ? "night" : "day"); keep("light", v ? "night" : "day"); },
  };
}

const SHORT: Record<string, string> = { airline: "Claims desk", patchdesk: "Patch desk" };

// The hall is large, so its code and models start to load at once, next to the data.
if (able && kept("view") !== "plain" && !location.hash.startsWith("#/evidence")) {
  void hallCode();
  prepare("hall.bin", (kept("light") ?? (dark.matches ? "night" : "day")) === "night" ? "night.bin" : "day.bin", location.hash.startsWith("#/patchdesk") ? "freight.bin" : "suitcases.bin");
}

export function App() {
  const [asked, recall, go] = useRoute(), page = asked in SHORT || asked === "evidence" ? asked : "airline";
  const [worlds, setWorlds] = useState<World[]>([]);
  const [error, setError] = useState<string | null>(null);
  const look = useLook();
  useEffect(() => {
    let timer = 0;
    const load = () => { api.worlds().then((w) => { setWorlds(w); setError(null); }, (e) => { setError(e.message); timer = window.setTimeout(load, 4000); }); };
    load();
    return () => clearTimeout(timer);
  }, []);
  const world = worlds.find((w) => w.name === page), hall = page !== "evidence" && !look.plain;

  const top = (
    <header className="top">
      <a className="brand" href="#/airline">Amends</a>
      <nav aria-label="Pages">
        {Object.entries(SHORT).map(([name, title]) => <a key={name} href={`#/${name}`} aria-current={page === name ? "page" : undefined}>{title}</a>)}
        <a href="#/evidence" aria-current={page === "evidence" ? "page" : undefined}>Evidence</a>
        {!hall && page !== "evidence" && look.able && <button className="plainly" onClick={() => look.setPlain(false)}>Show the hall</button>}
      </nav>
    </header>
  );
  const foot = (
    <footer className="foot">
      <p>The airline, its passengers and all payments are invented. Flights, delays and causes come from the US Department of Transportation, July 2024. Vulnerability records come from the US National Vulnerability Database. This product uses the NVD API but is not endorsed or certified by the NVD.</p>
    </footer>
  );
  const problem = error && <p className="error" role="alert">{error}</p>;
  if (hall) return world ? <Desk world={world} recall={recall} go={go} look={look} top={top} foot={foot} /> : <><div className="hall" /><main className="sheet">{top}{!recall && <section className="lead"><h1>{PROMISE}</h1></section>}{problem}</main></>;
  return (
    <>
      {top}
      <main>
        {problem}
        {look.note && <p className="quiet" role="status">{look.note}</p>}
        {page === "evidence" ? <Evidence /> : world && <Desk key={world.name} world={world} recall={recall} go={go} look={look} />}
      </main>
      {foot}
    </>
  );
}
