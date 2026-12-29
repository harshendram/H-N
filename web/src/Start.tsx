import { useEffect, useState } from "react";
import { api, ApiError, count, type Correction, type Source, type World } from "./api";
import { Diff } from "./Diff";

type Props = { world: World; onStart: (id: string) => void; choice?: string; onChoose?: (c: Correction) => void }; // with `onChoose`, only the chosen card is open

/** Choose a ready-made correction, or change a sentence of the rules yourself. */
export function Start({ world, onStart, choice, onChoose }: Props) {
  const [mode, setMode] = useState<"ready" | "own">("ready");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [crash, setCrash] = useState(false);

  const start = async (key: string, ask: Omit<Parameters<typeof api.start>[0], "world">) => {
    setBusy(key);
    setError(null);
    try {
      onStart((await api.start({ world: world.name, crash, ...ask })).id);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(null);
    }
  };

  return (
    <section className="start">
      <div className="switch" role="tablist" aria-label="Kind of correction">
        <button role="tab" aria-selected={mode === "ready"} onClick={() => setMode("ready")}>Pick a known mistake</button>
        <button role="tab" aria-selected={mode === "own"} onClick={() => setMode("own")}>Change a rule yourself</button>
      </div>
      <label className="tick-box">
        <input type="checkbox" checked={crash} onChange={(e) => setCrash(e.target.checked)} />
        Kill the worker halfway, to see whether the result survives
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {mode === "ready" ? (
        <ol className={onChoose ? "choices" : "cards"}>
          {world.corrections.map((c) => onChoose && c.key !== choice ? <li key={c.key}><button className="choice" onClick={() => onChoose(c)}>{c.title}</button></li> : (
            <li key={c.key} className="open">
              <h3>{c.title}</h3>
              <p>{c.story}</p>
              <Diff before={c.find} after={c.replace} near={60} />
              {c.edits > 1 && <p className="quiet">And {c.edits - 1} more like this one.</p>}
              <button className="go" disabled={busy !== null} onClick={() => start(c.key, { preset: c.key })}>
                {busy === c.key ? "Starting…" : "Recall these decisions"}
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <Own world={world} busy={busy !== null} onError={setError} start={(ask) => start("own", ask)} />
      )}
    </section>
  );
}

type OwnProps = {
  world: World; busy: boolean; onError: (e: string | null) => void;
  start: (ask: { source_id: string; version: number; body: string; people: number }) => void;
};

function Own({ world, busy, onError, start }: OwnProps) {
  const [sources, setSources] = useState<Source[]>([]);
  const [at, setAt] = useState(0);
  const [text, setText] = useState("");
  const [people, setPeople] = useState(15);
  const [report, setReport] = useState("");
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState<string | null>(null);
  const source = sources[at];

  useEffect(() => {
    api.sources(world.name).then((s) => {
      const first = Math.max(0, s.findIndex((x) => x.id === "policy/expenses"));
      setSources(s);
      setAt(first);
      setText(s[first]?.body ?? "");
    }, (e) => onError(e.message));
  }, [world.name, onError]);

  const pick = (i: number) => { setAt(i); setText(sources[i]?.body ?? ""); setReason(null); };
  const ask = async () => {
    setAsking(true);
    onError(null);
    try {
      const s = await api.scope(world.name, report);
      const i = sources.findIndex((x) => x.id === s.source_id && x.version === s.version);
      setAt(i);
      setText(s.body);
      setReason(s.reason);
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setAsking(false);
    }
  };

  if (!source) return <p className="quiet">Loading the rules…</p>;
  const changed = text.trim() !== source.body && text.trim().length > 0;
  return (
    <div className="own">
      <form onSubmit={(e) => { e.preventDefault(); void ask(); }}>
        <label htmlFor="report">Say what was wrong, and an agent finds the sentence</label>
        <div className="row">
          <input id="report" value={report} maxLength={800} onChange={(e) => setReport(e.target.value)}
            placeholder={world.money ? "Meals should have been paid after 2 hours, not 4" : "High severity should always be patched within 24 hours"} />
          <button disabled={asking || report.trim().length < 8}>{asking ? "Looking…" : "Find it"}</button>
        </div>
      </form>
      <div className="pair">
        <div>
          <label htmlFor="source">Or edit a document directly</label>
          <select id="source" value={at} onChange={(e) => pick(Number(e.target.value))}>
            {sources.map((s, i) => <option key={`${s.id}${s.version}`} value={i}>{s.title} (read {s.readers} times)</option>)}
          </select>
          <textarea aria-label="Document text" value={text} maxLength={4000} rows={10} onChange={(e) => setText(e.target.value)} />
        </div>
        <div>
          <h3>Your correction</h3>
          {changed ? <Diff before={source.body} after={text.trim()} near={220} /> : <p className="quiet">Nothing changed yet.</p>}
          {reason && <p className="quiet">The agent's reason: {reason}</p>}
          <label htmlFor="people">Try it on {count(people, ...world.who)}, picked at random</label>
          <input id="people" type="range" min={10} max={Math.min(80, world.people)} step={5} value={Math.min(people, world.people)} onChange={(e) => setPeople(Number(e.target.value))} />
          <button className="go" disabled={!changed || busy}
            onClick={() => start({ source_id: source.id, version: source.version, body: text.trim(), people })}>
            {busy ? "Starting…" : "See who would be affected"}
          </button>
          <p className="quiet">These are new questions for the model. {people} {world.who[1]} take about {count(Math.ceil(people / 10), "minute")}, and results appear as they come in.</p>
        </div>
      </div>
    </div>
  );
}
