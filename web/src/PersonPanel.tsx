import { useEffect, useRef, useState } from "react";
import { api, count, money, type Person, type PersonStep, type Tally, type World } from "./api";
import { JOBS, toneOf, Trace } from "./Trace";

const TEXTS: Record<string, string> = { message: "The passenger's message", flight: "The flight record", system: "The system", advisory: "The advisory as it was then" };
const VERDICT: Record<string, string> = {
  changed: "Different with the corrected text", unaffected: "Same result", same_input: "Nothing it read has changed",
  carried: "Rewritten, because what it describes changed", unstable: "Unclear: the answers do not agree",
  cannot_replay: "Cannot be replayed",
};

export function PersonPanel({ recall, world, who, onClose }: { recall: string; world: World; who: string; onClose: () => void }) {
  const [person, setPerson] = useState<Person | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [trace, setTrace] = useState<string | null>(null);
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  useEffect(() => {
    setPerson(null);
    api.person(recall, who).then(setPerson, (e) => setError(e.message));
  }, [recall, who]);
  const cases = person ? [...new Set(person.steps.map((s) => s.case))] : [];
  return (
    <dialog ref={box} className="panel glass" data-glass onClose={onClose} onClick={(e) => e.target === box.current && box.current?.close()}>
      <div className="inside">
        <button className="close" onClick={() => box.current?.close()} aria-label="Close">×</button>
        {error && <p className="error" role="alert">{error}</p>}
        {!person && !error && <p className="quiet">Loading…</p>}
        {person && (
          <>
            <h2>{person.name}</h2>
            {person.remedy && <p className="verdict">{person.remedy.amount > 0 && person.remedy.state !== "needs_person"
              ? world.money ? <>Owed <b>{money(person.remedy.amount)}</b> in total</> : <>{count(person.remedy.amount, "case")} to reopen</>
              : person.remedy.state === "needs_person" ? "Waiting for a person to decide" : "Nothing is owed, and nothing is taken back"}</p>}
            <button className="traceall" onClick={() => setTrace((person.steps.find((s) => s.verdict === "changed" && s.label) ?? person.steps.find((s) => s.label) ?? person.steps[0]!).id)}>Open the full trace</button>
            {cases.map((c, i) => <Case key={c} n={i} id={c} person={person} recall={recall} world={world} onTrace={setTrace} />)}
            {trace && <Trace recall={recall} world={world} person={person} start={trace} onClose={() => setTrace(null)} />}
          </>
        )}
      </div>
    </dialog>
  );
}

function Case({ n, id, person, recall, world, onTrace }: { n: number; id: string; person: Person; recall: string; world: World; onTrace: (step: string) => void }) {
  const steps = person.steps.filter((s) => s.case === id);
  const decision = steps.find((s) => s.label);
  const texts = [...new Set(steps.flatMap((s) => s.reads.filter((r) => r.ref in person.texts).map((r) => r.ref)))];
  return (
    <section className="case">
      <h3>{world.money ? (n === 0 ? "Claim" : "Later claim") : "Vulnerability"} {id}<time>{new Date(steps[0]!.at).toLocaleDateString("en-US", { day: "numeric", month: "long", timeZone: "UTC" })}</time></h3>
      {decision?.via === "knock_on" && decision.verdict === "changed" && (
        <p className="spread">{world.money ? "This claim never read the wrong document. It changed because an earlier claim was decided differently." : "This score was never wrong. The decision changed because of an earlier one in the team's log."}</p>
      )}
      {texts.map((t) => <details key={t}><summary>{TEXTS[t.split("/")[0]!] ?? "The record"}</summary><p className="pre">{person.texts[t]}</p></details>)}
      <ol>{steps.map((s) => <Step key={s.id} s={s} recall={recall} onTrace={() => onTrace(s.id)} />)}</ol>
    </section>
  );
}

function Step({ s, recall, onTrace }: { s: PersonStep; recall: string; onTrace: () => void }) {
  const [help, setHelp] = useState<{ why: string; check: string } | string | null>(null);
  const said = (s.output.reason ?? s.output.note) as string | undefined;
  const examine = async () => {
    setHelp("Reading the answers…");
    try { setHelp(await api.examine(recall, s.id)); } catch (e) { setHelp((e as Error).message); }
  };
  return (
    <li className={`step ${toneOf(s)}`}>
      <h4>{JOBS[s.agent]?.join(" ") ?? s.agent}</h4>
      {s.label && <p className="outcome">{s.new_label ? <><del>{s.label}</del> <ins>{s.new_label}</ins></> : s.label}</p>}
      {said && <p className="said">“{said}”</p>}
      {s.verdict && <p className="tag">{VERDICT[s.verdict]}{s.evidence.why ? `: ${s.evidence.why}` : ""}</p>}
      {s.evidence.corrected && (
        <div className="worlds">
          <Tallies title="Corrected text" rows={s.evidence.corrected} />
          <Tallies title="Original text" rows={s.evidence.control ?? []} />
          {s.evidence.p != null && <p className="quiet">Chance of a gap this large by luck: {s.evidence.p < 0.001 ? "less than 1 in 1,000" : `${(s.evidence.p * 100).toFixed(1)}%`}</p>}
        </div>
      )}
      <button className="plain" onClick={onTrace}>See the question and every answer</button>
      {s.verdict === "unstable" && help === null && <button onClick={examine}>Why is this unclear?</button>}
      {typeof help === "string" && <p className="quiet">{help}</p>}
      {help && typeof help === "object" && <p className="help">{help.why} <b>To settle it:</b> {help.check}</p>}
    </li>
  );
}

function Tallies({ title, rows }: { title: string; rows: Tally[] }) {
  const total = rows.reduce((n, r) => n + r.n, 0);
  return (
    <div>
      <h5>{title}, asked {total === 1 ? "once" : `${total} times`}</h5>
      <ul>{rows.map((r) => (
        <li key={r.label} className={r.same ? "same" : "other"}>
          <span className="pips" aria-hidden="true">{Array.from({ length: r.n }, (_, i) => <i key={i} />)}</span>
          <span>{r.n} × {r.label}</span>
        </li>
      ))}</ul>
    </div>
  );
}
