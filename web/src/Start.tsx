import { useEffect, useState, type ReactNode } from "react";
import { api, ApiError, count, type Correction, type Source, type World } from "./api";
import { Diff } from "./Diff";

/** One real person or team from the stored results, so that the first sentence is about somebody. Checked by web/test/story.mjs. */
export const STORY: Record<string, { step: string; name: string; text: ReactNode; hello: ReactNode; button: string }> = {
  "airline/outage": {
    step: "c247/adjudicator", name: "Samir Quintero", button: "Recall that bulletin",
    hello: <>Hello, I am Remy. Samir Quintero had receipts for $561.72, and four AI agents refused to pay. Shall we find out why?</>,
    text: <>Samir Quintero's flight was cancelled. The receipts for meals and a hotel came to $561.72. The AI agents refused both, because a bulletin they had read was wrong. <b>Samir is owed $490.</b></>,
  },
  "patchdesk/december": {
    step: "v028/triage", name: "Payroll team 1", button: "Recall these scores",
    hello: <>Hello, I am Remy. Payroll team 1 had a dangerous hole in its portal, and two AI agents gave it a whole week. Shall we find out why?</>,
    text: <>AI agents told Payroll team 1 to patch a hole in its portal this week. Then the official severity score was corrected. <b>It had to be patched within 24 hours.</b></>,
  },
};

type Props = { world: World; tour: boolean; onStart: (id: string) => void; choice: string; onChoose: (c: Correction | null) => void };

/** One list: the known mistakes, and last a mistake of the visitor's own. The chosen one is open. */
export function Start({ world, tour, onStart, choice, onChoose }: Props) {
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
  const survive = (
    <label className="tick-box">
      <input type="checkbox" checked={crash} onChange={(e) => setCrash(e.target.checked)} />
      Kill the worker halfway, to see whether the result survives
    </label>
  );

  return (
    <section className="start">
      {error && <p className="error" role="alert">{error}</p>}
      <ol className="choices">
        {world.corrections.map((c) => {
          const story = STORY[`${world.name}/${c.key}`];
          return tour || c.key !== choice ? <li key={c.key}><button className="choice" onClick={() => onChoose(c)}>{c.title}</button></li> : (
            <li key={c.key} className="open">
              <h2>{c.title}</h2>
              <p>{story?.text ?? c.story}</p>
              <Diff before={c.find} after={c.replace} near={60} />
              {c.edits > 1 && <p className="quiet">And {c.edits - 1} more corrected documents like this one.</p>}
              <button className="go" disabled={busy !== null} onClick={() => start(c.key, { preset: c.key })}>
                {busy === c.key ? "Starting…" : story?.button ?? "Recall these decisions"}
              </button>
              {survive}
            </li>
          );
        })}
        {tour || choice !== "own" ? <li><button className="choice" onClick={() => onChoose(null)}>Change a rule yourself</button></li> : (
          <li className="open">
            <h2>Change a rule yourself</h2>
            <p>Here nothing is prepared. The model really answers new questions while you watch.</p>
            <Own world={world} busy={busy !== null} onError={setError} start={(ask) => start("own", ask)} />
            {survive}
          </li>
        )}
      </ol>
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
        <input id="report" value={report} maxLength={800} onChange={(e) => setReport(e.target.value)}
          placeholder={world.money ? "Meals should have been paid after 2 hours, not 4" : "High severity should always be patched within 24 hours"} />
        <button disabled={asking || report.trim().length < 8}>{asking ? "Looking…" : "Find the sentence"}</button>
      </form>
      <div>
        <label htmlFor="source">Or edit a document directly</label>
        <select id="source" value={at} onChange={(e) => pick(Number(e.target.value))}>
          {sources.map((s, i) => <option key={`${s.id}${s.version}`} value={i}>{s.title} (read {s.readers} times)</option>)}
        </select>
        <textarea aria-label="Document text" value={text} maxLength={4000} rows={8} onChange={(e) => setText(e.target.value)} />
      </div>
      <div>
        <h3>Your correction</h3>
        {changed ? <Diff before={source.body} after={text.trim()} near={220} /> : <p className="quiet">Nothing changed yet.</p>}
        {reason && <p className="quiet">The agent's reason: {reason}</p>}
      </div>
      <div>
        <label htmlFor="people">Try it on {count(people, ...world.who)}, picked at random</label>
        <input id="people" type="range" min={10} max={Math.min(80, world.people)} step={5} value={Math.min(people, world.people)} onChange={(e) => setPeople(Number(e.target.value))} />
        <p className="quiet">These are new questions for the model. {people} {world.who[1]} take about {count(Math.ceil(people / 10), "minute")}, and results appear as they come in.</p>
      </div>
      <button className="go" disabled={!changed || busy} onClick={() => start({ source_id: source.id, version: source.version, body: text.trim(), people })}>
        {busy ? "Starting…" : "See who would be affected"}
      </button>
    </div>
  );
}
