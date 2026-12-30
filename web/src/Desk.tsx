import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Foot, type Look } from "./App";
import { API, api, count, money, type Audit, type Correction, type Decision, type Remedies, type World as Company } from "./api";
import { CrewCost, CrewFindings, CrewLog, CrewNow, Roster } from "./Crew";
import { Diff } from "./Diff";
import { Field, Legend, markOf, type Mark } from "./Field";
import { PersonPanel } from "./PersonPanel";
import { RemedyList } from "./Remedy";
import { Start } from "./Start";
import { says, SystemMap, type Paying } from "./SystemMap";
import { useRecall } from "./useRecall";
import { payable, useGuide } from "./Guide";
import { placesOf, useCrew } from "./useCrew";
import { useSystem } from "./useSystem";
import type { RoomName } from "./world/build";
import type { View } from "./world/home";
import { CAST, faces, sentence } from "./world/words";

/** Loads the code of the 3D scene. If that fails, for example on a bad connection, the visitor gets the flat view. */
export const sceneCode = (): Promise<{ default: typeof import("./world/World").default }> => import("./world/World").catch(() => ({ default: NoScene }));
const World = lazy(sceneCode);
function NoScene({ onFail }: { onFail: (why: "broken") => void }) {
  useEffect(() => onFail("broken"), []);
  return <></>;
}

export const PROMISE = "When a fact was wrong, find every AI decision it spoiled. Then make it right.";
const FAILED: Record<string, string> = {
  budget: "Today's model budget is used up. The ready-made corrections still work, because their answers are stored.",
  provider: "The model provider is not answering right now. Please try again in a few minutes.",
  no_key: "This copy has no model key, so it cannot ask new questions. The ready-made corrections work, because their answers are stored.",
  internal: "This recall failed. Please start it again.",
  refused: "The model provider's own filter stopped this text before any agent could act on it. Nothing was changed.",
};
const CREW_FAILED: Record<string, string> = { ...FAILED, budget: "Today's model budget is used up. Recorded runs and the mistakes that we know still work.", no_key: "This copy has no model key, so the crew cannot think. Recorded runs still work.", internal: "The crew could not finish. Please send it again." };
const clip = (t: string) => (t.length > 150 ? `${t.slice(0, 146).replace(/\s+\S*$/, "")}…` : t);
const took = (s: number) => (s < 1 ? "less than a second" : s < 100 ? count(Math.round(s), "second") : count(Math.round(s / 60), "minute"));
const resized = (f: () => void) => { addEventListener("resize", f); return () => removeEventListener("resize", f); };
const useWidth = () => useSyncExternalStore(resized, () => innerWidth);
const useSideways = () => useSyncExternalStore(resized, () => matchMedia("(max-width: 1000px) and (max-height: 540px) and (orientation: landscape)").matches); // the same words as in styles.css

type Props = { world: Company; asked: string | null; crew: string | null; go: (p: string, r?: string | null) => void; look: Look };

/** One company's decisions and one recall of them. The panel is the same next to the 3D scene and next to the flat view. */
export function Desk({ world, asked, crew, go, look }: Props) {
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [missing, setMissing] = useState<"loading" | "failed" | null>("loading");
  const [who, setWho] = useState<string | null>(null);
  const [told, setTold] = useState(false), team = useCrew(crew, told), recall = asked ?? team.recall; // a crew starts a recall of its own
  const live = useRecall(recall), scene = !look.flat;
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
  const sheet = useRef<HTMLElement>(null);
  useEffect(() => { setWho(null); scrollTo(0, 0); sheet.current?.scrollTo(0, 0); }, [asked, crew, scene]);
  useEffect(() => { if (crew && recall) sheet.current?.scrollTo({ top: 0, behavior: "smooth" }); }, [crew, recall]);

  const marks = useMemo(() => decisions.map((d) => markOf(live.settled.get(d[0]))), [decisions, live.settled]);
  const counts = useMemo(() => {
    const c: Record<Mark, number> = { waiting: 0, same: 0, direct: 0, knock_on: 0, person: 0 };
    for (const m of marks) c[m]++;
    return c;
  }, [marks]);
  const r = live.recall?.id === recall ? live.recall : null, stats = r?.stats;
  const running = r?.status === "queued" || r?.status === "running";

  const [choice, setChoice] = useState<Correction | null>(world.corrections[0] ?? null), [touched, setTouched] = useState(false);
  const [moving, setMoving] = useState(false), [opened, setOpened] = useState(false), [skip, setSkip] = useState(0);
  const [remedies, setRemedies] = useState<Remedies | null>(null), [map, setMap] = useState(false), [diagram, setDiagram] = useState(false), [room, setRoom] = useState<RoomName | null>(null), [walking, setWalking] = useState(false), [nudge, setNudge] = useState(0);
  useEffect(() => {
    setOpened(false); setMoving(false); setRemedies(null);
    if (!r?.id) return;
    const t = setTimeout(() => setOpened(true), 2900);
    return () => clearTimeout(t);
  }, [r?.id]);
  const shown = live.done && !moving && (!scene || opened); // the result is told once every decision has arrived
  useEffect(() => setTold(shown), [shown]);
  const working = Boolean(crew) && !team.done, searching = Boolean(crew) && !team.recall && !team.lost; // the crew, and its first part
  const places = useMemo(() => placesOf(team.lines, team.done), [team.lines, team.done]), speaker = working ? team.lines.at(-1)?.agent ?? null : null;
  const states = useMemo(() => (remedies?.groups ?? []).filter((g) => g.group !== "no_payment" && g.group !== "needs_person").flatMap((g) => g.people), [remedies]);
  const paid = useMemo(() => new Set(states.filter((p) => p.state === "paid").map((p) => p.id)), [states]);
  const paying: Paying = useMemo(() => ({ paid: paid.size, waiting: states.filter((p) => p.state === "approved").length }), [states, paid]);
  const walls = useMemo(() => faces({ world, choice, recall: r, counts, dead: live.dead, attempt: live.attempt, shown, remedies }), [world, choice, r, counts, live.dead, live.attempt, shown, remedies]);
  const view: View = crew && (!r || (shown && working)) ? "crew" : !r ? (touched ? "texts" : "whole") : !opened ? "texts" : !shown ? "sorting" : paid.size || paying.waiting ? "cashier" : "desk";
  const w = useWidth(), low = useSideways(), phone = w <= 900 || low;
  const [speaks, setSpeaks] = useState(false), [box, setBox] = useState(150); // the height of the guide's box on this screen
  const pick = useCallback((p: string | null) => setWho(p), []);
  const now = useSystem();
  useEffect(() => setRoom(null), [view, r?.id]);
  const start = async (crash: boolean) => go(world.name, (await api.start({ world: world.name, preset: choice!.key, crash })).id);
  const stamp = async (crash = false) => {
    if (!r) return;
    try {
      for (const g of (remedies ?? await api.remedies(r.id)).groups.filter(payable)) await api.approve(r.id, g.group, g.seal, crash);
    } finally { setNudge((n) => n + 1); } // also after a refusal: the next stamp needs the list as it is now
  };
  const own = () => { setChoice(null); setTouched(false); go(world.name); };
  const guided = useGuide({ on: scene, team: crew ? team : null, world, choice, decisions, live, recall: r, shown, remedies, waiting: paying.waiting, moving, view, room, walking, narrow: phone, start, stamp, own, see: phone ? setDiagram : setMap });
  const talking = guided.says.some((s) => s.who === "guide");
  useEffect(() => setSpeaks(talking), [talking]);
  const hello = guided.step === "hello", talks = speaks && !who;
  const free = useMemo(() => (
    low ? { left: talks && !walking ? Math.min(300, w * 0.42) + 20 : 0, top: hello ? 96 : guided.held >= 0 && !who ? 118 : 56, right: who && r ? Math.min(416, w * 0.52) : 0, bottom: walking ? 8 : 36 }
      : phone ? { left: 0, top: hello ? 104 : view === "crew" ? 64 : 0, right: 0, bottom: talks ? box + 42 : 28 }
      : { left: walking ? 0 : Math.min(440, w * 0.36), top: walking ? 0 : 74, right: who && r ? Math.min(600, w * 0.36) : 0, bottom: (speaks || map) && !who ? 158 : 14 }), [low, phone, w, who, r, speaks, talks, hello, guided.held >= 0, box, map, walking, view === "crew"]);
  // While the Investigator works, the walls show what it is reading or testing.
  const seen = searching ? [...team.lines].reverse().find((l) => l.data.ok && (l.data.tool === "read_document" || l.data.tool === "try_edit" || l.data.tool === "propose")) : undefined;
  const walls2 = useMemo(() => {
    const w = { ...walls }, own = guided.wall;
    if (crew && searching) {
      const d = seen?.data, edit = d?.tool !== "read_document" ? (d?.args as { find: string; replace: string } | undefined) : undefined;
      w.original = d?.tool === "read_document" ? { title: String(d.shown?.title ?? ""), text: [[clip(String(d.shown?.body ?? ""))]] } : edit ? { title: "The agents read", text: sentence(edit.find, edit.replace, false) } : { title: "The agents read", text: [["Which text was wrong? The crew is looking for it."]] };
      w.corrected = edit ? { title: d?.tool === "propose" ? "This is correct" : "What if it said this?", text: sentence(edit.find, edit.replace, true) } : { title: "This is correct", text: [["?", 3]] };
    }
    if (own === "wait") w.original = { title: "The agents read", text: [[`${choice!.edits} documents that were corrected later.`]] };
    else if (own) { w.original = { title: "The agents read", text: sentence(...own, false) }; w.corrected = { title: "This is correct", text: sentence(...own, true) }; }
    if (guided.veiled) w.corrected = { title: "This is correct", text: [["?", 3]] };
    return w;
  }, [walls, guided.wall === "wait", guided.wall?.[0], guided.veiled, searching, seen?.key]); // eslint-disable-line

  const loading = missing && <p className={missing === "failed" ? "error" : "quiet"} role="status">{missing === "failed" ? "The decisions could not be loaded. Trying again." : "Loading the decisions."}</p>;
  const status = r && (
    <div className="status" role="status">
      {live.error && <p className="error">{live.error}</p>}
      {r.status === "failed" ? <p className="error">{FAILED[r.error ?? ""] ?? FAILED.internal}</p>
        : r.status === "queued" && r.ahead ? <p>Waiting for {count(r.ahead, "other recall")}.</p>
        : !live.done ? <p>{says({ ...live, asked: Math.max(live.asked, running ? r.asked : 0) })}</p>
        : stats?.seconds !== undefined && (
          <p>Finished in {took(stats.seconds)} with {count(stats.asked!, "new question")} and {count(stats.reused!, "stored answer")}.
            {r.people ? ` Tried on ${count(r.people, ...world.who)}.` : ""} At most about {Math.round(stats.fdr! * 100)}% of the changed decisions should be there by chance.</p>)}
      <div className="row">
        {running && r.purpose === "visitor" && !live.dead && <button className="kill" onClick={() => api.kill(r.id)}>Kill the worker</button>}
        {scene && live.done && !shown && r.status === "review" && <button onClick={() => { setOpened(true); setSkip((n) => n + 1); }}>Skip to the result</button>}
      </div>
      {live.log.length > 1 && <ul className="log">{live.log.map((l, i) => <li key={i}>{l}</li>)}</ul>}
    </div>
  );
  const results = r?.status === "review" && shown && (
    <section className="results">
      <h2>{stats?.owed && world.money ? <>{count(stats.people_owed!, "person is", "people are")} owed {money(stats.owed)}</>
        : stats?.owed ? <>{count(stats.owed, "case")} must be reopened for {count(stats.people_owed!, ...world.who)}</>
        : counts.direct + counts.knock_on ? `${count(counts.direct + counts.knock_on, "decision")} would have been different` : "Nothing to put right"}</h2>
      {stats?.audit && <AuditNote audit={stats.audit} />}
      <RemedyList recall={r.id} world={world} open={r.purpose === "visitor"} nudge={nudge} onPick={setWho} onData={setRemedies} />
      <p><a href={`${API}/recalls/${r.id}/report.csv`} download>Download every checked decision with its evidence (CSV)</a></p>
    </section>
  );
  const architecture = <SystemMap live={live} now={now} paying={paying} team={crew ? team : null} />;
  const crewButtons = team.run && !team.done && (
    <div className="row">
      {team.run.purpose === "visitor" && team.run.status === "working" && !team.dead && <button className="kill" onClick={() => api.killCrew(team.run!.id)}>Stop the crew's worker</button>}
      {(team.run.status !== "working" && team.run.status !== "queued") && <button onClick={team.rush}>Show everything at once</button>}
    </div>
  );

  return (
    <div className={`desk ${scene ? "in3d" : "inflat"} ${walking && scene ? "walks" : ""} ${diagram && scene ? "charted" : ""} ${who && r ? "asked" : ""} ${scene && guided.tour ? "touring" : scene && speaks ? "speaking" : ""}`}>
      {scene ? (
        <Suspense fallback={<div className="house" />}>
          <World world={world} decisions={decisions} recall={r?.id ?? null} marks={guided.marks ?? marks} paid={paid} faces={walls2} room={room} onRoom={setRoom} walking={walking} onWalk={setWalking} guided={guided} head={phone && guided.tour ? PROMISE : null} live={live} team={crew ? team : null} paying={paying} onDiagram={() => setDiagram(true)} onPlan={setMap} moves={<button className="glass pill" data-glass aria-pressed={map} onClick={() => (phone ? setDiagram(true) : setMap(!map))}>{map ? "Back to the house" : "Live architecture"}</button>} onStamp={r?.purpose === "visitor" && remedies?.groups.some(payable) ? () => void stamp() : null} view={view} free={free} onBox={setBox} dead={live.dead} attempt={live.attempt}
            places={crew ? places : null} speaker={speaker} fainted={team.dead} busy={Boolean(r) && !live.done} asking={running && r.asked > 0 && !live.dead} plan={map} now={now} who={who} skip={skip} hold={r && !opened ? 3.4 : 0} onPick={pick} onMoving={setMoving}
            onFail={(why) => look.setFlat(true, why === "slow" ? "The 3D view was too slow on this device, so this is the flat view. It shows the same data." : "The 3D view could not be opened, so this is the flat view. It shows the same data.")} />
        </Suspense>
      ) : (
        <div className="flat">
          <section className="card">
            <div className="heading"><h2>{count(world.decisions, "decision")} about {count(world.people, ...world.who)}</h2>{r && <Legend counts={counts} />}</div>
            {loading || <Field decisions={decisions} settled={live.settled} inScope={Boolean(r)} chosen={who} onPick={setWho} />}
          </section>
          <section className="card mapcard">
            <h2>Where it happens</h2>
            {architecture}
          </section>
        </div>
      )}
      <main className="sheet glass" ref={sheet} data-glass>
        {crew && !r ? (
          <section className="run">
            <div className="heading"><h2>{team.lost ? "There is nothing at this address" : team.run?.status === "declined" && team.done ? "Nothing to correct" : team.run?.status === "failed" ? "The crew had to stop" : "The crew looks for the cause"}</h2><button className="again" onClick={() => go(world.name)}>Start over</button></div>
            {team.run && <blockquote className="complaint">{team.run.report}</blockquote>}
            {team.lost ? <p>This run was deleted, or the address has a typing error.</p> : <Roster team={team} />}
            {team.error && !team.lost && <p className="error">{team.error}</p>}
            {team.run?.status === "failed" && <p className="error">{CREW_FAILED[team.run.error ?? ""] ?? CREW_FAILED.internal}</p>}
            {!team.run && !team.error && <p className="quiet" role="status">Calling the crew.</p>}
            {team.run && <CrewLog team={team} follow={!phone} />}
            {crewButtons}
            {team.done && team.lines.length > 0 && <CrewCost team={team} />}
          </section>
        ) : !recall ? (
          <>
            {!(scene && phone && guided.tour) && <h1>{PROMISE}</h1>}
            {scene && loading}
            {guided.tour && <p className="lead">{["No", "One", "Two", "Three", "Four"][Object.values(CAST[world.name] ?? {}).filter(Boolean).length]} AI agents decided {count(world.decisions, "case")} for this company. Then a fact they relied on turned out to be wrong. {scene ? <b>{guided.step === "hello" ? "Press “Yes, show me” to follow one case, or report a mistake here." : "Follow Remy through one case, or report a mistake here."}</b> : "Report it, or choose one that we know."}</p>}
            <Start world={world} tour={guided.tour} onStart={(id) => go(world.name, id)} onCrew={(id) => go(world.name, `crew/${id}`)} choice={choice?.key ?? "own"} onChoose={(c) => { setChoice(c); setTouched(true); guided.leave(); }} />
          </>
        ) : r ? (
          <section className="run">
            <div className="heading"><h2>{crew ? "Found by the crew" : r.title}</h2><button className="again" onClick={() => go(world.name)}>Start over</button></div>
            {crew && team.run && <blockquote className="complaint">{team.run.report}</blockquote>}
            {crew && !(shown && team.done) && <Roster team={team} />}
            {crew && shown && working && <CrewNow team={team} />}
            <Diff before={r.source.before} after={r.source.after} near={70} />
            {r.source.edits > 1 && <p className="quiet">This is one of {r.source.edits} corrected documents in this recall.</p>}
            {scene && loading}
            <Legend counts={counts} straps />
            {status}
            {results}
            {crew && shown && team.done && team.run?.status === "ready" && <CrewFindings team={team} />}
            {crew && team.run && (
              <details className="did" open={shown && working}>
                <summary>{!working ? "Everything the crew did" : shown ? "The crew is at work again" : "What the crew did to find it"} ({count(team.lines.length, "step")})</summary>
                <CrewLog team={team} follow={false} />
                {crewButtons}
                {team.done && <CrewCost team={team} />}
              </details>
            )}
          </section>
        ) : (
          <section className="run">
            <div className="heading"><h2>{live.lost ? "There is nothing at this address" : "Loading the recall"}</h2><button className="again" onClick={() => go(world.name)}>Start over</button></div>
            {live.lost ? <p>This recall was deleted, or the address has a typing error.</p> : live.error && <p className="error" role="status">{live.error}</p>}
          </section>
        )}
        <Foot />
      </main>
      {scene && (
        <div className={`drawer ${diagram ? "open" : ""}`}>
          {diagram && <section className="glass" data-glass aria-label="Architecture"><button className="close" onClick={() => setDiagram(false)} aria-label="Close">×</button>{architecture}</section>}
        </div>
      )}
      {who && r && <PersonPanel recall={r.id} world={world} who={who} onClose={() => setWho(null)} />}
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
