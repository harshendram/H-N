import { lazy, Suspense, useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import type { Look } from "./App";
import { api, count, money, type Audit, type Correction, type Decision, type Remedies, type World as Company } from "./api";
import { Diff } from "./Diff";
import { Field, Legend, markOf, type Mark } from "./Field";
import { PersonPanel } from "./PersonPanel";
import { RemedyList } from "./Remedy";
import { Start } from "./Start";
import { useRecall } from "./useRecall";
import type { View } from "./world/stage";
import { board } from "./world/words";

/** Loads the code of the hall. If that fails, for example on a bad connection, the visitor gets the plain view. */
export const hallCode = (): Promise<{ default: typeof import("./world/World").default }> => import("./world/World").catch(() => ({ default: NoHall }));
const World = lazy(hallCode);
function NoHall({ onFail }: { onFail: (why: "broken") => void }) {
  useEffect(() => onFail("broken"), []);
  return <></>;
}

const INTRO: Record<string, string> = {
  airline: "Four AI agents decided these airline claims in July. One of the documents they relied on was wrong. Who was harmed, and what are they owed?",
  patchdesk: "AI agents decided which security holes to fix first. Then the official severity scores were corrected. Which decisions no longer hold?",
};
export const PROMISE = "When a fact turns out to be wrong, find every AI decision it spoiled. Then make it right.";
const FAILED: Record<string, string> = {
  budget: "Today's model budget is used up. The ready-made corrections still work, because their answers are stored.",
  provider: "The model provider is not answering right now. Please try again in a few minutes.",
  no_key: "This copy has no model key, so it cannot ask new questions. The ready-made corrections work, because their answers are stored.",
  internal: "This recall failed. Please start it again.",
};
const took = (s: number) => (s < 100 ? count(Math.round(s), "second") : count(Math.round(s / 60), "minute"));

function useWidth(): number {
  return useSyncExternalStore((f) => { addEventListener("resize", f); return () => removeEventListener("resize", f); }, () => innerWidth);
}

type Props = { world: Company; recall: string | null; go: (p: string, r?: string | null) => void; look: Look; top?: ReactNode; foot?: ReactNode };

/** One company's decisions and one recall of them, either in the hall or as a plain page. */
export function Desk({ world, recall, go, look, top, foot }: Props) {
  const [loaded, setLoaded] = useState<{ of: string; list: Decision[] }>({ of: "", list: [] });
  const [missing, setMissing] = useState<"loading" | "failed" | null>("loading");
  const [who, setWho] = useState<string | null>(null);
  const live = useRecall(recall), inHall = !look.plain;
  useEffect(() => {
    let stop = false, timer = 0;
    setMissing("loading");
    const load = (tries: number) => {
      api.decisions(world.name).then(
        (d) => { if (!stop) { setLoaded({ of: world.name, list: d }); setMissing(null); } },
        () => { if (!stop) { setMissing(tries > 1 ? "failed" : "loading"); timer = window.setTimeout(() => load(tries + 1), Math.min(8000, 700 * 2 ** tries)); } },
      );
    };
    load(0);
    return () => { stop = true; clearTimeout(timer); };
  }, [world.name]);
  const decisions = useMemo(() => (loaded.of === world.name ? loaded.list : []), [loaded, world.name]);
  useEffect(() => {
    setWho(null);
    if (inHall) { scrollTo(0, 0); document.querySelector(".sheet")?.scrollTo(0, 0); }
    else if (recall) document.getElementById("result")?.scrollIntoView({ block: "start" });
  }, [recall, inHall, world.name]);

  const marks = useMemo(() => decisions.map((d) => markOf(live.settled.get(d[0]))), [decisions, live.settled]);
  const counts = useMemo(() => {
    const c: Record<Mark, number> = { waiting: 0, same: 0, direct: 0, knock_on: 0, person: 0 };
    for (const m of marks) c[m]++;
    return c;
  }, [marks]);
  const r = live.recall?.id === recall ? live.recall : null, stats = r?.stats;
  const running = r?.status === "queued" || r?.status === "running";

  // What only the hall needs
  const [choice, setChoice] = useState<Correction | null>(world.corrections[0] ?? null), [touched, setTouched] = useState(false);
  const [moving, setMoving] = useState(false), [reveal, setReveal] = useState(false), [opened, setOpened] = useState(false), [skip, setSkip] = useState(0);
  const [remedies, setRemedies] = useState<Remedies | null>(null);
  useEffect(() => { setChoice(world.corrections[0] ?? null); setTouched(false); }, [world]);
  useEffect(() => {
    setReveal(false); setOpened(false); setMoving(false); setRemedies(null);
    if (!r?.id) return;
    const a = setTimeout(() => setReveal(true), 900), b = setTimeout(() => setOpened(true), 2900);
    return () => { clearTimeout(a); clearTimeout(b); };
  }, [r?.id]);
  const shown = live.done && !moving && (!inHall || opened); // the result is told once every suitcase has arrived
  const paid = useMemo(() => new Set((remedies?.groups ?? []).filter((g) => g.group !== "no_payment" && g.group !== "needs_person").flatMap((g) => g.people.filter((p) => p.state === "paid").map((p) => p.id))), [remedies]);
  const lines = useMemo(() => board({ world, choice, recall: r, counts, dead: live.dead, attempt: live.attempt, shown, remedies, reveal }), [world, choice, r, counts, live.dead, live.attempt, shown, remedies, reveal]);
  const view: View = !r ? (touched ? "board" : "arrive") : !opened ? "board" : !shown ? "sorting" : paid.size ? "gate" : "result";
  const w = useWidth(), phone = w <= 860;
  const free = useMemo(() => (phone ? { left: 0, top: 0, right: 0, bottom: 28 } : { left: Math.min(448, w * 0.36), top: 14, right: who && r ? Math.min(600, w * 0.36) : 0, bottom: 14 }), [phone, w, who, r]);
  const pick = useCallback((p: string | null) => setWho(p), []);

  const heading = r ? r.title : `${count(world.decisions, "decision")} about ${count(world.people, ...world.who)}`;
  const edit = r && <>
    <Diff before={r.source.before} after={r.source.after} near={inHall ? 70 : 140} />
    {r.source.edits > 1 && <p className="quiet">This is one of {r.source.edits} corrected documents in this recall.</p>}
  </>;
  const loading = missing && <p className={missing === "failed" ? "error" : "quiet loading"} role="status">{missing === "failed" ? "The decisions could not be loaded. Trying again." : "Loading the decisions."}</p>;
  const status = r && (
    <div className="status" role="status">
      {live.error && <p className="error">{live.error}</p>}
      {r.status === "failed" ? <p className="error">{FAILED[r.error ?? ""] ?? FAILED.internal}</p>
        : r.status === "queued" ? <p>{r.ahead ? `Waiting for ${count(r.ahead, "other recall")}.` : "Waiting for a worker."}</p>
        : !live.done ? <p>Wave {live.wave || 1}. Asked the model {count(Math.max(live.asked, running ? r.asked : 0), "new question")}, reused {count(live.reused, "stored answer")}.</p>
        : stats?.seconds !== undefined && (
          <p>Finished in {took(stats.seconds)} with {count(stats.asked!, "new question")} and {count(stats.reused!, "stored answer")}.
            {r.people ? ` Tried on ${count(r.people, ...world.who)}.` : ""} At most about {Math.round(stats.fdr! * 100)}% of the changed decisions should be there by chance.</p>)}
      {running && r.purpose === "visitor" && !live.dead && <button className="kill" onClick={() => api.kill(r.id)}>Kill the worker</button>}
      {inHall && live.done && !shown && r.status === "review" && <button onClick={() => { setOpened(true); setSkip((n) => n + 1); }}>Skip to the result</button>}
      {live.log.length > 1 && <ul className="log">{live.log.map((l, i) => <li key={i}>{l}</li>)}</ul>}
    </div>
  );
  const results = r?.status === "review" && shown && (
    <section className="results">
      <h2>{stats?.owed && world.money ? <>{count(stats.people_owed!, "person is", "people are")} owed {money(stats.owed)}</>
        : stats?.owed ? <>{count(stats.owed, "case")} must be reopened for {count(stats.people_owed!, ...world.who)}</>
        : counts.direct + counts.knock_on ? `${count(counts.direct + counts.knock_on, "decision")} would have been different` : "Nothing to put right"}</h2>
      {stats?.audit && <AuditNote audit={stats.audit} />}
      <p><a href={`/api/recalls/${r.id}/report.csv`} download>Download every checked decision with its evidence (CSV)</a></p>
      <RemedyList recall={r.id} world={world} open={r.purpose === "visitor"} onPick={setWho} onData={setRemedies} />
    </section>
  );
  const person = who && r && <PersonPanel recall={r.id} world={world} who={who} onClose={() => setWho(null)} />;
  const again = r && <button className="again" onClick={() => go(world.name)}>Start over</button>;

  if (!inHall) {
    return (
      <>
        <section className="lead"><h1>{PROMISE}</h1><p>{INTRO[world.name]}</p></section>
        <div id="result" className="board">
          <div className="boardhead"><h2>{heading}</h2>{again}</div>
          {edit}
          {loading || <Field decisions={decisions} settled={live.settled} inScope={Boolean(r)} chosen={who} onPick={setWho} />}
          {r && !missing && <Legend counts={counts} />}
          {status}
        </div>
        {!recall && <Start world={world} onStart={(id) => go(world.name, id)} />}
        {results}
        {person}
      </>
    );
  }
  return (
    <div className={`desk ${who && r ? "asked" : ""}`}>
      <Suspense fallback={<div className="hall" />}>
        <World world={world} decisions={decisions} recall={r?.id ?? null} marks={marks} paid={paid} lines={lines} view={view} free={free} night={look.night} dead={live.dead} attempt={live.attempt}
          busy={Boolean(r) && !live.done} who={who} skip={skip} hold={r && !opened ? 3.4 : 0} onPick={pick} onMoving={setMoving}
          onFail={(why) => look.setPlain(true, why === "slow" ? "The hall was too slow on this device, so this is the plain view. It shows the same data." : "The hall could not be opened, so this is the plain view. It shows the same data.")} />
      </Suspense>
      <div className="tools">
        <button onClick={() => look.setNight(!look.night)}>{look.night ? "Morning" : "Night shift"}</button>
        <button onClick={() => look.setPlain(true)}>Plain view</button>
      </div>
      <main className="sheet">
        {top}
        {!recall ? (
          <>
            <section className="lead"><h1>{PROMISE}</h1><p>{INTRO[world.name]}</p></section>
            {loading}
            <Start world={world} onStart={(id) => go(world.name, id)} choice={choice?.key} onChoose={(c) => { setChoice(c); setTouched(true); }} />
          </>
        ) : r ? (
          <section className="run">
            <div className="boardhead"><h2>{heading}</h2>{again}</div>
            {edit}
            {loading}
            <Legend counts={counts} straps />
            {status}
            {results}
          </section>
        ) : <p className={live.error ? "error" : "quiet"} role="status">{live.error ?? "Loading the recall."}</p>}
        {foot}
      </main>
      {person}
    </div>
  );
}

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
