import { useCallback, useEffect, useMemo, useState } from "react";
import { api, count, money, type Audit, type Decision, type World } from "./api";
import { Diff } from "./Diff";
import { Evidence } from "./Evidence";
import { Field, Legend, markOf, type Mark } from "./Field";
import { PersonPanel } from "./PersonPanel";
import { RemedyList } from "./Remedy";
import { Start } from "./Start";
import { useRecall } from "./useRecall";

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

export function App() {
  const [page, recall, go] = useRoute();
  const [worlds, setWorlds] = useState<World[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.worlds().then(setWorlds, (e) => setError(e.message)); }, []);
  const world = worlds.find((w) => w.name === page);
  return (
    <>
      <header className="top">
        <a className="brand" href="#/airline">Amends</a>
        <nav aria-label="Pages">
          {worlds.map((w) => <a key={w.name} href={`#/${w.name}`} aria-current={page === w.name ? "page" : undefined}>{SHORT[w.name] ?? w.title}</a>)}
          <a href="#/evidence" aria-current={page === "evidence" ? "page" : undefined}>Evidence</a>
        </nav>
      </header>
      <main>
        {error && <p className="error" role="alert">{error}</p>}
        {page === "evidence" ? <Evidence /> : world && <Desk key={world.name} world={world} recall={recall} go={go} />}
      </main>
      <footer className="foot">
        <p>The airline, its passengers and all payments are invented. Flights, delays and causes come from the US Department of Transportation, July 2024. Vulnerability records come from the US National Vulnerability Database. This product uses the NVD API but is not endorsed or certified by the NVD.</p>
      </footer>
    </>
  );
}

const SHORT: Record<string, string> = { airline: "Claims desk", patchdesk: "Patch desk" };
const INTRO: Record<string, string> = {
  airline: "Four AI agents decided these airline claims in July. One of the documents they relied on was wrong. Who was harmed, and what are they owed?",
  patchdesk: "AI agents decided which security holes to fix first. Then the official severity scores were corrected. Which decisions no longer hold?",
};

function Desk({ world, recall, go }: { world: World; recall: string | null; go: (p: string, r?: string | null) => void }) {
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [missing, setMissing] = useState<"loading" | "failed" | null>("loading");
  const [who, setWho] = useState<string | null>(null);
  const live = useRecall(recall);
  useEffect(() => {
    let stop = false, timer = 0;
    const load = (tries: number) => {
      api.decisions(world.name).then(
        (d) => { if (!stop) { setDecisions(d); setMissing(null); } },
        () => { if (!stop) { setMissing(tries > 1 ? "failed" : "loading"); timer = window.setTimeout(() => load(tries + 1), Math.min(8000, 700 * 2 ** tries)); } },
      );
    };
    load(0);
    return () => { stop = true; clearTimeout(timer); };
  }, [world.name]);
  useEffect(() => { if (recall) document.getElementById("result")?.scrollIntoView({ block: "start" }); }, [recall]);

  const counts = useMemo(() => {
    const c: Record<Mark, number> = { waiting: 0, same: 0, direct: 0, knock_on: 0, person: 0 };
    for (const d of decisions) c[markOf(live.settled.get(d[0]))]++;
    return c;
  }, [decisions, live.settled]);
  const r = live.recall, stats = r?.stats;
  const running = r?.status === "queued" || r?.status === "running";

  return (
    <>
      <section className="lead">
        <h1>When a fact turns out to be wrong, find every AI decision it spoiled. Then make it right.</h1>
        <p>{INTRO[world.name]}</p>
      </section>
      <div id="result" className="board">
        <div className="boardhead">
          <h2>{r ? r.title : `${count(world.decisions, "decision")} about ${count(world.people, ...world.who)}`}</h2>
          {r && <button className="again" onClick={() => go(world.name)}>Start over</button>}
        </div>
        {r && <Diff before={r.source.before} after={r.source.after} />}
        {r && r.source.edits > 1 && <p className="quiet">This is one of {r.source.edits} corrected documents in this recall.</p>}
        {missing && <p className={missing === "failed" ? "error" : "quiet loading"} role="status">{missing === "failed" ? "The decisions could not be loaded. Trying again." : "Loading the decisions."}</p>}
        {!missing && <Field decisions={decisions} settled={live.settled} inScope={Boolean(r)} chosen={who} onPick={setWho} />}
        {r && !missing && <Legend counts={counts} />}
        {r && (
          <div className="status" role="status">
            {live.error && <p className="error">{live.error}</p>}
            {r.status === "failed" ? <p className="error">{FAILED[r.error ?? ""] ?? FAILED.internal}</p>
              : r.status === "queued" ? <p>{r.ahead ? `Waiting for ${count(r.ahead, "other recall")}.` : "Waiting for a worker."}</p>
              : !live.done ? <p>Wave {live.wave || 1}. Asked the model {count(Math.max(live.asked, running ? r.asked : 0), "new question")}, reused {count(live.reused, "stored answer")}.</p>
              : stats?.seconds !== undefined && (
                <p>Finished in {took(stats.seconds)} with {count(stats.asked!, "new question")} and {count(stats.reused!, "stored answer")}.
                  {r.people ? ` Tried on ${count(r.people, ...world.who)}.` : ""} At most about {Math.round(stats.fdr! * 100)}% of the changed decisions should be there by chance.</p>)}
            {running && r.purpose === "visitor" && <button className="kill" onClick={() => api.kill(r.id)}>Kill the worker</button>}
            {live.log.length > 1 && <ul className="log">{live.log.map((l, i) => <li key={i}>{l}</li>)}</ul>}
          </div>
        )}
      </div>
      {!r && !recall && <Start world={world} onStart={(id) => go(world.name, id)} />}
      {r?.status === "review" && live.done && (
        <section className="results">
          <h2>{stats?.owed && world.money ? <>{count(stats.people_owed!, "person is", "people are")} owed {money(stats.owed)}</>
            : stats?.owed ? <>{count(stats.owed, "case")} must be reopened for {count(stats.people_owed!, ...world.who)}</>
            : counts.direct + counts.knock_on ? `${count(counts.direct + counts.knock_on, "decision")} would have been different` : "Nothing to put right"}</h2>
          {stats?.audit && <AuditNote audit={stats.audit} />}
          <p><a href={`/api/recalls/${r.id}/report.csv`} download>Download every checked decision with its evidence (CSV)</a></p>
          <RemedyList recall={r.id} world={world} open={r.purpose === "visitor"} onPick={setWho} />
        </section>
      )}
      {who && r && <PersonPanel recall={r.id} world={world} who={who} onClose={() => setWho(null)} />}
    </>
  );
}

const took = (s: number) => (s < 100 ? count(Math.round(s), "second") : count(Math.round(s / 60), "minute"));

const FAILED: Record<string, string> = {
  budget: "Today's model budget is used up. The ready-made corrections still work, because their answers are stored.",
  provider: "The model provider is not answering right now. Please try again in a few minutes.",
  no_key: "This copy has no model key, so it cannot ask new questions. The ready-made corrections work, because their answers are stored.",
  internal: "This recall failed. Please start it again.",
};

function AuditNote({ audit: a }: { audit: Audit }) {
  const people = a.challenger?.picked.length ?? 0;
  return (
    <details className="audit">
      <summary>How do we know that nobody was missed?</summary>
      <ul>
        <li><b>The record is complete.</b> We rebuilt {a.rebuilt.exact.toLocaleString("en-US")} of {a.rebuilt.steps.toLocaleString("en-US")} recorded model requests from the graph, letter for letter. Nothing reached an agent that the graph does not show.</li>
        <li><b>A random check.</b> {a.checked} of the {a.pile} decisions that we called unaffected were replayed in full. Missed: {a.missed.length}. With 95% confidence, at most {(a.upper_share * 100).toFixed(1)}% of them were missed.</li>
        {a.challenger && <li><b>An opponent.</b> A stronger model argued against the result and named {count(people, "decision")} to check again. Replaying them found {a.challenger.missed.length} that we had missed.</li>}
      </ul>
    </details>
  );
}
