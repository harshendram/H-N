import { useState } from "react";
import { api, ApiError } from "./api";
import { Face } from "./Crew";
import adaption from "./logos/adaption.svg";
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
const CREW: [who: string, name: string, does: string, guard: string][] = [
  ["investigator", "Investigator", "Starts from a complaint in plain words. Searches documents, opens cases, tests an edit on one person, and then proposes or declines. At most ten turns.", "Its edit must fit the text exactly, its reason must be a word-for-word quote, and the edit must have been tested."],
  ["challenger", "Challenger", "Argues against the finished recall and names decisions that deserve a second look.", "Its picks are replayed in full. What it believes does not count."],
  ["examiner", "Examiner", "Explains to the reviewer why a case did not settle.", "It may not recommend an outcome."],
  ["correspondent", "Correspondent", "Writes one letter for everybody in a group.", "Names and amounts are blanks that code fills in. A number in the text is refused."],
  ["proofreader", "Proofreader", "Sends the letter back until it says only what the facts support.", "After three drafts the loop stops and a person writes it."],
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
      <section className="card">
        <h2>The recall crew: five agents that turn a complaint into a proven correction</h2>
        <p>Agents decide what to look at, what to doubt and what to write. Code decides who works when, what counts as proof and when to stop.</p>
        <ul className="members">{CREW.map(([who, name, does, guard]) => <li key={who}><Face who={who} /><h3>{name}</h3><p>{does}</p><p className="guard"><Face who="code" />{guard}</p></li>)}</ul>
        <p>Every step is one line in Postgres, under a key that depends only on the work. If a worker dies, another one reads the log, skips what is done and goes on. While the recall engine runs, the crew holds no worker at all.</p>
        <div className="row"><a className="button go" href="#/airline">Report a mistake</a></div>
      </section>
      <div className="two">
        <section>
          <h2>A second model family: <img className="partner-logo" src={adaption} alt="Adaption Labs" width="130" height="24" /></h2>
          <p>Models of one family share their blind spots, so the two agents that check others can ask a model from another family. The connection to Adaption Labs is built and tested. {now?.adaption ? "It is switched on: the crew's log shows which model gave each answer. If it does not answer, Azure does." : "It is ready and waits for a key. Until then Azure answers, and the crew's log shows that for every line."}</p>
          <p>A finished recall is also training data: each question that agents got wrong, with the answer they should have given. Download it for any recall, or send it to Adaptive Data.</p>
        </section>
        <section>
          <h2>Other agents can use it too</h2>
          <p>Amends is an MCP server. Another agent can search the documents, open a case, report a mistake, follow the crew and read the result. It cannot approve anything, because that tool does not exist.</p>
          <pre className="code">claude mcp add --transport http amends {import.meta.env.VITE_API || location.origin}/mcp</pre>
        </section>
      </div>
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
