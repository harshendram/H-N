import { useState } from "react";
import { api, ApiError } from "./api";
import { SystemMap } from "./SystemMap";
import { useRecall } from "./useRecall";
import { useSystem } from "./useSystem";

const BREAKS: [string, string][] = [
  ["The worker dies in the middle of a recall", "Its claim on the job ends after 12 seconds. Another place starts from the top, finds the stored answers, and reaches the same result."],
  ["It dies after the bank paid, before noting it", "The order is sent again with the same key. The bank takes each key once."],
  ["The model provider says “too many requests”", "All work pauses for the time the provider asks for. One limit in the database is shared by everybody."],
  ["The provider is down", "A circuit breaker stops new questions. Recalls with stored answers still work."],
  ["A model gives an invalid answer", "It is asked again a few times. After that the decision goes to a person."],
  ["Somebody changes the list while you read it", "Your approval carries a fingerprint of the exact list you saw. If the list has changed, it is refused."],
];
const LIMITS = ["write to the database", "approve or send a payment", "set an amount: code calculates every cent", "read a passenger's words, except for the Reader"];

/** The architecture at work. The visitor sends a real recall through it. */
export function SystemPage({ recall, go }: { recall: string | null; go: (page: string, recall?: string | null) => void }) {
  const live = useRecall(recall), now = useSystem(), [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const r = live.recall, going = Boolean(r) && !live.done;
  const send = async () => {
    setBusy(true);
    setError(null);
    try { go("system", (await api.start({ world: "airline", preset: "outage" })).id); } catch (e) { setError(e instanceof ApiError ? e.message : "Something went wrong."); } finally { setBusy(false); }
  };
  return (
    <>
      <section className="lead">
        <h1>Watch a recall travel through the system</h1>
        <p>This is the running system, not a drawing of it. The numbers come from its database, and a capsule moves only when something really happened.</p>
      </section>
      <section className="card mapcard">
        <SystemMap live={live} now={now} />
        <div className="row">
          {!going && <button className="go" disabled={busy} onClick={send}>{busy ? "Starting…" : r ? "Send another recall" : "Send a recall through"}</button>}
          {going && r?.status === "running" && !live.dead && <button className="kill" onClick={() => api.kill(r.id)}>Stop the worker now</button>}
          {r && live.done && r.status === "review" && <a className="button" href={`#/${r.world}/${r.id}`}>See whom it found</a>}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {live.error && <p className="error" role="alert">{live.error}</p>}
      </section>
      <div className="two">
        <section>
          <h2>When something breaks</h2>
          <dl className="breaks">{BREAKS.map(([q, a]) => <div key={q}><dt>{q}</dt><dd>{a}</dd></div>)}</dl>
        </section>
        <section>
          <h2>What no agent can do</h2>
          <ul className="never">{LIMITS.map((l) => <li key={l}>{l}</li>)}</ul>
          <h2>Why a crash changes nothing</h2>
          <p>A recall is a pure function of two things that never change: the ledger, and the stored answers. Running it again gives the same people and the same amounts. There is no half-finished state to repair.</p>
          <p><a href="#/evidence">How well does it find the right people?</a></p>
        </section>
      </div>
    </>
  );
}
